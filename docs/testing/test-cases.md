# حالات الاختبار ومصفوفة التتبع (مولّدة)

> مولّد بـ `.venv/bin/python tools/testing/report.py` من تشغيل فعلي لـ pytest. لا يُعدّل يدوياً.

## 1. الملخص

| المستوى | دوال الاختبار | الحالات المنفّذة | ناجحة | فاشلة | متجاوزة |
|---|---|---|---|---|---|
| النموذج (Model checks) | 61 | 68 | 68 | 0 | 0 |
| قاعدة البيانات (DDL) | 18 | 18 | 18 | 0 | 0 |
| الوحدة (Unit) | 24 | 24 | 24 | 0 | 0 |
| التكامل (Integration) | 63 | 68 | 67 | 0 | 1 |
| المطابقة (Conformance) | 26 | 140 | 139 | 0 | 1 |
| **المجموع** | **192** | **318** | **316** | **0** | **2** |

## 2. حالات الاختبار (Test Cases)

كل صف دالة اختبار، والدوال المعمّمة (parametrized) تُنفَّذ لكل حالة من النموذج. العمود "المتطلبات" من مصفوفة التتبع.

### النموذج (Model checks)

| المعرّف | الاختبار | ماذا يتحقق | المتطلبات | الحالات | النتيجة |
|---|---|---|---|---|---|
| TC-001 | `test_logical.py::test_closure_without_external_cooperation` | L-03: The Commission must be able to finish every complaint on its own (timers or internal staff). | — | 1 | ✅ ناجح |
| TC-002 | `test_logical.py::test_committee_stickiness` | L-11: what the committee has seen never goes back to a delegate (A-50) | — | 1 | ✅ ناجح |
| TC-003 | `test_logical.py::test_cycles_bounded` | L-07: every loop has a limit or an escalating clock | — | 1 | ✅ ناجح |
| TC-004 | `test_logical.py::test_every_state_reaches_terminal` | L-01: every state can reach closure | — | 1 | ✅ ناجح |
| TC-005 | `test_logical.py::test_lead_escalation_has_second_step` | L-13: every escalation to a team lead has a second step to the department manager (A-58) | — | 1 | ✅ ناجح |
| TC-006 | `test_logical.py::test_no_dead_ends` | L-02: no dead ends | — | 1 | ✅ ناجح |
| TC-007 | `test_logical.py::test_owner_known_on_entry` | L-09: a researcher-owned state is never entered before a researcher is assigned | — | 1 | ✅ ناجح |
| TC-008 | `test_logical.py::test_returning_actions_limited` | L-08: actions that hand work back have a limit | — | 1 | ✅ ناجح |
| TC-009 | `test_logical.py::test_single_owner` | L-04: every active state has one accountable owner | — | 1 | ✅ ناجح |
| TC-010 | `test_logical.py::test_sla_defined` | L-05: every active state has an SLA | — | 1 | ✅ ناجح |
| TC-011 | `test_logical.py::test_srs_status_names_exist` | L-10: every status named in the SRS exists in the model | — | 1 | ✅ ناجح |
| TC-012 | `test_logical.py::test_timeout_defined` | L-06: every active state has a timeout exit or an escalation to a role that can act | — | 1 | ✅ ناجح |
| TC-013 | `test_logical.py::test_withdraw_until_result` | L-12: the beneficiary can withdraw at any stage until the result is submitted (A-57) | — | 1 | ✅ ناجح |
| TC-014 | `test_permissions.py::test_action_single_role` | P-08: every lifecycle action is performed by exactly one role | — | 1 | ✅ ناجح |
| TC-015 | `test_permissions.py::test_ai_never_transitions` | P-01: AI never changes a state on its own (A-18) | — | 1 | ✅ ناجح |
| TC-016 | `test_permissions.py::test_ai_suggests_only` | P-10: AI never reassigns: every AI output is a suggestion approved and audited by a human (A-18, A-48) | — | 1 | ✅ ناجح |
| TC-017 | `test_permissions.py::test_delegate_cannot_reject` | P-13: a delegate never issues a rejection alone; rejections go to the committee (A-55) | — | 1 | ✅ ناجح |
| TC-018 | `test_permissions.py::test_delegate_limits` | P-11: delegated decisions: no violation referrals and no deciding one's own case (A-50) | — | 1 | ✅ ناجح |
| TC-019 | `test_permissions.py::test_dept_minimum` | P-06: internal department sees the question and a summary only (A-38) | — | 1 | ✅ ناجح |
| TC-020 | `test_permissions.py::test_external_no_internal` | P-07: beneficiary and provider never see internal fields | — | 1 | ✅ ناجح |
| TC-021 | `test_permissions.py::test_free_text_internal` | P-09: the beneficiary's free-text explanation stays internal; the provider sees predefined reasons only (A-47) | — | 1 | ✅ ناجح |
| TC-022 | `test_permissions.py::test_least_privilege` | P-05: least privilege: no role acts where it cannot see, read-only roles have no actions | — | 1 | ✅ ناجح |
| TC-023 | `test_permissions.py::test_pii_masking` | P-04: PII is masked for provider, internal department, executives and admins (A-11, A-38) | — | 1 | ✅ ناجح |
| TC-024 | `test_permissions.py::test_provider_heard_before_result` | P-14: no result goes forward against a provider that was never heard (A-56) | — | 1 | ✅ ناجح |
| TC-025 | `test_permissions.py::test_provider_inbox_items` | P-12: the provider acts only while an inbox item is open; late replies are refused (A-51) | — | 1 | ✅ ناجح |
| TC-026 | `test_permissions.py::test_provider_scope` | P-03: provider sees only its own inbox items | — | 1 | ✅ ناجح |
| TC-027 | `test_permissions.py::test_separation_of_duties` | P-02: separation of duties: nobody approves their own result | — | 1 | ✅ ناجح |
| TC-028 | `test_programmatic.py::test_auto_only_from_system_states` | G-04: automatic exits only from transient/system states; human states leave by action or timer | — | 1 | ✅ ناجح |
| TC-029 | `test_programmatic.py::test_clocks_consistent` | G-03: SLA effects reference known clocks | — | 1 | ✅ ناجح |
| TC-030 | `test_programmatic.py::test_deterministic` | G-01: deterministic: same state+action+actor -> guards form a declared partition | — | 1 | ✅ ناجح |
| TC-031 | `test_programmatic.py::test_event_and_audit` | G-02: every state change emits a domain event and an audit entry | — | 1 | ✅ ناجح |
| TC-032 | `test_programmatic.py::test_guards_expressions` | G-08: every guard has an unambiguous expression | — | 1 | ✅ ناجح |
| TC-033 | `test_programmatic.py::test_replay_journey` | G-06: the reference state machine replays Ahmed's journey (CMP-2026-00417) | — | 1 | ✅ ناجح |
| TC-034 | `test_programmatic.py::test_requirements_traced` | G-07: every must-have requirement is traceable to a screen or a model element | — | 1 | ✅ ناجح |
| TC-035 | `test_programmatic.py::test_transient_resolve` | G-05: transient states always resolve | — | 1 | ✅ ناجح |
| TC-036 | `test_realistic.py::test_all_close` | S-01: every simulated complaint closes, in every edge-case scenario | — | 8 | ✅ ناجح |
| TC-037 | `test_realistic.py::test_external_deadlines` | S-07: external deadlines are realistic: provider misses at most 20% of referral/request deadlines | — | 1 | ✅ ناجح |
| TC-038 | `test_realistic.py::test_never_unowned` | S-02: a named person is responsible for every open complaint on every day | — | 1 | ✅ ناجح |
| TC-039 | `test_realistic.py::test_no_orphan_replies` | S-03: every reply to a request lands on a modelled transition | — | 1 | ✅ ناجح |
| TC-040 | `test_realistic.py::test_referral_measurable` | S-05: resolution at referral is measurable, and silence is reported apart from explicit acceptance | — | 1 | ✅ ناجح |
| TC-041 | `test_realistic.py::test_sla_realistic` | S-04: each internal SLA is met in at least 85% of cases at base load | — | 1 | ✅ ناجح |
| TC-042 | `test_realistic.py::test_workload` | S-06: researcher utilisation stays below 85% at base staffing | — | 1 | ✅ ناجح |
| TC-043 | `test_ui.py::test_accessibility` | U-08: accessibility scan with Playwright (WCAG 2.2 AA rule subset; axe-core when installed) | — | 1 | ✅ ناجح |
| TC-044 | `test_ui.py::test_actions_on_screen` | U-02: every action mapped to a screen is visible on it | — | 1 | ✅ ناجح |
| TC-045 | `test_ui.py::test_every_action_has_screen` | U-04: every allowed human action appears enabled on at least one screen | — | 1 | ✅ ناجح |
| TC-046 | `test_ui.py::test_links` | U-06: internal links resolve | — | 1 | ✅ ناجح |
| TC-047 | `test_ui.py::test_locked_consistent` | U-05: locked actions are disallowed or guarded | — | 1 | ✅ ناجح |
| TC-048 | `test_ui.py::test_masking_on_screens` | U-07: PII and internal free text never appear on provider/department screens, and masking is shown | — | 1 | ✅ ناجح |
| TC-049 | `test_ui.py::test_matrix_matches_doc` | U-10: screen-to-requirement links match the wireframes document (§6) | — | 1 | ✅ ناجح |
| TC-050 | `test_ui.py::test_no_disallowed_action` | U-03: no screen offers an action the role may not do in that state | — | 1 | ✅ ناجح |
| TC-051 | `test_ui.py::test_screens_exist` | U-01: model screens match the built prototype | — | 1 | ✅ ناجح |
| TC-052 | `test_ui.py::test_token_contrast` | U-09: token contrast (cms.css) meets WCAG AA | — | 1 | ✅ ناجح |
| TC-053 | `test_workflow.py::test_beneficiary_notified` | W-02: beneficiary is notified at every transition that matters to them | — | 1 | ✅ ناجح |
| TC-054 | `test_workflow.py::test_beneficiary_reminders` | W-06: a reminder is sent before every beneficiary deadline | — | 1 | ✅ ناجح |
| TC-055 | `test_workflow.py::test_beneficiary_view` | W-01: each phase is clear to the beneficiary: stage + next step + deadline | — | 1 | ✅ ناجح |
| TC-056 | `test_workflow.py::test_deadline_clock_started` | W-07: every clock shown to the beneficiary is started on entry | — | 1 | ✅ ناجح |
| TC-057 | `test_workflow.py::test_in_state_actions_notify` | W-09: every in-state action that affects another party notifies them (A-51) | — | 1 | ✅ ناجح |
| TC-058 | `test_workflow.py::test_new_owner_notified` | W-04: no 'lost' complaint: the new owner is notified on every hand-over | — | 1 | ✅ ناجح |
| TC-059 | `test_workflow.py::test_paths_converge` | W-05: referral path and direct study path converge consistently | — | 1 | ✅ ناجح |
| TC-060 | `test_workflow.py::test_provider_notified` | W-03: provider is notified whenever it has to act | — | 1 | ✅ ناجح |
| TC-061 | `test_workflow.py::test_reassignment_notifies` | W-08: a reassignment notifies the new and the previous owner (A-51) | — | 1 | ✅ ناجح |

