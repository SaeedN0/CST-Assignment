# مخططات المراجعة (مولّدة آلياً من `docs/review/model.yaml`)

> لا تُعدّل يدوياً: `python3 tools/review/graphs.py`. نسخ SVG بجانب كل ملف `.mmd` في هذا المجلد.

## 1. التدرج: رحلة الشكوى عبر الأطراف (Swimlane)

![1. التدرج: رحلة الشكوى عبر الأطراف (Swimlane)](1-journey.svg)

```mermaid
flowchart RL
  subgraph L_beneficiary["المستفيد"]
    direction RL
    T01(["يرسل الشكوى<br/><small>→ مقدمة</small>"])
    T04(["يستكمل<br/><small>→ قيد الفرز</small>"])
    T09["يسحب<br/><small>→ مسحوبة</small>"]
    T09b["يسحب<br/><small>→ مسحوبة</small>"]
    T09c["يسحب<br/><small>→ مسحوبة</small>"]
    T09d["يسحب<br/><small>→ مسحوبة</small>"]
    T09e["يسحب<br/><small>→ مسحوبة</small>"]
    T09f["يسحب<br/><small>→ مسحوبة</small>"]
    T09g["يسحب<br/><small>→ مسحوبة</small>"]
    T09h["يسحب<br/><small>→ مسحوبة</small>"]
    T12["يقبل الرد<br/><small>→ مغلقة</small>"]
    T13(["يرفض الرد<br/><small>→ مسندة للفريق</small>"])
    T17c["يرد على الطلب<br/><small>→ قيد الدراسة</small>"]
    T17cs["يرد على الطلب<br/><small>→ بانتظار إفادة</small>"]
  end
  subgraph L_system["النظام والآلة"]
    direction RL
    T05["انتهاء مهلة الاستكمال<br/><small>→ مغلقة</small>"]
    T11["لا رد خلال 5 أيام<br/><small>→ مسندة للفريق</small>"]
    T14["لا تقييم: قبول ضمني<br/><small>→ مغلقة</small>"]
    T17t["انتهاء مهلة الطلب<br/><small>→ قيد الدراسة</small>"]
    T17ts["انتهاء مهلة الطلب<br/><small>→ بانتظار إفادة</small>"]
    T23(["قرار بإجراء<br/><small>→ قيد متابعة التنفيذ</small>"])
    T24["قرار بلا إجراء<br/><small>→ مغلقة</small>"]
    AI{{"اقتراح التصنيف (آلي)<br/><small>لا يغيّر الحالة · يحتاج موافقة A-18</small>"}}
  end
  subgraph L_triage["موظف الفرز"]
    direction RL
    T02(["يفتحها للفرز<br/><small>→ قيد الفرز</small>"])
    T03(["يطلب استكمالاً<br/><small>→ بانتظار استكمال المستفيد</small>"])
    T06["إغلاق مسبب<br/><small>→ مغلقة</small>"]
    T07(["يحيل لمقدم الخدمة<br/><small>→ محالة لمقدم الخدمة</small>"])
    T08["إسناد مباشر للفريق<br/><small>→ مسندة للفريق</small>"]
  end
  subgraph L_lead["رئيس الفريق"]
    direction RL
    T15(["يسند لباحث<br/><small>→ قيد الدراسة</small>"])
    T19(["يعتمد النتيجة<br/><small>→ لدى اللجنة</small>"])
    T19d["يعتمد النتيجة<br/><small>→ لدى عضو مفوّض</small>"]
    T20["يعيد للباحث<br/><small>→ قيد الدراسة</small>"]
  end
  subgraph L_researcher["الباحث"]
    direction RL
    T16(["يطلب إفادة/إيضاحاً<br/><small>→ بانتظار إفادة</small>"])
    T16s(["يطلب إفادة/إيضاحاً<br/><small>→ بانتظار إفادة</small>"])
    T18(["يرفع النتيجة<br/><small>→ بانتظار اعتماد رئيس الفريق</small>"])
    T25(["يتحقق ويغلق<br/><small>→ مغلقة</small>"])
    T26["إغلاق لعدم الالتزام<br/><small>→ مغلقة</small>"]
  end
  subgraph L_dept["الإدارة الداخلية"]
    direction RL
    T17b(["يرد على الطلب<br/><small>→ قيد الدراسة</small>"])
    T17bs["يرد على الطلب<br/><small>→ بانتظار إفادة</small>"]
  end
  subgraph L_provider["مقدم الخدمة"]
    direction RL
    T10(["يرد على الإحالة<br/><small>→ بانتظار تقييم المستفيد</small>"])
    T17["يرد على الطلب<br/><small>→ قيد الدراسة</small>"]
    T17s(["يرد على الطلب<br/><small>→ بانتظار إفادة</small>"])
  end
  subgraph L_committee["اللجنة"]
    direction RL
    T27["يسجل القرار<br/><small>→ صدر القرار</small>"]
    T28["يرفعها للجنة<br/><small>→ لدى اللجنة</small>"]
    T21["يطلب دراسة إضافية<br/><small>→ قيد الدراسة</small>"]
    T22(["يسجل القرار<br/><small>→ صدر القرار</small>"])
  end
  T01 ==> T02
  T02 ==> T03
  T03 ==> T04
  T04 ==> T07
  T07 ==> T10
  T10 ==> T13
  T13 ==> T15
  T15 ==> T16
  T16 ==> T16s
  T16s ==> T17s
  T17s ==> T17b
  T17b ==> T18
  T18 ==> T19
  T19 ==> T22
  T22 ==> T23
  T23 ==> T25
  AI -.-> T07
  T03 -.-> T05
  T02 -.-> T06
  T02 -.-> T08
  T01 -.-> T09
  T02 -.-> T09b
  T03 -.-> T09c
  T07 -.-> T09d
  T10 -.-> T09e
  T13 -.-> T09f
  T15 -.-> T09g
  T16 -.-> T09h
  T07 -.-> T11
  T10 -.-> T12
  T10 -.-> T14
  T16 -.-> T17
  T16 -.-> T17bs
  T16 -.-> T17c
  T16 -.-> T17cs
  T16 -.-> T17t
  T16 -.-> T17ts
  T18 -.-> T19d
  T18 -.-> T20
  T19 -.-> T21
  T22 -.-> T24
  T23 -.-> T26
  classDef main fill:#F0EAFC,stroke:#5E1AD5,color:#17212B
  classDef ai fill:#E3F3F4,stroke:#0A6B75,stroke-dasharray:4,color:#17212B
  class T01,T02,T03,T04,T07,T10,T13,T15,T16,T16s,T17s,T17b,T18,T19,T22,T23,T25 main
  class AI ai
```

