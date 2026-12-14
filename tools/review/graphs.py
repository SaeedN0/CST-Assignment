"""Generate the review graphs from docs/review/model.yaml (never drawn by hand).

Outputs (docs/review/graphs/):
  1-journey.mmd/.svg        swimlane of the complaint's progression (Ahmed's path + alternatives)
  2-state-machine.mmd/.svg  states with owner and SLA, timeout transitions dashed
  3-permissions.svg/.md     heatmap role x state (number of allowed actions) + full matrix
  4-escalation.mmd/.svg     escalation ladder (80% alert, 100% escalation, recipient)
  5-navigation.mmd          screen navigation from the real links in the built prototype
  6-traceability.mmd/.md    requirement -> screen -> transition
  graphs.md                 all Mermaid sources in one page (renders on GitHub)

Usage: python3 tools/review/graphs.py
"""
from __future__ import annotations

import html
import re
from collections import Counter, defaultdict
from pathlib import Path

import cmsmodel

ROOT = cmsmodel.ROOT
OUT = ROOT / "docs" / "review" / "graphs"
PROTO = ROOT / "docs" / "04-wireframes"

# Presentation only: short Arabic labels for actions (the model keeps English ids)
ACTION_AR = {
    "submit": "يرسل الشكوى", "open_triage": "يفتحها للفرز", "receive": "استلام تلقائي",
    "request_completion": "يطلب استكمالاً", "provide_completion": "يستكمل", "completion_timeout": "انتهاء مهلة الاستكمال",
    "close_at_triage": "إغلاق مسبب", "refer": "يحيل لمقدم الخدمة", "assign_team": "إسناد مباشر للفريق",
    "withdraw": "يسحب", "respond_referral": "يرد على الإحالة", "referral_timeout": "لا رد خلال 5 أيام",
    "accept_response": "يقبل الرد", "reject_response": "يرفض الرد", "evaluation_timeout": "لا تقييم: قبول ضمني",
    "assign_researcher": "يسند لباحث", "start_study": "الباحث يبدأ", "open_request": "يطلب إفادة/إيضاحاً",
    "respond_request": "يرد على الطلب", "request_timeout": "انتهاء مهلة الطلب", "submit_result": "يرفع النتيجة",
    "approve_result": "يعتمد النتيجة", "return_result": "يعيد للباحث", "return_for_study": "يطلب دراسة إضافية",
    "record_decision": "يسجل القرار", "start_implementation": "قرار بإجراء", "close_no_action": "قرار بلا إجراء",
    "close_implemented": "يتحقق ويغلق", "close_non_compliance": "إغلاق لعدم الالتزام",
    "refer_to_committee": "يرفعها للجنة",
}
LANES = [("beneficiary", "المستفيد"), ("system", "النظام والآلة"), ("triage", "موظف الفرز"),
         ("lead", "رئيس الفريق"), ("researcher", "الباحث"), ("dept", "الإدارة الداخلية"),
         ("provider", "مقدم الخدمة"), ("committee", "اللجنة")]
LANE_OF = {"ai": "system", "system": "system", "delegate": "committee", "manager": "lead"}

# Design tokens (docs/04-wireframes/assets/cms.css)
INK, INK2, MUTED, BORDER, CANVAS = "#17212B", "#3D4955", "#5A6672", "#CBD3DA", "#F5F6FA"
VIOLET, VIOLET_TINT, ACCENT, ACCENT_TINT = "#5E1AD5", "#F0EAFC", "#0A6B75", "#E3F3F4"
WARN, WARN_TINT, DANGER, DANGER_TINT, OK, OK_TINT = "#7A4F00", "#FFF3D6", "#B3261E", "#FCEBEA", "#1B6E3F", "#E6F3EB"
FONT = "'Plex Arabic','Noto Sans Arabic',Tahoma,sans-serif"


def esc(s):
    return html.escape(str(s), quote=True)


def svg_open(w, h, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="{FONT}" direction="rtl" role="img" aria-label="{esc(title)}">',
            f'<title>{esc(title)}</title>', f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>',
            f'<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker>'
            f'<marker id="arrv" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{VIOLET}"/></marker></defs>']


def sla_text(st):
    s = st.sla
    if not s:
        return ""
    if "days" in s:
        return f"{s['days']} يوم عمل"
    if "days_by_complexity" in s:
        d = s["days_by_complexity"]
        return f"{d['simple']}/{d['medium']}/{d['complex']} يوم"
    return "حسب القرار"


def owner_ar(m, st):
    o = st.owner
    if isinstance(o, list):
        return " أو ".join(m.roles[x]["label"] for x in o)
    return m.roles.get(o, {}).get("label", "") if o else ""


def mid(s):
    return re.sub(r"\W", "_", s)


