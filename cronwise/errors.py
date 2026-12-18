"""Public exception types for Cronwise."""


class CronError(ValueError):
    """Base class for invalid input and scheduling failures."""


class CronParseError(CronError):
    """An expression is malformed or can never match a calendar date."""


class CronScheduleError(CronError):
    """The starting instant, time zone, count, or search is invalid."""
