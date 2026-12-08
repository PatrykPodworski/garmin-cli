"""The step string that `garmin workout create` and `garmin workout edit --steps` take,
like `warmup 10min; 6x(run 400m @3:50-4:00; recovery 90s); cooldown 10min`, turned into
Garmin's workout JSON. The IDs are the ones in `garminconnect/workout.py`."""

import argparse
import itertools
import re
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from garmin_cli.strength import LAP_VALUE, NO_TARGET, condition, step_type

EXAMPLE = "warmup 10min; 6x(run 400m @3:50-4:00; recovery 90s); cooldown 10min"
RUNNING = {"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1}
KINDS = {
    "warmup": step_type(1, "warmup"),
    "cooldown": step_type(2, "cooldown"),
    "run": step_type(3, "interval"),
    "recovery": step_type(4, "recovery"),
}
TIME = condition(2, "time")
DISTANCE = condition(3, "distance")
# The end condition of each unit and its value in seconds or meters.
UNITS = {
    "s": (TIME, 1),
    "min": (TIME, 60),
    "h": (TIME, 3600),
    "m": (DISTANCE, 1),
    "km": (DISTANCE, 1000),
}
ENDS = "a time (90s, 10min, 1h), a distance (400m, 5km) or lap"
TARGETS = "a pace range per km like @3:50-4:00, or a heart-rate zone @z1 to @z5"
STEP = re.compile(r"(\S+)\s+(\S+)(?:\s+(\S+))?")
REPEAT = re.compile(r"(\d+)\s*x\s*\((.*)\)", re.DOTALL)
END = re.compile(r"(\d+(?:\.\d+)?)(s|min|h|m|km)")
PACE = re.compile(r"@([1-9]\d*):([0-5]\d)-([1-9]\d*):([0-5]\d)")
ZONE = re.compile(r"@z([1-5])")


def parse_steps(text: str) -> dict[str, Any]:
    """The `sportType` and `workoutSegments` of a running workout with the steps
    in `text`. Raises `ArgumentTypeError` naming the bad step."""
    if not text.strip():
        raise argparse.ArgumentTypeError(
            f"No steps given. Pass steps like '{EXAMPLE}'."
        )
    order = itertools.count(1)
    steps = [parse_item(piece, order) for piece in split(text, text.strip())]
    workout: dict[str, Any] = {
        "sportType": RUNNING,
        "workoutSegments": [
            {"segmentOrder": 1, "sportType": RUNNING, "workoutSteps": steps}
        ],
    }
    # Garmin computes no estimate for a running workout sent without one (#224).
    if (seconds := duration(steps)) is not None:
        workout["estimatedDurationInSecs"] = round(seconds)
    return workout


def duration(steps: list[dict[str, Any]]) -> float | None:
    """Seconds the steps take: a time end as given, a distance end at the middle
    of its pace range, a repeat times its count. None when a step has no known
    time: a lap-button end, or a distance end without a pace target."""
    seconds = 0.0
    for step in steps:
        if "workoutSteps" in step:
            took = duration(step["workoutSteps"])
            took = None if took is None else step["numberOfIterations"] * took
        else:
            took = step_duration(step)
        if took is None:
            return None
        seconds += took
    return seconds


def step_duration(step: dict[str, Any]) -> float | None:
    end = step["endCondition"]["conditionTypeKey"]
    if end == "time":
        return float(step["endConditionValue"])
    if end == "distance" and step["targetType"] == target_type(6, "pace.zone"):
        # The limits are speeds in m/s; average the time at each.
        meters: float = step["endConditionValue"]
        slow: float = step["targetValueOne"]
        fast: float = step["targetValueTwo"]
        return (meters / slow + meters / fast) / 2
    return None


def split(text: str, where: str) -> list[str]:
    """The steps in `text`, cut at the semicolons outside a repeat. `where` names
    `text` in errors."""
    pieces: list[str] = []
    depth = start = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                raise argparse.ArgumentTypeError(
                    f"Unexpected ')' in '{text[start : index + 1].strip()}'. Remove "
                    "it, or open the repeat with 'Nx('."
                )
        elif char == ";" and depth == 0:
            pieces.append(text[start:index].strip())
            start = index + 1
    pieces.append(text[start:].strip())
    if depth:
        raise argparse.ArgumentTypeError(
            f"Repeat '{pieces[-1]}' has no closing ')'. Add ')' after its last step."
        )
    if "" in pieces:
        raise argparse.ArgumentTypeError(
            f"Empty step in '{where}'. Remove the extra ';' or add the missing step."
        )
    return pieces


def parse_item(piece: str, order: Iterator[int], nested: bool = False) -> Any:
    """One step or repeat group. Each takes the next number from `order`, a repeat
    before its steps."""
    if not (group := REPEAT.fullmatch(piece)):
        return parse_step(piece, next(order))
    if nested:
        raise argparse.ArgumentTypeError(
            f"Repeat '{piece}' is inside another repeat. Repeats do not nest: write "
            "its steps out."
        )
    count = int(group[1])
    if count < 1:
        raise argparse.ArgumentTypeError(
            f"Repeat '{piece}' runs 0 times. Give a count from 1, like '6x(...)'."
        )
    return {
        "type": "RepeatGroupDTO",
        "stepOrder": next(order),
        "stepType": step_type(6, "repeat"),
        "numberOfIterations": count,
        "endCondition": condition(7, "iterations", displayable=False),
        "endConditionValue": count,
        "workoutSteps": [
            parse_item(child, order, nested=True) for child in split(group[2], piece)
        ],
    }


def parse_step(piece: str, order: int) -> dict[str, Any]:
    if not (words := STEP.fullmatch(piece)):
        raise argparse.ArgumentTypeError(
            f"Invalid step '{piece}'. Write a step as KIND END [@TARGET], like "
            "'run 400m @3:50-4:00'."
        )
    kind, end, target = words.groups()
    if kind not in KINDS:
        raise argparse.ArgumentTypeError(
            f"Unknown step kind '{kind}' in '{piece}'. Use warmup, run, recovery or "
            "cooldown."
        )
    return {
        "type": "ExecutableStepDTO",
        "stepOrder": order,
        "stepType": KINDS[kind],
        **parse_end(end, piece),
        **parse_target(target, piece),
    }


def parse_end(end: str, piece: str) -> dict[str, Any]:
    if end == "lap":
        return {
            "endCondition": condition(1, "lap.button"),
            "endConditionValue": LAP_VALUE,
        }
    if not (match := END.fullmatch(end)) or not Decimal(match[1]):
        raise argparse.ArgumentTypeError(
            f"Invalid end '{end}' in '{piece}'. Use {ENDS}."
        )
    end_condition, factor = UNITS[match[2]]
    # Decimal, so 0.1km is 100.0 meters, not 100.00000000000001.
    return {
        "endCondition": end_condition,
        "endConditionValue": float(Decimal(match[1]) * factor),
    }


def parse_target(target: str | None, piece: str) -> dict[str, Any]:
    if target is None:
        return {"targetType": NO_TARGET}
    if zone := ZONE.fullmatch(target):
        return {
            "targetType": target_type(4, "heart.rate.zone"),
            "zoneNumber": int(zone[1]),
        }
    if not (pace := PACE.fullmatch(target)):
        raise argparse.ArgumentTypeError(
            f"Invalid target '{target}' in '{piece}'. Use {TARGETS}."
        )
    fast = int(pace[1]) * 60 + int(pace[2])
    slow = int(pace[3]) * 60 + int(pace[4])
    if fast > slow:
        raise argparse.ArgumentTypeError(
            f"Pace range '{target}' in '{piece}' starts with the slower pace. Give "
            f"the faster pace first, like @{pace[3]}:{pace[4]}-{pace[1]}:{pace[2]}."
        )
    # Garmin keeps pace as speed in m/s, so the slower pace is the lower limit.
    return {
        "targetType": target_type(6, "pace.zone"),
        "targetValueOne": 1000 / slow,
        "targetValueTwo": 1000 / fast,
    }


def target_type(type_id: int, key: str) -> dict[str, Any]:
    return {
        "workoutTargetTypeId": type_id,
        "workoutTargetTypeKey": key,
        "displayOrder": 1,
    }
