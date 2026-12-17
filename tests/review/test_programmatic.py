"""Programmatic checks: the model converts to a state machine without ambiguity."""
import re
from collections import defaultdict

import pytest

import cmsmodel

HUMAN = {"beneficiary", "provider", "triage", "lead", "researcher", "dept", "committee", "delegate", "manager"}


@pytest.mark.check(id="G-01", angle="programmatic", severity="critical",
                   title="deterministic: same state+action+actor -> guards form a declared partition")
def test_deterministic(m):
    groups = defaultdict(list)
    for t in m.transitions:
        groups[(t.src, t.action, t.actor)].append(t)
    parts = [set(p) for p in m.guard_partitions]
    bad = []
    for key, ts in groups.items():
        if len(ts) < 2:
            continue
        guards = {t.guard for t in ts}
        if None in guards or len(guards) != len(ts) or not any(guards <= p and len(p) == len(guards) for p in parts):
            bad.append(f"{key}: {[t.id for t in ts]} guards={guards}")
    assert not bad, "ambiguous transitions: " + "; ".join(bad)


@pytest.mark.check(id="G-02", angle="programmatic", severity="critical",
                   title="every state change emits a domain event and an audit entry")
def test_event_and_audit(m):
    bad = [t.id for t in m.transitions if not t.event or not t.audit]
    assert not bad, f"missing event/audit: {bad}"
    for t in m.transitions:
        assert re.fullmatch(r"[A-Z][A-Za-z]+", t.event), f"{t.id}: event name '{t.event}' is not PascalCase"


@pytest.mark.check(id="G-03", angle="programmatic", severity="major", title="SLA effects reference known clocks")
def test_clocks_consistent(m):
    clocks = {s.sla["clock"] for s in m.states.values() if s.sla}
    used = set()
    for t in m.transitions:
        for k, v in t.sla.items():
            if k not in ("start", "stop", "pause", "resume", "continue"):
                continue
            for c in (v if isinstance(v, list) else [v]):
                used.add(c)
                assert c in clocks, f"{t.id}: {k} unknown clock '{c}'"
    unused = clocks - used
    assert not unused, f"clocks never started: {unused}"


@pytest.mark.check(id="G-04", angle="programmatic", severity="major",
                   title="automatic exits only from transient/system states; human states leave by action or timer")
def test_auto_only_from_system_states(m):
    bad = [f"{t.id} ({t.src})" for t in m.transitions
           if t.trigger == "auto" and not m.states[t.src].transient and m.states[t.src].owner in HUMAN]
    assert not bad, f"a human-owned state changes without the owner acting: {bad}"


@pytest.mark.check(id="G-05", angle="programmatic", severity="major", title="transient states always resolve")
def test_transient_resolve(m):
    for s in m.states.values():
        if not s.transient:
            continue
        outs = m.out(s.id)
        assert outs and all(t.trigger == "auto" for t in outs), f"{s.id}: transient without auto exits"
        guards = {t.guard for t in outs}
        assert any(guards == set(p) for p in m.guard_partitions), f"{s.id}: auto exits do not cover all cases"


@pytest.mark.check(id="G-06", angle="programmatic", severity="major",
                   title="the reference state machine replays Ahmed's journey (CMP-2026-00417)")
def test_replay_journey(m):
    sm = cmsmodel.StateMachine(m, guard_impl={g: (lambda ctx, g=g: ctx.get("guards", {}).get(g, True))
                                              for g in m.guards})
    # every partitioned guard is false unless it is the guard of the step being replayed
    neg = {g: False for p in m.guard_partitions for g in p}
    state = "draft"
    by_id = {t.id: t for t in m.transitions}
    for tid in m.raw["journey"]["main"]:
        t = by_id[tid]
        assert t.src == state, f"journey breaks at {tid}: complaint is in {state}, transition starts at {t.src}"
        ctx = {"guards": {**neg, **({t.guard: True} if t.guard else {})}}
        out = sm.fire(state, t.action, t.actor, ctx)
        assert out["event"] and out["audit"]
        state = out["to"]
    assert m.states[state].terminal, f"journey ends in {state}"


@pytest.mark.check(id="G-07", angle="programmatic", severity="major",
                   title="every must-have requirement is traceable to a screen or a model element")
def test_requirements_traced(m, srs_requirements):
    traced = set(m.requirements)
    for sc in m.screens.values():
        traced |= {"FR-" + r for r in sc.get("reqs", [])}
    traced |= set(m.raw.get("non_ui_requirements", []))
    missing = sorted(r for r, p in srs_requirements.items() if p == "M" and r not in traced)
    unknown = sorted(r for r in traced if r.startswith("FR-") and r not in srs_requirements)
    assert not missing and not unknown, f"untraced M requirements: {missing}; unknown ids: {unknown}"


@pytest.mark.check(id="G-08", angle="programmatic", severity="major",
                   title="every guard has an unambiguous expression")
def test_guards_expressions(m):
    bad = [g for g, e in m.guards.items() if not e or not str(e).strip()]
    unused = set(m.guards) - {t.guard for t in m.transitions} - {g for p in m.guard_partitions for g in p}
    assert not bad and not unused, f"empty guards {bad}; unused guards {unused}"
