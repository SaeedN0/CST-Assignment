# قاموس البيانات (Data Dictionary)

> **مولّد آلياً** من [`schema.sql`](schema.sql) بـ `python3 tools/design/erd.py`. لا يُعدّل يدوياً: عدّل المخطط ثم أعد التوليد.
> 37 جدولاً. الشرح والقرارات في [06-database.md](../06-database.md).

## 1. الهوية والأدوار والجهات

### `users`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `kind` | TEXT | ✓ |  | `beneficiary`, `staff`, `provider` |  |
| `full_name` | TEXT | ✓ |  |  |  |
| `email` | TEXT |  | UK |  |  |
| `mobile` | TEXT |  | UK |  |  |
| `password_hash` | TEXT |  |  |  | NFR-01; NULL for Nafath/mobile-only accounts |
| `team_id` | INTEGER |  | → `teams` |  | staff only |
| `provider_id` | INTEGER |  | → `providers` |  | provider users only |
| `is_active` | INTEGER | ✓ |  | افتراضي `1` | disabled, never deleted (FR-DOC-03) |
| `failed_logins` | INTEGER | ✓ |  | افتراضي `0` | FR-AUTH-06 |
| `locked_until` | TEXT |  |  |  |  |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `user_roles`

A user may hold several roles (e.g. a lead who also triages). Roles = model.yaml roles except system/ai/public, which are not login accounts.

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `user_id` | INTEGER | ✓ | PK |  |  |
| `role` | TEXT | ✓ | PK | `beneficiary`, `provider`, `triage`, `lead`, `researcher`, `dept`, `committee`, `delegate`, `manager`, `exec`, `admin` |  |

### `beneficiary_profiles`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `user_id` | INTEGER | ✓ | PK |  |  |
| `beneficiary_type` | TEXT | ✓ |  | `citizen`, `resident`, `visitor` | FR-AUTH-04 |
| `id_type` | TEXT | ✓ |  | `national_id`, `iqama`, `passport` |  |
| `id_number` | TEXT | ✓ |  |  | PII (A-11): never exposed to providers |
| `nationality` | TEXT |  |  |  |  |
| `verified_via` | TEXT | ✓ |  | `nafath`, `email_otp`, `mobile_otp` | A-01 |

### `teams`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `name` | TEXT | ✓ | UK |  |  |
| `kind` | TEXT | ✓ |  | `triage`, `study`, `internal_dept`, `committee` |  |
| `lead_user_id` | INTEGER |  | → `users` |  | team lead (A-43) |
| `is_active` | INTEGER | ✓ |  | افتراضي `1` |  |

### `staff_leaves`

A-43, FR-TRG-08

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `user_id` | INTEGER | ✓ | → `users` |  |  |
| `starts_on` | TEXT | ✓ |  |  |  |
| `ends_on` | TEXT | ✓ |  |  |  |

### `otp_codes`

FR-AUTH-01/02, 5-minute validity

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `user_id` | INTEGER |  | → `users` |  |  |
| `destination` | TEXT | ✓ |  |  |  |
| `code_hash` | TEXT | ✓ |  |  | hashed like a password |
| `purpose` | TEXT | ✓ |  | `login`, `activate`, `reset` |  |
| `expires_at` | TEXT | ✓ |  |  |  |
| `attempts` | INTEGER | ✓ |  | افتراضي `0` |  |
| `used_at` | TEXT |  |  |  |  |

### `providers`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `name` | TEXT | ✓ | UK |  |  |
| `sector` | TEXT | ✓ |  | `telecom`, `space`, `tech` |  |
| `integration_mode` | TEXT | ✓ |  | `portal`, `api_portal` | A-24 |
| `verify_endpoint` | TEXT |  |  |  | report verification URL (mock, A-26) |
| `is_active` | INTEGER | ✓ |  | افتراضي `1` |  |

### `provider_api_keys`