## 2. آلة الحالات مع المالك والمهلة وانتقالات انتهاء المهلة

![2. آلة الحالات مع المالك والمهلة وانتقالات انتهاء المهلة](2-state-machine.svg)

```mermaid
stateDiagram-v2
  direction LR
  state "مسودة" as draft
  state "مقدمة<br/>موظف الفرز · 2 يوم عمل" as submitted
  state "قيد الفرز<br/>موظف الفرز · 2 يوم عمل" as triage
  state "بانتظار استكمال المستفيد<br/>المستفيد · 5 يوم عمل" as awaiting_completion
  state "محالة لمقدم الخدمة<br/>مقدم الخدمة · 5 يوم عمل" as referred
  state "بانتظار تقييم المستفيد<br/>المستفيد · 5 يوم عمل" as awaiting_evaluation
  state "مسندة للفريق<br/>رئيس الفريق · 1 يوم عمل" as assigned
  state "قيد الدراسة<br/>الباحث المختص · 7/10/15 يوم" as in_study
  state "بانتظار إفادة<br/>الباحث المختص · 7/10/15 يوم" as awaiting_info
  state "بانتظار اعتماد رئيس الفريق<br/>رئيس الفريق · 2 يوم عمل" as pending_approval
  state "لدى اللجنة<br/>أمين اللجنة · 10 يوم عمل" as at_committee
  state "لدى عضو مفوّض<br/>عضو لجنة مفوّض · 3 يوم عمل" as at_delegate
  state "صدر القرار<br/>عابرة" as decision_issued
  state "قيد متابعة التنفيذ<br/>الباحث المختص · حسب القرار" as implementation
  state "مغلقة" as closed
  state "مسحوبة" as withdrawn
  [*] --> draft
  draft --> submitted: يرسل الشكوى
  submitted --> triage: يفتحها للفرز
  triage --> awaiting_completion: يطلب استكمالاً (≤2)
  awaiting_completion --> triage: يستكمل
  awaiting_completion --> closed: ⏱ انتهاء مهلة الاستكمال
  triage --> closed: إغلاق مسبب
  triage --> referred: يحيل لمقدم الخدمة
  triage --> assigned: إسناد مباشر للفريق
  submitted --> withdrawn: يسحب
  triage --> withdrawn: يسحب
  awaiting_completion --> withdrawn: يسحب
  referred --> withdrawn: يسحب
  awaiting_evaluation --> withdrawn: يسحب
  assigned --> withdrawn: يسحب
  in_study --> withdrawn: يسحب
  awaiting_info --> withdrawn: يسحب
  referred --> awaiting_evaluation: يرد على الإحالة
  referred --> assigned: ⏱ لا رد خلال 5 أيام
  awaiting_evaluation --> closed: يقبل الرد
  awaiting_evaluation --> assigned: يرفض الرد
  awaiting_evaluation --> closed: ⏱ لا تقييم: قبول ضمني
  assigned --> in_study: يسند لباحث
  in_study --> awaiting_info: يطلب إفادة/إيضاحاً
  awaiting_info --> in_study: يرد على الطلب
  awaiting_info --> in_study: يرد على الطلب
  awaiting_info --> in_study: يرد على الطلب
  awaiting_info --> in_study: ⏱ انتهاء مهلة الطلب
  in_study --> pending_approval: يرفع النتيجة
  pending_approval --> at_committee: يعتمد النتيجة
  pending_approval --> at_delegate: يعتمد النتيجة
  at_delegate --> decision_issued: يسجل القرار
  at_delegate --> at_committee: يرفعها للجنة
  pending_approval --> in_study: يعيد للباحث (≤2)
  at_committee --> in_study: يطلب دراسة إضافية (≤1)
  at_committee --> decision_issued: يسجل القرار
  decision_issued --> implementation: قرار بإجراء
  decision_issued --> closed: قرار بلا إجراء
  implementation --> closed: يتحقق ويغلق
  implementation --> closed: إغلاق لعدم الالتزام
  closed --> [*]
  withdrawn --> [*]
```

