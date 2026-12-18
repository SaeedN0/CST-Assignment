"""Model-driven conformance: the running system against docs/review/model.yaml (Phase 4, level "conformance").

The 64+ checks in tests/review prove the MODEL is sound; they never run the code. These tests close that gap
by generating one case per model entry and driving the real Flask app through HTTP, the way a person does:

  1. every human transition: a user of the actor role who can SEE the complaint finds the action ENABLED on
     their page, and submitting the page's form fires exactly that transition (audit row with its id);
  2. every human transition: no other role can fire it through its own portal (403/404 or no state change);
  3. every in-state action with a UI: it is offered on the actor's page in each of its states.

A missing button, a locked button that should be open, or a role that can act where the model says it cannot
fails here, whichever screen or guard caused it (defect class of BUG-01: "the lead cannot assign").
"""
from datetime import timedelta

import pytest

from app.domain import clock as clk
from app.domain.state_machine import MACHINE
from app.extensions import db
from app.models import (AuditLog, Category, Complaint, DecisionAction, InboxItem, Request, User, UserRole)
from app.services import transitions
from app.services.access import scope_query
from test_links import nested_forms

HUMAN = [t for t in MACHINE.transitions if t.actor not in ("system", "ai")]
EXEMPT = {"T01": "drafts are submitted through the 5-step wizard: tests/integration/test_journey.py"}
PORTAL = {"beneficiary": "/b", "provider": "/p"}


def page(role, c):
    return f"{PORTAL.get(role, '/staff')}/c/{c.id}"


def users_of(role):
    return User.query.join(UserRole).filter(UserRole.role == role, User.is_active.is_(True)).order_by(User.id).all()


def actor_for(role, c):
    """A user of this role who can see the complaint (layer 3 scope), as the model's access rules require."""
    for u in users_of(role):
        if scope_query(u, role).filter(Complaint.id == c.id).first():
            return u
    return None


def staff(role):
    return users_of(role)[0]


# ---------------------------------------------------------------- reaching a state
def reach(state):
    c = Complaint.query.filter_by(state=state).order_by(Complaint.id).first()
    if c is not None:
        return c
    if state == "triage":
        c = reach("submitted")
        transitions.apply(c, "open_triage", staff("triage"), "triage", {})
        return c
    if state == "awaiting_completion":
        c = reach("triage")
        transitions.apply(c, "request_completion", staff("triage"), "triage", {"note": "أرفق صورة الفاتورة"})
        return c
    raise AssertionError(f"no way to reach {state} for the test")


def open_request(c, target):
    """Add an open request through the researcher's own transition (T16/T16s)."""
    form = {"target": target, "questions": ["سؤال للاختبار"]}
    if target == "dept":
        form["team_id"] = next(t.id for t in __import__("app.models", fromlist=["Team"]).Team.query.filter_by(kind="internal_dept"))
    transitions.apply(c, "open_request", c.researcher, "researcher", form)
    return Request.query.filter_by(complaint_id=c.id, target=target, status="open").order_by(Request.id.desc()).first()


def only_requests(c, targets):
    """awaiting_info with exactly these open requests (one per target)."""
    for r in Request.query.filter_by(complaint_id=c.id, status="open"):
        r.status = "cancelled"
    db.session.flush()
    if c.state == "awaiting_info" and not targets:
        c.state = "in_study"
    reqs = [open_request(c, t) for t in targets]
    db.session.commit()
    return reqs


RESULT = dict(summary="ملخص", facts="الوقائع", analysis="التحليل", recommendation="التوصية", proposed_type="accept_action")


def provider_heard(c):
    if not InboxItem.query.filter_by(complaint_id=c.id, kind="referral").first() and not Request.query.filter(
            Request.complaint_id == c.id, Request.target == "provider", Request.status.in_(["answered", "no_response"])).first():
        r = open_request(c, "provider")
        prov = User.query.filter_by(provider_id=c.provider_id).first()
        transitions.apply(c, "respond_request", prov, "provider", {"request_id": r.id, "answers": {"1": "رد الشركة"}})


