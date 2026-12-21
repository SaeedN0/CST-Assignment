"""Internal portal: worklists, the case workspace (actions panel from the state machine),
escalations (E-01), dashboard (M-01) and administration (A-01..A-04)."""
import hashlib
import secrets
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from ..domain import clock as clk
from ..domain import labels
from ..domain.state_machine import MACHINE
from ..extensions import db
from ..models import (AgendaItem, Category, CategoryKeyword, ClassificationSuggestion, CommitteeSession, Complaint,
                      Escalation, Evaluation, Holiday, IntegrationLog, Message, Provider, ProviderApiKey,
                      ReferralResponse, Request, SlaClock, SlaPolicy, Survey, Team, User, UserRole)
from ..services import sla
from ..services.access import active_role, get_complaint_or_deny, scope_query
from ..services.transitions import build_ctx
from ..services.views import clock_for_state, timeline
from .common import open_requests_for, requires_role, run_action

bp = Blueprint("staff", __name__, url_prefix="/staff")
CASE_ROLES = ("triage", "lead", "researcher", "dept", "committee", "delegate", "manager")


# ---------------------------------------------------------------- worklists
LIST_CAP = 300                                             # rows rendered; the rest is reached by search


@bp.get("/")
@requires_role(*CASE_ROLES)
def worklist():
    role = active_role()
    show = request.args.get("show", "open")
    q = scope_query(current_user, role)
    if show in ("open", "mine"):
        q = q.filter(Complaint.state.notin_(["closed", "withdrawn"]))
    term = (request.args.get("q") or "").strip()
    if term:                                               # search by reference, service number or subject
        like = f"%{term}%"
        q = q.filter(db.or_(Complaint.ref_no.ilike(like), Complaint.service_number.ilike(like), Complaint.subject.ilike(like)))
    items = []
    # BUG-42 (launch simulation): order by the nearest running deadline BEFORE the cap, so at volume the most overdue
    # complaints are the ones shown, not the newest ones
    from ..models import SlaClock
    due = (db.session.query(SlaClock.complaint_id, db.func.min(SlaClock.due_at).label("due"))
           .filter(SlaClock.stopped_at.is_(None), SlaClock.paused_at.is_(None)).group_by(SlaClock.complaint_id).subquery())
    total = q.count()
    rows = (q.outerjoin(due, due.c.complaint_id == Complaint.id)
            .order_by(due.c.due.is_(None), due.c.due, Complaint.id.desc()).limit(LIST_CAP).all())
    for c in rows:
        k = clock_for_state(c)
        acts = [a for a in MACHINE.available(c.state, role, build_ctx(c, current_user, role, {})) if a.enabled and a.transition]
        acts = [a.action for a in acts]
        today_ = clk.today()
        if role == "lead" and c.researcher and c.researcher.on_leave(today_) and c.state in ("in_study", "awaiting_info", "implementation"):
            acts.append("reassign")                        # A-43: the researcher's leave started
        if role == "researcher" and c.state == "implementation" and c.decision and \
                any(x.status == "submitted" for x in c.decision.actions):
            acts.append("accept_evidence")                 # evidence waiting for her
        if role == "dept":
            acts = [a for a in acts if open_requests_for(c, "dept", current_user)]
        items.append(dict(c=c, clock=k, due=k.due_at if k else datetime.max, acts=acts))
    if show == "mine":
        items = [x for x in items if x["acts"]]
    items.sort(key=lambda x: (not x["acts"], x["due"]))          # what needs me first, then nearest deadline
    title = {"triage": "الوارد للفرز", "lead": "شكاوى الفريق", "researcher": "الشكاوى المسندة إليّ", "dept": "طلبات الإيضاح الواردة",
             "committee": "الشكاوى المرفوعة للجنة", "delegate": "القرارات المفوّضة", "manager": "شكاوى الإدارة"}[role]
    sessions = []
    if role == "committee":
        sessions = CommitteeSession.query.filter(CommitteeSession.held_on >= clk.today()) \
            .order_by(CommitteeSession.held_on).limit(6).all()
    return render_template("staff/worklist.html", items=items, title=title, show=show, sessions=sessions, q=term,
                           total=total, cap=LIST_CAP)


