import argparse
from typing import Any

from garmin_cli.client import Connect, GarminClient
from garmin_cli.courses import add_course_id, course_write, fetch_course
from garmin_cli.output import delete_or_preview
from garmin_cli.pacepro import plan_name


def course_plans(client: GarminClient, course_id: int) -> list[dict[str, Any]]:
    """The PacePro plans made from the course, which Garmin deletes with it."""
    return [
        plan
        for plan in client.get_pace_bands()
        if (plan.get("paceBandSummary") or {}).get("courseId") == course_id
    ]


def plan_label(plan: dict[str, Any]) -> str:
    name = plan_name(plan)
    return f'"{name}"' if name is not None else str(plan.get("paceBandPk"))


def delete_course(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    name = fetch_course(client, args.id).get("courseName")
    what = f'course "{name}"' if name is not None else f"course {args.id}"
    labels = [plan_label(plan) for plan in course_plans(client, args.id)]
    if len(labels) == 1:
        what += f" and its PacePro plan {labels[0]}"
    elif labels:
        what += f" and its {len(labels)} PacePro plans {', '.join(labels)}"
    return delete_or_preview(
        args.dry_run,
        what,
        args.id,
        lambda: course_write(args.id, lambda: client.delete_course(args.id)),
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    delete_parser = commands.add_parser(
        "delete",
        help="delete a course",
        description="Deletes a course from Garmin Connect without asking. Garmin "
        "deletes the course's PacePro plans with it. --dry-run shows what would be "
        "deleted.",
        epilog="example:\n  garmin course delete 1234567 --dry-run",
    )
    add_course_id(delete_parser)
    delete_parser.add_argument(
        "--dry-run", action="store_true", help="show the course, delete nothing"
    )
    delete_parser.set_defaults(run=delete_course)
