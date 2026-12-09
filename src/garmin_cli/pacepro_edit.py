import argparse
from typing import Any

from garmin_cli.activities import nonblank_name
from garmin_cli.arguments import fail
from garmin_cli.client import Connect
from garmin_cli.courses import fetch_course
from garmin_cli.output import note
from garmin_cli.pacepro import add_pacepro_id, fetch_plan, plan_path, show
from garmin_cli.pacepro_create import add_goal_arguments, goal_plan

# Keys Garmin adds to a stored plan; the website leaves them out of an update.
STORED_ONLY = {
    "paceBandPk",
    "userProfilePk",
    "createdDate",
    "lastUpdatedDate",
    "eventDate",
    "paceBandSplitPk",
    "bearing",
}
# The settings a plan from the v1 model always has.
V1_KEYS = ("splitType", "uphillEffort", "pacingStrategy", "manualPaceEdit")


def without_stored_keys(part: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in part.items() if key not in STORED_ONLY}


def edit_plan(args: argparse.Namespace, connect: Connect) -> Any:
    if args.name is None and args.goal_time is None and args.goal_pace is None:
        fail(args, "Nothing to change. Give --name, --goal-time or --goal-pace.")
    client = connect()
    stored = fetch_plan(client, args.id)
    summary = stored["paceBandSummary"]
    name = args.name or summary.get("name")
    reset = ""
    if args.goal_time or args.goal_pace:
        course = fetch_course(client, summary["courseId"])
        plan = goal_plan(args, course, summary["courseId"], name)
        new = plan["paceBandSummary"]
        if any(summary.get(key) != new[key] for key in V1_KEYS):
            reset = "; it now has km splits at the default sliders"
    else:
        plan = {
            "paceBandSummary": {**without_stored_keys(summary), "name": name},
            "paceBandSplits": [
                without_stored_keys(split) for split in stored["paceBandSplits"]
            ],
        }
    # garminconnect has no call to update a plan; this is the website's request.
    saved = client.client.put("connectapi", plan_path(args.id), json=plan, api=True)
    what = f'PacePro plan "{name}"' if name is not None else f"PacePro plan {args.id}"
    note(f"Updated {what}{reset}.")
    return show(saved)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    edit_parser = commands.add_parser(
        "edit",
        help="rename a PacePro plan or change its goal",
        description="Changes a PacePro plan's name or goal in Garmin Connect. A new "
        "goal recomputes the splits with garmin-cli's own pacing algorithm and saves "
        "the plan with a split every km and the website's default pacing, whatever "
        "splits, sliders or hand-edited paces it had. A new name alone keeps the "
        "splits.",
        epilog="example:\n  garmin pacepro edit 7654321 --goal-pace 5:30",
    )
    add_pacepro_id(edit_parser)
    edit_parser.add_argument("--name", type=nonblank_name, help="new plan name")
    add_goal_arguments(edit_parser, required=False)
    edit_parser.set_defaults(run=edit_plan)
