import argparse
from typing import Any

from garmin_cli.client import Connect
from garmin_cli.dates import add_date_argument
from garmin_cli.errors import GarminCliError


def stats(args: argparse.Namespace, connect: Connect) -> Any:
    day = args.date.isoformat()
    response = connect().get_stats(day)
    if args.raw:
        return response
    if response.get("totalKilocalories") is None:
        raise GarminCliError(
            f"No daily summary for {day} yet.",
            "Sync your watch with Garmin Connect, then try again.",
        )
    stress = response.get("averageStressLevel")
    return {
        "date": day,
        "total_kcal": response["totalKilocalories"],
        "active_kcal": response.get("activeKilocalories"),
        "bmr_kcal": response.get("bmrKilocalories"),
        "resting_hr": response.get("restingHeartRate"),
        "body_battery_high": response.get("bodyBatteryHighestValue"),
        "body_battery_low": response.get("bodyBatteryLowestValue"),
        # Garmin reports -1 when the day has too little data for a 1-100 score.
        "avg_stress": stress if stress is not None and stress >= 1 else None,
    }


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    view_parser = commands.add_parser(
        "view",
        help="one day's calories, resting HR, body battery and stress",
        description="One day's summary (default today): calories, resting heart rate, "
        "body battery and stress.",
        epilog="example:\n  garmin stats view yesterday",
    )
    add_date_argument(view_parser)
    view_parser.add_argument(
        "--raw", action="store_true", help="print the full Garmin response"
    )
    view_parser.set_defaults(run=stats)
