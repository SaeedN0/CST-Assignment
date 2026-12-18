# سجل جولات حلقة الفحص (مولّد آلياً)

> يولّده `tools/review/run_rounds.py`. كل جولة: لقطة من النموذج `model-rN.yaml` ونتيجة كل فحص `round-N.json`.

| الجولة | ما تغيّر | الفحوصات | ناجحة | حرجة فاشلة | رئيسية فاشلة | ثانوية فاشلة |
|---|---|---|---|---|---|---|
| 1 | خط الأساس: SRS v0.4 كما هي | 49 | 24 | 8 | 16 | 1 |
| 2 | إصلاحات المنطق والصلاحيات والتدفق والبرمجة (A-39..A-45) | 50 | 41 | 1 | 7 | 1 |
| 3 | إصلاحات الواقعية: مهلة البسيطة 7، مهلة الطلب لا تُقلَّص، تحجيم الباحثين 14 (A-46)، وتصحيح فحص G-06 | 50 | 44 | 1 | 4 | 1 |
| 4 | إصلاحات الواجهة في النموذج الأولي (B-14, L-01, R-03, R-06, P-03, P-04, D-01, T-02, A-03) وتحديث SRS v0.5 وحالات الاستخدام، وتصحيح نطاق فحصي S-07 وU-04 | 50 | 50 | 0 | 0 | 0 |
| 5 | تشغيل axe-core 4.10.2 فعلياً: aria-pressed على روابط التصفية (B-06, R-01, R-02, T-01) استُبدل بـ aria-current | 50 | 50 | 0 | 0 | 0 |
| 6 | تحقق بعد قرارات الطالب: D-2 اعتماد البسيطة 7، وD-4 ← A-47 (أسباب الرفض المحددة فقط للشركة) مع فحص P-09 وتوسيع U-07، وتعديل P-03 وB-16 | 51 | 51 | 0 | 0 | 0 |
| 7 | تحقق بعد قرار الطالب D-1: A-48 (مدير الإدارة، والاقتراح الآلي، والشاشة E-01) وفحص جديد P-10 | 52 | 52 | 0 | 0 | 0 |
| 8 | مراجعة كاملة للمنطق والتدفق + اعتماد الحجم 150 يومياً (A-49) + التفويض من اللجنة (A-50) + A-51 وA-52، وفحوصات جديدة L-11 وP-11 وP-12 وW-08 وW-09 | 57 | 57 | 0 | 0 | 0 |
| 9 | تحقق بعد قراري الطالب D-5 (A-53 دائرتان) وD-6 (المسار الكامل للتسوية)، بعد دمج main في الفرع | 57 | 57 | 0 | 0 | 0 |
| 10 | تحقق بعد قرارات الطالب عقب المراجعة الخارجية: A-55 المفوّض لا يرفض، وA-56 سماع مقدم الخدمة قبل النتيجة، وA-57 السحب حتى رفع النتيجة، وA-58 الدرجة الثانية للتصعيد، وفحوصات جديدة L-12 وL-13 وP-13 وP-14 | 61 | 61 | 0 | 0 | 0 |

## الفحوصات الفاشلة في كل جولة

### الجولة 1: خط الأساس: SRS v0.4 كما هي

