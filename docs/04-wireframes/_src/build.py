#!/usr/bin/env python3
"""Build the static clickable prototype.

Each screen is a body fragment in _src/pages/*.html with a metadata header.
This script wraps it in the shared layout (header, role navigation, prototype bar)
and writes the final pages to docs/04-wireframes/. It mirrors how Jinja2
`base.html` + `{% block content %}` will work in the Flask app later.

Placeholders inside fragments:
  {{i:name}}         inline SVG icon
  {{d:YYYY-MM-DD}}   Gregorian date + Hijri (Umm al-Qura) in muted text
  {{dw:YYYY-MM-DD}}  same, with weekday
  {{g:YYYY-MM-DD}}   Gregorian only (dense tables)
  {{h:YYYY-MM-DD}}   Hijri only

Usage: python3 docs/04-wireframes/_src/build.py   (needs node for Hijri conversion)
"""
import json
import re
import subprocess
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parent
OUT = SRC.parent
PAGES = SRC / "pages"

MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]

ICONS = {
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "x": '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "alert": '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "alert-circle": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
    "info": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
    "lock": '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "arrow-left": '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
    "arrow-right": '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
    "chev-left": '<polyline points="15 18 9 12 15 6"/>',
    "user": '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "users": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "bell": '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    "home": '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "plus": '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    "search": '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "eye": '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
    "eye-off": '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/>',
    "phone": '<rect x="5" y="2" width="14" height="20" rx="2" ry="2"/><line x1="12" y1="18" x2="12.01" y2="18"/>',
    "mail": '<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/>',
    "id": '<rect x="2" y="5" width="20" height="14" rx="2"/><circle cx="8" cy="12" r="2.5"/><line x1="13" y1="10" x2="18" y2="10"/><line x1="13" y1="14" x2="17" y2="14"/>',
    "cpu": '<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="2" x2="9" y2="5"/><line x1="15" y1="2" x2="15" y2="5"/><line x1="9" y1="19" x2="9" y2="22"/><line x1="15" y1="19" x2="15" y2="22"/><line x1="2" y1="9" x2="5" y2="9"/><line x1="2" y1="15" x2="5" y2="15"/><line x1="19" y1="9" x2="22" y2="9"/><line x1="19" y1="15" x2="22" y2="15"/>',
    "sparkle": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    "building": '<rect x="4" y="2" width="16" height="20" rx="1"/><line x1="9" y1="6" x2="9.01" y2="6"/><line x1="15" y1="6" x2="15.01" y2="6"/><line x1="9" y1="10" x2="9.01" y2="10"/><line x1="15" y1="10" x2="15.01" y2="10"/><line x1="9" y1="14" x2="9.01" y2="14"/><line x1="15" y1="14" x2="15.01" y2="14"/><path d="M10 22v-4h4v4"/>',
    "scale": '<path d="M12 3v18"/><path d="M5 21h14"/><path d="M3 7h18"/><path d="M6 7l-3 7a3 3 0 0 0 6 0z"/><path d="M18 7l-3 7a3 3 0 0 0 6 0z"/>',
    "chart": '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
    "settings": '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    "message": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "note": '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
    "flag": '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/>',
    "refresh": '<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>',
    "send": '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>',
    "list": '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
    "clip": '<path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
    "return": '<polyline points="15 14 20 9 15 4"/><path d="M4 20v-7a4 4 0 0 1 4-4h12"/>',
    "star": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    "pause": '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>',
    "key": '<circle cx="7.5" cy="15.5" r="5.5"/><path d="M11.5 11.5L21 2"/><path d="M16 7l3 3"/><path d="M19 4l2 2"/>',
    "activity": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "help": '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "edit": '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.12 2.12 0 0 1 3 3L12 15l-4 1 1-4z"/>',
    "menu": '<line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="18" x2="21" y2="18"/>',
}

