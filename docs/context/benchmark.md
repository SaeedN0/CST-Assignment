# المقارنة المعيارية (Benchmarking): أنظمة شكاوى الاتصالات وأفضل الممارسات

> الغرض: بناء مسار الشكوى على ممارسات مجربة، ثم تكييفه لاحتياج الهيئة بدل اختراعه من الصفر.
> آخر تحديث: 2026-12-13. المصادر في آخر الوثيقة.

## 1. معايير المقارنة
| # | المعيار | لماذا يهم |
|---|---|---|
| C1 | شرط المراجعة المسبقة لمقدم الخدمة | يحدد حجم الشكاوى وعدالة المسار |
| C2 | مرحلة "إحالة" قبل الدراسة | هل تُحل شكاوى كثيرة دون باحث؟ (كفاءة) |
| C3 | مهلة رد مقدم الخدمة | قابلية القياس والإلزام |
| C4 | تصنيف التعقيد ومهل متدرجة | واقعية الـ SLA |
| C5 | حق المستفيد في الرد أو الاعتراض | العدالة والشفافية |
| C6 | قرار ملزم من الجهة | قوة المسار |
| C7 | تحليل البيانات والمشكلات المتكررة | التحول الرقمي (الأثر وليس الإغلاق فقط) |
| C8 | الإقرار بالاستلام وإبقاء المستفيد على اطلاع | تجربة المستفيد |

## 2. الأنظمة المقارنة
| المعيار | **CST (السعودية)** | **TIO (أستراليا)** | **FCC (أمريكا)** | **Ofcom (بريطانيا)** | **TDRA (الإمارات)** | **ISO 10002:2018** |
|---|---|---|---|---|---|---|
| C1 مراجعة المشغّل أولاً | ✅ ويُصعّد إن لم تُحل خلال 5 أيام | ✅ إلزامي | — | ✅ إلزامي | ✅ رقم مرجعي من المشغّل | — |
| C2 إحالة قبل الدراسة | ✅ "قيد المراجعة لدى مقدم الخدمة" | ✅ Referral أولى المراحل الأربع | ✅ تُحال للمشغّل كخطوة أساسية | (عبر ADR) | ✅ | التقييم الأولي |
| C3 مهلة رد المشغّل | غير منشورة بوضوح | — | **30 يوماً** ويُنسخ الرد للمستفيد | — | 3 أيام بعد تدخل الجهة (مصدر ثانوي) | المبدأ: Timeliness |
| C4 مهل حسب التعقيد | — | — | — | — | **5 / 10 / 15 يوم عمل** | — |
| C5 رد المستفيد / اعتراضه | ✅ اعتراض خلال **5 أيام** وإلا تُغلق | ✅ | ✅ Rebuttal، وشكوى رسمية خلال 6 أشهر | ✅ عبر ADR | — | التواصل بالقرار |
| C6 قرار ملزم | ✅ (للهيئة الإلزام والتغريم) | ✅ Determination | ❌ لا تحقق ولا تقرر في الشكوى الفردية | ✅ عبر ADR | ✅ | — |
| C7 تحليل البيانات | — | تقارير دورية | — | مراجعات دورية | — | ✅ البند 8: تحليل وتقييم رضا ومراجعة إدارية |
| C8 الإقرار والتتبع | ✅ تتبع الشكوى | ✅ | ✅ | ✅ | ✅ | ✅ البند 7: استلام، وتتبع، وإقرار |

**مراحل ISO 10002 (البند 7):** الاستلام ← التتبع ← الإقرار بالاستلام ← التقييم الأولي ← الدراسة ← الرد ← إبلاغ القرار ← الإغلاق. ثم (البند 8): تحليل البيانات ← تقييم الرضا ← المراقبة ← المراجعة.

**مراحل TIO:** إحالة (Referral) ← توفيق (Conciliation) ← تحقيق (Investigation) ← قرار ملزم (Determination).

