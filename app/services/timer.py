"""`flask sla tick`: warnings at 80%, timeout transitions, escalations (A-06, A-43, A-48).

Runs every 15 minutes in production (cron); in the demo it can be run by hand to "advance time"
with CMS_TODAY. Every step uses the same transaction path as user actions.
"""
from datetime import datetime

from ..domain import clock as clk
from ..domain.state_machine import MACHINE, TransitionError
from ..domain.suggest import suggest_reassignment
from ..extensions import db
from ..models import Complaint, Escalation, Request, SlaClock, User, UserRole
from . import sla, transitions
from .records import audit, emit
from .outbox import drain


def _users(role):
    return User.query.join(UserRole).filter(UserRole.role == role, User.is_active.is_(True)).all()


def _escalate(c: Complaint, k: SlaClock, now: datetime, spec: dict):
    to = spec.get("to")
    if to == "manager":
        cands = []
        if c.state in ("assigned", "in_study", "awaiting_info") and c.team_id:
            today = now.date()
            for u in User.query.filter_by(team_id=c.team_id, is_active=True):
                if u.has_role("researcher") and not u.on_leave(today):
                    load = Complaint.query.filter(Complaint.researcher_id == u.id,
                                                  Complaint.state.in_(["in_study", "awaiting_info"])).count()
                    cands.append((u.id, u.full_name, load))
        late = sla.calendar().workdays_between(k.due_at.date(), now.date())
        s = suggest_reassignment(c.ref_no, MACHINE.label(c.state), late, cands)
        sug = s.__dict__ if s else {"summary": f"الشكوى {c.ref_no} متأخرة في \"{MACHINE.label(c.state)}\".",
                                    "reason": "لا يوجد بديل متاح في الفريق: متابعة مع المالك الحالي.",
                                    "draft_message": f"نأمل متابعة الشكوى {c.ref_no} بشكل عاجل.", "user_id": None}
        for m in _users("manager"):
            db.session.add(Escalation(complaint_id=c.id, clock_id=k.id, level="manager", recipient_id=m.id,
                                      ai_suggestion=sug))
        recips = [u.id for u in _users("manager")]
    else:
        lead = db.session.get(User, c.team.lead_user_id) if c.team and c.team.lead_user_id else None
        recips = [lead.id] if lead else [u.id for u in _users("lead")]
        for uid in recips:
            db.session.add(Escalation(complaint_id=c.id, clock_id=k.id, level="manager", recipient_id=uid))
    audit(c.id, None, "system", "sla_breached", details={"clock": k.clock, "to": to})
    emit(c.id, "SlaBreached", {"ref": c.ref_no, "clock": k.clock, "template": "escalated", "user_ids": recips})


def tick(now: datetime | None = None) -> dict:
    now = now or clk.now()
    stats = {"warned": 0, "timeouts": 0, "escalated": 0, "exec": 0}
    running = SlaClock.query.filter(SlaClock.stopped_at.is_(None), SlaClock.paused_at.is_(None)).all()
    for k in running:
        c = k.complaint
        if c is None or c.state in ("closed", "withdrawn"):
            continue
        # 80% warning to the owner (A-06)
        if k.warned_at is None and now >= sla.due_soon_threshold(k) and now <= k.due_at:
            k.warned_at = now
            owner = c.researcher if c.state in ("in_study", "awaiting_info", "implementation") else None
            if c.state in ("awaiting_completion", "awaiting_evaluation"):
                owner = c.beneficiary
            emit(c.id, "SlaWarned", {"ref": c.ref_no, "clock": k.clock, "template": "sla_warn",
                                     "deadline": k.due_at.isoformat(), "user_ids": [owner.id] if owner else []})
            db.session.commit()
            stats["warned"] += 1
        if now <= k.due_at or k.breached_at:
            continue
        # per-request clock: T17t / T17ts (A-40)
        if k.request_id:
            r = db.session.get(Request, k.request_id)
            if r and r.status == "open" and c.state == "awaiting_info":
                try:
                    transitions.apply(c, "request_timeout", None, "system", {"request_id": r.id}, drain=False)
                    stats["timeouts"] += 1
                except TransitionError:
                    db.session.rollback()
            k.breached_at = now
            db.session.commit()
            continue
        spec = MACHINE.states[c.state].get("on_timeout") or {}
        clock_of_state = (MACHINE.states[c.state].get("sla") or {}).get("clock")
        if clock_of_state != k.clock:
            continue                                     # a stale clock of an earlier state
        if spec.get("type") == "transition":
            t = next(t for t in MACHINE.transitions if t.id == spec["transition"])
            try:
                transitions.apply(c, t.action, None, "system", {}, drain=False)
                stats["timeouts"] += 1
            except TransitionError:
                db.session.rollback()
        elif spec.get("type") == "escalate":
            k.breached_at = now
            _escalate(c, k, now, spec)
            db.session.commit()
            stats["escalated"] += 1
    # level 3: unanswered manager escalations go to the executive dashboard after 1 workday (A-48)
    cal = sla.calendar()
    for e in Escalation.query.filter_by(level="manager", outcome=None).all():
        if cal.workdays_between(e.created_at.date(), now.date()) >= 1 and not Escalation.query.filter_by(
                complaint_id=e.complaint_id, clock_id=e.clock_id, level="exec").first():
            db.session.add(Escalation(complaint_id=e.complaint_id, clock_id=e.clock_id, level="exec"))
            db.session.commit()
            stats["exec"] += 1
    drain()
    return stats
