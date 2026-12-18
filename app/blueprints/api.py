"""Provider API v1 (INT-03..INT-08). Same inbox, same transitions as the portal: only the channel differs (A-23).

Auth: `Authorization: Bearer <key>`; the key is looked up by its SHA-256 (never stored in clear, NFR-15).
A complaint of another provider answers 404, as on the portal (NFR-04). Every call is written to integration_log.
"""
import hashlib
import time
from functools import wraps

from flask import Blueprint, g, jsonify, request
from sqlalchemy.orm.exc import StaleDataError

from ..domain import clock as clk
from ..domain.state_machine import TransitionError
from ..extensions import csrf, db
from ..models import Complaint, Decision, DecisionAction, InboxItem, IntegrationLog, ProviderApiKey, Request
from ..services import actions as in_state
from ..services import files, transitions
from .provider import KIND, masked

bp = Blueprint("api", __name__, url_prefix="/api/v1")
csrf.exempt(bp)


def _log(status, http, op, cid=None):
    if getattr(g, "api_provider_id", None):
        db.session.add(IntegrationLog(provider_id=g.api_provider_id, direction="inbound", operation=op, complaint_id=cid,
                                      status=status, http_status=http,
                                      latency_ms=int((time.perf_counter() - g.api_t0) * 1000)))
        db.session.commit()


def reply(body, http=200, op=None, cid=None):
    _log("ok" if http < 400 else {404: "not_found", 409: "rejected", 422: "rejected"}.get(http, "error"), http,
         op or request.endpoint, cid)
    return jsonify(body), http


def api_key_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        g.api_t0 = time.perf_counter()
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        k = ProviderApiKey.query.filter_by(key_hash=hashlib.sha256(token.encode()).hexdigest(), revoked_at=None).first() \
            if token else None
        if k is None:
            return jsonify(error="unauthorized", message="مفتاح API غير صالح أو ملغى"), 401
        if k.provider.integration_mode != "api_portal":
            return jsonify(error="forbidden", message="الربط الآلي غير مفعّل لهذا المقدم"), 403
        g.api_provider_id = k.provider_id
        return fn(*a, **kw)
    return wrapper


def _complaint(ref):
    """Scope check = the provider view: unknown and foreign refs both answer 404."""
    c = Complaint.query.filter_by(ref_no=ref, provider_id=g.api_provider_id).first()
    row = masked(c.id, g.api_provider_id)[0] if c else None
    return (c, row) if row else (None, None)


def _public(row, atts=()):
    keep = ("ref_no", "subject", "description", "service_number", "report_no", "state", "billed_amount",
            "expected_amount", "billing_period", "evaluation_verdict", "rejection_reasons")
    out = {k: row[k] for k in keep}
    out["report_opened_on"] = str(row["report_opened_on"]) if row["report_opened_on"] else None
    out["attachments"] = [dict(id=a["id"], name=a["original_name"], mime=a["mime_type"], size=a["size_bytes"]) for a in atts]
    return out


def _payload():
    """JSON, or multipart with the same fields plus `files` (FR-INT-04/05: same as the portal, with attachments)."""
    if request.mimetype == "multipart/form-data":
        data = {k: v for k, v in request.form.items()}
        if "answers" in data:
            import json
            data["answers"] = json.loads(data["answers"] or "{}")
        return data, [u for u in request.files.getlist("files") if u and u.filename]
    return request.get_json(silent=True) or {}, []


def _with_files(c, uploads, visibility, fn):
    """Attachments and the transition in one transaction; files on disk are removed if it fails."""
    def run():
        for u in uploads:
            saved.append(files.save(c, u, user=None, source="provider", visibility=visibility))
        fn()
    saved = []
    def wrapped():
        try:
            run()
        except Exception:
            for a in saved:
                files.path_of(a).unlink(missing_ok=True)
            raise
    return wrapped


def _stage(c) -> str:
    """The beneficiary-facing stage name (A-28), never the internal state id."""
    from ..domain.state_machine import MACHINE
    return (MACHINE.states[c.state].get("beneficiary") or {}).get("stage") or "closed"


def _run(fn, op, cid):
    try:
        fn()
        return None
    except TransitionError as e:
        db.session.rollback()
        msg = str(e) if any("\u0600" <= ch <= "\u06ff" for ch in str(e)) else "الإجراء غير متاح في المرحلة الحالية للشكوى"
        return reply(dict(error=e.code or "rejected", message=msg), 409, op, cid)
    except files.FileRejected as e:
        db.session.rollback()
        return reply(dict(error="file_rejected", message=str(e)), 422, op, cid)
    except StaleDataError:
        db.session.rollback()
        return reply(dict(error="conflict", message="تغيرت الشكوى، أعد القراءة"), 409, op, cid)
    except (KeyError, ValueError) as e:
        db.session.rollback()
        return reply(dict(error="invalid", message=f"حقل ناقص أو غير صالح: {e}"), 422, op, cid)


