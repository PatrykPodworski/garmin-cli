import argparse
import os
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import NoReturn

LOCALTIME = Path("/etc/localtime")
# The words every date argument takes, as its help text shows them.
DATE_WORDS = "today | yesterday | tomorrow | YYYY-MM-DD"


def parse_date(value: str) -> date:
    if value == "today":
        return date.today()
    if value == "yesterday":
        return date.today() - timedelta(days=1)
    if value == "tomorrow":
        return date.today() + timedelta(days=1)
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid date '{value}'. Use today, yesterday, tomorrow or YYYY-MM-DD."
        ) from None


def wall_clock(timestamp_ms: int) -> datetime:
    # Garmin "Local" timestamps hold the wall-clock time encoded as UTC.
    return datetime.fromtimestamp(timestamp_ms / 1000, UTC)


def gmt_ms(local: datetime, offset_ms: int) -> int:
    """Epoch ms in GMT of `local`, a wall-clock time encoded as UTC that is
    `offset_ms` ahead of GMT."""
    return int(local.timestamp()) * 1000 - offset_ms


def sleep_window(wake_up: date, start: time, end: time) -> tuple[datetime, datetime]:
    """Wall-clock start and end, encoded as UTC, of a night that ends on `wake_up`.
    A start later than the end is on the evening before."""
    start_at = datetime.combine(wake_up, start, UTC)
    if start > end:
        start_at -= timedelta(days=1)
    return start_at, datetime.combine(wake_up, end, UTC)


def parse_time(value: str) -> time:
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid time '{value}'. Use HH:MM, for example 23:10."
        ) from None


def parse_datetime(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid time '{value}'. Use 'YYYY-MM-DD HH:MM', "
            "for example '2026-07-05 18:30'."
        ) from None


def local_time_zone() -> str | None:
    """The machine's IANA time zone name: `TZ`, else the zoneinfo path that
    /etc/localtime links to."""
    if name := os.environ.get("TZ"):
        return name
    try:
        target = str(LOCALTIME.readlink())
    except OSError:
        return None
    return target.partition("zoneinfo/")[2] or None


def add_date_argument(parser: argparse._ActionsContainer) -> None:
    parser.add_argument(
        "date",
        nargs="?",
        default=date.today(),
        type=parse_date,
        help=f"{DATE_WORDS} (default: today)",
    )


def check_range(
    start: date | None, end: date | None, fail: Callable[[str], NoReturn]
) -> None:
    """Exits 2 through `fail` when both bounds are set and `end` is before `start`."""
    if start and end and end < start:
        fail(f"--to {end} is before --from {start}. Give a --to on or after --from.")


def add_range_arguments(parser: argparse.ArgumentParser, default: date | None) -> None:
    help = DATE_WORDS
    if default:
        help += " (default: today)"
    for flag, dest in (("--from", "start"), ("--to", "end")):
        parser.add_argument(
            flag, dest=dest, metavar="DATE", default=default, type=parse_date, help=help
        )
