# CLAUDE.md: نظام إدارة شكاوى المستفيدين (تكليف CST)

## السياق (اقرأ هذا بدل ملفات PDF)
- نص التكليف وملخص الجلسات الثلاث: `docs/context/assignment-and-sessions.md`. **لا تطلب ملفات PDF ولا تعيد قراءتها.**
- المتطلبات المعتمدة: `docs/01-SRS.md`. الفجوات والافتراضات في القسم 4، ومسار الحالات في القسم 3.
- حالة كل مرحلة: جدول `README.md`. حدّثه عند إنهاء أي مخرج.

## طريقة العمل
- **مرحلة مرحلة:** أنجز المرحلة، ثم توقف لمراجعة الطالب قبل التالية.
- الطالب سيُناقَش في القرارات، فاذكر **سبب** كل قرار تصميمي في الوثيقة نفسها.
- أي تغيير في المتطلبات يُحدَّث في SRS أولاً، ثم في الكود والاختبارات (اتساق الوثائق مع النظام شرط في التكليف).
- التواصل مع الطالب بالعربي (لهجة خليجية مقبولة)، مختصراً ومباشراً.

## اللغة
- الوثائق والواجهة: **عربي، والمصطلحات التقنية بالإنجليزي** (Use Case, ERD, SLA...).
- الكود والتعليقات وأسماء المتغيرات ورسائل الـ commit: **إنجليزي**.
- الواجهة RTL (`<html lang="ar" dir="rtl">`) مع Bootstrap 5 RTL.