FR-ADM-05, NFR-15

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `provider_id` | INTEGER | ✓ | → `providers` |  |  |
| `key_prefix` | TEXT | ✓ |  |  | shown in the UI (cms_live_...3f9a) |
| `key_hash` | TEXT | ✓ | UK |  | the key itself is shown once, never stored |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |
| `revoked_at` | TEXT |  |  |  |  |

## 2. الإعدادات والقواعد

### `categories`

FR-ADM-03, A-03

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `name` | TEXT | ✓ | UK |  |  |
| `public_label` | TEXT | ✓ |  |  | wording shown to the beneficiary (B-10) |
| `sectors` | TEXT | ✓ |  |  | JSON list of sectors |
| `default_team_id` | INTEGER |  | → `teams` |  |  |
| `always_sensitive` | INTEGER | ✓ |  | افتراضي `0` | e.g. privacy (A-22) |
| `out_of_scope_to` | TEXT |  |  |  | e.g. postal -> transport authority (A-15) |
| `is_active` | INTEGER | ✓ |  | افتراضي `1` |  |

### `category_keywords`

A-18: keyword suggestion rules

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `category_id` | INTEGER | ✓ | → `categories` |  |  |
| `keyword` | TEXT | ✓ |  |  |  |

### `sla_policies`

FR-ADM-04, A-05; one row per clock (x complexity)

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `clock` | TEXT | ✓ |  | `triage`, `completion`, `referral`, `evaluation`, `assignment`, `study`, `approval`, `committee`, `delegate`, `implementation`, `request` |  |
| `complexity` | TEXT |  |  | `simple`, `medium`, `complex` |  |
| `workdays` | INTEGER | ✓ |  | `> 0` |  |
| `warn_ratio` | REAL | ✓ |  | افتراضي `0.8` | A-06 |
| `valid_from` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` | changes never touch running clocks |

### `holidays`

A-33

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `day` | TEXT | ✓ | PK |  |  |
| `name` | TEXT | ✓ |  |  |  |

## 3. الشكوى ومسارها

### `complaints`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `ref_no` | TEXT |  | UK |  | CMP-YYYY-NNNNN, set on submit (FR-CMP-05) |
| `beneficiary_id` | INTEGER | ✓ | → `users` |  |  |
| `provider_id` | INTEGER | ✓ | → `providers` |  |  |
| `sector` | TEXT | ✓ |  | `telecom`, `space`, `tech` |  |
| `category_id` | INTEGER |  | → `categories` |  | confirmed by triage |
| `beneficiary_category_id` | INTEGER |  | → `categories` |  | what the beneficiary picked |
| `subject` | TEXT | ✓ |  |  |  |
| `description` | TEXT | ✓ |  |  |  |
| `service_number` | TEXT | ✓ |  |  |  |
| `billed_amount` | NUMERIC |  |  |  |  |
| `expected_amount` | NUMERIC |  |  |  |  |
| `billing_period` | TEXT |  |  |  |  |
| `address_city` | TEXT |  |  |  | PII snapshot, hidden from providers (A-11) |
| `address_district` | TEXT |  |  |  |  |
| `report_no` | TEXT | ✓ |  |  |  |
| `report_opened_on` | TEXT |  |  |  | official date from the provider |
| `report_opened_on_claimed` | TEXT |  |  |  | temporary, only when verification is pending (A-27) |
| `report_status` | TEXT |  |  |  |  |
| `report_verification` | TEXT | ✓ |  | `verified_api`, `pending`, `verified_manual` |  |
| `complexity` | TEXT |  |  | `simple`, `medium`, `complex` | A-21 |
| `sensitive` | INTEGER | ✓ |  | افتراضي `0` | A-22 |
| `recomplaint_after_silence` | INTEGER | ✓ |  | افتراضي `0` | A-52 |
| `team_id` | INTEGER |  | → `teams` |  |  |
| `researcher_id` | INTEGER |  | → `users` |  |  |
| `delegate_id` | INTEGER |  | → `users` |  |  |
| `state` | TEXT | ✓ |  | `draft`, `submitted`, `triage`, `awaiting_completion`, `referred`, `awaiting_evaluation`, `assigned`, `in_study`, `awaiting_info`, `pending_approval`, `at_committee`, `at_delegate`, `decision_issued`, `implementation`, `closed`, `withdrawn` |  |
| `closure_reason` | TEXT |  |  | `incomplete`, `triage_rejected`, `resolved_by_referral`, `resolved_by_silence`, `decided_no_action`, `implemented`, `non_compliance_referred` |  |
| `triage_reject_reason` | TEXT |  |  | `out_of_scope`, `duplicate`, `not_reviewed_with_provider`, `incomplete_after_deadline` |  |
| `seen_by_committee` | INTEGER | ✓ |  | افتراضي `0` | A-50 routing guard |
| `completion_count` | INTEGER | ✓ |  | افتراضي `0` | loop limits (A-42) |
| `lead_return_count` | INTEGER | ✓ |  | افتراضي `0` |  |
| `committee_return_count` | INTEGER | ✓ |  | افتراضي `0` |  |
| `version` | INTEGER | ✓ |  | افتراضي `1` | optimistic locking: two actors, one complaint |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |
| `submitted_at` | TEXT |  |  |  |  |
| `closed_at` | TEXT |  |  |  |  |

### `sla_clocks`

One row per running/stopped SLA clock. Pausing (A-29) and continuation across states (study clock shared by in_study/awaiting_info) are rows here, not columns on complaints.

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `request_id` | INTEGER |  | → `requests` |  | per-request clock (A-40) |
| `clock` | TEXT | ✓ |  | `triage`, `completion`, `referral`, `evaluation`, `assignment`, `study`, `approval`, `committee`, `delegate`, `implementation`, `request` |  |
| `started_at` | TEXT | ✓ |  |  |  |
| `due_at` | TEXT | ✓ |  |  | computed with the business-day calendar |
| `paused_at` | TEXT |  |  |  |  |
| `warned_at` | TEXT |  |  |  | 80% alert sent |
| `breached_at` | TEXT |  |  |  | 100% escalation fired |
| `stopped_at` | TEXT |  |  |  |  |

### `requests`

Requests: completion (triage -> beneficiary), info (researcher -> provider / dept / beneficiary). Several can be open at once; the complaint leaves awaiting_info only when the last one closes (A-40).

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `ref_no` | TEXT | ✓ | UK |  | INF-2026-0233, CLR-2026-0091 |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `kind` | TEXT | ✓ |  | `completion`, `info` |  |
| `target` | TEXT | ✓ |  | `provider`, `dept`, `beneficiary` |  |
| `target_provider_id` | INTEGER |  | → `providers` |  |  |
| `target_team_id` | INTEGER |  | → `teams` |  | internal department |
| `created_by` | INTEGER | ✓ | → `users` |  |  |
| `status` | TEXT | ✓ |  | `open`, `answered`, `no_response`, `cancelled` |  |
| `extended` | INTEGER | ✓ |  | افتراضي `0` | FR-INV-05: once |
| `channel` | TEXT |  |  | `portal`, `api` |  |
| `sent_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |
| `answered_at` | TEXT |  |  |  |  |