# ---------------------------------------------------------------- case workspace
@bp.get("/c/<int:cid>")
@requires_role(*CASE_ROLES)
def case(cid):
    role = active_role()
    c = get_complaint_or_deny(cid, current_user, role)
    if role == "dept":
        return render_template("staff/dept_case.html", c=c, reqs=open_requests_for(c, "dept", current_user),
                               answered=[r for r in c.requests if r.target == "dept" and r.target_team_id == current_user.team_id
                                         and r.status != "open"],
                               teams=Team.query.filter_by(kind="internal_dept").all())
    ctx = build_ctx(c, current_user, role, {})
    avail = MACHINE.available(c.state, role, ctx)
    today = clk.today()
    researchers = []
    if any(a.action in ("assign_researcher", "reassign") for a in avail):
        for u in User.query.join(UserRole).filter(UserRole.role == "researcher", User.team_id == (c.team_id or current_user.team_id)):
            load = Complaint.query.filter(Complaint.researcher_id == u.id, Complaint.state.in_(["in_study", "awaiting_info"])).count()
            researchers.append(dict(u=u, load=load, leave=u.on_leave(today), active=u.is_active))
        researchers.sort(key=lambda r: (r["leave"], r["load"]))
    suggestion = ClassificationSuggestion.query.filter_by(complaint_id=c.id).order_by(ClassificationSuggestion.id.desc()).first()
    similar = 0
    if c.category_id or (suggestion and suggestion.suggested_category_id):
        cat_id = c.category_id or suggestion.suggested_category_id
        similar = Complaint.query.filter(Complaint.provider_id == c.provider_id, Complaint.category_id == cat_id,
                                         Complaint.submitted_at >= clk.now() - timedelta(days=30), Complaint.id != c.id).count()
    dup = Complaint.query.filter(Complaint.beneficiary_id == c.beneficiary_id, Complaint.provider_id == c.provider_id,
                                 Complaint.service_number == c.service_number, Complaint.id != c.id,
                                 Complaint.state.notin_(["closed", "withdrawn", "draft"])).all()
    visible = {x.id for x in scope_query(current_user, role).filter(Complaint.id.in_([d.id for d in dup]))} if dup else set()
    return render_template("staff/case.html", c=c, avail=avail, avail_names={a.action for a in avail if a.enabled},
                           rows=timeline(c, "staff"), clock=clock_for_state(c), researchers=researchers,
                           suggestion=suggestion, similar=similar, duplicates=dup, dup_visible=visible,
                           categories=Category.query.filter_by(is_active=True).filter(Category.out_of_scope_to.is_(None)).all(),
                           depts=Team.query.filter_by(kind="internal_dept").all(),
                           notes=Message.query.filter_by(complaint_id=c.id).order_by(Message.id).all(),
                           request_clocks={k.request_id: k for k in c.clocks if k.request_id},
                           escalations=Escalation.query.filter_by(complaint_id=c.id).order_by(Escalation.id.desc()).all())


@bp.post("/c/<int:cid>/act/<action>")
@requires_role(*CASE_ROLES)
def act(cid, action):
    role = active_role()
    c = get_complaint_or_deny(cid, current_user, role)
    ok = run_action(c, action, role)
    still = scope_query(current_user, role).filter(Complaint.id == c.id).first()
    if request.form.get("back") == "escalations":
        return redirect(url_for("staff.escalations"))
    return redirect(url_for("staff.case", cid=c.id) if still else url_for("staff.worklist"))


