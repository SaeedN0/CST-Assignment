"""Authorization layers 2-3 (05-design §5.1): role and record scope, read from model.yaml `access:`.

Layer 4 (is the action allowed in this state) is the state machine; layer 5 (which fields) is
fields.py and the provider view.
"""
from flask import abort, session
from flask_login import current_user
from sqlalchemy import exists, or_

from ..domain.state_machine import MACHINE
from ..extensions import db
from ..models import Complaint, Decision, Escalation, InboxItem, Request, User, UserRole

ACCESS = MACHINE.raw["access"]
STAFF_ROLES = ["triage", "lead", "researcher", "dept", "committee", "delegate", "manager", "exec", "admin"]


def active_role(user=None) -> str | None:
    user = user or current_user
    if not getattr(user, "is_authenticated", False):
        return None
    roles = user.roles
    r = session.get("role")
    if r in roles:
        return r
    for cand in ["beneficiary", "provider"] + STAFF_ROLES:
        if cand in roles:
            return cand
    return None


def states_for(role: str) -> list[str]:
    st = ACCESS.get(role, {}).get("states", [])
    return list(MACHINE.states) if st == "all" else st


def scope_query(user: User, role: str):
    """Complaints this user may see in this role (layer 3). Applied to every list and lookup."""
    q = Complaint.query
    states = states_for(role)
    if role == "beneficiary":
        return q.filter(Complaint.beneficiary_id == user.id)
    if role == "provider":
        # own_inbox_items: only complaints that reached this provider's inbox (referral, request or decision)
        return q.filter(Complaint.provider_id == user.provider_id, Complaint.state.in_(states),
                        exists().where((InboxItem.complaint_id == Complaint.id) & (InboxItem.provider_id == user.provider_id)))
    if role == "dept":
        # own_requests: only while a request to this department is open (states: awaiting_info)
        return q.filter(Complaint.state.in_(states),
                        exists().where((Request.complaint_id == Complaint.id) & (Request.target == "dept")
                                       & (Request.target_team_id == user.team_id) & (Request.status == "open")))
    if role == "triage":
        return q.filter(Complaint.state.in_(states))
    if role == "lead":
        conds = [Complaint.team_id == user.team_id]
        if user.team is not None and user.team.kind == "triage":      # lead of the triage team (A-43)
            conds.append(Complaint.state.in_(["submitted", "triage"]))
        return q.filter(Complaint.state.in_(states), or_(*conds))
    if role == "researcher":
        return q.filter(Complaint.researcher_id == user.id, Complaint.state.in_(states))
    if role == "committee":
        sampled = exists().where((Decision.complaint_id == Complaint.id) & (Decision.sampled_for_review.is_(True)))
        return q.filter(or_(Complaint.state.in_(["at_committee"]), Complaint.seen_by_committee.is_(True), sampled))   # A-50 sample
    if role == "delegate":
        return q.filter(Complaint.delegate_id == user.id)
    if role == "manager":                             # escalated_in_department (A-48, A-58)
        return q.filter(Complaint.state.in_(states),
                        exists().where((Escalation.complaint_id == Complaint.id) & (Escalation.level == "manager")))
    return q.filter(db.false())                       # exec, admin: no complaint records


def get_complaint_or_deny(complaint_id: int, user, role: str) -> Complaint:
    """404 for providers (do not reveal another provider's complaint), 403 for staff (NFR-04)."""
    c = scope_query(user, role).filter(Complaint.id == complaint_id).first()
    if c is None:
        exists_at_all = db.session.get(Complaint, complaint_id) is not None
        from .records import audit
        if exists_at_all:
            audit(complaint_id, user.id, role, "access_denied", details={"reason": "out_of_scope"})
            db.session.commit()
        abort(404 if role in ("provider", "beneficiary") or not exists_at_all else 403)
    return c


def users_with_role(role: str):
    return User.query.join(UserRole).filter(UserRole.role == role, User.is_active.is_(True)).all()