### `request_questions`

one answer per question (R-03, P-03)

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `request_id` | INTEGER | ✓ | → `requests` |  |  |
| `seq` | INTEGER | ✓ |  |  |  |
| `question` | TEXT | ✓ |  |  |  |
| `answer` | TEXT |  |  |  |  |

### `inbox_items`

Provider inbox: one row per item the provider must act on, whatever the channel (FR-INT-03, A-24).

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `provider_id` | INTEGER | ✓ | → `providers` |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `kind` | TEXT | ✓ |  | `referral`, `info_request`, `decision` |  |
| `request_id` | INTEGER |  | → `requests` |  |  |
| `decision_id` | INTEGER |  | → `decisions` |  |  |
| `status` | TEXT | ✓ |  | `open`, `done`, `expired` |  |
| `pulled_at` | TEXT |  |  |  | last GET /api/v1/inbox that returned it |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `referral_responses`

A-35

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `outcome` | TEXT | ✓ |  | `resolved`, `partially_resolved`, `no_fault` |  |
| `refunded_amount` | NUMERIC | ✓ |  | افتراضي `0` |  |
| `body` | TEXT | ✓ |  |  |  |
| `channel` | TEXT | ✓ |  | `portal`, `api` | FR-INT-05: same row either way |
| `responded_by` | INTEGER |  | → `users` |  | NULL when it came through the API key |
| `responded_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `evaluations`

UC-17, A-36, A-45, A-47

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `verdict` | TEXT | ✓ |  | `accepted`, `rejected`, `deemed_accepted` |  |
| `reasons` | TEXT |  |  |  | JSON list of predefined reasons (visible to provider) |
| `explanation` | TEXT |  |  |  | free text: internal only (A-47) |
| `evaluated_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `classification_suggestions`

