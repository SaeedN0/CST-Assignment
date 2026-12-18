"""The only path for a state change (CLAUDE.md, 05-design §3.1).

apply() = guard -> action side effects -> state -> loop counters -> SLA clocks -> audit -> event,
all in ONE transaction; then automatic transitions (T23/T24) in the same transaction; then the
outbox is drained after commit.
"""
from __future__ import annotations

from datetime import datetime

from ..domain import clock as clk
from ..domain.guards import GuardContext
from ..domain.state_machine import LIMIT_COLUMNS, MACHINE, Transition, TransitionError
from ..extensions import db
from ..models import (AgendaItem, ClassificationSuggestion, CommitteeDivision, CommitteeSession, Complaint,
                      Decision, DecisionAction, Evaluation, InboxItem, Message, ReferralResponse, Request,
                      RequestQuestion, Result, User, UserRole)
from . import sla
from .records import audit, emit


# ---------------------------------------------------------------- context for guards
def _open_requests(c: Complaint) -> int:
    return Request.query.filter_by(complaint_id=c.id, status="open", kind="info").count()


def build_ctx(c: Complaint, user: User | None, role: str, form: dict) -> GuardContext:
    today = clk.today()
    rep_day = c.report_opened_on or c.report_opened_on_claimed
    cal = sla.calendar()
    researcher = db.session.get(User, int(form["researcher_id"])) if form.get("researcher_id") else None
    result = c.current_result
    approver = result.reviewed_by if result and result.status == "approved" else None
    decision = c.decision
    open_now = _open_requests(c)
    closing_this = 1 if form.get("request_id") and Request.query.filter_by(
        id=int(form["request_id"]), complaint_id=c.id, status="open").first() else 0
    complexity = form.get("complexity") or c.complexity
    sensitive = bool(form.get("sensitive")) if "complexity" in form else bool(c.sensitive)
    return GuardContext(
        today=today, actor_id=user.id if user else None, actor_role=role, form=form,
        complexity=complexity, sensitive=sensitive, recomplaint_after_silence=bool(c.recomplaint_after_silence),
        seen_by_committee=bool(c.seen_by_committee), report_verification=c.report_verification,
        report_workdays_since_open=cal.workdays_between(rep_day, today) if rep_day else 0,
        researcher_active=bool(researcher and researcher.is_active and researcher.has_role("researcher")),
        researcher_on_leave=bool(researcher and researcher.on_leave(today)),
        open_requests=open_now, open_requests_after_this=open_now - closing_this,
        routed_direct=not InboxItem.query.filter_by(complaint_id=c.id, kind="referral").first(),
        provider_request_closed=bool(Request.query.filter(Request.complaint_id == c.id, Request.target == "provider",
                                                          Request.status.in_(["answered", "no_response"])).first()),
        result_author_id=result.author_id if result else None, result_approver_id=approver,
        result_violation_referral=bool(result.violation_referral) if result else False,
        decision_actions=[{"status": a.status, "reject_count": a.reject_count} for a in decision.actions]
        if decision else [],
        implementation_due=decision.implementation_due if decision else None)


# ---------------------------------------------------------------- action side effects
def _next_ref(prefix: str, model, now: datetime) -> str:
    like = f"{prefix}-{now.year}-%"
    last = (db.session.query(model.ref_no).filter(model.ref_no.like(like)).order_by(model.ref_no.desc()).first())
    n = int(last[0].rsplit("-", 1)[1]) + 1 if last and last[0] else 1
    width = 5 if prefix == "CMP" else 4
    return f"{prefix}-{now.year}-{n:0{width}d}"


def _msg(c, user, body, visibility, kind="message"):
    db.session.add(Message(complaint_id=c.id, author_id=user.id if user else None, kind=kind,
                           visibility=visibility, body=body))


def _triage_fields(c, user, form, now):
    from ..models import Category
    if form.get("category_id"):
        c.category_id = int(form["category_id"])
    c.complexity = form.get("complexity") or c.complexity
    cat = db.session.get(Category, c.category_id) if c.category_id else None
    c.sensitive = bool(form.get("sensitive")) or bool(cat and cat.always_sensitive)
    c.team_id = (cat.default_team_id if cat else None) or c.team_id
    sug = ClassificationSuggestion.query.filter_by(complaint_id=c.id, outcome=None).first()
    if sug:                                                   # A-18: a human decision, measured
        sug.outcome = "accepted" if sug.suggested_category_id == c.category_id else "modified"
        sug.decided_by, sug.decided_at = user.id, now


