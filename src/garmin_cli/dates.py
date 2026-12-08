import argparse
import os
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import NoReturn

LOCALTIME = Path("/etc/localtime")
# The words every date argument takes, as its help text shows them.
DATE_WORDS = "today | yesterday | tomorrow | YYYY-MM-DD"


def _strptime(value: str, fmt: str, message: str) -> datetime:
    """`value` read with `fmt`; an argparse error with `message` when it does not
    match."""
    try:
        return datetime.strptime(value, fmt)
    except ValueError:
        raise argparse.ArgumentTypeError(message) from None


def parse_date(value: str) -> date:
    if value == "today":
        return date.today()
    if value == "yesterday":
        return date.today() - timedelta(days=1)
    if value == "tomorrow":
        return date.today() + timedelta(days=1)
    return _strptime(
        value,
        "%Y-%m-%d",
        f"Invalid date '{value}'. Use today, yesterday, tomorrow or YYYY-MM-DD.",
    ).date()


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
    return _strptime(
        value, "%H:%M", f"Invalid time '{value}'. Use HH:MM, for example 23:10."
    ).time()


def parse_datetime(value: str) -> datetime:
    return _strptime(
        value,
        "%Y-%m-%d %H:%M",
        f"Invalid time '{value}'. Use 'YYYY-MM-DD HH:MM', "
        "for example '2026-07-05 18:30'.",
    )


def local_time(value: str) -> str:
    """The --at time of a weigh-in or reading, as an ISO timestamp."""
    return _strptime(
        value,
        "%Y-%m-%d %H:%M",
        f"Invalid --at '{value}'. Use 'YYYY-MM-DD HH:MM' in local time.",
    ).isoformat()


def minute_text(iso: str) -> str:
    """`2026-07-05T07:30:00` -> `2026-07-05 07:30`."""
    return iso[:16].replace("T", " ")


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