AI classification suggestion: logged so its accuracy can be measured (SRS §7.3, A-18).

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `suggested_category_id` | INTEGER | ✓ | → `categories` |  |  |
| `suggested_team_id` | INTEGER |  | → `teams` |  |  |
| `matched_keywords` | TEXT | ✓ |  |  | JSON: the reason shown to the triage officer |
| `outcome` | TEXT |  |  | `accepted`, `modified` |  |
| `decided_by` | INTEGER |  | → `users` |  | always a human |
| `decided_at` | TEXT |  |  |  |  |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

## 4. الدراسة والقرار والتنفيذ

### `results`

FR-COM-01

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `author_id` | INTEGER | ✓ | → `users` |  |  |
| `summary` | TEXT | ✓ |  |  |  |
| `facts` | TEXT | ✓ |  |  |  |
| `analysis` | TEXT | ✓ |  |  |  |
| `recommendation` | TEXT | ✓ |  |  |  |
| `proposed_type` | TEXT | ✓ |  | `accept_action`, `accept_compensation`, `settlement`, `reject` |  |
| `violation_referral` | INTEGER | ✓ |  | افتراضي `0` |  |
| `status` | TEXT | ✓ |  | `draft`, `submitted`, `approved`, `returned` |  |
| `reviewed_by` | INTEGER |  | → `users` |  |  |
| `review_notes` | TEXT |  |  |  |  |
| `submitted_at` | TEXT |  |  |  |  |
| `reviewed_at` | TEXT |  |  |  |  |

### `committee_divisions`

A-53

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `name` | TEXT | ✓ | UK |  |  |
| `weekdays` | TEXT | ✓ |  |  | JSON, e.g. ["sun","tue"] |

### `committee_sessions`

FR-COM-03

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `division_id` | INTEGER | ✓ | → `committee_divisions` |  |  |
| `held_on` | TEXT | ✓ |  |  |  |
| `status` | TEXT | ✓ |  | `scheduled`, `locked`, `held` |  |

### `agenda_items`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `session_id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | PK |  |  |
| `seq` | INTEGER | ✓ |  |  |  |

### `decisions`