- **L-03** (critical, logical) closure reachable even if beneficiary and provider never act: `AssertionError: states that stay open forever if an external party stops responding: ['implementation'] assert not ['implementation']`
- **L-04** (critical, logical) every active state has one accountable owner: `AssertionError: missing or ambiguous owner: {'awaiting_info': ['provider', 'dept'], 'implementation': ['researcher', 'provider']} assert not {'awaiting_info': ['provider', 'dept'], 'implementation': ['researcher', 'provider']}`
- **L-09** (critical, logical) a researcher-owned state is never entered before a researcher is assigned: `AssertionError: enter a researcher-owned state with no researcher set: ['T08 (triage->assigned by triage)', 'T11 (referred->assigned by system)', 'T13 (awaiting_evaluation->assigned by beneficiary)'] assert not ['T08 (triage->assigned by triage)', 'T11 (referred->assigned by system)', 'T13 (awaiting`
- **P-02** (critical, permissions) separation of duties: nobody approves their own result: `AssertionError: T19: approval guard does not exclude the result's author: '' assert ('author' in '')`
- **S-01** (critical, realistic) every simulated complaint closes, in every edge-case scenario: `AssertionError: 24 complaints never close; stuck in {'implementation': 24} assert 24 == 0`
- **S-02** (critical, realistic) a named person is responsible for every open complaint on every day: `AssertionError: 458 complaints spent 9293 complaint-days with no concrete owner assert 9293 == 0`
- **U-07** (critical, ui) PII never appears on provider/department screens, and masking is shown: `AssertionError: detail screens without the 'masked' notice (P7): ['P-03', 'P-04', 'D-01'] assert not ['P-03', 'P-04', 'D-01']`
- **W-04** (critical, workflow) no 'lost' complaint: the new owner is notified on every hand-over: `AssertionError: hand-overs where the new owner is not told: ['T04 -> triage (owner triage)', 'T07 -> referred (owner provider)', 'T08 -> assigned (owner researcher)', 'T11 -> assigned (owner researcher)', 'T13 -> assigned (owner researcher)', 'T16: ambiguous owner of awaiting_info', 'T21 -> in_study`
- **L-06** (major, logical) every active state has a timeout exit or an escalation to a role that can act: `AssertionError: submitted: escalates to undefined role 'triage_supervisor'; triage: escalates to undefined role 'triage_supervisor'; assigned: no on_timeout; pending_approval: escalates to undefined role 'management'; at_committee: escalates to undefined role 'management'; implementation: escalation`
- **L-07** (major, logical) every loop has a limit or an escalating clock: `AssertionError: unbounded loops: ['at_committee -> in_study -> pending_approval -> at_committee', 'awaiting_completion -> triage -> awaiting_completion', 'in_study -> pending_approval -> in_study'] assert not ['at_committee -> in_study -> pending_approval -> at_committee', 'awaiting_completion -> tr`
- **L-08** (major, logical) actions that hand work back have a limit: `AssertionError: repeatable hand-back actions without a limit: ['reject_evidence'] assert not ['reject_evidence']`
- **L-10** (major, logical) every status named in the SRS exists in the model: `AssertionError: status names used in the SRS but not modelled: ['بانتظار التحقق'] assert not ['بانتظار التحقق']`
- **P-05** (major, permissions) least privilege: no role acts where it cannot see, read-only roles have no actions: `AssertionError: researcher can 'start_study' in assigned without access assert not ["researcher can 'start_study' in assigned without access"]`
- **G-04** (major, programmatic) automatic exits only from transient/system states; human states leave by action or timer: `AssertionError: a human-owned state changes without the owner acting: ['T02 (submitted)'] assert not ['T02 (submitted)']`
- **S-03** (major, realistic) every reply to a request lands on a modelled transition: `AssertionError: 120 replies arrived after the complaint had left 'awaiting_info' assert 120 == 0`
- **S-04** (major, realistic) each SLA is met in at least 85% of cases at base load: `AssertionError: SLAs breached in more than 15% of cases: {'study_complex': 0.18, 'study_medium': 0.211, 'study_simple': 0.572} assert not {'study_complex': 0.18, 'study_medium': 0.211, 'study_simple': 0.572}`
- **S-05** (major, realistic) resolution at referral is measurable, and silence is reported apart from explicit acceptance: `AssertionError: closures by evaluation timeout are indistinguishable from explicit acceptance (A-20) assert 'resolved_by_silence' in {'decided_no_action': 142, 'implemented': 305, 'incomplete': 22, 'resolved_by_referral': 405, ...}`
- **S-06** (major, realistic) researcher utilisation stays below 85% at base staffing: `AssertionError: utilisation 0.934 assert (0.934 is not None and 0.934 <= 0.85)`
- **U-04** (major, ui) every allowed human action appears enabled on at least one screen: `AssertionError: allowed but no screen offers it: [('beneficiary', 'withdraw'), ('lead', 'reassign'), ('researcher', 'extend_request'), ('researcher', 'start_study')] assert not [('beneficiary', 'withdraw'), ('lead', 'reassign'), ('researcher', 'extend_request'), ('researcher', 'start_study')]`
- **U-08** (major, ui) accessibility scan with Playwright (WCAG 2.2 AA rule subset; axe-core when installed): `AssertionError: serious accessibility violations: t-02-completion.html: label (1) <select class="select" id="tpl" style="margin-bottom:var(--s-2)"><option>نموذج جاهز: صورة الفاتورة</option></select> assert not ['t-02-completion.html: label (1) <select class="select" id="tpl" style="margin-bottom:var`
- **W-01** (major, workflow) each phase is clear to the beneficiary: stage + next step + deadline: `AssertionError: pending_approval: beneficiary sees no date; pending_approval: next step shows a date that is not defined; at_committee: beneficiary sees no date; at_committee: next step shows a date that is not defined assert not ['pending_approval: beneficiary sees no date', 'pending_approval: next`
- **W-02** (major, workflow) beneficiary is notified at every transition that matters to them: `AssertionError: silent for the beneficiary: ['T07 triage->referred', 'T08 triage->assigned', 'T11 referred->assigned'] assert not ['T07 triage->referred', 'T08 triage->assigned', 'T11 referred->assigned']`
- **W-03** (major, workflow) provider is notified whenever it has to act: `AssertionError: provider not told it has to act: ['T07', 'T23'] assert not ['T07', 'T23']`
- **W-05** (major, workflow) referral path and direct study path converge consistently: `AssertionError: paths into study notify different parties: ['T08', 'T11', 'T13'] -> [{'lead'}, set(), set()] assert set()`
- **W-06** (minor, workflow) a reminder is sent before every beneficiary deadline: `AssertionError: no reminder before the beneficiary's deadline: ['awaiting_completion'] assert not ['awaiting_completion']`

