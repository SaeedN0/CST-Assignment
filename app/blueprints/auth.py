"""Login (A-01: Nafath simulated, mobile + OTP, email + password), lockout (FR-AUTH-06), notifications."""
import secrets
from datetime import timedelta

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from ..domain import clock as clk
from ..extensions import db
from ..models import BeneficiaryProfile, Complaint, Notification, OtpCode, User, UserRole
from ..services.access import active_role, scope_query
from .common import context

bp = Blueprint("auth", __name__)
MAX_ATTEMPTS, LOCK_MINUTES, OTP_MINUTES = 5, 15, 5


@bp.app_context_processor
def inject():
    return context()


def _landing(user):
    role = active_role(user)
    return {"beneficiary": "beneficiary.dashboard", "provider": "provider.inbox", "exec": "staff.dashboard",
            "admin": "staff.admin_users", "manager": "staff.escalations"}.get(role, "staff.worklist")


def _login(user):
    user.failed_logins, user.locked_until = 0, None
    db.session.commit()
    login_user(user)
    session["role"] = sorted(user.roles, key=lambda r: ["beneficiary", "provider"].index(r) if r in ("beneficiary", "provider") else 9)[0]
    return redirect(_safe_next(request.args.get("next")) or url_for(_landing(user)))


def _safe_next(target: str | None) -> str | None:
    """Only same-site relative paths (defect BUG-07: "//host" and "/\\host" were followed off-site)."""
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    from urllib.parse import urlparse
    u = urlparse(target)
    return target if not u.scheme and not u.netloc else None


def _locked(user) -> bool:
    return bool(user and user.locked_until and user.locked_until > clk.now())


def _fail(user):
    if user:
        user.failed_logins += 1
        if user.failed_logins >= MAX_ATTEMPTS:
            user.locked_until = clk.now() + timedelta(minutes=LOCK_MINUTES)
        db.session.commit()


@bp.get("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for(_landing(current_user)))
    return render_template("auth/home.html")


@bp.get("/track")
def track():
    """Track by reference: after sign-in, open the beneficiary's own complaint (never someone else's)."""
    ref = (request.args.get("ref") or "").strip().upper()
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=url_for("auth.track", ref=ref)))
    c = scope_query(current_user, active_role()).filter(Complaint.ref_no == ref).first() if ref else None
    if c is None:
        flash("لم نجد شكوى بهذا الرقم في حسابك", "error")
        return redirect(url_for(_landing(current_user)))
    return redirect(url_for("auth.open_complaint", cid=c.id))


@bp.get("/login")
def login():
    return render_template("auth/login.html")


# ---- Nafath (simulated, B-02)
@bp.route("/login/nafath", methods=["GET", "POST"])
def nafath():
    if request.method == "POST":
        nid = (request.form.get("national_id") or "").strip()
        if not (len(nid) == 10 and nid.isdigit() and nid[0] in "12"):
            flash("أدخل رقم هوية أو إقامة من 10 أرقام يبدأ بـ 1 أو 2", "error")
            return render_template("auth/nafath.html", nid=nid), 400
        if request.form.get("confirmed"):
            prof = BeneficiaryProfile.query.filter_by(id_number=nid).first()
            if prof is None:                     # first login creates the account (UC-01 1a)
                from ..services import nafath_mock
                person = nafath_mock.lookup(nid)                     # FR-AUTH-03: name and ID from (simulated) Nafath
                u = User(kind="beneficiary", full_name=person["full_name"])
                db.session.add(u)
                db.session.flush()
                db.session.add(UserRole(user_id=u.id, role="beneficiary"))
                db.session.add(BeneficiaryProfile(user_id=u.id, beneficiary_type="citizen" if nid[0] == "1" else "resident",
                                                  id_type="national_id" if nid[0] == "1" else "iqama", id_number=nid,
                                                  verified_via="nafath"))
                db.session.commit()
                prof = u.profile
            return _login(db.session.get(User, prof.user_id))
        return render_template("auth/nafath.html", nid=nid, number=secrets.randbelow(90) + 10)
    return render_template("auth/nafath.html")


