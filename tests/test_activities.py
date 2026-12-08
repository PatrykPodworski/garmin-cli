import json
from typing import Any

import pytest
from conftest import FakeClient, run_json
from garminconnect import GarminConnectConnectionError, GarminConnectNotFoundError

from garmin_cli.cli import main

RUN = {
    "activityId": 101,
    "activityName": "Morning Run",
    "startTimeLocal": "2026-07-05 07:00:00",
    "activityType": {"typeKey": "trail_running"},
    "duration": 1800.0,
    "distance": 6000.0,
    "averageSpeed": 4.0,
    "averageHR": 150.0,
    "maxHR": 175.0,
    "elevationGain": 80.0,
    "calories": 400.0,
    "aerobicTrainingEffect": 3.1,
    "anaerobicTrainingEffect": 1.2,
    "vO2MaxValue": 50.0,
    "polyline": "fake-polyline",
    "startLatitude": 1.0,
}
RIDE = {
    "activityId": 102,
    "startTimeLocal": "2026-07-04 18:00:00",
    "activityType": {"typeKey": "cycling"},
    "averageSpeed": 7.03,
}


def search(limit: int = 20, **query: str) -> tuple[str, tuple[str], dict[str, Any]]:
    """The activity search call for one page from the start."""
    params = {**query, "start": "0", "limit": str(limit)}
    return (
        "connectapi",
        ("/activitylist-service/activities/search/activities",),
        {"params": params},
    )


