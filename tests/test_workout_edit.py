import io
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import FakeClient, run
from garminconnect import GarminConnectConnectionError, GarminConnectNotFoundError
from test_strength import PLAN, STRENGTH, UPLOADED
from test_workout_create import WORKOUT, write
from test_workouts import DETAIL, SUMMARY

from garmin_cli.steps import parse_steps

SHOWN = {
    **SUMMARY,
    "note": "fake description",
    "steps": [
        {"type": "warmup", "end": "time", "end_value": 600.0, "target": "no.target"},
        {
            "type": "repeat",
            "iterations": 4,
            "steps": [
                {
                    "type": "interval",
                    "end": "distance",
                    "end_value": 1000.0,
                    "target": "pace.zone",
                    "target_low": 3.7,
                    "target_high": 4.0,
                    "description": "fake step note",
                }
            ],
        },
    ],
}
UPDATED_LINE = 'garmin: Updated workout "Easy Intervals" (ID 501).\n'
# Garmin can store 0 as a strength workout's duration (#125).
STRENGTH_TARGET = {
    **DETAIL,
    "ownerId": 90001,
    "sportType": STRENGTH,
    "estimatedDurationInSecs": 0,
}


def edit_client(found: Any = DETAIL, updated: Any = None) -> FakeClient:
    return FakeClient(get_workout_by_id=found, update_workout=updated or {})


def test_workout_edit_replaces_the_workout(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client()
    path = write(tmp_path, json.dumps(WORKOUT))

    code, out, err = run(["workout", "edit", "501", "--file", path], client, capsys)

    assert (code, json.loads(out), err) == (0, SHOWN, UPDATED_LINE)
    assert client.calls == [
        ("get_workout_by_id", (501,), {}),
        ("update_workout", (501, WORKOUT), {}),
        ("get_workout_by_id", (501,), {}),
    ]


def test_workout_edit_reads_stdin(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = edit_client()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(WORKOUT)))

    code, out, err = run(["workout", "edit", "501", "--file", "-"], client, capsys)

    assert (code, json.loads(out), err) == (0, SHOWN, UPDATED_LINE)
    assert client.calls[1] == ("update_workout", (501, WORKOUT), {})


def test_workout_edit_unknown_id_exits_1_without_update(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client(GarminConnectNotFoundError("API Error 404"))
    path = write(tmp_path, json.dumps(WORKOUT))

    result = run(["workout", "edit", "501", "--file", path], client, capsys)

    assert result == (
        1,
        "",
        "garmin: No workout with ID 501. Run 'garmin workout list' to list IDs.\n",
    )
    assert [call[0] for call in client.calls] == ["get_workout_by_id"]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("{", "Invalid JSON in"),
        ("[]", "is not a JSON object"),
        (json.dumps({"workoutName": "x"}), "has no sportType, workoutSegments"),
    ],
)
def test_workout_edit_invalid_input_exits_2_without_calls(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, text: str, problem: str
) -> None:
    client = edit_client()
    path = write(tmp_path, text)

    code, out, err = run(["workout", "edit", "501", "--file", path], client, capsys)

    assert (code, out) == (2, "")
    assert problem in err
    assert client.calls == []


def test_workout_edit_missing_file_exits_2_without_calls(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client()
    path = str(tmp_path / "nope.json")

    code, out, err = run(["workout", "edit", "501", "--file", path], client, capsys)

    assert (code, out) == (2, "")
    assert err.startswith(f"garmin: Cannot read '{path}'")
    assert client.calls == []


@pytest.mark.parametrize("value", ["0", "abc"])
def test_workout_edit_invalid_id_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, value: str
) -> None:
    client = edit_client()
    path = write(tmp_path, json.dumps(WORKOUT))

    result = run(["workout", "edit", value, "--file", path], client, capsys)

    assert result == (
        2,
        "",
        f"garmin: Invalid workout ID '{value}'. Run 'garmin workout list' to list "
        "IDs.\n",
    )
    assert client.calls == []


