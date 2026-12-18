# مصفوفة الصلاحيات الكاملة (مولّدة)

| الدور \ الحالة | مسودة | مقدمة | قيد الفرز | بانتظار استكمال المستفيد | محالة لمقدم الخدمة | بانتظار تقييم المستفيد | مسندة للفريق | قيد الدراسة | بانتظار إفادة | بانتظار اعتماد رئيس الفريق | لدى اللجنة | لدى عضو مفوّض | قيد متابعة التنفيذ | مغلقة | مسحوبة |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| المستفيد | `delete_draft`<br>`edit_draft`<br>`save_draft`<br>`submit` | `add_info`<br>`withdraw` | `add_info`<br>`withdraw` | `provide_completion`<br>`withdraw` | `add_info`<br>`withdraw` | `accept_response`<br>`reject_response`<br>`withdraw` | `withdraw` | `withdraw` | `respond_request`<br>`withdraw` | عرض | عرض | عرض | عرض | `download_decision`<br>`rate_satisfaction` | عرض |
| مقدم الخدمة | — | — | — | — | `respond_referral` | عرض | — | — | `request_extension`<br>`respond_request`<br>`save_response_draft` | — | — | — | `download_decision`<br>`upload_evidence` | `download_decision` | — |
| موظف الفرز | — | `open_triage` | `accept_ai_suggestion`<br>`assign_team`<br>`close_at_triage`<br>`refer`<br>`request_completion`<br>`verify_report_manually` | عرض | — | — | — | — | — | — | — | — | — | — | — |
| رئيس الفريق | — | `reassign` | `reassign` | — | — | — | `assign_researcher` | `reassign` | `reassign` | `approve_result`<br>`return_result` | عرض | — | `reassign` | عرض | — |
| الباحث المختص | — | — | — | — | — | — | — | `add_document`<br>`add_note`<br>`open_request`<br>`save_result_draft`<br>`set_visibility`<br>`submit_result` | `add_document`<br>`add_note`<br>`extend_request`<br>`open_request`<br>`set_visibility` | عرض | عرض | — | `accept_evidence`<br>`close_implemented`<br>`close_non_compliance`<br>`reject_evidence` | عرض | — |
| الإدارة الداخلية | — | — | — | — | — | — | — | — | `forward_request`<br>`respond_request` | — | — | — | — | — | — |
| أمين اللجنة | — | — | — | — | — | — | — | — | — | — | `record_decision`<br>`return_for_study`<br>`schedule_session` | — | `review_delegated_sample` | `review_delegated_sample` | — |
| عضو لجنة مفوّض | — | — | — | — | — | — | — | — | — | — | — | `record_decision`<br>`refer_to_committee` | — | — | — |
| مدير الإدارة | — | `follow_up_escalated` | `follow_up_escalated` | — | عرض | عرض | `reassign_escalated` | `follow_up_escalated` | `follow_up_escalated` | `reassign_escalated` | `follow_up_committee` | `reassign_escalated` | `follow_up_escalated` | — | — |
| الإدارة العليا | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| مدير النظام | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| الاقتراح الآلي | — | `suggest_classification` | `suggest_classification` | — | — | — | `suggest_reassignment` | — | — | `suggest_reassignment` | `suggest_reassignment` | `suggest_reassignment` | — | — | — |
| النظام (مؤقتات وقواعد) | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
