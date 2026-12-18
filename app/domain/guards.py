"""Executable versions of the guards declared in model.yaml (`guards:`).

Each guard takes a GuardContext built by services/transitions.py from the database.
The comment above each one is the model's expression; tests/unit/test_guards.py checks the
partitions (exactly one of each pair is true) the review required.
"""
from dataclasses import dataclass, field
from datetime import date

A04_REASONS = {"out_of_scope", "duplicate", "not_reviewed_with_provider", "incomplete_after_deadline"}
DECISION_TYPES = {"accept_action", "accept_compensation", "settlement", "reject"}     # A-08


@dataclass
class GuardContext:
    today: date
    actor_id: int | None = None
    actor_role: str = ""
    form: dict = field(default_factory=dict)
    # complaint
    complexity: str | None = None
    sensitive: bool = False
    recomplaint_after_silence: bool = False
    seen_by_committee: bool = False
    report_verification: str = "pending"
    report_workdays_since_open: int = 0
    # people
    researcher_active: bool = True
    researcher_on_leave: bool = False
    # requests (A-40): open requests after the current one is closed
    open_requests: int = 0
    open_requests_after_this: int = 0
    # A-56: was the provider heard (referral sent, or a provider request closed)?
    routed_direct: bool = False
    provider_request_closed: bool = False
    # result / decision
    result_author_id: int | None = None
    result_approver_id: int | None = None
    result_violation_referral: bool = False
    decision_actions: list = field(default_factory=list)     # [{"status": ..., "reject_count": n}]
    implementation_due: date | None = None


def report_eligible(c: GuardContext) -> bool:          # verification in [verified_api, pending] and workdays >= 5
    return c.report_verification in ("verified_api", "pending", "verified_manual") and c.report_workdays_since_open >= 5


def has_request_text(c): return bool(c.form.get("note", "").strip())
def reason_in_a04(c): return c.form.get("reason") in A04_REASONS


def routing_referral(c):                                # simple/medium, not sensitive, verified, not a re-complaint
    return (c.complexity in ("simple", "medium") and not c.sensitive
            and c.report_verification != "pending" and not c.recomplaint_after_silence)


def routing_direct(c): return c.complexity == "complex" or c.sensitive or c.recomplaint_after_silence


def structured_response(c): return bool(c.form.get("outcome")) and bool(c.form.get("body", "").strip())
def reject_reasons(c): return len(c.form.get("reasons") or []) >= 1
def researcher_available(c): return c.researcher_active and not c.researcher_on_leave
def request_valid(c): return c.form.get("target") in ("provider", "dept", "beneficiary") and bool(c.form.get("questions"))
def last_open_request(c): return c.open_requests_after_this == 0
def other_requests_open(c): return c.open_requests_after_this > 0
def result_ready(c):                                   # UC-10 1a; A-56: hear the provider before any decision
    return c.open_requests == 0 and (not c.routed_direct or c.provider_request_closed)


def withdraw_reason(c): return bool(c.form.get("reason", "").strip())   # A-57


def _committee_case(c):
    return c.complexity == "complex" or c.sensitive or c.result_violation_referral or c.seen_by_committee


def committee_required(c):                              # SoD + A-50
    return c.actor_role == "lead" and c.actor_id != c.result_author_id and _committee_case(c)


def delegable(c):
    return c.actor_role == "lead" and c.actor_id != c.result_author_id and not _committee_case(c)


def delegated_decision_complete(c):                     # A-50: no violation referral, not own case
    t = c.form.get("decision_type")
    return (t in DECISION_TYPES and t != "reject"                                       # A-55
            and (t == "settlement" or bool(c.form.get("actions")))                     # same rule as the committee
            and not c.form.get("violation_referral")
            and c.actor_id not in (c.result_author_id, c.result_approver_id))


def unprecedented_note(c): return bool(c.form.get("reason", "").strip())
def return_notes(c): return bool(c.form.get("notes", "").strip())


def decision_complete(c):
    t = c.form.get("decision_type")
    return t in DECISION_TYPES and (t in ("reject", "settlement") or bool(c.form.get("actions")))


def requires_action(c): return len(c.decision_actions) > 0
def no_action(c): return len(c.decision_actions) == 0


def all_evidence_accepted(c):
    return bool(c.decision_actions) and all(a["status"] == "accepted" for a in c.decision_actions)


def non_compliance(c):                                  # A-42
    late = c.implementation_due is not None and c.today > c.implementation_due
    return late or any(a.get("reject_count", 0) >= 2 for a in c.decision_actions)


GUARDS = {name: fn for name, fn in globals().items()
          if callable(fn) and not name.startswith("_") and name not in ("GuardContext", "dataclass", "field", "date", "frozenset")}

# Guards that depend on what the user submits (the form, or a choice made in it such as the researcher).
# The UI cannot evaluate them before submission, so it shows the action enabled and the guard runs again
# inside the transaction. tests/unit/test_state_machine.py checks that every guard reading `c.form`, or a
# GuardContext field filled from the form, is listed here (the T15 defect was a missing entry).
FORM_GUARDS = frozenset({"has_request_text", "reason_in_a04", "structured_response", "reject_reasons", "request_valid",
                         "delegated_decision_complete", "unprecedented_note", "return_notes", "decision_complete",
                         "researcher_available", "withdraw_reason"})
FORM_FIELDS = frozenset({"form", "researcher_active", "researcher_on_leave"})   # GuardContext fields set from the form

# Why a guarded action is locked, shown next to the disabled button (05-design §5.1, layer 4).
WHY_LOCKED = {
    "report_eligible": "لم تمر 5 أيام عمل على بلاغك لدى مقدم الخدمة",
    "routing_referral": "الإحالة للشركة متاحة للبسيطة والمتوسطة غير الحساسة بعد التحقق من البلاغ",
    "routing_direct": "الإسناد المباشر متاح فقط عند \"معقدة\" أو \"حساسة\"",
    "researcher_available": "الباحث غير متاح (إجازة أو حساب معطّل)",
    "result_ready": "يوجد طلب إفادة مفتوح، أو لم يُطلب رد مقدم الخدمة بعد (لم تُحل له الشكوى، A-56)",
    "committee_required": "معتمد النتيجة لا يكون كاتبها (فصل المهام)",
    "delegable": "معتمد النتيجة لا يكون كاتبها (فصل المهام)",
    "all_evidence_accepted": "لم تُقبل أدلة كل الإجراءات المطلوبة بعد",
    "non_compliance": "متاح بعد انتهاء مهلة التنفيذ أو رفض دليل الإجراء نفسه مرتين",
    "requires_action": "",
}
