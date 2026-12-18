# Cronwise — Precision

Code Olympics Winter Championship 2026 · Precision lane

Cronwise validates five-field cron expressions, explains their meaning, and
predicts the next runs in a named time zone. It is a library and CLI, not a
daemon. It uses Python 3.9+ and the standard library only. Python's `zoneinfo`
needs the system IANA time-zone database (such as the OS's `tzdata`); there are
no Python packages to install and no network services to configure.

From the repository root, run the tests with one command:

```sh
python3 -m unittest discover -s tests -v
```

## CLI

Quote the expression so the shell does not expand `*`. Use `--` before an
expression that the CLI might otherwise read as an option.

```console
$ python3 -m cronwise validate '0 9 13 * FRI'
Valid cron expression.
$ python3 -m cronwise explain '0 9 13 * FRI'
At minute 0 of hour 9; on the 13th of the month or on Friday; in any month (local time).
$ python3 -m cronwise next '@hourly' --from '2024-12-31T19:00-05:00'
2025-01-01T01:00:00+00:00
$ python3 -m cronwise next '30 1 * * *' --from '2024-11-03T04:00Z' --tz America/New_York --count 2 --json
["2024-11-03T01:30:00-04:00", "2024-11-03T01:30:00-05:00"]
$ python3 -m cronwise validate '*/0 * * * *'
cronwise: minute: '*/0': step must be an integer from 1 to 10000
```

`next` defaults to one run, in UTC, starting strictly after now. To make a run
reproducible, use `--from YYYY-MM-DDTHH:MM[:SS[.ffffff]]Z` or replace `Z` with a
signed `HH:MM` UTC offset. Local times without an offset are rejected because
they don't uniquely identify an instant. Results are ISO timestamps with
offsets, one per line or as a JSON array. Success exits 0; invalid input exits 2
with a diagnostic on stderr.

## Library

```python
from datetime import datetime, timezone
from cronwise import explain, next_runs, parse

schedule = parse("30 1 * * *")
description = explain(schedule)
runs = next_runs(schedule, datetime(2024, 11, 3, 4, tzinfo=timezone.utc),
                 "America/New_York", count=2)
```

`parse` raises `CronParseError` for invalid or calendar-impossible expressions.
`next_runs` and `explain` also accept raw expression strings. `next_runs`
raises `CronScheduleError` for invalid scheduling arguments, or if it cannot
return the requested number of runs. Both errors derive from `CronError`.
Results are aware datetimes in the requested zone; use `astimezone(timezone.utc)`
when comparing instants across a fall-back overlap.

## Precision decisions

- **Day-of-month OR day-of-week (Vixie cron).** If neither day field begins
  with `*`, either field can match. Thus `0 9 13 * FRI` runs on every Friday
  **and** on the 13th of every month, only once if a date meets both conditions.
  If either field starts with `*` (including `*/n`), both expanded selections
  must match. A numerical full range such as `1-31` is not treated as a
  wildcard. The month still must match.
- **Syntax.** Fields are minute, hour, day-of-month, month, day-of-week.
  Use `*`, comma lists, ascending inclusive ranges, and steps on a wildcard,
  range, or single value. `a/n` steps from `a` to the field maximum. Numeric
  day-of-week uses `0` and `7` for Sunday. The range is expanded before
  normalizing `7` to `0`, so `5-7` includes Sunday and `FRI-SUN` is reversed.
  Standard three-letter month and weekday names and the aliases `@yearly`,
  `@annually`, `@monthly`, `@weekly`, `@daily`, `@midnight`, and `@hourly`
  are case-insensitive.
- **DST and other clock changes.** A scheduled wall minute that does not exist
  is skipped, never shifted. A wall minute that occurs twice runs at both
  instants, with distinct offsets and fold values. The scheduler checks
  candidate wall times by round-tripping through UTC and orders results by
  UTC, including rollbacks across midnight.
- **Never runs.** Validation checks whether a required day of the month
  exists in any selected month, allowing leap day. For example, February 30
  with unrestricted weekdays is rejected immediately; February 30 **or**
  Monday can still match. Prediction scans calendar dates and constructs
  only selected hours and minutes on matching dates. Its fallback search
  without finding a run is bounded by a 400-year Gregorian cycle plus a
  small UTC-offset ordering buffer. It also stops at Python's year-9999
  boundary.
- **Input limits.** Expressions are limited to 1,024 characters before
  trimming. Steps and requested result counts must be 1–10,000, and the CLI
  count takes at most five ASCII digits. Time-zone keys are capped at 255
  characters. Numeric fields and steps are checked before converting large
  digit strings.

## Edge cases and the tests behind them

| Edge case | Test |
| --- | --- |
| Alias expansion; names, lists, ranges and steps; duplicate Sunday | `test_all_aliases_expand_to_their_standard_fields`, `test_mixed_names_lists_ranges_and_all_step_forms`, `test_sunday_zero_seven_and_name_deduplicate` |
| OR with both day fields restricted, month filtering, stepped wildcard intersection, explicit full range | `test_both_restricted_days_match_either_but_month_still_applies`, `test_leading_star_step_intersects_the_other_day_field`, `test_explicit_full_range_remains_restricted` |
| February 30, short months, weekday rescue, bounded no-result search | `test_malformed_input_names_the_field_and_offending_token`, `test_impossible_dom_can_be_rescued_by_restricted_dow`, `test_search_is_bounded_when_no_wall_candidate_is_real` |
| Leap century, month/year rollover, strict cutoff, year bounds | `test_known_answers_for_calendar_boundaries_and_aliases`, `test_datetime_year_boundaries_return_available_runs_or_clear_error` |
| New York missing time and repeated times; start exactly at fold zero | `test_new_york_spring_gap_skips_instead_of_shifting`, `test_new_york_overlap_yields_both_folds_in_instant_order`, `test_starting_at_first_fold_still_finds_the_second_fold` |
| No DST in modern Shanghai, Lord Howe half-hour rollback, Apia skipped day, historical rollback across midnight | `test_shanghai_does_not_skip_or_duplicate_modern_wall_times`, `test_lord_howe_half_hour_overlap`, `test_apia_skipped_date_and_large_positive_offset`, `test_historical_rollback_across_midnight_preserves_utc_order` |
| Wrong field count, invalid tokens, huge numbers, oversized text, generated garbage | `test_malformed_input_names_the_field_and_offending_token`, `test_raw_expression_length_boundary_and_huge_numeric_tokens`, `test_seeded_garbage_in_every_field_raises_only_parse_error` |
| Unknown time zones, naive starts, and invalid or maximum count | `test_rejects_naive_instant_unknown_zone_and_invalid_counts`, `test_largest_count_returns_exactly_that_many_minutes` |
| CLI diagnostics, JSON, explicit offsets and fractional seconds | `test_cli_parse_errors_include_fields_and_never_print_tracebacks`, `test_cli_rejects_invalid_instants_counts_and_zones`, `test_cli_oversized_expression_rejects_without_echoing_entire_input`, `test_next_json_distinguishes_both_overlap_offsets`, `test_instant_accepts_fractional_seconds_before_exact_run` |
| Candidate algorithm vs. independently specified predicates walking UTC minute by minute | `test_utc_minute_oracle_across_representative_expressions_and_zones` |

## Limitations

No seconds or year field, leap seconds, wraparound ranges, `L`/`W`/`#`/`?`
extensions, crontab commands, or `@reboot`. Cronwise predicts run instants;
it does not launch jobs or reproduce a daemon's missed-job recovery policy.
Time-zone history and future projections depend on the installed IANA
database. Results must be representable both as a local and a UTC Python
datetime.

## AI tools

AI coding tools were used to build Cronwise, including implementation,
tests, and documentation. The team can explain every part of the code.
