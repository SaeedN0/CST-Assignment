"""SQLAlchemy models. They map docs/design/schema.sql column by column.

The database itself is created from schema.sql (flask init-db), so CHECK constraints, triggers
and views exist exactly as designed and tested. tests/unit/test_models.py fails if a model
column is missing from the DDL or the other way round.
"""
from __future__ import annotations

from datetime import date, datetime

from flask_login import UserMixin
from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .domain import clock as clk
from .extensions import db


def _now() -> datetime:
    """Row timestamps follow the system clock (CMS_TODAY / seed back-dating), not the wall clock."""
    return clk.now()

Str = String


def fk(target: str, nullable: bool = True):
    return mapped_column(Integer, ForeignKey(target), nullable=nullable)


# ---------------------------------------------------------------- 1. identity
class Team(db.Model):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Str)
    kind: Mapped[str] = mapped_column(Str)
    lead_user_id: Mapped[int | None] = fk("users.id")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    members = relationship("User", foreign_keys="User.team_id", back_populates="team")


class Provider(db.Model):
    __tablename__ = "providers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Str)
    sector: Mapped[str] = mapped_column(Str)
    integration_mode: Mapped[str] = mapped_column(Str)
    verify_endpoint: Mapped[str | None] = mapped_column(Str)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(Str)
    full_name: Mapped[str] = mapped_column(Str)
    email: Mapped[str | None] = mapped_column(Str, unique=True)
    mobile: Mapped[str | None] = mapped_column(Str, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Str)
    team_id: Mapped[int | None] = fk("teams.id")
    provider_id: Mapped[int | None] = fk("providers.id")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    team = relationship("Team", foreign_keys=[team_id], back_populates="members")
    provider = relationship("Provider")
    role_rows = relationship("UserRole", cascade="all, delete-orphan")
    profile = relationship("BeneficiaryProfile", uselist=False)
    leaves = relationship("StaffLeave")

    @property
    def roles(self) -> set[str]:
        return {r.role for r in self.role_rows}

    def has_role(self, *roles: str) -> bool:
        return bool(self.roles & set(roles))

    def on_leave(self, day: date) -> bool:
        return any(lv.starts_on <= day <= lv.ends_on for lv in self.leaves)

    def get_id(self) -> str:                 # Flask-Login
        return str(self.id)

    @property
    def initials(self) -> str:
        parts = [p for p in self.full_name.replace("د. ", "").split() if p]
        return "".join(p[0] for p in parts[:2])


class UserRole(db.Model):
    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(Str, primary_key=True)


class BeneficiaryProfile(db.Model):
    __tablename__ = "beneficiary_profiles"
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), primary_key=True)
    beneficiary_type: Mapped[str] = mapped_column(Str)
    id_type: Mapped[str] = mapped_column(Str)
    id_number: Mapped[str] = mapped_column(Str)
    nationality: Mapped[str | None] = mapped_column(Str)
    verified_via: Mapped[str] = mapped_column(Str)


class StaffLeave(db.Model):
    __tablename__ = "staff_leaves"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = fk("users.id", nullable=False)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)


class OtpCode(db.Model):
    __tablename__ = "otp_codes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = fk("users.id")
    destination: Mapped[str] = mapped_column(Str)
    code_hash: Mapped[str] = mapped_column(Str)
    purpose: Mapped[str] = mapped_column(Str)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProviderApiKey(db.Model):
    __tablename__ = "provider_api_keys"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[int] = fk("providers.id", nullable=False)
    key_prefix: Mapped[str] = mapped_column(Str)
    key_hash: Mapped[str] = mapped_column(Str, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    provider = relationship("Provider")


# ---------------------------------------------------------------- 2. configuration
class Category(db.Model):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Str)
    public_label: Mapped[str] = mapped_column(Str)
    sectors: Mapped[list] = mapped_column(JSON)
    default_team_id: Mapped[int | None] = fk("teams.id")
    always_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    out_of_scope_to: Mapped[str | None] = mapped_column(Str)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    keywords = relationship("CategoryKeyword", cascade="all, delete-orphan")
    default_team = relationship("Team")


class CategoryKeyword(db.Model):
    __tablename__ = "category_keywords"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = fk("categories.id", nullable=False)
    keyword: Mapped[str] = mapped_column(Str)


