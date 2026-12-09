import argparse
from datetime import date, timedelta
from typing import Any

from garmin_cli.activities import collect
from garmin_cli.arguments import add_limit_argument, add_raw_argument, positive_id
from garmin_cli.client import Connect, GarminClient
from garmin_cli.dates import DATE_WORDS, check_range, parse_date
from garmin_cli.errors import not_found
from garmin_cli.exercises import display_name
from garmin_cli.output import compact

# Workouts per `get_workouts` call, the library's default limit.
PAGE = 100
LIST_IDS = "Run 'garmin workout list' to list IDs."
DURATION = "estimatedDurationInSecs"


workout_id = positive_id("workout", LIST_IDS)


def add_workout_id(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "id", type=workout_id, help="workout ID from 'garmin workout list'"
    )


def workout_name(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError(
            "The workout name is empty. Give a name, like 'Intervals'."
        )
    return value


def with_sent_estimate(stored: dict[str, Any], sent: dict[str, Any]) -> dict[str, Any]:
    """The workout Garmin stored, with the duration estimate garmin-cli sent when
    Garmin stored 0 or none (#125). Without a sent estimate, Garmin's value stays
    (#247)."""
    if stored.get(DURATION) or sent.get(DURATION) is None:
        return stored
    return {**stored, DURATION: sent[DURATION]}


def minutes(seconds: float | None) -> float | None:
    return None if seconds is None else seconds / 60


def summarize(raw: dict[str, Any]) -> dict[str, Any]:
    summary = {
        "id": raw.get("workoutId"),
        "name": raw.get("workoutName"),
        "sport": (raw.get("sportType") or {}).get("sportTypeKey"),
        "estimated_duration_min": minutes(raw.get(DURATION)),
        "created": raw.get("createdDate"),
        "updated": raw.get("updateDate"),
    }
    return compact(summary)


def summarize_step(raw: dict[str, Any]) -> dict[str, Any]:
    step = {
        "type": (raw.get("stepType") or {}).get("stepTypeKey"),
        "exercise": display_name(raw.get("category"), raw.get("exerciseName")),
        "iterations": raw.get("numberOfIterations"),
        "end": (raw.get("endCondition") or {}).get("conditionTypeKey"),
        "end_value": raw.get("endConditionValue"),
        "weight": raw.get("weightValue"),
        "weight_unit": (raw.get("weightUnit") or {}).get("unitKey"),
        "target": (raw.get("targetType") or {}).get("workoutTargetTypeKey"),
        "target_low": raw.get("targetValueOne"),
        "target_high": raw.get("targetValueTwo"),
        "description": raw.get("description"),
    }
    if "workoutSteps" in raw:
        step["steps"] = [summarize_step(child) for child in raw["workoutSteps"]]
    return compact(step)


def workouts(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    found = collect(client.get_workouts, args.limit, PAGE)
    if args.raw:
        return found
    return [summarize(w) for w in found]


def fetch_workout(client: GarminClient, workout_id: int) -> dict[str, Any]:
    with not_found(f"No workout with ID {workout_id}.", LIST_IDS):
        return client.get_workout_by_id(workout_id)


def describe(raw: dict[str, Any]) -> dict[str, Any]:
    # ponytail: a multisport workout's segments are joined into one step list;
    # add a `segments` key if those workouts need their boundaries.
    steps = [
        summarize_step(step)
        for segment in raw.get("workoutSegments") or []
        for step in segment.get("workoutSteps") or []
    ]
    # Unlike the summary keys, `note` stays when empty: `null` (#228).
    return {**summarize(raw), "note": raw.get("description") or None, "steps": steps}


def workout(args: argparse.Namespace, connect: Connect) -> Any:
    raw = fetch_workout(connect(), args.id)
    return raw if args.raw else describe(raw)


def calendar(args: argparse.Namespace, connect: Connect) -> Any:
    start = args.start
    end = args.end or start + timedelta(weeks=4)
    check_range(start, end, args.parser.fail)
    client = connect()
    first = start.year * 12 + start.month - 1
    last = end.year * 12 + end.month - 1
    found = [
        item
        for month in range(first, last + 1)
        for item in client.get_scheduled_workouts(month // 12, month % 12 + 1).get(
            "calendarItems", []
        )
        if item.get("itemType") == "workout"
        and start.isoformat() <= item["date"] <= end.isoformat()
    ]
    found.sort(key=lambda item: item["date"])
    if args.raw:
        return found
    return [
        {
            "schedule_id": item.get("id"),
            "date": item["date"],
            "workout_id": item.get("workoutId"),
            "name": item.get("title"),
        }
        for item in found
    ]


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    list_parser = commands.add_parser(
        "list",
        help="workouts in the workout library, newest first",
        description="Workouts in the workout library, newest first. --limit caps the "
        "count (default 20).",
        epilog="example:\n  garmin workout list --limit 5",
    )
    add_limit_argument(list_parser, "workouts")
    add_raw_argument(list_parser)
    list_parser.set_defaults(run=workouts)
    view_parser = commands.add_parser(
        "view",
        help="one workout with its steps",
        description="One workout from the workout library by its ID, with its steps.",
        epilog="example:\n  garmin workout view 987654321",
    )
    add_workout_id(view_parser)
    add_raw_argument(view_parser)
    view_parser.set_defaults(run=workout)
    calendar_parser = commands.add_parser(
        "calendar",
        help="workouts on the calendar, by date",
        description="Workouts on the Garmin Connect calendar, by date. Each entry "
        "has the schedule_id that 'garmin workout unschedule' takes.",
        epilog="example:\n  garmin workout calendar --from 2026-07-01 --to 2026-07-31",
    )
    for flag, dest, default, shown in (
        ("--from", "start", date.today(), "today"),
        ("--to", "end", None, "4 weeks after --from"),
    ):
        calendar_parser.add_argument(
            flag,
            dest=dest,
            metavar="DATE",
            default=default,
            type=parse_date,
            help=f"{DATE_WORDS} (default: {shown})",
        )
    add_raw_argument(calendar_parser)
    calendar_parser.set_defaults(run=calendar)
