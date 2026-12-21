# تصميم قاعدة البيانات (Database Design & ERD)

> **المرحلة الثانية.** المرجع التنفيذي هو [`docs/design/schema.sql`](design/schema.sql): DDL يُحمَّل فعلياً في SQLite ويُختبر. **الرسومات وقاموس البيانات مولّدة منه** (`python3 tools/design/erd.py` ثم `node tools/design/render.js`)، فلا يمكن أن تختلف عنه.
> - **قاموس البيانات الكامل** (كل عمود ونوعه وقيوده): [design/data-dictionary.md](design/data-dictionary.md)
> - **الهيكلية والصلاحيات:** [05-design.md](05-design.md)

| المؤشر | القيمة |
|---|---|
| الجداول | 37 (+ 2 Views) |
| الأعمدة | 295 |
| المفاتيح الأجنبية | 67 |
| القيود والضوابط في القاعدة نفسها | قوائم القيم المسموحة (CHECK)، وفصل المهام، والسجل غير القابل للتعديل، والقرار النهائي، وحدود المرفقات، والعرض الخالي من البيانات الشخصية |
| الفحوصات | 18 اختباراً في `tests/design/` (التطابق مع النموذج + القيود + رحلة أحمد) |

---

## 1. نظرة عامة (ERD)

![ERD عام](design/erd/0-overview.svg)

[المصدر](design/erd/0-overview.mmd). الجداول مقسمة إلى خمسة مجالات، ولكل مجال ERD مفصل بالأعمدة:

| المجال | الجداول | الرسم |
|---|---|---|
| 1. الهوية والأدوار والجهات | `users` `user_roles` `beneficiary_profiles` `teams` `staff_leaves` `otp_codes` `providers` `provider_api_keys` | [1-identity.svg](design/erd/1-identity.svg) |
| 2. الإعدادات والقواعد | `categories` `category_keywords` `sla_policies` `holidays` | [2-configuration.svg](design/erd/2-configuration.svg) |
| 3. الشكوى ومسارها | `complaints` `sla_clocks` `requests` `request_questions` `inbox_items` `referral_responses` `evaluations` `classification_suggestions` | [3-complaint.svg](design/erd/3-complaint.svg) |
| 4. الدراسة والقرار والتنفيذ | `results` `committee_divisions` `committee_sessions` `agenda_items` `decisions` `decision_actions` `evidence` `escalations` `surveys` | [4-decision.svg](design/erd/4-decision.svg) |
| 5. المستندات والسجل والأحداث | `attachments` `messages` `audit_log` `domain_events` `event_deliveries` `notifications` `integration_log` `mock_provider_tickets` | [5-records.svg](design/erd/5-records.svg) |

### ERD مجال الشكوى (القلب)
![ERD الشكوى](design/erd/3-complaint.svg)

---

## 2. قرارات التصميم