# ----------------------------------------------------------------------------- 1. journey
def journey(m):
    by_id = {t.id: t for t in m.transitions}
    main = [by_id[i] for i in m.raw["journey"]["main"]]
    main_ids = {t.id for t in main}
    # Mermaid: swimlanes as subgraphs, main path bold, alternatives dotted
    lines = ["flowchart RL"]
    nodes = defaultdict(list)
    for t in m.transitions:
        lane = LANE_OF.get(t.actor, t.actor)
        nodes[lane].append(t)
    for lane, label in LANES:
        lines.append(f'  subgraph L_{lane}["{label}"]')
        lines.append("    direction RL")
        for t in nodes.get(lane, []):
            txt = f"{ACTION_AR.get(t.action, t.action)}<br/><small>→ {m.states[t.dst].label}</small>"
            shape = ('(["', '"])') if t.id in main_ids else ('["', '"]')
            lines.append(f"    {t.id}{shape[0]}{txt}{shape[1]}")
        if lane == "system":
            lines.append('    AI{{"اقتراح التصنيف (آلي)<br/><small>لا يغيّر الحالة · يحتاج موافقة A-18</small>"}}')
        lines.append("  end")
    for a, b in zip(main, main[1:]):
        lines.append(f"  {a.id} ==> {b.id}")
    lines.append("  AI -.-> T07")
    for t in m.transitions:
        if t.id in main_ids:
            continue
        prev = [x for x in m.transitions if x.dst == t.src and x.id in main_ids]
        if prev:
            lines.append(f"  {prev[0].id} -.-> {t.id}")
    lines += [f"  classDef main fill:{VIOLET_TINT},stroke:{VIOLET},color:{INK}",
              f"  classDef ai fill:{ACCENT_TINT},stroke:{ACCENT},stroke-dasharray:4,color:{INK}",
              f"  class {','.join(t.id for t in main)} main", "  class AI ai"]
    mmd = "\n".join(lines)

    # SVG: time flows right-to-left (reading direction), one column per step of Ahmed's story
    col_w, lane_h, head, right_pad, left_pad = 128, 74, 108, 150, 20
    n = len(main) + 1
    W = right_pad + n * col_w + left_pad
    H = head + len(LANES) * lane_h + 70
    out = svg_open(W, H, "التدرج: رحلة شكوى أحمد CMP-2026-00417 عبر الأطراف")
    out.append(f'<text x="{W - 20}" y="28" font-size="17" font-weight="700" fill="{INK}" text-anchor="start">'
               f'التدرج: رحلة الشكوى من التقديم إلى الإغلاق (القصة المرجعية CMP-2026-00417)</text>')
    out.append(f'<text x="{W - 20}" y="48" font-size="12" fill="{MUTED}" text-anchor="start">'
               f'مولّد من docs/review/model.yaml · الزمن يسير من اليمين لليسار · الشريط العلوي = ما يراه المستفيد (المراحل الخمس A-28) · الجرس = إشعار للمستفيد</text>')
    lane_y = {lane: head + i * lane_h for i, (lane, _) in enumerate(LANES)}
    for i, (lane, label) in enumerate(LANES):
        y = lane_y[lane]
        out.append(f'<rect x="0" y="{y}" width="{W}" height="{lane_h}" fill="{CANVAS if i % 2 else "#FFFFFF"}"/>')
        out.append(f'<text x="{W - 14}" y="{y + lane_h / 2 + 5}" font-size="13" font-weight="700" fill="{INK2}" text-anchor="start">{label}</text>')
    out.append(f'<line x1="{W - right_pad + 6}" y1="{head}" x2="{W - right_pad + 6}" y2="{head + len(LANES) * lane_h}" stroke="{BORDER}"/>')

    def cx(i):
        return W - right_pad - col_w * i - col_w / 2

    # beneficiary stage band
    stages = m.raw["stages"]
    seg_start, cur = 0, None
    seq = [m.states[t.dst].beneficiary.get("stage") for t in main]
    bands = []
    for i, sg in enumerate(seq + [None]):
        if sg != cur:
            if cur is not None:
                bands.append((seg_start, i - 1, cur))
            cur, seg_start = sg, i
    stage_fill = {"received": "#ECEEFF", "provider": WARN_TINT, "evaluation": "#FFF3D6", "study": VIOLET_TINT, "closed": OK_TINT}
    for a, b, sg in bands:
        x1, x2 = cx(b) - col_w / 2 + 2, cx(a) + col_w / 2 - 2
        out.append(f'<rect x="{x1}" y="62" width="{x2 - x1}" height="34" rx="6" fill="{stage_fill.get(sg, CANVAS)}" stroke="{BORDER}">'
                   f'<title>{esc(stages.get(sg, ""))}</title></rect>')
        out.append(f'<text x="{(x1 + x2) / 2}" y="84" font-size="12.5" font-weight="700" fill="{INK}" text-anchor="middle">{esc(stages.get(sg, ""))}</text>')
    prev = None
    for i, t in enumerate(main):
        lane = LANE_OF.get(t.actor, t.actor)
        x, y = cx(i), lane_y[lane] + lane_h / 2
        if prev:
            px, py = prev
            out.append(f'<path d="M{px - 58},{py} C{px - 70},{py} {x + 70},{y} {x + 58},{y}" fill="none" stroke="{VIOLET}" stroke-width="2" marker-end="url(#arrv)"/>')
        st = m.states[t.dst]
        tip = f"{t.id}: {ACTION_AR.get(t.action, t.action)} → {st.label} · الحدث {t.event} · المالك {owner_ar(m, st)} · المهلة {sla_text(st) or '—'}"
        out.append(f'<g><title>{esc(tip)}</title><rect x="{x - 58}" y="{y - 25}" width="116" height="50" rx="8" fill="#FFFFFF" stroke="{VIOLET}" stroke-width="1.5"/>')
        out.append(f'<text x="{x}" y="{y - 6}" font-size="11.5" font-weight="700" fill="{INK}" text-anchor="middle">{esc(ACTION_AR.get(t.action, t.action))}</text>')
        fs = 10.5 if len(st.label) <= 16 else 9
        out.append(f'<text x="{x}" y="{y + 11}" font-size="{fs}" fill="{MUTED}" text-anchor="middle">→ {esc(st.label)}</text></g>')
        out.append(f'<text x="{x}" y="{head - 4}" font-size="10" fill="{MUTED}" text-anchor="middle">{i + 1}</text>')
        if any(nn["to"] == "beneficiary" for nn in t.notify):
            by = lane_y["beneficiary"] + 12
            out.append(f'<g><title>إشعار للمستفيد: {esc(next(nn["template"] for nn in t.notify if nn["to"] == "beneficiary"))}</title>'
                       f'<circle cx="{x + 40}" cy="{by}" r="8" fill="{WARN_TINT}" stroke="{WARN}"/>'
                       f'<text x="{x + 40}" y="{by + 4}" font-size="10" fill="{WARN}" text-anchor="middle">🔔</text></g>')
        prev = (x, y)
        if t.id == "T07":  # the AI suggestion feeds the triage decision
            ay = lane_y["system"] + lane_h / 2
            out.append(f'<g><title>اقتراح التصنيف آلي: لا يغيّر الحالة، ويعتمده موظف الفرز (A-18)</title>'
                       f'<rect x="{x - 52}" y="{ay - 22}" width="104" height="44" rx="8" fill="{ACCENT_TINT}" stroke="{ACCENT}" stroke-dasharray="4 3"/>'
                       f'<text x="{x}" y="{ay - 3}" font-size="11" font-weight="700" fill="{ACCENT}" text-anchor="middle">اقتراح آلي</text>'
                       f'<text x="{x}" y="{ay + 12}" font-size="10" fill="{ACCENT}" text-anchor="middle">يحتاج موافقة</text></g>')
            out.append(f'<line x1="{x}" y1="{ay + 22}" x2="{x}" y2="{lane_y["triage"] + lane_h / 2 - 26}" stroke="{ACCENT}" stroke-dasharray="4 3" marker-end="url(#arr)"/>')
    # legend + alternatives count
    alts = len(m.transitions) - len(main)
    ly = H - 34
    out.append(f'<text x="{W - 20}" y="{ly}" font-size="12" fill="{INK2}" text-anchor="start">'
               f'المسار الرئيسي {len(main)} انتقالاً بالبنفسجي. المسارات البديلة ({alts} انتقالاً: سحب، إغلاق مسبب، قبول، لا رد، إعادة، عدم التزام...) في مخطط Mermaid المرافق \u20661-journey.mmd\u2069</text>')
    out.append("</svg>")
    return mmd, "\n".join(out)