# ---------------------------------------------------------------- escalations (E-01, A-48)
@bp.get("/escalations")
@requires_role("manager")
def escalations():
    open_ = Escalation.query.filter_by(level="manager", outcome=None, recipient_id=current_user.id).order_by(Escalation.id).all()
    done = Escalation.query.filter(Escalation.level == "manager", Escalation.outcome.isnot(None),
                                   Escalation.recipient_id == current_user.id).order_by(Escalation.id.desc()).limit(10).all()
    team_people = {}
    for e in open_:
        c = e.complaint
        if c.state == "at_delegate":
            team_people[e.id] = [u for u in User.query.join(UserRole).filter(UserRole.role == "delegate", User.is_active.is_(True))
                                 if u.id != c.delegate_id and not u.on_leave(clk.today())]
        elif c.team_id:
            team_people[e.id] = [u for u in User.query.join(UserRole).filter(UserRole.role == "researcher", User.team_id == c.team_id)
                                 if not u.on_leave(clk.today())]
    return render_template("staff/escalations.html", open_=open_, done=done, team_people=team_people, sla_clock=clock_for_state)


# ---------------------------------------------------------------- CSV export (FR-RPT-04)
@bp.get("/export.csv")
@requires_role("exec", "lead", "manager")
def export_csv():
    """Aggregate-safe list: no beneficiary identity (exec sees aggregates only, A-11); UTF-8 BOM for Excel."""
    import csv
    import io
    from flask import Response
    from ..domain.labels import CLOSURE
    role = active_role()
    q = Complaint.query.filter(Complaint.state != "draft")
    if role == "lead":
        q = scope_query(current_user, role)
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf)
    w.writerow(["الرقم المرجعي", "مقدم الخدمة", "التصنيف", "التعقيد", "حساسة", "الحالة", "سبب الإغلاق", "تاريخ التقديم", "تاريخ الإغلاق"])
    for c in q.order_by(Complaint.id):
        w.writerow([c.ref_no or "", c.provider.name if c.provider else "", c.category.name if c.category else "",
                    c.complexity or "", "نعم" if c.sensitive else "", MACHINE.label(c.state),
                    CLOSURE.get(c.closure_reason or "", c.closure_reason or ""),
                    c.submitted_at.date().isoformat() if c.submitted_at else "", c.closed_at.date().isoformat() if c.closed_at else ""])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=complaints.csv"})