### قاعدة البيانات (DDL)

| المعرّف | الاختبار | ماذا يتحقق | المتطلبات | الحالات | النتيجة |
|---|---|---|---|---|---|
| TC-062 | `test_schema.py::test_attachment_limits` |  | — | 1 | ✅ ناجح |
| TC-063 | `test_schema.py::test_audit_log_is_append_only` |  | — | 1 | ✅ ناجح |
| TC-064 | `test_schema.py::test_clocks_match_model` |  | — | 1 | ✅ ناجح |
| TC-065 | `test_schema.py::test_closed_needs_reason_and_draft_has_no_ref` |  | — | 1 | ✅ ناجح |
| TC-066 | `test_schema.py::test_closure_reasons_match_model` |  | — | 1 | ✅ ناجح |
| TC-067 | `test_schema.py::test_complexities_match_model` |  | — | 1 | ✅ ناجح |
| TC-068 | `test_schema.py::test_decision_is_final` |  | — | 1 | ✅ ناجح |
| TC-069 | `test_schema.py::test_events_cover_model` |  | — | 1 | ✅ ناجح |
| TC-070 | `test_schema.py::test_internal_note_cannot_be_shared` |  | — | 1 | ✅ ناجح |
| TC-071 | `test_schema.py::test_journey_persists_with_audit_and_events` |  | — | 1 | ✅ ناجح |
| TC-072 | `test_schema.py::test_provider_user_needs_provider` |  | — | 1 | ✅ ناجح |
| TC-073 | `test_schema.py::test_provider_view_has_no_personal_data` | A-11 / A-47 at the data layer: the provider view exposes none of the masked fields. | — | 1 | ✅ ناجح |
| TC-074 | `test_schema.py::test_report_verification_matches_model` |  | — | 1 | ✅ ناجح |
| TC-075 | `test_schema.py::test_return_requires_notes` |  | — | 1 | ✅ ناجح |
| TC-076 | `test_schema.py::test_roles_match_model` |  | — | 1 | ✅ ناجح |
| TC-077 | `test_schema.py::test_schema_loads` |  | — | 1 | ✅ ناجح |
| TC-078 | `test_schema.py::test_separation_of_duties` | A-42: the approver of a result is never its author. | — | 1 | ✅ ناجح |
| TC-079 | `test_schema.py::test_states_match_model` |  | — | 1 | ✅ ناجح |

