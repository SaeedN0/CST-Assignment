"""Permissions on the server (NFR-04, A-11, A-38, A-47): scope, masking, API keys, file visibility."""
import hashlib

from app.extensions import db
from app.models import AuditLog, Attachment, Complaint, Provider, ProviderApiKey, User, UserRole

MADA_KEY = "cms_demo_mada_0123456789abcdef"


def provider_user(name_prefix):
    p = next(p for p in Provider.query.all() if p.name.startswith(name_prefix))
    return User.query.filter_by(provider_id=p.id).first(), p


def test_provider_cannot_see_another_providers_complaint(login):
    ofoq_user, _ = provider_user("أفق")
    _, mada = provider_user("مدى")
    c = Complaint.query.filter_by(provider_id=mada.id, state="referred").first()
    cl = login(ofoq_user)
    assert cl.get(f"/p/c/{c.id}").status_code == 404           # 404, not 403: existence is not revealed
    assert AuditLog.query.filter_by(complaint_id=c.id, action="access_denied").count() == 1


def test_provider_screens_never_show_identity(login):
    mada_user, mada = provider_user("مدى")
    cl = login(mada_user)
    for c in Complaint.query.filter_by(provider_id=mada.id).filter(Complaint.state.in_(["referred", "awaiting_info",
                                                                                        "implementation"])):
        r = cl.get(f"/p/c/{c.id}")
        if r.status_code != 200:
            continue
        html = r.get_data(as_text=True)
        prof = c.beneficiary.profile
        assert c.beneficiary.full_name not in html
        if prof:
            assert prof.id_number not in html
        if c.address_district:
            assert c.address_district not in html
        if c.evaluation and c.evaluation.explanation:
            assert c.evaluation.explanation not in html


def test_staff_out_of_scope_is_403(login, user_with):
    researcher = user_with("researcher")
    other = Complaint.query.filter(Complaint.researcher_id != researcher.id, Complaint.state == "in_study").first() \
        or Complaint.query.filter(Complaint.state == "submitted").first()
    cl = login(researcher, "researcher")
    assert cl.get(f"/staff/c/{other.id}").status_code == 403


def test_beneficiary_cannot_open_others_complaint(login):
    c = Complaint.query.filter(Complaint.state != "draft").first()
    other = User.query.join(UserRole).filter(UserRole.role == "beneficiary", User.id != c.beneficiary_id).first()
    assert login(other).get(f"/b/c/{c.id}").status_code == 404


def test_role_gate(login, user_with):
    triage = login(user_with("triage"), "triage")
    assert triage.get("/staff/admin/users").status_code == 403
    assert triage.get("/p/").status_code == 403
    exec_ = login(user_with("exec"), "exec")
    assert exec_.get("/staff/dashboard").status_code == 200
    c = Complaint.query.first()
    assert exec_.get(f"/staff/c/{c.id}").status_code == 403    # read-only aggregate role: no records


def test_dept_sees_question_not_identity(login, user_with):
    from app.models import Request
    r = Request.query.filter_by(target="dept", status="open").first()
    assert r is not None, "seed has an open clarification request"
    dept = User.query.join(UserRole).filter(UserRole.role == "dept", User.team_id == r.target_team_id).first()
    html = login(dept, "dept").get(f"/staff/c/{r.complaint_id}").get_data(as_text=True)
    assert r.questions[0].question in html
    assert r.complaint.beneficiary.full_name not in html


def test_api_auth_and_scope(client, app):
    assert client.get("/api/v1/inbox").status_code == 401
    assert client.get("/api/v1/inbox", headers={"Authorization": "Bearer nope"}).status_code == 401
    h = {"Authorization": f"Bearer {MADA_KEY}"}
    assert client.get("/api/v1/inbox", headers=h).status_code == 200
    _, ofoq = provider_user("أفق")
    foreign = Complaint.query.filter_by(provider_id=ofoq.id).filter(Complaint.ref_no.isnot(None)).first()
    assert client.get(f"/api/v1/complaints/{foreign.ref_no}", headers=h).status_code == 404
    assert client.get("/api/v1/complaints/CMP-0000-00000", headers=h).status_code == 404
    k = ProviderApiKey.query.filter_by(key_hash=hashlib.sha256(MADA_KEY.encode()).hexdigest()).one()
    from app.domain import clock as clk
    from app.extensions import db
    k.revoked_at = clk.now()
    db.session.commit()
    assert client.get("/api/v1/inbox", headers=h).status_code == 401


def test_api_rejects_action_in_wrong_state(client):
    _, mada = provider_user("مدى")
    c = Complaint.query.filter_by(provider_id=mada.id, state="implementation").first() \
        or Complaint.query.filter_by(provider_id=mada.id, state="closed").first()
    r = client.post(f"/api/v1/referrals/{c.ref_no}/response", headers={"Authorization": f"Bearer {MADA_KEY}"},
                    json={"outcome": "resolved", "body": "x"})
    assert r.status_code == 409                      # the state machine refuses; nothing changes
    assert db.session.get(Complaint, c.id).state == c.state


def test_internal_attachment_not_downloadable_by_provider(login, app):
    from app.extensions import db
    from app.services import files
    from werkzeug.datastructures import FileStorage
    import io
    mada_user, mada = provider_user("مدى")
    c = Complaint.query.filter_by(provider_id=mada.id, state="referred").first()
    a = files.save(c, FileStorage(io.BytesIO(b"%PDF-1.4 internal"), "memo.pdf"), user=None, source="staff",
                   visibility="internal")
    db.session.commit()
    cl = login(mada_user)
    assert cl.get(f"/b/file/{a.id}").status_code == 404
    a.visibility = "provider"
    db.session.commit()
    assert cl.get(f"/b/file/{a.id}").status_code == 200