## 3. الاستنتاجات
1. **كل الجهات التنظيمية تشترط مراجعة المشغّل أولاً.** هذا يؤكد الافتراض A-02.
2. **أهم فجوة في مسارنا الحالي: مرحلة "الإحالة".** الهيئة نفسها (CST) و TIO و FCC تحيل الشكوى للمشغّل **قبل** الدراسة، ونسبة كبيرة تُحل في هذه المرحلة بدون باحث. مسارنا الحالي يرسل كل شكوى للدراسة الكاملة، وهذا مكلف.
3. **حق المستفيد في رفض رد المشغّل** (5 أيام في CST) هو الذي يحدد هل تُغلق الشكوى أو تُصعّد.
4. **المهل المتدرجة حسب التعقيد** (TDRA) أواقع من مهلة واحدة لكل الشكاوى.
5. **الإغلاق ليس النهاية.** ISO 10002 تجعل تحليل البيانات ومراجعة المشكلات المتكررة جزءاً من النظام، وهذا هو "المستوى الثالث: تحول رقمي" في الجلسة الثانية.
6. **قرار اللجنة ميزة عندنا.** FCC لا تقرر في الشكاوى الفردية، أما مسارنا (كـ TIO) فينتهي بقرار ملزم ومتابعة تنفيذ.

## 4. المسار المطوّر (✅ معتمد في SRS v0.2)

```mermaid
flowchart TD
    A["١. التقديم<br/>مع رقم بلاغ المشغّل"] --> B["٢. إقرار فوري بالاستلام<br/>رقم مرجعي"]
    B --> C{"٣. الفرز<br/>مؤهلة؟ مكتملة؟"}
    C -- ناقصة --> C1["طلب استكمال<br/>5 أيام"] --> C
    C -- غير مؤهلة --> X["إغلاق مسبّب<br/>وتوجيه للجهة الصحيحة"]
    C -- مؤهلة --> D["تصنيف التعقيد<br/>بسيطة / متوسطة / معقدة"]
    D -- بسيطة أو متوسطة --> E["٤. الإحالة لمقدم الخدمة<br/>مهلة رد محددة"]
    D -- معقدة أو حساسة --> G
    E --> F{"المستفيد يقيّم الرد<br/>خلال 5 أيام"}
    F -- قبول أو لا رد --> Z["إغلاق: حُلّت بالإحالة"]
    F -- رفض --> G["٥. الدراسة<br/>باحث + إفادات + إيضاحات داخلية"]
    E -- لا رد في المهلة --> G
    G --> H["٦. النتيجة والتوصية<br/>اعتماد رئيس الفريق"]
    H --> I["٧. قرار اللجنة"]
    I --> J["٨. إخطار جميع الأطراف"]
    J --> K["٩. متابعة التنفيذ<br/>دليل من المشغّل"]
    K --> L["١٠. الإغلاق + قياس الرضا"]
    Z --> L
    L -.-> M["١١. التحليل المنهجي<br/>المشكلات المتكررة ← إجراء تنظيمي"]
```

### الفرق عن المسار في SRS v0.1
| التغيير | المصدر | الأثر |
|---|---|---|
| إضافة **مرحلة الإحالة** قبل الدراسة | CST، TIO، FCC | أغلب الشكاوى تُحل بدون باحث، والباحث يتفرغ للمعقدة |
| **حق المستفيد في قبول رد المشغّل أو رفضه** خلال 5 أيام | CST | المستفيد يقرر هل حُلّت فعلاً |
| **تصنيف التعقيد** بمهل 5 / 10 / 15 يوم عمل | TDRA | SLA واقعية |
| **إقرار فوري بالاستلام** | ISO 10002 | ثقة المستفيد |
| **عدم رد المشغّل في المهلة** يرفعها مباشرة للدراسة ويُحتسب في مؤشره | FCC، CST | ضغط على الالتزام |
| **التحليل المنهجي** بعد الإغلاق | ISO 10002 البند 8 | التحول من "إغلاق شكاوى" إلى "تحسين القطاع" |

