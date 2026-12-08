import argparse
from typing import Any

from garmin_cli.arguments import positive_id
from garmin_cli.client import Connect
from garmin_cli.errors import not_found
from garmin_cli.output import note

LISTING = "Run 'garmin workout calendar' to list schedule IDs."


schedule_id = positive_id("schedule", LISTING)


def unschedule_workout(args: argparse.Namespace, connect: Connect) -> Any:
    with not_found(f"No calendar entry with schedule ID {args.schedule_id}.", LISTING):
        connect().unschedule_workout(args.schedule_id)
    note(f"Removed calendar entry {args.schedule_id}.")
    return {"unscheduled": args.schedule_id}


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    unschedule_parser = commands.add_parser(
        "unschedule",
        help="take one entry off the calendar",
        description="Takes one entry off the Garmin Connect calendar. The workout "
        "stays in the workout library.",
        epilog="example:\n  garmin workout unschedule 123456789",
    )
    unschedule_parser.add_argument(
        "schedule_id",
        type=schedule_id,
        metavar="SCHEDULE_ID",
        help="schedule_id from 'garmin workout calendar'",
    )
    unschedule_parser.set_defaults(run=unschedule_workout)
