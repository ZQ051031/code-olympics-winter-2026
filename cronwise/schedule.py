"""Enumerate calendar candidates rather than stepping through every minute."""

from __future__ import annotations

from datetime import date, datetime, timezone
from itertools import product

from .errors import CronScheduleError
from .parser import CronExpression, parse

MAX_COUNT = 10_000
_GREGORIAN_CYCLE_DAYS = 146_097


def next_runs(
    expression: str | CronExpression,
    after: datetime,
    zone: str = "UTC",
    count: int = 1,
) -> list[datetime]:
    """Return count scheduled datetimes strictly after an aware instant."""
    cron = expression if isinstance(expression, CronExpression) else parse(expression)
    if type(count) is not int or not 1 <= count <= MAX_COUNT:
        raise CronScheduleError(f"count must be an integer from 1 to {MAX_COUNT}")
    if zone != "UTC":
        raise CronScheduleError("only UTC is supported")
    if not isinstance(after, datetime) or after.utcoffset() is None:
        raise CronScheduleError("start must be a datetime with a UTC offset")
    try:
        cutoff = after.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise CronScheduleError("start is outside the supported datetime range") from exc

    hours_and_minutes = tuple(product(cron.hour.values, cron.minute.values))
    ordinal = cutoff.date().toordinal()
    deadline = ordinal + _GREGORIAN_CYCLE_DAYS
    results = []
    while ordinal <= min(deadline, date.max.toordinal()):
        day = date.fromordinal(ordinal)
        if cron.matches_date(day):
            for hour, minute in hours_and_minutes:
                candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc)
                if candidate > cutoff:
                    results.append(candidate)
                    deadline = ordinal + _GREGORIAN_CYCLE_DAYS
                    if len(results) == count:
                        return results
        ordinal += 1
    if ordinal > date.max.toordinal():
        raise CronScheduleError("not enough runs before the datetime range ends")
    raise CronScheduleError("schedule never runs within the next 400 calendar years")