# ---------------------------------------------------------------- per-transition preconditions -> (complaint, form)
def setup(tid):
    t = next(x for x in MACHINE.transitions if x.id == tid)
    c = reach(t.src)
    cat = c.category_id or Category.query.first().id
    f = {}
    if tid == "T03":
        f = {"note": "أرفق صورة الفاتورة"}
    elif tid == "T04":
        f = {"note": "أرفقت الصورة"}
    elif tid == "T06":
        f = {"reason": "out_of_scope"}
    elif tid == "T07":
        c.report_verification, c.recomplaint_after_silence = "verified_api", False
        f = {"complexity": "simple", "category_id": cat}
    elif tid == "T08":
        f = {"complexity": "complex", "category_id": cat}
    elif t.action == "withdraw" and t.guard:
        f = {"reason": "حُلّت المشكلة مع الشركة"}
    elif tid == "T10":
        f = {"outcome": "resolved", "body": "تمت معالجة الطلب وإرجاع المبلغ"}
    elif tid == "T13":
        f = {"reasons": ["not_handled"]}
    elif tid == "T15":
        r = next(u for u in users_of("researcher") if u.team_id == c.team_id and not u.on_leave(clk.today()))
        f = {"researcher_id": r.id}
    elif tid in ("T16", "T16s"):
        f = {"target": "provider", "questions": "ما سبب الرسوم؟"}
    elif t.action == "respond_request":
        party = t.actor
        targets = [party] + ([{"provider": "dept"}.get(party, "provider")] if tid.endswith("s") else [])
        reqs = only_requests(c, targets)
        f = {"request_id": reqs[0].id, "answer_1": "الإجابة"}
    elif tid == "T18":
        only_requests(c, [])
        provider_heard(c)
        db.session.commit()
        f = dict(RESULT)
    elif tid in ("T19", "T19d"):
        c.complexity = "complex" if tid == "T19" else "simple"
        c.sensitive = False
        if tid == "T19d":
            c.seen_by_committee = False
            c.current_result.violation_referral = False
    elif tid in ("T20", "T21"):
        f = {"notes": "أعد التحليل"}
    elif tid in ("T22", "T27"):
        f = {"decision_type": "accept_action", "body": "إلزام الشركة بإرجاع المبلغ", "actions": "إرجاع المبلغ"}
    elif tid == "T28":
        f = {"reason": "غير مسبوقة"}
    elif tid == "T25":
        for a in DecisionAction.query.filter_by(decision_id=c.decision.id):
            a.status = "accepted"
    elif tid == "T26":
        clk.pin(c.decision.implementation_due + timedelta(days=3))   # decisions are immutable; move time instead
    db.session.commit()
    return c, f


def encode(form):
    out = {}
    for k, v in form.items():
        out[k] = v
    return out


# ---------------------------------------------------------------- 1. enabled on the page, and it works
@pytest.mark.parametrize("tid", [t.id for t in HUMAN])
def test_actor_can_fire_through_the_ui(tid, app, login):
    if tid in EXEMPT:
        pytest.skip(EXEMPT[tid])
    t = next(x for x in HUMAN if x.id == tid)
    c, form = setup(tid)
    u = actor_for(t.actor, c)
    assert u is not None, f"{tid}: no {t.actor} can see {c.ref_no} in {c.state} (scope narrower than the model)"
    fired_before = AuditLog.query.filter_by(complaint_id=c.id, transition_id=tid).count()
    cl = login(u, t.actor)
    html = cl.get(page(t.actor, c)).get_data(as_text=True)
    assert f"/act/{t.action}" in html, f"{tid}: '{t.action}' is not offered (enabled) to {t.actor} in {t.src}"
    assert not nested_forms(html), f"{tid}: a <form> inside a <form> on the {t.actor} page (the browser drops it)"
    cl.post(f"{page(t.actor, c)}/act/{t.action}", data=encode(form))
    db.session.expire_all()
    fired = AuditLog.query.filter_by(complaint_id=c.id, transition_id=tid).count() > fired_before
    assert fired, f"{tid}: submitting the form did not fire it (state now {db.session.get(Complaint, c.id).state})"


# ---------------------------------------------------------------- 2. nobody else can fire it
ALL_ROLES = ["beneficiary", "provider", "triage", "lead", "researcher", "dept", "committee", "delegate", "manager", "exec", "admin"]


