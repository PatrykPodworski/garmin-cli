import argparse
from datetime import date
from typing import Any

from garmin_cli.client import Connect
from garmin_cli.dates import add_range_arguments, check_range, wall_clock


def kilograms(grams: float | None) -> float | None:
    return None if grams is None else grams / 1000


def weight(args: argparse.Namespace, connect: Connect) -> Any:
    check_range(args.start, args.end, args.parser.fail)
    data = connect().get_weigh_ins(args.start.isoformat(), args.end.isoformat())
    if args.raw:
        return data
    return [
        {
            "id": metric.get("samplePk"),
            "date": metric["calendarDate"],
            "time": wall_clock(metric["date"]).strftime("%H:%M:%S"),
            "weight_kg": kilograms(metric.get("weight")),
            "body_fat_pct": metric.get("bodyFat"),
            "muscle_mass_kg": kilograms(metric.get("muscleMass")),
            "body_water_pct": metric.get("bodyWater"),
        }
        for day in data.get("dailyWeightSummaries", [])
        for metric in day.get("allWeightMetrics", [])
    ]


def bp_record(reading: dict[str, Any]) -> dict[str, Any]:
    day_part, time_part = reading["measurementTimestampLocal"].split("T")
    return {
        "id": reading.get("version"),
        "date": day_part,
        "time": time_part[:8],
        "systolic": reading.get("systolic"),
        "diastolic": reading.get("diastolic"),
        "pulse": reading.get("pulse"),
        "notes": reading.get("notes"),
    }


def blood_pressure(args: argparse.Namespace, connect: Connect) -> Any:
    check_range(args.start, args.end, args.parser.fail)
    data = connect().get_blood_pressure(args.start.isoformat(), args.end.isoformat())
    if args.raw:
        return data
    return [
        bp_record(reading)
        for day in data.get("measurementSummaries", [])
        for reading in day.get("measurements", [])
    ]


def register(
    weight_commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    bp_commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    for commands, run, help, what, noun in (
        (
            weight_commands,
            weight,
            "weigh-ins in a date range",
            "Weigh-ins, with their ID and body composition,",
            "weight",
        ),
        (
            bp_commands,
            blood_pressure,
            "blood pressure in a date range",
            "Blood pressure readings, with their ID,",
            "bp",
        ),
    ):
        list_parser = commands.add_parser(
            "list",
            help=help,
            description=f"{what} from --from to --to. Both dates default to today.",
            epilog=f"example:\n  garmin {noun} list --from 2026-07-01 --to 2026-07-05",
        )
        add_range_arguments(list_parser, date.today())
        list_parser.add_argument(
            "--raw", action="store_true", help="print the full Garmin response"
        )
        list_parser.set_defaults(run=run, parser=list_parser)