## 4. سلّم التصعيد

![4. سلّم التصعيد](4-escalation.svg)

```mermaid
flowchart RL
  submitted["مقدمة<br/><small>موظف الفرز · 2 يوم عمل</small>"] --> submitted_80(["80%: تنبيه موظف الفرز"])
  submitted_80 --> submitted_100{{"100%: رئيس الفريق"}} --> submitted_then["يتدخل: إعادة إسناد موظف الفرز · بعد 1 يوم: مدير الإدارة"]
  triage["قيد الفرز<br/><small>موظف الفرز · 2 يوم عمل</small>"] --> triage_80(["80%: تنبيه موظف الفرز"])
  triage_80 --> triage_100{{"100%: رئيس الفريق"}} --> triage_then["يتدخل: إعادة إسناد موظف الفرز · بعد 1 يوم: مدير الإدارة"]
  awaiting_completion["بانتظار استكمال المستفيد<br/><small>المستفيد · 5 يوم عمل</small>"] --> awaiting_completion_80(["80%: تنبيه المستفيد"])
  awaiting_completion_80 --> awaiting_completion_100{{"100%: النظام"}} --> awaiting_completion_then["تلقائي: انتهاء مهلة الاستكمال ← مغلقة"]
  referred["محالة لمقدم الخدمة<br/><small>مقدم الخدمة · 5 يوم عمل</small>"] --> referred_80(["80%: تنبيه مقدم الخدمة"])
  referred_80 --> referred_100{{"100%: النظام"}} --> referred_then["تلقائي: لا رد خلال 5 أيام ← مسندة للفريق"]
  awaiting_evaluation["بانتظار تقييم المستفيد<br/><small>المستفيد · 5 يوم عمل</small>"] --> awaiting_evaluation_80(["80%: تنبيه المستفيد"])
  awaiting_evaluation_80 --> awaiting_evaluation_100{{"100%: النظام"}} --> awaiting_evaluation_then["تلقائي: لا تقييم: قبول ضمني ← مغلقة"]
  assigned["مسندة للفريق<br/><small>رئيس الفريق · 1 يوم عمل</small>"] --> assigned_80(["80%: تنبيه رئيس الفريق"])
  assigned_80 --> assigned_100{{"100%: مدير الإدارة + اقتراح آلي"}} --> assigned_then["يتدخل: يعتمد اقتراح الآلة ويعيد الإسناد · بعد 1 يوم: الإدارة العليا"]
  in_study["قيد الدراسة<br/><small>الباحث المختص · 7/10/15 يوم</small>"] --> in_study_80(["80%: تنبيه الباحث المختص"])
  in_study_80 --> in_study_100{{"100%: رئيس الفريق"}} --> in_study_then["يتدخل: إعادة إسناد موظف الفرز · بعد 1 يوم: مدير الإدارة"]
  awaiting_info["بانتظار إفادة<br/><small>الباحث المختص · 7/10/15 يوم</small>"] --> awaiting_info_80(["80%: تنبيه الباحث المختص"])
  awaiting_info_80 --> awaiting_info_100{{"100%: رئيس الفريق"}} --> awaiting_info_then["يتدخل: إعادة إسناد موظف الفرز · بعد 1 يوم: مدير الإدارة"]
  pending_approval["بانتظار اعتماد رئيس الفريق<br/><small>رئيس الفريق · 2 يوم عمل</small>"] --> pending_approval_80(["80%: تنبيه رئيس الفريق"])
  pending_approval_80 --> pending_approval_100{{"100%: مدير الإدارة + اقتراح آلي"}} --> pending_approval_then["يتدخل: يعتمد اقتراح الآلة ويعيد الإسناد · بعد 1 يوم: الإدارة العليا"]
  at_committee["لدى اللجنة<br/><small>أمين اللجنة · 10 يوم عمل</small>"] --> at_committee_80(["80%: تنبيه أمين اللجنة"])
  at_committee_80 --> at_committee_100{{"100%: مدير الإدارة + اقتراح آلي"}} --> at_committee_then["يتدخل: متابعة مع رئيس اللجنة (بلا سحب) · بعد 1 يوم: الإدارة العليا"]
  at_delegate["لدى عضو مفوّض<br/><small>عضو لجنة مفوّض · 3 يوم عمل</small>"] --> at_delegate_80(["80%: تنبيه عضو لجنة مفوّض"])
  at_delegate_80 --> at_delegate_100{{"100%: مدير الإدارة + اقتراح آلي"}} --> at_delegate_then["يتدخل: يعتمد اقتراح الآلة ويعيد الإسناد · بعد 1 يوم: الإدارة العليا"]
  implementation["قيد متابعة التنفيذ<br/><small>الباحث المختص · حسب القرار</small>"] --> implementation_80(["80%: تنبيه الباحث المختص"])
  implementation_80 --> implementation_100{{"100%: رئيس الفريق"}} --> implementation_then["يتدخل: إعادة إسناد موظف الفرز · بعد 1 يوم: مدير الإدارة · يتاح الإغلاق لعدم الالتزام"]
```

