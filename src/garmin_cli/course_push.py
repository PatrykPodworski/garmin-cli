import argparse
from typing import Any

from garmin_cli.client import Connect
from garmin_cli.courses import add_course_id, fetch_course
from garmin_cli.devices import add_push_arguments, device_name
from garmin_cli.output import compact, note


def push_course(args: argparse.Namespace, connect: Connect) -> Any:
    client = connect()
    course = fetch_course(client, args.id)
    device = device_name(client, args.device)
    name = course.get("courseName")
    # garminconnect sends workouts with `push_workout_to_device` but has no call
    # for courses. This is the same device message with the course fields of
    # bpauli/gccli `SendCourseToDevice` (internal/garminapi/courses.go).
    answer = client.client.post(
        "connectapi",
        "/device-service/devicemessage/messages",
        json=[
            {
                "deviceId": args.device,
                "messageUrl": f"course-service/course/fit/{args.id}/{args.device}"
                "?elevation=true",
                "messageType": "courses",
                "messageName": name,
                "groupName": None,
                "priority": 0,
                "fileType": "FIT",
                "metaDataId": args.id,
            }
        ],
        api=True,
    )
    what = (
        f'course "{name}" (ID {args.id})' if name is not None else f"course {args.id}"
    )
    note(
        f'Queued {what} for device "{device}" (ID {args.device}). '
        "The watch gets it on its next sync."
    )
    if args.raw:
        return answer
    message = answer[0] if isinstance(answer, list) and answer else {}
    sent = {
        "course_id": args.id,
        "course": name,
        "device_id": args.device,
        "device": device,
        "message_id": message.get("messageId"),
    }
    return compact(sent)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    push_parser = commands.add_parser(
        "push",
        help="queue a course for a watch",
        description="Queues a saved course for one device, like 'Send to Device' in "
        "Garmin Connect. Garmin accepting the message does not mean the course is on "
        "the watch: the watch gets it on its next sync.",
        epilog="example:\n  garmin course push 1234567 --device 3456789012",
    )
    add_course_id(push_parser)
    add_push_arguments(push_parser)
    push_parser.set_defaults(run=push_course)