### الوحدة (Unit)

| المعرّف | الاختبار | ماذا يتحقق | المتطلبات | الحالات | النتيجة |
|---|---|---|---|---|---|
| TC-080 | `test_calendar.py::test_add_workdays_skips_weekend_and_holidays` |  | — | 1 | ✅ ناجح |
| TC-081 | `test_calendar.py::test_deadline_at_end_of_day` |  | — | 1 | ✅ ناجح |
| TC-082 | `test_calendar.py::test_pause_extends_by_paused_workdays` |  | — | 1 | ✅ ناجح |
| TC-083 | `test_calendar.py::test_weekend_is_friday_saturday` |  | — | 1 | ✅ ناجح |
| TC-084 | `test_calendar.py::test_workdays_between_counts_only_workdays` |  | — | 1 | ✅ ناجح |
| TC-085 | `test_guards.py::test_delegate_decision_requiring_action_lists_the_actions` |  | — | 1 | ✅ ناجح |
| TC-086 | `test_guards.py::test_delegate_never_decides_a_case_he_wrote_or_approved` |  | — | 1 | ✅ ناجح |
| TC-087 | `test_guards.py::test_delegate_never_rejects_or_refers_a_violation` |  | — | 1 | ✅ ناجح |
| TC-088 | `test_guards.py::test_five_workdays_after_the_provider_report` |  | — | 1 | ✅ ناجح |
| TC-089 | `test_guards.py::test_implemented_closure_needs_every_action_accepted` |  | — | 1 | ✅ ناجح |
| TC-090 | `test_guards.py::test_lead_never_approves_his_own_result` |  | — | 1 | ✅ ناجح |
| TC-091 | `test_guards.py::test_non_compliance_only_after_deadline_or_two_rejections` |  | — | 1 | ✅ ناجح |
| TC-092 | `test_guards.py::test_result_waits_for_the_provider_when_routed_direct` |  | — | 1 | ✅ ناجح |
| TC-093 | `test_guards.py::test_sensitive_or_complex_never_referred_to_the_provider` |  | — | 1 | ✅ ناجح |
| TC-094 | `test_models_ddl.py::test_columns_match` |  | — | 1 | ✅ ناجح |
| TC-095 | `test_models_ddl.py::test_every_ddl_table_has_a_model_and_back` |  | — | 1 | ✅ ناجح |
| TC-096 | `test_state_machine.py::test_app_model_is_the_reviewed_model` | app/domain/model.yaml is a copy; any drift from the reviewed model fails here (CLAUDE.md). | — | 1 | ✅ ناجح |
| TC-097 | `test_state_machine.py::test_every_model_guard_is_implemented` |  | — | 1 | ✅ ناجح |
| TC-098 | `test_state_machine.py::test_form_dependent_guards_are_declared` | A guard that reads the submitted form must be in FORM_GUARDS, or the UI locks the action (defect BUG-01, T15). | — | 1 | ✅ ناجح |
| TC-099 | `test_state_machine.py::test_guard_partitions_never_overlap` |  | — | 1 | ✅ ناجح |
| TC-100 | `test_state_machine.py::test_limits_are_enforced` |  | — | 1 | ✅ ناجح |
| TC-101 | `test_state_machine.py::test_same_transitions_as_reference` |  | — | 1 | ✅ ناجح |
| TC-102 | `test_state_machine.py::test_unguarded_transitions_fire_like_the_reference` |  | — | 1 | ✅ ناجح |
| TC-103 | `test_state_machine.py::test_wrong_role_is_refused` |  | — | 1 | ✅ ناجح |