def h_submit(c, user, form, t, now):
    c.ref_no = c.ref_no or _next_ref("CMP", Complaint, now)
    c.submitted_at = now
    # A-52: a new complaint on the same provider report within 30 days of an implicit acceptance is not a
    # duplicate and skips the referral (the provider's answer was already rejected in silence)
    from datetime import timedelta
    prev = Complaint.query.filter(Complaint.id != c.id, Complaint.beneficiary_id == c.beneficiary_id,
                                  Complaint.provider_id == c.provider_id, Complaint.closure_reason == "resolved_by_silence",
                                  Complaint.closed_at >= now - timedelta(days=30),
                                  db.or_(Complaint.report_no == c.report_no, Complaint.service_number == c.service_number)
                                  ).order_by(Complaint.closed_at.desc()).first()
    if prev is not None:
        c.recomplaint_after_silence = True
        _msg(c, user, f"شكوى جديدة بعد قبول ضمني للشكوى {prev.ref_no}: تتجاوز الإحالة للدراسة مباشرة.", "internal",
             kind="internal_note")
        return {"related_to": prev.ref_no}


def h_request_completion(c, user, form, t, now):
    r = Request(ref_no=_next_ref("CPL", Request, now), complaint_id=c.id, kind="completion", target="beneficiary",
                created_by=user.id)
    db.session.add(r)
    db.session.flush()
    db.session.add(RequestQuestion(request_id=r.id, seq=1, question=form["note"].strip()))
    return {"request_id": r.id}


def h_provide_completion(c, user, form, t, now):
    for r in Request.query.filter_by(complaint_id=c.id, kind="completion", status="open"):
        r.status, r.answered_at = "answered", now
        if r.questions:
            r.questions[0].answer = form.get("note", "")
    if form.get("note"):
        _msg(c, user, form["note"], "internal")


def h_completion_timeout(c, user, form, t, now):     # BUG-41 (launch simulation): the request closed with the case
    for r in Request.query.filter_by(complaint_id=c.id, kind="completion", status="open"):
        r.status = "no_response"


def h_close_at_triage(c, user, form, t, now):
    c.triage_reject_reason = form["reason"]
    if form.get("note"):
        _msg(c, user, form["note"], "beneficiary")


def h_refer(c, user, form, t, now):
    _triage_fields(c, user, form, now)
    db.session.add(InboxItem(provider_id=c.provider_id, complaint_id=c.id, kind="referral"))


def h_assign_team(c, user, form, t, now):
    _triage_fields(c, user, form, now)


def h_respond_referral(c, user, form, t, now):
    db.session.add(ReferralResponse(complaint_id=c.id, outcome=form["outcome"], refunded_amount=float(form.get("refunded_amount") or 0),
                                    body=form["body"].strip(), channel=form.get("channel", "portal"),
                                    responded_by=user.id if user else None))
    for it in InboxItem.query.filter_by(complaint_id=c.id, kind="referral", status="open"):
        it.status = "done"


def h_referral_timeout(c, user, form, t, now):
    for it in InboxItem.query.filter_by(complaint_id=c.id, kind="referral", status="open"):
        it.status = "expired"


def h_accept(c, user, form, t, now):
    db.session.add(Evaluation(complaint_id=c.id, verdict="accepted"))


def h_reject(c, user, form, t, now):
    db.session.add(Evaluation(complaint_id=c.id, verdict="rejected", reasons=list(form.get("reasons") or []),
                              explanation=(form.get("explanation") or "").strip() or None))


def h_evaluation_timeout(c, user, form, t, now):
    db.session.add(Evaluation(complaint_id=c.id, verdict="deemed_accepted"))


def h_assign_researcher(c, user, form, t, now):
    c.researcher_id = int(form["researcher_id"])
    if form.get("note"):
        _msg(c, user, form["note"], "internal", kind="internal_note")


