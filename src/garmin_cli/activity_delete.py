import argparse
from typing import Any

from garmin_cli.activities import add_activity_id, fetch_activity
from garmin_cli.client import Connect
from garmin_cli.dates import minute_text
from garmin_cli.output import delete_or_preview


def delete_activity(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    summary = fetch_activity(client, args.id)
    name = summary.get("activityName")
    start = (summary.get("summaryDTO") or {}).get("startTimeLocal")
    what = f'"{name}"' if name is not None else f"activity {args.id}"
    if start:
        what += f" ({minute_text(start)})"
    return delete_or_preview(
        args.dry_run, what, int(args.id), lambda: client.delete_activity(args.id)
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    delete_parser = commands.add_parser(
        "delete",
        help="delete an activity",
        description="Deletes an activity from Garmin Connect without asking. "
        "--dry-run shows what would be deleted.",
        epilog="example:\n  garmin activity delete 1234567890 --dry-run",
    )
    add_activity_id(delete_parser)
    delete_parser.add_argument(
        "--dry-run", action="store_true", help="show the activity, delete nothing"
    )
    delete_parser.set_defaults(run=delete_activity)
