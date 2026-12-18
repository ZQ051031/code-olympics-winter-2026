import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

from cronwise import CronParseError, explain, parse
from cronwise.cli import main


def _cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "cronwise", *args],
        capture_output=True, text=True, timeout=5,
    )


class CliTests(unittest.TestCase):
    def assert_success(self, *args):
        result = _cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def assert_error(self, args, message):
        result = _cli(*args)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn(message, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def test_validate_and_explain_examples(self):
        self.assertEqual(self.assert_success("validate", "0 9 13 * FRI"), "Valid cron expression.\n")
        self.assertEqual(
            self.assert_success("explain", "0 9 13 * FRI"),
            "At minute 0 of hour 9; on the 13th of the month or on Friday; in any month (local time).\n",
        )

    def test_next_human_default_count_and_zone_are_strictly_after_offset_instant(self):
        self.assertEqual(
            self.assert_success("next", "@hourly", "--from", "2024-12-31T19:00-05:00"),
            "2025-01-01T01:00:00+00:00\n",
        )

    def test_next_without_from_starts_strictly_after_now(self):
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        with patch("cronwise.cli.datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
            clock.now.return_value = now
            self.assertEqual(main(["next", "@hourly"]), 0)
        clock.now.assert_called_once_with(timezone.utc)
        self.assertEqual(out.getvalue(), "2025-01-01T01:00:00+00:00\n")

    def test_next_json_distinguishes_both_overlap_offsets(self):
        output = self.assert_success("next", "30 1 * * *", "--from", "2024-11-03T04:00Z",
                                     "--tz", "America/New_York", "--count", "2", "--json")
        self.assertEqual(json.loads(output), ["2024-11-03T01:30:00-04:00", "2024-11-03T01:30:00-05:00"])

    def test_instant_accepts_fractional_seconds_before_exact_run(self):
        self.assertEqual(
            self.assert_success("next", "@hourly", "--from", "2025-01-01T00:59:59.9Z"),
            "2025-01-01T01:00:00+00:00\n",
        )

    def test_cli_parse_errors_include_fields_and_never_print_tracebacks(self):
        cases = (
            (("validate", ""), "minute:"),
            (("validate", "-1 * * * *"), "minute: '-1': negative values are not allowed"),
            (("validate", "*/0 * * * *"), "minute: '*/0': step must be an integer from 1 to 10000"),
            (("validate", "0 0 30 FEB *"), "day-of-month: '30' never runs in month 'FEB'"),
            (("next", "0 0 30 FEB *"), "never runs"),
            (("explain", "0 0 * * ?",), "day-of-week: '?'"),
        )
        for args, message in cases:
            with self.subTest(args=args):
                self.assert_error(args, message)

    def test_cli_rejects_invalid_instants_counts_and_zones(self):
        for instant in ("2025-01-01T00:00", "2025-02-29T00:00Z", "2024-01-01T00:00+00:90",
                        "2024-01-01T00:00+24:00", "2024-12-31T23:59:60Z", "1" * 9000):
            with self.subTest(instant=instant[:40]):
                self.assert_error(("next", "@daily", "--from", instant), "valid ISO date and time")
        for count in ("0", "-1", "+3", "1.5", "10001", "9" * 9000):
            with self.subTest(count=count[:40]):
                self.assert_error(("next", "@daily", "--count", count), "integer from 1 to 10000")
        self.assert_error(("next", "@daily", "--tz", "No/Zone"), "time zone 'No/Zone' not found")

    def test_cli_oversized_expression_rejects_without_echoing_entire_input(self):
        stderr = self.assert_error(("validate", " " * 50_000), "1024 characters")
        self.assertLess(len(stderr), 200)


class ExplainTests(unittest.TestCase):
    def test_explain_alias_and_preparsed_expression(self):
        self.assertEqual(explain(parse("@hourly")), "At minute 0 of every hour; every day; in any month (local time).")

    def test_explain_expands_steps_month_names_and_day_intersection(self):
        self.assertEqual(
            explain("0-15/5 8 */15 FEB,APR SAT,SUN"),
            "At minutes 0, 5, 10, and 15 of hour 8; on the 1st, 16th, and 31st of the month and on "
            "Sunday and Saturday; in February and April (local time).",
        )

    def test_explain_explicit_full_day_range_with_or_means_every_day(self):
        self.assertIn("; every day;", explain("* * 1-31 * MON"))

    def test_explain_prevents_silent_fallback_on_bad_expression(self):
        with self.assertRaisesRegex(CronParseError, "alias"):
            explain("@reboot")
