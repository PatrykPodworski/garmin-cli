import argparse
from typing import Any

from garmin_cli.client import Connect
from garmin_cli.output import delete_or_preview
from garmin_cli.workouts import add_workout_id, fetch_workout


def delete_workout(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    name = fetch_workout(client, args.id).get("workoutName")
    what = f'"{name}"' if name is not None else f"workout {args.id}"
    return delete_or_preview(
        args.dry_run, what, args.id, lambda: client.delete_workout(args.id)
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    delete_parser = commands.add_parser(
        "delete",
        help="delete a workout and its calendar entries",
        description="Deletes a workout from the Garmin Connect workout library "
        "without asking, with its calendar entries. --dry-run shows what would be "
        "deleted.",
        epilog="example:\n  garmin workout delete 987654321 --dry-run",
    )
    add_workout_id(delete_parser)
    delete_parser.add_argument(
        "--dry-run", action="store_true", help="show the workout, delete nothing"
    )
    delete_parser.set_defaults(run=delete_workout)