## 5. التنقل بين الشاشات (من الروابط الفعلية في HTML)

```mermaid
flowchart RL
  subgraph G_public["زائر الموقع"]
    B_01["B-01"]
    B_02["B-02"]
    B_03["B-03"]
    B_04["B-04"]
  end
  subgraph G_beneficiary["المستفيد"]
    B_05["B-05"]
    B_06["B-06"]
    B_07["B-07"]
    B_08["B-08"]
    B_09["B-09"]
    B_09a["B-09a"]
    B_09b["B-09b"]
    B_09c["B-09c"]
    B_09d["B-09d"]
    B_10["B-10"]
    B_11["B-11"]
    B_12["B-12"]
    B_13["B-13"]
    B_14["B-14"]
    B_15["B-15"]
    B_16["B-16"]
    B_17["B-17"]
    N_01["N-01"]
  end
  subgraph G_triage["موظف الفرز"]
    T_01["T-01"]
    T_02["T-02"]
    T_03["T-03"]
  end
  subgraph G_lead["رئيس الفريق"]
    L_01["L-01"]
    L_02["L-02"]
  end
  subgraph G_researcher["الباحث المختص"]
    R_01["R-01"]
    R_02["R-02"]
    R_03["R-03"]
    R_04["R-04"]
    R_05["R-05"]
    R_06["R-06"]
  end
  subgraph G_provider["مقدم الخدمة"]
    P_01["P-01"]
    P_02["P-02"]
    P_03["P-03"]
    P_04["P-04"]
  end
  subgraph G_dept["الإدارة الداخلية"]
    D_01["D-01"]
  end
  subgraph G_committee["أمين اللجنة"]
    C_01["C-01"]
    C_02["C-02"]
  end
  subgraph G_exec["الإدارة العليا"]
    M_01["M-01"]
  end
  subgraph G_admin["مدير النظام"]
    A_01["A-01"]
    A_02["A-02"]
    A_03["A-03"]
    A_04["A-04"]
  end
  subgraph G_system["النظام (مؤقتات وقواعد)"]
    X_403["X-403"]
  end
  B_01 --> B_02
  B_01 --> B_03
  B_01 --> B_04
  B_02 --> B_01
  B_02 --> B_05
  B_03 --> B_01
  B_04 --> B_01
  B_04 --> B_05
  B_05 --> B_06
  B_05 --> B_07
  B_05 --> N_01
  B_06 --> B_07
  B_06 --> B_16
  B_06 --> N_01
  B_07 --> B_06
  B_07 --> B_08
  B_07 --> N_01
  B_08 --> B_06
  B_08 --> B_07
  B_08 --> B_09
  B_08 --> N_01
  B_09 --> B_06
  B_09 --> B_07
  B_09 --> B_08
  B_09 --> B_09a
  B_09 --> B_09b
  B_09 --> B_09c
  B_09 --> B_09d
  B_09 --> N_01
  B_09a --> B_06
  B_09a --> B_07
  B_09a --> B_08
  B_09a --> B_09
  B_09a --> B_10
  B_09a --> N_01
  B_09b --> B_06
  B_09b --> B_07
  B_09b --> B_08
  B_09b --> B_09a
  B_09b --> N_01
  B_09c --> B_06
  B_09c --> B_07
  B_09c --> B_08
  B_09c --> N_01
  B_09d --> B_06
  B_09d --> B_07
  B_09d --> B_08
  B_09d --> B_09a
  B_09d --> B_10
  B_09d --> N_01
  B_10 --> B_06
  B_10 --> B_07
  B_10 --> B_09a
  B_10 --> B_11
  B_10 --> N_01
  B_11 --> B_06
  B_11 --> B_07
  B_11 --> B_10
  B_11 --> B_12
  B_11 --> N_01
  B_12 --> B_06
  B_12 --> B_07
  B_12 --> B_08
  B_12 --> B_09
  B_12 --> B_10
  B_12 --> B_11
  B_12 --> B_13
  B_12 --> N_01
  B_13 --> B_06
  B_13 --> B_07
  B_13 --> B_15
  B_13 --> N_01
  B_14 --> B_06
  B_14 --> B_07
  B_14 --> N_01
  B_14 --> T_03
  B_15 --> B_06
  B_15 --> B_07
  B_15 --> N_01
  B_16 --> B_06
  B_16 --> B_07
  B_16 --> L_01
  B_16 --> N_01
  B_17 --> B_06
  B_17 --> B_07
  B_17 --> B_15
  B_17 --> M_01
  B_17 --> N_01
  C_01 --> C_02
  C_02 --> C_01
  C_02 --> L_02
  C_02 --> N_01
  C_02 --> R_02
  D_01 --> R_04
  E_01 --> L_02
  L_01 --> R_01
  L_02 --> C_01
  L_02 --> R_02
  L_02 --> R_04
  N_01 --> B_06
  N_01 --> B_07
  N_01 --> B_15
  P_01 --> P_02
  P_01 --> P_04
  P_02 --> B_06
  P_02 --> P_01
  P_03 --> D_01
  P_03 --> P_01
  P_04 --> P_01
  P_04 --> R_06
  R_01 --> R_02
  R_02 --> R_01
  R_02 --> R_03
  R_02 --> R_04
  R_02 --> R_05
  R_02 --> R_06
  R_03 --> R_01
  R_03 --> R_02
  R_03 --> R_04
  R_03 --> R_05
  R_03 --> R_06
  R_04 --> R_01
  R_04 --> R_02
  R_04 --> R_03
  R_04 --> R_05
  R_04 --> R_06
  R_05 --> L_02
  R_05 --> R_01
  R_05 --> R_02
  R_05 --> R_03
  R_05 --> R_04
  R_05 --> R_06
  R_06 --> B_17
  R_06 --> R_01
  R_06 --> R_02
  R_06 --> R_03
  R_06 --> R_04
  R_06 --> R_05
  T_01 --> T_02
  T_01 --> T_03
  T_02 --> B_14
  T_02 --> T_01
  T_02 --> T_03
  T_03 --> B_15
  T_03 --> T_01
  T_03 --> T_02
  X_403 --> R_01
```

