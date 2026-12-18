"""Arabic UI labels for model identifiers (states come from model.yaml itself)."""

ACTIONS = {
    "submit": "إرسال الشكوى", "withdraw": "سحب الشكوى", "provide_completion": "إرسال الاستكمال",
    "accept_response": "نعم، حُلّت مشكلتي", "reject_response": "لا، لم تُحل", "add_info": "إضافة معلومة أو مرفق",
    "rate_satisfaction": "تقييم الرضا", "download_decision": "تنزيل القرار", "edit_draft": "تعديل المسودة",
    "save_draft": "حفظ المسودة", "delete_draft": "حذف المسودة",
    "open_triage": "بدء الفرز", "request_completion": "طلب استكمال من المستفيد", "close_at_triage": "إغلاق مسبب",
    "refer": "إحالة لمقدم الخدمة", "assign_team": "إسناد مباشر للفريق", "accept_ai_suggestion": "اعتماد الاقتراح الآلي",
    "verify_report_manually": "تحقق يدوي من البلاغ",
    "assign_researcher": "إسناد لباحث", "reassign": "إعادة إسناد", "approve_result": "اعتماد ورفع",
    "return_result": "إعادة للباحث مع ملاحظات",
    "open_request": "طلب إفادة أو إيضاح", "submit_result": "إرسال النتيجة للاعتماد", "add_note": "ملاحظة داخلية",
    "add_document": "إضافة مرفق", "set_visibility": "تغيير ظهور مرفق", "save_result_draft": "حفظ مسودة النتيجة",
    "extend_request": "تمديد مهلة طلب", "accept_evidence": "قبول الدليل", "reject_evidence": "رفض الدليل",
    "close_implemented": "إغلاق: ثبت التنفيذ", "close_non_compliance": "إغلاق لعدم الالتزام وإحالة مخالفة",
    "respond_referral": "الرد على الإحالة", "respond_request": "الرد على الطلب", "request_extension": "طلب تمديد المهلة",
    "save_response_draft": "حفظ مسودة الرد", "upload_evidence": "رفع دليل التنفيذ",
    "forward_request": "تحويل لإدارة أخرى",
    "record_decision": "تسجيل القرار", "return_for_study": "إعادة للدراسة", "schedule_session": "جدولة في جلسة",
    "review_delegated_sample": "مراجعة عينة القرارات المفوّضة", "refer_to_committee": "إحالة للجنة",
    "reassign_escalated": "اعتماد إعادة الإسناد المقترحة", "follow_up_committee": "متابعة مع اللجنة",
}

ROLES = {
    "beneficiary": "المستفيد", "provider": "مقدم الخدمة", "triage": "موظف الفرز", "lead": "رئيس الفريق",
    "researcher": "الباحث المختص", "dept": "الإدارة الداخلية", "committee": "أمين اللجنة",
    "delegate": "عضو لجنة مفوّض", "manager": "مدير الإدارة", "exec": "الإدارة العليا", "admin": "مدير النظام",
    "system": "النظام", "ai": "الاقتراح الآلي",
}

DECISION_TYPES = {"accept_action": "قبول وإلزام بإجراء", "accept_compensation": "قبول مع تعويض",
                  "settlement": "تسوية ودية", "reject": "رفض الشكوى"}
COMPLEXITY = {"simple": "بسيطة", "medium": "متوسطة", "complex": "معقدة"}
SECTORS = {"telecom": "الاتصالات", "space": "الفضاء", "tech": "التقنية"}
OUTCOMES = {"resolved": "حُلّت المشكلة كلياً", "partially_resolved": "حُلّت جزئياً", "no_fault": "لا يوجد خطأ من جهتنا"}
REJECT_REASONS = {"not_handled": "الشركة لم تعالج طلبي", "disagree": "لا أتفق مع تبرير الشركة",
                  "partial": "الحل جزئي"}                                     # A-36
TRIAGE_CLOSE = {"out_of_scope": "خارج الاختصاص", "duplicate": "مكررة",
                "not_reviewed_with_provider": "لم تُراجَع لدى مقدم الخدمة",
                "incomplete_after_deadline": "ناقصة بعد انتهاء مهلة الاستكمال"}   # A-04
CLOSURE = {"incomplete": "لم تُستكمل في المهلة", "triage_rejected": "أُغلقت في الفرز",
           "resolved_by_referral": "حُلّت بالإحالة", "resolved_by_silence": "قبول ضمني (لم يصل تقييم)",
           "decided_no_action": "صدر القرار ولا يتطلب إجراء", "implemented": "نُفّذ القرار",
           "non_compliance_referred": "أُحيلت لمخالفة لعدم التزام الشركة"}
VISIBILITY = {"internal": "داخلي", "beneficiary": "المستفيد", "provider": "مقدم الخدمة", "all": "يراه موظف الهيئة والشركة"}
STAGES = ["received", "provider", "evaluation", "study", "closed"]

