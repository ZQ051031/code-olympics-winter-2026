import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from cronwise import CronScheduleError, next_runs, parse


def _after(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class ScheduleTests(unittest.TestCase):
    def assert_runs(self, expression, after, zone, expected):
        actual = next_runs(parse(expression), _after(after), zone, len(expected))
        self.assertEqual([run.isoformat() for run in actual], expected)
        return actual

    def test_known_answers_for_calendar_boundaries_and_aliases(self):
        cases = (
            ("leap day skips non-leap century", "0 0 29 FEB *", "2096-02-29T00:00Z",
             ["2104-02-29T00:00:00+00:00", "2108-02-29T00:00:00+00:00"]),
            ("day 31 skips shorter months", "0 0 31 * *", "2024-01-31T00:00Z",
             ["2024-03-31T00:00:00+00:00", "2024-05-31T00:00:00+00:00"]),
            ("weekday OR thirteenth without duplicates", "0 9 13 * FRI", "2026-03-12T00:00Z",
             ["2026-03-13T09:00:00+00:00", "2026-03-20T09:00:00+00:00",
              "2026-03-27T09:00:00+00:00", "2026-04-03T09:00:00+00:00",
              "2026-04-10T09:00:00+00:00", "2026-04-13T09:00:00+00:00"]),
            ("weekly Sunday across year", "@weekly", "2025-12-28T00:00Z",
             ["2026-01-04T00:00:00+00:00", "2026-01-11T00:00:00+00:00"]),
            ("monthly across December", "@monthly", "2025-12-01T00:00Z",
             ["2026-01-01T00:00:00+00:00", "2026-02-01T00:00:00+00:00"]),
            ("hourly across midnight", "@hourly", "2025-12-31T23:17Z",
             ["2026-01-01T00:00:00+00:00", "2026-01-01T01:00:00+00:00"]),
            ("one microsecond before midnight", "@midnight", "2025-12-31T23:59:59.999999Z",
             ["2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00"]),
        )
        for reason, expression, after, expected in cases:
            with self.subTest(reason=reason):
                self.assert_runs(expression, after, "UTC", expected)

    def test_new_york_spring_gap_skips_instead_of_shifting(self):
        self.assert_runs("30 2 * * *", "2024-03-09T00:00Z", "America/New_York", [
            "2024-03-09T02:30:00-05:00",
            "2024-03-11T02:30:00-04:00",
            "2024-03-12T02:30:00-04:00",
        ])

    def test_new_york_overlap_yields_both_folds_in_instant_order(self):
        runs = self.assert_runs("0,30 1 * * *", "2024-11-03T04:59Z", "America/New_York", [
            "2024-11-03T01:00:00-04:00",
            "2024-11-03T01:30:00-04:00",
            "2024-11-03T01:00:00-05:00",
            "2024-11-03T01:30:00-05:00",
        ])
        self.assertEqual([run.fold for run in runs], [0, 0, 1, 1])

    def test_starting_at_first_fold_still_finds_the_second_fold(self):
        self.assert_runs("30 1 * * *", "2024-11-03T01:30-04:00", "America/New_York", [
            "2024-11-03T01:30:00-05:00",
            "2024-11-04T01:30:00-05:00",
        ])

    def test_shanghai_does_not_skip_or_duplicate_modern_wall_times(self):
        for month, day in ((3, 10), (11, 3)):
            with self.subTest(month=month, day=day):
                self.assert_runs("30 2 * * *", f"2024-{month:02}-{day - 1:02}T18:29Z",
                                 "Asia/Shanghai", [
                                     f"2024-{month:02}-{day:02}T02:30:00+08:00",
                                     f"2024-{month:02}-{day + 1:02}T02:30:00+08:00",
                                 ])

    def test_lord_howe_half_hour_overlap(self):
        self.assert_runs("45 1 * * *", "2024-04-06T14:00Z", "Australia/Lord_Howe", [
            "2024-04-07T01:45:00+11:00",
            "2024-04-07T01:45:00+10:30",
        ])

    def test_apia_skipped_date_and_large_positive_offset(self):
        self.assert_runs("@midnight", "2011-12-29T09:59Z", "Pacific/Apia", [
            "2011-12-29T00:00:00-10:00",
            "2011-12-31T00:00:00+14:00",
            "2012-01-01T00:00:00+14:00",
        ])

    def test_historical_rollback_across_midnight_preserves_utc_order(self):
        self.assert_runs("0 0,23 * * *", "1988-10-30T00:59Z", "America/Goose_Bay", [
            "1988-10-29T23:00:00-02:00",
            "1988-10-30T00:00:00-02:00",
            "1988-10-29T23:00:00-04:00",
            "1988-10-30T00:00:00-04:00",
        ])

    def test_rejects_naive_instant_unknown_zone_and_invalid_counts(self):
        start = _after("2024-01-01T00:00Z")
        with self.assertRaisesRegex(CronScheduleError, "UTC offset"):
            next_runs("@daily", start.replace(tzinfo=None))
        for zone in ("", "A" * 256, "Nowhere/Nozone", "../UTC", "/UTC", "UTC\x00"):
            with self.subTest(zone=zone), self.assertRaisesRegex(CronScheduleError, "time zone"):
                next_runs("@daily", start, zone)
        for count in (0, -1, False, 1.5, "5", 10001, 10**1000):
            with self.subTest(count=count), self.assertRaisesRegex(CronScheduleError, "count"):
                next_runs(count=count, after=start, expression="@daily")

    def test_largest_count_returns_exactly_that_many_minutes(self):
        runs = next_runs("* * * * *", _after("2026-12-18T00:00Z"), count=10000)
        self.assertEqual(len(runs), 10000)
        self.assertEqual(runs[0], _after("2026-12-18T00:01Z"))
        self.assertEqual(runs[-1], _after("2026-12-24T22:40Z"))

    def test_datetime_year_boundaries_return_available_runs_or_clear_error(self):
        self.assert_runs("@hourly", "0001-01-01T00:00Z", "UTC", ["0001-01-01T01:00:00+00:00"])
        self.assert_runs("* * * * *", "9999-12-31T23:58Z", "UTC", ["9999-12-31T23:59:00+00:00"])
        with self.assertRaisesRegex(CronScheduleError, "datetime range ends"):
            next_runs("@daily", datetime.max.replace(tzinfo=timezone.utc))
        with self.assertRaisesRegex(CronScheduleError, "start is outside"):
            next_runs("@daily", _after("0001-01-01T00:00+01:00"))

    def test_search_is_bounded_when_no_wall_candidate_is_real(self):
        with patch("cronwise.schedule._wall_instants", return_value=()) as resolve:
            with self.assertRaisesRegex(CronScheduleError, "never runs"):
                next_runs("@yearly", _after("2024-01-01T00:00Z"))
        self.assertGreaterEqual(resolve.call_count, 400)
        self.assertLessEqual(resolve.call_count, 401)
