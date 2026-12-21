"""Helpers shared by the portals: context (role, nav, unread), form parsing, running an action."""
from functools import wraps

from sqlalchemy.exc import IntegrityError
from flask import abort, flash, request, url_for
from flask_login import current_user
from sqlalchemy.orm.exc import StaleDataError

from ..domain import clock as clk
from ..domain.state_machine import MACHINE, TransitionError
from ..extensions import db
from ..models import Complaint, Escalation, Notification, Request
from ..services import actions as in_state
from ..services import files, transitions
from ..services.access import active_role, scope_query

PORTAL = {"beneficiary": "بوابة المستفيدين", "provider": "بوابة مقدمي الخدمات"}


def requires_role(*roles):
    """Layer 2 (05-design §5.1). Layer 3 (record scope) is access.get_complaint_or_deny."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not current_user.is_authenticated:
                from flask_login import login_url
                from flask import redirect
                return redirect(login_url("auth.login", next_url=request.url))
            if active_role() not in roles:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def nav_for(role: str) -> list[dict]:
    ep = request.endpoint or ""
    items = {
        "beneficiary": [("beneficiary.dashboard", "الشكاوى المقدمة", "home"), ("beneficiary.new", "شكوى جديدة", "plus"),
                        ("auth.notifications", "الإشعارات", "bell")],
        "provider": [("provider.inbox", "الصندوق", "inbox"), ("provider.api_help", "الربط التقني (API)", "link")],
        "exec": [("staff.dashboard", "لوحة المؤشرات", "chart")],
        "admin": [("staff.admin_users", "المستخدمون والأدوار", "users"), ("staff.admin_categories", "التصنيفات والتوجيه", "list"),
                  ("staff.admin_sla", "المهل وأيام العمل", "clock"), ("staff.admin_providers", "مقدمو الخدمات والتكامل", "link")],
        "manager": [("staff.escalations", "المتصاعدة", "alert"), ("staff.worklist", "شكاوى الإدارة", "list"),
                    ("staff.dashboard", "لوحة المؤشرات", "chart")],
        "lead": [("staff.worklist", "شكاوى الفريق", "users"), ("staff.dashboard", "مؤشرات", "chart")],
    }.get(role, [("staff.worklist", {"triage": "الوارد للفرز", "researcher": "الشكاوى المسندة إليّ", "dept": "طلبات الإيضاح",
                                     "committee": "الشكاوى المرفوعة", "delegate": "القرارات المفوّضة"}.get(role, "القائمة"), "inbox")])
    out = []
    for endpoint, label, ic in items:
        count = None
        if endpoint == "staff.worklist" and role not in ("lead", "manager"):
            count = scope_query(current_user, role).filter(Complaint.state.notin_(["closed", "withdrawn"])).count() or None
        if endpoint == "staff.escalations":
            count = Escalation.query.filter_by(level="manager", outcome=None, recipient_id=current_user.id).count() or None
        out.append(dict(url=url_for(endpoint), label=label, icon=ic, active=ep == endpoint, count=count, alert=bool(count)))
    return out


def context():
    role = active_role()
    unread = 0
    if current_user.is_authenticated:
        unread = Notification.query.filter_by(user_id=current_user.id, channel="in_app", read_at=None).count()
    return dict(role=role, nav=nav_for(role) if role else [], unread=unread, today=clk.today(),
                portal_name=PORTAL.get(role, "البوابة الداخلية" if role else "بوابة المستفيدين"))


def parse_form() -> dict:
    """Turn the HTML form into the dict the services expect (lists, answers)."""
    f = request.form
    out = {k: v for k, v in f.items() if k != "csrf_token"}
    out["reasons"] = f.getlist("reasons")
    for k in ("questions", "actions"):
        if k in f:
            out[k] = [line.strip() for line in f[k].splitlines() if line.strip()]
    out["answers"] = {k.split("_", 1)[1]: v for k, v in f.items() if k.startswith("answer_")}
    return out


UPLOAD_RULES = {  # action -> (source, visibility) for files sent with a transition
    "provide_completion": ("beneficiary", "all"), "respond_referral": ("provider", "all"),
    "respond_request": (None, "internal"), "add_info": ("beneficiary", "all"),
}


def run_action(c: Complaint, action: str, role: str) -> bool:
    """One entry point for every button: a transition (state change) or an in-state action."""
    form = parse_form()
    uploads = [u for u in request.files.getlist("files") if u and u.filename]
    is_transition = bool(MACHINE.candidates(c.state, action, role))
    saved = []
    try:
        if is_transition:
            if uploads:
                src, visibility = UPLOAD_RULES.get(action, ("staff", "internal"))
                src = src or {"provider": "provider", "dept": "dept", "beneficiary": "beneficiary"}.get(role, "staff")
                if role == "beneficiary" and action == "provide_completion" and not form.get("share"):
                    visibility = "beneficiary"
                for u in uploads:
                    saved.append(files.save(c, u, user=current_user, source=src, visibility=visibility))
            transitions.apply(c, action, current_user, role, form)
        else:
            in_state.perform(c, action, current_user, role, form, uploads)
        flash(SUCCESS.get(action, "تم: " + _label(action)), "success")
        return True
    except (TransitionError, files.FileRejected) as e:
        db.session.rollback()
        _discard(saved)
        flash(str(e), "error")
    except StaleDataError:
        db.session.rollback()
        _discard(saved)
        flash("تغيّرت الشكوى أثناء عملك (إجراء آخر سبقك). راجع الحالة الحالية وأعد المحاولة.", "warning")
    except (ValueError, TypeError):
        db.session.rollback()
        _discard(saved)
        flash("قيمة غير صالحة في النموذج. راجع الحقول وأعد المحاولة.", "error")
    except IntegrityError:
        db.session.rollback()
        _discard(saved)
        flash("تعذّر الحفظ لأن البيانات لا تطابق القواعد (مثل إجراء بلا وصف أو نوع غير معروف). راجعها وأعد المحاولة.", "error")
    except KeyError as e:
        db.session.rollback()
        _discard(saved)
        flash(f"حقل مطلوب ناقص: {e}", "error")
    return False


SUCCESS = {  # what happened, in the user's words (round-2: the flash echoed the button)
    "open_triage": "بدأ الفرز. الشكوى الآن في قائمتك قيد الفرز.", "refer": "أُحيلت الشكوى لمقدم الخدمة، ومهلته 5 أيام عمل.",
    "assign_team": "أُسندت الشكوى للفريق المختص.", "assign_researcher": "أُسندت للباحث وبدأت مهلة الدراسة.",
    "open_request": "أُرسل الطلب، وستصلك الإفادة أو تنتهي مهلتها.", "submit_result": "رُفعت النتيجة لاعتماد رئيس الفريق.",
    "approve_result": "اعتُمدت النتيجة ووُجّهت لصاحب القرار.", "return_result": "أُعيدت النتيجة للباحث مع ملاحظاتك.",
    "record_decision": "صدر القرار وأُخطرت الأطراف.", "respond_request": "أُرسلت الإفادة للباحث. شكراً لكم.",
    "respond_referral": "أُرسل ردكم للمستفيد ليقيّمه.", "accept_response": "أُغلقت شكواك على أنها حُلّت. شاركنا رأيك.",
    "reject_response": "سُجّل رفضك، وتنتقل شكواك للدراسة لدى فريق الهيئة.", "withdraw": "سُحبت الشكوى وأُبلغت الأطراف.",
    "close_implemented": "أُغلقت الشكوى بثبوت التنفيذ.", "upload_evidence": "رُفع الدليل وينتظر تحقق الباحث.",
}


def _discard(saved):
    """A failed transition rolls back the attachment rows; remove their files too (no orphans on disk)."""
    for a in saved:
        try:
            files.path_of(a).unlink(missing_ok=True)
        except OSError:
            pass


def _label(action):
    from ..domain.labels import ACTIONS
    return ACTIONS.get(action, action)


def open_requests_for(c, role, user):
    q = Request.query.filter_by(complaint_id=c.id, status="open")
    if role == "provider":
        q = q.filter_by(target="provider", target_provider_id=user.provider_id)
    elif role == "dept":
        q = q.filter_by(target="dept", target_team_id=user.team_id)
    elif role == "beneficiary":
        q = q.filter_by(target="beneficiary")
    return q.all()