class SlaPolicy(db.Model):
    __tablename__ = "sla_policies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clock: Mapped[str] = mapped_column(Str)
    complexity: Mapped[str | None] = mapped_column(Str)
    workdays: Mapped[int] = mapped_column(Integer)
    warn_ratio: Mapped[float] = mapped_column(db.Float, default=0.8)
    valid_from: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Holiday(db.Model):
    __tablename__ = "holidays"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    name: Mapped[str] = mapped_column(Str)


# ---------------------------------------------------------------- 3. complaint
class Complaint(db.Model):
    __tablename__ = "complaints"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ref_no: Mapped[str | None] = mapped_column(Str, unique=True)
    beneficiary_id: Mapped[int] = fk("users.id", nullable=False)
    provider_id: Mapped[int] = fk("providers.id", nullable=False)
    sector: Mapped[str] = mapped_column(Str)
    category_id: Mapped[int | None] = fk("categories.id")
    beneficiary_category_id: Mapped[int | None] = fk("categories.id")
    subject: Mapped[str] = mapped_column(Str)
    description: Mapped[str] = mapped_column(Text)
    service_number: Mapped[str] = mapped_column(Str)
    billed_amount: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    expected_amount: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    billing_period: Mapped[str | None] = mapped_column(Str)
    address_city: Mapped[str | None] = mapped_column(Str)
    address_district: Mapped[str | None] = mapped_column(Str)
    report_no: Mapped[str] = mapped_column(Str)
    report_opened_on: Mapped[date | None] = mapped_column(Date)
    report_opened_on_claimed: Mapped[date | None] = mapped_column(Date)
    report_status: Mapped[str | None] = mapped_column(Str)
    report_verification: Mapped[str] = mapped_column(Str, default="pending")
    complexity: Mapped[str | None] = mapped_column(Str)
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    recomplaint_after_silence: Mapped[bool] = mapped_column(Boolean, default=False)
    team_id: Mapped[int | None] = fk("teams.id")
    researcher_id: Mapped[int | None] = fk("users.id")
    delegate_id: Mapped[int | None] = fk("users.id")
    state: Mapped[str] = mapped_column(Str, default="draft")
    closure_reason: Mapped[str | None] = mapped_column(Str)
    triage_reject_reason: Mapped[str | None] = mapped_column(Str)
    seen_by_committee: Mapped[bool] = mapped_column(Boolean, default=False)
    completion_count: Mapped[int] = mapped_column(Integer, default=0)
    lead_return_count: Mapped[int] = mapped_column(Integer, default=0)
    committee_return_count: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)

    beneficiary = relationship("User", foreign_keys=[beneficiary_id])
    researcher = relationship("User", foreign_keys=[researcher_id])
    delegate = relationship("User", foreign_keys=[delegate_id])
    provider = relationship("Provider")
    category = relationship("Category", foreign_keys=[category_id])
    beneficiary_category = relationship("Category", foreign_keys=[beneficiary_category_id])
    team = relationship("Team")
    clocks = relationship("SlaClock", order_by="SlaClock.id", viewonly=True)
    requests = relationship("Request", order_by="Request.id", viewonly=True)
    attachments = relationship("Attachment", order_by="Attachment.id", viewonly=True)
    messages = relationship("Message", order_by="Message.id", viewonly=True)
    audit = relationship("AuditLog", order_by="AuditLog.id", viewonly=True)
    referral_response = relationship("ReferralResponse", uselist=False, viewonly=True)
    evaluation = relationship("Evaluation", uselist=False, viewonly=True)
    decision = relationship("Decision", uselist=False, viewonly=True)
    survey = relationship("Survey", uselist=False, viewonly=True)

    __mapper_args__ = {"version_id_col": version}      # optimistic locking (05-design D-12)

    def running_clock(self, clock: str | None = None):
        for c in reversed(self.clocks):
            if c.stopped_at is None and c.request_id is None and (clock is None or c.clock == clock):
                return c
        return None

    @property
    def current_result(self):
        return Result.query.filter_by(complaint_id=self.id).order_by(Result.id.desc()).first()


class SlaClock(db.Model):
    __tablename__ = "sla_clocks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    request_id: Mapped[int | None] = fk("requests.id")
    clock: Mapped[str] = mapped_column(Str)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime)
    warned_at: Mapped[datetime | None] = mapped_column(DateTime)
    breached_at: Mapped[datetime | None] = mapped_column(DateTime)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime)
    complaint = relationship("Complaint", viewonly=True)