## 6. التتبع: المتطلب ← الشاشة ← الانتقال

```mermaid
flowchart LR
  FR_CMP_02(["FR-CMP-02"])
  FR_CMP_02 --> S_B_09[B-09]
  FR_CMP_02 --> S_B_09a[B-09a]
  FR_CMP_02 --> S_B_09b[B-09b]
  FR_CMP_02 --> S_B_09c[B-09c]
  FR_CMP_02 --> S_B_12[B-12]
  T_T01["T01: يرسل الشكوى"]
  S_B_12 --> T_T01
  FR_CMP_05(["FR-CMP-05"])
  FR_CMP_05 --> S_B_12[B-12]
  FR_CMP_05 --> S_B_13[B-13]
  T_T01["T01: يرسل الشكوى"]
  S_B_12 --> T_T01
  FR_CMP_07(["FR-CMP-07"])
  FR_CMP_07 --> S_B_14[B-14]
  T_T04["T04: يستكمل"]
  S_B_14 --> T_T04
  FR_CMP_08(["FR-CMP-08"])
  FR_CMP_08 --> S_B_14[B-14]
  FR_CMP_08 --> S_B_15[B-15]
  T_T09["T09: يسحب"]
  S_B_14 --> T_T09
  S_B_15 --> T_T09
  T_T09b["T09b: يسحب"]
  S_B_14 --> T_T09b
  S_B_15 --> T_T09b
  T_T09c["T09c: يسحب"]
  S_B_14 --> T_T09c
  S_B_15 --> T_T09c
  FR_COM_01(["FR-COM-01"])
  FR_COM_01 --> S_R_05[R-05]
  T_T18["T18: يرفع النتيجة"]
  S_R_05 --> T_T18
  FR_COM_02(["FR-COM-02"])
  FR_COM_02 --> S_L_02[L-02]
  T_T19["T19: يعتمد النتيجة"]
  S_L_02 --> T_T19
  T_T19d["T19d: يعتمد النتيجة"]
  S_L_02 --> T_T19d
  T_T20["T20: يعيد للباحث"]
  S_L_02 --> T_T20
  FR_COM_04(["FR-COM-04"])
  FR_COM_04 --> S_C_02[C-02]
  T_T22["T22: يسجل القرار"]
  S_C_02 --> T_T22
  FR_COM_05(["FR-COM-05"])
  FR_COM_05 --> S_C_02[C-02]
  T_T21["T21: يطلب دراسة إضافية"]
  S_C_02 --> T_T21
  FR_COM_06(["FR-COM-06"])
  FR_COM_06 --> S_C_03[C-03]
  T_T19["T19: يعتمد النتيجة"]
  FR_COM_06 -.-> T_T19
  T_T19d["T19d: يعتمد النتيجة"]
  FR_COM_06 -.-> T_T19d
  FR_COM_07(["FR-COM-07"])
  FR_COM_07 --> S_C_03[C-03]
  T_T27["T27: يسجل القرار"]
  S_C_03 --> T_T27
  T_T28["T28: يرفعها للجنة"]
  S_C_03 --> T_T28
  FR_DEP_02(["FR-DEP-02"])
  FR_DEP_02 --> S_D_01[D-01]
  T_T17b["T17b: يرد على الطلب"]
  S_D_01 --> T_T17b
  T_T17bs["T17bs: يرد على الطلب"]
  S_D_01 --> T_T17bs
  FR_FUP_03(["FR-FUP-03"])
  FR_FUP_03 --> S_B_17[B-17]
  FR_FUP_03 --> S_R_06[R-06]
  T_T25["T25: يتحقق ويغلق"]
  S_R_06 --> T_T25
  FR_FUP_05(["FR-FUP-05"])
  T_T26["T26: إغلاق لعدم الالتزام"]
  FR_FUP_05 -.-> T_T26
  FR_INV_01(["FR-INV-01"])
  FR_INV_01 --> S_R_02[R-02]
  FR_INV_01 --> S_R_03[R-03]
  T_T16["T16: يطلب إفادة/إيضاحاً"]
  S_R_02 --> T_T16
  S_R_03 --> T_T16
  T_T16s["T16s: يطلب إفادة/إيضاحاً"]
  S_R_02 --> T_T16s
  S_R_03 --> T_T16s
  FR_INV_02(["FR-INV-02"])
  FR_INV_02 --> S_R_02[R-02]
  FR_INV_02 --> S_R_03[R-03]
  T_T16["T16: يطلب إفادة/إيضاحاً"]
  S_R_02 --> T_T16
  S_R_03 --> T_T16
  FR_INV_03(["FR-INV-03"])
  FR_INV_03 --> S_B_14[B-14]
  FR_INV_03 --> S_R_02[R-02]
  FR_INV_03 --> S_R_04[R-04]
  T_T16["T16: يطلب إفادة/إيضاحاً"]
  S_R_02 --> T_T16
  T_T17c["T17c: يرد على الطلب"]
  S_B_14 --> T_T17c
  FR_INV_06(["FR-INV-06"])
  FR_INV_06 --> S_R_03[R-03]
  T_T17t["T17t: انتهاء مهلة الطلب"]
  FR_INV_06 -.-> T_T17t
  T_T17ts["T17ts: انتهاء مهلة الطلب"]
  FR_INV_06 -.-> T_T17ts
  FR_PRV_02(["FR-PRV-02"])
  FR_PRV_02 --> S_P_03[P-03]
  T_T17["T17: يرد على الطلب"]
  S_P_03 --> T_T17
  T_T17s["T17s: يرد على الطلب"]
  S_P_03 --> T_T17s
  FR_REF_01(["FR-REF-01"])
  FR_REF_01 --> S_T_03[T-03]
  T_T07["T07: يحيل لمقدم الخدمة"]
  S_T_03 --> T_T07
  T_T08["T08: إسناد مباشر للفريق"]
  S_T_03 --> T_T08
  FR_REF_02(["FR-REF-02"])
  FR_REF_02 --> S_T_03[T-03]
  T_T07["T07: يحيل لمقدم الخدمة"]
  S_T_03 --> T_T07
  FR_REF_03(["FR-REF-03"])
  FR_REF_03 --> S_P_02[P-02]
  T_T10["T10: يرد على الإحالة"]
  S_P_02 --> T_T10
  FR_REF_04(["FR-REF-04"])
  FR_REF_04 --> S_B_16[B-16]
  T_T12["T12: يقبل الرد"]
  S_B_16 --> T_T12
  T_T13["T13: يرفض الرد"]
  S_B_16 --> T_T13
  FR_REF_05(["FR-REF-05"])
  FR_REF_05 --> S_B_16[B-16]
  T_T12["T12: يقبل الرد"]
  S_B_16 --> T_T12
  T_T14["T14: لا تقييم: قبول ضمني"]
  FR_REF_05 -.-> T_T14
  FR_REF_06(["FR-REF-06"])
  FR_REF_06 --> S_B_16[B-16]
  T_T11["T11: لا رد خلال 5 أيام"]
  FR_REF_06 -.-> T_T11
  T_T13["T13: يرفض الرد"]
  S_B_16 --> T_T13
  FR_TRG_02(["FR-TRG-02"])
  FR_TRG_02 --> S_T_02[T-02]
  FR_TRG_02 --> S_T_03[T-03]
  T_T03["T03: يطلب استكمالاً"]
  S_T_02 --> T_T03
  S_T_03 --> T_T03
  FR_TRG_03(["FR-TRG-03"])
  FR_TRG_03 --> S_T_03[T-03]
  T_T06["T06: إغلاق مسبب"]
  S_T_03 --> T_T06
  FR_TRG_05(["FR-TRG-05"])
  FR_TRG_05 --> S_T_03[T-03]
  T_T07["T07: يحيل لمقدم الخدمة"]
  S_T_03 --> T_T07
  T_T08["T08: إسناد مباشر للفريق"]
  S_T_03 --> T_T08
  FR_TRG_06(["FR-TRG-06"])
  FR_TRG_06 --> S_L_01[L-01]
  T_T15["T15: يسند لباحث"]
  S_L_01 --> T_T15
```

## 3. مصفوفة الصلاحيات (Heatmap)

![مصفوفة الصلاحيات](3-permissions.svg)

التفصيل بأسماء الإجراءات: [3-permissions.md](3-permissions.md)

## إحصاءات التنقل

- عدد الروابط بين الشاشات (داخل المحتوى، بلا الترويسة والقائمة): **147**
- شاشات لا يصلها رابط من محتوى شاشة أخرى (تُفتح من القائمة أو الفهرس): A-01, A-02, A-03, A-04, C-03, E-01, P-03, X-403
- شاشات بلا رابط خارج منها في المحتوى: A-01, A-02, A-03, A-04, C-03, M-01
- روابط تعبر بين أدوار (في النموذج الأولي فقط لمتابعة الرحلة): 20
