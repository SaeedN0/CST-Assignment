"""The Flask state machine against the unified model (docs/review/model.yaml) and its reference (tools/review/cmsmodel.py)."""
import itertools
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.domain import guards as G
from app.domain.state_machine import MACHINE, MODEL_PATH, TransitionError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "review"))
import cmsmodel  # noqa: E402

REF = cmsmodel.load(ROOT / "docs" / "review" / "model.yaml")


def test_app_model_is_the_reviewed_model():
    """app/domain/model.yaml is a copy; any drift from the reviewed model fails here (CLAUDE.md)."""
    assert MODEL_PATH.read_bytes() == (ROOT / "docs" / "review" / "model.yaml").read_bytes()


def test_same_transitions_as_reference():
    key = lambda t: (t.id, t.src, t.dst, t.action, t.actor, t.guard, t.trigger)  # noqa: E731
    assert sorted(map(key, MACHINE.transitions)) == sorted(map(key, REF.transitions))


def test_every_model_guard_is_implemented():
    used = {t.guard for t in REF.transitions if t.guard}
    assert used <= set(G.GUARDS), used - set(G.GUARDS)


def test_unguarded_transitions_fire_like_the_reference():
    ref = cmsmodel.StateMachine(REF)
    ctx = G.GuardContext(today=date(2026, 10, 14))
    for t in MACHINE.transitions:
        if t.guard or t.trigger != "action" or len(MACHINE.candidates(t.src, t.action, t.actor)) > 1:
            continue
        got = MACHINE.fire(t.src, t.action, t.actor, ctx)
        assert got.id == ref.fire(t.src, t.action, t.actor)["transition"] == t.id


def test_wrong_role_is_refused():
    ctx = G.GuardContext(today=date(2026, 10, 14))
    with pytest.raises(TransitionError):
        MACHINE.fire("referred", "respond_referral", "beneficiary", ctx)
    with pytest.raises(TransitionError):
        MACHINE.fire("pending_approval", "approve_result", "researcher", ctx)


def _contexts():
    """A grid over the facts the guards read: every sibling set must enable at most one transition."""
    base = G.GuardContext(today=date(2026, 10, 14), actor_id=7, form={"outcome": "resolved", "body": "x", "reasons": ["x"],
                                                                      "target": "provider", "questions": ["q"],
                                                                      "note": "n", "notes": "n", "reason": "duplicate"})
    for cx, sens, rec, verif, req_after, author, viol, seen, acts in itertools.product(
            ["simple", "medium", "complex"], [False, True], [False, True], ["verified_api", "verified_manual", "pending"],
            [0, 1], [7, 8], [False, True], [False, True],
            [[], [{"status": "accepted", "reject_count": 0}], [{"status": "rejected", "reject_count": 2}]]):
        yield replace(base, complexity=cx, sensitive=sens, recomplaint_after_silence=rec, report_verification=verif,
                      report_workdays_since_open=7, open_requests_after_this=req_after, open_requests=req_after,
                      result_author_id=author, result_violation_referral=viol, seen_by_committee=seen,
                      decision_actions=acts)


def test_guard_partitions_never_overlap():
    groups = {}
    for t in MACHINE.transitions:
        if t.trigger == "action":
            groups.setdefault((t.src, t.action, t.actor), []).append(t)
    siblings = [g for g in groups.values() if len(g) > 1]
    assert siblings, "the model has guarded alternatives (refer/assign, last/other request, committee/delegate)"
    for ctx in _contexts():
        for g in siblings:
            on = [t.id for t in g if not t.guard or G.GUARDS[t.guard](ctx)]
            assert len(on) <= 1, (on, ctx)


def test_limits_are_enforced():
    t = next(t for t in MACHINE.transitions if t.limit)
    from app.domain.state_machine import LIMIT_COLUMNS
    ctx = G.GuardContext(today=date(2026, 10, 14), actor_id=1, form={"note": "n", "notes": "n"},
                         report_verification="verified_api", report_workdays_since_open=9)
    with pytest.raises(TransitionError) as e:
        MACHINE.fire(t.src, t.action, t.actor, ctx, counters={LIMIT_COLUMNS[t.limit["counter"]]: t.limit["max"]})
    assert e.value.code in ("limit", "guard")


def test_form_dependent_guards_are_declared():
    """A guard that reads the submitted form must be in FORM_GUARDS, or the UI locks the action (defect BUG-01, T15)."""
    import inspect
    import re
    from app.domain import guards as G
    reads_form = {name for name, fn in G.GUARDS.items()
                  if set(re.findall(r"\bc\.(\w+)", inspect.getsource(fn))) & G.FORM_FIELDS}
    assert reads_form <= G.FORM_GUARDS, f"form-dependent guards missing from FORM_GUARDS: {reads_form - G.FORM_GUARDS}"
