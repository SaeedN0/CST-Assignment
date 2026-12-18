#!/usr/bin/env python3
"""Launch simulation: run the REAL system code as if it had gone live (round 3, docs/11-launch-simulation.md).

Not a model of the system (tools/review/volume.py is that): every arrival, decision and timeout here goes through
the production paths (intake.submit, transitions.apply, actions.perform, timer.tick, the outbox) on a real SQLite
database, with the clock moving day by day. People behave like people: providers answer late or never,
beneficiaries go silent, researchers take leave, leads return results, committees meet on their weekdays.

Each day the run checks invariants (every open case has an owner and a running clock, nothing is stuck,
the audit chain is intact, no unexpected exception) and records operational metrics (queues per role,
workload per person, SLA outcome per clock, notifications per person, escalations, lead time).

    .venv/bin/python tools/sim/launch.py --days 40 --per-day 150 --out docs/testing/launch-sim.json

Staffing follows the planning rules in A-49 (one researcher per ~1.5 complaints a day, one triage officer per ~10,
one delegate per ~30, at least 4) unless --staffing demo keeps the 14-person demo organisation.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import random
import statistics
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SIM = {"now": None}


def _patch_clock(start: date):
    from app.domain import clock as clk
    SIM["now"] = datetime.combine(start, time(8, 0))
    clk._pinned = start
    clk.now = lambda: SIM["now"]
    clk.today = lambda: SIM["now"].date()


def at(day: date, hour: float):
    h, m = int(hour), int((hour % 1) * 60)
    SIM["now"] = datetime.combine(day, time(h, m))


# ------------------------------------------------------------------------------------------------ the world
PROVIDER_SHARE = {"مدى للاتصالات": .40, "أفق للاتصالات": .30, "شبكة الوادي": .15, "نجم سات": .08, "سحابة الشرق": .07}
# provider behaviour: share of referrals answered in time, and of those answers how many resolve the case
PROVIDER_STYLE = {"مدى للاتصالات": (.92, .62), "أفق للاتصالات": (.85, .55), "شبكة الوادي": (.70, .45),
                  "نجم سات": (.75, .50), "سحابة الشرق": (.65, .40)}
CATEGORY_MIX = {"الفوترة والرسوم": .38, "خدمات مفعّلة دون طلب": .17, "انقطاع الخدمة": .15, "ضعف الجودة أو السرعة": .18,
                "نقل الرقم": .05, "الخصوصية والبيانات الشخصية": .04, "البريد والطرود": .03}
COMPLEXITY_MIX = {"simple": .50, "medium": .36, "complex": .14}


def pick(rng, mix: dict):
    r, acc = rng.random(), 0.0
    for k, p in mix.items():
        acc += p
        if r <= acc:
            return k
    return k


class World:
    def __init__(self, args):
        self.args = args
        self.rng = random.Random(args.seed)
        self.errors: list[dict] = []          # unexpected exceptions: defects
        self.refusals = Counter()             # TransitionError by (action, message): policy or system friction
        self.violations: list[dict] = []      # invariant breaks
        self.daily: list[dict] = []
        self.plan: dict[int, dict] = {}       # per-complaint behaviour drawn once (when people will act)
        self.n_ben = 0
        self.acts = Counter()

    # ------------------------------------------------------------------ helpers
    def call(self, label, fn, *a, **kw):
        from app.domain.state_machine import TransitionError
        from app.extensions import db
        try:
            out = fn(*a, **kw)
            self.acts[label] += 1
            return True if out is None else out
        except TransitionError as e:
            db.session.rollback()
            self.refusals[(label, str(e)[:120])] += 1
            return False
        except Exception as e:                                     # a 500 in production
            db.session.rollback()
            self.errors.append({"day": SIM["now"].date().isoformat(), "action": label, "error": f"{type(e).__name__}: {e}"[:300],
                                "where": traceback.format_exc().strip().splitlines()[-3][:200]})
            return False

    def workday(self, d: date) -> bool:
        from app.services import sla
        return sla.calendar().is_workday(d)

    def wd_after(self, d: date, n: int) -> date:
        from app.services import sla
        return sla.calendar().add_workdays(d, n)

    def wd_between(self, a: date, b: date) -> int:
        from app.services import sla
        return sla.calendar().workdays_between(a, b)


# ------------------------------------------------------------------------------------------------ setup
def build_app(db_path: Path):
    from app import create_app
    from app.config import TestConfig

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"
        UPLOAD_DIR = str(db_path.parent / "uploads")
        TESTING = True
    return create_app(Cfg)


def staff_up(w: World):
    """A-49 planning rules for the chosen daily volume; providers without a portal user get one (onboarding)."""
    from app.extensions import db
    from app.models import Provider, Team, User
    from app.seed import _user
    P = w.args.per_day
    if w.args.staffing == "demo":
        pass
    else:
        teams = {t.name: t for t in Team.query.all()}
        study = [teams["الفوترة والأسعار"], teams["الجودة والتغطية"], teams["الخصوصية"]]
        share = [.60, .33, .07]                                    # from CATEGORY_MIX by default team
        need_r = math.ceil(P / 1.5)
        have = Counter(u.team_id for u in User.query.all() if u.has_role("researcher"))
        for t, s in zip(study, share):
            for i in range(max(1, round(need_r * s)) - have.get(t.id, 0)):
                _user("staff", f"باحث {t.name} {i + 1}", ["researcher"], f"r{t.id}-{i}@cms.example", team=t)
            if t.lead_user_id is None:
                lead = _user("staff", f"رئيس فريق {t.name}", ["lead"], f"lead{t.id}@cms.example", team=t)
                t.lead_user_id = lead.id
            if w.args.leads_per > 0:                                   # deputy leads: span of control (A-61)
                n_r = max(1, round(need_r * s))
                have_l = sum(1 for u in User.query.filter_by(team_id=t.id) if u.has_role("lead"))
                for i in range(math.ceil(n_r / w.args.leads_per) - have_l):
                    _user("staff", f"نائب رئيس {t.name} {i + 1}", ["lead"], f"dl{t.id}-{i}@cms.example", team=t)
        need_t = math.ceil(P / 10)
        tri = teams["فريق الفرز"]
        for i in range(need_t - sum(1 for u in User.query.all() if u.has_role("triage"))):
            _user("staff", f"موظف فرز {i + 1}", ["triage"], f"t{i}@cms.example", team=tri)
        for i in range(max(4, math.ceil(P / 30)) - sum(1 for u in User.query.all() if u.has_role("delegate"))):
            _user("staff", f"عضو مفوّض {i + 1}", ["delegate"], f"d{i}@cms.example")
        for i, t in enumerate([teams["الترخيص والالتزام"], teams["قياس الجودة"]]):
            if not any(u.has_role("dept") for u in User.query.filter_by(team_id=t.id)):
                _user("staff", f"موظف {t.name}", ["dept"], f"dept{i}@cms.example", team=t)
    for p in Provider.query.all():
        if not User.query.filter_by(provider_id=p.id).first():
            _user("provider", f"فريق شكاوى {p.name}", ["provider"], f"care{p.id}@provider.example", provider=p)
    db.session.commit()


# ------------------------------------------------------------------------------------------------ arrivals
def arrivals(w: World, day: date):
    from app.extensions import db
    from app.models import Category, MockProviderTicket, Provider
    from app.seed import _beneficiary
    from app.services import intake
    rng = w.rng
    n = max(0, round(w.args.per_day * rng.uniform(.75, 1.25) * (1.25 if day.weekday() == 6 else 1.0)))  # Sunday peak
    provs = {p.name: p for p in Provider.query.all()}
    cats = {c.name: c for c in Category.query.all()}
    for _ in range(n):
        at(day, rng.uniform(7, 23))
        w.n_ben += 1
        k = w.n_ben
        ben = _beneficiary(f"مستفيد {k}", f"05{k:08d}", f"1{k:09d}")
        db.session.commit()
        p = provs[pick(rng, PROVIDER_SHARE)]
        cat = cats[pick(rng, CATEGORY_MIX)]
        report = f"SIM-{p.id}-{k}"
        age = rng.choice([1, 2, 3]) if rng.random() < .06 else rng.randint(5, 25)   # 6% come too early
        opened = day - timedelta(days=math.ceil(age * 7 / 5))
        duplicate = rng.random() < .03 and w.plan
        if p.integration_mode == "api_portal":
            db.session.add(MockProviderTicket(provider_id=p.id, report_no=report, service_number=ben.mobile,
                                              opened_on=opened, status="مغلق"))
            db.session.commit()
        c = intake.new_draft(ben, p)
        intake.update_draft(c, {"subject": f"{cat.public_label}", "description": f"شكوى محاكاة عن {cat.name}",
                                "service_number": ben.mobile, "report_no": report, "beneficiary_category_id": str(cat.id),
                                "address_city": "الرياض", "address_district": "النرجس",
                                **({} if p.integration_mode == "api_portal" else {"report_opened_on_claimed": opened.isoformat()})})
        if p.integration_mode == "api_portal":
            v = intake.verify(c)
            if v["status"] == "too_early":
                w.acts["too_early_blocked"] += 1          # B-09c: they come back later, as a new draft
                continue
        if w.call("submit", intake.submit, c, ben) is False:
            continue
        w.plan[c.id] = draw_plan(w, c, cat, duplicate)


def draw_plan(w: World, c, cat, duplicate) -> dict:
    rng = w.rng
    in_time, resolves = PROVIDER_STYLE.get(c.provider.name, (.8, .5))
    return {
        "duplicate": bool(duplicate),
        "out_of_scope": cat.out_of_scope_to is not None,
        "complexity": pick(rng, COMPLEXITY_MIX),
        "completion": rng.random() < .07,                    # triage asks the beneficiary for more
        "completion_answered": rng.random() < .65,
        "provider_delay": rng.randint(1, 4) if rng.random() < in_time else rng.randint(6, 9),
        "provider_outcome": "resolved" if rng.random() < resolves else rng.choice(["partially_resolved", "no_fault"]),
        "eval": rng.choices(["accept", "reject", "silent"], [.45, .38, .17])[0],
        "eval_delay": rng.randint(0, 3),
        "withdraw_day": rng.randint(2, 30) if rng.random() < .03 else None,
        "study_days": {"simple": rng.randint(3, 6), "medium": rng.randint(5, 9), "complex": rng.randint(8, 14)},
        "dept_request": rng.random() < .18,
        "info_delay": {"provider": rng.randint(1, 4) if rng.random() < .85 else rng.randint(6, 8),
                       "dept": rng.randint(1, 4), "beneficiary": rng.randint(1, 6)},
        "proposed": rng.choices(["accept_compensation", "accept_action", "settlement", "reject"], [.38, .27, .13, .22])[0],
        "violation": rng.random() < .05,
        "returned": rng.random() < .12,
        "evidence_delay": rng.randint(2, 9) if rng.random() < .85 else rng.randint(11, 16),
        "evidence_bad": rng.random() < .12,
    }


# ------------------------------------------------------------------------------------------------ people
class Budget:
    def __init__(self, per_day: dict):
        self.left = dict(per_day)

    def take(self, uid) -> bool:
        if self.left.get(uid, 0) <= 0:
            return False
        self.left[uid] -= 1
        return True


def users(role):
    from app.services.access import users_with_role
    return [u for u in users_with_role(role) if u.is_active]


def day_of_people(w: World, day: date):
    """Each role works its queue during office hours, oldest deadline first, within a daily capacity."""
    from app.extensions import db
    from app.models import Complaint
    if not w.workday(day):
        weekend_people(w, day)
        return
    caps = {"triage": 14, "lead": 30, "researcher": 6, "delegate": 4, "committee": 120, "provider": 400, "dept": 25,
            "manager": 60}
    budget = Budget({u.id: caps[r] for r in caps for u in users(r)})
    order = ["provider", "beneficiary", "dept", "triage", "lead", "researcher", "delegate", "committee", "manager"]
    for i, role in enumerate(order):
        at(day, 9 + i * .8)
        db.session.expire_all()
        globals()[f"act_{role}"](w, day, budget)


def weekend_people(w, day):
    """Beneficiaries and API providers do not stop at the weekend."""
    at(day, 12)
    act_beneficiary(w, day, Budget({}))


def _open(states):
    from app.models import Complaint, SlaClock
    q = Complaint.query.filter(Complaint.state.in_(states))
    return sorted(q.all(), key=lambda c: min([k.due_at for k in c.clocks if k.stopped_at is None] or [datetime.max]))


def _since(w, c, action_or_state) -> int:
    """Workdays since the complaint entered its current state."""
    from app.models import AuditLog
    a = AuditLog.query.filter_by(complaint_id=c.id, to_state=c.state).order_by(AuditLog.id.desc()).first()
    since = a.created_at.date() if a else (c.submitted_at.date() if c.submitted_at else SIM["now"].date())
    return w.wd_between(since, SIM["now"].date())


def _cal_since(c) -> int:
    from app.models import AuditLog
    a = AuditLog.query.filter_by(complaint_id=c.id, to_state=c.state).order_by(AuditLog.id.desc()).first()
    return (SIM["now"].date() - (a.created_at.date() if a else SIM["now"].date())).days


def act_beneficiary(w, day, budget):
    from app.models import Request
    from app.services import transitions
    A = transitions.apply
    for c in _open(["awaiting_completion", "awaiting_evaluation", "awaiting_info", "submitted", "triage", "referred",
                    "assigned", "in_study"]):
        p = w.plan.get(c.id)
        if p is None:
            continue
        if p["withdraw_day"] is not None and c.submitted_at and (day - c.submitted_at.date()).days >= p["withdraw_day"] \
                and c.state not in ("awaiting_evaluation",):
            p["withdraw_day"] = None
            w.call("withdraw", A, c, "withdraw", c.beneficiary, "beneficiary", {"reason": "حُلّت المشكلة مع الشركة مباشرة"})
            continue
        if c.state == "awaiting_completion" and p["completion_answered"] and _cal_since(c) >= 2:
            w.call("provide_completion", A, c, "provide_completion", c.beneficiary, "beneficiary", {"note": "أرفقت الفاتورة."})
        elif c.state == "awaiting_evaluation" and p["eval"] != "silent" and _cal_since(c) >= p["eval_delay"]:
            if p["eval"] == "accept":
                w.call("accept_response", A, c, "accept_response", c.beneficiary, "beneficiary", {})
            else:
                w.call("reject_response", A, c, "reject_response", c.beneficiary, "beneficiary",
                       {"reasons": ["not_handled"], "explanation": "لم يُحل الأمر."})
        elif c.state == "awaiting_info":
            for r in Request.query.filter_by(complaint_id=c.id, status="open", target="beneficiary"):
                if _cal_since(c) >= p["info_delay"]["beneficiary"]:
                    w.call("respond_request:beneficiary", A, c, "respond_request", c.beneficiary, "beneficiary",
                           {"request_id": r.id, "answers": {"1": "هذه المعلومات المطلوبة."}})


def act_provider(w, day, budget):
    from app.models import Request, User
    from app.services import transitions
    from app.services.actions import perform
    from werkzeug.datastructures import FileStorage
    A = transitions.apply
    reps = {}
    for u in users("provider"):
        reps.setdefault(u.provider_id, u)
    for c in _open(["referred", "awaiting_info", "implementation"]):
        p = w.plan.get(c.id) or draw_plan(w, c, c.beneficiary_category or c.category, False)
        w.plan[c.id] = p
        u = reps.get(c.provider_id)
        if u is None or not budget.take(u.id):
            continue
        if c.state == "referred" and _since(w, c, "referred") >= p["provider_delay"]:
            w.call("respond_referral", A, c, "respond_referral", u, "provider",
                   {"outcome": p["provider_outcome"], "body": "تمت مراجعة الحالة.", "refunded_amount": 0, "channel": "api"})
        elif c.state == "awaiting_info":
            for r in Request.query.filter_by(complaint_id=c.id, status="open", target="provider").all():
                if _since(w, c, "awaiting_info") >= p["info_delay"]["provider"]:
                    w.call("respond_request:provider", A, c, "respond_request", u, "provider",
                           {"request_id": r.id, "answers": {str(q.seq): "مرفق السجل." for q in r.questions}})
                    break
        elif c.state == "implementation" and c.decision:
            for a in c.decision.actions:
                if a.status in ("pending", "rejected") and _since(w, c, "implementation") >= p["evidence_delay"] \
                        and (a.status == "pending" or _cal_since(c) % 3 == 0):
                    f = FileStorage(io.BytesIO(b"%PDF-1.4\n% sim evidence\n"), filename="evidence.pdf",
                                    content_type="application/pdf")
                    w.call("upload_evidence", perform, c, "upload_evidence", u, "provider", {"action_id": a.id}, [f])


def act_dept(w, day, budget):
    from app.models import Request, User
    from app.services import transitions
    for c in _open(["awaiting_info"]):
        p = w.plan.get(c.id)
        for r in Request.query.filter_by(complaint_id=c.id, status="open", target="dept").all():
            u = next((x for x in users("dept") if x.team_id == r.target_team_id), None)
            if u and budget.take(u.id) and _since(w, c, "awaiting_info") >= (p or {}).get("info_delay", {}).get("dept", 2):
                w.call("respond_request:dept", transitions.apply, c, "respond_request", u, "dept",
                       {"request_id": r.id, "answers": {str(q.seq): "لا توجد مخالفات سابقة." for q in r.questions}})


def act_triage(w, day, budget):
    from app.extensions import db
    from app.models import Category, ClassificationSuggestion
    from app.services import transitions
    from app.services.actions import perform
    A = transitions.apply
    staff = users("triage")
    if not staff:
        return
    for i, c in enumerate(_open(["submitted", "triage"])):
        u = staff[i % len(staff)]
        if not budget.take(u.id):
            continue
        p = w.plan.get(c.id) or draw_plan(w, c, c.beneficiary_category, False)
        w.plan[c.id] = p
        if c.state == "submitted" and not w.call("open_triage", A, c, "open_triage", u, "triage", {}):
            continue
        if p["duplicate"]:
            w.call("close_at_triage", A, c, "close_at_triage", u, "triage", {"reason": "duplicate"})
            continue
        if p["out_of_scope"]:
            w.call("close_at_triage", A, c, "close_at_triage", u, "triage", {"reason": "out_of_scope",
                                                                             "note": "الشكوى من اختصاص جهة أخرى."})
            continue
        if p["completion"] and c.completion_count == 0:
            w.call("request_completion", A, c, "request_completion", u, "triage", {"note": "أرفق صورة الفاتورة."})
            continue
        if c.report_verification == "pending":
            w.call("verify_report_manually", perform, c, "verify_report_manually", u, "triage", {})
        sug = ClassificationSuggestion.query.filter_by(complaint_id=c.id, outcome=None).first()
        cat_id = (sug.suggested_category_id if sug and w.rng.random() < .8 else None) or c.beneficiary_category_id
        cat = db.session.get(Category, cat_id)
        form = {"complexity": p["complexity"], "category_id": cat_id, "sensitive": "1" if cat and cat.always_sensitive else ""}
        refer = (p["complexity"] != "complex" and not form["sensitive"] and not c.recomplaint_after_silence)
        w.call("refer" if refer else "assign_team", A, c, "refer" if refer else "assign_team", u, "triage", form)


def _load(researcher_id):
    from app.models import Complaint
    return Complaint.query.filter(Complaint.researcher_id == researcher_id,
                                  Complaint.state.in_(["in_study", "awaiting_info", "implementation"])).count()


def act_lead(w, day, budget):
    from app.extensions import db
    from app.models import AuditLog, Team, User
    from app.services import transitions
    from app.services.actions import perform
    A = transitions.apply
    leads = {t.id: db.session.get(User, t.lead_user_id) for t in Team.query.all() if t.lead_user_id}
    any_lead = users("lead")

    def pool(team_id):
        return [u for u in User.query.filter_by(team_id=team_id, is_active=True) if u.has_role("researcher") and not u.on_leave(day)]

    team_leads = defaultdict(list)
    for u in any_lead:
        team_leads[u.team_id].append(u)
    for c in _open(["assigned", "pending_approval"]):
        res = c.current_result
        cands = [u for u in team_leads.get(c.team_id, []) if budget.left.get(u.id, 0) > 0
                 and not (c.state == "pending_approval" and res and res.author_id == u.id)]
        lead = max(cands, key=lambda u: budget.left[u.id]) if cands else None
        if lead is None or not budget.take(lead.id):
            continue
        if c.state == "assigned":
            rs = pool(c.team_id)
            if not rs:
                w.refusals[("assign_researcher", "no researcher available in the team")] += 1
                continue
            r = min(rs, key=lambda u: (_load(u.id), u.id))
            w.call("assign_researcher", A, c, "assign_researcher", lead, "lead", {"researcher_id": r.id})
        else:
            p = w.plan.get(c.id) or {}
            res = c.current_result
            if res and res.author_id == lead.id:
                continue
            if p.get("returned") and c.lead_return_count == 0:
                w.call("return_result", A, c, "return_result", lead, "lead", {"notes": "وضّح التحليل بالأدلة."})
                p["returned"] = False
            else:
                w.call("approve_result", A, c, "approve_result", lead, "lead", {})
    # A-43: leave -> the lead reassigns what the system flagged
    for c in _open(["in_study", "awaiting_info", "implementation"]):
        if c.researcher and c.researcher.on_leave(day):
            lead = leads.get(c.team_id)
            rs = [u for u in pool(c.team_id) if u.id != c.researcher_id]
            if lead and rs and budget.take(lead.id):
                r = min(rs, key=lambda u: (_load(u.id), u.id))
                w.call("reassign", perform, c, "reassign", lead, "lead", {"researcher_id": r.id})


def act_researcher(w, day, budget):
    from app.models import Request, Team
    from app.services import transitions
    from app.services.actions import perform
    A = transitions.apply
    depts = [t for t in Team.query.filter_by(kind="internal_dept")]
    for c in _open(["in_study", "implementation", "awaiting_info"]):
        u = c.researcher
        if u is None or u.on_leave(day) or not budget.take(u.id):
            continue
        p = w.plan.get(c.id) or draw_plan(w, c, c.beneficiary_category, False)
        w.plan[c.id] = p
        if c.state == "in_study":
            asked_provider = Request.query.filter(Request.complaint_id == c.id, Request.target == "provider").first()
            from app.models import InboxItem
            heard = not InboxItem.query.filter_by(complaint_id=c.id, kind="referral").first() and not asked_provider
            if heard:                                                     # A-56: routed direct, hear the provider first
                w.call("open_request:provider", A, c, "open_request", u, "researcher",
                       {"target": "provider", "questions": ["أرفقوا سجل الخدمة والفواتير.", "ما إجراؤكم في البلاغ؟"]})
                continue
            if p["dept_request"] and not Request.query.filter_by(complaint_id=c.id, target="dept").first() and depts:
                w.call("open_request:dept", A, c, "open_request", u, "researcher",
                       {"target": "dept", "team_id": w.rng.choice(depts).id, "questions": ["هل لدى الشركة مخالفات مشابهة؟"]})
                continue
            cx = c.complexity or "medium"
            if _since(w, c, "in_study") >= p["study_days"][cx] or False:
                w.call("submit_result", A, c, "submit_result", u, "researcher", {
                    "summary": "ملخص الشكوى.", "facts": "الوقائع من السجلات.", "analysis": "التحليل.",
                    "recommendation": "التوصية.", "proposed_type": p["proposed"], "violation_referral": "1" if p["violation"] else ""})
        elif c.state == "implementation" and c.decision:
            for a in c.decision.actions:
                if a.status == "submitted":
                    if p["evidence_bad"] and a.reject_count == 0:
                        w.call("reject_evidence", perform, c, "reject_evidence", u, "researcher",
                               {"action_id": a.id, "reason": "الدليل لا يثبت الإرجاع."})
                    else:
                        w.call("accept_evidence", perform, c, "accept_evidence", u, "researcher", {"action_id": a.id})
            c2 = c
            acts = c2.decision.actions if c2.decision else []
            if acts and all(a.status == "accepted" for a in acts):
                w.call("close_implemented", A, c2, "close_implemented", u, "researcher", {})
            elif acts and (any(a.reject_count >= 2 for a in acts) or (c2.decision.implementation_due and day > c2.decision.implementation_due)):
                w.call("close_non_compliance", A, c2, "close_non_compliance", u, "researcher", {})


def act_delegate(w, day, budget):
    from app.services import transitions
    A = transitions.apply
    for c in _open(["at_delegate"]):
        d = c.delegate
        if d is None or not budget.take(d.id):
            continue
        p = w.plan.get(c.id) or {}
        ptype = (c.current_result.proposed_type if c.current_result else None) or p.get("proposed", "accept_action")
        if ptype == "reject" or w.rng.random() < .06:
            w.call("refer_to_committee", A, c, "refer_to_committee", d, "delegate", {"reason": "قرار رفض يحتاج اللجنة."})
            continue
        form = {"decision_type": ptype, "body": "قرار العضو المفوّض.",
                "actions": [] if ptype == "settlement" else ["إرجاع المبلغ للمستفيد"], "implementation_workdays": 10}
        w.call("record_decision:delegate", A, c, "record_decision", d, "delegate", form)


def act_committee(w, day, budget):
    from app.extensions import db
    from app.models import AgendaItem, CommitteeSession
    from app.services import transitions
    A = transitions.apply
    sec = users("committee")
    if not sec:
        return
    u = sec[0]
    for c in _open(["at_committee"]):
        ai = (AgendaItem.query.filter_by(complaint_id=c.id).join(CommitteeSession)
              .order_by(CommitteeSession.held_on.desc()).first())
        if ai is None or db.session.get(CommitteeSession, ai.session_id).held_on > day or not budget.take(u.id):
            continue
        p = w.plan.get(c.id) or {}
        if w.rng.random() < .08 and c.committee_return_count == 0:
            w.call("return_for_study", A, c, "return_for_study", u, "committee", {"notes": "استكمال الدراسة بإفادة الشركة."})
            continue
        ptype = (c.current_result.proposed_type if c.current_result else None) or p.get("proposed", "accept_action")
        form = {"decision_type": ptype, "body": "قرار اللجنة.",
                "actions": [] if ptype in ("settlement", "reject") else ["إرجاع المبلغ للمستفيد"],
                "implementation_workdays": 10, "violation_referral": "1" if p.get("violation") else ""}
        w.call("record_decision:committee", A, c, "record_decision", u, "committee", form)


def act_manager(w, day, budget):
    from app.domain.state_machine import MACHINE
    from app.extensions import db
    from app.models import Complaint, Escalation
    from app.services.actions import perform
    mgr = users("manager")
    if not mgr:
        return
    m = mgr[0]
    seen = set()
    for e in Escalation.query.filter_by(level="manager", outcome=None, decided_at=None).order_by(Escalation.created_at):
        if e.complaint_id in seen or not budget.take(m.id):
            continue
        seen.add(e.complaint_id)
        c = db.session.get(Complaint, e.complaint_id)
        acts = [a["action"] for a in MACHINE.in_state_actions(c.state, "manager")]
        if "reassign_escalated" in acts and (c.state != "at_delegate" or (e.ai_suggestion or {}).get("user_id")):
            w.call("reassign_escalated", perform, c, "reassign_escalated", m, "manager",
                   {"escalation_id": e.id, "note": "يُرجى التصرف اليوم."})
        elif "follow_up_escalated" in acts:
            w.call("follow_up_escalated", perform, c, "follow_up_escalated", m, "manager", {"note": "متابعة."})
        elif "follow_up_committee" in acts:
            w.call("follow_up_committee", perform, c, "follow_up_committee", m, "manager", {"note": "متابعة."})
        else:
            w.refusals[("manager_no_action", c.state)] += 1


def leaves(w, day):
    """About 3% of researchers start a 5-10 day leave each week (Sunday)."""
    from app.extensions import db
    from app.models import StaffLeave
    if day.weekday() != 6:
        return
    for u in users("researcher"):
        if w.rng.random() < .03 and not u.on_leave(day):
            db.session.add(StaffLeave(user_id=u.id, starts_on=day, ends_on=day + timedelta(days=w.rng.randint(5, 10))))
    db.session.commit()


# ------------------------------------------------------------------------------------------------ checks
OPEN = ["submitted", "triage", "awaiting_completion", "referred", "awaiting_evaluation", "assigned", "in_study",
        "awaiting_info", "pending_approval", "at_committee", "at_delegate", "implementation"]


def invariants(w: World, day: date):
    from app.domain.state_machine import MACHINE
    from app.models import Complaint, Escalation, InboxItem, Request
    from app.services.records import verify_chain
    v = []
    for c in Complaint.query.filter(Complaint.state.in_(OPEN)).all():
        st = MACHINE.states[c.state]
        clock = (st.get("sla") or {}).get("clock")
        running = [k for k in c.clocks if k.stopped_at is None]
        if clock and c.state != "awaiting_info" and not any(k.clock == clock for k in running):
            v.append(("no_running_clock", c.state, c.ref_no))
        own = [k.clock for k in running if k.request_id is None and k.paused_at is None]   # a paused clock waits (A-29)
        if len(own) > 1:
            v.append(("two_state_clocks", c.state, c.ref_no, own))
        reqs = Request.query.filter_by(complaint_id=c.id, status="open", kind="info").count()
        if c.state == "awaiting_info" and reqs == 0:
            v.append(("awaiting_info_without_request", c.state, c.ref_no))
        if c.state == "in_study" and reqs:
            v.append(("in_study_with_open_request", c.state, c.ref_no))
        if c.state in ("in_study", "awaiting_info", "implementation") and not c.researcher_id:
            v.append(("no_researcher", c.state, c.ref_no))
        if c.state == "at_delegate" and not c.delegate_id:
            v.append(("no_delegate", c.state, c.ref_no))
        if c.state == "referred" and not InboxItem.query.filter_by(complaint_id=c.id, kind="referral", status="open").first():
            v.append(("referred_without_inbox_item", c.state, c.ref_no))
        if c.state == "implementation" and not (c.decision and c.decision.actions):
            v.append(("implementation_without_actions", c.state, c.ref_no))
    for c in Complaint.query.filter(Complaint.state.in_(["closed", "withdrawn"])).all():
        if c.state == "closed" and not c.closure_reason:
            v.append(("closed_without_reason", c.state, c.ref_no))
        if Request.query.filter_by(complaint_id=c.id, status="open").count():
            v.append(("terminal_with_open_request", c.state, c.ref_no))
        if InboxItem.query.filter_by(complaint_id=c.id, status="open").count():
            v.append(("terminal_with_open_inbox_item", c.state, c.ref_no))
        if [k for k in c.clocks if k.stopped_at is None]:
            v.append(("terminal_with_running_clock", c.state, c.ref_no))
        if Escalation.query.filter_by(complaint_id=c.id, outcome=None).count():
            v.append(("terminal_with_open_escalation", c.state, c.ref_no))
    # audit chain on a sample
    sample = Complaint.query.filter(Complaint.state != "draft").order_by(Complaint.id.desc()).limit(25).all()
    for c in sample:
        if not verify_chain(c.id):
            v.append(("audit_chain_broken", c.state, c.ref_no))
    for x in v:
        w.violations.append({"day": day.isoformat(), "kind": x[0], "state": x[1], "ref": x[2]})
    return v


def stuck(w: World, day: date) -> list:
    """Open cases with no clock running and no action anyone could take: nobody will ever move them."""
    from app.domain.state_machine import MACHINE
    from app.models import Complaint
    out = []
    for c in Complaint.query.filter(Complaint.state.in_(OPEN)).all():
        if [k for k in c.clocks if k.stopped_at is None]:
            continue
        out.append(c.ref_no)
    return out


def metrics(w: World, day: date) -> dict:
    from app.models import Complaint, Escalation, Notification, User
    from sqlalchemy import func
    from app.extensions import db
    states = dict(db.session.query(Complaint.state, func.count()).group_by(Complaint.state).all())
    load = Counter(c.researcher_id for c in Complaint.query.filter(
        Complaint.state.in_(["in_study", "awaiting_info", "implementation"])).all())
    rs = users("researcher")
    loads = [load.get(u.id, 0) for u in rs] or [0]
    start, end = datetime.combine(day, time(0)), datetime.combine(day + timedelta(days=1), time(0))
    notes = Counter(n.user_id for n in Notification.query.filter(Notification.created_at >= start, Notification.created_at < end))
    return {"day": day.isoformat(), "workday": w.workday(day), "states": states,
            "open": sum(v for k, v in states.items() if k in OPEN),
            "researcher_load": {"mean": round(statistics.mean(loads), 1), "max": max(loads)},
            "notifications": {"total": sum(notes.values()), "max_per_user": max(notes.values() or [0]),
                              "users": len(notes)},
            "escalations_open": Escalation.query.filter_by(outcome=None).count()}


# ------------------------------------------------------------------------------------------------ report
def summary(w: World, started: date, ended: date) -> dict:
    from app.extensions import db
    from app.models import (AuditLog, Complaint, Decision, Escalation, Notification, SlaClock, User, UserRole)
    from sqlalchemy import func
    clocks = defaultdict(lambda: {"stopped": 0, "on_time": 0, "running": 0, "overdue_running": 0})
    now = SIM["now"]
    for k in SlaClock.query.all():
        s = clocks[k.clock]
        if k.stopped_at:
            s["stopped"] += 1
            s["on_time"] += k.stopped_at <= k.due_at
        else:
            s["running"] += 1
            s["overdue_running"] += now > k.due_at
    for s in clocks.values():
        s["on_time_pct"] = round(100 * s["on_time"] / s["stopped"], 1) if s["stopped"] else None
    closed = Complaint.query.filter(Complaint.state.in_(["closed", "withdrawn"]), Complaint.submitted_at.isnot(None)).all()
    lead_time = sorted(w.wd_between(c.submitted_at.date(), c.closed_at.date()) for c in closed if c.closed_at)
    q = lambda xs, p: xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None
    reasons = Counter((c.closure_reason or c.state) for c in closed)
    esc = Counter((e.level, e.outcome or "open") for e in Escalation.query.all())
    breaches = Counter((a.details or {}).get("clock") for a in AuditLog.query.filter_by(action="sla_breached"))
    timeouts = Counter(a.transition_id for a in AuditLog.query.filter(AuditLog.actor_role == "system", AuditLog.transition_id.isnot(None)))
    notes = Counter(n.user_id for n in Notification.query.all())
    days = max(1, (ended - started).days + 1)
    roles = {}
    for u in User.query.all():
        rs = list(u.roles)
        if rs:
            roles.setdefault(rs[0], []).append(notes.get(u.id, 0) / days)
    per_role = {r: {"mean": round(statistics.mean(v), 1), "max": round(max(v), 1)} for r, v in roles.items()}
    staff = Counter(r for (r,) in db.session.query(UserRole.role).all())
    return {
        "period": {"from": started.isoformat(), "to": ended.isoformat(), "calendar_days": days,
                   "workdays": w.wd_between(started, ended)},
        "volume": {"per_workday_target": w.args.per_day, "submitted": Complaint.query.filter(Complaint.submitted_at.isnot(None)).count(),
                   "closed_or_withdrawn": len(closed),
                   "open_at_end": Complaint.query.filter(Complaint.state.in_(OPEN)).count(),
                   "too_early_blocked": w.acts.get("too_early_blocked", 0)},
        "staffing": dict(staff),
        "closure_reasons": dict(reasons),
        "lead_time_workdays": {"median": q(lead_time, .5), "p90": q(lead_time, .9), "max": lead_time[-1] if lead_time else None},
        "sla_by_clock": dict(clocks),
        "breaches_by_clock": dict(breaches),
        "system_transitions": dict(timeouts),
        "escalations": {f"{a}:{b}": n for (a, b), n in esc.items()},
        "decisions": {f"{a}:{b}": n for (a, b), n in Counter((d.issued_via, d.decision_type) for d in Decision.query.all()).most_common()},
        "notifications_per_day_by_role": per_role,
        "actions": dict(w.acts.most_common()),
        "refusals": [{"action": a, "message": m, "n": n} for (a, m), n in w.refusals.most_common(40)],
        "errors": w.errors[:50], "errors_total": len(w.errors),
        "violations_total": len(w.violations),
        "violations_by_kind": dict(Counter(v["kind"] for v in w.violations)),
        "violations_first": w.violations[:30],
        "stuck_at_end": w.stuck_end,
    }


def run(args) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="cms-launch-"))
    start = date.fromisoformat(args.start)
    _patch_clock(start)
    app = build_app(tmp / "launch.db")
    with app.app_context():
        from app import init_db
        from app.extensions import db
        from app.seed import seed
        from app.services import timer
        init_db()
        at(start - timedelta(days=1), 8)
        seed()                                   # the demo organisation and its 40 cases are the day-0 backlog
        _patch_clock(start)
        w = World(args)
        staff_up(w)
        from app.models import Complaint
        for c in Complaint.query.filter(Complaint.state.in_(OPEN)):
            w.plan[c.id] = draw_plan(w, c, c.beneficiary_category or c.category, False)
        day = start
        for i in range(args.days):
            leaves(w, day)
            if w.workday(day):
                arrivals(w, day)
            day_of_people(w, day)
            for h in (7, 13, 18, 23):
                at(day, h)
                try:
                    st = timer.tick(SIM["now"])
                    for e in st.get("errors", []):
                        w.errors.append({"day": day.isoformat(), "action": "timer", "error": e, "where": ""})
                except Exception as e:
                    db.session.rollback()
                    w.errors.append({"day": day.isoformat(), "action": "timer", "error": f"{type(e).__name__}: {e}"[:300],
                                     "where": traceback.format_exc().strip().splitlines()[-3][:200]})
            db.session.expire_all()
            invariants(w, day)
            m = metrics(w, day)
            w.daily.append(m)
            if not args.quiet:
                print(f"{day} open={m['open']:5d} load={m['researcher_load']} notes={m['notifications']['total']:5d} "
                      f"esc={m['escalations_open']:4d} err={len(w.errors)} viol={len(w.violations)}", flush=True)
            day += timedelta(days=1)
        w.stuck_end = stuck(w, day)
        out = summary(w, start, day - timedelta(days=1))
        out["daily"] = w.daily
        out["args"] = vars(args)
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=42, help="calendar days to run")
    ap.add_argument("--per-day", type=int, default=150, help="new complaints per workday (A-49 baseline: 150)")
    ap.add_argument("--start", default="2027-01-03", help="first day (a Sunday)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--staffing", choices=["a49", "demo"], default="a49")
    ap.add_argument("--leads-per", type=int, default=12, help="researchers per team lead (0 = one lead per team)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    res = run(args)
    text = json.dumps(res, ensure_ascii=False, indent=1, default=str)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    keys = ["period", "volume", "closure_reasons", "lead_time_workdays", "errors_total", "violations_total",
            "violations_by_kind", "stuck_at_end"]
    print(json.dumps({k: res[k] for k in keys}, ensure_ascii=False, indent=1, default=str))
    return 1 if res["errors_total"] or res["violations_total"] else 0


if __name__ == "__main__":
    sys.exit(main())
