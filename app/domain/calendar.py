"""Business-day calendar: Sunday to Thursday, minus official holidays (A-33)."""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

WORKDAYS = {6, 0, 1, 2, 3}          # Python weekday(): Mon=0 ... Sun=6  ->  Sun, Mon, Tue, Wed, Thu


@dataclass
class BusinessCalendar:
    holidays: set[date] = field(default_factory=set)

    def is_workday(self, d: date) -> bool:
        return d.weekday() in WORKDAYS and d not in self.holidays

    def add_workdays(self, start: date, n: int) -> date:
        """The n-th workday after `start` (the deadline day; the SLA ends at its end of day).

        add_workdays(Thu 15 Oct, 2) = Mon 19 Oct... see tests/unit/test_calendar.py for Ahmed's dates.
        """
        d, left = start, n
        while left > 0:
            d += timedelta(days=1)
            if self.is_workday(d):
                left -= 1
        return d

    def workdays_between(self, start: date, end: date) -> int:
        """Workdays strictly after `start` up to and including `end` (0 if end <= start)."""
        if end <= start:
            return 0
        n, d = 0, start
        while d < end:
            d += timedelta(days=1)
            if self.is_workday(d):
                n += 1
        return n

    def deadline_at(self, start: datetime, n: int) -> datetime:
        """End of the n-th workday after the start date (23:59:59)."""
        day = self.add_workdays(start.date(), n)
        return datetime.combine(day, datetime.max.time()).replace(microsecond=0)

    def extend(self, due: datetime, paused_from: date, resumed_on: date) -> datetime:
        """Push a paused deadline by the workdays that passed while paused (A-29)."""
        lost = self.workdays_between(paused_from, resumed_on)
        return self.deadline_at(due, lost) if lost else due
