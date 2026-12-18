"""Parse five-field cron expressions into immutable field selections."""

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from .errors import CronParseError

MAX_EXPRESSION_LENGTH = 1024
MAX_STEP = 10_000

MONTH_NAMES = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
               "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
WEEKDAY_NAMES = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
_FIELDS = (
    ("minute", 0, 59, {}),
    ("hour", 0, 23, {}),
    ("day-of-month", 1, 31, {}),
    ("month", 1, 12, dict(zip(MONTH_NAMES, range(1, 13)))),
    ("day-of-week", 0, 7, dict(zip(WEEKDAY_NAMES, range(7)))),
)
_ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
_NUMBER = re.compile(r"[0-9]+")
_NAME = re.compile(r"[a-zA-Z]{3}")


@dataclass(frozen=True)
class Field:
    values: tuple[int, ...]
    wildcard: bool


@dataclass(frozen=True)
class CronExpression:
    minute: Field
    hour: Field
    day_of_month: Field
    month: Field
    day_of_week: Field

    def matches_date(self, day: date) -> bool:
        if day.month not in self.month.values:
            return False
        dom = day.day in self.day_of_month.values
        dow = (day.weekday() + 1) % 7 in self.day_of_week.values
        if self.day_of_month.wildcard or self.day_of_week.wildcard:
            return dom and dow
        return dom or dow


def _bounded_number(text: str, maximum: int) -> int:
    digits = text.lstrip("0")
    if len(digits) > len(str(maximum)):
        return maximum + 1
    return int(digits or "0")


def _parse_field(token: str, label: str, low: int, high: int, names: dict[str, int]) -> Field:
    def fail(item: str, reason: str) -> CronParseError:
        return CronParseError(f"{label}: {item!r}: {reason}")

    def endpoint(value: str, item: str) -> int:
        if _NUMBER.fullmatch(value):
            number = _bounded_number(value, high)
        elif _NAME.fullmatch(value) and value.upper() in names:
            number = names[value.upper()]
        else:
            expected = f" or one of {', '.join(names)}" if names else ""
            raise fail(item, f"expected a number from {low} to {high}{expected}")
        if not low <= number <= high:
            raise fail(item, f"value {value!r} must be from {low} to {high}")
        return number

    selected = set()
    for item in token.split(","):
        base, slash, step_text = item.partition("/")
        step = 1
        if slash:
            if not _NUMBER.fullmatch(step_text):
                raise fail(item, f"step must be an integer from 1 to {MAX_STEP}")
            step = _bounded_number(step_text, MAX_STEP)
            if not 1 <= step <= MAX_STEP:
                raise fail(item, f"step must be an integer from 1 to {MAX_STEP}")
        if base == "*":
            first, last = low, high
        elif base.startswith("-"):
            raise fail(item, "negative values are not allowed")
        else:
            start, dash, end = base.partition("-")
            first = endpoint(start, item)
            last = endpoint(end, item) if dash else (high if slash else first)
            if first > last:
                raise fail(item, "range start exceeds range end; use an ascending range")
        selected.update(range(first, last + 1, step))
    if label == "day-of-week" and 7 in selected:
        selected.remove(7)
        selected.add(0)
    # Vixie records the leading '*' separately from the expanded set of values.
    return Field(tuple(sorted(selected)), token.startswith("*"))


def parse(expression: str) -> CronExpression:
    """Return a parsed schedule or raise CronParseError."""
    if not isinstance(expression, str):
        raise CronParseError("expression: expected text")
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise CronParseError(
            f"expression: {expression[:32]!r}… exceeds {MAX_EXPRESSION_LENGTH} characters"
        )
    stripped = expression.strip()
    if stripped.startswith("@"):
        alias = _ALIASES.get(stripped.lower())
        if alias is None:
            raise CronParseError(
                f"alias: {stripped!r}: use one of {', '.join(_ALIASES)}"
            )
        stripped = alias
    tokens = stripped.split()
    if len(tokens) < len(_FIELDS):
        missing = _FIELDS[len(tokens)][0]
        raise CronParseError(f"{missing}: missing from {expression!r}; expected five fields")
    if len(tokens) > len(_FIELDS):
        raise CronParseError(f"expression: unexpected token {tokens[5]!r}; expected five fields")
    cron = CronExpression(*(_parse_field(token, *spec) for token, spec in zip(tokens, _FIELDS)))

    # A restricted weekday always occurs in a selected month. A required DOM
    # must exist even in the longest possible version of that month (leap year).
    dom_required = cron.day_of_week.wildcard or cron.day_of_month.wildcard
    if dom_required and min(cron.day_of_month.values) > max(
        monthrange(2000, month)[1] for month in cron.month.values
    ):
        raise CronParseError(
            f"day-of-month: {tokens[2]!r} never runs in month {tokens[3]!r}; "
            "choose a day that exists in a selected month"
        )
    return cron
