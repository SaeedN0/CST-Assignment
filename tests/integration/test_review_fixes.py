"""Regression tests for the defects found by the external review (docs/07-testing.md, defect log D-xx)
and the student's decisions A-55..A-58. Each test fails if its defect comes back."""
import re

import pytest

from app.domain.state_machine import TransitionError
from app.extensions import db
from app.models import (Complaint, InboxItem, Notification, OtpCode, Provider, Request, Team, User, UserRole)
from app.services import transitions


def _code(user_id, channel):
    n = Notification.query.filter_by(user_id=user_id, channel=channel, template="otp").order_by(Notification.id.desc()).first()
    return re.search(r"(\d{6})", n.body).group(1)


VISITOR = dict(full_name="John Visitor Smith", beneficiary_type="visitor", id_number="X1234567", nationality="بريطاني",
               mobile="0559990001", email="john@example.com", password="Visit0r2026", password2="Visit0r2026")


# ---------------------------------------------------------------- FR-AUTH-01/04 (BUG-10): a visitor can open an account
def test_visitor_registers_and_activates_with_otp(client):
    r = client.post("/register", data=VISITOR)
    assert r.status_code == 302 and r.headers["Location"].endswith("/login/otp")
    u = User.query.filter_by(email="john@example.com").one()
    assert not u.is_active and u.profile.id_type == "passport" and u.profile.beneficiary_type == "visitor"
    assert client.post("/login/password", data={"email": "john@example.com", "password": "Visit0r2026"}).status_code == 401
    r = client.post("/login/otp", data={"code": _code(u.id, "sms")})
    assert r.status_code == 302 and "/b/" in r.headers["Location"]
    assert db.session.get(User, u.id).is_active
    assert client.get("/b/new").status_code in (200, 302)          # can start a complaint


@pytest.mark.parametrize("field,value", [("id_number", "12"), ("mobile", "12345"), ("password2", "different1"),
                                         ("email", "ahmed")])
def test_register_rejects_invalid_input(client, field, value):
    assert client.post("/register", data={**VISITOR, field: value}).status_code == 400
    assert User.query.filter_by(full_name=VISITOR["full_name"]).first() is None


def test_register_refuses_existing_account(client):
    ahmed = User.query.filter_by(mobile="0551284821").one()
    assert client.post("/register", data={**VISITOR, "mobile": ahmed.mobile}).status_code == 400


# ---------------------------------------------------------------- FR-AUTH-07: password recovery
def test_password_reset_by_email_code(client, user_with):
    u = user_with("researcher")
    client.post("/reset", data={"email": u.email})
    code = _code(u.id, "email")
    assert client.post("/reset", data={"step": "confirm", "code": "000000", "password": "NewPass2026"}).status_code == 400
    r = client.post("/reset", data={"step": "confirm", "code": code, "password": "NewPass2026"})
    assert r.status_code == 302
    assert client.post("/login/password", data={"email": u.email, "password": "NewPass2026"}).status_code == 302


def test_reset_does_not_reveal_accounts(client):
    r = client.post("/reset", data={"email": "nobody@example.com"})
    assert r.status_code == 200 and "إن كان البريد مسجلاً" in r.get_data(as_text=True)


# ---------------------------------------------------------------- FR-ADM-01 (BUG-11): the admin creates users and roles
def test_admin_creates_staff_user_with_roles(login, user_with):
    cl = login(user_with("admin"))
    team = Team.query.filter_by(kind="study").first()
    r = cl.post("/staff/admin/users", data={"op": "create", "full_name": "باحث جديد", "email": "new.r@cst.example",
                                            "kind": "staff", "roles": ["researcher"], "team_id": team.id})
    assert r.status_code == 302
    u = User.query.filter_by(email="new.r@cst.example").one()
    assert u.roles == ["researcher"] or set(u.roles) == {"researcher"}
    assert u.team_id == team.id and u.password_hash