# ---- Mobile + OTP (B-04)
@bp.route("/login/mobile", methods=["GET", "POST"])
def mobile():
    if request.method == "POST":
        m = (request.form.get("mobile") or "").strip().replace(" ", "")
        user = User.query.filter_by(mobile=m).first()
        if user is None or not user.is_active:
            flash("تعذّر إرسال الرمز لهذا الرقم. إن لم يكن لديك حساب فأنشئ حساباً جديداً", "error")
            return render_template("auth/mobile.html", mobile=m, show_register=True), 400
        if _locked(user):
            flash("أوقف الدخول مؤقتاً بعد 5 محاولات فاشلة. حاول بعد 15 دقيقة", "error")
            return render_template("auth/mobile.html", mobile=m), 423
        code = f"{secrets.randbelow(1_000_000):06d}"
        db.session.add(OtpCode(user_id=user.id, destination=m, code_hash=generate_password_hash(code), purpose="login",
                               expires_at=clk.now() + timedelta(minutes=OTP_MINUTES)))
        db.session.add(Notification(user_id=user.id, template="otp", channel="sms", body=_otp_body(code)))
        db.session.commit()
        session["otp_user"] = user.id
        if current_app.config["DEMO_MODE"]:
            flash(f"محاكاة SMS: رمز التحقق {code}", "info")
        return redirect(url_for("auth.otp"))
    return render_template("auth/mobile.html")


@bp.route("/login/otp", methods=["GET", "POST"])
def otp():
    uid = session.get("otp_user")
    user = db.session.get(User, uid) if uid else None
    if user is None:
        return redirect(url_for("auth.mobile"))
    if request.method == "POST":
        code = "".join(request.form.get(f"d{i}", "") for i in range(1, 7)) or (request.form.get("code") or "").strip()
        purpose = session.get("otp_purpose", "login")
        row = OtpCode.query.filter_by(user_id=user.id, used_at=None, purpose=purpose).order_by(OtpCode.id.desc()).first()
        if _locked(user):
            flash("أوقف الدخول مؤقتاً بعد 5 محاولات فاشلة. حاول بعد 15 دقيقة", "error")
        elif row is None or row.expires_at < clk.now():
            flash("انتهت صلاحية الرمز. اطلب رمزاً جديداً", "error")
        elif not check_password_hash(row.code_hash, code):
            row.attempts += 1
            _fail(user)
            left = max(0, MAX_ATTEMPTS - user.failed_logins)
            flash(f"الرمز غير صحيح. بقيت لك {left} محاولات قبل إيقاف الدخول مؤقتاً لمدة 15 دقيقة", "error")
        else:
            row.used_at = clk.now()
            session.pop("otp_user", None)
            if session.pop("otp_purpose", "login") == "activate":     # FR-AUTH-01: the account becomes active
                user.is_active = True
                db.session.commit()
                flash("تم تفعيل حسابك", "success")
            return _login(user)
        return render_template("auth/otp.html", user=user), 400
    return render_template("auth/otp.html", user=user, purpose=session.get("otp_purpose", "login"))


# ---- Sign-up (FR-AUTH-01, FR-AUTH-04): for everyone, and the only way in for visitors without Nafath
ID_RULES = {"citizen": ("national_id", r"1\d{9}"), "resident": ("iqama", r"2\d{9}"), "visitor": ("passport", r"[A-Za-z0-9]{6,12}")}


def _send_otp(user, destination, purpose, channel="sms"):
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.session.add(OtpCode(user_id=user.id, destination=destination, code_hash=generate_password_hash(code), purpose=purpose,
                           expires_at=clk.now() + timedelta(minutes=OTP_MINUTES)))
    db.session.add(Notification(user_id=user.id, template="otp", channel=channel, body=_otp_body(code)))
    if current_app.config["DEMO_MODE"]:
        flash(f"محاكاة {'SMS' if channel == 'sms' else 'البريد'}: رمز التحقق {code}", "info")


