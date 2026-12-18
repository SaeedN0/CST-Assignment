"""Outbox consumers (05-design D-05). Each consumer processes its own deliveries and retries alone.

notifications     -> Notification rows per the transition's `notify:` list (A-10: SMS/email simulated)
provider_adapter  -> for API providers, an outbound record in integration_log (webhooks are a future phase)
analytics         -> nothing to precompute: the dashboard aggregates live (06-database §4)
"""
from datetime import datetime

from ..domain import labels
from ..domain.state_machine import MACHINE
from ..domain import clock as clk
from ..extensions import db
from ..models import Complaint, EventDelivery, IntegrationLog, Notification, Request, User, UserRole
from ..web.filters import greg

BY_ID = {t.id: t for t in MACHINE.transitions}


def _role_users(role):
    return User.query.join(UserRole).filter(UserRole.role == role, User.is_active.is_(True)).all()


def recipients(role: str, c: Complaint, payload: dict) -> list[User]:
    if role == "beneficiary":
        return [c.beneficiary]
    if role == "provider":
        return User.query.filter_by(provider_id=c.provider_id, is_active=True).all()
    if role == "researcher":
        return [c.researcher] if c.researcher else []
    if role == "delegate":
        return [c.delegate] if c.delegate else []
    if role == "lead":
        if c.state in ("submitted", "triage", "awaiting_completion") or not c.team:   # lead of the triage team (A-43)
            from ..models import Team
            leads = [db.session.get(User, t.lead_user_id) for t in Team.query.filter_by(kind="triage") if t.lead_user_id]
            if leads:
                return leads
        if c.team and c.team.lead_user_id:
            return [db.session.get(User, c.team.lead_user_id)]
        return _role_users("lead")
    if role == "dept":
        team_id = payload.get("team_id")
        if not team_id and payload.get("request_id"):
            r = db.session.get(Request, payload["request_id"])
            team_id = r.target_team_id if r else None
        return User.query.filter_by(team_id=team_id, is_active=True).all() if team_id else []
    return _role_users(role)          # triage, committee, manager, exec


def _when_ok(cond: str | None, payload: dict) -> bool:
    if not cond:
        return True
    if "~" in cond:                                   # "list ~ value": the payload list contains value
        key, _, val = (p.strip() for p in cond.partition("~"))
        return val in (payload.get(key) or [])
    key, _, val = (p.strip() for p in cond.partition("=="))
    return str(payload.get(key)) == val


def notify(c: Complaint, template: str, users: list[User], payload: dict, event_id=None):
    ref = c.ref_no or ""
    deadline = payload.get("deadline")
    if not deadline:                                   # fall back to the complaint's running clock, never an empty date
        k = c.running_clock()
        deadline = k.due_at.isoformat() if k else None
    text = labels.TEMPLATES.get(template, template).format(
        ref=ref, deadline=greg(datetime.fromisoformat(deadline)) if deadline else "قريباً")
    for u in {u.id: u for u in users if u}.values():
        channels = ["in_app"]
        if u.kind == "beneficiary" and u.mobile:
            channels.append("sms")
        if u.email:
            channels.append("email")
        for ch in channels:
            exists = Notification.query.filter_by(event_id=event_id, user_id=u.id, channel=ch, template=template).first() \
                if event_id else None
            if not exists:
                db.session.add(Notification(user_id=u.id, complaint_id=c.id, event_id=event_id, template=template,
                                            channel=ch, body=text))


def _notifications(ev):
    c = db.session.get(Complaint, ev.complaint_id)
    t = BY_ID.get(ev.payload.get("transition"))
    if c is None:
        return
    if t is None:                     # SLA events carry their own template and recipients
        tpl = ev.payload.get("template")
        users = [db.session.get(User, uid) for uid in ev.payload.get("user_ids", [])]
        if tpl:
            notify(c, tpl, users, ev.payload, ev.id)
        return
    for role, template, when in t.notify:
        if _when_ok(when, ev.payload):
            notify(c, template, recipients(role, c, ev.payload), ev.payload, ev.id)


def _provider_adapter(ev):
    c = db.session.get(Complaint, ev.complaint_id)
    t = BY_ID.get(ev.payload.get("transition"))
    if c is None or t is None or c.provider.integration_mode != "api_portal":
        return
    if any(role == "provider" for role, _, _ in t.notify):
        db.session.add(IntegrationLog(provider_id=c.provider_id, direction="outbound", operation=f"event {ev.name}",
                                      complaint_id=c.id, status="ok", http_status=202, latency_ms=0))


CONSUMER_FN = {"notifications": _notifications, "provider_adapter": _provider_adapter, "analytics": lambda ev: None}


def drain(limit: int = 500) -> int:
    """Process pending deliveries. A failing consumer is retried on the next drain (flask outbox run)."""
    n = 0
    for d in EventDelivery.query.filter_by(status="pending").limit(limit).all():
        try:
            CONSUMER_FN[d.consumer](d.event)
            d.status, d.processed_at = "done", clk.now()
            db.session.commit()
        except Exception as exc:                            # isolate the failure to this delivery
            db.session.rollback()
            d = db.session.get(EventDelivery, (d.event_id, d.consumer))
            d.attempts += 1
            d.last_error = str(exc)[:500]
            d.status = "failed" if d.attempts >= 5 else "pending"
            db.session.commit()
        n += 1
    return n
