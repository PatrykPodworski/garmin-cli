from typing import Any

import pytest
from conftest import FakeClient, run, run_json
from garminconnect import GarminConnectConnectionError, GarminConnectNotFoundError
from test_activities import DETAIL, HR_ZONES, SPLITS

PATH = "/activity-service/activity/101"
MANUAL = {**DETAIL, "metadataDTO": {"manualActivity": True}}
RECORDED = {**DETAIL, "metadataDTO": {"manualActivity": False}}
TYPES = [{"typeKey": "running"}, {"typeKey": "walking"}]
UPDATED = 'garmin: Updated activity "Morning Run" (ID 101).\n'


def edit_client(stored: dict[str, Any] = MANUAL, put: Any = None) -> FakeClient:
    client = FakeClient(
        get_activity=stored,
        get_activity_splits=SPLITS,
        get_activity_hr_in_timezones=HR_ZONES,
        get_activity_types=TYPES,
        put={} if put is None else put,
    )
    client.client = client
    return client


def put_body(client: FakeClient) -> dict[str, Any]:
    [(_, args, kwargs)] = [call for call in client.calls if call[0] == "put"]
    assert (args, kwargs["api"]) == (("connectapi", PATH), True)
    body: dict[str, Any] = kwargs["json"]
    return body


def edit(argv: list[str], client: FakeClient, capsys: Any) -> dict[str, Any]:
    code, _, err = run(["activity", "edit", "101", *argv], client, capsys)
    assert code == 0
    assert err.startswith("garmin: Updated activity ")
    return put_body(client)


@pytest.mark.parametrize(
    ("option", "sent"),
    [
        (["--name", " Park walk "], {"activityName": "Park walk"}),
        (["--type", "walking"], {"activityTypeDTO": {"typeKey": "walking"}}),
        (
            ["--start", "2026-07-05 06:15"],
            {"summaryDTO": {"startTimeLocal": "2026-07-05T06:15:00.000"}},
        ),
        (
            ["--duration", "35"],
            {"summaryDTO": {"duration": 2100, "elapsedDuration": 2100}},
        ),
        (["--distance", "4.3"], {"summaryDTO": {"distance": 4300.0}}),
        (["--distance", "0"], {"summaryDTO": {"distance": 0.0}}),
        (
            ["--calories", "266.7"],
            {
                "summaryDTO": {"calories": 266.7},
                "metadataDTO": {"autoCalcCalories": False},
            },
        ),
        (
            ["--tz", "Europe/London"],
            {
                "timeZoneUnitDTO": {"unitKey": "Europe/London"},
                "summaryDTO": {"startTimeLocal": "2026-07-05T07:00:00.000"},
            },
        ),
        (
            ["--tz", "Europe/London", "--start", "2026-07-05 06:15"],
            {
                "timeZoneUnitDTO": {"unitKey": "Europe/London"},
                "summaryDTO": {"startTimeLocal": "2026-07-05T06:15:00.000"},
            },
        ),
    ],
)
def test_activity_edit_sends_only_the_given_fields(
    capsys: pytest.CaptureFixture[str], option: list[str], sent: dict[str, Any]
) -> None:
    client = edit_client()

    assert edit(option, client, capsys) == {"activityId": 101, **sent}


def test_activity_edit_confirms_with_the_stored_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()

    code, _, err = run(["activity", "edit", "101", "--distance", "1"], client, capsys)

    assert (code, err) == (0, UPDATED)


def test_activity_edit_sends_every_option_at_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()
    argv = ["--name", "Park walk", "--type", "walking", "--start", "2026-07-05 06:15"]
    argv += ["--duration", "35", "--distance", "4.3", "--calories", "266.7"]

    code, _, err = run(["activity", "edit", "101", *argv], client, capsys)

    assert (code, err) == (0, 'garmin: Updated activity "Park walk" (ID 101).\n')
    assert put_body(client) == {
        "activityId": 101,
        "activityName": "Park walk",
        "activityTypeDTO": {"typeKey": "walking"},
        "summaryDTO": {
            "startTimeLocal": "2026-07-05T06:15:00.000",
            "duration": 2100,
            "elapsedDuration": 2100,
            "distance": 4300.0,
            "calories": 266.7,
        },
        "metadataDTO": {"autoCalcCalories": False},
    }