# Notification texts per model template (A-44). {ref} and {deadline} are filled in by the consumer.
TEMPLATES = {
    "leave_reassign": "بدأت إجازة الباحث المسند للشكوى {ref}: أعد إسنادها لباحث متاح.",
    "reassigned_away": "أُعيد إسناد الشكوى {ref} إلى باحث آخر، ولم تعد في قائمتك.",
    "act_add_info": "أضاف المستفيد معلومة أو مرفقاً إلى الشكوى {ref}.",
    "act_extend_request": "مُدّدت مهلة الطلب على الشكوى {ref} مرة واحدة، حتى {deadline}.",
    "act_request_extension": "طلب مقدم الخدمة تمديد مهلة الإفادة على الشكوى {ref}، والقرار لك.",
    "act_forward_request": "حُوّل طلب الإيضاح على الشكوى {ref} إلى إدارة أخرى.",
    "act_schedule_session": "جُدولت الشكوى {ref} في جلسة اللجنة.",
    "act_review_delegated_sample": "اختارت اللجنة القرار المفوّض في الشكوى {ref} ضمن عينة المراجعة.",
    "act_upload_evidence": "رفع مقدم الخدمة دليل تنفيذ على الشكوى {ref} بانتظار تحققك.",
    "act_accept_evidence": "قُبل دليل التنفيذ على الشكوى {ref}.",
    "act_follow_up_committee": "سجّل مدير الإدارة متابعة للشكوى {ref} لدى اللجنة.",
    "act_follow_up_escalated": "سجّل مدير الإدارة متابعة للتأخير في الشكوى {ref}.",
    "receipt": "استلمنا شكواك {ref}، ونراجعها خلال يومي عمل.",
    "completion_requested": "مطلوب منك استكمال الشكوى {ref} قبل {deadline}.",
    "completion_received": "استكمل المستفيد الشكوى {ref}.",
    "closed_incomplete": "أُغلقت الشكوى {ref} لعدم الاستكمال في المهلة، ويمكنك تقديمها من جديد.",
    "closed_with_reason": "أُغلقت الشكوى {ref} في الفرز. السبب موضح في تفاصيلها.",
    "new_referral": "إحالة جديدة {ref} في صندوقكم، والرد قبل {deadline}.",
    "at_provider": "أُحيلت شكواك {ref} لمقدم الخدمة للرد قبل {deadline}.",
    "new_for_team": "شكوى {ref} بانتظار الإسناد لباحث.",
    "to_study": "انتقلت شكواك {ref} للدراسة لدى باحث مختص.",
    "withdrawn": "سُحبت الشكوى {ref}.",
    "provider_responded": "ردّ مقدم الخدمة على شكواك {ref}. قيّم الرد قبل {deadline}.",
    "non_response_recorded": "سُجّل عدم استجابة على الإحالة {ref}.",
    "closed_survey": "أُغلقت شكواك {ref}. شاركنا رأيك في دقيقة.",
    "resolution_accepted": "قبِل المستفيد ردكم على {ref}.",
    "resolution_rejected": "رفض المستفيد ردكم على {ref}، وانتقلت الشكوى للدراسة.",
    "assigned_to_you": "أُسندت لك الشكوى {ref}، والدراسة حتى {deadline}.",
    "study_started": "بدأ باحث مختص دراسة شكواك {ref}، والموعد المتوقع لانتهائها {deadline}.",
    "info_requested": "طلب إفادة جديد على {ref}، والرد قبل {deadline}.",
    "clarification_requested": "طلب إيضاح جديد على {ref}.",
    "info_requested_from_you": "مطلوب منك معلومة في شكواك {ref}.",
    "info_received": "وصل رد على طلب في الشكوى {ref}.",
    "no_response": "انتهت مهلة طلب في {ref} دون رد، وسُجّلت عدم استجابة.",
    "result_submitted": "نتيجة الشكوى {ref} بانتظار اعتمادك.",
    "new_for_committee": "الشكوى {ref} رُفعت للجنة.",
    "at_committee": "رُفعت شكواك {ref} للجنة المختصة، والقرار متوقع قبل {deadline}.",
    "new_delegated": "الشكوى {ref} بانتظار قرارك المفوّض.",
    "at_delegate": "شكواك {ref} لدى عضو مفوّض من اللجنة، والقرار متوقع قبل {deadline}.",
    "returned": "أعاد رئيس الفريق نتيجة {ref} مع ملاحظات.",
    "further_study": "طلبت اللجنة دراسة إضافية للشكوى {ref}.",
    "new_expected_date": "طلبت اللجنة دراسة إضافية لشكواك {ref}، والموعد المتوقع الجديد {deadline}.",
    "decision": "صدر القرار في الشكوى {ref}.",
    "execute_decision": "مطلوب تنفيذ القرار في {ref} قبل {deadline}.",
    "follow_up": "ابدأ متابعة تنفيذ القرار في {ref}.",
    "closed": "أُغلقت الشكوى {ref} بعد ثبوت التنفيذ.",
    "closed_non_compliance": "أُغلقت شكواك {ref} وأُحيل عدم التزام الشركة كمخالفة تنظيمية.",
    "violation_referred": "أُحيلت الشكوى {ref} لمخالفة تنظيمية لعدم الالتزام.",
    "evidence_rejected": "رُفض دليل التنفيذ في {ref}. السبب في صفحة القرار.",
    "sla_warn": "اقتربت مهلة {ref} من الانتهاء ({deadline}).",
    "escalated": "تصعيد: تجاوزت {ref} مهلتها، ومعها اقتراح للمراجعة.",
}
