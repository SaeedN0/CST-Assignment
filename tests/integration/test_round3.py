"""Round 3 (docs/process/review-plan-3.md): the simplified complaint wizard (A-60) and launch-simulation findings."""
from app.models import Complaint, Provider


def _start(client):
    client.post("/login/nafath", data={"national_id": "1087654321", "confirmed": "1"})
    mada = next(p for p in Provider.query.all() if p.name.startswith("مدى"))
    r = client.post("/b/new", data={"provider_id": mada.id})             # one question: the company, no sector
    assert r.status_code == 302 and "/step/report" in r.headers["Location"]
    cid = int(r.headers["Location"].split("/c/")[1].split("/")[0])
    client.post(f"/b/c/{cid}/step/report", data={"report_no": "MD-7781240", "service_number": "0551284821"})
    return cid


def test_first_step_asks_only_for_the_company(client):
    client.post("/login/nafath", data={"national_id": "1087654321", "confirmed": "1"})
    page = client.get("/b/new").get_data(as_text=True)
    assert 'name="sector"' not in page and 'name="provider_id"' in page
    assert client.post("/b/new", data={"provider_id": "x"}).status_code == 400          # no 500 on a bad id


def test_not_sure_category_and_no_title_still_submit(client):
    cid = _start(client)
    page = client.get(f"/b/c/{cid}/step/details").get_data(as_text=True)
    assert "لست متأكداً" in page and " checked" not in page.split("لست متأكداً")[0].split("اختر الأقرب")[1]  # nothing preselected
    desc = "انقطعت الخدمة عندي ثلاثة أيام ولم تحل الشركة المشكلة رغم البلاغ."
    r = client.post(f"/b/c/{cid}/step/details", data={"beneficiary_category_id": "", "description": desc})
    assert r.status_code == 302 and "/step/attachments" in r.headers["Location"]
    from app.extensions import db
    c = db.session.get(Complaint, cid)
    assert c.beneficiary_category_id is None and c.subject and desc.startswith(c.subject)
    client.post(f"/b/c/{cid}/step/attachments", data={"do": "next"})
    review = client.get(f"/b/c/{cid}/step/review").get_data(as_text=True)
    assert "يحدده موظف الهيئة" in review
    client.post(f"/b/c/{cid}/step/review", data={"declaration": "1"})
    from app.extensions import db
    db.session.expire_all()
    assert db.session.get(Complaint, cid).state == "submitted"


def test_completion_timeout_closes_the_completion_request(app, user_with):
    """BUG-41, found by the launch simulation: T05 closed the case but left its completion request open."""
    from datetime import timedelta
    from app.extensions import db
    from app.models import Request, SlaClock
    from app.services import transitions
    from app.services.timer import tick
    c = Complaint.query.filter_by(state="triage").first() or Complaint.query.filter_by(state="submitted").first()
    tri = user_with("triage")
    if c.state == "submitted":
        transitions.apply(c, "open_triage", tri, "triage")
    transitions.apply(c, "request_completion", tri, "triage", {"note": "أرفق الفاتورة."})
    k = SlaClock.query.filter_by(complaint_id=c.id, clock="completion", stopped_at=None).one()
    tick(k.due_at + timedelta(minutes=1))
    db.session.expire_all()
    assert db.session.get(Complaint, c.id).state == "closed"
    assert Request.query.filter_by(complaint_id=c.id, status="open").count() == 0
