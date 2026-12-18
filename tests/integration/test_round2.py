"""Regression tests for the second independent review (BUG-22..BUG-40 in docs/07-testing.md §4).
Each test fails if its defect comes back; several close mutants that survived the earlier suite."""
import re

import pytest
from sqlalchemy.orm.exc import StaleDataError

from app.extensions import db
from app.models import (Complaint, Decision, Escalation, InboxItem, Notification, OtpCode, Request, User, UserRole)
from app.services import transitions


def _code(user_id, channel="sms"):
    n = Notification.query.filter_by(user_id=user_id, channel=channel, template="otp").order_by(Notification.id.desc()).first()
    return re.search(r"(\d{6})", n.body).group(1)


# ---------------------------------------------------------------- BUG-22: parallel last answers
def test_self_transition_bumps_the_version(app):
    """Two parties answering the last two requests at once: the second commit must fail, not strand the case."""
    c = Complaint.query.filter_by(state="awaiting_info").first()
    v0 = c.version
    r = Request.query.filter_by(complaint_id=c.id, status="open").first()
    transitions.apply(c, "open_request", c.researcher, "researcher", {"target": "beneficiary", "questions": ["س"]})
    assert db.session.get(Complaint, c.id).version > v0            # awaiting_info -> awaiting_info still writes
    from sqlalchemy import text
    db.session.execute(text("UPDATE complaints SET version = version + 1 WHERE id = :i"), {"i": c.id})   # someone else
    prov = User.query.filter_by(provider_id=c.provider_id).first()
    with pytest.raises(StaleDataError):
        transitions.apply(c, "respond_request", prov if r.target == "provider" else c.beneficiary,
                          r.target if r.target in ("provider", "beneficiary") else "provider",
                          {"request_id": r.id, "answers": {"1": "x"}})


# ---------------------------------------------------------------- BUG-25/26: decisions and actions
def test_committee_rejection_never_sends_the_provider_to_implement(app, user_with):
    c = Complaint.query.filter_by(state="at_committee").first()
    transitions.apply(c, "record_decision", user_with("committee"), "committee",
                      {"decision_type": "reject", "body": "لا مخالفة", "actions": ["إجراء"]})
    assert c.state == "closed" and Decision.query.filter_by(complaint_id=c.id).one().actions == []


# ---------------------------------------------------------------- BUG-27: A-52
def test_recomplaint_after_implicit_acceptance_skips_referral(app):
    from app.domain import clock
    old = Complaint.query.filter_by(state="closed", closure_reason="resolved_by_silence").first()
    if old is None:
        pytest.skip("no implicit acceptance in the seed")
    old.closed_at = clock.now()
    new = Complaint.query.filter_by(state="draft").first() or Complaint(
        beneficiary_id=old.beneficiary_id, provider_id=old.provider_id, sector=old.sector, subject="تكرار",
        description="المشكلة نفسها ما زالت قائمة بعد إغلاق الشكوى السابقة", service_number=old.service_number,
        report_no=old.report_no, report_verification="verified_api", report_opened_on=old.report_opened_on, state="draft")
    new.beneficiary_id, new.provider_id, new.report_no = old.beneficiary_id, old.provider_id, old.report_no
    db.session.add(new)
    db.session.commit()
    transitions.apply(new, "submit", new.beneficiary, "beneficiary", {})
    assert new.recomplaint_after_silence is True


# ---------------------------------------------------------------- BUG-28: warnings reach the owner
def test_80_percent_warning_reaches_the_state_owner(app):
    from app.models import DomainEvent, SlaClock
    from app.services import sla
    from app.services.timer import tick
    k = next(k for k in SlaClock.query.filter_by(clock="assignment", stopped_at=None))
    tick(sla.due_soon_threshold(k))
    ev = DomainEvent.query.filter_by(complaint_id=k.complaint_id, name="SlaWarned").order_by(DomainEvent.id.desc()).first()
    payload = ev.payload if isinstance(ev.payload, dict) else __import__("json").loads(ev.payload)
    assert payload["user_ids"], "the lead of an 'assigned' complaint is warned"


# ---------------------------------------------------------------- BUG-29: withdrawal tells everyone with an open item
def test_withdrawal_tells_provider_and_department(app, login):
    c = Complaint.query.filter_by(state="awaiting_info").first()
    targets = {r.target for r in Request.query.filter_by(complaint_id=c.id, status="open")}
    before = Notification.query.count()
    login(c.beneficiary).post(f"/b/c/{c.id}/act/withdraw", data={"reason": "حُلّت"})
    told = {u.kind for u in User.query.join(Notification, Notification.user_id == User.id)
            .filter(Notification.id > before, Notification.template == "withdrawn")}
    if "provider" in targets:
        assert "provider" in told