def h_open_request(c, user, form, t, now):
    target = form["target"]
    r = Request(ref_no=_next_ref("INF" if target == "provider" else "CLR" if target == "dept" else "BNF", Request, now),
                complaint_id=c.id, kind="info", target=target, created_by=user.id,
                target_provider_id=c.provider_id if target == "provider" else None,
                target_team_id=int(form["team_id"]) if target == "dept" else None)
    db.session.add(r)
    db.session.flush()
    for i, q in enumerate(form["questions"], 1):
        db.session.add(RequestQuestion(request_id=r.id, seq=i, question=q))
    days = int(form.get("days") or sla.policy_days("request"))
    if not 1 <= days <= 30:
        raise TransitionError("مهلة الطلب بين يوم و30 يوم عمل", code="form")
    sla.start(c, "request", now, days=days, request=r)
    if target == "provider":
        db.session.add(InboxItem(provider_id=c.provider_id, complaint_id=c.id, kind="info_request", request_id=r.id))
    return {"target": target, "request_id": r.id, "team_id": r.target_team_id}


def _close_request(c, form, now, status):
    r = Request.query.filter_by(id=int(form["request_id"]), complaint_id=c.id, status="open").one()
    r.status, r.answered_at = status, now
    r.channel = form.get("channel", "portal") if status == "answered" else None
    for q in r.questions:
        q.answer = (form.get("answers") or {}).get(str(q.seq), q.answer)
    for clock in [k for k in c.clocks if k.request_id == r.id and k.stopped_at is None]:
        clock.stopped_at = now
    for it in InboxItem.query.filter_by(request_id=r.id, status="open"):
        it.status = "done" if status == "answered" else "expired"
    return {"request_id": r.id, "target": r.target}


def h_respond_request(c, user, form, t, now):
    """Only the party the request is addressed to may answer it (defect BUG-02)."""
    r = Request.query.filter_by(id=int(form["request_id"]), complaint_id=c.id, status="open").first()
    party = t.actor
    ok = r is not None and r.target == party and (
        (party == "provider" and r.target_provider_id in (None, c.provider_id)
         and (user is None or user.provider_id == c.provider_id))
        or (party == "dept" and user is not None and r.target_team_id == user.team_id)
        or (party == "beneficiary" and user is not None and c.beneficiary_id == user.id))
    if not ok:
        raise TransitionError("هذا الطلب ليس موجهاً لك")
    return _close_request(c, form, now, "answered")


def h_request_timeout(c, user, form, t, now):
    return _close_request(c, form, now, "no_response")


def h_withdraw(c, user, form, t, now):                 # A-57: close everything still open for other parties
    if form.get("reason"):
        _msg(c, user, "سبب السحب: " + form["reason"].strip(), "internal", kind="internal_note")
    open_reqs = Request.query.filter_by(complaint_id=c.id, status="open").all()
    targets = sorted({r.target for r in open_reqs})
    team_id = next((r.target_team_id for r in open_reqs if r.target == "dept"), None)
    for r in Request.query.filter_by(complaint_id=c.id, status="open"):
        r.status = "cancelled"
        for clock in [k for k in c.clocks if k.request_id == r.id and k.stopped_at is None]:
            clock.stopped_at = now
    for it in InboxItem.query.filter_by(complaint_id=c.id, status="open"):
        it.status = "expired"
    return {"reason": form.get("reason", ""), "targets": targets, "team_id": team_id}


def h_submit_result(c, user, form, t, now):
    r = Result.query.filter_by(complaint_id=c.id, status="draft", author_id=user.id).first()
    if r is None:
        r = Result(complaint_id=c.id, author_id=user.id)
        db.session.add(r)
    for f in ("summary", "facts", "analysis", "recommendation", "proposed_type"):
        if form.get(f):
            setattr(r, f, form[f].strip())
    r.violation_referral = bool(form.get("violation_referral"))
    missing = [f for f in ("summary", "facts", "analysis", "recommendation", "proposed_type") if not getattr(r, f, None)]
    if missing:
        names = {"summary": "الملخص", "facts": "الوقائع", "analysis": "التحليل", "recommendation": "التوصية",
                 "proposed_type": "نوع القرار المقترح"}
        raise TransitionError("أكمل حقول النتيجة: " + "، ".join(names[f] for f in missing), code="form")
    r.status, r.submitted_at = "submitted", now


def _pick_delegate() -> User | None:
    ds = User.query.join(UserRole).filter(UserRole.role == "delegate", User.is_active.is_(True)).all()
    if not ds:
        return None
    load = {d.id: Complaint.query.filter_by(delegate_id=d.id, state="at_delegate").count() for d in ds}
    return min(ds, key=lambda d: (load[d.id], d.id))


