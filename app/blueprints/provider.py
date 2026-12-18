"""Provider portal (P-01..P-04). Reads go through v_provider_complaints / v_provider_attachments only
(05-design §5.3, A-11): no beneficiary name, ID number, address or free-text rejection explanation."""
import json
from datetime import date

from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text

from ..domain import clock as clk
from ..extensions import db
from ..models import Decision, InboxItem, ProviderApiKey, Request, SlaClock
from ..services.access import active_role, get_complaint_or_deny, scope_query
from .common import open_requests_for, requires_role, run_action

bp = Blueprint("provider", __name__, url_prefix="/p")

KIND = {"referral": "إحالة", "info_request": "طلب إفادة", "decision": "قرار للتنفيذ"}


def masked(cid: int, provider_id: int):
    """The only complaint read a provider screen does: the DB view, scoped to the provider."""
    row = db.session.execute(text("SELECT * FROM v_provider_complaints WHERE id = :id AND provider_id = :p"),
                             {"id": cid, "p": provider_id}).mappings().first()
    atts = db.session.execute(text("SELECT * FROM v_provider_attachments WHERE complaint_id = :id ORDER BY id"),
                              {"id": cid}).mappings().all()
    if row is not None:            # a raw SELECT on a view returns SQLite dates as text
        row = dict(row)
        if isinstance(row.get("report_opened_on"), str):
            row["report_opened_on"] = date.fromisoformat(row["report_opened_on"][:10])
    return row, atts


@bp.get("/")
@requires_role("provider")
def inbox():
    pid = current_user.provider_id
    show = request.args.get("show", "open")              # open items first; history only on request (round-2)
    q = InboxItem.query.filter_by(provider_id=pid)
    if show == "open":
        q = q.filter_by(status="open")
    items = q.order_by(InboxItem.status != "open", InboxItem.id.desc()).limit(60).all()
    rows = []
    for it in items:
        row, _ = masked(it.complaint_id, pid)
        if row is None:
            continue
        clock = None
        if it.status == "open":
            q = SlaClock.query.filter_by(complaint_id=it.complaint_id, stopped_at=None)
            clock = q.filter_by(request_id=it.request_id).first() if it.request_id else \
                q.filter(SlaClock.clock.in_(["referral", "implementation"])).first()
        rows.append(dict(it=it, c=row, kind=KIND[it.kind], clock=clock))
    counts = {k: sum(1 for r in rows if r["it"].kind == k and r["it"].status == "open") for k in KIND}
    key = ProviderApiKey.query.filter_by(provider_id=pid, revoked_at=None).first()
    return render_template("provider/inbox.html", rows=rows, counts=counts, key=key, show=show)


@bp.get("/c/<int:cid>")
@requires_role("provider")
def item(cid):
    get_complaint_or_deny(cid, current_user, "provider")        # 404 outside scope, audited
    c, atts = masked(cid, current_user.provider_id)
    full = scope_query(current_user, "provider").filter_by(id=cid).one()
    reqs = open_requests_for(full, "provider", current_user)
    answered = Request.query.filter_by(complaint_id=cid, target="provider").filter(Request.status != "open").all()
    referral_clock = SlaClock.query.filter_by(complaint_id=cid, clock="referral", stopped_at=None).first()
    decision = Decision.query.filter_by(complaint_id=cid).first() if c["state"] in ("implementation", "closed") else None
    reasons = c["rejection_reasons"]
    reasons = json.loads(reasons) if isinstance(reasons, str) else (reasons or [])
    return render_template("provider/item.html", c=c, reasons=reasons, atts=atts, reqs=reqs, answered=answered, referral_clock=referral_clock,
                           decision=decision, response=full.referral_response, state=full.state,
                           category=full.category, extended={r.id: r.extended for r in reqs})


@bp.get("/c/<int:cid>/decision")
@requires_role("provider")
def decision(cid):
    """download_decision for the provider: the decision only, never the beneficiary's identity (A-11)."""
    from ..services.records import audit
    get_complaint_or_deny(cid, current_user, "provider")
    c, _ = masked(cid, current_user.provider_id)
    d = Decision.query.filter_by(complaint_id=cid).first()
    if d is None or c["state"] not in ("implementation", "closed"):
        abort(404)
    audit(cid, current_user.id, "provider", "download_decision")
    db.session.commit()
    return render_template("shared/decision.html", d=d, ref=c["ref_no"], provider=current_user.provider.name, for_provider=True)


@bp.post("/c/<int:cid>/act/<action>")
@requires_role("provider")
def act(cid, action):
    c = get_complaint_or_deny(cid, current_user, "provider")
    run_action(c, action, "provider")
    still = scope_query(current_user, "provider").filter_by(id=cid).first()
    return redirect(url_for("provider.item", cid=cid) if still and action in ("upload_evidence", "request_extension")
                    else url_for("provider.inbox"))


@bp.get("/api")
@requires_role("provider")
def api_help():
    key = ProviderApiKey.query.filter_by(provider_id=current_user.provider_id, revoked_at=None).first()
    return render_template("provider/api.html", key=key, provider=current_user.provider, now=clk.now())
