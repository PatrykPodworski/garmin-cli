import json
from typing import Any

import pytest
from conftest import FakeClient

from garmin_cli.cli import main

SYNCED_DAY = {
    "calendarDate": "2026-07-05",
    "totalKilocalories": 2400.0,
    "activeKilocalories": 600.0,
    "bmrKilocalories": 1800.0,
    "restingHeartRate": 55,
    "bodyBatteryHighestValue": 90,
    "bodyBatteryLowestValue": 20,
    "averageStressLevel": 30,
    "totalSteps": 1000,
}


def test_stats_prints_summary(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(get_stats=SYNCED_DAY)

    code = main(["stats", "view", "2026-07-05"], connect=lambda: client)

    assert code == 0
    assert client.calls == [("get_stats", ("2026-07-05",), {})]
    out = capsys.readouterr()
    assert json.loads(out.out) == {
        "date": "2026-07-05",
        "total_kcal": 2400.0,
        "active_kcal": 600.0,
        "bmr_kcal": 1800.0,
        "resting_hr": 55,
        "body_battery_high": 90,
        "body_battery_low": 20,
        "avg_stress": 30,
    }
    assert out.err == ""


def test_stats_missing_optional_fields_are_null(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(get_stats={"totalKilocalories": 2400.0})

    assert main(["stats", "view", "2026-07-05"], connect=lambda: client) == 0
    assert json.loads(capsys.readouterr().out) == {
        "date": "2026-07-05",
        "total_kcal": 2400.0,
        "active_kcal": None,
        "bmr_kcal": None,
        "resting_hr": None,
        "body_battery_high": None,
        "body_battery_low": None,
        "avg_stress": None,
    }


@pytest.mark.parametrize(("reported", "printed"), [(-1, None), (0, None), (1, 1)])
def test_stats_avg_stress_below_1_is_null(
    reported: int, printed: int | None, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(
        get_stats={"totalKilocalories": 2400.0, "averageStressLevel": reported}
    )

    assert main(["stats", "view", "2026-07-05"], connect=lambda: client) == 0
    assert json.loads(capsys.readouterr().out)["avg_stress"] == printed


def test_stats_raw_keeps_avg_stress_sentinel(
    capsys: pytest.CaptureFixture[str],
) -> None:
    day = {"totalKilocalories": 2400.0, "averageStressLevel": -1}

    code = main(
        ["stats", "view", "--raw", "2026-07-05"],
        connect=lambda: FakeClient(get_stats=day),
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == day


@pytest.mark.parametrize(
    "stats", [{"calendarDate": "2026-07-05"}, {"totalKilocalories": None}]
)
def test_stats_not_synced_exits_1(
    stats: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        ["stats", "view", "2026-07-05"], connect=lambda: FakeClient(get_stats=stats)
    )

    assert code == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == (
        "garmin: No daily summary for 2026-07-05 yet. "
        "Sync your watch with Garmin Connect, then try again.\n"
    )


def test_stats_raw_prints_full_response(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        ["stats", "view", "--raw", "2026-07-05"],
        connect=lambda: FakeClient(get_stats=SYNCED_DAY),
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == SYNCED_DAY
