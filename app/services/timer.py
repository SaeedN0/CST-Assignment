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
    """One rung of the ladder in model.yaml (A-06, A-43, A-48, A-58): `to` is the level that receives it."""
    to = spec.get("to")
    if to == "manager":
        cands = []
        if c.state in ("assigned", "in_study", "awaiting_info", "at_delegate") and c.team_id:
            today = now.date()
            role = "delegate" if c.state == "at_delegate" else "researcher"
            busy = ["at_delegate"] if role == "delegate" else ["in_study", "awaiting_info"]
            pool = _users("delegate") if role == "delegate" else User.query.filter_by(team_id=c.team_id, is_active=True)
            for u in pool:
                if u.has_role(role) and not u.on_leave(today) and u.id not in (c.delegate_id, c.researcher_id):
                    col = Complaint.delegate_id if role == "delegate" else Complaint.researcher_id
                    load = Complaint.query.filter(col == u.id, Complaint.state.in_(busy)).count()
                    cands.append((u.id, u.full_name, load))
        late = sla.calendar().workdays_between(k.due_at.date(), now.date())
        s = suggest_reassignment(c.ref_no, MACHINE.label(c.state), late, cands)
        sug = s.__dict__ if s else {"summary": f"الشكوى {c.ref_no} متأخرة في \"{MACHINE.label(c.state)}\".",
                                    "reason": "لا يوجد بديل متاح: متابعة مع المالك الحالي.",
                                    "draft_message": f"نأمل متابعة الشكوى {c.ref_no} بشكل عاجل.", "user_id": None}
        recips = [m.id for m in _users("manager")]
        for uid in recips:
            db.session.add(Escalation(complaint_id=c.id, clock_id=k.id, level="manager", recipient_id=uid,
                                      ai_suggestion=sug, created_at=now))
    else:                                                # to == "lead": the team lead (A-43), never the manager directly
        lead = db.session.get(User, c.team.lead_user_id) if c.team and c.team.lead_user_id else None
        recips = [lead.id] if lead else [u.id for u in _users("lead")]
        for uid in recips:
            db.session.add(Escalation(complaint_id=c.id, clock_id=k.id, level="lead", recipient_id=uid, created_at=now))
        if spec.get("also") == "researcher" and c.researcher_id:
            recips = recips + [c.researcher_id]
    if spec.get("record") == "non_compliance":          # implementation deadline missed (A-42)
        audit(c.id, None, "system", "non_compliance_recorded", details={"due": k.due_at.isoformat()})
    audit(c.id, None, "system", "sla_breached", details={"clock": k.clock, "to": to})
    emit(c.id, "SlaBreached", {"ref": c.ref_no, "clock": k.clock, "template": "escalated", "user_ids": recips})


def _next_rungs(now: datetime, stats: dict):
    """Second and third rungs: an unanswered escalation moves up after `then.after_days` workdays,
    only while the complaint is still late in the same state (A-48, A-58)."""
    cal = sla.calendar()
    for e in Escalation.query.filter(Escalation.outcome.is_(None), Escalation.level.in_(["lead", "manager"])).all():
        c, k = e.complaint, e.clock
        if c is None or k is None or k.stopped_at is not None or c.state in ("closed", "withdrawn"):
            continue
        spec = MACHINE.states[c.state].get("on_timeout") or {}
        if (MACHINE.states[c.state].get("sla") or {}).get("clock") != k.clock:
            continue
        then = spec.get("then") or {}
        if spec.get("to") != e.level or not then:
            continue
        if cal.workdays_between(e.created_at.date(), now.date()) < then.get("after_days", 1):
            continue
        if Escalation.query.filter_by(complaint_id=c.id, clock_id=k.id, level=then["to"]).first():
            continue
        if then["to"] == "exec":                         # informational: shown on the executive dashboard
            db.session.add(Escalation(complaint_id=c.id, clock_id=k.id, level="exec", created_at=now))
            stats["exec"] += 1
        else:
            _escalate(c, k, now, {"to": then["to"]})
            stats["escalated"] += 1
        db.session.commit()


def tick(now: datetime | None = None) -> dict:
    now = now or clk.now()
    stats = {"warned": 0, "timeouts": 0, "escalated": 0, "exec": 0}
    running = SlaClock.query.filter(SlaClock.stopped_at.is_(None), SlaClock.paused_at.is_(None)).all()
    for k in running:
        try:
            _tick_clock(k, now, stats)
        except Exception as e:                    # one failing clock never stops the run (round-2)
            db.session.rollback()
            stats.setdefault("errors", []).append(f"clock {k.id}: {type(e).__name__}")
    _next_rungs(now, stats)
    _leave_rule(now, stats)
    drain()
    return stats


def _leave_rule(now: datetime, stats: dict):
    """A-43 (FR-TRG-08): when a researcher's leave starts, the team lead is told once per case to reassign it;
    the worklist marks it "needs you" until he does. The system never reassigns by itself."""
    from ..models import AuditLog
    today = now.date()
    for c in Complaint.query.filter(Complaint.state.in_(["in_study", "awaiting_info", "implementation"]),
                                    Complaint.researcher_id.isnot(None)).all():
        r = c.researcher
        leave = next((lv for lv in r.leaves if lv.starts_on <= today <= lv.ends_on), None) if r else None
        if leave is None:
            continue
        if any((x.details or {}).get("until") == leave.ends_on.isoformat() and (x.details or {}).get("researcher") == r.id
               for x in AuditLog.query.filter_by(complaint_id=c.id, action="leave_reassign_needed")):
            continue                                        # already told for this leave
        lead = db.session.get(User, c.team.lead_user_id) if c.team and c.team.lead_user_id else None
        audit(c.id, None, "system", "leave_reassign_needed", details={"researcher": r.id, "until": leave.ends_on.isoformat()})
        emit(c.id, "EscalationRaised", {"ref": c.ref_no, "template": "leave_reassign", "user_ids": [lead.id] if lead else []})
        db.session.commit()
        stats["leave"] = stats.get("leave", 0) + 1


def _tick_clock(k, now, stats):
    """One clock: 80% warning, timeout transition, or first escalation rung."""
    c = k.complaint
    if c is None or c.state in ("closed", "withdrawn"):
        return
    # 80% warning to the owner (A-06)
    if k.warned_at is None and now >= sla.due_soon_threshold(k) and now <= k.due_at:
        k.warned_at = now
        # the owner named in the model for this state (A-06); a request clock warns the party it is addressed to
        from .outbox import recipients
        owner_role = MACHINE.states[c.state].get("owner")
        payload = {}
        if k.request_id:
            r = db.session.get(Request, k.request_id)
            owner_role = r.target if r else owner_role
            payload = {"request_id": r.id} if r else {}
        users = recipients(owner_role, c, payload) if owner_role and owner_role != "system" else []
        emit(c.id, "SlaWarned", {"ref": c.ref_no, "clock": k.clock, "template": "sla_warn",
                                 "deadline": k.due_at.isoformat(), "user_ids": [u.id for u in users if u]})
        db.session.commit()
        stats["warned"] += 1
    if now <= k.due_at or k.breached_at:
        return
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
        return
    spec = MACHINE.states[c.state].get("on_timeout") or {}
    clock_of_state = (MACHINE.states[c.state].get("sla") or {}).get("clock")
    if clock_of_state != k.clock:
        return                                     # a stale clock of an earlier state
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
