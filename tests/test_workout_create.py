import io
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from conftest import FakeClient, run
from garminconnect import GarminConnectConnectionError

WORKOUT = {
    "workoutName": "Easy Intervals",
    "sportType": {"sportTypeId": 1, "sportTypeKey": "running"},
    "workoutSegments": [
        {
            "segmentOrder": 1,
            "sportType": {"sportTypeId": 1, "sportTypeKey": "running"},
            "workoutSteps": [
                {
                    "type": "ExecutableStepDTO",
                    "stepOrder": 1,
                    "stepType": {"stepTypeId": 1, "stepTypeKey": "warmup"},
                    "endCondition": {"conditionTypeId": 2, "conditionTypeKey": "time"},
                    "endConditionValue": 600,
                }
            ],
        }
    ],
}
CREATED = {
    "workoutId": 555,
    "workoutName": "Easy Intervals",
    "estimatedDurationInSecs": 1650,
}
SHOWN = {
    "id": 555,
    "name": "Easy Intervals",
    "estimated_duration_min": 27.5,
    "scheduled": None,
}
CREATED_LINE = 'garmin: Created workout "Easy Intervals" (ID 555).\n'


def add_client(created: Any = CREATED, scheduled: Any = None) -> FakeClient:
    return FakeClient(
        upload_workout=created,
        schedule_workout=scheduled or {"workoutScheduleId": 9, "calendarDate": "x"},
    )


def write(tmp_path: Path, text: str) -> str:
    path = tmp_path / "workout.json"
    path.write_text(text)
    return str(path)


def test_workout_create_uploads_the_file_unchanged(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client()
    path = write(tmp_path, json.dumps(WORKOUT))

    code, out, err = run(["workout", "create", "--file", path], client, capsys)

    assert (code, json.loads(out), err) == (0, SHOWN, CREATED_LINE)
    assert client.calls == [("upload_workout", (WORKOUT,), {})]


def test_workout_create_reads_stdin(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = add_client()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(WORKOUT)))

    code, out, err = run(["workout", "create", "--file", "-"], client, capsys)

    assert (code, json.loads(out), err) == (0, SHOWN, CREATED_LINE)
    assert client.calls == [("upload_workout", (WORKOUT,), {})]


@pytest.mark.parametrize(
    ("value", "day"),
    [
        ("2026-10-11", "2026-10-11"),
        ("today", date.today().isoformat()),
        ("yesterday", (date.today() - timedelta(days=1)).isoformat()),
    ],
)
def test_workout_create_schedules_the_new_workout(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, value: str, day: str
) -> None:
    client = add_client()
    path = write(tmp_path, json.dumps(WORKOUT))

    code, out, err = run(
        ["workout", "create", "--file", path, "--schedule", value], client, capsys
    )

    assert (code, json.loads(out)) == (0, {**SHOWN, "scheduled": day})
    assert err == (
        f'garmin: Created workout "Easy Intervals" (ID 555) and scheduled it for '
        f"{day}.\n"
    )
    assert client.calls == [
        ("upload_workout", (WORKOUT,), {}),
        ("schedule_workout", (555, day), {}),
    ]