def test_admin_cannot_create_researcher_without_team(login, user_with):
    cl = login(user_with("admin"))
    cl.post("/staff/admin/users", data={"op": "create", "full_name": "بلا فريق", "email": "x@cst.example",
                                        "kind": "staff", "roles": ["researcher"]})
    assert User.query.filter_by(email="x@cst.example").first() is None


def test_non_admin_cannot_manage_users(login, user_with):
    cl = login(user_with("lead"))
    assert cl.post("/staff/admin/users", data={"op": "create", "full_name": "x", "email": "y@cst.example",
                                               "kind": "staff", "roles": ["admin"]}).status_code == 403


# ---------------------------------------------------------------- FR-RPT-04: CSV export without identities
def test_csv_export_has_no_beneficiary_identity(login, user_with):
    cl = login(user_with("exec"))
    r = cl.get("/staff/export.csv")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    body = r.get_data(as_text=True)
    assert "CMP-2026-" in body and "أحمد" not in body and "1087654321" not in body


# ---------------------------------------------------------------- BUG-07: open redirect after login
@pytest.mark.parametrize("nxt", ["//evil.example/x", "/\\evil.example", "https://evil.example"])
def test_login_never_redirects_off_site(client, user_with, nxt):
    u = user_with("researcher")
    r = client.post(f"/login/password?next={nxt}", data={"email": u.email, "password": "Demo@1234"})
    assert r.status_code == 302 and "evil" not in r.headers["Location"]


# ---------------------------------------------------------------- BUG-02: only the addressed party answers a request
def test_provider_cannot_answer_a_request_to_a_department(app, user_with):
    r = Request.query.filter_by(target="dept", status="open").first()
    assert r is not None, "seed has an open request to a department"
    c = r.complaint
    prov = User.query.filter_by(provider_id=c.provider_id).first()
    with pytest.raises(TransitionError):
        transitions.apply(c, "respond_request", prov, "provider", {"request_id": r.id, "answers": {"1": "x"}})
    db.session.rollback()
    assert db.session.get(Request, r.id).status == "open"


def test_department_cannot_answer_another_departments_request(app):
    r = Request.query.filter_by(target="dept", status="open").first()
    other = User.query.join(UserRole).filter(UserRole.role == "dept", User.team_id != r.target_team_id).first()
    if other is None:
        pytest.skip("one department in the seed")
    with pytest.raises(TransitionError):
        transitions.apply(r.complaint, "respond_request", other, "dept", {"request_id": r.id, "answers": {"1": "x"}})


# ---------------------------------------------------------------- BUG-03: provider scope = own inbox items
def test_provider_sees_only_complaints_that_reached_its_inbox(login):
    for p in Provider.query.all():
        u = User.query.filter_by(provider_id=p.id).first()
        if u is None:
            continue
        cl = login(u)
        for c in Complaint.query.filter_by(provider_id=p.id):
            reached = InboxItem.query.filter_by(complaint_id=c.id, provider_id=p.id).first() is not None
            if not reached:
                assert cl.get(f"/p/c/{c.id}").status_code == 404, c.ref_no


# ---------------------------------------------------------------- BUG-04: dept and manager scopes
def test_department_sees_only_open_requests_to_it(login):
    for u in User.query.join(UserRole).filter(UserRole.role == "dept"):
        cl = login(u, "dept")
        for c in Complaint.query.all():
            mine = Request.query.filter_by(complaint_id=c.id, target="dept", target_team_id=u.team_id, status="open").first()
            code = cl.get(f"/staff/c/{c.id}").status_code
            assert (code == 200) == bool(mine and c.state == "awaiting_info"), (c.ref_no, code)


def test_manager_sees_only_escalated_complaints(login, user_with):
    from app.models import Escalation
    cl = login(user_with("manager"), "manager")
    for c in Complaint.query.all():
        esc = Escalation.query.filter_by(complaint_id=c.id, level="manager").first()
        if esc is None:
            assert cl.get(f"/staff/c/{c.id}").status_code == 403, c.ref_no


