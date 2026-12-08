import argparse
import sys
from typing import Any

from garmin_cli import strength
from garmin_cli.client import Connect
from garmin_cli.errors import GarminCliError
from garmin_cli.workout_create import read_strength, read_workout
from garmin_cli.workouts import describe, fetch_workout, workout_id


def edit_workout(args: argparse.Namespace, connect: Connect) -> Any:
    workout = read_strength(args) if args.strength else read_workout(args)
    client = connect()
    target = fetch_workout(client, args.id)
    if args.strength:
        sport = (target.get("sportType") or {}).get("sportTypeKey")
        if sport != strength.STRENGTH["sportTypeKey"]:
            raise GarminCliError(
                f"Workout {args.id} is not a strength workout.",
                "Check the ID with 'garmin workout list', or edit it without "
                "--strength.",
            )
        # The short format has no owner, which the `--raw` round trip carries.
        workout = {**workout, "ownerId": target.get("ownerId")}
    client.update_workout(args.id, workout)
    print(
        f'garmin: Updated workout "{workout["workoutName"]}" (ID {args.id}).',
        file=sys.stderr,
    )
    stored = fetch_workout(client, args.id)
    # Garmin can answer 0 for a strength workout (#125); show the estimate sent.
    if not stored.get("estimatedDurationInSecs"):
        sent = workout.get("estimatedDurationInSecs")
        stored = {**stored, "estimatedDurationInSecs": sent}
    return describe(stored)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    edit_parser = commands.add_parser(
        "edit",
        help="replace a workout in the workout library",
        description="Replaces a workout in the Garmin Connect workout library with "
        "the workout in Garmin's own JSON format, the shape 'garmin workout view ID "
        "--raw' prints. --strength reads the short strength workout file of 'garmin "
        "workout create --strength' instead. The workout keeps its ID and its "
        "calendar entries.",
        epilog="example:\n  garmin workout edit 987654321 --file intervals.json",
    )
    edit_parser.add_argument(
        "id", type=workout_id, help="workout ID from 'garmin workout list'"
    )
    edit_parser.add_argument(
        "--file",
        required=True,
        help="workout JSON file, or - to read stdin",
    )
    edit_parser.add_argument(
        "--strength",
        action="store_true",
        help="read --file as a strength workout in the 'garmin workout create "
        "--strength' format",
    )
    edit_parser.set_defaults(run=edit_workout, parser=edit_parser)
