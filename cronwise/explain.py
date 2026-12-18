"""Describe the expanded schedule, including the rule for matching days."""

from __future__ import annotations

from .parser import CronExpression, parse

_MONTHS = ("January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December")
_WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


def _join(items) -> str:
    first, *rest = items
    if not rest:
        return first
    if len(rest) == 1:
        return f"{first} and {rest[0]}"
    return ", ".join([first, *rest[:-1]]) + f", and {rest[-1]}"


def _ordinal(value: int) -> str:
    suffix = "th" if 11 <= value % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def _clock_unit(values: tuple[int, ...], unit: str, size: int) -> str:
    if len(values) == size:
        return f"every {unit}"
    label = unit if len(values) == 1 else f"{unit}s"
    return f"{label} {_join(map(str, values))}"


def explain(expression: str | CronExpression) -> str:
    """Explain what wall-clock minutes and dates can match."""
    cron = expression if isinstance(expression, CronExpression) else parse(expression)
    minute = _clock_unit(cron.minute.values, "minute", 60)
    hour = _clock_unit(cron.hour.values, "hour", 24)

    dom_full = len(cron.day_of_month.values) == 31
    dow_full = len(cron.day_of_week.values) == 7
    use_and = cron.day_of_month.wildcard or cron.day_of_week.wildcard
    if (use_and and dom_full and dow_full) or (not use_and and (dom_full or dow_full)):
        day = "every day"
    else:
        dom = f"the {_join(map(_ordinal, cron.day_of_month.values))} of the month"
        dow = _join(_WEEKDAYS[value] for value in cron.day_of_week.values)
        if dom_full:
            day = f"on {dow}"
        elif dow_full:
            day = f"on {dom}"
        else:
            operator = "and" if use_and else "or"
            day = f"on {dom} {operator} on {dow}"

    months = cron.month.values
    month = "any month" if len(months) == 12 else _join(_MONTHS[value - 1] for value in months)
    time = f"{minute.capitalize()} of {hour}" if minute == "every minute" else f"At {minute} of {hour}"
    return f"{time}; {day}; in {month} (local time)."
