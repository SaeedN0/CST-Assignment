"""In-state actions (model.yaml `actions:`): they change records, never the state.

Same rules as transitions: the role must hold the action in the current state, the actor must be
inside the record scope (checked by the caller), and every action is audited in its transaction.
"""
from ..domain import clock as clk
from ..domain.state_machine import MACHINE, TransitionError
from ..extensions import db
from ..models import (Attachment, ClassificationSuggestion, DecisionAction, Escalation, Evidence, Message,
                      Request, Result, SlaClock, Survey, User)
from . import files, sla
from .outbox import drain, notify
from .records import audit


def _allowed(c, action, role) -> bool:
    return any(a["action"] == action and a["actor"] == role and c.state in a["states"]
               for a in MACHINE.raw.get("actions", []))


# Actions whose handler sends its own, more specific message; the others notify as model.yaml lists (W-09).
SELF_NOTIFYING = {"reassign", "reassign_escalated", "reject_evidence"}


def _notify_per_model(c, action, role, form):
    from .outbox import recipients
    spec = next((a for a in MACHINE.raw.get("actions", []) if a["action"] == action and a["actor"] == role
                 and c.state in a["states"]), {})
    payload = {"request_id": int(form["request_id"])} if str(form.get("request_id", "")).isdigit() else {}
    users = []
    for tok in spec.get("notify") or []:
        if tok == "state_owner":
            tok = MACHINE.states[c.state].get("owner")
        elif tok == "request_target" and payload:
            r = db.session.get(Request, payload["request_id"])
            tok = r.target if r else None
        if tok and tok not in ("system", "new_owner", "previous_owner", "beneficiary_if_date_changes"):
            users += recipients(tok, c, payload)
    if users:
        notify(c, f"act_{action}", users, payload)


def perform(c, action: str, user: User, role: str, form: dict, uploads=None) -> None:
    if not _allowed(c, action, role):
        raise TransitionError(f"'{role}' may not '{action}' in state '{c.state}'")
    now = clk.now()
    fn = globals().get(f"do_{action}")
    if fn is None:
        raise TransitionError("إجراء غير مدعوم في هذا الإصدار", code="unsupported")
    try:
        details = fn(c, user, form, uploads or [], now) or {}
        if action not in SELF_NOTIFYING:
            _notify_per_model(c, action, role, form)
        audit(c.id, user.id if user else None, role, action, details=details)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    drain()


# ---------------------------------------------------------------- beneficiary
def do_add_info(c, user, form, uploads, now):
    if form.get("note", "").strip():
        db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="message", visibility="all", body=form["note"].strip()))
    for f in uploads:
        files.save(c, f, user=user, source="beneficiary", visibility="all" if form.get("share") else "beneficiary")


def do_rate_satisfaction(c, user, form, uploads, now):
    if c.survey:
        raise TransitionError("سبق تقييم هذه الشكوى", code="form")
    rating = int(form.get("rating") or 0)
    if not 1 <= rating <= 5:
        raise TransitionError("اختر تقييماً من 1 إلى 5", code="form")
    db.session.add(Survey(complaint_id=c.id, rating=rating, needed_to_call=form.get("needed_to_call") == "1",
                          comment=(form.get("comment") or "").strip() or None))
    return {"rating": rating}


# ---------------------------------------------------------------- triage
def do_accept_ai_suggestion(c, user, form, uploads, now):
    s = ClassificationSuggestion.query.filter_by(complaint_id=c.id, outcome=None).first()
    if s:                                                  # A-18: applied only by this explicit human approval
        c.category_id = s.suggested_category_id
        c.team_id = s.suggested_team_id or c.team_id
        s.outcome, s.decided_by, s.decided_at = "accepted", user.id, now
    return {"suggestion": s.id if s else None}


def do_verify_report_manually(c, user, form, uploads, now):
    from datetime import date
    c.report_verification = "verified_manual"
    c.report_opened_on = date.fromisoformat(form["opened_on"]) if form.get("opened_on") else c.report_opened_on_claimed
    return {"opened_on": str(c.report_opened_on)}


# ---------------------------------------------------------------- lead / manager
def _reassign(c, new_id: int, now):
    u = db.session.get(User, new_id)
    if not u or not u.has_role("researcher") or u.on_leave(now.date()) or not u.is_active:
        raise TransitionError("الباحث غير متاح (إجازة أو حساب معطّل)", code="guard")
    old = c.researcher
    c.researcher_id = u.id
    notify(c, "assigned_to_you", [u], {})
    if old and old.id != u.id:                         # A-51: the previous owner is told too
        notify(c, "reassigned_away", [old], {})
    return {"from": old.id if old else None, "to": u.id}