# ---------------------------------------------------------------- BUG-01: the lead can assign a researcher from the UI
def test_assign_researcher_is_enabled_for_the_lead(login):
    c = Complaint.query.filter_by(state="assigned").first()
    assert c is not None
    lead = db.session.get(User, c.team.lead_user_id)
    html = login(lead, "lead").get(f"/staff/c/{c.id}").get_data(as_text=True)
    assert "الباحث غير متاح" not in html
    assert "assign_researcher" in html


# ---------------------------------------------------------------- A-57: withdrawal with a reason, until the result
def test_withdraw_during_study_needs_a_reason_and_closes_open_items(login):
    c = Complaint.query.filter_by(state="awaiting_info").first()
    cl = login(c.beneficiary)
    cl.post(f"/b/c/{c.id}/act/withdraw", data={})
    assert db.session.get(Complaint, c.id).state == "awaiting_info"
    cl.post(f"/b/c/{c.id}/act/withdraw", data={"reason": "حُلّت المشكلة مع الشركة"})
    db.session.expire_all()
    assert db.session.get(Complaint, c.id).state == "withdrawn"
    assert Request.query.filter_by(complaint_id=c.id, status="open").count() == 0
    assert InboxItem.query.filter_by(complaint_id=c.id, status="open").count() == 0


def test_no_withdrawal_after_the_result(login):
    c = Complaint.query.filter(Complaint.state.in_(["pending_approval", "at_committee", "implementation"])).first()
    login(c.beneficiary).post(f"/b/c/{c.id}/act/withdraw", data={"reason": "x"})
    assert db.session.get(Complaint, c.id).state != "withdrawn"


# ---------------------------------------------------------------- A-55: a delegate never rejects alone
def test_delegate_cannot_reject(app):
    c = Complaint.query.filter_by(state="at_delegate").first()
    assert c is not None
    with pytest.raises(TransitionError):
        transitions.apply(c, "record_decision", c.delegate, "delegate", {"decision_type": "reject", "body": "x"})
    db.session.rollback()
    transitions.apply(c, "refer_to_committee", c.delegate, "delegate", {"reason": "أرى الرفض، فهو للجنة (A-55)"})
    assert c.state == "at_committee" and c.seen_by_committee


# ---------------------------------------------------------------- A-56: the provider is heard before a result
def test_result_needs_the_provider_heard_when_routed_direct(app):
    c = Complaint.query.filter_by(state="in_study").first()
    InboxItem.query.filter_by(complaint_id=c.id, kind="referral").delete()
    Request.query.filter_by(complaint_id=c.id, target="provider").delete()
    db.session.flush()
    with pytest.raises(TransitionError):
        transitions.apply(c, "submit_result", c.researcher, "researcher", {})


# ---------------------------------------------------------------- BUG-06: every model reason is accepted by the database
def test_every_triage_closing_reason_is_storable(app, user_with):
    from app.domain.guards import A04_REASONS
    triage = user_with("triage")
    for reason in sorted(A04_REASONS):
        c = Complaint.query.filter_by(state="submitted").first()
        if c is None:
            break
        transitions.apply(c, "open_triage", triage, "triage", {})
        transitions.apply(c, "close_at_triage", triage, "triage", {"reason": reason})
        assert db.session.get(Complaint, c.id).triage_reject_reason == reason


# ---------------------------------------------------------------- BUG-08: the API takes attachments like the portal
def test_api_referral_response_with_attachment(client):
    import io
    from app.models import Attachment
    mada = next(p for p in Provider.query.all() if p.name.startswith("مدى"))
    c = Complaint.query.filter_by(provider_id=mada.id, state="referred").first()
    r = client.post(f"/api/v1/referrals/{c.ref_no}/response", headers={"Authorization": "Bearer cms_demo_mada_0123456789abcdef"},
                    data={"outcome": "resolved", "body": "أُرجع المبلغ", "files": (io.BytesIO(b"%PDF-1.4\n%x\n"), "refund.pdf")},
                    content_type="multipart/form-data")
    assert r.status_code == 200, r.get_json()
    a = Attachment.query.filter_by(complaint_id=c.id, original_name="refund.pdf").one()
    assert a.source == "provider" and a.visibility == "all"