@bp.get("/inbox")
@api_key_required
def inbox():
    """Open items (INT-03). Pulling marks them pulled, so a polling client can tell new from seen."""
    out = []
    for it in InboxItem.query.filter_by(provider_id=g.api_provider_id, status="open").order_by(InboxItem.id):
        row = masked(it.complaint_id, g.api_provider_id)[0]
        if row is None:
            continue
        item = dict(id=it.id, kind=it.kind, kind_label=KIND[it.kind], complaint=row["ref_no"], state=row["state"],
                    created_at=it.created_at.isoformat(timespec="seconds"), first_pull=it.pulled_at is None)
        if it.request_id:
            item["request"] = it.request.ref_no
        out.append(item)
        it.pulled_at = it.pulled_at or clk.now()
    db.session.commit()
    return reply(dict(items=out, count=len(out)), op="GET /inbox")


@bp.get("/complaints/<ref>")
@api_key_required
def complaint(ref):
    c, row = _complaint(ref)
    if row is None:
        return reply(dict(error="not_found"), 404, "GET /complaints")
    body = _public(row, masked(c.id, g.api_provider_id)[1])
    body["requests"] = [dict(ref=r.ref_no, status=r.status, questions=[dict(seq=q.seq, question=q.question, answer=q.answer)
                                                                         for q in r.questions])
                        for r in Request.query.filter_by(complaint_id=c.id, target="provider")]
    d = Decision.query.filter_by(complaint_id=c.id).first() if row["state"] in ("implementation", "closed") else None
    if d:
        body["decision"] = dict(type=d.decision_type, body=d.body,
                                implementation_due=d.implementation_due.isoformat() if d.implementation_due else None,
                                actions=[dict(seq=a.seq, description=a.description, status=a.status) for a in d.actions])
    return reply(body, op="GET /complaints", cid=c.id)


@bp.post("/referrals/<ref>/response")
@api_key_required
def referral_response(ref):
    """INT-05: the same T10 as the portal button, with channel=api."""
    c, row = _complaint(ref)
    if row is None:                                   # A-51: a referral we sent and that has since closed
        mine = Complaint.query.filter_by(ref_no=ref, provider_id=g.api_provider_id).first()
        if mine and InboxItem.query.filter_by(complaint_id=mine.id, provider_id=g.api_provider_id, kind="referral").first():
            c = mine
        else:
            return reply(dict(error="not_found"), 404, "POST /referrals/response")
    if c.state != "referred":                         # A-51: the referral item closed (late reply)
        return reply(dict(error="REFERRAL_EXPIRED", stage=_stage(c),
                          message="انتهت المهلة وسُجّلت عدم استجابة، وستصلكم طلبات الباحث إن احتاج"),
                     409, "POST /referrals/response", c.id)
    data, uploads = _payload()
    form = dict(outcome=data.get("outcome", ""), body=data.get("body", ""), refunded_amount=data.get("refunded_amount") or 0,
                channel="api")
    err = _run(_with_files(c, uploads, "all", lambda: transitions.apply(c, "respond_referral", None, "provider", form)),
               "POST /referrals/response", c.id)
    return err or reply(dict(ok=True, complaint=c.ref_no, state=c.state), 200, "POST /referrals/response", c.id)


@bp.post("/requests/<ref>/response")
@api_key_required
def request_response(ref):
    """Answer an info request (T17/T17s): `answers` is {seq: text}, one entry per question."""
    r = Request.query.filter_by(ref_no=ref, target="provider", target_provider_id=g.api_provider_id).first()
    c, row = _complaint(r.complaint.ref_no) if r else (None, None)
    if row is None:
        return reply(dict(error="not_found"), 404, "POST /requests/response")
    data, uploads = _payload()
    answers = {str(k): str(v) for k, v in (data.get("answers") or {}).items()}
    if r.status != "open":                            # A-51
        return reply(dict(error="REQUEST_EXPIRED", stage=_stage(c),
                          message="أُغلق هذا الطلب (انتهت مهلته أو سُحبت الشكوى)، فلا يُقبل الرد عليه"),
                     409, "POST /requests/response", c.id)
    if any(not answers.get(str(q.seq), "").strip() for q in r.questions):
        return reply(dict(error="invalid", message="أجب عن كل سؤال (seq)"), 422, "POST /requests/response", c.id)
    form = dict(request_id=r.id, answers=answers, channel="api")
    err = _run(_with_files(c, uploads, "internal", lambda: transitions.apply(c, "respond_request", None, "provider", form)),
               "POST /requests/response", c.id)
    return err or reply(dict(ok=True, request=r.ref_no, complaint_state=c.state), 200, "POST /requests/response", c.id)


@bp.post("/decisions/<ref>/actions/<int:seq>/evidence")
@api_key_required
def evidence(ref, seq):
    """PRV-04: multipart `file` (+ optional `note`) for one decision action."""
    c, row = _complaint(ref)
    if row is None or not c.decision:
        return reply(dict(error="not_found"), 404, "POST /evidence")
    a = DecisionAction.query.filter_by(decision_id=c.decision.id, seq=seq).first()
    if a is None:
        return reply(dict(error="not_found"), 404, "POST /evidence", c.id)
    up = request.files.get("file")
    if not up or not up.filename:
        return reply(dict(error="invalid", message="أرسل الملف في الحقل file"), 422, "POST /evidence", c.id)
    form = dict(action_id=a.id, note=request.form.get("note"))
    err = _run(lambda: in_state.perform(c, "upload_evidence", None, "provider", form, [up]), "POST /evidence", c.id)
    return err or reply(dict(ok=True, action=seq, status=a.status), 200, "POST /evidence", c.id)