### الجولة 2: إصلاحات المنطق والصلاحيات والتدفق والبرمجة (A-39..A-45)

- **U-07** (critical, ui) PII never appears on provider/department screens, and masking is shown: `AssertionError: detail screens without the 'masked' notice (P7): ['P-03', 'P-04', 'D-01'] assert not ['P-03', 'P-04', 'D-01']`
- **G-06** (major, programmatic) the reference state machine replays Ahmed's journey (CMP-2026-00417): `cmsmodel.TransitionError: 2 transitions enabled for awaiting_info/respond_request (need exactly 1)`
- **S-04** (major, realistic) each internal SLA is met in at least 85% of cases at base load: `AssertionError: SLAs breached in more than 15% of cases: {'study_complex': 0.194, 'study_simple': 0.328} assert not {'study_complex': 0.194, 'study_simple': 0.328}`
- **S-06** (major, realistic) researcher utilisation stays below 85% at base staffing: `AssertionError: utilisation 0.937 assert (0.937 is not None and 0.937 <= 0.85)`
- **S-07** (major, realistic) external deadlines are realistic: provider misses at most 20% of referral/request deadlines: `AssertionError: external deadlines missed too often: {'request_provider': {'n': 327, 'rate': 0.382}} assert not {'request_provider': {'n': 327, 'rate': 0.382}}`
- **U-02** (major, ui) every action mapped to a screen is visible on it: `AssertionError: mapped but not found in the page: ['B-14:withdraw', 'L-01:reassign', 'R-03:extend_request (locked)', 'R-06:close_non_compliance (locked)'] assert not ['B-14:withdraw', 'L-01:reassign', 'R-03:extend_request (locked)', 'R-06:close_non_compliance (locked)']`
- **U-04** (major, ui) every allowed human action appears enabled on at least one screen: `AssertionError: allowed but no screen offers it: [('researcher', 'extend_request')] assert not [('researcher', 'extend_request')]`
- **U-08** (major, ui) accessibility scan with Playwright (WCAG 2.2 AA rule subset; axe-core when installed): `AssertionError: serious accessibility violations: t-02-completion.html: label (1) <select class="select" id="tpl" style="margin-bottom:var(--s-2)"><option>نموذج جاهز: صورة الفاتورة</option></select> assert not ['t-02-completion.html: label (1) <select class="select" id="tpl" style="margin-bottom:var`
- **U-10** (minor, ui) screen-to-requirement links match the wireframes document (§6): `AssertionError: B-14: model has ['CMP-08', 'INV-03'] not in §6 assert not ["B-14: model has ['CMP-08', 'INV-03'] not in §6"]`

