"""Beneficiary portal (UI-03..UI-05): my complaints, the 5-step submission, details and actions."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from ..domain.state_machine import MACHINE, TransitionError
from ..extensions import db
from ..models import Attachment, Category, Complaint, Provider, User
from ..services import files, intake
from ..services.access import active_role, get_complaint_or_deny
from ..services.views import messages_for, next_step, timeline
from .common import open_requests_for, requires_role, run_action

bp = Blueprint("beneficiary", __name__, url_prefix="/b")
STEPS = ["provider", "report", "details", "attachments", "review"]


def _draft(cid) -> Complaint:
    c = get_complaint_or_deny(cid, current_user, "beneficiary")
    if c.state != "draft":
        return redirect(url_for("beneficiary.complaint", cid=c.id))
    return c


@bp.get("/")
@requires_role("beneficiary")
def dashboard():
    mine = Complaint.query.filter_by(beneficiary_id=current_user.id).order_by(Complaint.id.desc()).all()
    action_needed = [c for c in mine if (MACHINE.states[c.state].get("beneficiary") or {}).get("action_required") is True
                     or (c.state == "awaiting_info" and open_requests_for(c, "beneficiary", current_user))
                     or (c.state == "closed" and c.survey is None and c.closure_reason in
                         ("resolved_by_referral", "implemented", "decided_no_action", "non_compliance_referred"))]
    others = sorted((c for c in mine if c not in action_needed),             # open ones before the history
                    key=lambda c: (c.state in ("closed", "withdrawn"), -c.id))
    return render_template("beneficiary/dashboard.html", action_needed=action_needed, others=others, next_step=next_step)


@bp.route("/new", methods=["GET", "POST"])
@requires_role("beneficiary")
def new():
    providers = Provider.query.filter_by(is_active=True).order_by(Provider.id).all()
    if request.method == "POST":
        if request.form.get("sector") == "postal":
            flash("البريد والطرود ليست من اختصاص المنصة. قدّم شكواك لدى الهيئة العامة للنقل", "warning")
            return redirect(url_for("beneficiary.new"))
        try:
            p = db.session.get(Provider, int(request.form.get("provider_id") or 0))
        except ValueError:
            p = None
        if p is None or not p.is_active or (request.form.get("sector") and p.sector != request.form["sector"]):
            flash("اختر الشركة التي تشتكي منها", "error")
            return render_template("beneficiary/step_provider.html", providers=providers, step=1), 400
        c = intake.new_draft(current_user, p)
        return redirect(url_for("beneficiary.step", cid=c.id, name="report"))
    return render_template("beneficiary/step_provider.html", providers=providers, step=1)


@bp.route("/c/<int:cid>/step/<name>", methods=["GET", "POST"])
@requires_role("beneficiary")
def step(cid, name):
    c = _draft(cid)
    if not isinstance(c, Complaint):
        return c
    if name not in STEPS[1:]:
        abort(404)
    verification = None
    if request.method == "POST":
        intake.update_draft(c, request.form)
        if name == "report":
            if not c.report_no or not c.service_number:
                flash("أدخل رقم البلاغ ورقم الخدمة", "error")
            elif request.form.get("do") == "verify" or not c.report_opened_on or _too_early(c):
                verification = intake.verify(c)
                if verification["status"] in ("ok", "unavailable", "no_api") and request.form.get("do") != "verify":
                    return redirect(url_for("beneficiary.step", cid=c.id, name="details"))
            else:
                return redirect(url_for("beneficiary.step", cid=c.id, name="details"))
        elif name == "details":
            if "beneficiary_category_id" in request.form and not request.form["beneficiary_category_id"]:
                c.beneficiary_category_id = None              # "not sure": the triage officer classifies (A-60)
            if not c.subject and c.description:               # the short title is optional: first words of the description
                first = c.description.split("\n")[0].strip()          # cut at a word boundary (round-3 review)
                c.subject = first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0] + "…"
            db.session.commit()
            missing = [lbl for f, lbl in (("description", "الوصف"),) if not getattr(c, f)]
            if c.description and len(c.description) < 30:
                missing.append("وصف من 30 حرفاً على الأقل")
            if missing:
                flash("أكمل: " + "، ".join(missing), "error")
            else:
                return redirect(url_for("beneficiary.step", cid=c.id, name="attachments"))
        elif name == "attachments":
            ok = True
            for u in request.files.getlist("files"):
                if u and u.filename:
                    try:
                        files.save(c, u, user=current_user, source="beneficiary",
                                   visibility="all" if request.form.get("share", "1") == "1" else "beneficiary")
                        db.session.commit()
                    except files.FileRejected as e:
                        db.session.rollback()
                        flash(str(e), "error")
                        ok = False
            if ok and request.form.get("do") == "next":
                return redirect(url_for("beneficiary.step", cid=c.id, name="review"))
        elif name == "review":
            if not request.form.get("declaration"):
                flash("أقر بصحة المعلومات قبل الإرسال", "error")
            else:
                try:
                    intake.submit(c, current_user)
                    return redirect(url_for("beneficiary.confirmation", cid=c.id))
                except TransitionError as e:
                    db.session.rollback()
                    flash(str(e), "error")
    categories = Category.query.filter_by(is_active=True).filter(Category.out_of_scope_to.is_(None)).all()
    categories = [k for k in categories if c.sector in (k.sectors or [])]
    return render_template(f"beneficiary/step_{name}.html", c=c, step=STEPS.index(name) + 1,
                           verification=verification, categories=categories)


@bp.post("/c/<int:cid>/delete")
@requires_role("beneficiary")
def delete_draft(cid):
    c = get_complaint_or_deny(cid, current_user, "beneficiary")
    if c.state == "draft":                               # a draft is the beneficiary's own, attachments included
        for a in list(c.attachments):
            files.path_of(a).unlink(missing_ok=True)
            db.session.delete(a)
        db.session.flush()
        db.session.delete(c)
        db.session.commit()
        flash("حُذفت المسودة", "success")
    return redirect(url_for("beneficiary.dashboard"))


@bp.get("/c/<int:cid>/done")
@requires_role("beneficiary")
def confirmation(cid):
    c = get_complaint_or_deny(cid, current_user, "beneficiary")
    return render_template("beneficiary/confirmation.html", c=c, ns=next_step(c))


@bp.get("/c/<int:cid>")
@requires_role("beneficiary")
def complaint(cid):
    c = get_complaint_or_deny(cid, current_user, "beneficiary")
    if c.state == "draft":
        return redirect(url_for("beneficiary.step", cid=c.id, name="report"))
    atts = [a for a in c.attachments if a.visibility in ("beneficiary", "all")]
    return render_template("beneficiary/complaint.html", c=c, ns=next_step(c), rows=timeline(c, "beneficiary"),
                           atts=atts, msgs=messages_for(c, "beneficiary"),
                           my_requests=open_requests_for(c, "beneficiary", current_user),
                           available={a.action for a in MACHINE.available(c.state, "beneficiary", _ctx(c))},
                           skipped=_skipped_stages(c))


def _skipped_stages(c) -> list:
    """Honest progress: a complaint routed straight to study never was "with the provider", and one the provider
    never answered was never "evaluated" (round-2: the stepper ticked them green)."""
    from ..models import InboxItem
    referred = InboxItem.query.filter_by(complaint_id=c.id, kind="referral").first() is not None
    out = [] if referred else ["provider"]
    if c.referral_response is None:
        out.append("evaluation")
    return out


def _ctx(c):
    from ..services.transitions import build_ctx
    return build_ctx(c, current_user, "beneficiary", {})


@bp.get("/c/<int:cid>/decision")
@requires_role("beneficiary")
def decision(cid):
    """download_decision (model action): the decision as a printable page, saved as PDF from the browser."""
    from ..services.records import audit
    c = get_complaint_or_deny(cid, current_user, "beneficiary")
    if c.decision is None:
        abort(404)
    audit(c.id, current_user.id, "beneficiary", "download_decision")
    db.session.commit()
    return render_template("shared/decision.html", d=c.decision, ref=c.ref_no, provider=c.provider.name, for_provider=False)


def _too_early(c) -> bool:
    from ..services import sla
    from ..domain import clock as clk
    return bool(c.report_opened_on and sla.calendar().workdays_between(c.report_opened_on, clk.today()) < 5)


@bp.post("/c/<int:cid>/act/<action>")
@requires_role("beneficiary")
def act(cid, action):
    c = get_complaint_or_deny(cid, current_user, "beneficiary")
    run_action(c, action, "beneficiary")
    return redirect(url_for("beneficiary.complaint", cid=c.id))


@bp.get("/file/<int:att_id>")
@login_required
def download(att_id):
    """Attachment download through the visibility rules (NFR-06, FR-DOC-04): never a public folder."""
    a = db.session.get(Attachment, att_id) or abort(404)
    role = active_role()
    c = get_complaint_or_deny(a.complaint_id, current_user, role)
    allowed = {"beneficiary": ("beneficiary", "all"), "provider": ("provider", "all"), "dept": ()}.get(role)
    uploader = db.session.get(User, a.uploaded_by) if a.uploaded_by else None
    own = (role == "provider" and a.source == "provider") or \
          (role == "dept" and a.source == "dept" and uploader is not None and uploader.team_id == current_user.team_id)
    if allowed is not None and a.visibility not in allowed and not own:   # dept: only its own files (A-38, BUG-04)
        abort(404 if role == "provider" else 403)
    return send_file(files.path_of(a), mimetype=a.mime_type, as_attachment=True, download_name=a.original_name)