| # | القرار | البديل | السبب |
|---|---|---|---|
| DB-01 | **الحالة عمود نصي بقائمة قيم (CHECK)** مطابقة لـ `model.yaml` | جدول `states` مرجعي | الحالات جزء من **الكود** (آلة الحالات)، لا بيانات يغيرها مدير النظام. اختبار `test_states_match_model` يفشل إذا اختلفت القائمة عن النموذج |
| DB-02 | **التصنيفات والمهل والعطل جداول** | قيم في الكود | يعدّلها مدير النظام بلا مبرمج (الرؤية §4: "القواعد في قاعدة البيانات") |
| DB-03 | **`sla_clocks` جدول مستقل** لا أعمدة على الشكوى | `deadline` واحد في `complaints` | الشكوى تمر بعشر ساعات مختلفة، وبعضها يتوقف مؤقتاً (A-29)، وبعضها يستمر عبر حالتين (الدراسة في `in_study` و`awaiting_info`)، ولكل طلب ساعته (A-40). عمود واحد لا يحمل هذا التاريخ ولا يسمح بقياس الالتزام بالمهل لاحقاً |
| DB-04 | **`requests` + `request_questions`** | نص واحد للطلب | أكثر من طلب مفتوح في نفس الوقت (رحلة أحمد: مدى + الترخيص). والشكوى تخرج من "بانتظار إفادة" عند إغلاق **آخر** طلب (A-40)، فيُعدّ المفتوح بفهرس جزئي. والإجابة **لكل سؤال** (P-03) |
| DB-05 | **`inbox_items`** صف لكل ما ينتظر من مقدم الخدمة | استعلام من الحالات | صندوق واحد للبوابة والـ API (FR-INT-03)، ويحفظ متى سحبه نظام الشركة (`pulled_at`) |
| DB-06 | **سجل إجراءات بسلسلة hash** (`prev_hash`، `row_hash`) + Triggers تمنع التعديل | سجل عادي | FR-DOC-03 "غير قابل للتعديل من أي مستخدم". الـ Trigger يمنع التطبيق، والسلسلة تكشف تعديل من يملك الوصول المباشر للقاعدة |
| DB-07 | **Outbox:** `domain_events` + `event_deliveries` لكل مستهلك | قائمة انتظار خارجية | لا خادم إضافي في العرض. ويُكتب الحدث في نفس معاملة تغيير الحالة، فلا حدث ضائع ولا حدث بلا تغيير (05-design §3.1) |
| DB-08 | **القرار والإجراءات منفصلة** (`decisions` ← `decision_actions` ← `evidence`) | نص قرار + ملف دليل | A-34: لكل إجراء دليله وتحققه، وعدّاد الرفض لكل إجراء (FR-FUP-05: رفض الدليل مرتين = عدم التزام) |
| DB-09 | **Views لكل جمهور** (`v_provider_complaints`، `v_provider_attachments`) | تصفية في الكود | A-11/A-47 في أعمق طبقة (§5) |
| DB-10 | **تعدد الأدوار** بجدول `user_roles` | عمود `role` واحد | رئيس فريق الفرز يفرز أيضاً (A-43)، والأمين قد يكون عضواً مفوّضاً. الأدوار = أدوار النموذج عدا `system` و`ai` و`public` (ليست حسابات) |
| DB-11 | **لا حذف** للمستخدمين ولا للسجل ولا للقرارات: `is_active` وTriggers | حذف فعلي | سلامة السجل: كل صف في `audit_log` يشير لمستخدم موجود (NFR-14) |
| DB-12 | **JSON في أعمدة محدودة** (`reasons`، `matched_keywords`، `ai_suggestion`، `details`، `payload`، `sectors`) | جداول فرعية | قيم تُقرأ مع صفها ولا يُبحث داخلها في العمليات. ما يُبحث فيه أو يُقاس صار أعمدة (مثل `outcome`، `verdict`) |
| DB-13 | **لقطة العنوان في الشكوى** (`address_city/district`) | الربط بملف المستفيد | العنوان وقت الشكوى هو المهم للتحليل الجغرافي، ولو غيّر المستفيد عنوانه لاحقاً لا تتغير شكوى قديمة. وهو تكرار مقصود (Denormalization) |
| DB-14 | **عدّادات الحلقات على الشكوى** (`completion_count`، `lead_return_count`، `committee_return_count`) | عدّها من السجل كل مرة | الشرط يُقيّم عند كل انتقال (A-42)، والعدّ من السجل استعلام إضافي في كل معاملة |
| DB-15 | **`version`** للقفل المتفائل | قفل الصف | يعمل في SQLite وPostgreSQL (05-design D-12) |
| DB-16 | **التواريخ نص ISO-8601** في SQLite، و`timestamptz` في PostgreSQL | — | SQLite بلا نوع تاريخ أصلي، وSQLAlchemy يحوّل تلقائياً. **المهل تُخزن تواريخ محسوبة** (`due_at`)، فلا حساب أيام عمل داخل SQL |

### التطبيع (Normalization)
المخطط في **الشكل الطبيعي الثالث (3NF)**: كل جدول يصف كياناً واحداً، والأعمدة غير المفتاحية تعتمد على المفتاح فقط. فيه ثلاثة استثناءات مقصودة وموثقة:
1. **`complaints.sector`:** القطاع يُشتق من مقدم الخدمة، لكنه **ما اختاره المستفيد**، ويلزم لرفض شكاوى خارج الاختصاص قبل اختيار المقدم.
2. **لقطة العنوان (DB-13).**
3. **العدّادات (DB-14).**

---

## 3. مسار البيانات لشكوى أحمد (مثال تطبيقي)

