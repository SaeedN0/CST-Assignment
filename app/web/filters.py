"""Jinja filters: dates (Gregorian + Umm al-Qura Hijri, A-37), SLA chips, labels."""
from datetime import date, datetime

from hijridate import Gregorian
from markupsafe import Markup, escape

from ..domain import labels
from ..domain.state_machine import MACHINE

MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
HIJRI_MONTHS = ["محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة", "رجب", "شعبان",
                "رمضان", "شوال", "ذو القعدة", "ذو الحجة"]


def _d(v) -> date | None:
    if v is None:
        return None
    return v.date() if isinstance(v, datetime) else v


def greg(v, weekday=False) -> str:
    d = _d(v)
    if not d:
        return ""
    s = f"{d.day} {MONTHS[d.month - 1]} {d.year}"
    return f"{WEEKDAYS[d.weekday()]} {s}" if weekday else s


def hijri(v) -> str:
    d = _d(v)
    if not d:
        return ""
    h = Gregorian(d.year, d.month, d.day).to_hijri()
    return f"{h.day} {HIJRI_MONTHS[h.month - 1]} {h.year}هـ"


def fulldate(v, weekday=False):
    d = _d(v)
    if not d:
        return ""
    return Markup(f'<time datetime="{d.isoformat()}">{escape(greg(d, weekday))}</time> '
                  f'<span class="hijri">({escape(hijri(d))})</span>')


def register(app):
    from ..services.sla import sla_view

    app.jinja_env.filters.update(
        greg=greg, hijri=hijri, fulldate=fulldate,
        state_label=lambda s: MACHINE.label(s) if s else "",
        action_label=lambda a: labels.ACTIONS.get(a, a),
        role_label=lambda r: labels.ROLES.get(r, r),
        decision_label=lambda t: labels.DECISION_TYPES.get(t, t or ""),
        complexity_label=lambda c: labels.COMPLEXITY.get(c, "—") if c else "—",
        closure_label=lambda r: labels.CLOSURE.get(r, r or ""),
        vis_label=lambda v: labels.VISIBILITY.get(v, v),
        sla=sla_view,
    )
    app.jinja_env.globals.update(labels=labels, MACHINE=MACHINE)
