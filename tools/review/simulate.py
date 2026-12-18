"""Monte Carlo simulation of complaints flowing through the lifecycle model.

Every state change goes through cmsmodel.StateMachine.fire() on the model being reviewed, so the
simulation exercises the real graph (guards, limits, SLA effects), not a copy of it. Time advances in
business days (Sun-Thu, public holidays excluded, A-33). Probabilities and effort figures are in
PARAMS with the reasoning behind each one; docs/09-system-review.md §6 explains them.

Usage:
    python3 tools/review/simulate.py                 # all scenarios -> docs/review/out/simulation.json
    python3 tools/review/simulate.py --scenario base --n 1000 --seed 7
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import cmsmodel

OUT = cmsmodel.ROOT / "docs" / "review" / "out"

# Public holidays inside the simulated window (approximate 2027 dates; A-03 screen lists the same Eid range)
HOLIDAYS = {date(2027, 2, 22)} | {date(2027, 3, 9) + timedelta(days=i) for i in range(6)} | \
           {date(2027, 5, 16) + timedelta(days=i) for i in range(5)}
START = date(2027, 1, 3)  # a Sunday

PARAMS = {
    # A-49 volume baseline: ~150 escalated complaints per business day from Saudi market figures
    # (docs/context/volume-baseline.md). 7,500 complaints over 50 business days.
    "n": 7500,
    "arrival_days": 50,
    "researchers": 100,          # sizing rule: ~1 researcher per 1.5 complaints/day keeps utilisation <= 85%
    "triage_staff": 15, "triage_per_day": 12,  # a triage decision takes ~30-40 min; ~1 officer per 10/day
    "delegates": 5, "delegate_per_day": 8,     # A-50: 4 is the minimum (9.6% breach), 5 leaves headroom; 8 decisions/day each
    # Report verification (A-23..A-25): 80% of volume from API providers (vision §9 adoption target)
    "api_share": 0.8, "api_outage_rate": 0.02,
    # Triage outcomes (A-04): duplicates and out-of-scope are filtered by the wizard but not fully
    "p_duplicate": 0.03, "p_out_of_scope": 0.04, "p_not_reviewed": 0.01, "p_withdraw": 0.02,
    "p_completion": 0.15,                     # missing invoice/evidence, as in Ahmed's story
    "p_completion_reply": 0.80,
    "complexity": {"simple": 0.45, "medium": 0.40, "complex": 0.15}, "p_sensitive": 0.03,
    # Referral (A-19): big operators answer in time; response time triangular(min, mode, max) business days
    "p_provider_responds": 0.90, "referral_days": (1, 3, 6),
    "outcome": {"resolved": 0.50, "partial": 0.20, "no_fault": 0.30},
    # calibrated so ~70% of referred complaints end at referral (TIO Jul-Sep 2024: ~30% came back unresolved)
    "p_accept": {"resolved": 0.95, "partial": 0.60, "no_fault": 0.30},
    "p_evaluation_reply": 0.80,
    # Study effort in researcher person-days of hands-on work (reading, analysis, writing)
    "effort": {"simple": 0.5, "medium": 1.0, "complex": 2.5}, "effort_sigma": 0.35,
    "p_provider_request": {"simple": 0.5, "medium": 0.8, "complex": 0.95},
    "p_dept_request": {"simple": 0.05, "medium": 0.2, "complex": 0.5},
    "p_beneficiary_request": 0.05,
    "provider_request_days": (2, 4, 7), "dept_request_days": (1, 3, 6),
    "p_request_extension": 0.10,
    "lead_days": (0, 1, 2), "p_lead_return": 0.15,
    "committee_weekdays": (6, 1),  # single committee: Sunday and Tuesday (Python weekday: Mon=0); A-53 divisions come from the model
    "p_violation_referral": 0.10,  # share of study results recommending a violation referral (go to the committee)
    "delegate_days": (0, 1, 3), "p_delegate_refers": 0.05,
    "agenda_lead_days": 2, "p_committee_return": 0.05,
    "p_decision_action": 0.70, "implementation_days": 10,
    "p_comply_on_time": 0.85, "p_comply_late": 0.10,   # remaining 5% never comply
    "comply_days": (3, 6, 10), "p_evidence_rejected": 0.10,
    "p_leave_per_month": 0.15, "leave_days": 5,
}


class Cal:
    def __init__(self, horizon=400):
        self.days, d = [], START
        while len(self.days) < horizon:
            if d.weekday() not in (4, 5) and d not in HOLIDAYS:  # Fri, Sat off
                self.days.append(d)
            d += timedelta(days=1)

    def weekday(self, i):
        return self.days[i].weekday()


def tri(rng, a):
    lo, mode, hi = a
    return max(0, round(rng.triangular(lo, hi, mode)))


class Sim:
    def __init__(self, model: cmsmodel.Model, scenario="base", seed=7, **over):
        self.m, self.scenario, self.rng = model, scenario, random.Random(seed)
        self.p = {**PARAMS, **over}
        self.cal = Cal()
        self.sm = cmsmodel.StateMachine(model, guard_impl=defaultdict(lambda: (lambda ctx: True)))
        self.sm.guard_impl = _Guards()
        self.clock_days = self._clock_days()
        self.complaints = []
        self.researchers = [{"id": i, "leave": set()} for i in range(self.p["researchers"])]
        self.metrics = Counter()
        self.queue_series = []
        self.workload_series = []
        self.orphans = 0
        self.decision_days = Counter()
        wd = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
        self.divisions = [tuple(wd[x] for x in dv["weekdays"]) for dv in (model.raw.get("committee") or {}).get("divisions", [])]
        self.next_division = 0
        self.has = {(t.src, t.action) for t in model.transitions}
        self.limits = {a["action"]: a.get("limit") for a in model.actions}
        self._scenario_setup()

    # ---------------------------------------------------------------- setup
    def _clock_days(self):
        days = {}
        for s in self.m.states.values():
            if s.sla:
                c = s.sla["clock"]
                if "days" in s.sla:
                    days[c] = s.sla["days"]
                elif "days_by_complexity" in s.sla:
                    days[c] = s.sla["days_by_complexity"]
                else:
                    days[c] = None  # set from the decision
        return days

    def _scenario_setup(self):
        sc, p = self.scenario, self.p
        self.outage = range(10, 15) if sc == "provider_outage" else range(0)
        if sc == "beneficiary_silent":
            p["p_completion_reply"], p["p_evaluation_reply"] = 0.5, 0.4
        if sc == "duplicates":
            p["p_duplicate"] = 0.15
        if sc == "provider_no_response":
            self.silent_provider_share = 0.25
        else:
            self.silent_provider_share = 0.0
        if sc == "evidence_rejected_twice":
            p["p_evidence_rejected"] = 0.5
        rng = self.rng
        if sc in ("researcher_leave", "researcher_leave_no_rule"):
            for r in self.researchers[:max(1, len(self.researchers) // 5)]:   # a fifth of the team on leave
                r["leave"] |= set(range(15, 25))
        for r in self.researchers:  # ordinary leave
            for month in range(0, 300, 21):
                if rng.random() < p["p_leave_per_month"]:
                    s0 = month + rng.randrange(21)
                    r["leave"] |= set(range(s0, s0 + p["leave_days"]))

    # ---------------------------------------------------------------- model glue
    def can(self, c, action):
        return (c["state"], action) in self.has

    def fire(self, c, action, actor, day, **flags):
        c["flags"] = flags
        ctx = {"c": c, "counters": c["counters"]}
        out = self.sm.fire(c["state"], action, actor, ctx)
        lim = next((t.limit for t in self.m.transitions if t.id == out["transition"]), None)
        if lim:
            c["counters"][lim["counter"]] = c["counters"].get(lim["counter"], 0) + 1
        self._apply_sla(c, out["sla"], day)
        c["path"].append(out["transition"])
        t_ = next(t for t in self.m.transitions if t.id == out["transition"])
        for flag in t_.raw.get("sets") or []:
            if flag != "researcher":      # 'researcher' is set by the assignment logic itself
                c[flag] = True
        self.metrics["t:" + out["transition"]] += 1
        c["state"], c["entered"] = out["to"], day
        # A-43: work handed back to a researcher who is on leave goes to an available colleague
        if self.m.raw.get("leave_rule") and self.scenario != "researcher_leave_no_rule" and \
                self.m.states[out["to"]].owner == "researcher" and c["researcher"] is not None and \
                day in self.researchers[c["researcher"]]["leave"]:
            c["researcher"] = self.researcher_of(day)
            self.metrics["reassigned_for_leave"] += 1
        self.metrics["transitions"] += 1
        if out["to"] in self.m.terminal_states():
            c["closed_day"] = day
            t = next(t for t in self.m.transitions if t.id == out["transition"])
            c["reason"] = t.raw.get("reason") or out["to"]
            for clk, ck in c["clocks"].items():
                if ck.get("open"):
                    self._close_clock(c, clk)
        if self.m.states[out["to"]].transient:
            for t in self.m.out(out["to"]):
                try:
                    return self.fire(c, t.action, t.actor, day)
                except cmsmodel.TransitionError:
                    continue
        return out

    def _apply_sla(self, c, sla, day):
        def each(v):
            return v if isinstance(v, list) else [v]
        for k in ("stop", "pause"):
            for clk in each(sla.get(k)) if sla.get(k) else []:
                ck = c["clocks"].get(clk)
                if ck:
                    ck["running"] = False
                    if k == "stop":
                        self._close_clock(c, clk)
        for k in ("start",):
            for clk in each(sla.get(k)) if sla.get(k) else []:
                if c["clocks"].get(clk) and c["clocks"][clk].get("open"):
                    self._close_clock(c, clk)
                limit = self.clock_days.get(clk)
                if isinstance(limit, dict):
                    limit = limit[c["complexity"]]
                if clk == "implementation":
                    limit = self.p["implementation_days"]
                if sla.get("start_days"):
                    limit = sla["start_days"]
                c["clocks"][clk] = {"used": 0, "limit": limit, "running": True, "open": True, "warned": False}
        for clk in each(sla.get("resume")) if sla.get("resume") else []:
            if c["clocks"].get(clk):
                c["clocks"][clk]["running"] = True

    def _close_clock(self, c, clk):
        ck = c["clocks"][clk]
        if not ck.get("open"):
            return
        ck["open"] = False
        key = clk if clk != "study" else f"study_{c['complexity']}"
        self.metrics[f"clock_n:{key}"] += 1
        if ck["limit"] is not None and ck["used"] > ck["limit"]:
            self.metrics[f"clock_breach:{key}"] += 1
            if clk == "study":
                self.metrics[f"study_breach_req:{c['complexity']}:{bool(c['had_provider_request'])}"] += 1
        if clk == "study":
            self.metrics[f"study_n_req:{c['complexity']}:{bool(c['had_provider_request'])}"] += 1

    # ---------------------------------------------------------------- complaints
    def new(self, i, day):
        rng, p = self.rng, self.p
        cx = rng.choices(list(p["complexity"]), list(p["complexity"].values()))[0]
        api = rng.random() < p["api_share"]
        verified = api and rng.random() > p["api_outage_rate"] and day not in self.outage
        c = {"id": i, "state": "draft", "complexity": cx, "sensitive": rng.random() < p["p_sensitive"],
             "verified": verified, "api": api, "counters": {}, "clocks": {}, "path": [], "flags": {},
             "silent_provider": rng.random() < self.silent_provider_share,
             "requests": [], "effort": None, "researcher": None, "due": {}, "created": day,
             "closed_day": None, "reason": None, "had_provider_request": False, "evidence_rejections": 0,
             "unowned_days": 0, "decision": None}
        self.fire(c, "submit", "beneficiary", day)
        c["due"]["triage_ready"] = day + (1 if not verified else 0)   # manual verification (A-25)
        self.complaints.append(c)
        self.metrics["submitted"] += 1

    def active(self):
        return [c for c in self.complaints if c["closed_day"] is None]

    def researcher_of(self, day):
        load = Counter(c["researcher"] for c in self.active() if c["researcher"] is not None)
        avail = [r for r in self.researchers if day not in r["leave"]]
        return min(avail, key=lambda r: (load[r["id"]], r["id"]))["id"]

    # ---------------------------------------------------------------- daily step
    def step(self, day):
        rng, p = self.rng, self.p
        self._leave_rule(day)   # planned leave is known in advance (A-43): move cases before the day's work
        delegate_cap = p["delegates"] * p["delegate_per_day"]
        triage_cap = p["triage_staff"] * p["triage_per_day"] * (2 if self.scenario == "duplicates" else 1)
        work = {r["id"]: (0.0 if day in r["leave"] else 1.0) for r in self.researchers}
        for c in sorted(self.active(), key=lambda c: c["created"]):
            s = c["state"]
            if s == "submitted":
                if triage_cap <= 0 or day < c["due"]["triage_ready"]:
                    continue
                if self.can(c, "open_triage"):
                    self.fire(c, "open_triage", "triage", day)
                elif self.can(c, "receive"):
                    self.fire(c, "receive", "system", day)
                s = c["state"]
            if s == "triage":
                if triage_cap <= 0 or day < c["due"]["triage_ready"]:
                    continue
                triage_cap -= 1
                self._triage(c, day)
            elif s == "awaiting_completion":
                if "completion_reply" not in c["due"]:
                    c["due"]["completion_reply"] = c["entered"] + rng.choice([0, 1, 1, 2, 3, 4]) if rng.random() < p["p_completion_reply"] else 10 ** 6
                if day >= c["due"]["completion_reply"]:
                    c["due"]["triage_ready"] = day + 1
                    self.fire(c, "provide_completion", "beneficiary", day)
            elif s == "referred":
                if "provider_reply" not in c["due"]:
                    responds = rng.random() < p["p_provider_responds"] and not c["silent_provider"]
                    delay = tri(rng, p["referral_days"]) + (2 if self.outage and day in self.outage else 0)
                    c["due"]["provider_reply"] = c["entered"] + delay if responds else 10 ** 6
                    c["outcome"] = rng.choices(list(p["outcome"]), list(p["outcome"].values()))[0]
                if day >= c["due"]["provider_reply"] and c["clocks"]["referral"]["used"] <= c["clocks"]["referral"]["limit"]:
                    self.fire(c, "respond_referral", "provider", day)
            elif s == "awaiting_evaluation":
                if "eval_reply" not in c["due"]:
                    c["due"]["eval_reply"] = c["entered"] + rng.choice([0, 1, 1, 2, 3]) if rng.random() < p["p_evaluation_reply"] else 10 ** 6
                if day >= c["due"]["eval_reply"]:
                    if rng.random() < p["p_accept"][c["outcome"]]:
                        self.fire(c, "accept_response", "beneficiary", day)
                    else:
                        self.fire(c, "reject_response", "beneficiary", day)
            elif s == "assigned":
                if "lead_assign" not in c["due"]:
                    # leads review the team queue daily: same day 50%, next day 40%, two days 10%
                    c["due"]["lead_assign"] = c["entered"] + rng.choices([0, 1, 2], [0.5, 0.4, 0.1])[0]
                if day >= c["due"]["lead_assign"]:
                    c["researcher"] = self.researcher_of(day)
                    if self.can(c, "assign_researcher"):
                        self.fire(c, "assign_researcher", "lead", day)
                    else:
                        self.fire(c, "start_study", "researcher", day + 1)
            elif s in ("in_study", "awaiting_info"):
                self._study(c, day, work)
            elif s == "pending_approval":
                if "lead_decide" not in c["due"]:
                    c["due"]["lead_decide"] = c["entered"] + tri(rng, p["lead_days"])
                if day >= c["due"]["lead_decide"]:
                    del c["due"]["lead_decide"]
                    if rng.random() < p["p_lead_return"]:
                        try:
                            self.fire(c, "return_result", "lead", day)
                            c["effort"] = 0.3
                            continue
                        except cmsmodel.TransitionError:
                            self.metrics["lead_return_blocked_by_limit"] += 1
                    self.fire(c, "approve_result", "lead", day)
            elif s == "at_committee":
                self._committee(c, day)
            elif s == "at_delegate":
                if delegate_cap <= 0:
                    continue
                if "delegate_decide" not in c["due"]:
                    c["due"]["delegate_decide"] = c["entered"] + tri(rng, p["delegate_days"])
                if day >= c["due"]["delegate_decide"]:
                    del c["due"]["delegate_decide"]
                    delegate_cap -= 1
                    if rng.random() < p["p_delegate_refers"]:
                        self.fire(c, "refer_to_committee", "delegate", day)
                    else:
                        self._decide(c, "delegate", day)
            elif s == "implementation":
                self._implementation(c, day, work)
            # ownership audit: is somebody concretely responsible today?
            st_ = self.m.states.get(c["state"])
            if st_ and not st_.terminal:
                owner = st_.owner
                if not isinstance(owner, str) or self.m.roles.get(owner, {}).get("kind") == "undefined":
                    c["unowned_days"] += 1
                elif owner == "researcher" and (c["researcher"] is None or day in self.researchers[c["researcher"]]["leave"]):
                    c["unowned_days"] += 1
        self._timeouts(day)
        self._tick_clocks(day)
        act = self.active()
        self.queue_series.append(Counter(c["state"] for c in act))
        load = Counter(c["researcher"] for c in act if c["researcher"] is not None and c["state"] in
                       ("in_study", "awaiting_info", "pending_approval", "implementation"))
        self.workload_series.append([load[r["id"]] for r in self.researchers])
        if 10 <= day < self.p["arrival_days"] + 10:   # steady-state window
            self.metrics["research_capacity"] += sum(1 for r in self.researchers if day not in r["leave"])
            self.metrics["research_used"] += sum(1 for r in self.researchers if day not in r["leave"]) - sum(work.values())

    def _triage(self, c, day):
        rng, p = self.rng, self.p
        r = rng.random()
        if r < p["p_withdraw"]:
            return self.fire(c, "withdraw", "beneficiary", day)
        r = rng.random()
        if r < p["p_duplicate"] + p["p_out_of_scope"] + p["p_not_reviewed"]:
            return self.fire(c, "close_at_triage", "triage", day)
        if rng.random() < p["p_completion"] * (0.3 if c["counters"].get("completion_requests") else 1):
            try:
                return self.fire(c, "request_completion", "triage", day)
            except cmsmodel.TransitionError:
                self.metrics["completion_blocked_by_limit"] += 1
        if c["complexity"] == "complex" or c["sensitive"]:
            c["routed_direct"] = True
            return self.fire(c, "assign_team", "triage", day)
        return self.fire(c, "refer", "triage", day)

    def _study(self, c, day, work):
        rng, p = self.rng, self.p
        cx = c["complexity"]
        if c["effort"] is None:
            c["effort"] = rng.lognormvariate(math.log(p["effort"][cx]), p["effort_sigma"])
            c["violation"] = rng.random() < p["p_violation_referral"]
            c["pending_requests"] = []
            # A-56 (round 10+): a provider that never saw the complaint must be heard before the result
            must_hear = c.get("routed_direct") and self.m.raw.get("meta", {}).get("model_round", 1) >= 10
            if must_hear or rng.random() < p["p_provider_request"][cx]:
                c["pending_requests"].append("provider")
                c["had_provider_request"] = True
            if rng.random() < p["p_dept_request"][cx]:
                c["pending_requests"].append("dept")
            if rng.random() < p["p_beneficiary_request"] and self.m.raw.get("meta", {}).get("model_round", 1) > 1:
                c["pending_requests"].append("beneficiary")
        rid = c["researcher"]
        # the researcher spends today's remaining capacity on the most urgent case first (EDF via created)
        give = min(work.get(rid, 0), max(c["effort"], 0), 0.5)
        work[rid] = work.get(rid, 0) - give
        c["effort"] -= give
        # requests go out after the first reading (~0.2 person-days)
        if c["pending_requests"] and (give > 0 or c["effort"] <= 0):
            for target in c["pending_requests"]:
                if c["state"] not in ("in_study", "awaiting_info"):
                    break
                days = tri(rng, p["provider_request_days"] if target == "provider" else p["dept_request_days"])
                if target == "provider" and c["silent_provider"]:
                    days = 10 ** 6
                if target == "beneficiary":
                    days = rng.choice([1, 2, 3, 10 ** 6])
                due = 5
                if self.m.raw.get("request_deadline_capped_by_study") and c["clocks"].get("study"):
                    ck = c["clocks"]["study"]   # A-29: the request must not outlive the study deadline
                    due = max(2, min(5, ck["limit"] - ck["used"] - 1))
                c["requests"].append({"target": target, "reply": day + days, "due": day + due, "ext": False})
                try:
                    self.fire(c, "open_request", "researcher", day)
                except cmsmodel.TransitionError:
                    pass  # baseline model: a second request has no transition (stays in awaiting_info)
            c["pending_requests"] = []
        # replies and request timeouts
        for rq in list(c["requests"]):
            if rq["reply"] <= day <= rq["due"]:
                self._close_request(c, rq, "respond_request", rq["target"] if rq["target"] != "beneficiary" else "beneficiary", day)
            elif day > rq["due"]:
                if not rq["ext"] and rng.random() < p["p_request_extension"]:
                    rq["ext"], rq["due"] = True, rq["due"] + 5
                    continue
                self._close_request(c, rq, "request_timeout", "system", day)
        if c["state"] == "in_study" and c["effort"] <= 0 and not c["requests"]:
            c["effort"] = 0
            self.fire(c, "submit_result", "researcher", day)

    def _close_request(self, c, rq, action, actor, day):
        c["requests"].remove(rq)
        if action == "request_timeout":
            self.metrics[f"request_timeout:{rq['target']}"] += 1
        self.metrics[f"request_n:{rq['target']}"] += 1
        if c["state"] != "awaiting_info":
            self.orphans += 1   # a reply arrived while the model already left awaiting_info
            return
        c["open_after"] = len(c["requests"])
        try:
            self.fire(c, action, actor, day)
        except cmsmodel.TransitionError:
            self.orphans += 1

    def _committee(self, c, day):
        p, rng = self.p, self.rng
        if "session" not in c["due"]:
            # A-53: cases alternate between the committee's divisions, each with its own session days
            days = p["committee_weekdays"]
            if self.divisions:
                c["division"] = self.next_division % len(self.divisions)
                self.next_division += 1
                days = self.divisions[c["division"]]
            d = c["entered"] + p["agenda_lead_days"]
            while self.cal.weekday(d) not in days:
                d += 1
            c["due"]["session"] = d
        if day >= c["due"]["session"]:
            del c["due"]["session"]
            if rng.random() < p["p_committee_return"]:
                try:
                    self.fire(c, "return_for_study", "committee", day)
                    c["effort"] = 0.5
                    return
                except cmsmodel.TransitionError:
                    self.metrics["committee_return_blocked_by_limit"] += 1
            self._decide(c, "committee", day)

    def _decide(self, c, actor, day):
        p, rng = self.p, self.rng
        c["decision"] = {"actions": rng.random() < p["p_decision_action"]}
        self.metrics[f"decisions:{actor}"] += 1
        who = actor if actor != "committee" or c.get("division") is None else f"committee:{c['division']}"
        self.decision_days[(who, day)] += 1
        self.fire(c, "record_decision", actor, day)
        if c["state"] == "implementation":
                r = rng.random()
                if r < p["p_comply_on_time"]:
                    c["due"]["evidence"] = day + min(tri(rng, p["comply_days"]), p["implementation_days"])
                elif r < p["p_comply_on_time"] + p["p_comply_late"]:
                    c["due"]["evidence"] = day + p["implementation_days"] + rng.randint(1, 5)
                else:
                    c["due"]["evidence"] = 10 ** 6

    def _implementation(self, c, day, work):
        p, rng = self.p, self.rng
        if day >= c["due"].get("evidence", 10 ** 6):
            if rng.random() < p["p_evidence_rejected"]:
                lim = (self.limits.get("reject_evidence") or {}).get("max")
                if lim is None or c["evidence_rejections"] < lim:
                    c["evidence_rejections"] += 1
                    c["due"]["evidence"] = day + 3
                    self.metrics["evidence_rejected"] += 1
                    return
            if self.can(c, "close_implemented"):
                self.fire(c, "close_implemented", "researcher", day)
            return
        overdue = c["clocks"]["implementation"]["used"] > c["clocks"]["implementation"]["limit"]
        lim = (self.limits.get("reject_evidence") or {}).get("max")
        rejected_out = lim is not None and c["evidence_rejections"] >= lim
        if (overdue or rejected_out) and self.can(c, "close_non_compliance"):
            self.fire(c, "close_non_compliance", "researcher", day)

    def _timeouts(self, day):
        for c in self.active():
            st_ = self.m.states[c["state"]]
            to = st_.on_timeout or {}
            clk = (st_.sla or {}).get("clock")
            ck = c["clocks"].get(clk)
            if not ck or ck["limit"] is None:
                continue
            if ck["used"] >= 0.8 * ck["limit"] and not ck["warned"]:
                ck["warned"] = True
                self.metrics["alerts_80"] += 1
            if ck["used"] >= ck["limit"]:
                if to.get("type") == "transition":
                    t = next(t for t in self.m.transitions if t.id == to["transition"])
                    if c["state"] == t.src:
                        self.fire(c, t.action, t.actor, day)
                elif to.get("type") == "escalate" and not ck.get("escalated"):
                    ck["escalated"] = True
                    self.metrics[f"escalations:{c['state']}"] += 1

    def _tick_clocks(self, day):
        for c in self.active():
            for ck in c["clocks"].values():
                if ck["running"] and ck.get("open"):
                    ck["used"] += 1

    def _leave_rule(self, day):
        """A-44 (final model): open cases of a researcher who is on leave are reassigned the next day.
        Without the rule, the lead only reassigns once the case is escalated (SLA breach)."""
        rule = bool(self.m.raw.get("leave_rule")) and self.scenario != "researcher_leave_no_rule"
        for c in self.active():
            r = c["researcher"]
            if r is None or day not in self.researchers[r]["leave"] or c["state"] not in ("in_study", "awaiting_info", "implementation"):
                continue
            breached = c["clocks"].get("study", {}).get("escalated")
            if rule or breached:   # with A-43 leave is registered in advance (A-01), so cases move on day one
                c["researcher"] = self.researcher_of(day)
                self.metrics["reassigned_for_leave"] += 1

    # ---------------------------------------------------------------- run + report
    def run(self, horizon=360):
        n, ad = self.p["n"], self.p["arrival_days"]
        per_day = [0] * ad
        for _ in range(n):
            per_day[self.rng.randrange(ad)] += 1
        for day in range(horizon):
            if day < ad:
                for _ in range(per_day[day]):
                    self.new(len(self.complaints), day)
            self.step(day)
            if day >= ad and not self.active():
                break
        return self.report(day)

    def _decision_load(self):
        """Committee decisions per session and delegated decisions per delegate-day (steady window)."""
        sess = [v for (who, d), v in self.decision_days.items() if who.startswith("committee") and 10 <= d < self.p["arrival_days"] + 10]
        dele = [v for (who, d), v in self.decision_days.items() if who == "delegate" and 10 <= d < self.p["arrival_days"] + 10]
        return {"committee_total": self.metrics.get("decisions:committee", 0), "delegate_total": self.metrics.get("decisions:delegate", 0),
                "committee_per_session": {"mean": round(sum(sess) / len(sess)) if sess else 0, "max": max(sess or [0])},
                "delegated_per_day": {"mean": round(sum(dele) / len(dele)) if dele else 0, "max": max(dele or [0]),
                                      "per_delegate_mean": round(sum(dele) / len(dele) / self.p["delegates"], 1) if dele else 0}}

    def _external(self):
        M = self.metrics
        ref_n = M.get("clock_n:referral", 0)
        out = {"referral": {"n": ref_n, "rate": round(M.get("t:T11", 0) / ref_n, 3) if ref_n else 0}}
        for tgt in ("provider", "dept", "beneficiary"):
            n = M.get(f"request_n:{tgt}", 0)
            out[f"request_{tgt}"] = {"n": n, "rate": round(M.get(f"request_timeout:{tgt}", 0) / n, 3) if n else 0}
        ev = M.get("clock_n:evaluation", 0)
        out["evaluation_silence"] = {"n": ev, "rate": round(M.get("t:T14", 0) / ev, 3) if ev else 0, "note": "informational"}
        impl = M.get("clock_n:implementation", 0)
        out["implementation_late"] = {"n": impl, "rate": round(M.get("clock_breach:implementation", 0) / impl, 3) if impl else 0}
        return out

    def report(self, last_day):
        cs, M = self.complaints, self.metrics
        closed = [c for c in cs if c["closed_day"] is not None]
        reasons = Counter(c["reason"] for c in closed)
        e2e = [c["closed_day"] - c["created"] for c in closed]
        studied = [c for c in closed if any(t for t in c["path"] if self.m.states.get(
            next((x.dst for x in self.m.transitions if x.id == t), ""), None) and
            next((x.dst for x in self.m.transitions if x.id == t)) == "in_study")]
        breach = {}
        for k, v in M.items():
            if k.startswith("clock_n:"):
                key = k.split(":", 1)[1]
                breach[key] = {"n": v, "breach_rate": round(M.get("clock_breach:" + key, 0) / v, 3)}
        study_req = {}
        for k, v in M.items():
            if k.startswith("study_n_req:"):
                _, cx, req = k.split(":")
                study_req[f"{cx}|provider_request={req}"] = {
                    "n": v, "breach_rate": round(M.get(f"study_breach_req:{cx}:{req}", 0) / v, 3)}
        wl = [x for day in self.workload_series for x in day]
        peaks = [max(day) for day in self.workload_series if day]
        q = defaultdict(list)
        for day in self.queue_series:
            for s in self.m.states:
                q[s].append(day.get(s, 0))
        n_closed = len(closed)
        ref = reasons.get("resolved_by_referral", 0) + reasons.get("resolved_by_silence", 0)
        return {
            "scenario": self.scenario, "model_round": self.m.raw["meta"].get("model_round"),
            "n": len(cs), "closed": n_closed, "stuck_open": len(cs) - n_closed, "days_simulated": last_day + 1,
            "stuck_states": dict(Counter(c["state"] for c in cs if c["closed_day"] is None)),
            "close_reasons": dict(reasons),
            "resolution_by_referral_rate": round(ref / n_closed, 3) if n_closed else None,
            "resolved_by_silence_share_of_referral": round(reasons.get("resolved_by_silence", 0) / ref, 3) if ref else None,
            "studied_share": round(len(studied) / n_closed, 3) if n_closed else None,
            "e2e_days": {"median": st.median(e2e) if e2e else None,
                         "p90": sorted(e2e)[int(0.9 * len(e2e))] if e2e else None, "max": max(e2e) if e2e else None},
            "sla_breach": dict(sorted(breach.items())),
            "study_breach_by_request": dict(sorted(study_req.items())),
            "researcher_workload": {"mean_open_cases": round(st.mean(wl), 1) if wl else 0,
                                    "peak_open_cases": max(peaks) if peaks else 0,
                                    "utilisation": round(M["research_used"] / M["research_capacity"], 3) if M["research_capacity"] else None},
            "queues": {s: {"mean": round(st.mean(v), 1), "max": max(v)} for s, v in q.items() if max(v) > 0},
            "requests": {k: v for k, v in M.items() if k.startswith(("request_", "escalations", "alerts"))},
            "decisions": self._decision_load(),
            "external_timeouts": self._external(),
            "transition_counts": {k[2:]: v for k, v in sorted(M.items()) if k.startswith("t:")},
            "unowned_complaint_days": sum(c["unowned_days"] for c in cs),
            "complaints_with_unowned_days": sum(1 for c in cs if c["unowned_days"]),
            "orphan_replies": self.orphans,
            "limits_hit": {k: v for k, v in M.items() if "blocked_by_limit" in k},
            "evidence_rejected": M.get("evidence_rejected", 0),
            "reassigned_for_leave": M.get("reassigned_for_leave", 0),
            "queue_series": {s: q[s] for s in ("triage", "referred", "assigned", "in_study", "awaiting_info",
                                               "pending_approval", "at_committee", "implementation") if s in q},
        }


class _Guards(dict):
    """Guard implementations for the simulation (by name; unknown guards are permissive)."""

    def __missing__(self, name):
        return lambda ctx: True

    def __getitem__(self, name):
        c = lambda ctx: ctx["c"]  # noqa: E731
        table = {
            "routing_referral": lambda ctx: c(ctx)["complexity"] != "complex" and not c(ctx)["sensitive"],
            "routing_direct": lambda ctx: c(ctx)["complexity"] == "complex" or c(ctx)["sensitive"],
            "requires_action": lambda ctx: bool((c(ctx)["decision"] or {}).get("actions")),
            "no_action": lambda ctx: not (c(ctx)["decision"] or {}).get("actions"),
            "last_open_request": lambda ctx: c(ctx).get("open_after", 0) == 0,
            "other_requests_open": lambda ctx: c(ctx).get("open_after", 0) > 0,
            "result_ready": lambda ctx: not c(ctx)["requests"],
            "committee_required": lambda ctx: c(ctx)["complexity"] == "complex" or c(ctx)["sensitive"]
            or c(ctx).get("violation") or c(ctx).get("seen_by_committee"),
            "delegable": lambda ctx: not (c(ctx)["complexity"] == "complex" or c(ctx)["sensitive"]
                                          or c(ctx).get("violation") or c(ctx).get("seen_by_committee")),
        }
        return table.get(name) or self.__missing__(name)

    def get(self, name, default=None):
        return self[name]


def variants(model, n=PARAMS["n"], seed=7):
    """Sensitivity behind A-46: simple-study deadline x A-29 request cap x number of researchers."""
    import copy
    out = []
    for simple in (5, 7):
        for cap in (True, False):
            for researchers in (85, 100):
                mm = copy.deepcopy(model)
                for s in ("in_study", "awaiting_info"):
                    mm.states[s].sla["days_by_complexity"]["simple"] = simple
                mm.raw["request_deadline_capped_by_study"] = cap
                r = Sim(mm, "base", seed=seed, n=n, researchers=researchers).run()
                out.append({"simple_days": simple, "request_cap": cap, "researchers": researchers,
                            "study_breach": {k.split("_")[1]: v["breach_rate"] for k, v in r["sla_breach"].items() if k.startswith("study_")},
                            "provider_request_timeout": r["external_timeouts"]["request_provider"]["rate"],
                            "utilisation": r["researcher_workload"]["utilisation"], "e2e_p90": r["e2e_days"]["p90"]})
    return out


SCENARIOS = ["base", "provider_outage", "beneficiary_silent", "duplicates", "researcher_leave",
             "researcher_leave_no_rule", "provider_no_response", "evidence_rejected_twice"]


def run_all(model=None, n=PARAMS["n"], seed=7, scenarios=SCENARIOS, write=True):
    model = model or cmsmodel.load()
    res = {"params": PARAMS, "scenarios": {}}
    for sc in scenarios:
        res["scenarios"][sc] = Sim(model, sc, seed=seed, n=n).run()
    res["staffing"] = {r: {k: v for k, v in Sim(model, "base", seed=seed, n=n, researchers=r).run().items()
                           if k in ("sla_breach", "researcher_workload", "e2e_days", "stuck_open")}
                       for r in (80, 100, 120)}
    res["variants"] = variants(model, n=n, seed=seed)
    if write:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "simulation.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario")
    ap.add_argument("--n", type=int, default=PARAMS["n"])
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    if a.scenario:
        r = Sim(cmsmodel.load(), a.scenario, seed=a.seed, n=a.n).run()
        r.pop("queue_series")
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        r = run_all(n=a.n, seed=a.seed)
        for k, v in r["scenarios"].items():
            print(k, {x: v[x] for x in ("closed", "stuck_open", "resolution_by_referral_rate", "e2e_days")})