Decisions are final and immutable (FR-DOC-03, C-02): see trigger below.

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `decision_type` | TEXT | ✓ |  | `accept_action`, `accept_compensation`, `settlement`, `reject` |  |
| `body` | TEXT | ✓ |  |  |  |
| `issued_via` | TEXT | ✓ |  | `committee`, `delegate` | A-50 |
| `issued_by` | INTEGER | ✓ | → `users` |  |  |
| `session_id` | INTEGER |  | → `committee_sessions` |  |  |
| `implementation_workdays` | INTEGER |  |  |  |  |
| `implementation_due` | TEXT |  |  |  |  |
| `violation_referral` | INTEGER | ✓ |  | افتراضي `0` |  |
| `sampled_for_review` | INTEGER | ✓ |  | افتراضي `0` | 10% committee sample of delegated decisions (FR-COM-08) |
| `issued_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `decision_actions`

A-34: one evidence trail per required action

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `decision_id` | INTEGER | ✓ | → `decisions` |  |  |
| `seq` | INTEGER | ✓ |  |  |  |
| `description` | TEXT | ✓ |  |  |  |
| `status` | TEXT | ✓ |  | `pending`, `submitted`, `accepted`, `rejected` |  |
| `reject_count` | INTEGER | ✓ |  | افتراضي `0` | 2 rejections -> non-compliance (FR-FUP-05) |

### `evidence`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `decision_action_id` | INTEGER | ✓ | → `decision_actions` |  |  |
| `attachment_id` | INTEGER | ✓ | → `attachments` |  |  |
| `note` | TEXT |  |  |  |  |
| `verdict` | TEXT |  |  | `accepted`, `rejected` |  |
| `verdict_reason` | TEXT |  |  |  |  |
| `verified_by` | INTEGER |  | → `users` |  |  |
| `uploaded_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `escalations`

A-48, UC-19, E-01

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `clock_id` | INTEGER | ✓ | → `sla_clocks` |  |  |
| `level` | TEXT | ✓ |  | `warn`, `lead`, `manager`, `exec` | A-58: lead, then manager |
| `recipient_id` | INTEGER |  | → `users` |  |  |
| `ai_suggestion` | TEXT |  |  |  | JSON: summary, proposed alternative + reason, draft message |
| `outcome` | TEXT |  |  | `approved`, `modified`, `dismissed`, `resolved_by_owner` | the owner acted first |
| `decided_by` | INTEGER |  | → `users` |  | the machine never applies it (A-48) |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |
| `decided_at` | TEXT |  |  |  |  |

### `surveys`

