"""Permission checks: least privilege, separation of duties, scoping, masking, AI governance."""
import pytest

INTERNAL_ONLY = {"internal_notes", "ai_suggestion", "attachments_internal", "audit_log", "result"}
PRE_REFERRAL = {"draft", "submitted", "triage", "awaiting_completion"}


def role_actions(m, role):
    """(state, action) pairs the role may perform."""
    return {(s, a) for s in m.states for a in m.actions_for(role, s)}


@pytest.mark.check(id="P-01", angle="permissions", severity="critical", title="AI never changes a state on its own (A-18)")
def test_ai_never_transitions(m):
    ai_roles = {r for r, d in m.roles.items() if d.get("kind") == "ai"}
    assert not [t.id for t in m.transitions if t.actor in ai_roles], "AI is the actor of a transition"
    for a in m.actions:
        if a["actor"] in ai_roles:
            assert a.get("changes_state") is False and a.get("output_requires_approval"), a
    # the human step that consumes the suggestion must be audited as accepted/modified
    assert any(a["action"] == "accept_ai_suggestion" and "accepted" in str(a.get("audit")) for a in m.actions)


@pytest.mark.check(id="P-02", angle="permissions", severity="critical",
                   title="separation of duties: nobody approves their own result")
def test_separation_of_duties(m):
    approve = [t for t in m.transitions if t.action == "approve_result"]
    assert approve, "no approval transition"
    for t in approve:
        assert t.actor != "researcher", "researcher can approve"
        g = m.guards.get(t.guard or "", "")
        assert "author" in g and "!=" in g, f"{t.id}: approval guard does not exclude the result's author: '{g}'"
    # the one who closes on evidence must not be the provider who uploaded it
    assert all(t.actor != "provider" for t in m.transitions if t.dst == "closed")


@pytest.mark.check(id="P-03", angle="permissions", severity="critical", title="provider sees only its own inbox items")
def test_provider_scope(m):
    acc = m.raw["access"]["provider"]
    assert acc["scope"] == "own_inbox_items"
    leak = PRE_REFERRAL & set(acc["states"])
    assert not leak, f"provider can open complaints before referral: {leak}"


@pytest.mark.check(id="P-04", angle="permissions", severity="critical",
                   title="PII is masked for provider, internal department, executives and admins (A-11, A-38)")
def test_pii_masking(m):
    pii = {f for f, d in m.fields.items() if d.get("pii")}
    for role in ("provider", "dept", "exec", "admin"):
        visible = set(m.field_access.get(role, {}).get("visible", []))
        assert not (visible & pii), f"{role} sees PII {visible & pii}"
    masked = set(m.field_access["provider"].get("masked", []))
    assert {"national_id", "address", "beneficiary_name"} <= masked, "provider masked list incomplete"


@pytest.mark.check(id="P-05", angle="permissions", severity="major",
                   title="least privilege: no role acts where it cannot see, read-only roles have no actions")
def test_least_privilege(m):
    problems = []
    for role, acc in m.raw["access"].items():
        states = set(m.states) if acc["states"] == "all" else set(acc["states"])
        for s, a in role_actions(m, role):
            if s not in states:
                problems.append(f"{role} can '{a}' in {s} without access")
    for role in ("exec", "admin"):
        if role_actions(m, role):
            problems.append(f"{role} has lifecycle actions {role_actions(m, role)}")
    assert not problems, "; ".join(sorted(problems))


@pytest.mark.check(id="P-06", angle="permissions", severity="major", title="internal department sees the question and a summary only (A-38)")
def test_dept_minimum(m):
    assert set(m.field_access["dept"]["visible"]) == {"request_question", "complaint_summary"}
    assert m.raw["access"]["dept"]["states"] == ["awaiting_info"]


@pytest.mark.check(id="P-07", angle="permissions", severity="critical", title="beneficiary and provider never see internal fields")
def test_external_no_internal(m):
    for role in ("beneficiary", "provider"):
        leak = set(m.field_access[role]["visible"]) & INTERNAL_ONLY
        assert not leak, f"{role} sees internal fields {leak}"


@pytest.mark.check(id="P-08", angle="permissions", severity="major",
                   title="every lifecycle action is performed by exactly one role")
def test_action_single_role(m):
    owners = {}
    for t in m.transitions:
        if t.trigger == "action":
            owners.setdefault(t.action, set()).add(t.actor)
    for a in m.actions:
        owners.setdefault(a["action"], set()).add(a["actor"])
    shared = {a: r for a, r in owners.items() if len(r) > 1 and a not in m.raw.get("shared_actions", [])}
    assert not shared, f"actions performed by several roles (declare in shared_actions if intended): {shared}"


