"""Loader, validator and reference state machine for docs/review/model.yaml.

The YAML file is the single model of the complaint lifecycle (states, transitions,
roles, permissions, visibility, notifications, screens, requirements). This module:

* loads it into plain dataclasses (``load``),
* runs structural validation (``validate``) - schema-level errors only; the
  review checks live in tests/review/,
* builds a deterministic reference ``StateMachine`` from it. The Flask app's
  ``state_machine.py`` is meant to be generated from / mirror this class:
  every state change goes through ``fire()``, which evaluates the guard, applies
  the SLA effect, and returns the domain event + audit entry to persist in the
  same transaction (CLAUDE.md, NFR-10).

Usage:
    python3 tools/review/cmsmodel.py [path/to/model.yaml]   # validate and print a summary
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = ROOT / "docs" / "review" / "model.yaml"


def model_path() -> Path:
    return Path(os.environ.get("CMS_MODEL", DEFAULT_MODEL))


@dataclass
class State:
    id: str
    label: str
    owner: Any                      # role id, or list of role ids (ambiguous - flagged by checks)
    sla: dict | None                # {days|days_by|from, clock}
    terminal: bool = False
    transient: bool = False
    pre_submission: bool = False
    on_timeout: dict | None = None  # {type: transition|escalate|purge, ...}
    beneficiary: dict = field(default_factory=dict)
    visible_to: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)


@dataclass
class Transition:
    id: str
    src: str
    dst: str
    action: str
    actor: str
    guard: str | None
    event: str | None
    sla: dict
    notify: list
    audit: bool
    limit: dict | None
    trigger: str                    # "action" | "timer" | "auto"
    raw: dict = field(default_factory=dict)


@dataclass
class Model:
    raw: dict
    path: Path
    roles: dict
    states: dict[str, State]
    transitions: list[Transition]
    actions: list[dict]
    guards: dict
    guard_partitions: list[list[str]]
    screens: dict
    requirements: dict
    fields: dict
    field_access: dict
    escalation: dict

    # ---- graph helpers -------------------------------------------------
    def out(self, state: str) -> list[Transition]:
        return [t for t in self.transitions if t.src == state]

    def into(self, state: str) -> list[Transition]:
        return [t for t in self.transitions if t.dst == state]

    def terminal_states(self) -> list[str]:
        return [s for s, st in self.states.items() if st.terminal]

    def reachable(self, start: str, allow: Callable[[Transition], bool] = lambda t: True) -> set[str]:
        seen, stack = {start}, [start]
        while stack:
            s = stack.pop()
            for t in self.out(s):
                if allow(t) and t.dst not in seen:
                    seen.add(t.dst)
                    stack.append(t.dst)
        return seen

    def actions_for(self, role: str, state: str) -> set[str]:
        """Everything `role` may do while the complaint is in `state` (transitions + in-state actions)."""
        acts = {t.action for t in self.out(state) if t.actor == role and t.trigger == "action"}
        for a in self.actions:
            if a["actor"] == role and state in a.get("states", []):
                acts.add(a["action"])
        return acts

    def all_action_names(self) -> set[str]:
        return {t.action for t in self.transitions} | {a["action"] for a in self.actions}

    def cycles(self) -> list[list[Transition]]:
        """Elementary cycles over transitions (small graph: plain DFS is fine)."""
        found, keys = [], set()

        def dfs(start, node, path, visited):
            for t in self.out(node):
                if t.dst == start:
                    cyc = path + [t]
                    key = frozenset(x.id for x in cyc)
                    if key not in keys:
                        keys.add(key)
                        found.append(cyc)
                elif t.dst not in visited and t.dst > start:
                    dfs(start, t.dst, path + [t], visited | {t.dst})

        for s in sorted(self.states):
            dfs(s, s, [], {s})
        return found


def _transition(d: dict) -> Transition:
    actor = d["actor"]
    trigger = d.get("trigger") or ("timer" if actor == "system" and d["action"].endswith("timeout")
                                   else "auto" if actor == "system" else "action")
    return Transition(
        id=d["id"], src=d["from"], dst=d["to"], action=d["action"], actor=actor,
        guard=d.get("guard"), event=d.get("event"), sla=d.get("sla") or {},
        notify=d.get("notify") or [], audit=d.get("audit", False), limit=d.get("limit"),
        trigger=trigger, raw=d)


def load(path: Path | str | None = None) -> Model:
    path = Path(path) if path else model_path()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    states = {}
    for sid, d in raw["states"].items():
        states[sid] = State(
            id=sid, label=d["label"], owner=d.get("owner"), sla=d.get("sla"),
            terminal=d.get("terminal", False), transient=d.get("transient", False),
            pre_submission=d.get("pre_submission", False), on_timeout=d.get("on_timeout"),
            beneficiary=d.get("beneficiary") or {}, visible_to=d.get("visible_to") or {}, raw=d)
    return Model(
        raw=raw, path=path, roles=raw["roles"], states=states,
        transitions=[_transition(t) for t in raw["transitions"]],
        actions=raw.get("actions") or [], guards=raw.get("guards") or {},
        guard_partitions=raw.get("guard_partitions") or [],
        screens=raw.get("screens") or {}, requirements=raw.get("requirements") or {},
        fields=raw.get("fields") or {}, field_access=raw.get("field_access") or {},
        escalation=raw.get("escalation") or {})


def validate(m: Model) -> list[str]:
    """Schema-level errors (dangling references). Review findings are in tests/review/."""
    errs = []
    ids = [t.id for t in m.transitions]
    if len(ids) != len(set(ids)):
        errs.append("duplicate transition ids")
    for t in m.transitions:
        for s in (t.src, t.dst):
            if s not in m.states:
                errs.append(f"{t.id}: unknown state {s}")
        if t.actor not in m.roles:
            errs.append(f"{t.id}: unknown actor {t.actor}")
        if t.guard and t.guard not in m.guards:
            errs.append(f"{t.id}: guard '{t.guard}' not declared in guards")
        for n in t.notify:
            if n["to"] not in m.roles:
                errs.append(f"{t.id}: notify unknown role {n['to']}")
    for a in m.actions:
        if a["actor"] not in m.roles:
            errs.append(f"action {a['action']}: unknown actor {a['actor']}")
        for s in a.get("states", []):
            if s not in m.states:
                errs.append(f"action {a['action']}: unknown state {s}")
    for sid, sc in m.screens.items():
        if sc.get("state") and sc["state"] not in m.states:
            errs.append(f"screen {sid}: unknown state {sc['state']}")
        if sc["role"] not in m.roles:
            errs.append(f"screen {sid}: unknown role {sc['role']}")
        for a in list((sc.get("actions") or {})) + list((sc.get("locked") or {})):
            if a not in m.all_action_names():
                errs.append(f"screen {sid}: unknown action {a}")
    for role, flds in m.field_access.items():
        for k in ("visible", "masked"):
            for f in flds.get(k, []):
                if f not in m.fields:
                    errs.append(f"field_access {role}: unknown field {f}")
    return errs


# ---------------------------------------------------------------------------
# Reference state machine (what state_machine.py will implement in Flask)
# ---------------------------------------------------------------------------
class TransitionError(Exception):
    pass


class StateMachine:
    """Deterministic interpreter of the model.

    Guards are evaluated by name against `ctx` using `guard_impl` (a dict name -> callable(ctx)).
    The reference implementations below are deliberately simple; the Flask app supplies real ones.
    """

    def __init__(self, m: Model, guard_impl: dict[str, Callable[[dict], bool]] | None = None):
        self.m = m
        self.guard_impl = guard_impl or {}
        self.by_key: dict[tuple[str, str], list[Transition]] = {}
        for t in m.transitions:
            self.by_key.setdefault((t.src, t.action), []).append(t)

    def candidates(self, state: str, action: str) -> list[Transition]:
        return self.by_key.get((state, action), [])

    def _guard_ok(self, t: Transition, ctx: dict) -> bool:
        if not t.guard:
            return True
        fn = self.guard_impl.get(t.guard)
        if fn is None:
            raise TransitionError(f"no implementation for guard {t.guard}")
        return bool(fn(ctx))

    def fire(self, state: str, action: str, actor_role: str, ctx: dict | None = None) -> dict:
        ctx = ctx or {}
        cands = [t for t in self.candidates(state, action) if t.actor == actor_role]
        if not cands:
            raise TransitionError(f"{actor_role} may not '{action}' in state {state}")
        ok = [t for t in cands if self._guard_ok(t, ctx)]
        if len(ok) != 1:
            raise TransitionError(f"{len(ok)} transitions enabled for {state}/{action} (need exactly 1)")
        t = ok[0]
        lim = t.limit
        if lim and ctx.get("counters", {}).get(lim["counter"], 0) >= lim["max"]:
            raise TransitionError(f"limit reached: {lim['counter']} >= {lim['max']}")
        return {
            "transition": t.id, "from": t.src, "to": t.dst,
            "event": t.event, "sla": t.sla, "notify": t.notify,
            "audit": {"action": t.action, "actor_role": actor_role, "state_before": t.src,
                      "state_after": t.dst, "transition": t.id} if t.audit else None,
        }


if __name__ == "__main__":
    mdl = load(sys.argv[1] if len(sys.argv) > 1 else None)
    problems = validate(mdl)
    print(f"{mdl.path}: {len(mdl.states)} states, {len(mdl.transitions)} transitions, "
          f"{len(mdl.actions)} in-state actions, {len(mdl.screens)} screens, {len(mdl.requirements)} requirements")
    for p in problems:
        print("ERROR:", p)
    sys.exit(1 if problems else 0)