def do_reassign(c, user, form, uploads, now):
    out = _reassign(c, int(form["researcher_id"]), now)
    for x in Escalation.query.filter_by(complaint_id=c.id, level="lead", outcome=None):   # the lead acted (A-58)
        x.outcome, x.decided_by, x.decided_at = "approved", user.id, now
    return out


def do_reassign_escalated(c, user, form, uploads, now):
    """A-48/A-59: at a delegate the manager moves the case to another delegate (a real change, the escalation ends).
    In "assigned" and "pending_approval" the team lead keeps the act (assignment, approval): the manager records a
    directive to the lead, the lead is told, and the escalation stays open until the lead acts (then it closes as
    resolved_by_owner) or reaches the executive dashboard."""
    from .records import emit
    e = Escalation.query.filter_by(id=int(form["escalation_id"]), complaint_id=c.id).one()
    suggested = (e.ai_suggestion or {}).get("user_id")
    chosen = int(form.get("researcher_id") or suggested or 0)
    outcome = "approved" if chosen == suggested else "modified"
    if c.state == "at_delegate":
        if not chosen or chosen == c.delegate_id:
            raise TransitionError("اختر عضواً مفوّضاً غير الحالي", code="form")
        details = {"from_delegate": c.delegate_id, "to_delegate": chosen}
        c.delegate_id = chosen
        for x in Escalation.query.filter_by(complaint_id=c.id, clock_id=e.clock_id, outcome=None):
            x.outcome, x.decided_by, x.decided_at = outcome, user.id, now
        emit(c.id, "EscalationRaised", {"ref": c.ref_no, "template": "new_delegated", "user_ids": [chosen]})
        return {"escalation": e.id, "outcome": outcome, **details}
    who = db.session.get(User, chosen).full_name if chosen else None
    body = "توجيه مدير الإدارة: " + ((f"الإسناد إلى {who}. " if who and c.state == "assigned" else "")
                                     + (form.get("note") or "يُرجى التصرف اليوم.").strip())
    db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="internal_note", visibility="internal", body=body))
    for x in Escalation.query.filter_by(complaint_id=c.id, clock_id=e.clock_id, outcome=None, level="manager"):
        x.decided_by, x.decided_at = user.id, now                  # directive given; still open until the lead acts
    lead = db.session.get(User, c.team.lead_user_id) if c.team and c.team.lead_user_id else None
    emit(c.id, "EscalationRaised", {"ref": c.ref_no, "template": "escalated", "user_ids": [lead.id] if lead else []})
    return {"escalation": e.id, "directive": body}


def do_follow_up_committee(c, user, form, uploads, now):
    for x in Escalation.query.filter_by(complaint_id=c.id, outcome=None):
        x.outcome, x.decided_by, x.decided_at = "approved", user.id, now
    db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="internal_note", visibility="internal",
                           body="متابعة مدير الإدارة مع اللجنة: " + (form.get("note") or "").strip()))


def do_follow_up_escalated(c, user, form, uploads, now):   # A-58: the manager follows up, the lead reassigns
    for x in Escalation.query.filter_by(complaint_id=c.id, outcome=None):
        x.outcome, x.decided_by, x.decided_at = "approved", user.id, now
    db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="internal_note", visibility="internal",
                           body="متابعة مدير الإدارة للتأخير: " + (form.get("note") or "").strip()))


# ---------------------------------------------------------------- researcher
def do_add_note(c, user, form, uploads, now):
    if not form.get("note", "").strip():
        raise TransitionError("اكتب نص الملاحظة", code="form")
    db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="internal_note", visibility="internal",
                           body=form["note"].strip()))


def do_add_document(c, user, form, uploads, now):
    if not uploads:
        raise TransitionError("اختر ملفاً", code="form")
    for f in uploads:
        files.save(c, f, user=user, source="staff", visibility=form.get("visibility") or "internal")


def do_set_visibility(c, user, form, uploads, now):
    a = Attachment.query.filter_by(id=int(form["attachment_id"]), complaint_id=c.id).one()
    if a.source == "dept":
        raise TransitionError("مرفقات الإدارات الداخلية داخلية دائماً", code="guard")
    old, a.visibility = a.visibility, form["visibility"]
    return {"attachment": a.id, "from": old, "to": a.visibility}


