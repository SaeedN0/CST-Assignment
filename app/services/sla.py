"""SLA clocks: start / stop / pause / resume on transitions, the view for templates, and tick().

Clocks are rows in sla_clocks (06-database DB-03). Deadlines are computed once with the
business-day calendar and stored, so the timer only compares dates (05-design D-06).
"""
from datetime import datetime, timedelta

from ..domain import clock as clk
from ..domain.calendar import BusinessCalendar
from ..domain.state_machine import MACHINE
from ..extensions import db
from ..models import Holiday, SlaClock, SlaPolicy

DEFAULT_WARN = 0.8


def calendar() -> BusinessCalendar:
    return BusinessCalendar({h.day for h in Holiday.query.all()})


def policy_days(clock: str, complexity: str | None = None) -> int:
    q = SlaPolicy.query.filter(SlaPolicy.clock == clock)
    row = (q.filter(SlaPolicy.complexity == complexity).order_by(SlaPolicy.valid_from.desc()).first()
           if complexity else None) or q.filter(SlaPolicy.complexity.is_(None)).order_by(SlaPolicy.valid_from.desc()).first()
    if row:
        return row.workdays
    for st in MACHINE.states.values():                     # fall back to the model's defaults
        sla = st.get("sla") or {}
        if sla.get("clock") == clock:
            return sla.get("days") or sla.get("days_by_complexity", {}).get(complexity or "medium", 5)
    return 5


def start(complaint, clock: str, now: datetime, days: int | None = None, request=None) -> SlaClock:
    n = days if days is not None else policy_days(clock, complaint.complexity)
    if request is None:
        stop(complaint, clock, now)                     # a restarted clock replaces the old one (T21)
    c = SlaClock(complaint_id=complaint.id, request_id=request.id if request else None, clock=clock,
                 started_at=now, due_at=calendar().deadline_at(now, n))
    db.session.add(c)
    db.session.flush()
    return c


def start_at(complaint, clock: str, now: datetime, due_day) -> SlaClock:
    c = SlaClock(complaint_id=complaint.id, clock=clock, started_at=now,
                 due_at=datetime.combine(due_day, datetime.max.time()).replace(microsecond=0))
    db.session.add(c)
    db.session.flush()
    return c


def _running(complaint, clock):
    return (SlaClock.query.filter_by(complaint_id=complaint.id, clock=clock, request_id=None, stopped_at=None)
            .order_by(SlaClock.id.desc()).first())


def stop(complaint, clock: str, now: datetime):
    c = _running(complaint, clock)
    if c:
        c.stopped_at = now


def pause(complaint, clock: str, now: datetime):
    c = _running(complaint, clock)
    if c and not c.paused_at:
        c.paused_at = now


def resume(complaint, clock: str, now: datetime):
    """A-29: the paused clock continues; its deadline moves by the workdays spent paused."""
    c = _running(complaint, clock)
    if c and c.paused_at:
        c.due_at = calendar().extend(c.due_at, c.paused_at.date(), now.date())
        c.paused_at = None


def apply_effects(complaint, effects: dict, now: datetime) -> SlaClock | None:
    """Apply a transition's `sla:` block. Order matters: stop/pause before start/resume."""
    started = None
    if "stop" in effects:
        for clk in effects["stop"] if isinstance(effects["stop"], list) else [effects["stop"]]:
            stop(complaint, clk, now)
    if "pause" in effects:
        pause(complaint, effects["pause"], now)
    if "resume" in effects:
        resume(complaint, effects["resume"], now)
        started = _running(complaint, effects["resume"])
    if "start" in effects:
        if effects["start"] == "implementation":
            due = complaint.decision.implementation_due if complaint.decision else None
            started = start_at(complaint, "implementation", now, due) if due else None
        else:
            started = start(complaint, effects["start"], now, days=effects.get("start_days"))
    if "continue" in effects:
        started = started or _running(complaint, effects["continue"])
    return started


# ---------------------------------------------------------------- view for templates
def days_ar(n: int, genitive: bool = False) -> str:
    """Arabic number agreement for working days: يوم عمل · يوما عمل · 3–10 أيام عمل · 11+ يوم عمل."""
    return "يوم عمل" if n == 1 else ("يومي عمل" if genitive else "يوما عمل") if n == 2 else f"{n} أيام عمل" if 3 <= n <= 10 else f"{n} يوم عمل"


def sla_view(c: SlaClock | None) -> dict | None:
    """Text + business days + bar + status; never colour alone (WCAG 1.4.1)."""
    if c is None:
        return None
    now = clk.now()
    cal = calendar()
    total = max(1, cal.workdays_between(c.started_at.date(), c.due_at.date()))
    if c.paused_at:
        left = cal.workdays_between(c.paused_at.date(), c.due_at.date())
        return dict(status="paused", text=f"متوقفة مؤقتاً · متبقٍ {days_ar(left)}", due=c.due_at,
                    pct=int(100 * left / total), icon="pause")
    if c.stopped_at:
        return dict(status="ok", text="انتهت المرحلة", due=c.due_at, pct=100, icon="check")
    if now > c.due_at:
        late = cal.workdays_between(c.due_at.date(), now.date())
        return dict(status="late", text=f"متجاوزة بـ {days_ar(late, genitive=True)}" if late else "انتهت اليوم",
                    due=c.due_at, pct=100, icon="alert")
    left = cal.workdays_between(now.date(), c.due_at.date())
    used = 1 - left / total
    status = "warn" if used >= DEFAULT_WARN or left <= 1 else "ok"
    text = "تنتهي اليوم" if left == 0 else f"متبقٍ {days_ar(left)}"
    return dict(status=status, text=text, due=c.due_at, pct=max(5, int(100 * left / total)), icon="clock")


def due_soon_threshold(c: SlaClock) -> datetime:
    """The 80% point (A-06)."""
    span = c.due_at - c.started_at
    return c.started_at + timedelta(seconds=span.total_seconds() * DEFAULT_WARN)
