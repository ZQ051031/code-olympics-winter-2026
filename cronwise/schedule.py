"""Enumerate calendar candidates rather than stepping through every minute."""

from __future__ import annotations

from datetime import date, datetime, timezone
from heapq import heappop, heappush
from itertools import product
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import CronScheduleError
from .parser import CronExpression, parse

MAX_COUNT = 10_000
MAX_ZONE_LENGTH = 255
_GREGORIAN_CYCLE_DAYS = 146_097
_LAST_DAY = date.max.toordinal()


def _load_zone(key: str) -> ZoneInfo:
    if not isinstance(key, str) or not 1 <= len(key) <= MAX_ZONE_LENGTH or "\0" in key:
        raise CronScheduleError(f"time zone must be an IANA name of 1 to {MAX_ZONE_LENGTH} characters")
    try:
        return ZoneInfo(key)
    except (ValueError, OSError, ZoneInfoNotFoundError) as exc:
        raise CronScheduleError(f"time zone {key!r} not found; use an installed IANA name") from exc


def _wall_instants(wall: datetime, zone: ZoneInfo):
    first = wall.replace(tzinfo=zone, fold=0)
    second = wall.replace(tzinfo=zone, fold=1)
    candidates = (first,) if first.utcoffset() == second.utcoffset() else (first, second)
    for local in candidates:
        try:
            instant = local.astimezone(timezone.utc)
            round_trip = instant.astimezone(zone)
        except OverflowError:
            # Some wall times near years 1 and 9999 have no representable UTC instant.
            continue
        if round_trip.replace(tzinfo=None) == wall:
            yield instant, round_trip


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
    tz = _load_zone(zone)
    try:
        aware = isinstance(after, datetime) and after.utcoffset() is not None
        cutoff = after.astimezone(timezone.utc) if aware else None
    except (ValueError, OverflowError) as exc:
        raise CronScheduleError("start is outside the supported datetime range") from exc
    if cutoff is None:
        raise CronScheduleError("start must be a datetime with a UTC offset")

    hours_and_minutes = tuple(product(cron.hour.values, cron.minute.values))
    start_day = cutoff.date().toordinal()
    ordinal = max(1, start_day - 1)
    deadline = start_day + _GREGORIAN_CYCLE_DAYS + 2
    results = []
    pending = []
    while ordinal <= min(deadline, _LAST_DAY):
        day = date.fromordinal(ordinal)
        if cron.matches_date(day):
            for hour, minute in hours_and_minutes:
                wall = datetime(day.year, day.month, day.day, hour, minute)
                for instant, local in _wall_instants(wall, tz):
                    if instant > cutoff:
                        heappush(pending, (instant, local))

        # UTC offsets are smaller than 24 hours. After processing this wall
        # date, no later wall date can produce an instant before its UTC midnight.
        watermark = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        while pending and (ordinal == _LAST_DAY or pending[0][0] <= watermark):
            results.append(heappop(pending)[1])
            deadline = ordinal + _GREGORIAN_CYCLE_DAYS + 2
            if len(results) == count:
                return results
        ordinal += 1
    if ordinal > _LAST_DAY:
        raise CronScheduleError("not enough runs before the datetime range ends")
    raise CronScheduleError("schedule never runs within a 400-year calendar search")
