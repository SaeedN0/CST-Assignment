"""Realistic checks: Monte Carlo simulation of 1,000 complaints on the model (tools/review/simulate.py)."""
import pytest

import simulate

SCEN = simulate.SCENARIOS


@pytest.fixture(scope="session")
def sim(m):
    return simulate.run_all(m, seed=7)


@pytest.mark.check(id="S-01", angle="realistic", severity="critical",
                   title="every simulated complaint closes, in every edge-case scenario")
@pytest.mark.parametrize("scenario", SCEN)
def test_all_close(sim, scenario):
    r = sim["scenarios"][scenario]
    assert r["stuck_open"] == 0, f"{r['stuck_open']} complaints never close; stuck in {r['stuck_states']}"


@pytest.mark.check(id="S-02", angle="realistic", severity="critical",
                   title="a named person is responsible for every open complaint on every day")
def test_never_unowned(sim):
    r = sim["scenarios"]["base"]
    assert r["unowned_complaint_days"] == 0, \
        f"{r['complaints_with_unowned_days']} complaints spent {r['unowned_complaint_days']} complaint-days with no concrete owner"


@pytest.mark.check(id="S-03", angle="realistic", severity="major",
                   title="every reply to a request lands on a modelled transition")
def test_no_orphan_replies(sim):
    r = sim["scenarios"]["base"]
    assert r["orphan_replies"] == 0, f"{r['orphan_replies']} replies arrived after the complaint had left 'awaiting_info'"


@pytest.mark.check(id="S-04", angle="realistic", severity="major",
                   title="each internal SLA is met in at least 85% of cases at base load")
def test_sla_realistic(sim):
    br = sim["scenarios"]["base"]["sla_breach"]
    internal = ("triage", "assignment", "study_simple", "study_medium", "study_complex", "approval", "delegate", "committee")
    bad = {k: v["breach_rate"] for k, v in br.items() if k in internal and v["n"] >= 20 and v["breach_rate"] > 0.15}
    assert not bad, f"SLAs breached in more than 15% of cases: {bad}"


@pytest.mark.check(id="S-05", angle="realistic", severity="major",
                   title="resolution at referral is measurable, and silence is reported apart from explicit acceptance")
def test_referral_measurable(sim):
    r = sim["scenarios"]["base"]
    assert 0.3 <= r["resolution_by_referral_rate"] <= 0.8, r["resolution_by_referral_rate"]
    assert "resolved_by_silence" in r["close_reasons"], \
        "closures by evaluation timeout are indistinguishable from explicit acceptance (A-20)"


@pytest.mark.check(id="S-06", angle="realistic", severity="major",
                   title="researcher utilisation stays below 85% at base staffing")
def test_workload(sim):
    u = sim["scenarios"]["base"]["researcher_workload"]["utilisation"]
    assert u is not None and u <= 0.85, f"utilisation {u}"


@pytest.mark.check(id="S-07", angle="realistic", severity="major",
                   title="external deadlines are realistic: provider misses at most 20% of referral/request deadlines")
def test_external_deadlines(sim):
    r = sim["scenarios"]["base"]
    ext = r["external_timeouts"]
    bad = {k: v for k, v in ext.items() if k in ("referral", "request_provider") and v["n"] >= 20 and v["rate"] > 0.20}
    assert not bad, f"external deadlines missed too often: {bad}"
