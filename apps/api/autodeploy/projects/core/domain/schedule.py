"""Cron expressions with five fields, in UTC."""

from dataclasses import dataclass
from datetime import datetime, timedelta

_SHORT = {
    "@hourly": "0 * * * *",
    "@daily": "0 0 * * *",
    "@weekly": "0 0 * * 0",
    "@monthly": "0 0 1 * *",
    "@yearly": "0 0 1 1 *",
}
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAYS = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
_SEARCH_DAYS = 366 * 8  # the 29th of February can be eight years away


def _number(text: str, names: dict[str, int], low: int, high: int) -> int:
    value = names.get(text.lower())
    if value is None:
        if not (text.isascii() and text.isdigit()):
            raise ValueError(f"{text or 'nothing'} is not a number")
        value = int(text)
    if not low <= value <= high:
        raise ValueError(f"{text} is not between {low} and {high}")
    return value


def _field(text: str, low: int, high: int, names: dict[str, int]) -> frozenset[int]:
    found: set[int] = set()
    for part in text.split(","):
        span, has_step, step_text = part.partition("/")
        step = _number(step_text, {}, 1, high) if has_step else 1
        if span == "*":
            first, last = low, high
        else:
            start, is_range, end = span.partition("-")
            first = _number(start, names, low, high)
            last = _number(end, names, low, high) if is_range else (high if has_step else first)
            if last < first:
                raise ValueError(f"{span} ends before it starts")
        found.update(range(first, last + 1, step))
    return frozenset(found)


@dataclass(slots=True, frozen=True)
class Schedule:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # 0 is Sunday
    # Cron runs on either when both a day and a weekday are given.
    either_day: bool

    @classmethod
    def parse(cls, text: str) -> Schedule:
        fields = _SHORT.get(text.strip().lower(), text).split()
        if len(fields) != 5:
            raise ValueError(
                "a schedule has five parts: minute, hour, day, month and weekday, as in 0 3 * * *"
            )
        minute, hour, day, month, weekday = fields
        return cls(
            minutes=_field(minute, 0, 59, {}),
            hours=_field(hour, 0, 23, {}),
            days=_field(day, 1, 31, {}),
            months=_field(month, 1, 12, {name: i for i, name in enumerate(_MONTHS, 1)}),
            weekdays=frozenset(
                value % 7 for value in _field(weekday, 0, 7, {name: i for i, name in enumerate(_DAYS)})
            ),
            either_day=not day.startswith("*") and not weekday.startswith("*"),
        )

    def _on_day(self, moment: datetime) -> bool:
        if moment.month not in self.months:
            return False
        day, weekday = moment.day in self.days, moment.isoweekday() % 7 in self.weekdays
        return day or weekday if self.either_day else day and weekday

    def next_after(self, moment: datetime) -> datetime | None:
        """None for a day that never comes, such as the 31st of February."""
        start = moment.replace(second=0, microsecond=0) + timedelta(minutes=1)
        for offset in range(_SEARCH_DAYS):
            day = start + timedelta(days=offset)
            if not self._on_day(day):
                continue
            for hour in sorted(self.hours):
                for minute in sorted(self.minutes):
                    candidate = day.replace(hour=hour, minute=minute)
                    if candidate >= start:
                        return candidate
        return None

    def is_due(self, since: datetime, until: datetime) -> bool:
        """Whether it runs after `since` and not later than `until`."""
        following = self.next_after(since)
        return following is not None and following <= until
