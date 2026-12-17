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
    return redirect(request.args.get("next") if (request.args.get("next") or "").startswith("/") else url_for(_landing(user)))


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
    return redirect(url_for("auth.login"))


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
                u = User(kind="beneficiary", full_name="مستفيد عبر نفاذ " + nid[-4:])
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
        if user is None:
            flash("لا يوجد حساب بهذا الرقم. سجّل الدخول عبر نفاذ أولاً، أو أنشئ حساباً", "error")
            return render_template("auth/mobile.html", mobile=m), 400
        if _locked(user):
            flash("أوقف الدخول مؤقتاً بعد 5 محاولات فاشلة. حاول بعد 15 دقيقة", "error")
            return render_template("auth/mobile.html", mobile=m), 423
        code = f"{secrets.randbelow(1_000_000):06d}"
        db.session.add(OtpCode(user_id=user.id, destination=m, code_hash=generate_password_hash(code), purpose="login",
                               expires_at=clk.now() + timedelta(minutes=OTP_MINUTES)))
        db.session.add(Notification(user_id=user.id, template="otp", channel="sms", body=f"رمز الدخول: {code}"))
        db.session.commit()
        session["otp_user"] = user.id
        if current_app.config["DEMO_MODE"]:
            flash(f"محاكاة SMS: رمز التحقق {code} (A-10)", "info")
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
        row = OtpCode.query.filter_by(user_id=user.id, used_at=None).order_by(OtpCode.id.desc()).first()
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
            return _login(user)
        return render_template("auth/otp.html", user=user), 400
    return render_template("auth/otp.html", user=user)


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
        return _login(db.session.get(User, int(request.form["user_id"])))
    users = User.query.filter_by(is_active=True).order_by(User.kind, User.id).all()
    return render_template("auth/demo.html", users=users)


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
    if role == "provider" and not scope_query(current_user, role).filter(Complaint.id == cid).first():
        # e.g. "resolution rejected": the complaint left the provider's view; say so instead of a bare 404
        flash("الشكوى الآن لدى الهيئة للدراسة، وسيصلكم أي طلب أو قرار في الصندوق", "info")
        return redirect(url_for("provider.inbox"))
    return redirect(url_for(target, cid=cid))