def do_save_result_draft(c, user, form, uploads, now):
    r = Result.query.filter_by(complaint_id=c.id, status="draft", author_id=user.id).first()
    if r is None:
        r = Result(complaint_id=c.id, author_id=user.id, summary="", facts="", analysis="", recommendation="",
                   proposed_type=form.get("proposed_type") or "accept_action")
        db.session.add(r)
    for f in ("summary", "facts", "analysis", "recommendation", "proposed_type"):
        if f in form:
            setattr(r, f, form[f])
    r.violation_referral = bool(form.get("violation_referral"))


def do_extend_request(c, user, form, uploads, now):
    r = Request.query.filter_by(id=int(form["request_id"]), complaint_id=c.id, status="open").one()
    if r.extended:
        raise TransitionError("سبق تمديد هذا الطلب مرة", code="limit")
    k = SlaClock.query.filter_by(request_id=r.id, stopped_at=None).one()
    k.due_at = sla.calendar().deadline_at(k.due_at, int(form.get("days") or 3))
    r.extended = True
    return {"request": r.id, "reason": form.get("reason", "")}


def _action_of(c, form) -> DecisionAction:
    return DecisionAction.query.filter_by(id=int(form["action_id"]), decision_id=c.decision.id).one()


def do_accept_evidence(c, user, form, uploads, now):
    a = _action_of(c, form)
    ev = a.evidence[-1] if a.evidence else None
    if ev is None:
        raise TransitionError("لم يُرفع دليل لهذا الإجراء بعد", code="guard")
    ev.verdict, ev.verified_by = "accepted", user.id
    a.status = "accepted"
    return {"action": a.id}


def do_reject_evidence(c, user, form, uploads, now):
    a = _action_of(c, form)
    ev = a.evidence[-1] if a.evidence else None
    if ev is None or not form.get("reason", "").strip():
        raise TransitionError("اكتب سبب رفض الدليل", code="form")
    ev.verdict, ev.verdict_reason, ev.verified_by = "rejected", form["reason"].strip(), user.id
    a.status, a.reject_count = "rejected", a.reject_count + 1
    notify(c, "evidence_rejected", User.query.filter_by(provider_id=c.provider_id).all(), {})
    return {"action": a.id, "reject_count": a.reject_count}


# ---------------------------------------------------------------- provider / dept / committee
def do_request_extension(c, user, form, uploads, now):
    r = Request.query.filter_by(id=int(form["request_id"]), complaint_id=c.id, status="open").one()
    db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="message", visibility="internal",
                           body=f"طلب {user.provider.name} تمديد مهلة {r.ref_no}: {form.get('reason', '').strip()}"))


def do_save_response_draft(c, user, form, uploads, now):   # provider saves answers without sending (P-04)
    r = Request.query.filter_by(id=int(form["request_id"]), complaint_id=c.id, status="open", target="provider").one()
    for q in r.questions:
        if str(q.seq) in (form.get("answers") or {}):
            q.answer = form["answers"][str(q.seq)]
    return {"request_id": r.id, "draft": True}


def do_upload_evidence(c, user, form, uploads, now):
    a = _action_of(c, form)
    if not uploads:
        raise TransitionError("أرفق ملف الدليل", code="form")
    for f in uploads:
        att = files.save(c, f, user=user, source="provider", visibility="internal")
        db.session.add(Evidence(decision_action_id=a.id, attachment_id=att.id, note=form.get("note")))
    a.status = "submitted"
    return {"action": a.id}


def do_forward_request(c, user, form, uploads, now):
    from ..models import Team
    r = Request.query.filter_by(id=int(form["request_id"]), complaint_id=c.id, status="open", target="dept").one()
    to = db.session.get(Team, int(form["team_id"]))
    if r.target_team_id != user.team_id:
        raise TransitionError("هذا الطلب ليس موجهاً لإدارتك", code="guard")
    if to is None or to.kind != "internal_dept" or to.id == r.target_team_id:
        raise TransitionError("اختر إدارة داخلية أخرى", code="form")
    old, r.target_team_id = r.target_team_id, to.id
    return {"request": r.id, "from_team": old, "to_team": r.target_team_id}


def do_schedule_session(c, user, form, uploads, now):
    from .transitions import _schedule
    _schedule(c, now)


def do_review_delegated_sample(c, user, form, uploads, now):
    db.session.add(Message(complaint_id=c.id, author_id=user.id, kind="internal_note", visibility="internal",
                           body="مراجعة عينة اللجنة: " + (form.get("note") or "تمت المراجعة دون ملاحظات")))


def do_download_decision(c, user, form, uploads, now):
    return {}
