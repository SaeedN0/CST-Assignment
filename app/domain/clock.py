"""Single source of "now" so demos and tests can pin the date (Config.CMS_TODAY)."""
from datetime import date, datetime, time

_pinned: date | None = None


def pin(day: date | str | None) -> None:
    global _pinned
    _pinned = date.fromisoformat(day) if isinstance(day, str) and day else (day or None)


def today() -> date:
    return _pinned or date.today()


def now() -> datetime:
    if _pinned:
        real = datetime.now().time()
        return datetime.combine(_pinned, real)
    return datetime.now()


def start_of(day: date) -> datetime:
    return datetime.combine(day, time(0, 0))
