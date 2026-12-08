import json
from typing import Any

import pytest
from conftest import run
from test_workout_create import CREATED_LINE, SHOWN, add_client

EXAMPLE = "warmup 10min; 6x(run 400m @3:50-4:00; recovery 90s); cooldown 10min"
RUNNING = {"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1}
NO_TARGET = {
    "workoutTargetTypeId": 1,
    "workoutTargetTypeKey": "no.target",
    "displayOrder": 1,
}
TIME = {
    "conditionTypeId": 2,
    "conditionTypeKey": "time",
    "displayOrder": 2,
    "displayable": True,
}
DISTANCE = {
    "conditionTypeId": 3,
    "conditionTypeKey": "distance",
    "displayOrder": 3,
    "displayable": True,
}
LAP = {
    "conditionTypeId": 1,
    "conditionTypeKey": "lap.button",
    "displayOrder": 1,
    "displayable": True,
}
TYPE_IDS = {"warmup": 1, "cooldown": 2, "interval": 3, "recovery": 4}


def step(order: int, kind: str, **fields: Any) -> dict[str, Any]:
    type_id = TYPE_IDS[kind]
    return {
        "type": "ExecutableStepDTO",
        "stepOrder": order,
        "stepType": {
            "stepTypeId": type_id,
            "stepTypeKey": kind,
            "displayOrder": type_id,
        },
        "targetType": NO_TARGET,
        **fields,
    }


def workout(*steps: dict[str, Any], seconds: int | None = None) -> dict[str, Any]:
    estimate = {} if seconds is None else {"estimatedDurationInSecs": seconds}
    return {
        "workoutName": "Easy Intervals",
        "sportType": RUNNING,
        "workoutSegments": [
            {"segmentOrder": 1, "sportType": RUNNING, "workoutSteps": list(steps)}
        ],
        **estimate,
    }


def uploaded(steps: str, capsys: pytest.CaptureFixture[str]) -> Any:
    client = add_client()

    code, _, err = run(["workout", "create", "Easy Intervals", steps], client, capsys)

    assert (code, err) == (0, CREATED_LINE)
    [(name, (payload,), _)] = client.calls
    assert name == "upload_workout"
    return payload


def test_steps_full_example_payload(capsys: pytest.CaptureFixture[str]) -> None:
    client = add_client()

    code, out, err = run(
        ["workout", "create", "Easy Intervals", EXAMPLE], client, capsys
    )

    assert (code, json.loads(out), err) == (0, SHOWN, CREATED_LINE)
    pace = {
        "workoutTargetTypeId": 6,
        "workoutTargetTypeKey": "pace.zone",
        "displayOrder": 1,
    }
    assert client.calls == [
        (
            "upload_workout",
            (
                workout(
                    step(1, "warmup", endCondition=TIME, endConditionValue=600.0),
                    {
                        "type": "RepeatGroupDTO",
                        "stepOrder": 2,
                        "stepType": {
                            "stepTypeId": 6,
                            "stepTypeKey": "repeat",
                            "displayOrder": 6,
                        },
                        "numberOfIterations": 6,
                        "endCondition": {
                            "conditionTypeId": 7,
                            "conditionTypeKey": "iterations",
                            "displayOrder": 7,
                            "displayable": False,
                        },
                        "endConditionValue": 6,
                        "workoutSteps": [
                            step(
                                3,
                                "interval",
                                endCondition=DISTANCE,
                                endConditionValue=400.0,
                                targetType=pace,
                                targetValueOne=1000 / 240,
                                targetValueTwo=1000 / 230,
                            ),
                            step(
                                4, "recovery", endCondition=TIME, endConditionValue=90.0
                            ),
                        ],
                    },
                    step(5, "cooldown", endCondition=TIME, endConditionValue=600.0),
                    seconds=2304,
                ),
            ),
            {},
        )
    ]


@pytest.mark.parametrize(
    ("end", "condition", "value", "seconds"),
    [
        ("90s", TIME, 90.0, 90),
        ("10min", TIME, 600.0, 600),
        ("1.5min", TIME, 90.0, 90),
        ("1h", TIME, 3600.0, 3600),
        ("400m", DISTANCE, 400.0, None),
        ("5km", DISTANCE, 5000.0, None),
        ("0.1km", DISTANCE, 100.0, None),
    ],
)
def test_steps_time_and_distance_end(
    capsys: pytest.CaptureFixture[str],
    end: str,
    condition: dict[str, Any],
    value: float,
    seconds: int | None,
) -> None:
    payload = uploaded(f"run {end}", capsys)

    assert payload == workout(
        step(1, "interval", endCondition=condition, endConditionValue=value),
        seconds=seconds,
    )


def test_steps_lap_end(capsys: pytest.CaptureFixture[str]) -> None:
    payload = uploaded("cooldown lap", capsys)

    assert payload == workout(
        step(1, "cooldown", endCondition=LAP, endConditionValue=10)
    )


@pytest.mark.parametrize("zone", [1, 2, 5])
def test_steps_heart_rate_zone_target(
    capsys: pytest.CaptureFixture[str], zone: int
) -> None:
    payload = uploaded(f"run 20min @z{zone}", capsys)

    assert payload == workout(
        step(
            1,
            "interval",
            endCondition=TIME,
            endConditionValue=1200.0,
            targetType={
                "workoutTargetTypeId": 4,
                "workoutTargetTypeKey": "heart.rate.zone",
                "displayOrder": 1,
            },
            zoneNumber=zone,
        ),
        seconds=1200,
    )


def test_steps_equal_paces_are_one_pace(capsys: pytest.CaptureFixture[str]) -> None:
    payload = uploaded("run 1km @12:30-12:30", capsys)

    [segment] = payload["workoutSegments"]
    [only] = segment["workoutSteps"]
    assert (only["targetValueOne"], only["targetValueTwo"]) == (1000 / 750, 1000 / 750)


def test_steps_repeat_without_spaces_and_extra_whitespace(
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = uploaded("  3 x ( run 1km ;recovery 2min )  ;  cooldown 5min ", capsys)

    [segment] = payload["workoutSegments"]
    repeat, cooldown = segment["workoutSteps"]
    assert repeat["numberOfIterations"] == 3
    assert [s["stepOrder"] for s in repeat["workoutSteps"]] == [2, 3]
    assert cooldown == step(4, "cooldown", endCondition=TIME, endConditionValue=300.0)


@pytest.mark.parametrize(
    ("steps", "seconds"),
    [
        ("run 1km @4:00-4:20", 250),
        ("run 400m @3:50-4:00", 94),
        ("run 333m @5:00-5:00", 100),
        ("run 1km @3:00-3:00; recovery 2min", 300),
        ("warmup 10min; 3x(run 1km @4:50-5:10; recovery 90s); cooldown 5min", 2070),
        ("run 30min @z2; 2x(run 2km @4:30-4:40)", 2900),
        ("warmup 10min; run lap", None),
        ("3x(run 1km @4:00-4:20; recovery lap)", None),
        ("warmup 10min; run 5km", None),
        ("run 20min; run 1km @z3", None),
    ],
)
def test_steps_estimated_duration(
    capsys: pytest.CaptureFixture[str], steps: str, seconds: int | None
) -> None:
    payload = uploaded(steps, capsys)

    assert payload.get("estimatedDurationInSecs") == seconds


def test_steps_estimate_shows_when_garmin_stores_none(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = add_client({"workoutId": 555, "workoutName": "Easy Intervals"})

    code, out, _ = run(["workout", "create", "Easy Intervals", EXAMPLE], client, capsys)

    assert (code, json.loads(out)) == (0, {**SHOWN, "estimated_duration_min": 38.4})


ENDS = "Use a time (90s, 10min, 1h), a distance (400m, 5km) or lap."
TARGETS = "Use a pace range per km like @3:50-4:00, or a heart-rate zone @z1 to @z5."


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ("", f"No steps given. Pass steps like '{EXAMPLE}'."),
        ("  ", f"No steps given. Pass steps like '{EXAMPLE}'."),
        (
            "jog 10min",
            "Unknown step kind 'jog' in 'jog 10min'. Use warmup, run, recovery or "
            "cooldown.",
        ),
        (
            "interval 10min",
            "Unknown step kind 'interval' in 'interval 10min'. Use warmup, run, "
            "recovery or cooldown.",
        ),
        ("warmup 10", f"Invalid end '10' in 'warmup 10'. {ENDS}"),
        ("warmup 10mins", f"Invalid end '10mins' in 'warmup 10mins'. {ENDS}"),
        ("run 0s", f"Invalid end '0s' in 'run 0s'. {ENDS}"),
        (
            "run 400m @4:00-3:50",
            "Pace range '@4:00-3:50' in 'run 400m @4:00-3:50' starts with the slower "
            "pace. Give the faster pace first, like @3:50-4:00.",
        ),
        ("run 400m @fast", f"Invalid target '@fast' in 'run 400m @fast'. {TARGETS}"),
        ("run 400m @z6", f"Invalid target '@z6' in 'run 400m @z6'. {TARGETS}"),
        (
            "run 400m @3:60-4:00",
            f"Invalid target '@3:60-4:00' in 'run 400m @3:60-4:00'. {TARGETS}",
        ),
        (
            "run 400m @0:50-4:00",
            f"Invalid target '@0:50-4:00' in 'run 400m @0:50-4:00'. {TARGETS}",
        ),
        (
            "run",
            "Invalid step 'run'. Write a step as KIND END [@TARGET], like 'run 400m "
            "@3:50-4:00'.",
        ),
        (
            "run 400m @z2 fast",
            "Invalid step 'run 400m @z2 fast'. Write a step as KIND END [@TARGET], "
            "like 'run 400m @3:50-4:00'.",
        ),
        (
            "warmup 10min; run 1km; 6x(run 400m; recovery 90s",
            "Repeat '6x(run 400m; recovery 90s' has no closing ')'. Add ')' after its "
            "last step.",
        ),
        (
            "warmup 10min; run 400m); cooldown 5min",
            "Unexpected ')' in 'run 400m)'. Remove it, or open the repeat with 'Nx('.",
        ),
        (
            "4x(run 1km; 2x(run 200m; recovery 1min))",
            "Repeat '2x(run 200m; recovery 1min)' is inside another repeat. Repeats do "
            "not nest: write its steps out.",
        ),
        (
            "0x(run 1km)",
            "Repeat '0x(run 1km)' runs 0 times. Give a count from 1, like '6x(...)'.",
        ),
        (
            "warmup 10min;; cooldown 5min",
            "Empty step in 'warmup 10min;; cooldown 5min'. Remove the extra ';' or add "
            "the missing step.",
        ),
        (
            "warmup 10min; 6x()",
            "Empty step in '6x()'. Remove the extra ';' or add the missing step.",
        ),
        (
            "warmup 10min; 6x(run 400m;)",
            "Empty step in '6x(run 400m;)'. Remove the extra ';' or add the missing "
            "step.",
        ),
    ],
)
def test_steps_parse_error_exits_2_without_calls(
    capsys: pytest.CaptureFixture[str], steps: str, message: str
) -> None:
    client = add_client()

    result = run(["workout", "create", "Easy Intervals", steps], client, capsys)

    assert result == (2, "", f"garmin: {message}\n")
    assert client.calls == []