# ---------------------------------------------------------------- dashboard (M-01)
@bp.get("/dashboard")
@requires_role("exec", "lead", "manager")
def dashboard():
    now = clk.now()
    since = now - timedelta(days=30)
    cal = sla.calendar()
    q = Complaint.query.filter(Complaint.state != "draft")
    new30 = q.filter(Complaint.submitted_at >= since).count()
    closed = q.filter(Complaint.state == "closed").all()
    by_reason = Counter(c.closure_reason for c in closed)
    referral_closed = by_reason["resolved_by_referral"] + by_reason["resolved_by_silence"]
    pct_referral = round(100 * referral_closed / len(closed)) if closed else 0
    durations = [cal.workdays_between(c.submitted_at.date(), c.closed_at.date()) for c in closed if c.submitted_at and c.closed_at]
    avg_close = round(sum(durations) / len(durations), 1) if durations else 0
    ratings = [s.rating for s in Survey.query.all()]
    sat = round(sum(ratings) / len(ratings), 1) if ratings else 0
    no_call = round(100 * sum(1 for s in Survey.query.all() if not s.needed_to_call) / len(ratings)) if ratings else 0
    overdue = sum(1 for k in SlaClock.query.filter(SlaClock.stopped_at.is_(None), SlaClock.paused_at.is_(None),
                                                    SlaClock.request_id.is_(None)).all()
                  if k.due_at < now and k.complaint.state not in ("closed", "withdrawn"))
    open_by_state = Counter(c.state for c in q.filter(Complaint.state.notin_(["closed", "withdrawn"])).all())
    providers = Provider.query.order_by(Provider.id).all()
    cats = Category.query.filter(Category.out_of_scope_to.is_(None)).order_by(Category.id).all()
    heat = defaultdict(int)
    for c in q.filter(Complaint.category_id.isnot(None)).all():
        heat[(c.provider_id, c.category_id)] += 1
    prev = Counter((c.provider_id, c.category_id) for c in q.filter(Complaint.submitted_at < since,
                                                                     Complaint.submitted_at >= since - timedelta(days=30)))
    compliance = []
    for p in providers:
        referred = [c for c in q.filter_by(provider_id=p.id).all() if any(a.transition_id == "T07" for a in c.audit)]
        if not referred:
            continue
        responded = ReferralResponse.query.join(Complaint).filter(Complaint.provider_id == p.id).count()
        timeouts = sum(1 for c in referred if any(a.transition_id == "T11" for a in c.audit))
        resolved = sum(1 for c in referred if c.closure_reason == "resolved_by_referral")
        pct = round(100 * responded / len(referred)) if referred else 0
        compliance.append(dict(p=p, referrals=len(referred), pct=pct, timeouts=timeouts,
                               resolved=round(100 * resolved / len(referred)) if referred else 0))
    compliance.sort(key=lambda x: x["pct"])
    top = max(heat.items(), key=lambda kv: kv[1], default=None)
    exec_esc = Escalation.query.filter_by(level="exec", outcome=None).count()
    sugg = ClassificationSuggestion.query.filter(ClassificationSuggestion.outcome.isnot(None)).all()
    acc = round(100 * sum(1 for s in sugg if s.outcome == "accepted") / len(sugg)) if sugg else 0
    weekly = []                       # 8 weeks of intake vs closure: the one trend chart (Chart.js)
    for w in range(7, -1, -1):
        a, b = now - timedelta(days=7 * (w + 1)), now - timedelta(days=7 * w)
        weekly.append(dict(label=b.strftime("%d/%m"),
                           new=q.filter(Complaint.submitted_at >= a, Complaint.submitted_at < b).count(),
                           closed=q.filter(Complaint.closed_at >= a, Complaint.closed_at < b).count()))
    return render_template("staff/dashboard.html", new30=new30, pct_referral=pct_referral, avg_close=avg_close, sat=sat,
                           no_call=no_call, overdue=overdue, open_by_state=open_by_state, by_reason=by_reason,
                           providers=providers, cats=cats, heat=heat, prev=prev, compliance=compliance, top=top,
                           exec_esc=exec_esc, ai_accuracy=acc, ai_n=len(sugg), weekly=weekly)


# ---------------------------------------------------------------- administration (A-01..A-04)
@bp.route("/admin/users", methods=["GET", "POST"])
@requires_role("admin")
def admin_users():
    """FR-ADM-01: create internal and provider accounts, set roles and team; disable, never delete (FR-DOC-03)."""
    if request.method == "POST":
        op = request.form.get("op", "toggle")
        if op == "toggle":
            u = db.session.get(User, int(request.form["user_id"])) or abort(404)
            if u.id == current_user.id:
                flash("لا يمكنك تعطيل حسابك", "error")
            else:
                u.is_active = not u.is_active
                db.session.commit()
                flash(("فُعّل" if u.is_active else "عُطّل") + f" حساب {u.full_name}", "success")
            return redirect(url_for("staff.admin_users"))
        u = db.session.get(User, int(request.form["user_id"])) if op == "edit" else None
        if op == "edit" and u is None:
            abort(404)
        err = _save_user(u)
        if err:
            flash(err, "error")
            return redirect(url_for("staff.admin_users", edit=request.form.get("user_id")) + "#user-form")
        return redirect(url_for("staff.admin_users"))
    users = User.query.filter(User.kind != "beneficiary").order_by(User.kind, User.id).all()
    edit = db.session.get(User, int(request.args["edit"])) if request.args.get("edit", "").isdigit() else None
    return render_template("admin/users.html", users=users, today=clk.today(), edit=edit, staff_roles=STAFF_ROLE_CHOICES,
                           teams=Team.query.order_by(Team.id).all(), providers=Provider.query.order_by(Provider.id).all())


