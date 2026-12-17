"""The complaint state machine, driven by model.yaml (CLAUDE.md: one module for every state change).

Mirrors tools/review/cmsmodel.py StateMachine.fire(), which passed the review checks.
Only services/transitions.py calls fire(); it then writes state, audit, SLA clocks and the
domain event in one transaction (05-design.md §3.1).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import guards as G

MODEL_PATH = Path(__file__).with_name("model.yaml")

# Guards that read the submitted form: the UI shows the action as available and the form
# itself is validated on submit (the guard runs again inside the transaction).
FORM_GUARDS = {"has_request_text", "reason_in_a04", "structured_response", "reject_reasons", "request_valid",
               "delegated_decision_complete", "unprecedented_note", "return_notes", "decision_complete"}

# model.yaml limit counters -> complaints columns (A-42)
LIMIT_COLUMNS = {"completion_requests": "completion_count", "lead_returns": "lead_return_count",
                 "committee_returns": "committee_return_count"}


class TransitionError(Exception):
    def __init__(self, message: str, code: str = "not_allowed", guard: str | None = None):
        super().__init__(message)
        self.code, self.guard = code, guard


@dataclass(frozen=True)
class Transition:
    id: str
    src: str
    dst: str
    action: str
    actor: str
    guard: str | None
    event: str | None
    sla: dict
    notify: tuple
    limit: dict | None
    reason: str | None
    trigger: str
    records: tuple = ()


@dataclass
class Available:
    action: str
    enabled: bool
    why: str = ""
    transition: bool = True          # False = in-state action (no state change)


@dataclass
class StateMachine:
    raw: dict
    transitions: list[Transition] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> "StateMachine":
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        ts = []
        for d in raw["transitions"]:
            actor = d["actor"]
            trigger = d.get("trigger") or ("timer" if actor == "system" and d["action"].endswith("timeout")
                                           else "auto" if actor == "system" else "action")
            ts.append(Transition(
                id=d["id"], src=d["from"], dst=d["to"], action=d["action"], actor=actor, guard=d.get("guard"),
                event=d.get("event"), sla=d.get("sla") or {}, notify=tuple(
                    (n["to"], n["template"], n.get("when")) for n in d.get("notify") or []),
                limit=d.get("limit"), reason=d.get("reason"), trigger=trigger, records=tuple(d.get("records") or [])))
        return cls(raw=raw, transitions=ts)

    # ---- reading the model -------------------------------------------------
    @property
    def states(self) -> dict:
        return self.raw["states"]

    def label(self, state: str) -> str:
        return self.states[state]["label"]

    def stage(self, state: str) -> str | None:
        return (self.states[state].get("beneficiary") or {}).get("stage")

    def candidates(self, state: str, action: str, role: str) -> list[Transition]:
        return [t for t in self.transitions if t.src == state and t.action == action and t.actor == role]

    def timers(self, state: str) -> list[Transition]:
        return [t for t in self.transitions if t.src == state and t.trigger == "timer"]

    def autos(self, state: str) -> list[Transition]:
        return [t for t in self.transitions if t.src == state and t.trigger == "auto"]

    def in_state_actions(self, state: str, role: str) -> list[dict]:
        return [a for a in self.raw.get("actions", []) if a["actor"] == role and state in a.get("states", [])
                and not a.get("no_ui")]

    # ---- firing ------------------------------------------------------------
    def _guard_ok(self, t: Transition, ctx: G.GuardContext, check_form: bool = True) -> bool:
        if not t.guard or (not check_form and t.guard in FORM_GUARDS):
            return True
        return bool(G.GUARDS[t.guard](ctx))

    def fire(self, state: str, action: str, role: str, ctx: G.GuardContext, counters: dict | None = None) -> Transition:
        cands = self.candidates(state, action, role)
        if not cands:
            raise TransitionError(f"'{role}' may not '{action}' in state '{state}'")
        ok = [t for t in cands if self._guard_ok(t, ctx)]
        if not ok:
            g = cands[0].guard
            raise TransitionError(G.WHY_LOCKED.get(g) or "بيانات الإجراء غير مكتملة", code="guard", guard=g)
        if len(ok) > 1:          # the review's guard partitions make this impossible; fail loudly if not
            raise TransitionError(f"{len(ok)} transitions enabled for {state}/{action}", code="ambiguous")
        t = ok[0]
        if t.limit:
            col = LIMIT_COLUMNS[t.limit["counter"]]
            if (counters or {}).get(col, 0) >= t.limit["max"]:
                raise TransitionError(f"بلغت الحد الأقصى ({t.limit['max']}) لهذا الإجراء على الشكوى", code="limit")
        return t

    def available(self, state: str, role: str, ctx: G.GuardContext) -> list[Available]:
        """Actions this role can take now, with locked ones explained (the "actions panel")."""
        out: dict[str, Available] = {}
        for t in self.transitions:
            if t.src != state or t.actor != role or t.trigger != "action":
                continue
            ok = self._guard_ok(t, ctx, check_form=False)
            prev = out.get(t.action)
            if prev is None or (ok and not prev.enabled):
                out[t.action] = Available(t.action, ok, "" if ok else G.WHY_LOCKED.get(t.guard, ""))
        for a in self.in_state_actions(state, role):
            out.setdefault(a["action"], Available(a["action"], True, transition=False))
        return list(out.values())


MACHINE = StateMachine.load()
