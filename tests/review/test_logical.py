"""Logical checks on the lifecycle graph (docs/review/model.yaml)."""
import re

import pytest

HUMAN_INTERNAL = {"triage", "lead", "researcher", "dept", "committee", "delegate", "manager"}
COMMISSION_SIDE = HUMAN_INTERNAL | {"system"}


def active_states(m):
    """States that must be owned and timed: non-terminal, non-transient, after submission."""
    return [s for s in m.states.values() if not (s.terminal or s.transient or s.pre_submission)]


@pytest.mark.check(id="L-01", angle="logical", severity="critical", title="every state can reach closure")
def test_every_state_reaches_terminal(m):
    terminals = set(m.terminal_states())
    bad = [s for s in m.states if not m.states[s].terminal and not (m.reachable(s) & terminals)]
    assert not bad, f"states that can never close: {bad}"


@pytest.mark.check(id="L-02", angle="logical", severity="critical", title="no dead ends")
def test_no_dead_ends(m):
    bad = [s for s, st in m.states.items() if not st.terminal and not m.out(s)]
    assert not bad, f"non-terminal states without any exit: {bad}"


@pytest.mark.check(id="L-03", angle="logical", severity="critical",
                   title="closure reachable even if beneficiary and provider never act")
def test_closure_without_external_cooperation(m):
    """The Commission must be able to finish every complaint on its own (timers or internal staff)."""
    terminals = set(m.terminal_states())
    allow = lambda t: t.actor in COMMISSION_SIDE and not t.raw.get("depends_on")  # noqa: E731
    bad = [s.id for s in active_states(m) + [x for x in m.states.values() if x.transient]
           if not (m.reachable(s.id, allow) & terminals)]
    assert not bad, f"states that stay open forever if an external party stops responding: {bad}"


@pytest.mark.check(id="L-04", angle="logical", severity="critical", title="every active state has one accountable owner")
def test_single_owner(m):
    bad = {s.id: s.owner for s in active_states(m) if not isinstance(s.owner, str) or s.owner not in m.roles
           or m.roles[s.owner].get("kind") == "undefined"}
    assert not bad, f"missing or ambiguous owner: {bad}"


@pytest.mark.check(id="L-05", angle="logical", severity="major", title="every active state has an SLA")
def test_sla_defined(m):
    bad = [s.id for s in active_states(m) if not s.sla]
    assert not bad, f"no SLA: {bad}"


@pytest.mark.check(id="L-06", angle="logical", severity="major",
                   title="every active state has a timeout exit or an escalation to a role that can act")
def test_timeout_defined(m):
    problems = []
    for s in active_states(m):
        to = s.on_timeout
        if not to:
            problems.append(f"{s.id}: no on_timeout")
            continue
        if to["type"] == "transition":
            ids = {t.id for t in m.transitions}
            if to["transition"] not in ids:
                problems.append(f"{s.id}: timeout transition {to['transition']} missing")
        elif to["type"] == "escalate":
            r = m.roles.get(to["to"])
            if not r or r.get("kind") == "undefined":
                problems.append(f"{s.id}: escalates to undefined role '{to['to']}'")
            elif not to.get("informational") and not (m.actions_for(to["to"], s.id) or to.get("can_act")):
                problems.append(f"{s.id}: escalation target '{to['to']}' cannot act in this state")
    assert not problems, "; ".join(problems)


def _cycle_bounded(m, cyc):
    if any(t.limit for t in cyc):
        return True
    # Or: a clock that keeps running through every state of the loop (never started, paused,
    # resumed or stopped inside it) and escalates on breach - the loop cannot hide time.
    clocks = {m.states[t.src].sla.get("clock") for t in cyc
              if m.states[t.src].sla and m.states[t.src].on_timeout}
    for c in clocks:
        touched = any(c in (t.sla.get(k) for k in ("start", "pause", "resume", "stop")) for t in cyc)
        runs_everywhere = all((m.states[t.dst].sla or {}).get("clock") == c or t.sla.get("continue") == c
                              for t in cyc)
        if not touched and runs_everywhere:
            return True
    return False


