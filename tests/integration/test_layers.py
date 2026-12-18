"""Each protection layer tested on its own, so a defect in one layer is not hidden by another
(the external review's mutants M05, M07, M10, M16, M19, M22 passed because a second layer still answered 404)."""
import pytest

from app.domain.state_machine import TransitionError
from app.extensions import db
from app.models import Attachment, AuditLog, Complaint, InboxItem, Request, User, UserRole
from app.services import actions as in_state
from app.services import transitions
from app.services.access import scope_query


def users(role):
    return User.query.join(UserRole).filter(UserRole.role == role, User.is_active.is_(True)).all()


def test_scope_layer_provider_only_own_inbox(app):                        # M05, M22
    triage = users("triage")[0]
    never = Complaint.query.filter_by(state="submitted").first()       # closed at triage: never reached the provider
    transitions.apply(never, "open_triage", triage, "triage", {})
    transitions.apply(never, "close_at_triage", triage, "triage", {"reason": "out_of_scope"})
    prov = User.query.filter_by(provider_id=never.provider_id).first()
    assert scope_query(prov, "provider").filter(Complaint.id == never.id).first() is None
    for u in users("provider"):
        for c in scope_query(u, "provider"):
            assert c.provider_id == u.provider_id
            assert InboxItem.query.filter_by(complaint_id=c.id, provider_id=u.provider_id).first() is not None


def test_scope_layer_researcher_only_assigned(app):                       # M10
    for u in users("researcher"):
        assert all(c.researcher_id == u.id for c in scope_query(u, "researcher"))


def test_scope_layer_beneficiary_only_own(app):
    for u in User.query.filter_by(kind="beneficiary").limit(10):
        assert all(c.beneficiary_id == u.id for c in scope_query(u, "beneficiary"))


def test_in_state_action_refused_for_wrong_role(app):                     # M07
    c = Complaint.query.filter_by(state="in_study").first()
    prov = User.query.filter_by(provider_id=c.provider_id).first()
    with pytest.raises(TransitionError):
        in_state.perform(c, "add_note", prov, "provider", {"note": "x"})
    with pytest.raises(TransitionError):
        in_state.perform(c, "add_note", c.beneficiary, "beneficiary", {"note": "x"})


def test_department_files_stay_internal(app):                              # M16, A-30
    c = Complaint.query.filter_by(state="in_study").first()
    a = Attachment(complaint_id=c.id, source="dept", original_name="مذكرة.pdf", stored_name="dept-test", mime_type="application/pdf",
                   size_bytes=10, sha256="0" * 64, visibility="internal")
    db.session.add(a)
    db.session.commit()
    with pytest.raises(TransitionError):
        in_state.perform(c, "set_visibility", c.researcher, "researcher", {"attachment_id": a.id, "visibility": "all"})
    db.session.rollback()
    assert db.session.get(Attachment, a.id).visibility == "internal"


def test_transition_and_its_follow_up_are_one_transaction(app, monkeypatch):   # M19, NFR-10
    c = Complaint.query.filter_by(state="at_committee").first()
    before = AuditLog.query.filter_by(complaint_id=c.id).count()

    def broken(state):
        raise RuntimeError("follow-up step failed")
    monkeypatch.setattr(transitions.MACHINE, "autos", broken)
    committee = users("committee")[0]
    with pytest.raises(RuntimeError):
        transitions.apply(c, "record_decision", committee, "committee",
                          {"decision_type": "accept_action", "body": "قرار", "actions": ["إرجاع المبلغ"]})
    db.session.expire_all()
    assert db.session.get(Complaint, c.id).state == "at_committee"
    assert AuditLog.query.filter_by(complaint_id=c.id).count() == before