STAFF_ROLE_CHOICES = ["triage", "lead", "researcher", "dept", "committee", "delegate", "manager", "exec", "admin"]
TEAM_ROLES = {"triage", "lead", "researcher", "dept"}


def _save_user(u):
    import re
    import secrets
    from werkzeug.security import generate_password_hash
    f = request.form
    name, email = (f.get("full_name") or "").strip(), (f.get("email") or "").strip().lower()
    kind = "provider" if f.get("kind") == "provider" else "staff"
    roles = ["provider"] if kind == "provider" else [r for r in f.getlist("roles") if r in STAFF_ROLE_CHOICES]
    team_id = int(f["team_id"]) if f.get("team_id", "").isdigit() and kind == "staff" else None
    provider_id = int(f["provider_id"]) if f.get("provider_id", "").isdigit() and kind == "provider" else None
    if len(name) < 3 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return "أدخل الاسم والبريد الإلكتروني بشكل صحيح"
    if not roles:
        return "اختر دوراً واحداً على الأقل"
    if kind == "provider" and not provider_id:
        return "اختر مقدم الخدمة لحساب البوابة"
    if TEAM_ROLES & set(roles) and not team_id:
        return "أدوار الفرز ورئيس الفريق والباحث والإدارة الداخلية تحتاج فريقاً"
    if u is not None and u.id == current_user.id:
        return "لا تعدّل حسابك بنفسك: يعدّله مدير نظام آخر (فصل المهام)"
    if u is not None and u.kind == "beneficiary":
        return "حسابات المستفيدين لا تُدار من هنا"
    if "admin" in roles and len(roles) > 1:
        return "دور مدير النظام لا يُجمع مع أدوار معالجة الشكاوى (فصل المهام)"
    if u is not None and "admin" in u.roles and "admin" not in roles and \
            User.query.join(UserRole).filter(UserRole.role == "admin", User.is_active.is_(True)).count() <= 1:
        return "لا يمكن إزالة آخر مدير نظام"
    clash = User.query.filter(db.func.lower(User.email) == email).first()
    if clash and (u is None or clash.id != u.id):
        return "البريد مستخدم لحساب آخر"
    temp = None
    if u is None:
        temp = "Cms@" + secrets.token_hex(3)
        u = User(kind=kind, password_hash=generate_password_hash(temp))
        db.session.add(u)
    u.full_name, u.email, u.team_id, u.provider_id = name, email, team_id, provider_id
    db.session.flush()
    UserRole.query.filter_by(user_id=u.id).delete()
    for r in roles:
        db.session.add(UserRole(user_id=u.id, role=r))
    db.session.commit()
    if temp:
        flash(f"أُنشئ حساب {name}. كلمة مرور مؤقتة: {temp} (يغيّرها من \"نسيت كلمة المرور\")", "success")
    else:
        flash(f"حُدّث حساب {name}", "success")
    return None


@bp.route("/admin/categories", methods=["GET", "POST"])
@requires_role("admin")
def admin_categories():
    if request.method == "POST":
        cat = db.session.get(Category, int(request.form["category_id"])) or abort(404)
        cat.default_team_id = int(request.form["team_id"]) if request.form.get("team_id") else None
        words = {w.strip() for w in request.form.get("keywords", "").replace("،", ",").split(",") if w.strip()}
        CategoryKeyword.query.filter_by(category_id=cat.id).delete()
        for w in sorted(words):
            db.session.add(CategoryKeyword(category_id=cat.id, keyword=w))
        db.session.commit()
        flash(f"حُفظ التصنيف {cat.name}. يسري على الشكاوى الجديدة فقط", "success")
        return redirect(url_for("staff.admin_categories"))
    stats = {}
    for cat in Category.query.all():
        s = ClassificationSuggestion.query.filter_by(suggested_category_id=cat.id).filter(ClassificationSuggestion.outcome.isnot(None)).all()
        stats[cat.id] = (len(s), sum(1 for x in s if x.outcome == "accepted"))
    return render_template("admin/categories.html", cats=Category.query.order_by(Category.id).all(),
                           teams=Team.query.filter_by(kind="study").all(), stats=stats)


