"""Parts of Garmin's workout JSON that the step string and the strength workout file
share. The IDs are the ones in `garminconnect/workout.py`."""

from typing import Any


def condition(type_id: int, key: str, displayable: bool = True) -> dict[str, Any]:
    return {
        "conditionTypeId": type_id,
        "conditionTypeKey": key,
        "displayOrder": type_id,
        "displayable": displayable,
    }


def step_type(type_id: int, key: str) -> dict[str, Any]:
    return {"stepTypeId": type_id, "stepTypeKey": key, "displayOrder": type_id}


def target_type(type_id: int, key: str) -> dict[str, Any]:
    return {
        "workoutTargetTypeId": type_id,
        "workoutTargetTypeKey": key,
        "displayOrder": 1,
    }


def segments(sport: dict[str, Any], steps: list[Any]) -> list[dict[str, Any]]:
    """The `workoutSegments` of a workout with one segment."""
    return [{"segmentOrder": 1, "sportType": sport, "workoutSteps": steps}]


NO_TARGET = target_type(1, "no.target")
TIME = condition(2, "time")
REPEAT = step_type(6, "repeat")
ITERATIONS = condition(7, "iterations", displayable=False)
# The editor sends this value with a lap-button end, which has no value of its own.
LAP_END = {"endCondition": condition(1, "lap.button"), "endConditionValue": 10}