ROLES = {
    "public": {"label": "زائر الموقع", "user": None},
    "beneficiary": {"label": "المستفيد", "user": ("أحمد الشهري", "مستفيد · مواطن", "أش")},
    "triage": {"label": "موظف الفرز", "user": ("نورة الدوسري", "موظفة فرز", "ند")},
    "lead": {"label": "رئيس الفريق", "user": ("خالد العتيبي", "رئيس فريق الفوترة والأسعار", "خع")},
    "researcher": {"label": "الباحث المختص", "user": ("سارة القحطاني", "باحثة مختصة · الفوترة والأسعار", "سق")},
    "provider": {"label": "مقدم الخدمة", "user": ("ريم السبيعي", "مدى للاتصالات · مسؤولة الشكاوى", "رس")},
    "dept": {"label": "الإدارة الداخلية", "user": ("عمر الحربي", "إدارة الترخيص والالتزام", "عح")},
    "committee": {"label": "أمين اللجنة", "user": ("فهد الزهراني", "أمين لجنة النظر في الشكاوى", "فز")},
    "delegate": {"label": "عضو لجنة مفوّض", "user": ("سلمان الدوسري", "عضو لجنة النظر في الشكاوى · مفوّض", "سد")},
    "manager": {"label": "مدير الإدارة", "user": ("منيرة القرني", "مديرة إدارة حماية المستخدم", "مق")},
    "exec": {"label": "الإدارة العليا", "user": ("د. هند المطيري", "الإدارة العليا · قراءة فقط", "هم")},
    "admin": {"label": "مدير النظام", "user": ("ماجد السالم", "مدير النظام", "مس")},
    "system": {"label": "عام", "user": ("سارة القحطاني", "باحثة مختصة", "سق")},
}

# (key, label, href, icon, count, alert)
NAV = {
    "beneficiary": [("dashboard", "الشكاوى المقدمة", "b-06-dashboard.html", "home", None, False),
                    ("new", "شكوى جديدة", "b-07-start.html", "plus", None, False),
                    ("notifications", "الإشعارات", "n-01-notifications.html", "bell", None, False)],
    "triage": [("inbox", "الوارد للفرز", "t-01-inbox.html", "inbox", "14", True),
               ("completion", "بانتظار الاستكمال", "t-01-inbox.html", "pause", "3", False)],
    "lead": [("assign", "بانتظار الإسناد", "l-01-assign.html", "users", "4", True),
             ("approve", "بانتظار الاعتماد", "l-02-approve.html", "check", "2", False),
             ("team", "شكاوى الفريق", "l-01-assign.html", "list", "38", False),
             ("dashboard", "مؤشرات الفريق", "m-01-dashboard.html", "chart", None, False)],
    "researcher": [("cases", "الشكاوى المسندة إليّ", "r-01-cases.html", "list", "9", False)],
    "provider": [("inbox", "الصندوق", "p-01-inbox.html", "inbox", "6", True),
                 ("referrals", "الإحالات", "p-01-inbox.html", "send", "3", False),
                 ("requests", "طلبات الإفادة", "p-01-inbox.html", "message", "2", False),
                 ("decisions", "القرارات والتنفيذ", "p-04-decision.html", "scale", "1", False),
                 ("api", "الربط التقني (API)", "p-01-inbox.html", "link", None, False)],
    "dept": [("requests", "طلبات الإيضاح", "d-01-clarifications.html", "message", "2", True)],
    "committee": [("sessions", "جلسات اللجنة", "c-01-session.html", "calendar", None, False),
                  ("queue", "الشكاوى المرفوعة", "c-01-session.html", "scale", "6", False)],
    "delegate": [("delegated", "القرارات المفوّضة", "c-03-delegated.html", "scale", "5", True)],
    "manager": [("escalations", "الشكاوى المصعّدة", "e-01-escalations.html", "alert", "2", True),
                ("dashboard", "مؤشرات الإدارة", "m-01-dashboard.html", "chart", None, False)],
    "exec": [("dashboard", "لوحة المؤشرات", "m-01-dashboard.html", "chart", None, False)],
    "admin": [("users", "المستخدمون والأدوار", "a-01-users.html", "users", None, False),
              ("categories", "التصنيفات والتوجيه", "a-02-categories.html", "list", None, False),
              ("sla", "المهل وأيام العمل", "a-03-sla.html", "clock", None, False),
              ("providers", "مقدمو الخدمات والتكامل", "a-04-providers.html", "link", None, False)],
}

