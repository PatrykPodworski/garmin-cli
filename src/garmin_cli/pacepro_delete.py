import argparse
from typing import Any

from garmin_cli.client import Connect
from garmin_cli.output import delete_or_preview
from garmin_cli.pacepro import add_pacepro_id, fetch_plan, plan_path


def delete_plan(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    plan = fetch_plan(client, args.id)
    name = (plan.get("paceBandSummary") or {}).get("name")
    what = f'PacePro plan "{name}"' if name is not None else f"PacePro plan {args.id}"
    # garminconnect has no delete call; this is the website's request. Garmin
    # answers 204 with no body.
    return delete_or_preview(
        args.dry_run,
        what,
        args.id,
        lambda: client.client.delete("connectapi", plan_path(args.id), api=True),
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    delete_parser = commands.add_parser(
        "delete",
        help="delete a PacePro plan",
        description="Deletes a PacePro plan from Garmin Connect without asking. "
        "--dry-run shows what would be deleted.",
        epilog="example:\n  garmin pacepro delete 7654321 --dry-run",
    )
    add_pacepro_id(delete_parser)
    delete_parser.add_argument(
        "--dry-run", action="store_true", help="show the plan, delete nothing"
    )
    delete_parser.set_defaults(run=delete_plan)
