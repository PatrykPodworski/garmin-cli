import argparse
from datetime import datetime
from typing import Any

from garmin_cli.activities import (
    activity_record,
    add_activity_id,
    fetch_activity,
    nonblank_name,
    require_type,
)
from garmin_cli.activity_create import (
    kilocalories,
    kilometers,
    minutes,
    require_time_zone,
)
from garmin_cli.arguments import fail
from garmin_cli.client import Connect
from garmin_cli.dates import parse_datetime
from garmin_cli.errors import GarminCliError
from garmin_cli.output import note

OPTIONS = (
    "--name",
    "--type",
    "--start",
    "--duration",
    "--distance",
    "--calories",
    "--tz",
)
# Garmin takes these from the recording of an activity that is not manual.
MANUAL_ONLY = OPTIONS[2:]


def changes(args: argparse.Namespace, stored: dict[str, Any]) -> dict[str, Any]:
    """The PUT body: Garmin changes only the fields it is sent."""
    body: dict[str, Any] = {"activityId": int(args.id)}
    summary: dict[str, Any] = {}
    if args.name is not None:
        body["activityName"] = args.name
    if args.type is not None:
        body["activityTypeDTO"] = {"typeKey": args.type}
    if args.tz is not None:
        body["timeZoneUnitDTO"] = {"unitKey": args.tz}
    start = args.start
    stored_start = (stored.get("summaryDTO") or {}).get("startTimeLocal")
    if start is None and args.tz is not None and stored_start is not None:
        # A new zone alone keeps the start time in UTC and moves the local time;
        # sending the local time keeps that instead.
        start = datetime.fromisoformat(stored_start)
    if start is not None:
        summary["startTimeLocal"] = start.isoformat(timespec="milliseconds")
    if args.duration is not None:
        # Garmin keeps the elapsed time when it is sent only the duration.
        summary["duration"] = summary["elapsedDuration"] = args.duration * 60
    if args.distance is not None:
        summary["distance"] = args.distance * 1000
    if args.calories is not None:
        summary["calories"] = args.calories
        body["metadataDTO"] = {"autoCalcCalories": False}
    if summary:
        body["summaryDTO"] = summary
    return body


def edit_activity(args: argparse.Namespace, connect: Connect) -> Any:
    given = [option for option in OPTIONS if getattr(args, option[2:]) is not None]
    if not given:
        fail(
            args, f"Nothing to change. Give {', '.join(OPTIONS[:-1])} or {OPTIONS[-1]}."
        )
    if args.tz is not None:
        require_time_zone(args, args.tz)
    client = connect()
    stored = fetch_activity(client, args.id)
    recorded = [option for option in given if option in MANUAL_ONLY]
    if recorded and not (stored.get("metadataDTO") or {}).get("manualActivity"):
        raise GarminCliError(
            f"Activity {args.id} is a recording, so its {recorded[0]} comes from the "
            "recording.",
            "Edit only --name or --type of a recorded activity.",
        )
    if args.type is not None:
        types = [kind["typeKey"] for kind in client.get_activity_types()]
        require_type(args, args.type, types)
    client.client.put(
        "connectapi",
        f"/activity-service/activity/{args.id}",
        json=changes(args, stored),
        api=True,
    )
    name = args.name or stored.get("activityName")
    what = f'"{name}" (ID {args.id})' if name is not None else args.id
    note(f"Updated activity {what}.")
    return activity_record(client, args.id)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    edit_parser = commands.add_parser(
        "edit",
        help="change an activity's name, type, time, distance or calories",
        description="Changes an activity in Garmin Connect and prints it as "
        "'garmin activity view ID' does. Only the options given change. A recorded "
        "activity takes only --name and --type. Garmin does not estimate the "
        "calories again: give --calories with a new distance or duration.",
        epilog="example:\n  garmin activity edit 1234567890 --distance 4.3 "
        "--calories 266.7",
    )
    add_activity_id(edit_parser)
    edit_parser.add_argument("--name", type=nonblank_name, help="new activity name")
    edit_parser.add_argument(
        "--type", help="Garmin type key: running, cycling, strength_training, ..."
    )
    edit_parser.add_argument(
        "--start",
        type=parse_datetime,
        metavar="'YYYY-MM-DD HH:MM'",
        help="local start time, in the activity's time zone or --tz",
    )
    edit_parser.add_argument("--duration", type=minutes, help="whole minutes")
    edit_parser.add_argument("--distance", type=kilometers, help="kilometers")
    edit_parser.add_argument(
        "--calories", type=kilocalories, metavar="KCAL", help="kilocalories burned"
    )
    edit_parser.add_argument(
        "--tz",
        metavar="ZONE",
        help="IANA time zone, like Europe/Warsaw; alone it keeps the local start time",
    )
    edit_parser.set_defaults(run=edit_activity)