ROLE_ORDER = ["beneficiary", "triage", "lead", "researcher", "provider", "dept", "committee", "delegate", "manager", "exec", "admin", "system"]

# Ahmed's journey (index + "next" links in the prototype bar)
JOURNEY = [
    ("b-01-login.html", "يدخل عبر نفاذ", "المستفيد"),
    ("b-02-nafath.html", "يؤكد هويته", "المستفيد"),
    ("b-05-dashboard-empty.html", "لوحة فارغة: أول شكوى", "المستفيد"),
    ("b-07-start.html", "قبل أن تبدأ", "المستفيد"),
    ("b-08-provider.html", "يختار مدى للاتصالات", "المستفيد"),
    ("b-09-report.html", "يدخل رقم البلاغ", "المستفيد"),
    ("b-09a-verified.html", "تم التحقق من البلاغ", "النظام ← مقدم الخدمة"),
    ("b-10-details.html", "يصف المشكلة: 500 بدل 150", "المستفيد"),
    ("b-11-attachments.html", "ملف الفاتورة كبير فيُرفض", "المستفيد"),
    ("b-12-review.html", "يراجع ويرسل", "المستفيد"),
    ("b-13-confirmation.html", "رقم مرجعي فوري", "المستفيد"),
    ("t-01-inbox.html", "تصل لقائمة الفرز", "موظفة الفرز"),
    ("t-02-completion.html", "تطلب نسخة الفاتورة", "موظفة الفرز"),
    ("b-14-completion.html", "يستكمل ويرفق الفاتورة", "المستفيد"),
    ("t-03-triage.html", "تعتمد التصنيف وتحيل", "موظفة الفرز"),
    ("b-15-detail.html", "يتابع: محالة لمقدم الخدمة", "المستفيد"),
    ("p-01-inbox.html", "تصل صندوق مدى", "مقدم الخدمة"),
    ("p-02-referral.html", "مدى ترد: الرسوم صحيحة", "مقدم الخدمة"),
    ("b-06-dashboard.html", "مطلوب منه تقييم الرد", "المستفيد"),
    ("b-16-evaluate.html", "لا، لم تُحل", "المستفيد"),
    ("l-01-assign.html", "يسندها لسارة", "رئيس الفريق"),
    ("r-01-cases.html", "قائمة عمل الباحثة", "الباحثة"),
    ("r-02-case.html", "ملف الشكوى", "الباحثة"),
    ("r-03-requests.html", "طلب إفادة وإيضاح", "الباحثة"),
    ("p-03-info-request.html", "مدى ترسل سجل التفعيل", "مقدم الخدمة"),
    ("d-01-clarifications.html", "الترخيص ترد بالسوابق", "الإدارة الداخلية"),
    ("r-04-documents.html", "المراسلات والمرفقات", "الباحثة"),
    ("r-05-result.html", "النتيجة والتوصية", "الباحثة"),
    ("l-02-approve.html", "يعتمد ويرفع للجنة", "رئيس الفريق"),
    ("c-01-session.html", "جدول جلسة 10 نوفمبر", "أمين اللجنة"),
    ("c-02-decision.html", "تسجيل القرار", "أمين اللجنة"),
    ("n-01-notifications.html", "إخطار بالقرار", "المستفيد"),
    ("p-04-decision.html", "مدى ترفع دليل التنفيذ", "مقدم الخدمة"),
    ("r-06-followup.html", "التحقق والإغلاق", "الباحثة"),
    ("b-17-closed.html", "أُغلقت + استبيان الرضا", "المستفيد"),
    ("m-01-dashboard.html", "النمط يظهر في المؤشرات", "الإدارة العليا"),
]


