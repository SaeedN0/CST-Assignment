"""Business calendar (A-33): Sunday-Thursday workdays, holidays skipped, deadlines counted in workdays."""
from datetime import date, datetime

from app.domain.calendar import BusinessCalendar

SUN = date(2026, 10, 11)        # a Sunday


def test_weekend_is_friday_saturday():
    cal = BusinessCalendar()
    assert [cal.is_workday(date(2026, 10, d)) for d in range(11, 18)] == [True] * 5 + [False, False]


def test_add_workdays_skips_weekend_and_holidays():
    cal = BusinessCalendar(holidays={date(2026, 10, 19)})
    assert cal.add_workdays(SUN, 5) == date(2026, 10, 18)          # Thu + weekend -> next Sunday
    assert cal.add_workdays(SUN, 6) == date(2026, 10, 20)          # Monday 19th is a holiday


def test_workdays_between_counts_only_workdays():
    cal = BusinessCalendar()
    assert cal.workdays_between(SUN, date(2026, 10, 18)) == 5
    assert cal.workdays_between(date(2026, 10, 16), date(2026, 10, 17)) == 0


def test_deadline_at_end_of_day():
    cal = BusinessCalendar()
    due = cal.deadline_at(datetime(2026, 10, 15, 9, 30), 5)
    assert due.date() == date(2026, 10, 22) and due.hour == 23


def test_pause_extends_by_paused_workdays():
    cal = BusinessCalendar()
    due = datetime(2026, 10, 22, 23, 59)
    assert cal.extend(due, date(2026, 10, 14), date(2026, 10, 18)).date() == date(2026, 10, 26)   # Thu 15 + Sun 18 lost: Thu 22 -> Mon 26
