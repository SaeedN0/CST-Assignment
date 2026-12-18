"""Ahmed's journey (CMP-2026-00417 story) end to end over HTTP, through every role and both provider channels.

Each step goes through the same routes a person clicks; assertions check state, audit, masking and notifications.
"""
import io
import json

from app.models import (AuditLog, Complaint, Decision, InboxItem, IntegrationLog, Notification, Request, Survey, User)
from app.services.records import verify_chain

MADA_KEY = "cms_demo_mada_0123456789abcdef"
PDF = b"%PDF-1.4\n% test evidence\n"


def _c(cid):
    from app.extensions import db
    db.session.expire_all()
    return db.session.get(Complaint, cid)


def _ok(r):
    assert r.status_code in (200, 302), r.status_code
    return r


def submit_ahmed(app, client):
    """Nafath (mock) login, then the 5 steps; returns the complaint id."""
    _ok(client.post("/login/nafath", data={"national_id": "1087654321", "confirmed": "1"}))
    mada = next(p for p in __import__("app.models", fromlist=["Provider"]).Provider.query.all() if p.name.startswith("مدى"))
    r = _ok(client.post("/b/new", data={"sector": "telecom", "provider_id": mada.id}))
    cid = int(r.headers["Location"].split("/c/")[1].split("/")[0])
    _ok(client.post(f"/b/c/{cid}/step/report", data={"report_no": "MD-7781240", "service_number": "0551284821"}))
    c = _c(cid)
    assert c.report_verification == "verified_api" and c.report_opened_on is not None
    _ok(client.post(f"/b/c/{cid}/step/details", data={
        "subject": "خصم 45 ريال لخدمة لم أطلبها",
        "description": "ظهرت في فاتورة أكتوبر خدمة محتوى بقيمة 45 ريال لم أشترك فيها، وراجعت الشركة ورفضت الاعتراض.",
        "billed_amount": "245", "expected_amount": "200", "billing_period": "أكتوبر 2026",
        "address_city": "الرياض", "address_district": "حي النرجس"}))
    _ok(client.post(f"/b/c/{cid}/step/attachments", data={"do": "next"}))
    r = _ok(client.post(f"/b/c/{cid}/step/review", data={"declaration": "1"}))
    assert "/done" in r.headers["Location"]
    return cid