| الخطوة | الجداول المتأثرة |
|---|---|
| المسودة والتحقق (B-09a) | `complaints` (state=draft) · `integration_log` (verify ok) · `mock_provider_tickets` (قراءة) |
| الإرسال T01 | `complaints` (ref_no، submitted) · `sla_clocks` (triage) · `audit_log` · `domain_events` · `event_deliveries`×3 · `notifications` (رقم مرجعي SMS) · `attachments` (صورة رسالة الشركة) |
| الاقتراح الآلي | `classification_suggestions` (خدمات مفعّلة دون طلب، 4 كلمات) |
| طلب الاستكمال T03 ← T04 | `requests` (kind=completion) · `sla_clocks` (completion؛ triage paused) · `attachments` (الفاتورة) |
| الإحالة T07 | `complaints` (complexity=medium) · `classification_suggestions.outcome=accepted` · `inbox_items` (referral) |
| رد مدى T10 | `referral_responses` (no_fault، channel=api) · `inbox_items.status=done` |
| الرفض T13 | `evaluations` (rejected، reasons + explanation داخلي) |
| الدراسة T15..T17b | `complaints.researcher_id` · `requests`×2 + `request_questions`×4 · `sla_clocks` (study + request×2) · `messages` (ملاحظة داخلية) · `attachments` (3 من مدى، 1 من الترخيص: internal) |
| النتيجة والاعتماد T18، T19 | `results` (author=سارة، reviewed_by=خالد) |
| اللجنة T22 | `committee_sessions` · `agenda_items` · `decisions` (accept_compensation، violation_referral) · `decision_actions`×2 |
| التنفيذ T23 ← T25 | `inbox_items` (decision) · `evidence`×2 · `complaints` (closed، implemented) · `surveys` |

**الناتج:** 17 صفاً في `audit_log` و17 حدثاً. هذا بالضبط ما يتحقق منه `test_journey_persists_with_audit_and_events`.

---

## 4. الفهارس وأنماط الاستعلام

كل فهرس موجود لأن شاشة أو عملية تحتاجه:

| الفهرس | الاستعلام | الشاشة أو العملية |
|---|---|---|
| `ix_complaints_beneficiary (beneficiary_id, state)` | الشكاوى المقدمة | B-06 |
| `ix_complaints_researcher (researcher_id, state)` | قائمة عمل الباحث | R-01 |
| `ix_complaints_team (team_id, state)` | بانتظار الإسناد، العبء | L-01 |
| `ix_complaints_provider (provider_id, state)` | التزام المقدم | P-01، M-01 |
| `ix_complaints_duplicate_check` | شكوى مفتوحة مشابهة | FR-CMP-09 |
| `ix_complaints_analytics (provider_id, category_id, submitted_at)` | النمط المتكرر | M-01، FR-RPT-02 |
| `ix_sla_running (due_at) WHERE stopped_at IS NULL` | **الاستعلام الوحيد للمؤقت** كل 15 دقيقة | `flask sla tick` |
| `ix_requests_open (complaint_id) WHERE status='open'` | هل هذا آخر طلب مفتوح؟ (A-40) | الشرط `last_open_request` |
| `ix_inbox_provider_open` | `GET /api/v1/inbox` | P-01، API |
| `ix_deliveries_pending (consumer) WHERE status='pending'` | موزّع الأحداث | `flask outbox run` |
| `ix_notifications_unread (user_id) WHERE read_at IS NULL` | عدّاد الجرس | كل الصفحات |
| `ix_audit_complaint (complaint_id, id)` | المسار الزمني | B-15، R-02 |

**الفهارس الجزئية** (`WHERE ...`) تبقى صغيرة لأنها تحمل المفتوح فقط، والمغلق يتراكم سنوياً. وكل الفهارس مدعومة في SQLite 3.8+ وPostgreSQL بنفس الصياغة.

### التقدير الحجمي (من خط الأساس A-49)
| | سنوياً | 5 سنوات |
|---|---|---|
| الشكاوى (≈150 × 250 يوم عمل) | ≈ 37 ألف | ≈ 190 ألف |
| `audit_log` و`domain_events` (≈ 15 لكل شكوى) | ≈ 560 ألف لكل منهما | ≈ 2.8 مليون |
| `notifications` (≈ 12 لكل شكوى × قناتين) | ≈ 900 ألف | ≈ 4.5 مليون |
| المرفقات (≈ 3 × 0.5MB) | ≈ 55GB | ≈ 280GB |

**الاستنتاج:**
- **SQLite** يكفي للعرض والاختبار (NFR-07: 10,000 شكوى).
- **الإنتاج** يحتاج PostgreSQL، وتخزين كائنات للمرفقات، وتقسيم `audit_log` و`notifications` حسب السنة (Partitioning).

الأرقام تقديرية بنفس حدود خط الأساس ([volume-baseline](context/volume-baseline.md) §2).

---

## 5. البيانات الشخصية والظهور (PDPL، A-11، A-38، A-47)