class Request(db.Model):
    __tablename__ = "requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ref_no: Mapped[str] = mapped_column(Str, unique=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    kind: Mapped[str] = mapped_column(Str)
    target: Mapped[str] = mapped_column(Str)
    target_provider_id: Mapped[int | None] = fk("providers.id")
    target_team_id: Mapped[int | None] = fk("teams.id")
    created_by: Mapped[int] = fk("users.id", nullable=False)
    status: Mapped[str] = mapped_column(Str, default="open")
    extended: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str | None] = mapped_column(Str)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime)
    questions = relationship("RequestQuestion", order_by="RequestQuestion.seq")
    complaint = relationship("Complaint", viewonly=True)
    target_team = relationship("Team")
    clock = relationship("SlaClock", uselist=False, viewonly=True)


class RequestQuestion(db.Model):
    __tablename__ = "request_questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = fk("requests.id", nullable=False)
    seq: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)


class InboxItem(db.Model):
    __tablename__ = "inbox_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[int] = fk("providers.id", nullable=False)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    kind: Mapped[str] = mapped_column(Str)
    request_id: Mapped[int | None] = fk("requests.id")
    decision_id: Mapped[int | None] = fk("decisions.id")
    status: Mapped[str] = mapped_column(Str, default="open")
    pulled_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    complaint = relationship("Complaint", viewonly=True)
    request = relationship("Request", viewonly=True)


class ReferralResponse(db.Model):
    __tablename__ = "referral_responses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    outcome: Mapped[str] = mapped_column(Str)
    refunded_amount: Mapped[float] = mapped_column(Numeric(asdecimal=False), default=0)
    body: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Str)
    responded_by: Mapped[int | None] = fk("users.id")
    responded_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Evaluation(db.Model):
    __tablename__ = "evaluations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    verdict: Mapped[str] = mapped_column(Str)
    reasons: Mapped[list | None] = mapped_column(JSON)
    explanation: Mapped[str | None] = mapped_column(Text)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ClassificationSuggestion(db.Model):
    __tablename__ = "classification_suggestions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    suggested_category_id: Mapped[int] = fk("categories.id", nullable=False)
    suggested_team_id: Mapped[int | None] = fk("teams.id")
    matched_keywords: Mapped[list] = mapped_column(JSON)
    outcome: Mapped[str | None] = mapped_column(Str)
    decided_by: Mapped[int | None] = fk("users.id")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    category = relationship("Category", foreign_keys=[suggested_category_id])
    team = relationship("Team")


# ---------------------------------------------------------------- 4. decision
class Result(db.Model):
    __tablename__ = "results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    author_id: Mapped[int] = fk("users.id", nullable=False)
    summary: Mapped[str] = mapped_column(Text)
    facts: Mapped[str] = mapped_column(Text)
    analysis: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    proposed_type: Mapped[str] = mapped_column(Str)
    violation_referral: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(Str, default="draft")
    reviewed_by: Mapped[int | None] = fk("users.id")
    review_notes: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    author = relationship("User", foreign_keys=[author_id])


class CommitteeDivision(db.Model):
    __tablename__ = "committee_divisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Str)
    weekdays: Mapped[list] = mapped_column(JSON)


class CommitteeSession(db.Model):
    __tablename__ = "committee_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    division_id: Mapped[int] = fk("committee_divisions.id", nullable=False)
    held_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Str, default="scheduled")
    division = relationship("CommitteeDivision")


