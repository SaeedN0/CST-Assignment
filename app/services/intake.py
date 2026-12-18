"""Submission path (UC-02, UC-18): draft -> report verification -> submit (T01) + classification suggestion."""
from datetime import date

from ..domain import clock as clk
from ..domain.suggest import classify
from ..extensions import db
from ..integration.provider_adapter import verify_report
from ..models import Category, ClassificationSuggestion, Complaint, Provider
from . import sla, transitions

DRAFT_FIELDS = ("subject", "description", "service_number", "report_no", "billing_period", "address_city",
                "address_district")


def new_draft(user, provider: Provider) -> Complaint:
    c = Complaint(beneficiary_id=user.id, provider_id=provider.id, sector=provider.sector, subject="",
                  description="", service_number="", report_no="", state="draft")
    db.session.add(c)
    db.session.commit()
    return c


def update_draft(c: Complaint, form: dict) -> None:
    changed = any(f in form and (form.get(f) or "").strip() != (getattr(c, f) or "") for f in ("report_no", "service_number"))
    if changed:                                         # round-2: a stale verification kept the old open date
        c.report_verification, c.report_opened_on, c.report_status = "pending", None, None
    for f in DRAFT_FIELDS:
        if f in form:
            setattr(c, f, (form.get(f) or "").strip())
    for f in ("billed_amount", "expected_amount"):
        if f in form:
            setattr(c, f, float(form[f]) if form.get(f) else None)
    if form.get("beneficiary_category_id"):
        c.beneficiary_category_id = int(form["beneficiary_category_id"])
    if form.get("report_opened_on_claimed"):
        c.report_opened_on_claimed = date.fromisoformat(form["report_opened_on_claimed"])
    db.session.commit()


def verify(c: Complaint) -> dict:
    """Returns a view model for B-09a..d. Never sends identity data (NFR-16)."""
    res = verify_report(c.provider, c.report_no, c.service_number, complaint_id=c.id)
    cal = sla.calendar()
    today = clk.today()
    out = {"status": res.status}
    if res.status == "ok":
        c.report_verification, c.report_opened_on, c.report_status = "verified_api", res.opened_on, res.ticket_status
        days = cal.workdays_between(res.opened_on, today)
        out.update(opened_on=res.opened_on, ticket_status=res.ticket_status, workdays=days)
        if days < 5:
            out["status"] = "too_early"
            d, need = res.opened_on, 5
            out["eligible_on"] = cal.add_workdays(d, need)
    elif res.status in ("unavailable", "no_api"):
        c.report_verification = "pending"                   # A-25 / A-39: submission continues
    else:
        c.report_verification = "pending"
    db.session.commit()
    return out


def submit(c: Complaint, user) -> list[dict]:
    from sqlalchemy.exc import IntegrityError
    try:
        payloads = transitions.apply(c, "submit", user, "beneficiary", {}, drain=False)
    except IntegrityError:                    # two submissions took the same next reference number: retry once
        db.session.rollback()
        c.ref_no = None
        payloads = transitions.apply(c, "submit", user, "beneficiary", {}, drain=False)
    _suggest(c)
    from .outbox import drain
    drain()
    return payloads


def _suggest(c: Complaint) -> None:
    """A-18: the suggestion is stored for the triage officer; it changes nothing by itself."""
    rules = [(cat.id, cat.default_team_id, [k.keyword for k in cat.keywords])
             for cat in Category.query.filter_by(is_active=True).all()]
    s = classify(f"{c.subject} {c.description}", rules)
    if s:
        db.session.add(ClassificationSuggestion(complaint_id=c.id, suggested_category_id=s.category_id,
                                                suggested_team_id=s.team_id, matched_keywords=s.matched))
        db.session.commit()