### التكامل (Integration)

| المعرّف | الاختبار | ماذا يتحقق | المتطلبات | الحالات | النتيجة |
|---|---|---|---|---|---|
| TC-104 | `test_access.py::test_api_auth_and_scope` |  | FR-INT-04 | 1 | ✅ ناجح |
| TC-105 | `test_access.py::test_api_rejects_action_in_wrong_state` |  | FR-INT-09 | 1 | ✅ ناجح |
| TC-106 | `test_access.py::test_beneficiary_cannot_open_others_complaint` |  | — | 1 | ✅ ناجح |
| TC-107 | `test_access.py::test_dept_sees_question_not_identity` |  | FR-DEP-01 | 1 | ✅ ناجح |
| TC-108 | `test_access.py::test_internal_attachment_not_downloadable_by_provider` |  | FR-CMP-03، FR-DOC-04 | 1 | ✅ ناجح |
| TC-109 | `test_access.py::test_provider_cannot_see_another_providers_complaint` |  | FR-PRV-01 | 1 | ✅ ناجح |
| TC-110 | `test_access.py::test_provider_screens_never_show_identity` |  | FR-PRV-03 | 1 | ✅ ناجح |
| TC-111 | `test_access.py::test_role_gate` |  | FR-AUTH-05 | 1 | ✅ ناجح |
| TC-112 | `test_access.py::test_staff_out_of_scope_is_403` |  | — | 1 | ✅ ناجح |
| TC-113 | `test_journey.py::test_ahmed_full_journey` |  | FR-AUTH-03، FR-CMP-01، FR-CMP-03، FR-CMP-04، FR-DOC-01، FR-DOC-03، FR-FUP-04، FR-INT-01، FR-INT-02، FR-INT-03، FR-INT-04، FR-INT-05، FR-NTF-01، FR-NTF-02 | 1 | ✅ ناجح |
| TC-114 | `test_layers.py::test_department_files_stay_internal` |  | — | 1 | ✅ ناجح |
| TC-115 | `test_layers.py::test_in_state_action_refused_for_wrong_role` |  | — | 1 | ✅ ناجح |
| TC-116 | `test_layers.py::test_scope_layer_beneficiary_only_own` |  | — | 1 | ✅ ناجح |
| TC-117 | `test_layers.py::test_scope_layer_provider_only_own_inbox` |  | — | 1 | ✅ ناجح |
| TC-118 | `test_layers.py::test_scope_layer_researcher_only_assigned` |  | — | 1 | ✅ ناجح |
| TC-119 | `test_layers.py::test_transition_and_its_follow_up_are_one_transaction` |  | — | 1 | ✅ ناجح |
| TC-120 | `test_review_fixes.py::test_admin_cannot_create_researcher_without_team` |  | — | 1 | ✅ ناجح |
| TC-121 | `test_review_fixes.py::test_admin_creates_staff_user_with_roles` |  | FR-ADM-01 | 1 | ✅ ناجح |
| TC-122 | `test_review_fixes.py::test_api_referral_response_with_attachment` |  | — | 1 | ✅ ناجح |
| TC-123 | `test_review_fixes.py::test_assign_researcher_is_enabled_for_the_lead` |  | — | 1 | ✅ ناجح |
| TC-124 | `test_review_fixes.py::test_csv_export_has_no_beneficiary_identity` |  | FR-RPT-04 | 1 | ✅ ناجح |
| TC-125 | `test_review_fixes.py::test_delegate_cannot_reject` |  | — | 1 | ✅ ناجح |
| TC-126 | `test_review_fixes.py::test_department_cannot_answer_another_departments_request` |  | — | 1 | ⏭️ متجاوز |
| TC-127 | `test_review_fixes.py::test_department_sees_only_open_requests_to_it` |  | FR-DEP-01 | 1 | ✅ ناجح |
| TC-128 | `test_review_fixes.py::test_every_triage_closing_reason_is_storable` |  | — | 1 | ✅ ناجح |
| TC-129 | `test_review_fixes.py::test_login_never_redirects_off_site` |  | — | 3 | ✅ ناجح |
| TC-130 | `test_review_fixes.py::test_manager_sees_only_escalated_complaints` |  | — | 1 | ✅ ناجح |
| TC-131 | `test_review_fixes.py::test_no_withdrawal_after_the_result` |  | — | 1 | ✅ ناجح |
| TC-132 | `test_review_fixes.py::test_non_admin_cannot_manage_users` |  | FR-ADM-01 | 1 | ✅ ناجح |
| TC-133 | `test_review_fixes.py::test_password_reset_by_email_code` |  | FR-AUTH-07 | 1 | ✅ ناجح |
| TC-134 | `test_review_fixes.py::test_provider_cannot_answer_a_request_to_a_department` |  | — | 1 | ✅ ناجح |
| TC-135 | `test_review_fixes.py::test_provider_sees_only_complaints_that_reached_its_inbox` |  | FR-PRV-01 | 1 | ✅ ناجح |
| TC-136 | `test_review_fixes.py::test_register_refuses_existing_account` |  | — | 1 | ✅ ناجح |
| TC-137 | `test_review_fixes.py::test_register_rejects_invalid_input` |  | FR-AUTH-01 | 4 | ✅ ناجح |
| TC-138 | `test_review_fixes.py::test_reset_does_not_reveal_accounts` |  | — | 1 | ✅ ناجح |
| TC-139 | `test_review_fixes.py::test_result_needs_the_provider_heard_when_routed_direct` |  | — | 1 | ✅ ناجح |
| TC-140 | `test_review_fixes.py::test_visitor_registers_and_activates_with_otp` |  | FR-AUTH-01، FR-AUTH-04 | 1 | ✅ ناجح |
| TC-141 | `test_review_fixes.py::test_withdraw_during_study_needs_a_reason_and_closes_open_items` |  | — | 1 | ✅ ناجح |
| TC-142 | `test_round2.py::test_80_percent_warning_reaches_the_state_owner` |  | — | 1 | ✅ ناجح |
| TC-143 | `test_round2.py::test_admin_cannot_take_case_roles_or_edit_itself` |  | — | 1 | ✅ ناجح |
| TC-144 | `test_round2.py::test_bad_numbers_in_forms_never_500` |  | — | 1 | ✅ ناجح |
| TC-145 | `test_round2.py::test_committee_rejection_never_sends_the_provider_to_implement` |  | — | 1 | ✅ ناجح |
| TC-146 | `test_round2.py::test_demo_login_is_off_outside_demo_mode` |  | — | 1 | ✅ ناجح |
| TC-147 | `test_round2.py::test_late_referral_reply_gets_referral_expired` |  | — | 1 | ✅ ناجح |
| TC-148 | `test_round2.py::test_locked_account_cannot_get_a_mobile_code` |  | — | 1 | ✅ ناجح |
| TC-149 | `test_round2.py::test_otp_can_be_resent` |  | — | 1 | ✅ ناجح |
| TC-150 | `test_round2.py::test_recomplaint_after_implicit_acceptance_skips_referral` |  | — | 1 | ✅ ناجح |
| TC-151 | `test_round2.py::test_reset_code_guessing_locks_the_account_across_new_codes` |  | — | 1 | ✅ ناجح |
| TC-152 | `test_round2.py::test_self_transition_bumps_the_version` | Two parties answering the last two requests at once: the second commit must fail, not strand the case. | — | 1 | ✅ ناجح |
| TC-153 | `test_round2.py::test_unfinished_signup_does_not_block_the_identity` |  | — | 1 | ✅ ناجح |
| TC-154 | `test_round2.py::test_withdrawal_tells_provider_and_department` |  | — | 1 | ✅ ناجح |
| TC-155 | `test_round3.py::test_completion_timeout_closes_the_completion_request` | BUG-41, found by the launch simulation: T05 closed the case but left its completion request open. | — | 1 | ✅ ناجح |
| TC-156 | `test_round3.py::test_first_step_asks_only_for_the_company` |  | — | 1 | ✅ ناجح |
| TC-157 | `test_round3.py::test_not_sure_category_and_no_title_still_submit` |  | — | 1 | ✅ ناجح |
| TC-158 | `test_round3.py::test_worklist_cap_keeps_the_most_overdue` | BUG-42: the worklist took the newest N complaints before sorting, so at volume the most overdue disappeared. | — | 1 | ✅ ناجح |
| TC-159 | `test_security.py::test_api_json_never_carries_identity_even_escaped` | The API answers JSON with escaped Arabic; check the decoded payload, not the raw bytes (BUG-12). | — | 1 | ✅ ناجح |
| TC-160 | `test_security.py::test_passwords_and_api_keys_are_hashed` |  | — | 1 | ✅ ناجح |
| TC-161 | `test_security.py::test_post_without_csrf_token_is_refused` | TestConfig disables CSRF for convenience; the real configuration must refuse a forged POST (NFR). | — | 1 | ✅ ناجح |
| TC-162 | `test_timer.py::test_escalation_ends_when_the_owner_acts` | BUG-21: the lead assigns after the escalation; it leaves the manager's list (it was shown as still late). | — | 1 | ✅ ناجح |
| TC-163 | `test_timer.py::test_leave_start_tells_the_lead_once` | A-43: a researcher's leave starts; the lead is told once per case and the case shows as his to reassign. | — | 1 | ✅ ناجح |
| TC-164 | `test_timer.py::test_referral_timeout_moves_to_assigned_through_t11` |  | — | 1 | ✅ ناجح |
| TC-165 | `test_timer.py::test_study_overdue_escalates_lead_then_manager_not_reassigned` |  | FR-NTF-03 | 1 | ✅ ناجح |
| TC-166 | `test_timer.py::test_warning_at_80_percent_once` |  | FR-NTF-03 | 1 | ✅ ناجح |

