import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from cronwise import next_runs


def _brute_force(start, end, zone, matches):
    """Walk UTC minutes; neither parsing nor wall-time resolution is shared."""
    minute = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
    expected = []
    while minute <= end:
        if matches(minute.astimezone(zone)):
            expected.append(minute)
        minute += timedelta(minutes=1)
    return expected


class OracleTests(unittest.TestCase):
    def test_utc_minute_oracle_across_representative_expressions_and_zones(self):
        cases = (
            ("leap day", "0,30 1 29 FEB *", "UTC", (2024, 2, 27), 5,
             lambda d: d.month == 2 and d.day == 29 and d.hour == 1 and d.minute in (0, 30)),
            ("restricted days OR", "8/17 7-12/2 13 MAR FRI", "UTC", (2026, 3, 12), 12,
             lambda d: d.month == 3 and (d.day == 13 or d.weekday() == 4)
             and d.hour in (7, 9, 11) and d.minute in (8, 25, 42, 59)),
            ("leading star AND", "*/20 23 */2 * MON-FRI", "Asia/Shanghai", (2024, 4, 27), 8,
             lambda d: d.day % 2 == 1 and d.weekday() < 5 and d.hour == 23 and d.minute % 20 == 0),
            ("daily alias", "@daily", "Pacific/Apia", (2011, 12, 27), 7,
             lambda d: d.hour == d.minute == 0),
            ("spring gap", "0,30 1-3 * * *", "America/New_York", (2024, 3, 9), 4,
             lambda d: 1 <= d.hour <= 3 and d.minute in (0, 30)),
            ("fall overlap dense", "*/7 0-3 * * *", "America/New_York", (2024, 11, 2), 4,
             lambda d: d.hour < 4 and d.minute % 7 == 0),
            ("Sunday as seven", "2,58 0 * * 7", "Asia/Shanghai", (2024, 11, 2), 8,
             lambda d: d.weekday() == 6 and d.hour == 0 and d.minute in (2, 58)),
        )
        for name, expression, key, day, days, predicate in cases:
            with self.subTest(name=name):
                start = datetime(*day, second=17, tzinfo=timezone.utc)
                end = start + timedelta(days=days)
                expected = _brute_force(start, end, ZoneInfo(key), predicate)
                self.assertTrue(expected)
                runs = next_runs(expression, start, key, len(expected) + 1)
                self.assertEqual([run.astimezone(timezone.utc) for run in runs[:-1]], expected)
                self.assertGreater(runs[-1].astimezone(timezone.utc), end)
