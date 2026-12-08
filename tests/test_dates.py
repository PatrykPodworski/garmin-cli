import argparse
from datetime import UTC, date, datetime, time, timedelta

import pytest

from garmin_cli.dates import add_date_argument, sleep_window


def parse(*argv: str) -> date:
    parser = argparse.ArgumentParser()
    add_date_argument(parser)
    day: date = parser.parse_args(argv).date
    return day


@pytest.mark.parametrize(
    ("argv", "days"),
    [
        pytest.param([], 0, id="default"),
        pytest.param(["today"], 0, id="today"),
        pytest.param(["yesterday"], -1, id="yesterday"),
        pytest.param(["tomorrow"], 1, id="tomorrow"),
    ],
)
def test_date_word_counts_from_today(argv: list[str], days: int) -> None:
    assert parse(*argv) == date.today() + timedelta(days=days)


def test_date_iso() -> None:
    assert parse("2026-07-05") == date(2026, 7, 5)


@pytest.mark.parametrize(
    ("wake_up", "start", "end", "window"),
    [
        pytest.param(
            date(2026, 7, 5),
            time(23, 40),
            time(7, 15),
            (datetime(2026, 7, 4, 23, 40), datetime(2026, 7, 5, 7, 15)),
            id="start-later-than-end-is-the-evening-before",
        ),
        pytest.param(
            date(2026, 7, 5),
            time(0, 30),
            time(7, 0),
            (datetime(2026, 7, 5, 0, 30), datetime(2026, 7, 5, 7, 0)),
            id="start-earlier-than-end-is-the-wake-up-date",
        ),
        pytest.param(
            date(2026, 7, 5),
            time(6, 45),
            time(6, 45),
            (datetime(2026, 7, 5, 6, 45), datetime(2026, 7, 5, 6, 45)),
            id="equal-times-are-the-wake-up-date",
        ),
        pytest.param(
            date(2027, 1, 1),
            time(22, 0),
            time(6, 0),
            (datetime(2026, 12, 31, 22, 0), datetime(2027, 1, 1, 6, 0)),
            id="crosses-month-and-year",
        ),
    ],
)
def test_sleep_window(
    wake_up: date, start: time, end: time, window: tuple[datetime, datetime]
) -> None:
    assert sleep_window(wake_up, start, end) == tuple(
        moment.replace(tzinfo=UTC) for moment in window
    )
