"""Volume baseline: how many complaints a day would the CMS really receive in Saudi Arabia?

Estimates escalated complaints from published subscriber counts, market shares and CST's
complaints-per-100,000 rates (docs/context/volume-baseline.md lists every source and its
confidence), then runs the Monte Carlo simulation at those volumes to size researchers and
committee load.

Usage: python3 tools/review/volume.py      -> docs/review/out/volume.json
"""
import json
import sys
from collections import Counter

import cmsmodel
import simulate

# --- inputs (see docs/context/volume-baseline.md for sources and confidence) ----------------
MOBILE_SUBS = 68.2e6                       # CST ICT Indicators Forum 2025 (2024 figure)
SHARE = {"stc": 0.49, "mobily": 0.24, "zain": 0.15, "mvno": 0.12}   # Opensignal 2026
MOBILE_RATE = {"stc": 5, "mobily": 10, "zain": 27, "mvno": 10}       # CX Index 2025 (secondary); MVNO assumed
FIXED_SUBS = 3.05e6                        # Opensignal Dec 2024 (stc 1.8M = 59%)
FIXED_RATE = {"low": 30, "central": 60, "high": 120}                 # 2021 index range 22-164 per 100k
SPACE_TECH_UPLIFT = 0.05                   # cloud / data-centre / satellite complaints, not in the index
BUSINESS_DAYS = 240                        # Sun-Thu minus public holidays
ANCHOR_Q3_2021 = 8693                      # escalated complaints in one quarter (CST via press, 2021)


def per_period(fixed_rate):
    mobile = sum(MOBILE_SUBS * SHARE[k] * MOBILE_RATE[k] / 1e5 for k in SHARE)
    fixed = FIXED_SUBS * fixed_rate / 1e5
    return mobile, fixed


def estimate():
    out = {}
    for name, fr in FIXED_RATE.items():
        mob, fix = per_period(fr)
        tot = (mob + fix) * (1 + SPACE_TECH_UPLIFT)
        out[name] = {"mobile_per_period": round(mob), "fixed_per_period": round(fix), "total_per_period": round(tot)}
    c = out["central"]["total_per_period"]
    out["scenarios"] = {
        "low_rates_are_annual": {"per_year": c, "per_business_day": round(c / BUSINESS_DAYS)},
        "central_rates_are_quarterly": {"per_year": 4 * c, "per_business_day": round(4 * c / BUSINESS_DAYS)},
        "anchor_check_q3_2021": {"per_year": 4 * ANCHOR_Q3_2021, "per_business_day": round(4 * ANCHOR_Q3_2021 / BUSINESS_DAYS)},
    }
    return out


def run(m, lam, researchers, triage_staff, calibrated=False, seed=7):
    if calibrated:   # ~70% of referred complaints resolved at referral (TIO, Jul-Sep 2024: ~30% returned unresolved)
        simulate.PARAMS["p_accept"] = {"resolved": 0.95, "partial": 0.6, "no_fault": 0.3}
    s = simulate.Sim(m, "base", seed=seed, n=int(lam * 50), researchers=researchers, triage_staff=triage_staff)
    decisions = Counter()
    orig = s.fire

    def fire(c, a, actor, day, **k):
        if a == "record_decision":
            decisions[day] += 1
        return orig(c, a, actor, day, **k)
    s.fire = fire
    r = s.run()
    sessions = [v for d, v in decisions.items() if 10 <= d < 60]
    simulate.PARAMS["p_accept"] = {"resolved": 0.85, "partial": 0.40, "no_fault": 0.15}
    return {"per_day": lam, "researchers": researchers, "triage_staff": triage_staff, "calibrated_referral": calibrated,
            "utilisation": r["researcher_workload"]["utilisation"],
            "study_breach": {k.split("_")[1]: v["breach_rate"] for k, v in r["sla_breach"].items() if k.startswith("study_")},
            "studied_share": r["studied_share"], "resolution_by_referral": r["resolution_by_referral_rate"],
            "committee_decisions_per_session": {"mean": round(sum(sessions) / max(len(sessions), 1)), "max": max(sessions or [0])},
            "stuck_open": r["stuck_open"], "e2e_days": r["e2e_days"]}


def main():
    m = cmsmodel.load()
    est = estimate()
    runs = [run(m, 20, 14, 3), run(m, 35, 24, 4), run(m, 146, 98, 15),
            run(m, 146, 98, 15, calibrated=True), run(m, 146, 80, 15, calibrated=True)]
    res = {"estimate": est, "runs": runs}
    out = simulate.OUT / "volume.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