def test_workout_edit_update_error_exits_1(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client(updated=GarminConnectConnectionError("API Error 400"))
    path = write(tmp_path, json.dumps(WORKOUT))

    code, out, err = run(["workout", "edit", "501", "--file", path], client, capsys)

    assert (code, out) == (1, "")
    assert err == (
        "garmin: Garmin Connect rejected the request (HTTP 400). Check the values you "
        "gave, or rerun with --debug to see Garmin's response.\n"
    )
    assert [call[0] for call in client.calls] == [
        "get_workout_by_id",
        "update_workout",
    ]


STEPS = "warmup 15min; 5x(run 1km @4:10-4:20; recovery 2min); cooldown 10min"


def test_workout_edit_steps_replace_the_steps_and_keep_the_rest(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()

    code, out, err = run(["workout", "edit", "501", "--steps", STEPS], client, capsys)

    assert (code, json.loads(out)) == (0, SHOWN)
    assert err == 'garmin: Updated workout "Test Intervals" (ID 501).\n'
    [_, (name, (workout_id, sent), _), _] = client.calls
    assert (name, workout_id) == ("update_workout", 501)
    kept = {
        key: value
        for key, value in DETAIL.items()
        if key not in ("workoutSegments", "sportType")
        and not key.startswith("estimated")
    }
    assert sent == {**kept, **parse_steps(STEPS)}
    assert sent.get("estimatedDurationInSecs") == 3375


def test_workout_edit_name_keeps_the_steps(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client()

    code, _, err = run(["workout", "edit", "501", "--name", "Hills"], client, capsys)

    assert (code, err) == (0, 'garmin: Updated workout "Hills" (ID 501).\n')
    assert client.calls[1] == (
        "update_workout",
        (501, {**DETAIL, "workoutName": "Hills"}),
        {},
    )


def test_workout_edit_steps_and_name(capsys: pytest.CaptureFixture[str]) -> None:
    client = edit_client()

    code, _, _ = run(
        ["workout", "edit", "501", "--steps", "run 5km", "--name", "Hills"],
        client,
        capsys,
    )

    sent = client.calls[1][1][1]
    assert (code, sent["workoutName"]) == (0, "Hills")
    assert sent["workoutSegments"] == parse_steps("run 5km")["workoutSegments"]
    # DETAIL's estimate is for the old steps; 5 km without a pace has none.
    assert "estimatedDurationInSecs" not in sent


def test_workout_edit_steps_unknown_id_exits_1_without_update(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client(GarminConnectNotFoundError("API Error 404"))

    result = run(["workout", "edit", "501", "--steps", "run 5km"], client, capsys)

    assert result == (
        1,
        "",
        "garmin: No workout with ID 501. Run 'garmin workout list' to list IDs.\n",
    )
    assert [call[0] for call in client.calls] == ["get_workout_by_id"]


def test_workout_edit_steps_refuse_another_sport(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = edit_client(STRENGTH_TARGET)

    result = run(["workout", "edit", "501", "--steps", "run 5km"], client, capsys)

    assert result == (
        1,
        "",
        "garmin: Workout 501 is not a running workout. Check the ID with 'garmin "
        "workout list', or edit it with --file.\n",
    )
    assert [call[0] for call in client.calls] == ["get_workout_by_id"]


MISSING = (
    "Missing --steps, --name or --file for 'garmin workout edit'. Run 'garmin "
    "workout edit --help'."
)
NOT_BOTH = (
    "Give either --file or --steps and --name, not both. --file replaces the whole "
    "workout."
)


@pytest.mark.parametrize(
    ("words", "message"),
    [
        ([], MISSING),
        (["--steps", "run 5km", "--file", "workout.json"], NOT_BOTH),
        (["--name", "Hills", "--file", "workout.json"], NOT_BOTH),
        (
            ["--steps", "run 5km", "--strength"],
            "Option '--strength' reads its workout from --file. Add --file FILE, or "
            "drop --strength to give steps.",
        ),
        (
            ["--steps", "jog 5km"],
            "Unknown step kind 'jog' in 'jog 5km'. Use warmup, run, recovery or "
            "cooldown.",
        ),
        (["--name", ""], "The workout name is empty. Give a name, like 'Intervals'."),
    ],
)
def test_workout_edit_invalid_options_exit_2_without_calls(
    capsys: pytest.CaptureFixture[str], words: list[str], message: str
) -> None:
    client = edit_client()

    result = run(["workout", "edit", "501", *words], client, capsys)

    assert result == (2, "", f"garmin: {message}\n")
    assert client.calls == []


# A workout sent without a duration estimate, or with `null`, shows Garmin's 0 (#247).
@pytest.mark.parametrize(
    "sent", [WORKOUT, {**WORKOUT, "estimatedDurationInSecs": None}]
)
def test_workout_edit_without_sent_estimate_prints_the_stored_0(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, sent: Any
) -> None:
    client = edit_client({**DETAIL, "estimatedDurationInSecs": 0})
    path = write(tmp_path, json.dumps(sent))

    code, out, err = run(["workout", "edit", "501", "--file", path], client, capsys)

    assert (code, json.loads(out), err) == (
        0,
        {**SHOWN, "estimated_duration_min": 0.0},
        UPDATED_LINE,
    )
    assert '"estimated_duration_min": 0.0,' in out


def test_workout_edit_strength_rebuilds_the_workout_from_the_short_format(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client(STRENGTH_TARGET)
    path = write(tmp_path, json.dumps(PLAN))

    code, out, err = run(
        ["workout", "edit", "501", "--strength", "--file", path], client, capsys
    )

    assert (code, json.loads(out), err) == (
        0,
        {**SHOWN, "sport": "strength_training", "estimated_duration_min": 12.03},
        'garmin: Updated workout "Upper A" (ID 501).\n',
    )
    assert client.calls == [
        ("get_workout_by_id", (501,), {}),
        ("update_workout", (501, {**UPLOADED, "ownerId": 90001}), {}),
        ("get_workout_by_id", (501,), {}),
    ]


@pytest.mark.parametrize("sport", [{"sportTypeKey": "running"}, None])
def test_workout_edit_strength_refuses_another_sport(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, sport: Any
) -> None:
    client = edit_client({**DETAIL, "sportType": sport})
    path = write(tmp_path, json.dumps(PLAN))

    result = run(
        ["workout", "edit", "501", "--strength", "--file", path], client, capsys
    )

    assert result == (
        1,
        "",
        "garmin: Workout 501 is not a strength workout. Check the ID with 'garmin "
        "workout list', or edit it without --strength.\n",
    )
    assert [call[0] for call in client.calls] == ["get_workout_by_id"]


def test_workout_edit_strength_invalid_file_exits_2_without_calls(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client()
    path = write(tmp_path, json.dumps({"name": "Upper A"}))

    result = run(
        ["workout", "edit", "501", "--strength", "--file", path], client, capsys
    )

    assert result == (
        2,
        "",
        f"garmin: The workout in '{path}' has no blocks. Add \"blocks\", a list of "
        '{"sets": N, "steps": [...]}.\n',
    )
    assert client.calls == []


def test_workout_edit_strength_rejects_garmin_json(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    client = edit_client()
    path = write(tmp_path, json.dumps(WORKOUT))

    result = run(
        ["workout", "edit", "501", "--strength", "--file", path], client, capsys
    )

    assert result == (
        2,
        "",
        f"garmin: The workout in '{path}' has an unknown key 'workoutName'. Use only "
        "name, note, warmup, blocks, cooldown.\n",
    )
    assert client.calls == []
