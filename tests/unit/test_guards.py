"""Business rules in the guards, tested one by one with no database (mutants M01, M09, M11-M13, M17)."""
from datetime import date

from app.domain import guards as G

TODAY = date(2026, 12, 17)


def ctx(**kw):
    return G.GuardContext(today=TODAY, **kw)


def test_lead_never_approves_his_own_result():                       # A-42 separation of duties
    mine = dict(actor_id=7, actor_role="lead", result_author_id=7)
    assert not G.committee_required(ctx(complexity="complex", **mine))
    assert not G.delegable(ctx(complexity="simple", **mine))
    assert G.committee_required(ctx(complexity="complex", actor_id=7, actor_role="lead", result_author_id=8))


def test_delegate_never_decides_a_case_he_wrote_or_approved():          # A-50
    form = {"decision_type": "accept_action", "actions": ["إرجاع المبلغ"]}
    assert not G.delegated_decision_complete(ctx(actor_id=3, result_author_id=3, form=form))
    assert not G.delegated_decision_complete(ctx(actor_id=3, result_approver_id=3, form=form))
    assert G.delegated_decision_complete(ctx(actor_id=3, result_author_id=4, result_approver_id=5, form=form))


def test_delegate_decision_requiring_action_lists_the_actions():        # round 2: was an IntegrityError (500)
    assert not G.delegated_decision_complete(ctx(actor_id=3, form={"decision_type": "accept_action"}))
    assert G.delegated_decision_complete(ctx(actor_id=3, form={"decision_type": "settlement"}))


def test_delegate_never_rejects_or_refers_a_violation():                # A-55, A-50
    assert not G.delegated_decision_complete(ctx(actor_id=3, form={"decision_type": "reject"}))
    assert not G.delegated_decision_complete(ctx(actor_id=3, form={"decision_type": "accept_action", "violation_referral": "1"}))


def test_implemented_closure_needs_every_action_accepted():             # A-34
    assert not G.all_evidence_accepted(ctx(decision_actions=[]))
    assert not G.all_evidence_accepted(ctx(decision_actions=[{"status": "accepted"}, {"status": "submitted"}]))
    assert G.all_evidence_accepted(ctx(decision_actions=[{"status": "accepted"}]))


def test_non_compliance_only_after_deadline_or_two_rejections():        # A-42
    assert not G.non_compliance(ctx(implementation_due=date(2026, 12, 20), decision_actions=[{"reject_count": 1}]))
    assert G.non_compliance(ctx(implementation_due=date(2026, 12, 10)))
    assert G.non_compliance(ctx(implementation_due=date(2026, 12, 20), decision_actions=[{"reject_count": 2}]))


def test_five_workdays_after_the_provider_report():                      # A-02, FR-INT-02
    assert not G.report_eligible(ctx(report_verification="verified_api", report_workdays_since_open=4))
    assert G.report_eligible(ctx(report_verification="verified_api", report_workdays_since_open=5))


def test_sensitive_or_complex_never_referred_to_the_provider():          # A-19, A-39
    assert not G.routing_referral(ctx(complexity="simple", sensitive=True, report_verification="verified_api"))
    assert not G.routing_referral(ctx(complexity="complex", report_verification="verified_api"))
    assert not G.routing_referral(ctx(complexity="simple", report_verification="pending"))
    assert G.routing_referral(ctx(complexity="medium", report_verification="verified_api"))
    assert G.routing_direct(ctx(complexity="simple", sensitive=True))


def test_result_waits_for_the_provider_when_routed_direct():             # A-56
    assert not G.result_ready(ctx(open_requests=0, routed_direct=True, provider_request_closed=False))
    assert not G.result_ready(ctx(open_requests=1, routed_direct=False))
    assert G.result_ready(ctx(open_requests=0, routed_direct=True, provider_request_closed=True))
    assert G.result_ready(ctx(open_requests=0, routed_direct=False))