def _otp_body(code: str) -> str:
    """The simulated SMS log keeps the code only in demo mode (it is the "phone"); otherwise it is masked,
    so the database never holds a usable code in clear (only its hash in otp_codes)."""
    return f"رمز التحقق: {code}" if current_app.config["DEMO_MODE"] else "رمز التحقق: ••••••"


@bp.post("/login/otp/resend")
def otp_resend():
    """A new code for the same purpose (login or activation); the old one stops working."""
    user = db.session.get(User, session.get("otp_user") or 0)
    if user is None:
        return redirect(url_for("auth.mobile"))
    if _locked(user):
        flash("أوقف الدخول مؤقتاً بعد 5 محاولات فاشلة. حاول بعد 15 دقيقة", "error")
        return redirect(url_for("auth.otp"))
    OtpCode.query.filter_by(user_id=user.id, used_at=None).update({"used_at": clk.now()})
    _send_otp(user, user.mobile, session.get("otp_purpose", "login"))
    db.session.commit()
    return redirect(url_for("auth.otp"))


def _unfinished(u) -> bool:
    """Signed up, never activated by OTP, never filed anything."""
    return (not u.is_active and u.kind == "beneficiary" and u.profile is not None and u.profile.verified_via != "nafath"
            and not Complaint.query.filter_by(beneficiary_id=u.id).first())


def _drop_unactivated(u):
    """Remove a sign-up whose OTP was never confirmed, so it cannot squat an ID, mobile or e-mail."""
    OtpCode.query.filter_by(user_id=u.id).delete()
    Notification.query.filter_by(user_id=u.id).delete()
    if u.profile is not None:
        db.session.delete(u.profile)
    db.session.flush()
    db.session.expire(u, ["profile"])                 # the deleted profile must not be nulled out again
    db.session.delete(u)                               # role rows go with it (cascade)
    db.session.flush()


def _strong(pw: str) -> bool:
    return len(pw) >= 8 and any(ch.isdigit() for ch in pw) and any(ch.isalpha() for ch in pw)


