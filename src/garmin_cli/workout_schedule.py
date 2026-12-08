import argparse
import sys
from datetime import date
from typing import Any

from garmin_cli.client import Connect, GarminClient
from garmin_cli.dates import parse_date
from garmin_cli.workouts import fetch_workout, workout_id


def schedule(
    client: GarminClient, workout: dict[str, Any], day: date
) -> dict[str, Any]:
    """Puts a workout from the library on the calendar and returns the entry as
    `garmin workout calendar` prints it."""
    entry = client.schedule_workout(workout["workoutId"], day.isoformat())
    return {
        "schedule_id": entry.get("workoutScheduleId"),
        "date": day.isoformat(),
        "workout_id": workout["workoutId"],
        "name": workout.get("workoutName"),
    }


def schedule_workout(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    entry = schedule(client, fetch_workout(client, args.id), args.date)
    print(
        f'garmin: Scheduled workout "{entry["name"]}" (ID {entry["workout_id"]}) '
        f"for {entry['date']}.",
        file=sys.stderr,
    )
    return entry


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    schedule_parser = commands.add_parser(
        "schedule",
        help="put a workout on the calendar",
        description="Puts a workout from the workout library on the Garmin Connect "
        "calendar. The watch gets it on its next sync.",
        epilog="example:\n  garmin workout schedule 987654321 2026-07-10",
    )
    schedule_parser.add_argument(
        "id", type=workout_id, help="workout ID from 'garmin workout list'"
    )
    schedule_parser.add_argument(
        "date", type=parse_date, help="today | yesterday | tomorrow | YYYY-MM-DD"
    )
    schedule_parser.set_defaults(run=schedule_workout)