def parse(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"\s*<!--(.*?)-->\s*", text, re.S)
    meta = {}
    for line in m.group(1).strip().splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    meta["file"] = path.stem + ".html"
    meta["body"] = text[m.end():]
    return meta


def hijri_map(dates):
    if not dates:
        return {}
    js = ("const f=new Intl.DateTimeFormat('ar-SA-u-ca-islamic-umalqura-nu-latn',{day:'numeric',month:'long',year:'numeric'});"
          "const o={};for(const d of JSON.parse(process.argv[1])){o[d]=f.format(new Date(d+'T12:00:00Z')).replace(' هـ','هـ');}"
          "console.log(JSON.stringify(o));")
    out = subprocess.run(["node", "-e", js, json.dumps(sorted(dates))], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def icon(name):
    return f'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{ICONS[name]}</svg>'


def render_tokens(s, hj):
    def rep(m):
        kind, val = m.group(1), m.group(2)
        if kind == "i":
            return icon(val)
        d = date.fromisoformat(val)
        g = f"{d.day} {MONTHS[d.month - 1]} {d.year}"
        if kind == "g":
            return f'<time datetime="{val}">{g}</time>'
        if kind == "h":
            return hj[val]
        if kind == "dw":
            g = f"{WEEKDAYS[d.weekday()]} {g}"
        return f'<time datetime="{val}">{g}</time> <span class="hijri">({hj[val]})</span>'
    return re.sub(r"\{\{(i|d|dw|g|h):([^}]+)\}\}", rep, s)


def proto_bar(meta, hj):
    nxt = ""
    files = [j[0] for j in JOURNEY]
    if meta["file"] in files:
        i = files.index(meta["file"])
        step = f'<span class="pb-hide-sm">رحلة أحمد: الخطوة {i + 1} من {len(files)}</span>'
        if i + 1 < len(files):
            nf, nl, _ = JOURNEY[i + 1]
            nxt = f'{step}<a class="pb-next" href="{nf}">التالي في الرحلة: {nl} ←</a>'
        else:
            nxt = f'{step}<a class="pb-next" href="index.html">نهاية الرحلة: العودة للفهرس</a>'
    snap = ""
    if meta.get("snapshot"):
        d = date.fromisoformat(meta["snapshot"])
        snap = f'<span class="pb-hide-sm">لقطة بتاريخ {WEEKDAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}</span>'
    return (f'<div class="proto-bar" role="note" aria-label="شريط النموذج الأولي، ليس جزءاً من الواجهة">'
            f'<span class="pb-id">{meta["id"]}</span><span>نموذج أولي · {ROLES[meta["role"]]["label"]}</span>{snap}'
            f'<a href="index.html">فهرس الشاشات</a>{nxt}</div>')


def header(meta):
    role = meta["role"]
    info = ROLES[role]
    sub = {"provider": "بوابة مقدمي الخدمات", "beneficiary": "بوابة المستفيدين", "public": "بوابة المستفيدين"}.get(role, "البوابة الداخلية")
    nav = ""
    if meta.get("layout") == "public" and role == "beneficiary":
        items = "".join(
            f'<a href="{h}"{" aria-current=\"page\"" if k == meta.get("nav") else ""}>{icon(ic)}{lbl}</a>'
            for k, lbl, h, ic, *_ in NAV["beneficiary"] if k != "notifications")
        nav = f'<nav class="top-nav" aria-label="القائمة الرئيسية">{items}</nav>'
    tools = ""
    if info["user"]:
        name, sub_role, ini = info["user"]
        badge = '<span class="dot">2</span>' if role in ("beneficiary", "researcher") else ""
        tools = (f'<div class="header-tools"><a class="icon-btn" href="n-01-notifications.html" aria-label="الإشعارات، 2 غير مقروءة">{icon("bell")}{badge}</a>'
                 f'<div class="user-chip"><span class="avatar" aria-hidden="true">{ini}</span><span class="user-chip__text">{name}<span class="user-chip__role">{sub_role}</span></span></div>'
                 f'<a class="icon-btn" href="b-01-login.html" aria-label="تسجيل الخروج">{icon("logout")}</a></div>')
    elif role == "public":
        tools = f'<div class="header-tools"><a class="btn btn--quiet btn--sm" href="#">{icon("help")}المساعدة</a><a class="btn btn--quiet btn--sm" href="#" lang="en">English</a></div>'
    return (f'<header class="app-header"><div class="app-header__inner">'
            f'<a class="brand" href="index.html"><span class="brand__mark" aria-hidden="true"></span>'
            f'<span class="brand__name">منصة شكاوى الخدمات<small>{sub} · نموذج تدريبي</small></span></a>{nav}{tools}</div></header>')


def sidebar(meta):
    items = []
    for k, lbl, h, ic, count, alert in NAV.get(meta["role"], []):
        cur = ' aria-current="page"' if k == meta.get("nav") else ""
        c = f'<span class="count{" count--alert" if alert else ""}">{count}</span>' if count else ""
        items.append(f'<li><a href="{h}"{cur}>{icon(ic)}{lbl}{c}</a></li>')
    extra = ""
    if meta["role"] in ("triage", "lead", "researcher", "dept", "committee", "delegate", "manager"):
        extra = f'<li class="side-nav__label">عام</li><li><a href="n-01-notifications.html">{icon("bell")}الإشعارات</a></li><li><a href="#">{icon("search")}بحث في الشكاوى</a></li>'
    return f'<aside class="sidebar"><nav aria-label="قائمة {ROLES[meta["role"]]["label"]}"><ul class="side-nav"><li class="side-nav__label">{ROLES[meta["role"]]["label"]}</li>{"".join(items)}{extra}</ul></nav></aside>'


def mobile_nav(meta):
    if meta["role"] != "beneficiary":
        return ""
    items = "".join(f'<a href="{h}"{" aria-current=\"page\"" if k == meta.get("nav") else ""}>{icon(ic)}{lbl}</a>'
                    for k, lbl, h, ic, *_ in NAV["beneficiary"])
    return f'<nav class="mobile-nav" aria-label="التنقل السريع">{items}</nav>'


FOOTER = ('<footer class="app-footer"><div class="app-footer__inner"><span>منصة شكاوى الخدمات · نموذج تدريبي بألوان هوية الهيئة، وليس خدمة رسمية</span>'
          '<a href="#">سياسة الخصوصية</a><a href="#">إمكانية الوصول</a><a href="#">تواصل معنا</a></div></footer>')


def page(meta, hj):
    layout = meta.get("layout", "staff")
    body = render_tokens(meta["body"], hj)
    if layout in ("public", "auth"):
        inner = f'{header(meta)}<main id="main">{body}</main>{FOOTER}{mobile_nav(meta)}'
        shell = "public"
    elif layout == "bare":
        inner = f'<main id="main">{body}</main>'
        shell = "bare"
    else:
        inner = f'{header(meta)}<div class="layout">{sidebar(meta)}<main id="main" class="main">{body}</main></div>'
        shell = "provider" if meta["role"] == "provider" else "staff"
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{meta['title']} · {meta['id']} · منصة شكاوى الخدمات (نموذج أولي)</title>
<link rel="stylesheet" href="assets/cms.css">
</head>
<body class="shell--{shell}">
<a class="skip-link" href="#main">تخطَّ إلى المحتوى</a>
{proto_bar(meta, hj)}
{inner}
</body>
</html>
"""


def build_index(metas, hj):
    groups = []
    for role in ROLE_ORDER:
        items = [m for m in metas if m["role"] == role or (role == "beneficiary" and m["role"] == "public")]
        if not items:
            continue
        lis = "".join(f'<li><a href="{m["file"]}"><span class="sid">{m["id"]}</span> <strong>{m["title"]}</strong>'
                      f'<span class="sdesc">{m.get("desc", "")}</span></a></li>' for m in items)
        label = ROLES[role]["label"] if role != "system" else "شاشات مشتركة"
        groups.append(f'<section class="card"><h2>{label} <span class="muted text-sm">({len(items)})</span></h2><ul class="screen-list">{lis}</ul></section>')
    phases = [("التقديم", 1, 11), ("الفرز والاستكمال", 12, 15), ("الإحالة لمقدم الخدمة", 16, 20),
              ("الدراسة والقرار", 21, 31), ("التنفيذ والأثر", 32, 36)]
    actors = []
    for _, _, who in JOURNEY:
        if who not in actors:
            actors.append(who)
    head = '<div class="lh">الطرف</div>' + "".join(
        f'<div class="lh">{n}<small>الخطوات {a}–{b}</small></div>' for n, a, b in phases)
    rows = ""
    for who in actors:
        rows += f'<div class="lr">{who}</div>'
        for _, a, b in phases:
            chips = "".join(f'<a href="{f}"><b>{i}</b>{lbl}</a>' for i, (f, lbl, w) in enumerate(JOURNEY, 1)
                            if w == who and a <= i <= b)
            rows += f'<div class="lc">{chips}</div>'
    body = f"""
<div class="ix-hero"><div class="ix-hero__inner">
  <p class="caption">نموذج تدريبي · المرحلة الأولى: تصميم الواجهات (UI-01..UI-15)</p>
  <h1>شكوى واحدة، أحد عشر طرفاً، <em>ومسار واحد يراه الجميع</em></h1>
  <p>نموذج أولي قابل للنقر يتبع شكوى أحمد <span class="ref" style="color:#fff">CMP-2026-00417</span> ضد مشغّل تجريبي (مدى للاتصالات): فاتورة 500 ر.س بدل 150 ر.س. كل شاشة تخدم حالة استخدام وحالة محددة من مسار الشكوى، وتعرض الإجراءات المسموحة في تلك الحالة فقط.</p>
  <ul class="ix-stats"><li><b>{len(metas)}</b><span>شاشة</span></li><li><b>11</b><span>دوراً</span></li><li><b>{len(JOURNEY)}</b><span>خطوة في رحلة أحمد</span></li><li><b>3</b><span>بوابات بنظام تصميم واحد</span></li></ul>
  <div class="ix-cta"><a class="pri" href="{JOURNEY[0][0]}">ابدأ رحلة أحمد</a><a class="sec" href="../ecosystem-vision.html">المقترح والرؤية المنظومية</a></div>
</div></div>
<div class="container">
  <section class="card"><h2>خريطة الرحلة: من يتصرف، ومتى</h2>
  <p class="muted">كل صف طرف، وكل عمود مرحلة. الأرقام ترتيب الخطوات، واضغط أي خطوة لفتح شاشتها، ثم اتبع "التالي في الرحلة" في الشريط العلوي. التبرير الكامل في <a href="../04-wireframes.md">docs/04-wireframes.md</a>.</p>
  <div class="lane-wrap"><div class="lanes">{head}{rows}</div></div></section>
  {''.join(groups)}
</div>"""
    meta = {"id": "INDEX", "title": "فهرس الشاشات", "role": "public", "layout": "public", "file": "index.html", "body": body}
    return page(meta, hj)


def main():
    metas = [parse(p) for p in sorted(PAGES.glob("*.html"))]
    dates = set()
    for m in metas:
        dates.update(re.findall(r"\{\{(?:d|dw|h):([0-9-]+)\}\}", m["body"]))
    hj = hijri_map(dates)
    for m in metas:
        (OUT / m["file"]).write_text(page(m, hj), encoding="utf-8")
    (OUT / "index.html").write_text(build_index(metas, hj), encoding="utf-8")
    screens = [{"file": m["file"], "id": m["id"], "title": m["title"], "role": m["role"],
                "mobile": m["role"] in ("beneficiary", "public")} for m in metas]
    (SRC / "screens.json").write_text(json.dumps(screens, ensure_ascii=False, indent=1), encoding="utf-8")
    missing = [f for f, *_ in JOURNEY if not (OUT / f).exists()]
    print(f"built {len(metas)} pages + index; journey files missing: {missing}")


if __name__ == "__main__":
    main()