@bp.route("/register", methods=["GET", "POST"])
def register():
    import re
    f = {k: (request.form.get(k) or "").strip() for k in ("full_name", "beneficiary_type", "id_number", "nationality",
                                                          "mobile", "email")}
    if request.method == "POST":
        errors = []
        f["email"] = f["email"].lower()
        f["mobile"] = f["mobile"].replace(" ", "")
        rule = ID_RULES.get(f["beneficiary_type"])
        if len(f["full_name"]) < 3:
            errors.append("أدخل الاسم الكامل")
        if rule is None:
            errors.append("اختر نوع المستفيد")
        elif not re.fullmatch(rule[1], f["id_number"]):
            errors.append({"citizen": "رقم الهوية 10 أرقام يبدأ بـ 1", "resident": "رقم الإقامة 10 أرقام يبدأ بـ 2",
                           "visitor": "رقم الجواز من 6 إلى 12 حرفاً ورقماً"}[f["beneficiary_type"]])
        if f["beneficiary_type"] == "visitor" and not f["nationality"]:
            errors.append("أدخل الجنسية")
        if not re.fullmatch(r"05\d{8}", f["mobile"]):
            errors.append("رقم الجوال 10 أرقام يبدأ بـ 05")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]):
            errors.append("أدخل بريداً إلكترونياً صحيحاً")
        pw = request.form.get("password") or ""
        if not _strong(pw):
            errors.append("كلمة المرور 8 أحرف على الأقل، فيها حرف ورقم")
        elif pw != (request.form.get("password2") or ""):
            errors.append("كلمتا المرور غير متطابقتين")
        if not errors:                                  # an unfinished sign-up (never activated) does not block anyone
            for stale in User.query.filter(User.kind == "beneficiary", User.is_active.is_(False),
                                           db.or_(db.func.lower(User.email) == f["email"], User.mobile == f["mobile"])).all():
                if _unfinished(stale):
                    _drop_unactivated(stale)
            if rule:
                p0 = BeneficiaryProfile.query.filter_by(id_type=rule[0], id_number=f["id_number"]).first()
                u0 = db.session.get(User, p0.user_id) if p0 else None
                if u0 is not None and _unfinished(u0):
                    _drop_unactivated(u0)
        if not errors and (User.query.filter(db.or_(db.func.lower(User.email) == f["email"], User.mobile == f["mobile"])).first()
                           or (rule and BeneficiaryProfile.query.filter_by(id_type=rule[0], id_number=f["id_number"]).first())):
            errors.append("يوجد حساب بهذه البيانات. ادخل إليه، أو استعد كلمة المرور")
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("auth/register.html", f=f), 400
        u = User(kind="beneficiary", full_name=f["full_name"], email=f["email"], mobile=f["mobile"],
                 password_hash=generate_password_hash(pw), is_active=False)      # active after the OTP (FR-AUTH-01)
        db.session.add(u)
        db.session.flush()
        db.session.add(UserRole(user_id=u.id, role="beneficiary"))
        db.session.add(BeneficiaryProfile(user_id=u.id, beneficiary_type=f["beneficiary_type"], id_type=rule[0],
                                          id_number=f["id_number"], nationality=f["nationality"] or None,
                                          verified_via="mobile_otp"))
        _send_otp(u, f["mobile"], "activate")
        db.session.commit()
        session["otp_user"], session["otp_purpose"] = u.id, "activate"
        return redirect(url_for("auth.otp"))
    return render_template("auth/register.html", f=f)


# ---- Password recovery by e-mail (FR-AUTH-07, simulated mail A-10)
@bp.route("/reset", methods=["GET", "POST"])
def reset():
    if request.method == "POST" and request.form.get("step") != "confirm":
        email = (request.form.get("email") or "").strip().lower()
        user = User.query.filter(db.func.lower(User.email) == email).first()
        if user and user.is_active:
            _send_otp(user, email, "reset", channel="email")
            db.session.commit()
            session["reset_user"] = user.id
        flash("إن كان البريد مسجلاً فسيصله رمز من 6 أرقام صالح 5 دقائق", "info")   # no account probing
        return render_template("auth/reset.html", step="confirm", email=email)
    if request.method == "POST":
        user = db.session.get(User, session.get("reset_user") or 0)
        code, pw = (request.form.get("code") or "").strip(), request.form.get("password") or ""
        row = OtpCode.query.filter_by(user_id=user.id, purpose="reset", used_at=None).order_by(OtpCode.id.desc()).first() \
            if user else None
        if row is None or row.expires_at < clk.now() or row.attempts >= MAX_ATTEMPTS:
            flash("انتهت صلاحية الرمز. اطلب رمزاً جديداً", "error")
            return render_template("auth/reset.html", step="email"), 400
        if _locked(user):
            flash("أوقفت المحاولات مؤقتاً بعد 5 محاولات خاطئة. حاول بعد 15 دقيقة", "error")
            return render_template("auth/reset.html", step="email"), 423
        if not check_password_hash(row.code_hash, code):
            row.attempts += 1
            _fail(user)                                  # counted per account, across codes: no reset by asking again
            flash("الرمز غير صحيح", "error")
            return render_template("auth/reset.html", step="confirm"), 400
        if not _strong(pw):
            flash("كلمة المرور 8 أحرف على الأقل، فيها حرف ورقم", "error")
            return render_template("auth/reset.html", step="confirm"), 400
        row.used_at = clk.now()
        user.password_hash = generate_password_hash(pw)
        user.failed_logins, user.locked_until = 0, None
        db.session.commit()
        session.pop("reset_user", None)
        flash("تم تغيير كلمة المرور. ادخل بها الآن", "success")
        return redirect(url_for("auth.password"))
    return render_template("auth/reset.html", step="email")