def test_ahmed_full_journey(app, client, login, user_with):
    cid = submit_ahmed(app, client)
    c = _c(cid)
    assert c.state == "submitted" and c.ref_no.startswith("CMP-")
    ahmed = c.beneficiary

    # --- triage: the AI suggestion is shown; the human decides (A-18)
    triage = login(user_with("triage"), "triage")
    _ok(triage.post(f"/staff/c/{cid}/act/open_triage"))
    page = triage.get(f"/staff/c/{cid}").get_data(as_text=True)
    assert "اقتراح آلي" in page and "يحتاج موافقتك" in page
    assert _c(cid).state == "triage"
    from app.models import ClassificationSuggestion
    sug = ClassificationSuggestion.query.filter_by(complaint_id=cid).one()
    _ok(triage.post(f"/staff/c/{cid}/act/refer", data={"category_id": sug.suggested_category_id, "complexity": "medium"}))
    c = _c(cid)
    assert c.state == "referred" and c.category_id == sug.suggested_category_id
    assert InboxItem.query.filter_by(complaint_id=cid, kind="referral", status="open").count() == 1

    # --- provider (Mada) via API: pulls the inbox and answers; the identity never leaves (A-11)
    h = {"Authorization": f"Bearer {MADA_KEY}"}
    inbox = client.get("/api/v1/inbox", headers=h).get_json()
    assert any(i["complaint"] == c.ref_no for i in inbox["items"])
    detail = client.get(f"/api/v1/complaints/{c.ref_no}", headers=h)
    body = json.dumps(detail.get_json(), ensure_ascii=False)      # decoded: jsonify escapes Arabic (BUG-12)
    assert detail.status_code == 200 and c.ref_no in body
    for secret in ("1087654321", "حي النرجس", ahmed.full_name):
        assert secret not in body
    r = client.post(f"/api/v1/referrals/{c.ref_no}/response", headers=h,
                    json={"outcome": "no_fault", "body": "الخدمة فُعّلت برسالة USSD من الرقم نفسه."})
    assert r.status_code == 200, r.get_json()
    c = _c(cid)
    assert c.state == "awaiting_evaluation" and c.referral_response.channel == "api"
    assert IntegrationLog.query.filter_by(operation="POST /referrals/response", status="ok").count() == 1

    # --- Ahmed rejects with reasons + a private explanation (A-36, A-47)
    me = login(ahmed)
    _ok(me.post(f"/b/c/{cid}/act/reject_response", data={"reasons": ["disagree", "not_handled"],
                                                          "explanation": "لم أرسل أي رسالة USSD إطلاقاً"}))
    c = _c(cid)
    assert c.state == "assigned"
    reem = login(User.query.filter_by(full_name="ريم السبيعي").one())          # Mada portal user
    p_page = reem.get(f"/p/c/{cid}")
    assert p_page.status_code == 404                                             # left the provider's view
    lead = login(db_user(c.team.lead_user_id), "lead")

    # --- lead assigns the least-loaded available researcher (A-43)
    case = lead.get(f"/staff/c/{cid}").get_data(as_text=True)
    assert "لم أرسل أي رسالة USSD" in case                                       # staff see the explanation
    from app.models import UserRole
    from app.domain import clock as clk
    res = [u for u in User.query.join(UserRole).filter(UserRole.role == "researcher", User.team_id == c.team_id)
           if not u.on_leave(clk.today())][0]
    _ok(lead.post(f"/staff/c/{cid}/act/assign_researcher", data={"researcher_id": res.id}))
    assert _c(cid).state == "in_study"

    # --- researcher asks Mada (portal this time) one question
    rs = login(res, "researcher")
    _ok(rs.post(f"/staff/c/{cid}/act/open_request", data={"target": "provider", "questions": "أرسلوا سجل رسالة التفعيل",
                                                           "days": "5"}))
    c = _c(cid)
    assert c.state == "awaiting_info"
    req = Request.query.filter_by(complaint_id=cid, status="open").one()
    r = reem.get(f"/p/c/{cid}")
    page = r.get_data(as_text=True)
    assert r.status_code == 200, (r.status_code, page[page.find('<main'):][:600])
    assert "أرسلوا سجل رسالة التفعيل" in page
    for secret in ("1087654321", "حي النرجس", "لم أرسل أي رسالة USSD", ahmed.full_name):
        assert secret not in page                                                  # A-11, A-47
    assert "لا أتفق مع تبرير الشركة" in page                                      # predefined reasons only
    _ok(reem.post(f"/p/c/{cid}/act/respond_request", data={"request_id": req.id, "answer_1": "لا يوجد سجل USSD للرقم."}))
    assert _c(cid).state == "in_study"

    # --- result -> lead approval -> delegate (medium, not sensitive: A-50)
    _ok(rs.post(f"/staff/c/{cid}/act/submit_result", data={
        "summary": "تفعيل دون طلب", "facts": "لا سجل تفعيل", "analysis": "عبء الإثبات على الشركة",
        "recommendation": "إرجاع 45 ريال وإلغاء الخدمة", "proposed_type": "accept_compensation"}))
    assert _c(cid).state == "pending_approval"
    _ok(lead.post(f"/staff/c/{cid}/act/approve_result", data={"notes": "موافق"}))
    c = _c(cid)
    assert c.state == "at_delegate" and c.delegate_id
    dl = login(db_user(c.delegate_id), "delegate")
    _ok(dl.post(f"/staff/c/{cid}/act/record_decision", data={
        "decision_type": "accept_compensation", "body": "تلتزم الشركة بإرجاع 45 ريال وإلغاء الخدمة.",
        "actions": "إرجاع 45 ريال\nإلغاء الخدمة", "implementation_workdays": "10"}))
    c = _c(cid)
    assert c.state == "implementation"                                     # T23 runs automatically
    d = Decision.query.filter_by(complaint_id=cid).one()
    assert len(d.actions) == 2

    # --- evidence: one via API, one via portal; researcher verifies each (A-34)
    r = client.post(f"/api/v1/decisions/{c.ref_no}/actions/1/evidence", headers=h,
                    data={"file": (io.BytesIO(PDF), "refund.pdf"), "note": "إشعار الإرجاع"},
                    content_type="multipart/form-data")
    assert r.status_code == 200, r.get_json()
    a2 = d.actions[1]
    _ok(reem.post(f"/p/c/{cid}/act/upload_evidence", data={"action_id": a2.id, "files": (io.BytesIO(PDF), "cancel.pdf")},
                  content_type="multipart/form-data"))
    for a in d.actions:
        _ok(rs.post(f"/staff/c/{cid}/act/accept_evidence", data={"action_id": a.id}))
    _ok(rs.post(f"/staff/c/{cid}/act/close_implemented"))
    c = _c(cid)
    assert c.state == "closed" and c.closure_reason == "implemented"

    # --- survey, then the integrity checks
    _ok(me.post(f"/b/c/{cid}/act/rate_satisfaction", data={"rating": "5", "needed_to_call": "0", "comment": "شكراً"}))
    assert Survey.query.filter_by(complaint_id=cid).one().rating == 5
    assert verify_chain(cid)
    states = [a.to_state for a in AuditLog.query.filter_by(complaint_id=cid).order_by(AuditLog.id) if a.to_state]
    assert states[:3] == ["submitted", "triage", "referred"] and states[-1] == "closed"
    assert Notification.query.filter_by(user_id=ahmed.id).count() >= 5
    timeline = me.get(f"/b/c/{cid}").get_data(as_text=True)
    assert "أرسلوا سجل رسالة التفعيل" not in timeline                       # the provider request is internal


def db_user(uid):
    from app.extensions import db
    return db.session.get(User, uid)
