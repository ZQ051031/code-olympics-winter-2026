"""Command-line interface for validation, prediction, and explanation."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone

from .errors import CronError
from .explain import explain
from .parser import parse
from .schedule import MAX_COUNT, next_runs

_ISO_INSTANT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.(?P<fraction>[0-9]{1,6}))?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _instant(text: str) -> datetime:
    match = _ISO_INSTANT.fullmatch(text) if len(text) <= 32 else None
    if match:
        if match["fraction"]:
            start, end = match.span("fraction")
            text = text[:start] + match["fraction"].ljust(6, "0") + text[end:]
        try:
            return datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError("expected a valid ISO date and time with Z or a UTC offset")


def _count(text: str) -> int:
    if len(text) <= len(str(MAX_COUNT)) and re.fullmatch(r"[0-9]+", text):
        value = int(text)
        if 1 <= value <= MAX_COUNT:
            return value
    raise argparse.ArgumentTypeError(f"expected a decimal integer from 1 to {MAX_COUNT}")


def _arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cronwise", description="Validate and predict cron schedules.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("validate", "check cron syntax and calendar feasibility"),
        ("next", "show future runs in a named time zone"),
        ("explain", "describe a schedule in plain English"),
    ):
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("expression", help="quoted cron expression or alias")
        if command == "next":
            sub.add_argument("--from", dest="start", type=_instant, help="ISO instant (default: now)")
            sub.add_argument("--tz", default="UTC", help="IANA time zone name (default: UTC)")
            sub.add_argument("-n", "--count", type=_count, default=1, help="number of runs (default: 1)")
            sub.add_argument("--json", action="store_true", help="emit a JSON array of ISO timestamps")
    return parser


def main(argv=None) -> int:
    args = _arguments().parse_args(argv)
    try:
        cron = parse(args.expression)
        if args.command == "validate":
            print("Valid cron expression.")
        elif args.command == "explain":
            print(explain(cron))
        else:
            start = args.start if args.start is not None else datetime.now(timezone.utc)
            runs = next_runs(cron, start, args.tz, args.count)
            stamps = [run.isoformat() for run in runs]
            if args.json:
                print(json.dumps(stamps))
            else:
                print(*stamps, sep="\n")
    except CronError as exc:
        print(f"cronwise: {exc}", file=sys.stderr)
        return 2
    return 0