## 6. التصعيد الداخلي وتوزيع صلاحية القرار (D-1، D-3)
الدراسة المقارنة الكاملة في **[escalation-benchmark.md](escalation-benchmark.md)**: الجهات التنظيمية وأمناء المظالم، وشركات الاتصالات، وأنظمة إدارة الحالات، وتطبيقها على قراري التصعيد وحمل اللجنة. **ما اعتُمد منها:**
- **D-1 ← A-48:** نمط "المدير المباشر": تصعيد حالات رئيس الفريق وأمين اللجنة لـ**مدير الإدارة** مع اقتراح آلي يعتمده، ثم لوحة الإدارة العليا بعد يوم.
- **D-3 ← A-50:** **تفويض من اللجنة** (نمط AFCA): عضو لجنة مفوّض للبسيطة والمتوسطة، واللجنة للمعقدة والحساسة وإحالات المخالفة وما سبق أن نظرته، مع مراجعة عينة 10%.
- **D-5 ← A-53:** اللجنة **دائرتان** كل منهما جلستان أسبوعياً (نمط لجان AFCA)، لأن الحجم الحقيقي ترك اللجنة عند 60 قراراً في الجلسة بعد التفويض.

## 5. ما يجب التحقق منه
- صفحات الهيئة الرسمية (خدمة تصعيد شكاوى الاتصالات) لم تُقرأ مباشرة بسبب قيود الشبكة، والمعلومات من ملخصات نتائج البحث.
- دليل Commonwealth Ombudsman 2023 (8 مبادئ و8 خطوات) لم يُقرأ لنفس السبب.

## المصادر
- [CST: Telecom Complaints Escalation](https://www.cst.gov.sa/en/services/Telecom-Complaints-Escalation)
- [CST: Complaint FAQ](https://www.cst.gov.sa/en/services/Pages/Complaint_FAQ.aspx)
- [CST: وثيقة حقوق مستخدمي الاتصالات وتقنية المعلومات](https://www.cst.gov.sa/ar/RulesandSystems/RegulatoryDocuments/Documents/ICTuser-rights.pdf)
- [ISO 10002:2018](https://www.iso.org/standard/71580.html) · [جدول المحتويات (DIN)](https://www.din.de/de/mitwirken/normenausschuesse/nqsz/veroeffentlichungen/wdc-beuth:din21:293819883/toc-2874880/download)
- [ACMA: Complain to the Telecommunications Ombudsman](https://www.acma.gov.au/complain-telecommunications-ombudsman) · [TIO Fact Sheet](https://www.righttoknow.org.au/request/1649/response/4980/attach/html/3/TIO%20Fact%20Sheet.pdf.html)
- [FCC: How the FCC Handles Your Complaint](https://consumercomplaints.fcc.gov/hc/en-us/articles/202752940-How-the-FCC-Handles-Your-Complaint) · [FCC OIG Audit 2020](https://www.fcc.gov/sites/default/files/18-aud-12-08_cgb_icc_05152020.pdf)
- [Ofcom: Making a complaint and using ADR schemes](https://www.ofcom.org.uk/phones-and-broadband/service-quality/adr-schemes)
- [Al Tamimi: Resolving complaints relating to telecoms in the UAE](https://www.tamimi.com/law-update-articles/resolving-complaints-relating-to-telecoms-in-the-uae) · [UAE Expert Hub: TDRA complaint](https://www.uaeexperthub.com/telecom-complaint-tdra-uae/)
- [Commonwealth Ombudsman: Better Practice Complaint Handling Guide 2023](https://www.ombudsman.gov.au/__data/assets/pdf_file/0025/290365/Better-Practice-Complaint-Handling-Guide-2023.pdf)
- [Telstra: Complaint handling process](https://www.Telstra.Com.Au/content/dam/tcom/personal/help/pdf/telstra-complaint-handling-process.pdf) · [ACMA: How to complain to your telco](https://www.acma.gov.au/complain-your-telco)
- [ServiceNow: SLA Workflow – Notify Assignment Group Manager](https://www.servicenow.com/community/workflow-automation-forum/sla-workflow-notify-assignment-group-manager/m-p/2860259) · [UMD: ServiceNow SLA thresholds](https://train.umd.edu/data/service-now/itsupport﹖id=kb_article_view&sysparm_article=KB0016228.html)
- [Salesforce Trailhead: Create an Escalation Rule](https://trailhead.salesforce.com/content/learn/projects/create-a-process-for-managing-support-cases/create-an-escalation-rule)