### المطابقة (Conformance)

| المعرّف | الاختبار | ماذا يتحقق | المتطلبات | الحالات | النتيجة |
|---|---|---|---|---|---|
| TC-167 | `test_links.py::test_no_broken_links_for_any_user_and_role` |  | — | 1 | ✅ ناجح |
| TC-168 | `test_model_conformance.py::test_actor_can_fire_through_the_ui` |  | FR-CMP-02، FR-CMP-05، FR-CMP-07، FR-CMP-08، FR-COM-01، FR-COM-02، FR-COM-04، FR-COM-05، FR-COM-06، FR-COM-07، FR-DEP-02، FR-FUP-03، FR-FUP-05، FR-INV-01، FR-INV-02، FR-INV-03، FR-INV-06، FR-PRV-02، FR-REF-01، FR-REF-02، FR-REF-03، FR-REF-04، FR-REF-05، FR-REF-06، FR-TRG-02، FR-TRG-03، FR-TRG-05، FR-TRG-06 | 37 | ✅ ناجح |
| TC-169 | `test_model_conformance.py::test_in_state_action_is_offered` |  | FR-COM-08، FR-FUP-02، FR-INV-05، FR-PRV-04، FR-TRG-04، FR-TRG-07، FR-TRG-08، FR-TRG-09، FR-TRG-10 | 39 | ✅ ناجح |
| TC-170 | `test_model_conformance.py::test_other_roles_cannot_fire` |  | — | 36 | ✅ ناجح |
| TC-171 | `test_requirements.py::test_admin_changes_sla_from_now_on` |  | FR-ADM-04 | 1 | ✅ ناجح |
| TC-172 | `test_requirements.py::test_admin_manages_provider_integration_and_keys` |  | FR-ADM-02، FR-ADM-05 | 1 | ✅ ناجح |
| TC-173 | `test_requirements.py::test_admin_maps_category_to_team` |  | FR-ADM-03 | 1 | ✅ ناجح |
| TC-174 | `test_requirements.py::test_audit_log_cannot_be_changed` |  | FR-DOC-03 | 1 | ✅ ناجح |
| TC-175 | `test_requirements.py::test_beneficiary_is_told_at_each_stage` | FR-NTF-01: every transition that the model says notifies the beneficiary produced a notification. | FR-NTF-01 | 1 | ✅ ناجح |
| TC-176 | `test_requirements.py::test_beneficiary_sees_list_and_timeline` |  | FR-CMP-06 | 1 | ✅ ناجح |
| TC-177 | `test_requirements.py::test_case_file_gathers_messages_and_files` |  | FR-DOC-02 | 1 | ✅ ناجح |
| TC-178 | `test_requirements.py::test_committee_agenda_by_division` |  | FR-COM-03 | 1 | ✅ ناجح |
| TC-179 | `test_requirements.py::test_dashboard_indicators` |  | FR-RPT-01، FR-RPT-02، FR-RPT-03 | 1 | ✅ ناجح |
| TC-180 | `test_requirements.py::test_each_role_lands_on_its_own_page` |  | FR-AUTH-05 | 6 | ✅ ناجح |
| TC-181 | `test_requirements.py::test_every_requirement_is_traced` |  | — | 1 | ✅ ناجح |
| TC-182 | `test_requirements.py::test_every_transition_writes_its_audit_row` | FR-DOC-01: each fired transition of the seeded journeys has exactly one audit row with its id. | FR-DOC-01 | 1 | ✅ ناجح |
| TC-183 | `test_requirements.py::test_implementation_deadline_is_followed` |  | FR-FUP-01 | 1 | ✅ ناجح |
| TC-184 | `test_requirements.py::test_internal_notes_never_reach_beneficiary_or_provider` |  | FR-INV-04 | 1 | ✅ ناجح |
| TC-185 | `test_requirements.py::test_lockout_after_five_failures` |  | FR-AUTH-06 | 1 | ✅ ناجح |
| TC-186 | `test_requirements.py::test_mobile_otp_login` |  | FR-AUTH-02 | 1 | ✅ ناجح |
| TC-187 | `test_requirements.py::test_mock_provider_and_integration_log` |  | FR-INT-01، FR-INT-07، FR-INT-08 | 1 | ✅ ناجح |
| TC-188 | `test_requirements.py::test_nafath_returns_name_and_id` |  | FR-AUTH-03 | 1 | ✅ ناجح |
| TC-189 | `test_requirements.py::test_notification_centre` |  | FR-NTF-04 | 1 | ✅ ناجح |
| TC-190 | `test_requirements.py::test_possible_duplicate_is_flagged_not_closed` |  | FR-CMP-09 | 1 | ✅ ناجح |
| TC-191 | `test_requirements.py::test_provider_system_down_does_not_block_submission` |  | FR-INT-06 | 1 | ✅ ناجح |
| TC-192 | `test_requirements.py::test_triage_queue_nearest_deadline_first` |  | FR-TRG-01 | 1 | ✅ ناجح |