@pytest.mark.check(id="L-07", angle="logical", severity="major", title="every loop has a limit or an escalating clock")
def test_cycles_bounded(m):
    bad = [" -> ".join([c[0].src] + [t.dst for t in c]) for c in m.cycles() if not _cycle_bounded(m, c)]
    assert not bad, f"unbounded loops: {bad}"


@pytest.mark.check(id="L-08", angle="logical", severity="major", title="actions that hand work back have a limit")
def test_returning_actions_limited(m):
    bad = [a["action"] for a in m.actions if a.get("returns_work") and not a.get("limit")]
    assert not bad, f"repeatable hand-back actions without a limit: {bad}"


@pytest.mark.check(id="L-09", angle="logical", severity="critical",
                   title="a researcher-owned state is never entered before a researcher is assigned")
def test_owner_known_on_entry(m):
    # states reachable from submission without passing through a researcher-owned state:
    # a complaint there can never have a researcher yet
    owned = {s.id for s in active_states(m) if s.owner == "researcher"}
    before = m.reachable("draft", lambda t: t.dst not in owned)
    bad = []
    for sid in owned:
        for t in m.into(sid):
            if t.src in before and "researcher" not in (t.raw.get("sets") or []):
                bad.append(f"{t.id} ({t.src}->{sid} by {t.actor})")
    assert not bad, f"enter a researcher-owned state with no researcher set: {bad}"


@pytest.mark.check(id="L-10", angle="logical", severity="major", title="every status named in the SRS exists in the model")
def test_srs_status_names_exist(m, srs_text):
    labels = {s.label for s in m.states.values()} | {a for s in m.states.values() for a in s.raw.get("aliases", [])}
    for attr in (m.raw.get("attributes") or {}).values():
        labels |= set(attr.get("labels", []))
    named = set(re.findall(r'"((?:بانتظار|قيد|محالة|مسندة|مغلقة|مسحوبة|مقدمة|صدر)[^"]{0,30})"', srs_text))
    named = {n.split(":")[0].strip() for n in named} - {"بانتظار", "قيد"}
    missing = sorted(n for n in named if n not in labels)
    assert not missing, f"status names used in the SRS but not modelled: {missing}"


@pytest.mark.check(id="L-11", angle="logical", severity="critical",
                   title="what the committee has seen never goes back to a delegate (A-50)")
def test_committee_stickiness(m):
    if "at_delegate" not in m.states:
        pytest.skip("no delegation in this model")
    into_committee = [t for t in m.into("at_committee")]
    unmarked = [t.id for t in into_committee if "seen_by_committee" not in (t.raw.get("sets") or [])]
    assert not unmarked, f"enter the committee without marking seen_by_committee: {unmarked}"
    for t in m.into("at_delegate"):
        g = m.guards.get(t.guard or "", "")
        assert "not seen_by_committee" in g, f"{t.id}: a case the committee saw could be routed to a delegate"


@pytest.mark.check(id="L-12", angle="logical", severity="major",
                   title="the beneficiary can withdraw at any stage until the result is submitted (A-57)")
def test_withdraw_until_result(m):
    before_result = ["submitted", "triage", "awaiting_completion", "referred", "awaiting_evaluation",
                     "assigned", "in_study", "awaiting_info"]
    missing = [s for s in before_result if not any(t.action == "withdraw" and t.actor == "beneficiary" for t in m.out(s))]
    assert not missing, f"no withdrawal from: {missing}"
    after = [t.id for t in m.transitions if t.action == "withdraw" and t.src not in before_result]
    assert not after, f"withdrawal after the result was submitted: {after}"
    open_items = [t.id for t in m.transitions if t.action == "withdraw"
                  and t.src in ("referred", "awaiting_evaluation", "awaiting_info") and not t.raw.get("closes_open_items")]
    assert not open_items, f"withdrawal leaves provider/dept items open: {open_items}"


@pytest.mark.check(id="L-13", angle="logical", severity="major",
                   title="every escalation to a team lead has a second step to the department manager (A-58)")
def test_lead_escalation_has_second_step(m):
    bad = [s.id for s in m.states.values()
           if (s.raw.get("on_timeout") or {}).get("type") == "escalate" and s.raw["on_timeout"].get("to") == "lead"
           and (s.raw["on_timeout"].get("then") or {}).get("to") != "manager"]
    assert not bad, f"escalation stops at the team lead: {bad}"
