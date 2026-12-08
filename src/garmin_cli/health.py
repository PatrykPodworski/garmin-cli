import argparse
from datetime import date
from typing import Any

from garmin_cli.arguments import add_raw_argument
from garmin_cli.client import Connect
from garmin_cli.dates import add_range_arguments, check_range, wall_clock


def kilograms(grams: float | None) -> float | None:
    return None if grams is None else grams / 1000


def weigh_ins(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Every weigh-in in Garmin's answer, across its days."""
    return [
        metric
        for day in data.get("dailyWeightSummaries", [])
        for metric in day.get("allWeightMetrics", [])
    ]


def bp_readings(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Every blood pressure reading in Garmin's answer, across its days."""
    return [
        reading
        for day in data.get("measurementSummaries", [])
        for reading in day.get("measurements", [])
    ]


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
        }
        for metric in weigh_ins(data)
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
    return [bp_record(reading) for reading in bp_readings(data)]


def register(
    weight_commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    bp_commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    for commands, run, help, what, noun in (
        (
            weight_commands,
            weight,
            "weigh-ins in a date range",
            "Weigh-ins, with their ID (--raw adds body composition),",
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
        add_raw_argument(list_parser)
        list_parser.set_defaults(run=run)