## 3. مصفوفة التتبع: المتطلب ← حالات الاختبار

| المتطلب | الأولوية | حالات الاختبار | النتيجة |
|---|---|---|---|
| FR-AUTH-01 | M | TC-137، TC-140 | ✅ |
| FR-AUTH-02 | M | TC-186 | ✅ |
| FR-AUTH-03 | M | TC-113، TC-188 | ✅ |
| FR-AUTH-04 | M | TC-140 | ✅ |
| FR-AUTH-05 | M | TC-111، TC-180 | ✅ |
| FR-AUTH-06 | S | TC-185 | ✅ |
| FR-AUTH-07 | S | TC-133 | ✅ |
| FR-CMP-01 | M | TC-113 | ✅ |
| FR-CMP-02 | M | TC-168 | ✅ |
| FR-CMP-03 | M | TC-108، TC-113 | ✅ |
| FR-CMP-04 | S | TC-113 | ✅ |
| FR-CMP-05 | M | TC-168 | ✅ |
| FR-CMP-06 | M | TC-176 | ✅ |
| FR-CMP-07 | M | TC-168 | ✅ |
| FR-CMP-08 | S | TC-168 | ✅ |
| FR-CMP-09 | S | TC-190 | ✅ |
| FR-TRG-01 | M | TC-192 | ✅ |
| FR-TRG-02 | M | TC-168 | ✅ |
| FR-TRG-03 | M | TC-168 | ✅ |
| FR-TRG-04 | S | TC-169 | ✅ |
| FR-TRG-05 | M | TC-168 | ✅ |
| FR-TRG-06 | M | TC-168 | ✅ |
| FR-TRG-07 | S | TC-169 | ✅ |
| FR-TRG-09 | M | TC-169 | ✅ |
| FR-TRG-10 | S | TC-169 | ✅ |
| FR-TRG-08 | S | TC-169 | ✅ |
| FR-REF-01 | M | TC-168 | ✅ |
| FR-REF-02 | M | TC-168 | ✅ |
| FR-REF-03 | M | TC-168 | ✅ |
| FR-REF-04 | M | TC-168 | ✅ |
| FR-REF-05 | M | TC-168 | ✅ |
| FR-REF-06 | M | TC-168 | ✅ |
| FR-INV-01 | M | TC-168 | ✅ |
| FR-INV-02 | M | TC-168 | ✅ |
| FR-INV-03 | S | TC-168 | ✅ |
| FR-INV-04 | M | TC-184 | ✅ |
| FR-INV-05 | C | TC-169 | ✅ |
| FR-INV-06 | S | TC-168 | ✅ |
| FR-PRV-01 | M | TC-109، TC-135 | ✅ |
| FR-PRV-02 | M | TC-168 | ✅ |
| FR-PRV-03 | M | TC-110 | ✅ |
| FR-PRV-04 | M | TC-169 | ✅ |
| FR-DEP-01 | M | TC-107، TC-127 | ✅ |
| FR-DEP-02 | M | TC-168 | ✅ |
| FR-DOC-01 | M | TC-113، TC-182 | ✅ |
| FR-DOC-02 | M | TC-177 | ✅ |
| FR-DOC-03 | M | TC-113، TC-174 | ✅ |
| FR-DOC-04 | M | TC-108 | ✅ |
| FR-COM-01 | M | TC-168 | ✅ |
| FR-COM-02 | M | TC-168 | ✅ |
| FR-COM-03 | S | TC-178 | ✅ |
| FR-COM-04 | M | TC-168 | ✅ |
| FR-COM-06 | M | TC-168 | ✅ |
| FR-COM-07 | M | TC-168 | ✅ |
| FR-COM-08 | S | TC-169 | ✅ |
| FR-COM-05 | S | TC-168 | ✅ |
| FR-NTF-01 | M | TC-113، TC-175 | ✅ |
| FR-NTF-02 | M | TC-113 | ✅ |
| FR-NTF-03 | M | TC-165، TC-166 | ✅ |
| FR-NTF-04 | M | TC-189 | ✅ |
| FR-FUP-01 | M | TC-183 | ✅ |
| FR-FUP-02 | M | TC-169 | ✅ |
| FR-FUP-03 | M | TC-168 | ✅ |
| FR-FUP-04 | S | TC-113 | ✅ |
| FR-FUP-05 | M | TC-168 | ✅ |
| FR-RPT-01 | M | TC-179 | ✅ |
| FR-RPT-02 | S | TC-179 | ✅ |
| FR-RPT-03 | S | TC-179 | ✅ |
| FR-RPT-04 | C | TC-124 | ✅ |
| FR-ADM-01 | M | TC-121، TC-132 | ✅ |
| FR-ADM-02 | M | TC-172 | ✅ |
| FR-ADM-03 | M | TC-173 | ✅ |
| FR-ADM-04 | S | TC-171 | ✅ |
| FR-ADM-05 | M | TC-172 | ✅ |
| FR-INT-01 | M | TC-113، TC-187 | ✅ |
| FR-INT-02 | M | TC-113 | ✅ |
| FR-INT-03 | M | TC-113 | ✅ |
| FR-INT-04 | M | TC-104، TC-113 | ✅ |
| FR-INT-05 | M | TC-113 | ✅ |
| FR-INT-09 | M | TC-105 | ✅ |
| FR-INT-06 | S | TC-191 | ✅ |
| FR-INT-07 | M | TC-187 | ✅ |
| FR-INT-08 | M | TC-187 | ✅ |

**التغطية:** 83 من 83 متطلباً لها اختبار، وكل متطلبات M وS مغطاة (يفرضها `test_every_requirement_is_traced`).
