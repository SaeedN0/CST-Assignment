"""View models built from the records: timeline per audience, beneficiary next step (A-28, A-44)."""
from ..domain import clock as clk
from ..domain import labels
from ..domain.state_machine import MACHINE
from ..models import AuditLog, Message, SlaClock
from ..web.filters import greg

# What the beneficiary reads for each transition (A-28: their language, not the internal states).
BEN_TITLES = {
    "T01": "قدّمتَ الشكوى واستلمنا رقمها المرجعي", "T03": "طلبنا منك استكمال الشكوى", "T04": "استكملتَ الشكوى",
    "T05": "أُغلقت لعدم الاستكمال", "T06": "أُغلقت في المراجعة", "T07": "أُحيلت لمقدم الخدمة للحل",
    "T08": "انتقلت للدراسة لدى باحث مختص", "T09": "سحبتَ الشكوى", "T09b": "سحبتَ الشكوى", "T09c": "سحبتَ الشكوى",
    "T10": "ردّ مقدم الخدمة", "T11": "لم يرد مقدم الخدمة في المهلة، فانتقلت للدراسة", "T12": "قبلتَ رد مقدم الخدمة",
    "T13": "رفضتَ رد مقدم الخدمة، فانتقلت للدراسة", "T14": "أُغلقت بقبول ضمني (لم يصل تقييمك)",
    "T15": "بدأ باحث مختص دراسة شكواك", "T19": "رُفعت للجنة المختصة", "T19d": "لدى عضو مفوّض من اللجنة لإصدار القرار",
    "T28": "رُفعت للجنة المختصة", "T21": "طلبت اللجنة دراسة إضافية", "T22": "صدر القرار", "T27": "صدر القرار",
    "T23": "بدأت متابعة تنفيذ القرار", "T24": "أُغلقت: القرار لا يتطلب إجراء", "T25": "أُغلقت بعد ثبوت التنفيذ",
    "T26": "أُغلقت وأُحيل عدم التزام الشركة كمخالفة", "T16": "طُلبت منك معلومة إضافية",
}
STAFF_ACTIONS = labels.ACTIONS | {"access_denied": "محاولة وصول مرفوضة", "sla_breached": "تجاوز المهلة وتصعيد",
                                   "referral_timeout": "انتهت مهلة الإحالة", "evaluation_timeout": "قبول ضمني",
                                   "completion_timeout": "انتهت مهلة الاستكمال", "request_timeout": "انتهت مهلة الطلب",
                                   "start_implementation": "بدء متابعة التنفيذ", "close_no_action": "إغلاق بلا إجراء"}


def timeline(c, audience: str) -> list[dict]:
    rows = []
    for a in AuditLog.query.filter_by(complaint_id=c.id).order_by(AuditLog.id.desc()):
        if audience == "beneficiary":
            if a.transition_id not in BEN_TITLES:
                continue
            if a.transition_id == "T16" and (a.details or {}).get("target") != "beneficiary":
                continue
            rows.append(dict(title=BEN_TITLES[a.transition_id], at=a.created_at, who=None, change=None, body=None))
        else:
            who = (a.actor.full_name if a.actor else labels.ROLES.get(a.actor_role, a.actor_role))
            change = f"{MACHINE.label(a.from_state)} ← {MACHINE.label(a.to_state)}" if a.from_state and a.to_state else None
            rows.append(dict(title=STAFF_ACTIONS.get(a.action, a.action), at=a.created_at, who=who, change=change, body=None))
    return rows


def clock_for_state(c):
    clock = (MACHINE.states[c.state].get("sla") or {}).get("clock")
    if not clock:
        return None
    return (SlaClock.query.filter_by(complaint_id=c.id, clock=clock, request_id=None, stopped_at=None)
            .order_by(SlaClock.id.desc()).first())


def next_step(c) -> dict:
    """The "next step" panel for the beneficiary: what we wait for, from whom, until when (P2)."""
    b = MACHINE.states[c.state].get("beneficiary") or {}
    k = clock_for_state(c)
    text = b.get("next_step", "")
    from . import sla
    cal, now = sla.calendar(), clk.now()
    late = bool(k and k.due_at < now)
    if "{deadline}" in text:
        text = text.replace("{deadline}", (greg(k.due_at) + (" (تأخرنا عنه، ونتابعه الآن)" if late else "")) if k else "قريباً")
    if "{expected_decision}" in text:             # approval, then a delegate (3 days) or the committee (10 days)
        simple = c.complexity in ("simple", "medium") and not c.sensitive and not c.seen_by_committee
        base = max(k.due_at.date(), now.date()) if k else now.date()
        text = text.replace("{expected_decision}", greg(cal.add_workdays(base, 3 if simple else 10)))
    if "{remaining}" in text:
        n = cal.workdays_between(now.date(), k.due_at.date()) if k and not late else 0
        phrase = ("اليوم" if n <= 0 else "خلال يوم عمل" if n == 1 else "خلال يومي عمل" if n == 2
                  else f"خلال {n} أيام عمل" if n <= 10 else f"خلال {n} يوم عمل")
        text = text.replace("خلال {remaining} أيام عمل", phrase).replace("{remaining}", str(n))
    if c.state == "closed":
        text = "أُغلقت: " + labels.CLOSURE.get(c.closure_reason, "")
    return dict(text=text, action_required=b.get("action_required") is True, clock=k)


def messages_for(c, audience: str):
    vis = {"beneficiary": ("beneficiary", "all"), "provider": ("provider", "all")}.get(audience)
    q = Message.query.filter_by(complaint_id=c.id)
    if vis:
        q = q.filter(Message.visibility.in_(vis))
    return q.order_by(Message.id).all()
