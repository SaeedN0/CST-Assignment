"""Audit trail (hash-chained, append-only) and domain events (transactional outbox).

Both are written inside the caller's transaction; nothing here commits (NFR-10).
"""
import hashlib
import json

from ..extensions import db
from ..models import AuditLog, DomainEvent, EventDelivery

CONSUMERS = ("notifications", "provider_adapter", "analytics")


def _hash(prev: str | None, payload: dict) -> str:
    raw = (prev or "") + json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def audit(complaint_id, actor_id, role, action, *, transition=None, from_state=None, to_state=None, details=None):
    """Append one row; each row carries the hash of the previous row of the same complaint."""
    prev = (db.session.query(AuditLog.row_hash).filter(AuditLog.complaint_id == complaint_id)
            .order_by(AuditLog.id.desc()).limit(1).scalar())
    payload = {"c": complaint_id, "u": actor_id, "r": role, "a": action, "t": transition,
               "f": from_state, "to": to_state, "d": details or {}}
    row = AuditLog(complaint_id=complaint_id, actor_user_id=actor_id, actor_role=role, action=action,
                   transition_id=transition, from_state=from_state, to_state=to_state, details=details or {},
                   prev_hash=prev, row_hash=_hash(prev, payload))
    db.session.add(row)
    db.session.flush()
    return row


def verify_chain(complaint_id) -> bool:
    prev = None
    for r in AuditLog.query.filter_by(complaint_id=complaint_id).order_by(AuditLog.id):
        payload = {"c": r.complaint_id, "u": r.actor_user_id, "r": r.actor_role, "a": r.action,
                   "t": r.transition_id, "f": r.from_state, "to": r.to_state, "d": r.details or {}}
        if r.prev_hash != prev or r.row_hash != _hash(prev, payload):
            return False
        prev = r.row_hash
    return True


def emit(complaint_id, name: str, payload: dict) -> DomainEvent:
    ev = DomainEvent(complaint_id=complaint_id, name=name, payload=payload)
    db.session.add(ev)
    db.session.flush()
    for c in CONSUMERS:
        db.session.add(EventDelivery(event_id=ev.id, consumer=c))
    return ev
