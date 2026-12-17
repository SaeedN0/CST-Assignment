"""Workflow and progression checks: the beneficiary always knows the stage, next step and deadline;
every party that must act is told; the complaint is never ownerless."""
import pytest

EXTERNAL = {"beneficiary", "provider"}


def stage(m, s):
    return m.states[s].beneficiary.get("stage")


@pytest.mark.check(id="W-01", angle="workflow", severity="major",
                   title="each phase is clear to the beneficiary: stage + next step + deadline")
def test_beneficiary_view(m):
    problems = []
    for s in m.states.values():
        b = s.beneficiary
        if s.pre_submission:
            continue
        if not b.get("stage") or b["stage"] not in m.raw["stages"]:
            problems.append(f"{s.id}: no stage")
        if not b.get("next_step"):
            problems.append(f"{s.id}: no next step")
        if not (s.terminal or s.transient) and not b.get("deadline"):
            problems.append(f"{s.id}: beneficiary sees no date")
        if "{deadline}" in (b.get("next_step") or "") and not b.get("deadline"):
            problems.append(f"{s.id}: next step shows a date that is not defined")
    assert not problems, "; ".join(problems)


@pytest.mark.check(id="W-02", angle="workflow", severity="major",
                   title="beneficiary is notified at every transition that matters to them")
def test_beneficiary_notified(m):
    bad = []
    for t in m.transitions:
        if t.actor == "beneficiary" and t.dst != "closed":
            continue  # they did it themselves (closing still needs the survey message)
        if t.src == t.dst and not t.raw.get("changes_beneficiary_date"):
            continue  # internal step inside the same state (e.g. one of several requests answered)
        changes = stage(m, t.src) != stage(m, t.dst)
        needs_action = m.states[t.dst].beneficiary.get("action_required")
        date_changes = t.raw.get("changes_beneficiary_date")
        if (changes or needs_action or date_changes) and not any(n["to"] == "beneficiary" for n in t.notify):
            bad.append(f"{t.id} {t.src}->{t.dst}")
    assert not bad, f"silent for the beneficiary: {bad}"


@pytest.mark.check(id="W-03", angle="workflow", severity="major",
                   title="provider is notified whenever it has to act")
def test_provider_notified(m):
    bad = []
    for t in m.transitions:
        if t.actor == "provider":
            continue
        must_act = m.states[t.dst].owner == "provider" or t.raw.get("provider_must_act") or \
            (m.actions_for("provider", t.dst) and t.dst != t.src and t.dst in ("implementation",))
        if must_act and not any(n["to"] == "provider" for n in t.notify):
            bad.append(t.id)
    assert not bad, f"provider not told it has to act: {bad}"


@pytest.mark.check(id="W-04", angle="workflow", severity="critical",
                   title="no 'lost' complaint: the new owner is notified on every hand-over")
def test_new_owner_notified(m):
    bad = []
    for t in m.transitions:
        new_owner = m.states[t.dst].owner
        if m.states[t.dst].terminal:
            continue
        if not isinstance(new_owner, str):
            bad.append(f"{t.id}: ambiguous owner of {t.dst}")
            continue
        if new_owner in ("system", None) or m.states[t.dst].terminal or new_owner == t.actor:
            continue
        if new_owner == "triage" and t.src in ("draft", "submitted"):
            continue  # queue-based: appears in the triage inbox ordered by SLA (FR-TRG-01)
        if not any(n["to"] == new_owner for n in t.notify):
            bad.append(f"{t.id} -> {t.dst} (owner {new_owner})")
    assert not bad, f"hand-overs where the new owner is not told: {bad}"


@pytest.mark.check(id="W-05", angle="workflow", severity="major",
                   title="referral path and direct study path converge consistently")
def test_paths_converge(m):
    entry = [t for t in m.into("assigned")] or [t for t in m.into("in_study") if t.src not in ("awaiting_info", "pending_approval", "at_committee")]
    starts = {str(t.sla.get("start")) for t in entry}
    notified = [{n["to"] for n in t.notify} for t in entry]
    assert len(starts) == 1, f"paths into study start different clocks: {starts}"
    common = set.intersection(*notified) if notified else set()
    assert common, f"paths into study notify different parties: {[t.id for t in entry]} -> {notified}"
    assert all(t.raw.get("records") for t in entry), "the reason the complaint reached study is not recorded on every path"


@pytest.mark.check(id="W-06", angle="workflow", severity="minor",
                   title="a reminder is sent before every beneficiary deadline")
def test_beneficiary_reminders(m):
    bad = [s.id for s in m.states.values()
           if s.beneficiary.get("action_required") and not s.pre_submission and not (s.on_timeout or {}).get("reminder")]
    assert not bad, f"no reminder before the beneficiary's deadline: {bad}"


@pytest.mark.check(id="W-07", angle="workflow", severity="major",
                   title="every clock shown to the beneficiary is started on entry")
def test_deadline_clock_started(m):
    bad = []
    for s in m.states.values():
        clock = s.beneficiary.get("deadline")
        if not clock or clock == "expected_decision":
            continue
        for t in m.into(s.id):
            running = {t.sla.get("start"), t.sla.get("continue"), t.sla.get("resume")}
            if clock not in running and m.states[t.src].beneficiary.get("deadline") != clock:
                bad.append(f"{t.id} into {s.id} does not start '{clock}'")
    assert not bad, "; ".join(bad)


@pytest.mark.check(id="W-08", angle="workflow", severity="major",
                   title="a reassignment notifies the new and the previous owner (A-51)")
def test_reassignment_notifies(m):
    bad = []
    for a in m.actions:
        if "reassign" in a["action"] and not a["action"].startswith("suggest"):
            n = set(a.get("notify") or [])
            if not a.get("changes_owner") or not {"new_owner", "previous_owner"} <= n:
                bad.append(a["action"])
    assert not bad, f"silent reassignments: {bad}"


@pytest.mark.check(id="W-09", angle="workflow", severity="major",
                   title="every in-state action that affects another party notifies them (A-51)")
def test_in_state_actions_notify(m):
    ai = {r for r, d in m.roles.items() if d.get("kind") == "ai"}
    bad = [a["action"] for a in m.actions
           if a["actor"] not in ai and not a.get("self_only") and not a.get("notify")]
    assert not bad, f"actions that change someone else's work or deadline silently: {sorted(set(bad))}"