## التقنيات
Python 3 + Flask + Flask-SQLAlchemy + Flask-Login + Flask-WTF + SQLite، والواجهة Jinja2 + Bootstrap 5 RTL + Chart.js، والاختبارات pytest.
- البيئة الافتراضية: `.venv` (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`).
- الخدمات الخارجية (نفاذ، SMS، البريد) **محاكاة**: تُسجَّل في جدول ولا تُرسل.

## قواعد تصميم ثابتة
- منطق انتقالات حالة الشكوى في وحدة واحدة (state machine) يمر بها **كل** تغيير حالة، ويُكتب في سجل الإجراءات (audit) داخل نفس المعاملة.
- التحقق من الصلاحية في الخادم دائماً، ولا وصول لشكوى إلا لأطرافها.
- مقدم الخدمة لا يرى رقم هوية المستفيد ولا عنوانه (A-11).
- التكامل هجين: API وبوابة يكتبان في نفس صندوق الإحالات بنفس المنطق. نظام مقدم الخدمة محاكاة (A-23..26).
- كل تغيير حالة يولّد حدثاً (domain event) تستمع له الإشعارات والتكامل والتحليل.
- اقتراح التصنيف الآلي لا يُطبَّق بدون موافقة الموظف (A-18)، واقتراح البديل للشكوى المصعّدة لا يُطبَّق بدون موافقة مدير الإدارة (A-48). الآلة لا تغير حالة ولا تعيد إسناداً أبداً.

## النموذج الموحد والفحوصات (من `docs/09-system-review.md`)
- `docs/review/model.yaml` هو المصدر الوحيد للحالات والانتقالات والصلاحيات والإشعارات والشاشات. أي تغيير في المسار: SRS أولاً، ثم النموذج، ثم `python3 tools/review/graphs.py` و`.venv/bin/python -m pytest tests/review`.
- `tools/review/cmsmodel.py` (`StateMachine.fire`) هو مرجع `state_machine.py` في Flask. الفحوصات في `tests/review/` يجب أن تبقى ناجحة.
- جولة فحص جديدة تُسجَّل بـ `python3 tools/review/run_rounds.py --round N --note "..."`.

## التصميم وقاعدة البيانات (من `docs/05-design.md` و`docs/06-database.md`)
- `docs/design/schema.sql` هو مرجع قاعدة البيانات: نماذج SQLAlchemy في المرحلة الثالثة تطابقه. أي تغيير: SRS ← النموذج ← `schema.sql` ← `python3 tools/design/erd.py` ← `node tools/design/render.js` (بعد `npm install` في `tools/design`) ← `.venv/bin/python -m pytest tests/design`.
- قوائم القيم في الـ DDL (الحالات، والأدوار، والأحداث، والساعات، وأسباب الإغلاق) يجب أن تطابق `model.yaml`، والاختبارات تفشل إن اختلفت.
- هيكل Flask في `05-design.md` §2.3: النواة `app/domain/` بلا Flask، وكل تغيير حالة عبر `services/transitions.apply()` في معاملة واحدة مع السجل والمهلة والحدث (Outbox).
- مقدم الخدمة يقرأ الشكاوى عبر `v_provider_complaints` فقط. السجل والقرارات لا تُعدّل (Triggers).

## النظام (المرحلة الثالثة، `app/`)
- التشغيل: `FLASK_APP=app .venv/bin/flask init-db --force && .venv/bin/flask seed && .venv/bin/flask run`. الحسابات في README (`/demo`، وكلمة المرور `Demo@1234`).
- `app/domain/model.yaml` نسخة مطابقة لـ `docs/review/model.yaml`: عند تغيير النموذج انسخه، وإلا يفشل `tests/unit/test_state_machine.py`.
- أي تغيير حالة يمر بـ `services/transitions.apply()`، وأي إجراء داخل الحالة بـ `services/actions.perform()`. الأزرار كلها عبر `blueprints/common.run_action`.
- شاشات مقدم الخدمة والـ API تقرأ من الـ Views فقط (`provider.masked()`).
- "الآن" من `domain/clock` (يُثبَّت بـ `CMS_TODAY`)، لا من `datetime.now()`.
- الاختبارات: `.venv/bin/python -m pytest` (يعدّل `docs/review/out/a11y.json`: أرجعه بـ `git checkout` قبل الـ commit). بعد تعديل القوالب أعد تشغيل `flask run`.
- ما بعد التعديل: ابحث عن أخطاء بزحف كل الصفحات لكل دور، وراجع لقطات الشاشات بصرياً.

## قواعد الواجهة (من `docs/04-wireframes.md`)
- الـ Design Tokens في `docs/04-wireframes/assets/cms.css`. في Flask: Bootstrap 5 RTL أساساً + هذه الـ tokens (الجدول في §2.7)، ومكونات المجال (`sla`، `status`، `timeline`، `actions-panel`، `vis`) كـ Jinja macros.
- ألوان وتدرجات هوية الهيئة (`#5E1AD5` رئيسي) **بلا شعارها** ومع وسم "نموذج تدريبي" (A-31). التدرج في الشعار والشريط العلوي فقط. السماوي واللافندر للزخرفة فقط (تباين ضعيف).
- لوحة "الإجراءات المتاحة" تُبنى من الـ state machine، والمقفل يظهر مع سببه. ألوان الحالة دائماً مع أيقونة ونص.
- أسماء مقدمي الخدمات خيالية (مدى، أفق، شبكة الوادي، نجم سات، سحابة الشرق). القصة المرجعية: شكوى أحمد `CMP-2026-00417`.
- النموذج الأولي يُبنى بـ `python3 docs/04-wireframes/_src/build.py` ثم `node docs/04-wireframes/_src/screenshots.js` ثم `python3 docs/04-wireframes/_src/optimize_screenshots.py`.

## هيكل الوثائق
`docs/00-tech-decision.md` · `01-SRS.md` · `02-use-cases.md` · `03-ecosystem-vision.md` (الصورة الكبرى، والتكامل، والتوسع، والقسم 8 يفصل المبني عن الرؤية) · `context/benchmark.md` (المقارنة المعيارية) · `context/volume-baseline.md` (خط أساس الحجم من أرقام السوق السعودي) · `04-wireframes.md` + `04-wireframes/` (النموذج الأولي) · `09-system-review.md` + `review/` (النموذج الموحد `model.yaml` والمخططات المولّدة وسجل جولات الفحص) · `05-design.md` (الهيكلية والصلاحيات) · `06-database.md` + `design/` (الـ DDL والـ ERD وقاموس البيانات والرسومات) · `07-testing.md` + `testing/` (مولّدة: `tools/testing/report.py`، وزرع الأخطاء `tools/testing/mutate.py`) · `08-user-manual.md` + PDF (اللقطات والمتصفح: `tools/manual/run.sh`، والـ PDF: `node tools/manual/pdf.js`) · `context/execution-plan.md` (خطة ما بعد المراجعة الخارجية). الكود: `app/` (هيكله في `05-design.md` §2.3، وقرارات التنفيذ في §10)
