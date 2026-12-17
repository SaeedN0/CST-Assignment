# نظام إدارة شكاوى المستفيدين (CMS)

مشروع تدريبي: تحليل وتصميم وتطوير نظام إلكتروني لإدارة شكاوى المستفيدين ضد مقدمي خدمات الاتصالات والفضاء والتقنية.

## حالة المراحل
| # | المرحلة | المخرجات | الحالة |
|---|---|---|---|
| 1 | التحليل والمتطلبات | [قرار التقنيات](docs/00-tech-decision.md) · [SRS v0.10](docs/01-SRS.md) · [حالات الاستخدام](docs/02-use-cases.md) · [الرؤية المنظومية](docs/03-ecosystem-vision.md) ([صفحة المقترح التفاعلية](docs/ecosystem-vision.html)) · [المقارنة المعيارية](docs/context/benchmark.md) | 🟡 للمراجعة |
| 1 | تصميم الواجهات | [وثيقة التصميم والتبرير](docs/04-wireframes.md) · [النموذج الأولي (48 شاشة)](docs/04-wireframes/index.html) · [اللقطات](docs/04-wireframes/screenshots/) | 🟡 للمراجعة |
| 1 | مراجعة النظام بالنموذج الموحد | [وثيقة المراجعة](docs/09-system-review.md) · [النموذج الموحد](docs/review/model.yaml) · [المخططات المولّدة](docs/review/graphs/graphs.md) · [سجل جولات الفحص](docs/review/rounds/log.md) · [دليل الحالات](docs/review/graphs/7-state-catalogue.md) · [خط أساس الحجم](docs/context/volume-baseline.md) · الفحوصات `tests/review/` | 🟡 للمراجعة (قرارات D-1..D-6 والحجم محسومة) |
| 2 | تصميم النظام | [وثيقة التصميم (الهيكلية · DFD · العمليات · الصلاحيات)](docs/05-design.md) · [قاعدة البيانات وERD](docs/06-database.md) · [قاموس البيانات](docs/design/data-dictionary.md) · [DDL](docs/design/schema.sql) | 🟡 للمراجعة |
| 3 | التطوير | النظام العملي (Flask) | ⏳ |
| 4 | الاختبار | Test Scenarios · Test Cases · Test Results | ⏳ |
| 5 | دليل المستخدم | User Manual مع صور | ⏳ |

## التقنيات
Python · Flask · SQLAlchemy · SQLite · Bootstrap 5 RTL · pytest. السبب في [docs/00-tech-decision.md](docs/00-tech-decision.md).
