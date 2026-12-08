import argparse
from typing import Any

from garmin_cli.arguments import positive_id
from garmin_cli.client import Connect
from garmin_cli.dates import DATE_WORDS, parse_date, wall_clock
from garmin_cli.errors import GarminCliError
from garmin_cli.health import weigh_ins
from garmin_cli.output import delete_or_preview

weigh_in_id = positive_id(
    "weigh-in", "Run 'garmin weight list --from DATE --to DATE' to list IDs."
)


def delete_weight(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    day = args.date.isoformat()
    data = client.get_weigh_ins(day, day)
    metric = next(
        (metric for metric in weigh_ins(data) if metric.get("samplePk") == args.id),
        None,
    )
    if metric is None:
        raise GarminCliError(
            f"No weigh-in with ID {args.id} on {day}.",
            f"Run 'garmin weight list --from {day} --to {day}' to list its IDs.",
        )
    at = wall_clock(metric["date"]).strftime("%H:%M")
    what = f"the weigh-in of {day} {at} ({round(metric['weight'] / 1000, 2)} kg)"
    return delete_or_preview(
        args.dry_run,
        what,
        args.id,
        lambda: client.delete_weigh_in(str(args.id), day),
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    delete_parser = commands.add_parser(
        "delete",
        help="delete a weigh-in",
        description="Deletes a weigh-in from Garmin Connect without asking. "
        "--dry-run shows what would be deleted.",
        epilog="example:\n  garmin weight delete 1752345678901 --date 2026-07-05 "
        "--dry-run",
    )
    delete_parser.add_argument(
        "id", type=weigh_in_id, help="weigh-in ID from 'garmin weight list'"
    )
    delete_parser.add_argument(
        "--date",
        required=True,
        type=parse_date,
        help=f"date of the weigh-in: {DATE_WORDS}",
    )
    delete_parser.add_argument(
        "--dry-run", action="store_true", help="show the weigh-in, delete nothing"
    )
    delete_parser.set_defaults(run=delete_weight)