| تصنيف البيانات | الأعمدة | من يراها |
|---|---|---|
| **هوية** (حساسة) | `beneficiary_profiles.id_number`، `users.full_name/email/mobile` | المستفيد نفسه، وموظفو الهيئة المعنيون بشكواه |
| **عنوان** | `complaints.address_*` | كما سبق، **لا مقدم الخدمة** |
| **نص حر داخلي** | `evaluations.explanation`، `messages` (internal_note) | موظفو الهيئة فقط |
| **بيانات الشكوى المشتركة** | الوصف، ورقم الخدمة، والبلاغ، والمبالغ | الأطراف حسب `field_access` |
| **مرفقات** | حسب `attachments.visibility` | `internal` · `beneficiary` · `provider` · `all` |

**كيف يُفرض؟** على ثلاث طبقات:
1. **`v_provider_complaints`** لا يحتوي أعمدة الهوية والعنوان والتوضيح الحر أصلاً. **مختبر:** `test_provider_view_has_no_personal_data`. **ولا يعرض إلا شكوى وصلت صندوق مقدم الخدمة** (شرط `EXISTS` على `inbox_items`، أُضيف بعد المراجعة الخارجية: كان يعرض كل شكاوى مقدم الخدمة في حالات معينة ولو لم تُحل له، BUG-03). **مختبر:** `test_scope_layer_provider_only_own_inbox`.
2. **`authz/fields.py`** لبقية الأدوار من `field_access` في النموذج.
3. **التحقق من البلاغ** يرسل رقمين فقط (NFR-16).

**الاحتفاظ (A-54، أضافه هذا التصميم إلى SRS v0.10، والمرجع الحالي v0.11):**
- **سجل الإجراءات والقرارات والشكاوى المرسلة:** لا تُحذف (NFR-14).
- **رموز OTP:** تُحذف بعد انتهاء صلاحيتها بيوم.
- **المسودات:** تذكير بعد 30 يوماً بلا تعديل، وحذف بعد 90 يوماً مع إشعار قبله بأسبوع.

**لماذا A-54؟** التصميم كشف أن النموذج لا يعطي المسودة مهلة، وأن رموز OTP لا تنتهي من القاعدة. التنفيذ مهمة دورية مع المؤقت، لا انتقال في آلة الحالات، لأن المسودة لم تدخل المسار بعد.

---

## 6. القيود المختبرة (Defence in depth)

| القيد | الاختبار |
|---|---|
| الحالات والأدوار والأحداث والساعات وأسباب الإغلاق والتعقيد = النموذج | `test_*_match_model` (7) |
| السجل لا يُعدّل ولا يُحذف | `test_audit_log_is_append_only` |
| القرار نهائي (إلا علم عينة المراجعة) | `test_decision_is_final` |
| المعتمد ليس الكاتب | `test_separation_of_duties` |
| الإعادة تتطلب ملاحظات | `test_return_requires_notes` |
| الملاحظة الداخلية لا تُشارك | `test_internal_note_cannot_be_shared` |
| المرفق ≤ 5MB ومن الأنواع المسموحة | `test_attachment_limits` |
| المغلقة لها سبب، وغير المسودة لها رقم مرجعي | `test_closed_needs_reason_and_draft_has_no_ref` |
| مستخدم مقدم الخدمة مربوط بمقدم | `test_provider_user_needs_provider` |
| العرض لمقدم الخدمة بلا بيانات شخصية | `test_provider_view_has_no_personal_data` |
| رحلة أحمد كاملة بمعاملة واحدة لكل انتقال وسلسلة hash سليمة | `test_journey_persists_with_audit_and_events` |

---

## 7. الانتقال إلى PostgreSQL

| SQLite (العرض) | PostgreSQL (الإنتاج) | ملاحظة |
|---|---|---|
| `INTEGER PRIMARY KEY` | `BIGINT GENERATED ALWAYS AS IDENTITY` | |
| `TEXT` للتاريخ | `timestamptz` | SQLAlchemy `DateTime(timezone=True)` |
| `TEXT` لـ JSON | `jsonb` | يمكن فهرسة `reasons` بـ GIN لاحقاً للتحليل |
| `NUMERIC` | `numeric(12,2)` | المبالغ بالريال |
| `CHECK (x IN (...))` | نفسه، أو `ENUM` | نبقيه CHECK: تغيير القائمة migration بسيط |
| Triggers بـ `RAISE(ABORT)` | دالة PL/pgSQL `RAISE EXCEPTION` | نفس المنطق |
| مراجع أمامية (`teams` ← `users`) | `ALTER TABLE ... ADD CONSTRAINT` بعد الإنشاء | Alembic يرتبها تلقائياً |
| الفهارس الجزئية | نفس الصياغة | |

**المسار:** نماذج SQLAlchemy (المرحلة الثالثة) تطابق هذا الـ DDL، وAlembic يولّد الـ migrations، والانتقال = تغيير `DATABASE_URL`.