A-17, FR-FUP-04

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `complaint_id` | INTEGER | ✓ | PK |  |  |
| `rating` | INTEGER | ✓ |  | `BETWEEN 1 AND 5` |  |
| `needed_to_call` | INTEGER | ✓ |  |  |  |
| `comment` | TEXT |  |  |  |  |
| `answered_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

## 5. المستندات والسجل والأحداث والتكامل

### `attachments`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `uploaded_by` | INTEGER |  | → `users` |  |  |
| `source` | TEXT | ✓ |  | `beneficiary`, `provider`, `staff`, `dept`, `committee` |  |
| `original_name` | TEXT | ✓ |  |  |  |
| `stored_name` | TEXT | ✓ | UK |  | random name on disk (NFR-06) |
| `mime_type` | TEXT | ✓ |  | `application/pdf`, `image/jpeg`, `image/png`, `text/csv` |  |
| `size_bytes` | INTEGER | ✓ |  | `<= 5242880` | A-12: 5MB |
| `sha256` | TEXT | ✓ |  |  |  |
| `visibility` | TEXT | ✓ |  | `internal`, `beneficiary`, `provider`, `all` |  |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `messages`

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER | ✓ | → `complaints` |  |  |
| `author_id` | INTEGER |  | → `users` |  |  |
| `kind` | TEXT | ✓ |  | `message`, `internal_note`, `system` |  |
| `visibility` | TEXT | ✓ |  | `internal`, `beneficiary`, `provider`, `all` |  |
| `body` | TEXT | ✓ |  |  |  |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `audit_log`

Append-only audit trail (FR-DOC-01/03, NFR-10, NFR-14). Each row stores the hash of the previous row, so a silent edit by someone with database access is detectable.

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER |  | → `complaints` |  |  |
| `actor_user_id` | INTEGER |  | → `users` |  |  |
| `actor_role` | TEXT | ✓ |  |  | includes 'system' and 'ai' |
| `action` | TEXT | ✓ |  |  |  |
| `transition_id` | TEXT |  |  |  | T01..T28 from the model |
| `from_state` | TEXT |  |  |  |  |
| `to_state` | TEXT |  |  |  |  |
| `details` | TEXT |  |  |  | JSON |
| `prev_hash` | TEXT |  |  |  |  |
| `row_hash` | TEXT | ✓ |  |  |  |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `domain_events`

Transactional outbox: the state machine writes the domain event in the same transaction as the state change; consumers (notifications, provider adapters, analytics) read it afterwards.

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `complaint_id` | INTEGER |  | → `complaints` |  |  |
| `name` | TEXT | ✓ |  | `ComplaintSubmitted`, `TriageStarted`, `CompletionRequested`, `CompletionProvided`, `ComplaintClosed`, `ComplaintReferred`, `ComplaintAssigned`, `ComplaintWithdrawn`, `ProviderResponded`, `ProviderNoResponse`, `ResolutionAccepted`, `ResolutionRejected`, `ResolutionDeemedAccepted`, `ResearcherAssigned`, `InfoRequested`, `InfoReceived`, `InfoNoResponse`, `ResultSubmitted`, `ResultApproved`, `ResultReturned`, `ReferredToCommittee`, `FurtherStudyRequested`, `DecisionIssued`, `ImplementationStarted`, `ViolationReferred`, `SlaWarned`, `SlaBreached`, `EscalationRaised` |  |
| `payload` | TEXT | ✓ |  |  | JSON |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `event_deliveries`

one row per consumer, so each retries alone

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `event_id` | INTEGER | ✓ | PK |  |  |
| `consumer` | TEXT | ✓ | PK | `notifications`, `provider_adapter`, `analytics` |  |
| `status` | TEXT | ✓ |  | `pending`, `done`, `failed` |  |
| `attempts` | INTEGER | ✓ |  | افتراضي `0` |  |
| `last_error` | TEXT |  |  |  |  |
| `processed_at` | TEXT |  |  |  |  |

### `notifications`

FR-NTF-04, A-10 (SMS/email simulated)

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `user_id` | INTEGER | ✓ | → `users` |  |  |
| `complaint_id` | INTEGER |  | → `complaints` |  |  |
| `event_id` | INTEGER |  | → `domain_events` |  |  |
| `template` | TEXT | ✓ |  |  |  |
| `channel` | TEXT | ✓ |  | `in_app`, `sms`, `email` |  |
| `body` | TEXT | ✓ |  |  |  |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |
| `read_at` | TEXT |  |  |  |  |

### `integration_log`

FR-INT-07

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `id` | INTEGER | ✓ | PK |  |  |
| `provider_id` | INTEGER | ✓ | → `providers` |  |  |
| `direction` | TEXT | ✓ |  | `outbound`, `inbound` |  |
| `operation` | TEXT | ✓ |  |  | verify_report, GET /inbox, POST response ... |
| `complaint_id` | INTEGER |  | → `complaints` |  |  |
| `status` | TEXT | ✓ |  | `ok`, `not_found`, `error`, `timeout`, `rejected` |  |
| `http_status` | INTEGER |  |  |  |  |
| `latency_ms` | INTEGER |  |  |  |  |
| `attempt` | INTEGER | ✓ |  | افتراضي `1` | A-25: up to 3 |
| `created_at` | TEXT | ✓ |  | افتراضي `CURRENT_TIMESTAMP` |  |

### `mock_provider_tickets`

Simulated provider system (A-26): the "other side" of report verification, for demos and tests.

| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |
|---|---|---|---|---|---|
| `provider_id` | INTEGER | ✓ | PK |  |  |
| `report_no` | TEXT | ✓ | PK |  |  |
| `service_number` | TEXT | ✓ |  |  |  |
| `opened_on` | TEXT | ✓ |  |  |  |
| `status` | TEXT | ✓ |  |  |  |
