"""SLA timer (A-06, A-48): warnings, timeouts through the state machine, escalation to the manager."""
from datetime import timedelta

from app.extensions import db
from app.models import AuditLog, Complaint, Escalation, Notification, SlaClock
from app.services.records import verify_chain
from app.services.timer import tick


def test_referral_timeout_moves_to_assigned_through_t11(app):
    k = SlaClock.query.filter_by(clock="referral", stopped_at=None).first()
    c = k.complaint
    assert c.state == "referred"
    stats = tick(k.due_at + timedelta(minutes=1))
    assert stats["timeouts"] >= 1
    assert db.session.get(Complaint, c.id).state == "assigned"
    last = AuditLog.query.filter_by(complaint_id=c.id).order_by(AuditLog.id.desc()).first()
    assert last.transition_id == "T11" and last.actor_user_id is None          # the system acted, and it is recorded
    assert verify_chain(c.id)


def test_warning_at_80_percent_once(app):
    from app.services import sla
    k = next(k for k in SlaClock.query.filter_by(clock="study", stopped_at=None, paused_at=None, warned_at=None)
             if k.complaint.state == "in_study")
    at = sla.due_soon_threshold(k) + timedelta(minutes=1)
    assert at < k.due_at
    from app.models import DomainEvent
    warned = lambda: DomainEvent.query.filter_by(complaint_id=k.complaint_id, name="SlaWarned").count()  # noqa: E731
    mine = lambda: Notification.query.filter_by(user_id=k.complaint.researcher_id).count()            # noqa: E731
    before = mine()
    tick(at)
    assert db.session.get(SlaClock, k.id).warned_at is not None
    assert warned() == 1 and mine() > before                     # the researcher is told
    tick(at + timedelta(minutes=5))
    assert warned() == 1                                          # once per clock


def test_study_overdue_escalates_lead_then_manager_not_reassigned(app):
    k = next(k for k in SlaClock.query.filter_by(clock="study", stopped_at=None, paused_at=None)
             if k.complaint.state == "in_study")
    c = k.complaint
    researcher = c.researcher_id
    tick(k.due_at + timedelta(minutes=1))
    # first rung: the team lead only (A-06/A-43); nothing reaches the manager yet
    assert Escalation.query.filter_by(complaint_id=c.id, level="lead").first() is not None
    assert Escalation.query.filter_by(complaint_id=c.id, level="manager").first() is None
    # second rung after one workday without action (A-58), with a suggestion; never the executive level
    tick(k.due_at + timedelta(days=4))
    e = Escalation.query.filter_by(complaint_id=c.id, level="manager").first()
    assert e is not None and e.outcome is None and e.ai_suggestion
    tick(k.due_at + timedelta(days=8))
    assert Escalation.query.filter_by(complaint_id=c.id, level="exec").first() is None
    c = db.session.get(Complaint, c.id)
    assert c.researcher_id == researcher                   # the machine suggests, never reassigns (A-48)


def test_escalation_ends_when_the_owner_acts(app):
    """BUG-21: the lead assigns after the escalation; it leaves the manager's list (it was shown as still late)."""
    from app.models import Complaint, Escalation, User
    from app.services import transitions
    c = Complaint.query.filter(Complaint.state == "assigned",
                               Complaint.id.in_(db.session.query(Escalation.complaint_id))).first()
    assert c is not None
    lead = db.session.get(User, c.team.lead_user_id)
    r = next(u for u in User.query.filter_by(team_id=c.team_id) if u.has_role("researcher"))
    transitions.apply(c, "assign_researcher", lead, "lead", {"researcher_id": r.id})
    assert Escalation.query.filter_by(complaint_id=c.id, outcome=None).count() == 0
    assert Escalation.query.filter_by(complaint_id=c.id, outcome="resolved_by_owner").count() > 0


def test_leave_start_tells_the_lead_once(app):
    """A-43: a researcher's leave starts; the lead is told once per case and the case shows as his to reassign."""
    from datetime import date
    from app.models import AuditLog, StaffLeave
    c = Complaint.query.filter_by(state="in_study").first()
    db.session.add(StaffLeave(user_id=c.researcher_id, starts_on=date(2020, 1, 1), ends_on=date(2099, 1, 1)))
    db.session.commit()
    from app.domain import clock
    tick(clock.now())
    tick(clock.now())
    assert AuditLog.query.filter_by(complaint_id=c.id, action="leave_reassign_needed").count() == 1
    assert db.session.get(Complaint, c.id).researcher_id is not None        # the system never reassigns by itself