# ---- Email + password (beneficiaries, staff, providers)
@bp.route("/login/password", methods=["GET", "POST"])
def password():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        user = User.query.filter(db.func.lower(User.email) == email).first()
        if _locked(user):
            flash("أوقف الدخول مؤقتاً بعد 5 محاولات فاشلة. حاول بعد 15 دقيقة", "error")
        elif user and user.is_active and user.password_hash and check_password_hash(user.password_hash, request.form.get("password", "")):
            return _login(user)
        else:
            _fail(user)
            flash("البريد أو كلمة المرور غير صحيحة", "error")       # same message either way: no account probing
        return render_template("auth/password.html", email=email), 401
    return render_template("auth/password.html")


# ---- Demo quick login (DEMO_MODE only)
@bp.route("/demo", methods=["GET", "POST"])
def demo():
    if not current_app.config["DEMO_MODE"]:
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        logout_user()
        uid = request.form.get("user_id", "")
        u = db.session.get(User, int(uid)) if uid.isdigit() else None
        if u is None or not u.is_active:
            flash("اختر مستخدماً من القائمة", "error")
            return redirect(url_for("auth.demo"))
        return _login(u)
    users = User.query.filter_by(is_active=True).order_by(User.kind, User.id).all()
    order = [("المستفيدون", "beneficiary"), ("موظفو الفرز", "triage"), ("رؤساء الفرق", "lead"), ("الباحثون", "researcher"),
             ("الإدارات الداخلية", "dept"), ("اللجنة والأعضاء المفوّضون", "committee|delegate"), ("مدير الإدارة", "manager"),
             ("الإدارة العليا ومدير النظام", "exec|admin"), ("مقدمو الخدمات", "provider")]
    groups, seen = [], set()
    for title, roles in order:
        members = [u for u in users if u.id not in seen and set(roles.split("|")) & set(u.roles)]
        seen |= {u.id for u in members}
        if members:
            groups.append((title, members))
    return render_template("auth/demo.html", groups=groups)


@bp.post("/role")
@login_required
def switch_role():
    r = request.form.get("role")
    if r in current_user.roles:
        session["role"] = r
    return redirect(url_for(_landing(current_user)))


@bp.post("/logout")
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("auth.login"))


@bp.route("/notifications", methods=["GET", "POST"])
@login_required
def notifications():
    q = Notification.query.filter_by(user_id=current_user.id, channel="in_app").order_by(Notification.id.desc())
    if request.method == "POST":
        for n in q.filter(Notification.read_at.is_(None)):
            n.read_at = clk.now()
        db.session.commit()
        return redirect(url_for("auth.notifications"))
    items = q.limit(100).all()
    sms = Notification.query.filter(Notification.user_id == current_user.id, Notification.channel != "in_app") \
        .order_by(Notification.id.desc()).limit(10).all()
    return render_template("auth/notifications.html", items=items, sms=sms)


@bp.get("/c/<int:cid>")
@login_required
def open_complaint(cid):
    """Notification links: open the complaint in the portal of the current role."""
    role = active_role()
    target = {"beneficiary": "beneficiary.complaint", "provider": "provider.item"}.get(role, "staff.case")
    if not scope_query(current_user, role).filter(Complaint.id == cid).first():
        # the complaint moved on and left this role's scope: say so instead of a bare 403/404 (BUG-09)
        if role == "provider":
            flash("الشكوى الآن لدى الهيئة للدراسة، وسيصلكم أي طلب أو قرار في الصندوق", "info")
            return redirect(url_for("provider.inbox"))
        flash("انتقلت هذه الشكوى إلى مرحلة لا تتطلب منك إجراءً، فلم تعد في قائمتك", "info")
        return redirect(url_for(_landing(current_user)))
    return redirect(url_for(target, cid=cid))