### الجولة 3: إصلاحات الواقعية: مهلة البسيطة 7، مهلة الطلب لا تُقلَّص، تحجيم الباحثين 14 (A-46)، وتصحيح فحص G-06

- **U-07** (critical, ui) PII never appears on provider/department screens, and masking is shown: `AssertionError: detail screens without the 'masked' notice (P7): ['P-03', 'P-04', 'D-01'] assert not ['P-03', 'P-04', 'D-01']`
- **S-07** (major, realistic) external deadlines are realistic: provider misses at most 20% of referral/request deadlines: `AssertionError: external deadlines missed too often: {'request_beneficiary': {'n': 28, 'rate': 0.25}, 'evaluation_silence': {'n': 662, 'rate': 0.208, 'note': 'informational'}} assert not {'evaluation_silence': {'n': 662, 'note': 'informational', 'rate': 0.208}, 'request_beneficiary': {'n': 28, 'rate`
- **U-02** (major, ui) every action mapped to a screen is visible on it: `AssertionError: mapped but not found in the page: ['B-14:withdraw', 'L-01:reassign', 'R-03:extend_request (locked)', 'R-06:close_non_compliance (locked)'] assert not ['B-14:withdraw', 'L-01:reassign', 'R-03:extend_request (locked)', 'R-06:close_non_compliance (locked)']`
- **U-04** (major, ui) every allowed human action appears enabled on at least one screen: `AssertionError: allowed but no screen offers it: [('researcher', 'extend_request')] assert not [('researcher', 'extend_request')]`
- **U-08** (major, ui) accessibility scan with Playwright (WCAG 2.2 AA rule subset; axe-core when installed): `AssertionError: serious accessibility violations: t-02-completion.html: label (1) <select class="select" id="tpl" style="margin-bottom:var(--s-2)"><option>نموذج جاهز: صورة الفاتورة</option></select> assert not ['t-02-completion.html: label (1) <select class="select" id="tpl" style="margin-bottom:var`
- **U-10** (minor, ui) screen-to-requirement links match the wireframes document (§6): `AssertionError: B-14: model has ['CMP-08', 'INV-03'] not in §6 assert not ["B-14: model has ['CMP-08', 'INV-03'] not in §6"]`

### الجولة 4: إصلاحات الواجهة في النموذج الأولي (B-14, L-01, R-03, R-06, P-03, P-04, D-01, T-02, A-03) وتحديث SRS v0.5 وحالات الاستخدام، وتصحيح نطاق فحصي S-07 وU-04

كل الفحوصات ناجحة.


### الجولة 5: تشغيل axe-core 4.10.2 فعلياً: aria-pressed على روابط التصفية (B-06, R-01, R-02, T-01) استُبدل بـ aria-current

كل الفحوصات ناجحة.


### الجولة 6: تحقق بعد قرارات الطالب: D-2 اعتماد البسيطة 7، وD-4 ← A-47 (أسباب الرفض المحددة فقط للشركة) مع فحص P-09 وتوسيع U-07، وتعديل P-03 وB-16

كل الفحوصات ناجحة.


### الجولة 7: تحقق بعد قرار الطالب D-1: A-48 (مدير الإدارة، والاقتراح الآلي، والشاشة E-01) وفحص جديد P-10

كل الفحوصات ناجحة.


### الجولة 8: مراجعة كاملة للمنطق والتدفق + اعتماد الحجم 150 يومياً (A-49) + التفويض من اللجنة (A-50) + A-51 وA-52، وفحوصات جديدة L-11 وP-11 وP-12 وW-08 وW-09

كل الفحوصات ناجحة.


### الجولة 9: تحقق بعد قراري الطالب D-5 (A-53 دائرتان) وD-6 (المسار الكامل للتسوية)، بعد دمج main في الفرع

كل الفحوصات ناجحة.


### الجولة 10: تحقق بعد قرارات الطالب عقب المراجعة الخارجية: A-55 المفوّض لا يرفض، وA-56 سماع مقدم الخدمة قبل النتيجة، وA-57 السحب حتى رفع النتيجة، وA-58 الدرجة الثانية للتصعيد، وفحوصات جديدة L-12 وL-13 وP-13 وP-14

كل الفحوصات ناجحة.