class AgendaItem(db.Model):
    __tablename__ = "agenda_items"
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("committee_sessions.id"), primary_key=True)
    complaint_id: Mapped[int] = mapped_column(Integer, ForeignKey("complaints.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer)
    complaint = relationship("Complaint", viewonly=True)


class Decision(db.Model):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    decision_type: Mapped[str] = mapped_column(Str)
    body: Mapped[str] = mapped_column(Text)
    issued_via: Mapped[str] = mapped_column(Str)
    issued_by: Mapped[int] = fk("users.id", nullable=False)
    session_id: Mapped[int | None] = fk("committee_sessions.id")
    implementation_workdays: Mapped[int | None] = mapped_column(Integer)
    implementation_due: Mapped[date | None] = mapped_column(Date)
    violation_referral: Mapped[bool] = mapped_column(Boolean, default=False)
    sampled_for_review: Mapped[bool] = mapped_column(Boolean, default=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    actions = relationship("DecisionAction", order_by="DecisionAction.seq", viewonly=True)
    issuer = relationship("User")


class DecisionAction(db.Model):
    __tablename__ = "decision_actions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    decision_id: Mapped[int] = fk("decisions.id", nullable=False)
    seq: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Str, default="pending")
    reject_count: Mapped[int] = mapped_column(Integer, default=0)
    evidence = relationship("Evidence", order_by="Evidence.id", viewonly=True)


class Evidence(db.Model):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    decision_action_id: Mapped[int] = fk("decision_actions.id", nullable=False)
    attachment_id: Mapped[int] = fk("attachments.id", nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    verdict: Mapped[str | None] = mapped_column(Str)
    verdict_reason: Mapped[str | None] = mapped_column(Text)
    verified_by: Mapped[int | None] = fk("users.id")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    attachment = relationship("Attachment")


class Escalation(db.Model):
    __tablename__ = "escalations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    clock_id: Mapped[int] = fk("sla_clocks.id", nullable=False)
    level: Mapped[str] = mapped_column(Str)
    recipient_id: Mapped[int | None] = fk("users.id")
    ai_suggestion: Mapped[dict | None] = mapped_column(JSON)
    outcome: Mapped[str | None] = mapped_column(Str)
    decided_by: Mapped[int | None] = fk("users.id")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    complaint = relationship("Complaint", viewonly=True)
    clock = relationship("SlaClock", viewonly=True)


class Survey(db.Model):
    __tablename__ = "surveys"
    complaint_id: Mapped[int] = mapped_column(Integer, ForeignKey("complaints.id"), primary_key=True)
    rating: Mapped[int] = mapped_column(Integer)
    needed_to_call: Mapped[bool] = mapped_column(Boolean)
    comment: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


# ---------------------------------------------------------------- 5. records
class Attachment(db.Model):
    __tablename__ = "attachments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    uploaded_by: Mapped[int | None] = fk("users.id")
    source: Mapped[str] = mapped_column(Str)
    original_name: Mapped[str] = mapped_column(Str)
    stored_name: Mapped[str] = mapped_column(Str, unique=True)
    mime_type: Mapped[str] = mapped_column(Str)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(Str)
    visibility: Mapped[str] = mapped_column(Str)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Message(db.Model):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", nullable=False)
    author_id: Mapped[int | None] = fk("users.id")
    kind: Mapped[str] = mapped_column(Str)
    visibility: Mapped[str] = mapped_column(Str)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    author = relationship("User")


class AuditLog(db.Model):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int | None] = fk("complaints.id")
    actor_user_id: Mapped[int | None] = fk("users.id")
    actor_role: Mapped[str] = mapped_column(Str)
    action: Mapped[str] = mapped_column(Str)
    transition_id: Mapped[str | None] = mapped_column(Str)
    from_state: Mapped[str | None] = mapped_column(Str)
    to_state: Mapped[str | None] = mapped_column(Str)
    details: Mapped[dict | None] = mapped_column(JSON)
    prev_hash: Mapped[str | None] = mapped_column(Str)
    row_hash: Mapped[str] = mapped_column(Str)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    actor = relationship("User")


class DomainEvent(db.Model):
    __tablename__ = "domain_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int | None] = fk("complaints.id")
    name: Mapped[str] = mapped_column(Str)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class EventDelivery(db.Model):
    __tablename__ = "event_deliveries"
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("domain_events.id"), primary_key=True)
    consumer: Mapped[str] = mapped_column(Str, primary_key=True)
    status: Mapped[str] = mapped_column(Str, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    event = relationship("DomainEvent")


class Notification(db.Model):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = fk("users.id", nullable=False)
    complaint_id: Mapped[int | None] = fk("complaints.id")
    event_id: Mapped[int | None] = fk("domain_events.id")
    template: Mapped[str] = mapped_column(Str)
    channel: Mapped[str] = mapped_column(Str)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    complaint = relationship("Complaint", viewonly=True)


class IntegrationLog(db.Model):
    __tablename__ = "integration_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[int] = fk("providers.id", nullable=False)
    direction: Mapped[str] = mapped_column(Str)
    operation: Mapped[str] = mapped_column(Str)
    complaint_id: Mapped[int | None] = fk("complaints.id")
    status: Mapped[str] = mapped_column(Str)
    http_status: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MockProviderTicket(db.Model):
    __tablename__ = "mock_provider_tickets"
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), primary_key=True)
    report_no: Mapped[str] = mapped_column(Str, primary_key=True)
    service_number: Mapped[str] = mapped_column(Str)
    opened_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Str)