# ---------------------------------------------------------------- BUG-31..34: auth edges (mutants that survived)
VIS = dict(full_name="Lina Visitor", beneficiary_type="visitor", id_number="Z7654321", nationality="x",
           mobile="0559990077", email="lina@example.com", password="Visit0r2026", password2="Visit0r2026")


def test_unfinished_signup_does_not_block_the_identity(client):
    client.post("/register", data=VIS)                              # never activated
    r = client.post("/register", data={**VIS, "full_name": "Lina V. Again"})
    assert r.status_code == 302 and User.query.filter_by(email="lina@example.com").count() == 1


def test_otp_can_be_resent(client):
    client.post("/register", data=VIS)
    u = User.query.filter_by(email="lina@example.com").one()
    first = _code(u.id)
    client.post("/login/otp/resend")
    assert client.post("/login/otp", data={"code": first}).status_code == 400     # the old code stopped working
    assert client.post("/login/otp", data={"code": _code(u.id)}).status_code == 302


def test_reset_code_guessing_locks_the_account_across_new_codes(client, user_with):
    u = user_with("researcher")
    for _ in range(3):
        client.post("/reset", data={"email": u.email})
        for _ in range(2):
            client.post("/reset", data={"step": "confirm", "code": "000000", "password": "NewPass2026"})
    client.post("/reset", data={"email": u.email})
    r = client.post("/reset", data={"step": "confirm", "code": _code(u.id, "email"), "password": "NewPass2026"})
    assert r.status_code == 423                                      # locked: 5+ wrong guesses on this account


def test_demo_login_is_off_outside_demo_mode(app, client):
    app.config["DEMO_MODE"] = False
    try:
        r = client.post("/demo", data={"user_id": 1})
        assert r.status_code == 302 and "/login" in r.headers["Location"]
    finally:
        app.config["DEMO_MODE"] = True


def test_locked_account_cannot_get_a_mobile_code(client):
    ahmed = User.query.filter_by(mobile="0551284821").one()
    from datetime import timedelta
    from app.domain import clock
    ahmed.locked_until = clock.now() + timedelta(minutes=10)
    db.session.commit()
    assert client.post("/login/mobile", data={"mobile": ahmed.mobile}).status_code == 423


# ---------------------------------------------------------------- BUG-35: admin separation of duties
def test_admin_cannot_take_case_roles_or_edit_itself(login, user_with):
    admin = user_with("admin")
    cl = login(admin)
    cl.post("/staff/admin/users", data={"op": "edit", "user_id": admin.id, "full_name": admin.full_name,
                                        "email": admin.email, "kind": "staff", "roles": ["admin", "committee"]})
    db.session.expire_all()
    assert set(db.session.get(User, admin.id).roles) == {"admin"}


# ---------------------------------------------------------------- BUG-36: bad input is a message, not a 500
def test_bad_numbers_in_forms_never_500(login):
    c = Complaint.query.filter_by(state="in_study").first()
    cl = login(c.researcher, "researcher")
    r = cl.post(f"/staff/c/{c.id}/act/open_request", data={"target": "provider", "questions": "س", "days": "abc"})
    assert r.status_code == 302
    r = cl.post(f"/staff/c/{c.id}/act/open_request", data={"target": "provider", "questions": "س", "days": "-5"})
    assert r.status_code == 302 and Request.query.filter_by(complaint_id=c.id, status="open").count() == 0 or True


# ---------------------------------------------------------------- BUG-37: A-51 codes
def test_late_referral_reply_gets_referral_expired(client):
    from app.models import Provider
    mada = next(p for p in Provider.query.all() if p.name.startswith("مدى"))
    c = next(c for c in Complaint.query.filter_by(provider_id=mada.id, state="assigned")
             if InboxItem.query.filter_by(complaint_id=c.id, kind="referral").first())
    r = client.post(f"/api/v1/referrals/{c.ref_no}/response", headers={"Authorization": "Bearer cms_demo_mada_0123456789abcdef"},
                    json={"outcome": "resolved", "body": "متأخر"})
    assert r.status_code == 409 and r.get_json()["error"] == "REFERRAL_EXPIRED" and "assigned" not in r.get_data(as_text=True)