@bp.route("/admin/sla", methods=["GET", "POST"])
@requires_role("admin")
def admin_sla():
    if request.method == "POST":
        if request.form.get("holiday_day"):
            from datetime import date
            db.session.add(Holiday(day=date.fromisoformat(request.form["holiday_day"]), name=request.form.get("holiday_name") or "عطلة"))
        for key, val in request.form.items():
            if key.startswith("days_") and val:
                clock_, _, cx = key[5:].partition("__")
                cur = sla.policy_days(clock_, cx or None)
                if int(val) != cur:      # a new row from now on: running clocks keep their deadline
                    db.session.add(SlaPolicy(clock=clock_, complexity=cx or None, workdays=int(val), valid_from=clk.now()))
        db.session.commit()
        flash("حُفظت المهل. التغيير يسري على المراحل التي تبدأ من الآن", "success")
        return redirect(url_for("staff.admin_sla"))
    rows = []
    for clock_, cx, label in [("triage", None, "مقدمة / قيد الفرز"), ("completion", None, "بانتظار استكمال المستفيد"),
                              ("referral", None, "محالة لمقدم الخدمة"), ("evaluation", None, "بانتظار تقييم المستفيد"),
                              ("assignment", None, "مسندة للفريق"), ("study", "simple", "الدراسة: بسيطة"),
                              ("study", "medium", "الدراسة: متوسطة"), ("study", "complex", "الدراسة: معقدة"),
                              ("request", None, "طلب إفادة أو إيضاح"), ("approval", None, "بانتظار اعتماد رئيس الفريق"),
                              ("committee", None, "لدى اللجنة"), ("delegate", None, "لدى عضو مفوّض")]:
        rows.append(dict(clock=clock_, cx=cx, label=label, days=sla.policy_days(clock_, cx)))
    return render_template("admin/sla.html", rows=rows, holidays=Holiday.query.order_by(Holiday.day).all())


@bp.route("/admin/providers", methods=["GET", "POST"])
@requires_role("admin")
def admin_providers():
    new_key = None
    if request.method == "POST":
        p = db.session.get(Provider, int(request.form["provider_id"])) or abort(404)
        if request.form.get("do") == "mode":
            p.integration_mode = request.form["mode"]
        elif request.form.get("do") == "new_key":
            for k in ProviderApiKey.query.filter_by(provider_id=p.id, revoked_at=None):
                k.revoked_at = clk.now()
            new_key = "cms_live_" + secrets.token_hex(16)
            db.session.add(ProviderApiKey(provider_id=p.id, key_prefix=new_key[:9] + "…" + new_key[-4:],
                                          key_hash=hashlib.sha256(new_key.encode()).hexdigest()))
            flash("انسخ المفتاح الآن: يُعرض مرة واحدة فقط ولا يُخزن إلا مُجزّأً", "warning")
        elif request.form.get("do") == "revoke":
            for k in ProviderApiKey.query.filter_by(provider_id=p.id, revoked_at=None):
                k.revoked_at = clk.now()
            flash("أُلغي المفتاح: توقف الربط فوراً، وبقي الرد من البوابة متاحاً", "success")
        db.session.commit()
    providers = Provider.query.order_by(Provider.id).all()
    logs = IntegrationLog.query.order_by(IntegrationLog.id.desc()).limit(15).all()
    stats = {}
    for p in providers:
        rows = IntegrationLog.query.filter_by(provider_id=p.id).all()
        fails = sum(1 for r in rows if r.status in ("error", "timeout"))
        stats[p.id] = (len(rows), round(100 * fails / len(rows)) if rows else 0)
    keys = {p.id: ProviderApiKey.query.filter_by(provider_id=p.id, revoked_at=None).first() for p in providers}
    return render_template("admin/providers.html", providers=providers, logs=logs, stats=stats, keys=keys, new_key=new_key)
