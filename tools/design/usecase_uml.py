"""Generate the UML use case diagram (docs/design/diagrams/use-cases-uml.svg) from one list.

Mermaid has no UML use case diagram, so this draws the notation directly: stick-figure actors, ellipses inside
the system boundary, plain associations, and dashed «include»/«extend» dependencies. Same content as
docs/02-use-cases.md §1; change the lists below and re-run.
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[2] / "docs/design/diagrams/use-cases-uml.svg"
LEFT_UC = ["UC-01 التسجيل وتسجيل الدخول", "UC-02 تقديم شكوى", "UC-18 التحقق الآلي من البلاغ", "UC-03 متابعة الشكوى",
           "UC-04 استكمال بيانات الشكوى", "UC-17 تقييم رد مقدم الخدمة", "UC-16 الرد على الإحالة", "UC-08 الرد على طلب الإفادة",
           "UC-13 متابعة التنفيذ والإغلاق", "إرسال الإشعارات"]
RIGHT_UC = ["UC-05 فرز الشكوى وتوزيعها", "UC-06 إسناد الشكوى لباحث", "UC-07 طلب إفادة من مقدم الخدمة",
            "UC-09 طلب إيضاح داخلي والرد عليه", "UC-10 إعداد النتيجة والتوصية", "UC-11 اعتماد النتيجة ورفعها",
            "UC-12 تسجيل قرار اللجنة", "UC-20 القرار المفوّض", "UC-19 معالجة الشكوى المصعّدة", "UC-14 لوحة المؤشرات",
            "UC-15 إدارة النظام"]
LEFT_ACTORS = ["المستفيد", "مقدم الخدمة", "«نظام» نفاذ (محاكاة)", "«نظام» نظام مقدم الخدمة (محاكاة)"]
RIGHT_ACTORS = ["موظف الفرز", "رئيس الفريق", "الباحث المختص", "الإدارة الداخلية", "أمين اللجنة", "عضو لجنة مفوّض",
                "مدير الإدارة", "الإدارة العليا", "مدير النظام"]
ASSOC = {"المستفيد": ["UC-01", "UC-02", "UC-03", "UC-04", "UC-17"],
         "مقدم الخدمة": ["UC-01", "UC-16", "UC-08", "UC-13"],
         "«نظام» نفاذ (محاكاة)": ["UC-01"], "«نظام» نظام مقدم الخدمة (محاكاة)": ["UC-18"],
         "موظف الفرز": ["UC-05", "UC-04"], "رئيس الفريق": ["UC-06", "UC-11", "UC-14"],
         "الباحث المختص": ["UC-07", "UC-09", "UC-10", "UC-13"], "الإدارة الداخلية": ["UC-09"],
         "أمين اللجنة": ["UC-12"], "عضو لجنة مفوّض": ["UC-20"], "مدير الإدارة": ["UC-19", "UC-14"],
         "الإدارة العليا": ["UC-14"], "مدير النظام": ["UC-15"]}
DEPS = [("UC-02", "UC-18", "include"), ("UC-05", "UC-04", "extend"), ("UC-12", "إرسال", "include"), ("UC-20", "إرسال", "include"), ("UC-19", "إرسال", "include")]

W, ROW, TOP = 1400, 74, 90
EW, EH = 300, 46
LX, RX = 520, 880                          # ellipse centres
H = TOP + ROW * max(len(LEFT_UC), len(RIGHT_UC)) + 40


def pos():
    p = {}
    for i, u in enumerate(LEFT_UC):
        p[u.split(" ")[0] if u.startswith("UC") else "إرسال"] = (LX, TOP + 30 + i * ROW)
    for i, u in enumerate(RIGHT_UC):
        p[u.split(" ")[0]] = (RX, TOP + 30 + i * ROW)
    return p


def actor(x, y, name):
    sys = name.startswith("«")
    g = [f'<g class="actor">']
    if sys:
        g.append(f'<rect x="{x-92}" y="{y-26}" width="184" height="52" rx="4" class="sysbox"/>')
    else:
        g.append(f'<circle cx="{x}" cy="{y-26}" r="10"/><line x1="{x}" y1="{y-16}" x2="{x}" y2="{y+10}"/>'
                 f'<line x1="{x-16}" y1="{y-6}" x2="{x+16}" y2="{y-6}"/><line x1="{x}" y1="{y+10}" x2="{x-12}" y2="{y+28}"/>'
                 f'<line x1="{x}" y1="{y+10}" x2="{x+12}" y2="{y+28}"/>')
    lines = [name.replace("«نظام» ", ""), "(نظام خارجي)"] if sys else [name]
    for k, ln in enumerate(lines):
        g.append(f'<text x="{x}" y="{y + (k * 17 - 3 if sys else 46)}" class="lbl">{escape(ln)}</text>')
    g.append("</g>")
    return "".join(g)


def edge_point(cx, cy, tx, ty):
    import math
    a = math.atan2(ty - cy, tx - cx)
    return cx + (EW / 2) * math.cos(a), cy + (EH / 2) * math.sin(a)


def main():
    p = pos()
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" direction="rtl" font-family="IBM Plex Sans Arabic, Tahoma, sans-serif">',
           "<style>.actor *{fill:none;stroke:#1f1a2e;stroke-width:2}.actor .lbl{fill:#1f1a2e;stroke:none}.lbl{font-size:14px;text-anchor:middle}"
           ".uc{fill:#f4effd;stroke:#5E1AD5;stroke-width:1.6}.uct{font-size:13.5px;text-anchor:middle;fill:#1f1a2e}"
           ".assoc{stroke:#6b6580;stroke-width:1.2}.dep{stroke:#5E1AD5;stroke-width:1.3;stroke-dasharray:6 4;fill:none}"
           ".dept{font-size:12px;fill:#5E1AD5;text-anchor:middle}.bound{fill:#fff;stroke:#1f1a2e;stroke-width:1.5}"
           ".title{font-size:16px;font-weight:700;text-anchor:middle}.sysbox{fill:#fff!important}</style>",
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
           '<path d="M0,0 L10,5 L0,10 z" fill="#5E1AD5"/></marker></defs>',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           f'<rect x="340" y="40" width="720" height="{H-60}" class="bound"/>',
           f'<text x="700" y="66" class="title">نظام إدارة شكاوى المستفيدين (نموذج تدريبي)</text>']
    actors = {}
    # external actors on the right, each next to its use cases
    for a, y in zip(LEFT_ACTORS, (250, 610, 110, 380)):
        actors[a] = (1250, y)
    for i, a in enumerate(RIGHT_ACTORS):
        actors[a] = (150, 110 + i * ((H - 170) // (len(RIGHT_ACTORS) - 1)))
    # RTL page: external actors on the right, internal on the left; swap the ellipse columns to match
    q = {k: (1400 - x, y) for k, (x, y) in p.items()}
    for a, ucs in ASSOC.items():
        ax, ay = actors[a]
        for u in ucs:
            ux, uy = q[u]
            ex, ey = edge_point(ux, uy, ax, ay)
            out.append(f'<line x1="{ax + (-(92 if a.startswith("«") else 20) if ax > 700 else 20)}" y1="{ay}" x2="{ex:.0f}" y2="{ey:.0f}" class="assoc"/>')
    for s, t, kind in DEPS:
        (sx, sy), (tx, ty) = q[s], q[t]
        x1, y1 = edge_point(sx, sy, tx, ty)
        x2, y2 = edge_point(tx, ty, sx, sy)
        out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" class="dep" marker-end="url(#arr)"/>')
        out.append(f'<text x="{(x1+x2)/2:.0f}" y="{(y1+y2)/2 - 4:.0f}" class="dept">«{kind}»</text>')
    for u in LEFT_UC + RIGHT_UC:
        key = u.split(" ")[0] if u.startswith("UC") else "إرسال"
        x, y = q[key]
        out.append(f'<ellipse cx="{x}" cy="{y}" rx="{EW/2}" ry="{EH/2}" class="uc"/><text x="{x}" y="{y+5}" class="uct">{escape(u)}</text>')
    for a, (x, y) in actors.items():
        out.append(actor(x, y, a))
    out.append("</svg>")
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