@pytest.mark.check(id="P-09", angle="permissions", severity="critical",
                   title="the beneficiary's free-text explanation stays internal; the provider sees predefined reasons only (A-47)")
def test_free_text_internal(m):
    internal = {f for f, d in m.fields.items() if d.get("internal_free_text")}
    assert internal, "no field is marked internal_free_text (A-47)"
    for role in ("provider", "dept", "exec", "admin"):
        leak = set(m.field_access.get(role, {}).get("visible", [])) & internal
        assert not leak, f"{role} sees internal free text {leak}"
    assert internal <= set(m.field_access["provider"].get("masked", [])), "provider screens must show the explanation as withheld"
    assert "rejection_reasons" in m.field_access["provider"]["visible"], \
        "provider must still see the predefined reasons, or it cannot answer the study"


@pytest.mark.check(id="P-10", angle="permissions", severity="critical",
                   title="AI never reassigns: every AI output is a suggestion approved and audited by a human (A-18, A-48)")
def test_ai_suggests_only(m):
    ai_roles = {r for r, d in m.roles.items() if d.get("kind") == "ai"}
    human = {r for r, d in m.roles.items() if d.get("kind") in ("internal", "external")}
    by_name = {}
    for a in m.actions:
        by_name.setdefault(a["action"], []).append(a)
    problems = []
    for a in m.actions:
        if a["actor"] not in ai_roles:
            continue
        if a.get("changes_state") is not False:
            problems.append(f"{a['action']}: may change state")
        appr = by_name.get(a.get("approved_by") or "", [])
        if not appr:
            problems.append(f"{a['action']}: no human approval action declared")
        for h in appr:
            if h["actor"] not in human or "accepted" not in str(h.get("audit")):
                problems.append(f"{a['action']}: approval '{h['action']}' is not a human action audited as accepted/modified")
    # reassignment and every state change stay with humans or deterministic timers
    for a in m.actions:
        if a["action"].startswith("reassign") and a["actor"] in ai_roles:
            problems.append(f"AI performs {a['action']}")
    # escalation recipients that get an AI suggestion must be the ones approving it
    for s in m.states.values():
        to = s.on_timeout or {}
        if to.get("ai"):
            sugg = by_name.get(to["ai"], [])
            if not sugg or not all(s.id in x.get("states", []) for x in sugg):
                problems.append(f"{s.id}: AI suggestion '{to['ai']}' not available in this state")
            if to.get("informational") or m.roles.get(to["to"], {}).get("read_only"):
                problems.append(f"{s.id}: AI suggestion goes to a recipient who cannot act")
    assert not problems, "; ".join(problems)


@pytest.mark.check(id="P-11", angle="permissions", severity="critical",
                   title="delegated decisions: no violation referrals and no deciding one's own case (A-50)")
def test_delegate_limits(m):
    ts = [t for t in m.transitions if t.actor == "delegate" and t.action == "record_decision"]
    if not ts:
        pytest.skip("no delegation in this model")
    for t in ts:
        g = m.guards.get(t.guard or "", "")
        assert "not violation_referral" in g, f"{t.id}: delegate may issue a violation referral"
        assert "author" in g and "approver" in g, f"{t.id}: delegate may decide a case they prepared or approved"


@pytest.mark.check(id="P-12", angle="permissions", severity="major",
                   title="the provider acts only while an inbox item is open; late replies are refused (A-51)")
def test_provider_inbox_items(m):
    items = m.raw.get("inbox_items") or {}
    assert items, "inbox item lifecycle is not modelled"
    open_states = {}
    for it in items.values():
        for a in it["provider_actions"]:
            open_states.setdefault(a, set()).update(it["open_in"])
    bad = []
    for s in m.states:
        for a in m.actions_for("provider", s):
            if s not in open_states.get(a, set()):
                bad.append(f"{a} in {s}")
    assert not bad, f"provider actions outside an open inbox item: {bad}"


@pytest.mark.check(id="P-13", angle="permissions", severity="critical",
                   title="a delegate never issues a rejection alone; rejections go to the committee (A-55)")
def test_delegate_cannot_reject(m):
    for t in m.transitions:
        if t.actor == "delegate" and t.action == "record_decision":
            assert "type != reject" in m.guards.get(t.guard or "", ""), f"{t.id}: a delegate can reject"
    assert any(t.actor == "delegate" and t.dst == "at_committee" for t in m.transitions), "no path from a delegate to the committee"


@pytest.mark.check(id="P-14", angle="permissions", severity="critical",
                   title="no result goes forward against a provider that was never heard (A-56)")
def test_provider_heard_before_result(m):
    for t in m.transitions:
        if t.action == "submit_result":
            g = m.guards.get(t.guard or "", "")
            assert "routed_direct" in g and "provider_request_closed" in g, f"{t.id}: provider not necessarily heard"