def _schedule(c, now):
    """A-53: two divisions in round robin; the next session of the chosen division."""
    divs = CommitteeDivision.query.order_by(CommitteeDivision.id).all()
    if not divs:
        return
    div = divs[c.id % len(divs)]
    names = {"sun": 6, "mon": 0, "tue": 1, "wed": 2, "thu": 3}
    day, cal = now.date(), sla.calendar()
    for _ in range(14):
        day = cal.add_workdays(day, 1)
        if day.weekday() in {names[w] for w in div.weekdays}:
            break
    s = CommitteeSession.query.filter_by(division_id=div.id, held_on=day).first()
    if s is None:
        s = CommitteeSession(division_id=div.id, held_on=day)
        db.session.add(s)
        db.session.flush()
    seq = AgendaItem.query.filter_by(session_id=s.id).count() + 1
    if not AgendaItem.query.filter_by(session_id=s.id, complaint_id=c.id).first():
        db.session.add(AgendaItem(session_id=s.id, complaint_id=c.id, seq=seq))


def h_approve_result(c, user, form, t, now):
    r = c.current_result
    r.status, r.reviewed_by, r.reviewed_at, r.review_notes = "approved", user.id, now, form.get("notes") or None
    if t.dst == "at_delegate":
        d = _pick_delegate()
        if d is None or d.id in (r.author_id, user.id):
            raise TransitionError("لا يوجد عضو مفوّض متاح", code="form")
        c.delegate_id = d.id
    else:
        c.seen_by_committee = True
        _schedule(c, now)


def h_return_result(c, user, form, t, now):
    r = c.current_result
    r.status, r.reviewed_by, r.reviewed_at, r.review_notes = "returned", user.id, now, form["notes"].strip()
    db.session.add(Result(complaint_id=c.id, author_id=r.author_id, summary=r.summary, facts=r.facts,
                          analysis=r.analysis, recommendation=r.recommendation, proposed_type=r.proposed_type,
                          violation_referral=r.violation_referral, status="draft"))


def h_record_decision(c, user, form, t, now):
    actions = [a.strip() for a in form.get("actions") or [] if a.strip()]
    if form["decision_type"] == "reject":                 # a rejection never sends the provider to implement
        actions = []
    days = int(form.get("implementation_workdays") or 10) if actions else None
    session_id = None
    if t.id == "T22":
        ai = (AgendaItem.query.filter_by(complaint_id=c.id).join(CommitteeSession)
              .order_by(CommitteeSession.held_on.desc()).first())
        session_id = ai.session_id if ai else None
        if session_id is None:
            _schedule(c, now)
            session_id = AgendaItem.query.filter_by(complaint_id=c.id).first().session_id
    d = Decision(complaint_id=c.id, decision_type=form["decision_type"], body=form["body"].strip(),
                 issued_via="committee" if t.id == "T22" else "delegate", issued_by=user.id, session_id=session_id,
                 implementation_workdays=days,
                 implementation_due=sla.calendar().add_workdays(now.date(), days) if days else None,
                 violation_referral=bool(form.get("violation_referral")),
                 sampled_for_review=(c.id % 10 == 0) and t.id == "T27")      # FR-COM-08: 10% sample
    db.session.add(d)
    db.session.flush()
    for i, a in enumerate(actions, 1):
        db.session.add(DecisionAction(decision_id=d.id, seq=i, description=a))
    db.session.flush()
    db.session.refresh(c)


def h_refer_to_committee(c, user, form, t, now):
    _msg(c, user, "إحالة للجنة من العضو المفوّض: " + form["reason"].strip(), "internal", kind="internal_note")
    c.seen_by_committee = True
    _schedule(c, now)


def h_return_for_study(c, user, form, t, now):
    c.seen_by_committee = True
    _msg(c, user, "طلب اللجنة دراسة إضافية: " + form["notes"].strip(), "internal", kind="internal_note")
    r = c.current_result
    if r and r.status == "approved":
        db.session.add(Result(complaint_id=c.id, author_id=r.author_id, summary=r.summary, facts=r.facts,
                              analysis=r.analysis, recommendation=r.recommendation, proposed_type=r.proposed_type,
                              violation_referral=r.violation_referral, status="draft"))