def test_workout_create_without_duration_prints_null(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client({"workoutId": 555, "workoutName": "Easy Intervals"})

    code, out, _ = run(
        ["workout", "create", "--file", write(tmp_path, json.dumps(WORKOUT))],
        client,
        capsys,
    )

    assert (code, json.loads(out)) == (0, {**SHOWN, "estimated_duration_min": None})


# A workout sent without a duration estimate, or with `null`, shows Garmin's 0 (#247).
@pytest.mark.parametrize(
    "sent", [WORKOUT, {**WORKOUT, "estimatedDurationInSecs": None}]
)
def test_workout_create_without_sent_estimate_prints_the_stored_0(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, sent: Any
) -> None:
    client = add_client({**CREATED, "estimatedDurationInSecs": 0})

    code, out, _ = run(
        ["workout", "create", "--file", write(tmp_path, json.dumps(sent))],
        client,
        capsys,
    )

    assert (code, json.loads(out)) == (0, {**SHOWN, "estimated_duration_min": 0.0})
    assert '"estimated_duration_min": 0.0,' in out


def test_workout_create_invalid_schedule_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client()
    path = write(tmp_path, json.dumps(WORKOUT))

    result = run(
        ["workout", "create", "--file", path, "--schedule", "soon"], client, capsys
    )

    assert result == (
        2,
        "",
        "garmin: Invalid date 'soon'. Use today, yesterday, tomorrow or YYYY-MM-DD.\n",
    )
    assert client.calls == []


def test_workout_create_missing_file_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client()
    path = str(tmp_path / "nope.json")

    result = run(["workout", "create", "--file", path], client, capsys)

    assert result == (
        2,
        "",
        f"garmin: Cannot read '{path}' (No such file or directory). Pass a workout "
        "JSON file, or '-' for stdin.\n",
    )
    assert client.calls == []


def test_workout_create_binary_file_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client()
    path = tmp_path / "workout.json"
    path.write_bytes(b"\xff\xfe\x00")

    result = run(["workout", "create", "--file", str(path)], client, capsys)

    assert result == (
        2,
        "",
        f"garmin: Cannot read '{path}' (not UTF-8 text). Pass a workout JSON file, "
        "or '-' for stdin.\n",
    )
    assert client.calls == []


def test_workout_create_invalid_json_names_the_line(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client()
    path = write(tmp_path, '{\n  "workoutName": "x"\n  "sportType": {}\n}')

    result = run(["workout", "create", "--file", path], client, capsys)

    assert result == (
        2,
        "",
        f"garmin: Invalid JSON in '{path}' at line 3, column 3: Expecting ',' "
        "delimiter. Fix it and try again.\n",
    )
    assert client.calls == []


def test_workout_create_invalid_json_on_stdin_says_stdin(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = add_client()
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    result = run(["workout", "create", "--file", "-"], client, capsys)

    assert result == (
        2,
        "",
        "garmin: Invalid JSON in stdin at line 1, column 1: Expecting value. Fix it "
        "and try again.\n",
    )
    assert client.calls == []


@pytest.mark.parametrize("text", ["[]", '"workout"', "null"])
def test_workout_create_non_object_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, text: str
) -> None:
    client = add_client()
    path = write(tmp_path, text)

    result = run(["workout", "create", "--file", path], client, capsys)

    assert result == (
        2,
        "",
        f"garmin: The workout in '{path}' is not a JSON object. Pass one workout "
        "object with workoutName, sportType and workoutSegments.\n",
    )
    assert client.calls == []


@pytest.mark.parametrize(
    ("missing", "named"),
    [
        (["workoutName"], "workoutName"),
        (["sportType"], "sportType"),
        (["workoutSegments"], "workoutSegments"),
        (["workoutName", "workoutSegments"], "workoutName, workoutSegments"),
    ],
)
def test_workout_create_missing_key_exits_2(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    missing: list[str],
    named: str,
) -> None:
    client = add_client()
    workout = {key: value for key, value in WORKOUT.items() if key not in missing}
    path = write(tmp_path, json.dumps(workout))

    result = run(["workout", "create", "--file", path], client, capsys)

    assert result == (
        2,
        "",
        f"garmin: The workout in '{path}' has no {named}. A workout needs "
        "workoutName, sportType and workoutSegments.\n",
    )
    assert client.calls == []


def test_workout_create_from_name_and_steps_schedules_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = add_client()

    code, _, err = run(
        ["workout", "create", "Easy Intervals", "run 5km", "--schedule", "2026-10-11"],
        client,
        capsys,
    )

    assert code == 0
    assert err == (
        'garmin: Created workout "Easy Intervals" (ID 555) and scheduled it for '
        "2026-10-11.\n"
    )
    assert [call[0] for call in client.calls] == ["upload_workout", "schedule_workout"]
    assert client.calls[0][1][0]["workoutName"] == "Easy Intervals"


HELP = "Run 'garmin workout create --help'."


@pytest.mark.parametrize(
    ("words", "message"),
    [
        ([], f"Missing NAME and STEPS, or --file, for 'garmin workout create'. {HELP}"),
        (["Easy Intervals"], f"Missing STEPS for 'garmin workout create'. {HELP}"),
        (
            ["Easy Intervals", "run 5km", "--file", "workout.json"],
            f"Give either NAME and STEPS or --file, not both. {HELP}",
        ),
        (
            ["Easy Intervals", "--file", "workout.json"],
            f"Give either NAME and STEPS or --file, not both. {HELP}",
        ),
        (
            ["Easy Intervals", "run 5km", "--strength"],
            "Option '--strength' reads its workout from --file. Add --file FILE, or "
            "drop --strength to give steps.",
        ),
        (
            [" ", "run 5km"],
            "The workout name is empty. Give a name, like 'Intervals'.",
        ),
    ],
)
def test_workout_create_invalid_input_exits_2_without_calls(
    capsys: pytest.CaptureFixture[str], words: list[str], message: str
) -> None:
    client = add_client()

    result = run(["workout", "create", *words], client, capsys)

    assert result == (2, "", f"garmin: {message}\n")
    assert client.calls == []


def test_workout_create_upload_error_exits_1(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client(GarminConnectConnectionError("API Error 400"))
    path = write(tmp_path, json.dumps(WORKOUT))

    code, out, err = run(
        ["workout", "create", "--file", path, "--schedule", "2026-10-11"],
        client,
        capsys,
    )

    assert (code, out) == (1, "")
    assert err == (
        "garmin: Garmin Connect rejected the request (HTTP 400). Check the values you "
        "gave, or rerun with --debug to see Garmin's response.\n"
    )
    assert [call[0] for call in client.calls] == ["upload_workout"]


def test_workout_create_schedule_error_says_the_workout_exists(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = add_client(scheduled=GarminConnectConnectionError("API Error 500"))
    path = write(tmp_path, json.dumps(WORKOUT))

    code, out, err = run(
        ["workout", "create", "--file", path, "--schedule", "2026-10-11"],
        client,
        capsys,
    )

    assert (code, out) == (1, "")
    first, second = err.splitlines()
    assert first == (
        'garmin: Created workout "Easy Intervals" (ID 555) but did not schedule it. '
        "Schedule it in Garmin Connect; running this command again creates a "
        "second copy."
    )
    assert second.startswith("garmin: Could not reach Garmin Connect")