# ----------------------------------------------------------------------------- 2. state machine
STATE_POS = {  # layout grid (col from right, row) - edges come from the model
    "draft": (0, 0), "submitted": (1, 0), "triage": (2, 0), "referred": (3, 0), "awaiting_evaluation": (4, 0),
    "withdrawn": (1, 1), "awaiting_completion": (2, 1), "assigned": (4, 1),
    "closed": (2, 2), "in_study": (4, 2), "awaiting_info": (5, 1.3), "at_delegate": (3, 2.1),
    "implementation": (1, 3), "decision_issued": (2, 3), "at_committee": (3, 3), "pending_approval": (4, 3),
}


def state_machine(m):
    lines = ["stateDiagram-v2", "  direction LR"]
    for s in m.states.values():
        extra = []
        if not s.terminal and not s.transient and not s.pre_submission:
            extra.append(f"{owner_ar(m, s)} · {sla_text(s)}")
        if s.transient:
            extra.append("عابرة")
        label = s.label + ("<br/>" + "<br/>".join(extra) if extra else "")
        lines.append(f'  state "{label}" as {s.id}')
    lines.append("  [*] --> draft")
    for t in m.transitions:
        if t.src == t.dst:
            continue
        lab = ACTION_AR.get(t.action, t.action)
        if t.trigger == "timer":
            lab = "⏱ " + lab
        if t.limit:
            lab += f" (≤{t.limit['max']})"
        lines.append(f"  {t.src} --> {t.dst}: {lab}")
    for s in m.terminal_states():
        lines.append(f"  {s} --> [*]")
    mmd = "\n".join(lines)

    cw, rh, bw, bh, top, side = 262, 170, 172, 62, 80, 30
    W = side * 2 + 6 * cw
    H = top + 4 * rh + 60
    out = svg_open(W, H, "آلة حالات الشكوى مع المالك والمهلة وانتقالات انتهاء المهلة")
    out.append(f'<text x="{W - 20}" y="30" font-size="17" font-weight="700" fill="{INK}" text-anchor="start">آلة حالات الشكوى (مولّدة من النموذج)</text>')
    out.append(f'<text x="{W - 20}" y="50" font-size="12" fill="{MUTED}" text-anchor="start">الخط المتصل = إجراء بشري · المتقطع الأحمر = انتهاء مهلة (مؤقت) · المنقّط الرمادي = تلقائي · (≤n) = حد الحلقة · الانتقالات داخل الحالة نفسها غير مرسومة</text>')

    def pos(s):
        c, r = STATE_POS.get(s, (5, 3))
        return W - side - c * cw - cw / 2, top + r * rh + rh / 2

    def clip(x, y, ux, uy):
        tx = (bw / 2 + 4) / abs(ux) if ux else 1e9
        ty = (bh / 2 + 4) / abs(uy) if uy else 1e9
        f = min(tx, ty)
        return x + ux * f, y + uy * f

    groups = defaultdict(list)   # one drawn edge per (src, dst, kind); labels merged
    for t in m.transitions:
        if t.src != t.dst:
            groups[(t.src, t.dst, t.trigger)].append(t)
    pair_count = Counter()
    for (src, dst, kind), ts in groups.items():
        (x1, y1), (x2, y2) = pos(src), pos(dst)
        k = tuple(sorted((src, dst)))
        pair_count[k] += 1
        bend = (18 + 22 * (pair_count[k] - 1)) * (1 if src < dst else -1)
        dx, dy = x2 - x1, y2 - y1
        L = max((dx * dx + dy * dy) ** 0.5, 1)
        ux, uy = dx / L, dy / L
        sx, sy = clip(x1, y1, ux, uy)
        ex, ey = clip(x2, y2, -ux, -uy)
        mx, my = (sx + ex) / 2 - uy * bend, (sy + ey) / 2 + ux * bend
        color, dash = INK2, ""
        if kind == "timer":
            color, dash = DANGER, ' stroke-dasharray="6 4"'
        elif kind == "auto":
            color, dash = MUTED, ' stroke-dasharray="2 3"'
        labs = []
        for t in ts:
            lb = ACTION_AR.get(t.action, t.action) + (f" ≤{t.limit['max']}" if t.limit else "")
            if lb not in labs:
                labs.append(lb)
        lab = " / ".join(labs)
        tip = " | ".join(f"{t.id} {m.roles[t.actor]['label']}: {ACTION_AR.get(t.action, t.action)} ({t.event})" for t in ts)
        lx, ly = (sx + 2 * mx + ex) / 4, (sy + 2 * my + ey) / 4
        if abs(uy) < 0.3:   # short horizontal hop: put the label above/below the line, not on the boxes
            ly += -16 if bend > 0 else 18
        out.append(f'<g><title>{esc(tip)}</title>'
                   f'<path d="M{sx:.0f},{sy:.0f} Q{mx:.0f},{my:.0f} {ex:.0f},{ey:.0f}" fill="none" stroke="{color}" stroke-width="1.3"{dash} marker-end="url(#arr)"/>'
                   f'<text x="{lx:.0f}" y="{ly + 4:.0f}" font-size="10" fill="{color}" text-anchor="middle" '
                   f'paint-order="stroke" stroke="#FFFFFF" stroke-width="4" stroke-linejoin="round">{esc(lab)}</text></g>')
    for s in m.states.values():
        x, y = pos(s.id)
        fill, stroke = "#FFFFFF", VIOLET
        if s.terminal:
            fill, stroke = OK_TINT, OK
        elif s.transient:
            fill, stroke = CANVAS, MUTED
        elif s.owner in ("beneficiary", "provider"):
            fill = WARN_TINT
        tip = f"{s.label} · المالك {owner_ar(m, s) or '—'} · المهلة {sla_text(s) or '—'} · عند الانتهاء {(s.on_timeout or {}).get('type', '—')}"
        out.append(f'<g><title>{esc(tip)}</title><rect x="{x - bw / 2}" y="{y - bh / 2}" width="{bw}" height="{bh}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        out.append(f'<text x="{x}" y="{y - 6}" font-size="13" font-weight="700" fill="{INK}" text-anchor="middle">{esc(s.label)}</text>')
        sub = "" if s.terminal else (f"{owner_ar(m, s)} · {sla_text(s)}" if sla_text(s) else owner_ar(m, s))
        if sub:
            out.append(f'<text x="{x}" y="{y + 14}" font-size="10.5" fill="{MUTED}" text-anchor="middle">{esc(sub)}</text>')
        out.append("</g>")
    out.append(f'<text x="{W - 20}" y="{H - 18}" font-size="11" fill="{MUTED}" text-anchor="start">الخلفية الكهرمانية = الحالة بيد طرف خارجي (المستفيد أو مقدم الخدمة) · الخضراء = نهائية</text>')
    out.append("</svg>")
    return mmd, "\n".join(out)


# ----------------------------------------------------------------------------- 3. permissions heatmap
ROLE_ORDER = ["beneficiary", "provider", "triage", "lead", "researcher", "dept", "committee", "delegate", "manager", "exec", "admin", "ai", "system"]


def permissions(m):
    states = [s for s in m.states if not m.states[s].transient]
    acc = m.raw["access"]
    grid = {}
    for r in ROLE_ORDER:
        for s in states:
            acts = sorted(m.actions_for(r, s))
            a = acc.get(r, {"states": []})["states"]
            can_see = a == "all" or s in a or r in ("ai", "system")
            grid[(r, s)] = (acts, can_see)
    mx = max(len(v[0]) for v in grid.values()) or 1
    ramp = ["#F0EAFC", "#D9C8F6", "#B99BEE", "#9160E3", "#5E1AD5"]

    def color(n):
        return ramp[min(len(ramp) - 1, round((n / mx) * (len(ramp) - 1)))] if n else "#FFFFFF"

    cw, ch, lw, top = 64, 34, 150, 200
    W = lw + cw * len(states) + 30
    H = top + ch * len(ROLE_ORDER) + 90
    out = svg_open(W, H, "مصفوفة الصلاحيات: الدور × الحالة (عدد الإجراءات المسموحة)")
    out.append(f'<text x="{W - 16}" y="28" font-size="17" font-weight="700" fill="{INK}" text-anchor="start">مصفوفة الصلاحيات: الدور × الحالة × الإجراء</text>')
    out.append(f'<text x="{W - 16}" y="48" font-size="12" fill="{MUTED}" text-anchor="start">الرقم = عدد الإجراءات المسموحة (مرّر المؤشر لرؤيتها) · "عرض" = يطّلع بلا إجراء · "—" = لا وصول (NFR-04)</text>')
    for j, s in enumerate(states):
        x = W - lw - 16 - j * cw - cw / 2
        out.append(f'<text transform="translate({x + 6},{top - 8}) rotate(-50)" direction="ltr" font-size="11" fill="{INK2}" text-anchor="start">{esc(m.states[s].label)}</text>')
    for i, r in enumerate(ROLE_ORDER):
        y = top + i * ch
        out.append(f'<text x="{W - 16}" y="{y + ch / 2 + 4}" font-size="12" font-weight="700" fill="{INK2}" text-anchor="start">{esc(m.roles[r]["label"])}</text>')
        for j, s in enumerate(states):
            x = W - lw - 16 - (j + 1) * cw
            acts, see = grid[(r, s)]
            n = len(acts)
            fill = color(n) if n else ("#F8F9FA" if see else "#FFFFFF")
            txt = str(n) if n else ("عرض" if see and r not in ("ai", "system") else "—")
            tc = "#FFFFFF" if n and color(n) in ramp[3:] else (INK if n else MUTED)
            tip = f"{m.roles[r]['label']} في {m.states[s].label}: " + ("، ".join(acts) if acts else ("اطلاع فقط" if see else "لا وصول"))
            out.append(f'<g><title>{esc(tip)}</title><rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="4" fill="{fill}" stroke="{BORDER}" stroke-width="0.6"/>'
                       f'<text x="{x + cw / 2}" y="{y + ch / 2 + 4}" font-size="{12 if n else 10}" font-weight="{700 if n else 400}" fill="{tc}" text-anchor="middle">{txt}</text></g>')
    ly = top + ch * len(ROLE_ORDER) + 30
    out.append(f'<text x="{W - 16}" y="{ly}" font-size="11" fill="{INK2}" text-anchor="start">المقياس: لون واحد متدرج (بنفسجي الهوية) من إجراء واحد إلى {mx} إجراءات، والرقم مكتوب دائماً (لا يُعتمد على اللون وحده).</text>')
    for k, c in enumerate(ramp):
        out.append(f'<rect x="{W - 16 - 30 * (k + 1)}" y="{ly + 12}" width="28" height="14" fill="{c}" stroke="{BORDER}" stroke-width="0.6"/>')
    out.append("</svg>")
    # markdown matrix with action names
    md = ["| الدور \\ الحالة | " + " | ".join(m.states[s].label for s in states) + " |",
          "|---|" + "---|" * len(states)]
    for r in ROLE_ORDER:
        cells = []
        for s in states:
            acts, see = grid[(r, s)]
            cells.append("<br>".join(f"`{a}`" for a in acts) if acts else ("عرض" if see and r not in ("ai", "system") else "—"))
        md.append(f"| {m.roles[r]['label']} | " + " | ".join(cells) + " |")
    return "\n".join(out), "\n".join(md)


# ----------------------------------------------------------------------------- 4. escalation ladder
def escalation(m):
    rows = []
    for s in m.states.values():
        if s.terminal or s.transient or s.pre_submission:
            continue
        to = s.on_timeout or {}
        if to.get("type") == "transition":
            t = next(t for t in m.transitions if t.id == to["transition"])
            then = f"تلقائي: {ACTION_AR.get(t.action, t.action)} ← {m.states[t.dst].label}"
            who = "النظام"
        elif to.get("type") == "escalate":
            who = m.roles.get(to["to"], {}).get("label", to["to"])
            acts = {"reassign": "إعادة إسناد موظف الفرز", "reassign_escalated": "يعتمد اقتراح الآلة ويعيد الإسناد",
                    "follow_up_committee": "متابعة مع رئيس اللجنة (بلا سحب)"}
            then = ("تنبيه للعلم" if to.get("informational") else "يتدخل: " + acts.get(to.get("can_act"), "إعادة إسناد أو متابعة"))
            if to.get("ai"):
                who += " + اقتراح آلي"
            if to.get("then"):
                then += f" · بعد {to['then']['after_days']} يوم: {m.roles[to['then']['to']]['label']}"
            if to.get("enables"):
                then += " · يتاح الإغلاق لعدم الالتزام"
        else:
            who, then = "—", "لا شيء (فجوة)"
        rows.append((s, who, then, to.get("reminder")))
    lines = ["flowchart RL"]
    for s, who, then, rem in rows:
        i = s.id
        lines.append(f'  {i}["{s.label}<br/><small>{owner_ar(m, s)} · {sla_text(s)}</small>"] --> {i}_80(["80%: تنبيه {owner_ar(m, s)}"])')
        lines.append(f'  {i}_80 --> {i}_100{{{{"100%: {who}"}}}} --> {i}_then["{then}"]')
    mmd = "\n".join(lines)

    rh, top = 46, 100
    W, H = 1240, top + rh * len(rows) + 40
    cols = [("الحالة", 1220), ("المالك · المهلة", 1020), ("عند 80%", 802), ("عند 100% يصل إلى", 595), ("ثم", 360)]
    out = svg_open(W, H, "سلّم التصعيد لكل حالة: 80% تنبيه، 100% تصعيد")
    out.append(f'<text x="{W - 20}" y="30" font-size="17" font-weight="700" fill="{INK}" text-anchor="start">سلّم التصعيد (A-06، A-43، A-48)</text>')
    out.append(f'<text x="{W - 20}" y="50" font-size="12" fill="{MUTED}" text-anchor="start">لكل حالة نشطة: من يُنبَّه عند 80% من المهلة، ومن يصله التصعيد عند 100%، وماذا يحدث. مولّد من on_timeout في النموذج</text>')
    for label, x in cols:
        out.append(f'<text x="{x}" y="{top - 14}" font-size="12" font-weight="700" fill="{INK2}" text-anchor="start">{label}</text>')
    for i, (s, who, then, rem) in enumerate(rows):
        y = top + i * rh
        out.append(f'<rect x="10" y="{y}" width="{W - 20}" height="{rh - 6}" rx="6" fill="{CANVAS if i % 2 else "#FFFFFF"}" stroke="{BORDER}" stroke-width="0.6"/>')
        cy = y + rh / 2 + 1
        out.append(f'<text x="1220" y="{cy}" font-size="12.5" font-weight="700" fill="{INK}" text-anchor="start">{esc(s.label)}</text>')
        out.append(f'<text x="1020" y="{cy}" font-size="12" fill="{INK2}" text-anchor="start">{esc(owner_ar(m, s))} · {esc(sla_text(s))}</text>')
        remtxt = "" if not rem else (" + تذكير قبل يوم" if s.owner == "beneficiary" else " + تذكير المستفيد")
        out.append(f'<rect x="612" y="{y + 7}" width="200" height="26" rx="13" fill="{WARN_TINT}" stroke="{WARN}" stroke-width="0.8"/>'
                   f'<text x="802" y="{cy}" font-size="11.5" fill="{WARN}" text-anchor="start">تنبيه {esc(owner_ar(m, s))}{remtxt}</text>')
        crit = "مدير الإدارة" in who
        out.append(f'<rect x="380" y="{y + 7}" width="225" height="26" rx="13" fill="{DANGER_TINT}" stroke="{DANGER}" stroke-width="0.8"/>'
                   f'<text x="595" y="{cy}" font-size="11.5" fill="{DANGER}" text-anchor="start">{esc(who)}{" ⚑" if crit else ""}</text>')
        out.append(f'<text x="360" y="{cy}" font-size="11.5" fill="{INK2}" text-anchor="start">{esc(then)}</text>')
    out.append("</svg>")
    return mmd, "\n".join(out)


# ----------------------------------------------------------------------------- 5. navigation
def navigation(m):
    files = {sc["file"]: sid for sid, sc in m.screens.items()}
    roles = {sid: sc["role"] for sid, sc in m.screens.items()}
    edges = set()
    for f, sid in files.items():
        t = (PROTO / f).read_text(encoding="utf-8")
        t = re.sub(r'<header class="app-header".*?</header>', "", t, flags=re.S)
        t = re.sub(r'<div class="proto-bar".*?</div>', "", t, flags=re.S)
        t = re.sub(r'<aside class="sidebar".*?</aside>', "", t, flags=re.S)
        t = re.sub(r'<nav class="side-nav".*?</nav>', "", t, flags=re.S)
        for href in re.findall(r'href="([^"#]+\.html)', t):
            if href in files and files[href] != sid:
                edges.add((sid, files[href]))
    lines = ["flowchart RL"]
    for r in ["public", "beneficiary", "triage", "lead", "researcher", "provider", "dept", "committee", "exec", "admin", "system"]:
        ids = [sid for sid in m.screens if roles[sid] == r]
        if not ids:
            continue
        lines.append(f'  subgraph G_{r}["{m.roles[r]["label"]}"]')
        for sid in ids:
            lines.append(f'    {mid(sid)}["{sid}"]')
        lines.append("  end")
    for a, b in sorted(edges):
        lines.append(f"  {mid(a)} --> {mid(b)}")
    incoming = Counter(b for _, b in edges)
    outgoing = Counter(a for a, _ in edges)
    stats = {"edges": len(edges),
             "no_incoming": sorted(s for s in m.screens if not incoming[s]),
             "no_outgoing": sorted(s for s in m.screens if not outgoing[s]),
             "cross_role": sorted(f"{a}→{b}" for a, b in edges if roles[a] != roles[b] and "public" not in (roles[a], roles[b]))}
    return "\n".join(lines), stats


# ----------------------------------------------------------------------------- 6. traceability
def traceability(m, srs_reqs):
    by_req_screens = defaultdict(set)
    for sid, sc in m.screens.items():
        for r in sc.get("reqs", []):
            by_req_screens["FR-" + r].add(sid)
    lines = ["flowchart LR"]
    md = ["| المتطلب | الأولوية | الشاشات | الانتقالات / الإجراءات في النموذج |", "|---|---|---|---|"]
    trans_screen = defaultdict(set)
    for sid, sc in m.screens.items():
        for a in list(sc.get("actions") or {}) + list(sc.get("locked") or {}):
            for t in m.transitions:
                if t.action == a:
                    trans_screen[t.id].add(sid)
    for req in sorted(set(srs_reqs)):
        link = m.requirements.get(req, {})
        ts = link.get("transitions", [])
        acts = link.get("actions", [])
        scr = sorted(by_req_screens.get(req, []))
        extra = link.get("all_transitions")
        md.append(f"| {req} | {srs_reqs[req]} | {', '.join(scr) or '—'} | "
                  f"{', '.join(ts + [f'`{a}`' for a in acts]) or ('كل الانتقالات (' + extra + ')' if extra else '—')} |")
        if ts:
            lines.append(f'  {mid(req)}(["{req}"])')
            for sid in scr:
                lines.append(f"  {mid(req)} --> S_{mid(sid)}[{sid}]")
            for t in ts:
                tt = next(x for x in m.transitions if x.id == t)
                lines.append(f'  T_{t}["{t}: {ACTION_AR.get(tt.action, tt.action)}"]')
                linked = [s for s in scr if s in trans_screen[t]]
                if linked:
                    for s in linked:
                        lines.append(f"  S_{mid(s)} --> T_{t}")
                else:
                    lines.append(f"  {mid(req)} -.-> T_{t}")
    return "\n".join(lines), "\n".join(md)


def catalogue(m):
    """7. One row per state: the full logic of the flow, generated from the model (for the manual review)."""
    clock_ar = {"triage": "الفرز", "completion": "الاستكمال", "referral": "الإحالة", "evaluation": "التقييم", "assignment": "الإسناد",
                "study": "الدراسة", "approval": "الاعتماد", "delegate": "القرار المفوّض", "committee": "اللجنة", "implementation": "التنفيذ"}
    out = ["# دليل الحالات: المنطق والتدفق لكل حالة (مولّد من النموذج)", "",
           "> لكل حالة: من يملكها، ومهلتها، وكيف تدخلها الشكوى ومن يُشعَر، وكيف تخرج، وماذا يحدث عند انتهاء المهلة، وماذا يرى المستفيد، ومن يفعل ماذا وهي فيها. لا يُعدّل يدوياً: `python3 tools/review/graphs.py`.", ""]
    for s in m.states.values():
        out.append(f"## {s.label} (`{s.id}`)")
        if s.terminal:
            out.append("حالة نهائية. " + "أسباب الإغلاق: " + "، ".join(sorted({t.raw.get('reason') or '—' for t in m.into(s.id)})))
            out.append("")
            continue
        out.append(f"- **المالك المسؤول:** {owner_ar(m, s) or '—'}" + (f" · **ينتظر:** {'، '.join(m.roles[w]['label'] for w in s.raw.get('waiting_on', []))}" if s.raw.get('waiting_on') else ""))
        out.append(f"- **المهلة:** {sla_text(s) or '—'}" + (f" (ساعة {clock_ar.get(s.sla['clock'], s.sla['clock'])})" if s.sla else "") + (" · حالة عابرة تُحسم فوراً" if s.transient else ""))
        to = s.on_timeout or {}
        if to.get("type") == "transition":
            tt = next(t for t in m.transitions if t.id == to["transition"])
            out.append(f"- **عند انتهاء المهلة:** تلقائياً {ACTION_AR.get(tt.action, tt.action)} ← {m.states[tt.dst].label}" + (" (تذكير قبلها بيوم)" if to.get("reminder") else ""))
        elif to.get("type") == "escalate":
            out.append(f"- **عند انتهاء المهلة:** تنبيه 80% للمالك، ثم تصعيد لـ{m.roles[to['to']]['label']}" + (" مع اقتراح آلي" if to.get("ai") else "")
                       + (f"، ثم {m.roles[to['then']['to']]['label']} بعد {to['then']['after_days']} يوم" if to.get("then") else ""))
        b = s.beneficiary
        if b:
            out.append(f"- **يرى المستفيد:** مرحلة «{m.raw['stages'].get(b.get('stage'), '—')}»، والخطوة التالية «{b.get('next_step', '—')}»" + (" · **مطلوب منه إجراء**" if b.get("action_required") is True else (" · مطلوب منه إن كان الطلب موجهاً له" if b.get("action_required") else "")))
        ins = m.into(s.id)
        if ins:
            out.append("- **تدخلها من:**")
            for t in ins:
                n = "، ".join(sorted({m.roles[x['to']]['label'] for x in t.notify})) or "لا أحد"
                out.append(f"  - {m.states[t.src].label} ← {ACTION_AR.get(t.action, t.action)} ({m.roles[t.actor]['label']}"
                           + (f"، بشرط `{t.guard}`" if t.guard else "") + f") · الحدث `{t.event}` · يُشعَر: {n}")
        outs = [t for t in m.out(s.id) if t.dst != s.id]
        if outs:
            out.append("- **تخرج إلى:**")
            for t in outs:
                out.append(f"  - {m.states[t.dst].label} ← {ACTION_AR.get(t.action, t.action)} ({m.roles[t.actor]['label']}"
                           + (f"، بشرط `{t.guard}`" if t.guard else "") + (f"، حد {t.limit['max']}" if t.limit else "") + ")")
        acts = []
        for r in ROLE_ORDER:
            a = sorted(x["action"] for x in m.actions if x["actor"] == r and s.id in x.get("states", []))
            if a:
                acts.append(f"{m.roles[r]['label']}: " + "، ".join(f"`{x}`" for x in a))
        if acts:
            out.append("- **إجراءات داخل الحالة:** " + " · ".join(acts))
        out.append("")
    return "\n".join(out)


def main():
    m = cmsmodel.load()
    OUT.mkdir(parents=True, exist_ok=True)
    srs = (ROOT / "docs" / "01-SRS.md").read_text(encoding="utf-8")
    srs_reqs = {mm.group(1): mm.group(2) for mm in re.finditer(r"^\| (FR-[A-Z]+-\d+) \|.*\| ([MSC]) \|$", srs, re.M)}
    j_mmd, j_svg = journey(m)
    s_mmd, s_svg = state_machine(m)
    p_svg, p_md = permissions(m)
    e_mmd, e_svg = escalation(m)
    n_mmd, n_stats = navigation(m)
    t_mmd, t_md = traceability(m, srs_reqs)
    files = {"1-journey.mmd": j_mmd, "1-journey.svg": j_svg, "2-state-machine.mmd": s_mmd, "2-state-machine.svg": s_svg,
             "3-permissions.svg": p_svg, "3-permissions.md": "# مصفوفة الصلاحيات الكاملة (مولّدة)\n\n" + p_md + "\n",
             "4-escalation.mmd": e_mmd, "4-escalation.svg": e_svg, "5-navigation.mmd": n_mmd,
             "7-state-catalogue.md": catalogue(m),
             "6-traceability.mmd": t_mmd, "6-traceability.md": "# مصفوفة التتبع: المتطلب ← الشاشة ← الانتقال (مولّدة)\n\n" + t_md + "\n"}
    for name, content in files.items():
        (OUT / name).write_text(content + ("\n" if not content.endswith("\n") else ""), encoding="utf-8")
    page = ["# مخططات المراجعة (مولّدة آلياً من `docs/review/model.yaml`)", "",
            "> لا تُعدّل يدوياً: `python3 tools/review/graphs.py`. نسخ SVG بجانب كل ملف `.mmd` في هذا المجلد.", ""]
    titles = [("1. التدرج: رحلة الشكوى عبر الأطراف (Swimlane)", j_mmd, "1-journey.svg"),
              ("2. آلة الحالات مع المالك والمهلة وانتقالات انتهاء المهلة", s_mmd, "2-state-machine.svg"),
              ("4. سلّم التصعيد", e_mmd, "4-escalation.svg"),
              ("5. التنقل بين الشاشات (من الروابط الفعلية في HTML)", n_mmd, None),
              ("6. التتبع: المتطلب ← الشاشة ← الانتقال", t_mmd, None)]
    for title, mmd, svg in titles:
        page += [f"## {title}", ""]
        if svg:
            page += [f"![{title}]({svg})", ""]
        page += ["```mermaid", mmd, "```", ""]
    page += ["## 3. مصفوفة الصلاحيات (Heatmap)", "", "![مصفوفة الصلاحيات](3-permissions.svg)", "",
             "التفصيل بأسماء الإجراءات: [3-permissions.md](3-permissions.md)", "",
             "## إحصاءات التنقل", "", f"- عدد الروابط بين الشاشات (داخل المحتوى، بلا الترويسة والقائمة): **{n_stats['edges']}**",
             f"- شاشات لا يصلها رابط من محتوى شاشة أخرى (تُفتح من القائمة أو الفهرس): {', '.join(n_stats['no_incoming']) or '—'}",
             f"- شاشات بلا رابط خارج منها في المحتوى: {', '.join(n_stats['no_outgoing']) or '—'}",
             f"- روابط تعبر بين أدوار (في النموذج الأولي فقط لمتابعة الرحلة): {len(n_stats['cross_role'])}", ""]
    (OUT / "graphs.md").write_text("\n".join(page), encoding="utf-8")
    return n_stats


if __name__ == "__main__":
    st = main()
    print("graphs written to", OUT, "| navigation edges:", st["edges"])
