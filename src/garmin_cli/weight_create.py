import argparse
import math
import sys
from datetime import datetime
from typing import Any

from garmin_cli.client import Connect


def positive_weight(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        number = 0
    if not (math.isfinite(number) and number > 0):
        raise argparse.ArgumentTypeError(
            f"Invalid weight '{value}'. Use a number above 0, like 82.4."
        )
    return number


def weight_unit(value: str) -> str:
    if value not in ("kg", "lbs"):
        raise argparse.ArgumentTypeError(f"Invalid --unit '{value}'. Use kg or lbs.")
    return value


def local_time(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M").isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid --at '{value}'. Use 'YYYY-MM-DD HH:MM' in local time."
        ) from None


def create_weight(args: argparse.Namespace, connect: Connect) -> Any:
    at = args.at or datetime.now().replace(second=0, microsecond=0).isoformat()
    created = connect().add_weigh_in(args.weight, args.unit, at)
    print(
        f"garmin: Logged weight {args.weight:g} {args.unit} "
        f"at {at[:16].replace('T', ' ')}.",
        file=sys.stderr,
    )
    if created is not None:
        return created
    # Garmin answers the POST with no body, so print what was logged.
    day, time = at.split("T")
    return {"date": day, "time": time, "weight": args.weight, "unit": args.unit}


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    create_parser = commands.add_parser(
        "create",
        help="log a weigh-in",
        description="Logs a weigh-in to Garmin Connect, in kilograms or with --unit "
        "lbs, at the --at local time or now.",
        epilog="example:\n  garmin weight create 82.4 --at '2026-07-05 07:30'",
    )
    create_parser.add_argument("weight", type=positive_weight, help="e.g. 82.4")
    create_parser.add_argument(
        "--at",
        type=local_time,
        metavar="'YYYY-MM-DD HH:MM'",
        help="local time of the weigh-in (default: now)",
    )
    create_parser.add_argument(
        "--unit", type=weight_unit, default="kg", help="kg or lbs (default: kg)"
    )
    create_parser.set_defaults(run=create_weight)