def test_activity_edit_prints_the_activity_read_after_the_write(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()

    result = run_json(["activity", "edit", "101", "--distance", "4.3"], client, capsys)

    assert result == run_json(["activity", "view", "101"], client, capsys)
    assert [name for name, *_ in client.calls][:5] == [
        "get_activity",
        "put",
        "get_activity",
        "get_activity_splits",
        "get_activity_hr_in_timezones",
    ]


def test_activity_edit_tz_without_stored_start_sends_only_the_zone(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client({**MANUAL, "summaryDTO": {}})

    assert edit(["--tz", "Europe/London"], client, capsys) == {
        "activityId": 101,
        "timeZoneUnitDTO": {"unitKey": "Europe/London"},
    }


def test_activity_edit_without_name_shows_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    stored = {key: value for key, value in MANUAL.items() if key != "activityName"}
    client = edit_client(stored)

    code, _, err = run(["activity", "edit", "101", "--distance", "1"], client, capsys)

    assert (code, err) == (0, "garmin: Updated activity 101.\n")


@pytest.mark.parametrize("option", [["--name", "Park walk"], ["--type", "walking"]])
def test_activity_edit_recorded_activity_takes_name_and_type(
    capsys: pytest.CaptureFixture[str], option: list[str]
) -> None:
    client = edit_client(RECORDED)

    code, _, _ = run(["activity", "edit", "101", *option], client, capsys)

    assert code == 0
    assert len(put_body(client)) == 2


@pytest.mark.parametrize(
    ("stored", "argv", "option"),
    [
        (RECORDED, ["--name", "Park walk", "--distance", "4.3"], "--distance"),
        (DETAIL, ["--start", "2026-07-05 06:15", "--calories", "9"], "--start"),
        ({**DETAIL, "metadataDTO": None}, ["--tz", "Europe/London"], "--tz"),
    ],
)
def test_activity_edit_recorded_activity_refuses_recorded_fields(
    capsys: pytest.CaptureFixture[str],
    stored: dict[str, Any],
    argv: list[str],
    option: str,
) -> None:
    client = edit_client(stored)

    assert run(["activity", "edit", "101", *argv], client, capsys) == (
        1,
        "",
        f"garmin: Activity 101 is a recording, so its {option} comes from the "
        "recording. Edit only --name or --type of a recorded activity.\n",
    )
    assert client.calls == [("get_activity", ("101",), {})]


def test_activity_edit_unknown_id_exits_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()
    client.responses["get_activity"] = GarminConnectNotFoundError("404")

    assert run(["activity", "edit", "999", "--distance", "1"], client, capsys) == (
        1,
        "",
        "garmin: No activity with ID 999. Run 'garmin activity list' to list recent "
        "IDs.\n",
    )
    assert client.calls == [("get_activity", ("999",), {})]


def test_activity_edit_unknown_type_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()

    assert run(["activity", "edit", "101", "--type", "walkng"], client, capsys) == (
        2,
        "",
        "garmin: Unknown activity type 'walkng'. Did you mean 'walking'?\n",
    )
    assert [name for name, *_ in client.calls] == ["get_activity", "get_activity_types"]


def test_activity_edit_garmin_error_exits_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client(put=GarminConnectConnectionError("500 Server Error"))

    code, out, err = run(["activity", "edit", "101", "--distance", "1"], client, capsys)

    assert (code, out) == (1, "")
    assert "Updated" not in err


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (
            [],
            "Nothing to change. Give --name, --type, --start, --duration, "
            "--distance, --calories or --tz.",
        ),
        (["--name", " "], "Invalid --name ' '. Give a name that is not blank."),
        (
            ["--start", "2026-07-05"],
            "Invalid time '2026-07-05'. Use 'YYYY-MM-DD HH:MM', "
            "for example '2026-07-05 18:30'.",
        ),
        (["--duration", "0"], "Invalid --duration '0'. Use whole minutes, 1 or more."),
        (
            ["--distance", "-1"],
            "Invalid --distance '-1'. Use kilometers, 0 or more, like 5.2.",
        ),
        (
            ["--calories", "0"],
            "Invalid --calories '0'. Use kilocalories, more than 0, like 266.7.",
        ),
        (
            ["--tz", "Mars/Olympus"],
            "Unknown time zone 'Mars/Olympus'. Pass --tz with an IANA name, "
            "for example --tz Europe/Warsaw.",
        ),
    ],
)
def test_activity_edit_invalid_arguments_exit_2(
    capsys: pytest.CaptureFixture[str], argv: list[str], message: str
) -> None:
    assert run(["activity", "edit", "101", *argv], None, capsys) == (
        2,
        "",
        f"garmin: {message}\n",
    )


@pytest.mark.parametrize("value", ["abc", "0"])
def test_activity_edit_invalid_id_exits_2(
    capsys: pytest.CaptureFixture[str], value: str
) -> None:
    code, out, err = run(["activity", "edit", value, "--distance", "1"], None, capsys)

    assert (code, out) == (2, "")
    assert err.startswith(f"garmin: Invalid activity ID '{value}'.")