@pytest.mark.parametrize("tid", [t.id for t in HUMAN if t.id not in EXEMPT])
def test_other_roles_cannot_fire(tid, app, login):
    t = next(x for x in HUMAN if x.id == tid)
    allowed = {x.actor for x in HUMAN if x.src == t.src and x.action == t.action}
    c, form = setup(tid)
    before = c.state
    fired_before = AuditLog.query.filter_by(complaint_id=c.id, transition_id=tid).count()
    for role in ALL_ROLES:
        if role in allowed:
            continue
        u = actor_for(role, c) or (users_of(role) or [None])[0]
        if u is None:
            continue
        cl = login(u, role)
        r = cl.post(f"{page(role, c)}/act/{t.action}", data=encode(form))
        db.session.expire_all()
        assert db.session.get(Complaint, c.id).state == before, f"{tid}: {role} fired '{t.action}' (HTTP {r.status_code})"
        assert AuditLog.query.filter_by(complaint_id=c.id, transition_id=tid).count() == fired_before


# ---------------------------------------------------------------- 3. in-state actions are offered where the model says
NO_PAGE = {"edit_draft", "save_draft", "delete_draft"}    # the wizard's own buttons (tests/integration/test_journey.py)
ELSEWHERE = {"reassign_escalated": "/staff/escalations", "follow_up_committee": "/staff/escalations",
             "follow_up_escalated": "/staff/escalations"}
IN_STATE = [(a["action"], a["actor"], s) for a in MACHINE.raw["actions"]
            if a["actor"] not in ("ai",) and not a.get("no_ui") and a["action"] not in NO_PAGE for s in a["states"]]


def _prepare_in_state(action, role, state):
    c = reach(state) if state not in ("draft",) else None
    if c is None:
        return None
    if action in ("extend_request", "request_extension", "save_response_draft", "forward_request"):
        target = {"request_extension": "provider", "save_response_draft": "provider", "forward_request": "dept"}.get(action, "provider")
        only_requests(c, [target])
    if action in ("accept_evidence", "reject_evidence", "upload_evidence"):
        for a in DecisionAction.query.filter_by(decision_id=c.decision.id):
            a.status = "submitted" if action != "upload_evidence" else "pending"
    if action == "set_visibility" and not c.attachments:
        from app.models import Attachment
        db.session.add(Attachment(complaint_id=c.id, source="staff", original_name="مذكرة.pdf", stored_name=f"t{c.id}",
                                  mime_type="application/pdf", size_bytes=10, sha256="0" * 64, visibility="internal"))
    if action == "review_delegated_sample" and c.decision:
        c.decision.sampled_for_review = True
    if role == "manager" and action in ELSEWHERE:
        from app.services.timer import _escalate
        k = next(k for k in c.clocks if k.stopped_at is None)
        _escalate(c, k, clk.now(), {"to": "manager"})
    db.session.commit()
    return c


@pytest.mark.parametrize("action,role,state", IN_STATE)
def test_in_state_action_is_offered(action, role, state, app, login):
    if state == "closed" and action in ("download_decision", "rate_satisfaction", "review_delegated_sample"):
        c = Complaint.query.filter(Complaint.state == "closed", Complaint.decision.has()).first() \
            if action != "rate_satisfaction" else Complaint.query.filter(Complaint.state == "closed", ~Complaint.survey.has()).first()
        if action == "review_delegated_sample" and c:
            c.decision.sampled_for_review = True
            db.session.commit()
    else:
        c = _prepare_in_state(action, role, state)
    assert c is not None, f"no complaint in {state}"
    u = actor_for(role, c)
    assert u is not None, f"{action}: no {role} can see {c.ref_no} in {state}"
    cl = login(u, role)
    html = cl.get(ELSEWHERE.get(action) if role == "manager" and action in ELSEWHERE else page(role, c)).get_data(as_text=True)
    marker = {"download_decision": "/decision"}.get(action, f"/act/{action}")
    assert marker in html, f"'{action}' not offered to {role} in {state}"
    assert not nested_forms(html), f"nested <form> on the {role} page in {state}"
