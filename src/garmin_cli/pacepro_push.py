import argparse
from typing import Any

from garmin_cli.client import Connect
from garmin_cli.devices import add_push_arguments, device_name
from garmin_cli.output import compact, note
from garmin_cli.pacepro import add_pacepro_id, fetch_plan, plan_name, plan_path


def push_plan(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    plan = fetch_plan(client, args.id)
    device = device_name(client, args.device)
    name = plan_name(plan)
    # garminconnect has no send call; this is the website's request. Garmin
    # answers 204 with no body, which garminconnect returns as `{}`.
    answer = client.client.post(
        "connectapi", f"{plan_path(args.id)}/device/{args.device}", api=True
    )
    what = (
        f'PacePro plan "{name}" (ID {args.id})'
        if name is not None
        else f"PacePro plan {args.id}"
    )
    note(
        f'Queued {what} for device "{device}" (ID {args.device}). '
        "The watch gets it on its next sync."
    )
    if args.raw:
        return answer
    sent = {
        "plan_id": args.id,
        "plan": name,
        "device_id": args.device,
        "device": device,
    }
    return compact(sent)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    push_parser = commands.add_parser(
        "push",
        help="queue a PacePro plan for a watch",
        description="Queues a PacePro plan for one device, like 'Send to Device' in "
        "Garmin Connect. Garmin accepting it does not mean the plan is on the watch: "
        "the watch gets it on its next sync. The plan's course has to be on the "
        "watch too; push it with 'garmin course push' if it does not arrive.",
        epilog="example:\n  garmin pacepro push 7654321 --device 3456789012",
    )
    add_pacepro_id(push_parser)
    add_push_arguments(push_parser)
    push_parser.set_defaults(run=push_plan)
