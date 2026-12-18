import random
import string
import unittest
from datetime import date

from cronwise import CronParseError, parse


class ParserTests(unittest.TestCase):
    def test_all_aliases_expand_to_their_standard_fields(self):
        cases = {
            "@yearly": "0 0 1 1 *",
            "@annually": "0 0 1 1 *",
            "@monthly": "0 0 1 * *",
            "@weekly": "0 0 * * 0",
            "@daily": "0 0 * * *",
            "@midnight": "0 0 * * *",
            "@hourly": "0 * * * *",
        }
        for alias, expression in cases.items():
            with self.subTest(alias=alias):
                self.assertEqual(parse(f"\t{alias.upper()} \n"), parse(expression))

    def test_mixed_names_lists_ranges_and_all_step_forms(self):
        cron = parse("1-5/2,7,9/25 */7 * JaN-maR/2,DeC Fri/2,mon-wEd")
        self.assertEqual(cron.minute.values, (1, 3, 5, 7, 9, 34, 59))
        self.assertEqual(cron.hour.values, (0, 7, 14, 21))
        self.assertEqual(cron.month.values, (1, 3, 12))
        self.assertEqual(cron.day_of_week.values, (0, 1, 2, 3, 5))

    def test_sunday_zero_seven_and_name_deduplicate(self):
        cron = parse("0 0 * * 0,7,sUn")
        self.assertEqual(cron.day_of_week.values, (0,))
        self.assertTrue(cron.matches_date(date(2026, 12, 20)))
        self.assertFalse(cron.matches_date(date(2026, 12, 21)))

    def test_both_restricted_days_match_either_but_month_still_applies(self):
        cron = parse("0 9 13 FEB,MAR FRI")
        cases = {
            date(2025, 2, 13): True,    # DOM only
            date(2025, 2, 14): True,    # DOW only
            date(2026, 2, 13): True,    # both
            date(2025, 2, 15): False,   # neither
            date(2025, 6, 13): False,   # both, but wrong month
        }
        for day, expected in cases.items():
            with self.subTest(day=day):
                self.assertEqual(cron.matches_date(day), expected)

    def test_leading_star_step_intersects_the_other_day_field(self):
        weekdays_on_odd_days = parse("0 9 */2 * MON-FRI")
        self.assertTrue(weekdays_on_odd_days.matches_date(date(2026, 5, 1)))
        self.assertFalse(weekdays_on_odd_days.matches_date(date(2026, 5, 3)))
        self.assertFalse(weekdays_on_odd_days.matches_date(date(2026, 5, 4)))
        even_weekdays_on_seventh = parse("0 9 7 * */2")
        self.assertFalse(even_weekdays_on_seventh.matches_date(date(2026, 9, 7)))
        self.assertTrue(even_weekdays_on_seventh.matches_date(date(2026, 6, 7)))
        self.assertFalse(even_weekdays_on_seventh.matches_date(date(2026, 6, 8)))

    def test_explicit_full_range_remains_restricted(self):
        self.assertTrue(parse("0 9 1-31 * FRI").matches_date(date(2026, 5, 3)))
        self.assertFalse(parse("0 9 * * FRI").matches_date(date(2026, 5, 3)))

    def test_impossible_dom_can_be_rescued_by_restricted_dow(self):
        cron = parse("0 0 30 FEB MON")
        self.assertTrue(cron.matches_date(date(2026, 2, 2)))
        self.assertFalse(cron.matches_date(date(2026, 2, 3)))
        with self.assertRaisesRegex(CronParseError, "never runs"):
            parse("0 0 30 FEB */2")

    def test_raw_expression_length_boundary_and_huge_numeric_tokens(self):
        expression = "0 * * * *"
        self.assertEqual(parse(expression.rjust(1024)), parse(expression))
        with self.assertRaisesRegex(CronParseError, "1024 characters"):
            parse(expression.rjust(1025))
        with self.assertRaisesRegex(CronParseError, "minute:"):
            parse("9" * 1000 + " * * * *")
        with self.assertRaisesRegex(CronParseError, "step must"):
            parse("*/" + "9" * 1000 + " * * * *")
        self.assertEqual(parse("0" * 1000 + " * * * *"), parse(expression))
        self.assertEqual(parse("*/10000 * * * *").minute.values, (0,))

    def test_malformed_input_names_the_field_and_offending_token(self):
        cases = (
            ("", "minute", "''"),
            (" \t ", "minute", repr(" \t ")),
            ("* * *", "month", repr("* * *")),
            ("* * * * * extra", "expression", "'extra'"),
            ("@reboot", "alias", "'@reboot'"),
            ("60 * * * *", "minute", "'60'"),
            ("0 24 * * *", "hour", "'24'"),
            ("0 0 0 * *", "day-of-month", "'0'"),
            ("0 0 32 * *", "day-of-month", "'32'"),
            ("0 0 * 13 *", "month", "'13'"),
            ("0 0 * * 8", "day-of-week", "'8'"),
            ("50-10 * * * *", "minute", "'50-10'"),
            ("-1 * * * *", "minute", "'-1'"),
            ("* */0 * * *", "hour", "'*/0'"),
            ("*/-1 * * * *", "minute", "'*/-1'"),
            ("*/10001 * * * *", "minute", "'*/10001'"),
            ("a * * * *", "minute", "'a'"),
            ("１ * * * *", "minute", "'１'"),
            ("0 0 * JAX *", "month", "'JAX'"),
            ("0 0 * * FOO", "day-of-week", "'FOO'"),
            ("0 0 * * FRI-MON", "day-of-week", "'FRI-MON'"),
            ("0 0 L * *", "day-of-month", "'L'"),
            ("0 0 1W * *", "day-of-month", "'1W'"),
            ("0 0 * * MON#2", "day-of-week", "'MON#2'"),
            ("0,,5 * * * *", "minute", "''"),
            ("0-5/2/3 * * * *", "minute", "'0-5/2/3'"),
            ("0 0 30 FEB *", "day-of-month", "'30'"),
            ("0 0 31 APR,JUN *", "day-of-month", "'31'"),
        )
        for expression, field, token in cases:
            with self.subTest(expression=expression):
                with self.assertRaises(CronParseError) as ctx:
                    parse(expression)
                self.assertIn(field, str(ctx.exception))
                self.assertIn(token, str(ctx.exception))

    def test_non_text_library_inputs_raise_only_parse_error(self):
        for value in (None, 42, b"* * * * *", ["*"] * 5):
            with self.subTest(value=value), self.assertRaises(CronParseError):
                parse(value)

    def test_seeded_garbage_in_every_field_raises_only_parse_error(self):
        rng = random.Random(42)
        alphabet = string.ascii_letters + string.digits + " ,/-*☃\x00\x1b"
        for _ in range(1200):
            tokens = ["*"] * 5
            index = rng.randrange(5)
            noise = "".join(rng.choices(alphabet, k=rng.randrange(65)))
            split = rng.randrange(len(noise) + 1)
            tokens[index] = noise[:split] + "!" + noise[split:]
            expression = " ".join(tokens)
            with self.subTest(expression=expression), self.assertRaises(CronParseError):
                parse(expression)
