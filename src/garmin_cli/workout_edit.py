import argparse
import sys
from typing import Any

from garmin_cli import strength
from garmin_cli.client import Connect, GarminClient
from garmin_cli.errors import GarminCliError
from garmin_cli.steps import RUNNING, parse_steps
from garmin_cli.workout_create import check_strength, read_strength, read_workout
from garmin_cli.workouts import describe, fetch_workout, workout_id, workout_name

# Garmin's estimates for the old steps; a workout with new steps goes without, as a
# new one does.
ESTIMATES = ("estimatedDurationInSecs", "estimatedDistanceInMeters")


def sport_of(workout: dict[str, Any]) -> Any:
    return (workout.get("sportType") or {}).get("sportTypeKey")


def check_input(args: argparse.Namespace) -> None:
    check_strength(args)
    if args.file is not None and (args.steps is not None or args.name is not None):
        args.parser.fail(
            "Give either --file or --steps and --name, not both. --file replaces the "
            "whole workout."
        )
    if args.file is None and args.steps is None and args.name is None:
        args.parser.fail(
            f"Missing --steps, --name or --file for '{args.parser.prog}'. Run "
            f"'{args.parser.prog} --help'."
        )


def change(args: argparse.Namespace, target: dict[str, Any]) -> dict[str, Any]:
    """The target with the steps and name given, the rest unchanged."""
    workout = dict(target)
    if args.steps is not None:
        if sport_of(target) != RUNNING["sportTypeKey"]:
            raise GarminCliError(
                f"Workout {args.id} is not a running workout.",
                "Check the ID with 'garmin workout list', or edit it with --file.",
            )
        for key in ESTIMATES:
            workout.pop(key, None)
        workout |= args.steps
    if args.name is not None:
        workout["workoutName"] = args.name
    return workout


def edit_workout(args: argparse.Namespace, connect: Connect) -> Any:
    check_input(args)
    if args.file is None:
        client = connect()
        workout = change(args, fetch_workout(client, args.id))
        return update(args, client, workout)
    workout = read_strength(args) if args.strength else read_workout(args)
    client = connect()
    target = fetch_workout(client, args.id)
    if args.strength:
        if sport_of(target) != strength.STRENGTH["sportTypeKey"]:
            raise GarminCliError(
                f"Workout {args.id} is not a strength workout.",
                "Check the ID with 'garmin workout list', or edit it without "
                "--strength.",
            )
        # The short format has no owner, which the `--raw` round trip carries.
        workout = {**workout, "ownerId": target.get("ownerId")}
    return update(args, client, workout)


def update(
    args: argparse.Namespace, client: GarminClient, workout: dict[str, Any]
) -> Any:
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
        description="Changes a workout in the Garmin Connect workout library. "
        "--steps replaces the steps of a running workout and --name its name; the "
        "rest stays. --file replaces the whole workout with one in Garmin's own JSON "
        "format, the shape 'garmin workout view ID --raw' prints, and --strength "
        "reads the short strength workout file of 'garmin workout create --strength' "
        "instead. The workout keeps its ID and its calendar entries.",
        epilog="example:\n  garmin workout edit 987654321 --steps 'warmup 15min; "
        "5x(run 1km @4:10-4:20; recovery 2min); cooldown 10min'",
    )
    edit_parser.add_argument(
        "id", type=workout_id, help="workout ID from 'garmin workout list'"
    )
    edit_parser.add_argument(
        "--steps",
        type=parse_steps,
        help="new running steps, written as STEPS of 'garmin workout create'",
    )
    edit_parser.add_argument("--name", type=workout_name, help="new workout name")
    edit_parser.add_argument(
        "--file",
        help="workout JSON file, or - to read stdin",
    )
    edit_parser.add_argument(
        "--strength",
        action="store_true",
        help="read --file as a strength workout in the 'garmin workout create "
        "--strength' format",
    )
    edit_parser.set_defaults(run=edit_workout, parser=edit_parser)
