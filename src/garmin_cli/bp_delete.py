import argparse
from typing import Any

from garmin_cli.arguments import positive_id
from garmin_cli.client import Connect
from garmin_cli.dates import DATE_WORDS, parse_date
from garmin_cli.errors import GarminCliError
from garmin_cli.health import bp_readings, bp_record
from garmin_cli.output import delete_or_preview

reading_id = positive_id(
    "reading", "Run 'garmin bp list --from DATE --to DATE' to list IDs."
)


def delete_bp(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    day = args.date.isoformat()
    data = client.get_blood_pressure(day, day)
    reading = next(
        (reading for reading in bp_readings(data) if reading.get("version") == args.id),
        None,
    )
    if reading is None:
        raise GarminCliError(
            f"No blood pressure reading with ID {args.id} on {day}.",
            f"Run 'garmin bp list --from {day} --to {day}' to list its IDs.",
        )
    record = bp_record(reading)
    at = record["time"][:5]
    what = f"the reading of {day} {at} ({record['systolic']}/{record['diastolic']})"
    return delete_or_preview(
        args.dry_run,
        what,
        args.id,
        lambda: client.delete_blood_pressure(str(args.id), day),
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    delete_parser = commands.add_parser(
        "delete",
        help="delete a blood pressure reading",
        description="Deletes a blood pressure reading from Garmin Connect without "
        "asking. --dry-run shows what would be deleted.",
        epilog="example:\n  garmin bp delete 1752345679012 --date 2026-07-05 --dry-run",
    )
    delete_parser.add_argument(
        "id", type=reading_id, help="reading ID from 'garmin bp list'"
    )
    delete_parser.add_argument(
        "--date",
        required=True,
        type=parse_date,
        help=f"date of the reading: {DATE_WORDS}",
    )
    delete_parser.add_argument(
        "--dry-run", action="store_true", help="show the reading, delete nothing"
    )
    delete_parser.set_defaults(run=delete_bp)