def h_start_implementation(c, user, form, t, now):
    db.session.add(InboxItem(provider_id=c.provider_id, complaint_id=c.id, kind="decision", decision_id=c.decision.id))


def h_close_non_compliance(c, user, form, t, now):
    for it in InboxItem.query.filter_by(complaint_id=c.id, kind="decision", status="open"):
        it.status = "expired"


def h_close_implemented(c, user, form, t, now):
    for it in InboxItem.query.filter_by(complaint_id=c.id, kind="decision", status="open"):
        it.status = "done"


HANDLERS = {
    "submit": h_submit, "withdraw": h_withdraw, "request_completion": h_request_completion, "provide_completion": h_provide_completion,
    "completion_timeout": h_completion_timeout,
    "close_at_triage": h_close_at_triage, "refer": h_refer, "assign_team": h_assign_team,
    "respond_referral": h_respond_referral, "referral_timeout": h_referral_timeout,
    "accept_response": h_accept, "reject_response": h_reject, "evaluation_timeout": h_evaluation_timeout,
    "assign_researcher": h_assign_researcher, "open_request": h_open_request,
    "respond_request": h_respond_request, "request_timeout": h_request_timeout,
    "submit_result": h_submit_result, "approve_result": h_approve_result, "return_result": h_return_result,
    "record_decision": h_record_decision, "refer_to_committee": h_refer_to_committee,
    "return_for_study": h_return_for_study, "start_implementation": h_start_implementation,
    "close_implemented": h_close_implemented, "close_non_compliance": h_close_non_compliance,
}


# ---------------------------------------------------------------- the transaction
def _fire_one(c: Complaint, t: Transition, user, role, form, now) -> dict:
    extra = (HANDLERS.get(t.action) or (lambda *a: None))(c, user, form, t, now) or {}
    before = c.state
    c.state = t.dst
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(c, "state")             # always an UPDATE, so the version check catches a concurrent self-transition
    if t.dst in ("closed", "withdrawn"):
        c.closure_reason = t.reason if t.dst == "closed" else None
        c.closed_at = now
    if t.limit:
        col = LIMIT_COLUMNS[t.limit["counter"]]
        setattr(c, col, getattr(c, col) + 1)
    started = sla.apply_effects(c, t.sla, now)
    from ..models import Escalation, SlaClock                # the owner acted: open escalations on a stopped clock end (BUG-21)
    for e in Escalation.query.join(SlaClock, SlaClock.id == Escalation.clock_id).filter(
            Escalation.complaint_id == c.id, Escalation.outcome.is_(None), SlaClock.stopped_at.isnot(None)):
        e.outcome, e.decided_at = "resolved_by_owner", now
    if t.action == "open_request":                        # the requested party's deadline is the request clock
        from ..models import SlaClock
        started = SlaClock.query.filter_by(request_id=extra["request_id"]).first() or started
    payload = {"ref": c.ref_no, "transition": t.id, "from": before, "to": t.dst,
               "deadline": started.due_at.isoformat() if started else None, **extra}
    audit(c.id, user.id if user else None, role, t.action, transition=t.id, from_state=before, to_state=t.dst,
          details={k: v for k, v in form.items() if k in ("complexity", "sensitive", "reason", "outcome", "decision_type",
                                                             "target", "researcher_id", "reasons", "category_id")})
    emit(c.id, t.event, payload)
    return payload


def apply(c: Complaint, action: str, user: User | None, role: str, form: dict | None = None, *, drain=True) -> list[dict]:
    """Fire `action` on complaint `c` as `role`. Raises TransitionError (nothing is saved)."""
    form = dict(form or {})
    now = clk.now()
    try:
        ctx = build_ctx(c, user, role, form)
        counters = {col: getattr(c, col) for col in LIMIT_COLUMNS.values()}
        t = MACHINE.fire(c.state, action, role, ctx, counters)
        payloads = [_fire_one(c, t, user, role, form, now)]
        db.session.flush()
        for auto in MACHINE.autos(c.state):                  # T23 / T24 right after a decision
            actx = build_ctx(c, None, "system", {})
            if MACHINE._guard_ok(auto, actx):
                payloads.append(_fire_one(c, auto, None, "system", {}, now))
                break
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    if drain:
        from .outbox import drain as drain_outbox
        drain_outbox()
    return payloads