def test_activities_compact_list(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(get_activities=[RUN, RIDE])

    result = run_json(["activity", "list"], client, capsys)

    assert client.calls == [("get_activities", (0, 20), {"activitytype": None})]
    assert result == [
        {
            "id": 101,
            "date": "2026-07-05 07:00:00",
            "type": "trail_running",
            "name": "Morning Run",
            "duration_s": 1800.0,
            "distance_m": 6000.0,
            "avg_hr": 150.0,
            "max_hr": 175.0,
            "avg_pace_s_per_km": 250,
            "elevation_gain_m": 80.0,
            "calories": 400.0,
            "aerobic_te": 3.1,
            "anaerobic_te": 1.2,
            "vo2max": 50.0,
        },
        {
            "id": 102,
            "date": "2026-07-04 18:00:00",
            "type": "cycling",
            "avg_speed_kmh": 25.3,
        },
    ]


def test_activities_filters(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(connectapi=[RUN, RIDE])

    result = run_json(
        [
            "activity",
            "list",
            "--from",
            "2026-07-01",
            "--to",
            "2026-07-05",
            "--type",
            "running",
            "--limit",
            "1",
        ],
        client,
        capsys,
    )

    assert client.calls == [
        search(
            startDate="2026-07-01",
            endDate="2026-07-05",
            activityType="running",
            limit=1,
        )
    ]
    assert [a["id"] for a in result] == [101]


def test_activities_recent_by_type(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(get_activities=[])

    assert run_json(["activity", "list", "--type", "cycling"], client, capsys) == []
    assert client.calls == [("get_activities", (0, 20), {"activitytype": "cycling"})]


def test_activities_to_without_from(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(connectapi=[RUN])

    run_json(["activity", "list", "--to", "2026-07-05"], client, capsys)

    assert client.calls == [search(startDate="2000-01-01", endDate="2026-07-05")]


def test_activities_from_without_to(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(connectapi=[RUN])

    run_json(["activity", "list", "--from", "2026-07-01"], client, capsys)

    assert client.calls == [search(startDate="2026-07-01")]


def test_activities_without_type(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(get_activities=[{"activityId": 103}])

    assert run_json(["activity", "list"], client, capsys) == [{"id": 103}]


def test_activities_raw(capsys: pytest.CaptureFixture[str]) -> None:
    result = run_json(
        ["activity", "list", "--raw"], FakeClient(get_activities=[RUN]), capsys
    )

    assert result == [RUN]


SPLITS = {
    "activityId": 101,
    "lapDTOs": [
        {
            "distance": 1000.0,
            "duration": 300.0,
            "averageSpeed": 3.34,
            "averageHR": 140.0,
            "maxHR": 150.0,
            "startLatitude": 1.0,
            "startLongitude": 2.0,
        }
    ],
}
HR_ZONES = [{"zoneNumber": 1, "secsInZone": 120.0, "zoneLowBoundary": 100}]


DETAIL = {
    "activityId": 101,
    "activityName": "Morning Run",
    "activityTypeDTO": {"typeKey": "running"},
    "summaryDTO": {
        "startTimeLocal": "2026-07-05T07:00:00.0",
        "duration": 1800.0,
        "averageSpeed": 4.0,
        "trainingEffect": 3.1,
    },
    "geoPolylineDTO": {"polyline": [{"lat": 1.0, "lon": 2.0}]},
}


def activity_client(
    summary: dict[str, Any] = DETAIL,
    splits: dict[str, Any] = SPLITS,
    zones: list[dict[str, Any]] = HR_ZONES,
) -> FakeClient:
    return FakeClient(
        get_activity=summary,
        get_activity_splits=splits,
        get_activity_hr_in_timezones=zones,
    )


def test_activity_detail(capsys: pytest.CaptureFixture[str]) -> None:
    client = activity_client()

    result = run_json(["activity", "view", "101"], client, capsys)

    assert client.calls == [
        ("get_activity", ("101",), {}),
        ("get_activity_splits", ("101",), {}),
        ("get_activity_hr_in_timezones", ("101",), {}),
    ]
    assert result == {
        "id": 101,
        "date": "2026-07-05T07:00:00.0",
        "type": "running",
        "name": "Morning Run",
        "duration_s": 1800.0,
        "avg_pace_s_per_km": 250,
        "aerobic_te": 3.1,
        "laps": [
            {
                "duration_s": 300.0,
                "distance_m": 1000.0,
                "avg_hr": 140.0,
                "max_hr": 150.0,
                "avg_pace_s_per_km": 299,
            }
        ],
        "hr_zones": [{"zone": 1, "seconds": 120.0, "low_bpm": 100}],
    }
    assert not {"polyline", "geoPolylineDTO", "startLatitude"} & set(
        json.dumps(result).replace('"', " ").split()
    )


def test_activity_not_synced(capsys: pytest.CaptureFixture[str]) -> None:
    client = activity_client({"activityId": 101}, {}, [])

    result = run_json(["activity", "view", "101"], client, capsys)

    assert result == {"id": 101, "laps": [], "hr_zones": []}


class MissingActivity:
    def get_activity(self, _activity_id: str) -> Any:
        raise GarminConnectNotFoundError("Activity client error (404): Not Found")


def test_activity_not_found_exits_1(capsys: pytest.CaptureFixture[str]) -> None:
    client: Any = MissingActivity()

    assert main(["activity", "view", "999"], connect=lambda: client) == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == (
        "garmin: No activity with ID 999. Run 'garmin activity list' to list recent "
        "IDs.\n"
    )


def test_activity_raw(capsys: pytest.CaptureFixture[str]) -> None:
    client = activity_client()

    result = run_json(["activity", "view", "101", "--raw"], client, capsys)

    assert result["summary"] == DETAIL
    assert result["splits"]["lapDTOs"][0]["startLatitude"] == 1.0
    assert result["hr_zones"][0]["zoneNumber"] == 1


def never_connect() -> Any:
    raise AssertionError("connect was called")


@pytest.mark.parametrize("value", ["abc", "0", "-5", "1.5"])
@pytest.mark.parametrize("extra", [[], ["--raw"]])
def test_activity_invalid_id_exits_2_without_login(
    capsys: pytest.CaptureFixture[str], value: str, extra: list[str]
) -> None:
    with pytest.raises(SystemExit) as exit:
        main(["activity", "view", value, *extra], connect=never_connect)

    out = capsys.readouterr()
    assert (exit.value.code, out.out, out.err) == (
        2,
        "",
        f"garmin: Invalid activity ID '{value}'. Run 'garmin activity list' to list "
        "IDs.\n",
    )


def test_activity_takes_id_1(capsys: pytest.CaptureFixture[str]) -> None:
    client = activity_client()

    run_json(["activity", "view", "1"], client, capsys)

    assert client.calls[0] == ("get_activity", ("1",), {})


def test_activities_to_before_from_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def connect() -> FakeClient:
        raise AssertionError("connected")

    with pytest.raises(SystemExit) as exit:
        main(
            ["activity", "list", "--from", "2026-07-05", "--to", "2026-07-04"],
            connect=connect,
        )

    assert exit.value.code == 2
    assert capsys.readouterr() == (
        "",
        "garmin: --to 2026-07-04 is before --from 2026-07-05. Give a --to on or after "
        "--from.\n",
    )


def test_activities_same_day_range(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(connectapi=[RUN])

    run_json(
        ["activity", "list", "--from", "2026-07-05", "--to", "2026-07-05"],
        client,
        capsys,
    )

    assert client.calls == [search(startDate="2026-07-05", endDate="2026-07-05")]


class History:
    """An activity history, newest first, served one page at a time the way
    Garmin's activity search does. A request past `pages` pages raises, like a
    page Garmin fails to send."""

    def __init__(self, size: int, pages: int = 100) -> None:
        self.items = [{"activityId": 5000 - n} for n in range(size)]
        self.pages = pages
        self.calls: list[tuple[str, int, int, dict[str, str]]] = []

    def page(self, name: str, start: int, limit: int, **query: str) -> Any:
        self.calls.append((name, start, limit, query))
        if len(self.calls) > self.pages:
            raise GarminConnectConnectionError("Server error")
        return self.items[start : start + limit]

    def get_activities(
        self, start: int, limit: int, *, activitytype: str | None
    ) -> Any:
        query = {"activityType": activitytype} if activitytype else {}
        return self.page("get_activities", start, limit, **query)

    def connectapi(self, path: str, *, params: dict[str, str]) -> Any:
        assert path == "/activitylist-service/activities/search/activities"
        rest = {k: v for k, v in params.items() if k not in ("start", "limit")}
        return self.page("search", int(params["start"]), int(params["limit"]), **rest)


def test_activities_date_range_stops_at_the_limit(
    capsys: pytest.CaptureFixture[str],
) -> None:
    history = History(size=1000, pages=2)

    result = run_json(
        [
            "activity",
            "list",
            "--to",
            "2026-07-05",
            "--limit",
            "25",
            "--type",
            "running",
        ],
        history,
        capsys,
    )

    query = {
        "startDate": "2000-01-01",
        "endDate": "2026-07-05",
        "activityType": "running",
    }
    assert history.calls == [("search", 0, 20, query), ("search", 20, 5, query)]
    assert [a["id"] for a in result] == list(range(5000, 4975, -1))


def test_activities_date_range_stops_at_a_short_page(
    capsys: pytest.CaptureFixture[str],
) -> None:
    history = History(size=27, pages=2)

    result = run_json(
        ["activity", "list", "--from", "2026-07-01", "--limit", "50"], history, capsys
    )

    query = {"startDate": "2026-07-01"}
    assert history.calls == [("search", 0, 20, query), ("search", 20, 20, query)]
    assert [a["id"] for a in result] == list(range(5000, 4973, -1))


def test_activities_above_one_page(capsys: pytest.CaptureFixture[str]) -> None:
    history = History(size=1500, pages=2)

    result = run_json(["activity", "list", "--limit", "1001"], history, capsys)

    assert history.calls == [
        ("get_activities", 0, 1000, {}),
        ("get_activities", 1000, 1, {}),
    ]
    assert [a["id"] for a in result] == list(range(5000, 3999, -1))


def test_activities_history_shorter_than_the_limit(
    capsys: pytest.CaptureFixture[str],
) -> None:
    history = History(size=3, pages=1)

    result = run_json(["activity", "list", "--limit", "50"], history, capsys)

    assert history.calls == [("get_activities", 0, 50, {})]
    assert [a["id"] for a in result] == [5000, 4999, 4998]


def test_activities_date_range_without_an_answer(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(connectapi=None)

    assert run_json(["activity", "list", "--from", "2026-07-01"], client, capsys) == []
    assert client.calls == [search(startDate="2026-07-01")]
