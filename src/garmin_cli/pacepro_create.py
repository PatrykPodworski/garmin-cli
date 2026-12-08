import argparse
import re
from typing import Any

from garmin_cli.activities import nonblank_name
from garmin_cli.client import Connect
from garmin_cli.courses import course_id, fetch_course
from garmin_cli.errors import GarminCliError
from garmin_cli.output import note
from garmin_cli.pacepro import show
from garmin_cli.pacing import great_circle, km_plan


def goal_time(value: str) -> int:
    match = re.fullmatch(r"(\d+):([0-5]\d):([0-5]\d)", value)
    seconds = int(match[1]) * 3600 + int(match[2]) * 60 + int(match[3]) if match else 0
    if seconds < 1:
        raise argparse.ArgumentTypeError(
            f"Invalid --goal-time '{value}'. Use H:MM:SS, like 1:05:00."
        )
    return seconds


def goal_pace(value: str) -> int:
    """Seconds per km."""
    match = re.fullmatch(r"(\d+):([0-5]\d)", value)
    seconds = int(match[1]) * 60 + int(match[2]) if match else 0
    if seconds < 1:
        raise argparse.ArgumentTypeError(
            f"Invalid --goal-pace '{value}'. Use M:SS per km, like 5:30."
        )
    return seconds


def elevation_track(course: dict[str, Any], course_id: int) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = course.get("geoPoints") or []
    if len(points) < 2 or any(point.get("elevation") is None for point in points):
        raise GarminCliError(
            f"Course {course_id} has no track with elevation, which PacePro needs.",
            "Pick another course from 'garmin course list'.",
        )
    if sum(map(great_circle, points, points[1:])) < 1:
        raise GarminCliError(
            f"Course {course_id} has a track with no length, which PacePro needs.",
            "Pick another course from 'garmin course list'.",
        )
    return points


def goal_seconds(args: argparse.Namespace, distance: float, course_id: int) -> int:
    seconds: int = args.goal_time or round(args.goal_pace * distance / 1000)
    if seconds < 1:
        pace = args.goal_pace
        raise GarminCliError(
            f"Course {course_id} is too short for a goal pace of "
            f"{pace // 60}:{pace % 60:02} per km: the goal time rounds to 0 s.",
            "Give a slower --goal-pace or a --goal-time.",
        )
    return seconds


def goal_plan(
    args: argparse.Namespace, course: dict[str, Any], course_id: int, name: str | None
) -> dict[str, Any]:
    """The km plan for the course at the goal of --goal-time or --goal-pace."""
    points = elevation_track(course, course_id)
    distance = course["distanceMeter"]
    seconds = goal_seconds(args, distance, course_id)
    return km_plan(course_id, name, seconds, distance, points)


def add_goal_arguments(parser: argparse.ArgumentParser, required: bool) -> None:
    goal = parser.add_mutually_exclusive_group(required=required)
    goal.add_argument("--goal-time", type=goal_time, help="finish time, H:MM:SS")
    goal.add_argument("--goal-pace", type=goal_pace, help="average pace per km, M:SS")


def create_plan(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    course = fetch_course(client, args.course)
    plan = goal_plan(args, course, args.course, args.name or course.get("courseName"))
    if args.dry_run:
        note(f"Would create a PacePro plan from course {args.course}; nothing saved.")
        return show(plan)
    # garminconnect has no call to create a plan. This is the endpoint the Garmin
    # Connect website posts finished plans to.
    saved = client.client.post(
        "connectapi", "/course-service/pacebands", json=plan, api=True
    )
    if not isinstance(saved, dict) or saved.get("paceBandPk") is None:
        # The answer's shape is unverified; garminconnect turns a 204 into {}.
        note(
            f"Sent a PacePro plan from course {args.course}, but Garmin did "
            "not return its ID. Run 'garmin pacepro list' to find it."
        )
        return show(plan)
    note(f"Created PacePro plan {saved['paceBandPk']} from course {args.course}.")
    return show(saved)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    create_parser = commands.add_parser(
        "create",
        help="compute a PacePro plan from a course and save it",
        description="Computes a PacePro plan from a saved course with garmin-cli's "
        "own pacing algorithm and saves it to Garmin Connect. The plan has a split "
        "every km and the website's default pacing: even effort, slower on climbs, "
        "faster on descents. Each run saves a new plan. --dry-run prints the plan "
        "without saving it.",
        epilog="example:\n  garmin pacepro create --course 1234567 --goal-time "
        "0:55:00 --dry-run",
    )
    create_parser.add_argument(
        "--course",
        type=course_id,
        required=True,
        help="course ID from 'garmin course list'",
    )
    add_goal_arguments(create_parser, required=True)
    create_parser.add_argument(
        "--name", type=nonblank_name, help="plan name (default: the course name)"
    )
    create_parser.add_argument(
        "--dry-run", action="store_true", help="print the plan, save nothing"
    )
    create_parser.set_defaults(run=create_plan)
