"""`garmin` entry point. A subcommand gets the parsed args and a `connect`
function, returns JSON-serializable data, and `main` prints it to stdout."""

import argparse
import difflib
import importlib.metadata
import json
import os
import re
import sys
from collections.abc import Mapping
from typing import Any, NoReturn, cast

import requests
from garminconnect import (
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

from garmin_cli import (
    activities,
    activity_create,
    activity_delete,
    activity_edit,
    auth,
    bp_create,
    bp_delete,
    course_create,
    course_delete,
    course_edit,
    course_push,
    courses,
    devices,
    exercises,
    health,
    pacepro,
    pacepro_create,
    pacepro_delete,
    pacepro_edit,
    pacepro_push,
    recovery,
    sleep,
    sleep_set,
    stats,
    weight_create,
    weight_delete,
    workout_create,
    workout_delete,
    workout_edit,
    workout_schedule,
    workout_unschedule,
    workouts,
)
from garmin_cli.client import Connect
from garmin_cli.errors import ISSUES, GarminCliError, client_error
from garmin_cli.output import NO_STDOUT

REQUIRED = "the following arguments are required: "
CONFLICT = "not allowed with argument "
RATE_LIMITED = (
    "Garmin is rate-limiting requests from this machine. "
    "Wait a few minutes and try again."
)


class HelpFormatter(argparse.HelpFormatter):
    """Prints an `example:` epilog as written, so its command stays on one line
    and can be copied."""

    def _fill_text(self, text: str, width: int, indent: str) -> str:
        if text.startswith("example:"):
            return "".join(indent + line for line in text.splitlines(keepends=True))
        return super()._fill_text(text, width, indent)


class CliParser(argparse.ArgumentParser):
    """Reports an argument error on one stderr line, `garmin: <problem> <action>`,
    instead of a usage block."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            **{**kwargs, "allow_abbrev": False, "formatter_class": HelpFormatter}
        )

    def add_subparsers(self, **kwargs: Any) -> Any:
        return super().add_subparsers(**{"parser_class": CommandParser, **kwargs})

    @property
    def subparsers(
        self,
    ) -> "argparse._SubParsersAction[argparse.ArgumentParser] | None":
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                return action
        return None

    @property
    def commands(self) -> Mapping[str, argparse.ArgumentParser]:
        return self.subparsers.choices if self.subparsers else {}

    @property
    def listed(self) -> list[str]:
        """The commands `--help` lists: those registered with a `help`."""
        if not self.subparsers:
            return []
        return [action.dest for action in self.subparsers._get_subactions()]

    def fail(self, message: str) -> NoReturn:
        self.exit(2, f"garmin: {message}\n")

    def error(self, message: str) -> NoReturn:
        self.fail(self.explain(message))

    def explain(self, message: str) -> str:
        detail = re.sub(r"^argument [^:]+: ", "", message)
        # argparse's own messages start lowercase; type functions raise final ones.
        if detail[0].isupper():
            return detail
        option = message.removeprefix("argument ").partition(":")[0]
        if detail == "expected one argument":
            return f"Option '{option}' needs a value. Run '{self.prog} --help'."
        if value := re.match(r"ignored explicit argument '(.*)'", detail):
            return f"Option '{option}' takes no value. Remove '={value[1]}'."
        if self.listed and (choice := re.match(r"invalid choice: '(.*?)'", detail)):
            return self.unknown_command(choice[1], self.run_command())
        if detail.startswith(REQUIRED):
            name = detail.removeprefix(REQUIRED)
            # argparse names the command argument by its metavar.
            if self.subparsers and name == self.subparsers.metavar:
                if "help" in self.commands:
                    return f"No command given. {SEE_ALL}"
                return f"No command given. {self.run_command()}"
            if name == "id":
                noun = self.prog.split()[1]
                # Weigh-ins and readings are listed by date.
                dates = " --from DATE --to DATE" if noun in ("weight", "bp") else ""
                return (
                    f"Missing {noun} ID. Run 'garmin {noun} list{dates}' to list IDs, "
                    f"then '{self.prog} <id>'."
                )
            return f"Missing {name} for '{self.prog}'. Run '{self.prog} --help'."
        if detail.startswith(CONFLICT):
            other = detail.removeprefix(CONFLICT)
            # `garmin sleep view` and `garmin sleep set` explain their pair.
            if "--night-of" not in (option, other):
                return (
                    f"Give either {other} or {option}, not both. "
                    f"Run '{self.prog} --help'."
                )
            return (
                f"Give either a date or --night-of, not both. Use '{self.prog} DATE' "
                f"for the wake-up date or '{self.prog} --night-of DATE' for the "
                "lights-out date."
            )
        return f"{message[0].upper()}{message[1:]}. Run '{self.prog} --help'."

    def run_command(self) -> str:
        return f"Run '{self.prog} <command>', one of: {', '.join(self.listed)}."

    def unknown_command(self, name: str, fallback: str) -> str:
        """Names the closest of this parser's commands to `name`, else adds
        `fallback`."""
        problem = f"Unknown command '{name}'."
        if match := difflib.get_close_matches(name, self.listed):
            return f"{problem} Did you mean '{match[0]}'?"
        return f"{problem} {fallback}"

    def reject_early_option(self, argv: list[str]) -> None:
        """Reports an option given before the verb that owns it, as in `garmin
        weight --from DATE create 82.4`, which argparse would read as the verb
        `DATE` or leave over."""
        parser = self
        for arg in argv:
            if not arg.startswith("-"):
                if arg not in parser.commands:
                    return
                parser = cast(CliParser, parser.commands[arg])
                if not parser.commands:
                    return
                continue
            option = arg.partition("=")[0]
            if option in parser.option_strings:
                continue
            for verb, command in parser.commands.items():
                if option in cast(CliParser, command).option_strings:
                    self.fail(
                        f"Option '{arg}' belongs to '{command.prog}'. "
                        f"Move it after '{verb}'."
                    )
            return

    @property
    def option_strings(self) -> list[str]:
        return [option for action in self._actions for option in action.option_strings]

    def reject(self, argv: list[str], args: argparse.Namespace, arg: str) -> NoReturn:
        """Reports an argument the parser of the parsed command did not consume."""
        command: CliParser = args.parser
        prog = command.prog
        help = f"Run '{prog} --help' for all options."
        if not arg.startswith("-"):
            self.fail(f"Unexpected argument '{arg}' for '{prog}'. {help}")
        options = command.option_strings
        # The command's parser consumes its own options, so one left over came
        # before the command.
        if arg.partition("=")[0] in options:
            rest = list(argv)
            rest.remove(arg)
            # After the last word of the command, as in `garmin sleep view`.
            end = -1
            for word in prog.split()[1:]:
                end = rest.index(word, end + 1)
            rest.insert(end + 1, arg)
            self.fail(
                f"Option '{arg}' goes after the command. Run 'garmin {' '.join(rest)}'."
            )
        problem = f"Unknown option '{arg}' for '{prog}'."
        if match := difflib.get_close_matches(arg, options):
            problem += f" Did you mean '{match[0]}'?"
        self.fail(f"{problem} {help}")


class CommandParser(CliParser):
    """A noun or verb parser. It also takes `--debug`, so the flag works after the
    command; the help lists it only on `garmin --help`."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        # SUPPRESS keeps the top-level value when the flag is not given here.
        self.add_argument(
            "--debug",
            action="store_true",
            default=argparse.SUPPRESS,
            help=argparse.SUPPRESS,
        )
        # The verb's parser sets it last, so a command can fail with its own prog.
        self.set_defaults(parser=self)


def reason(error: BaseException) -> str:
    """`<type>: <message>` for an error line, without secrets and on one line."""
    text = str(error)
    # GARMINTOKENS may hold the token JSON itself, and error texts may quote it.
    # First, so the other rewrites cannot change part of the value.
    if tokens := os.environ.get("GARMINTOKENS"):
        text = text.replace(tokens, "GARMINTOKENS")
    text = f"{type(error).__name__}: {text.partition(chr(10))[0]}"
    text = re.sub(r"\?\S+", "?…", text)
    text = re.sub(r"Bearer \S+", "Bearer …", text)
    return text[:100]


def status_of(error: BaseException) -> int | None:
    """The 4xx status a Garmin error stands for. Writes call garminconnect's HTTP
    client directly, which raises connection errors with the status in the message
    instead of its authentication and rate-limit errors."""
    if isinstance(error, GarminConnectAuthenticationError):
        return 401
    if isinstance(error, GarminConnectTooManyRequestsError):
        return 429
    return client_error(error)


def round_floats(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, dict):
        return {key: round_floats(item) for key, item in value.items()}
    if isinstance(value, list):
        return [round_floats(item) for item in value]
    return value


SEE_ALL = "Run 'garmin help' to see all commands."


def show_help(args: argparse.Namespace, _connect: Connect) -> Any:
    """Prints the help of the command `args.words` names, which is what
    `garmin <words> --help` prints."""
    parser: CliParser = args.root
    for word in args.words:
        noun = parser.prog.removeprefix("garmin ")
        if not parser.commands:
            args.parser.fail(
                f"'{parser.prog}' has no command '{word}'. Run 'garmin help {noun}'."
            )
        if word not in parser.commands:
            fallback = (
                SEE_ALL
                if parser is args.root
                else f"Run 'garmin help {noun}' to see its commands."
            )
            args.parser.fail(parser.unknown_command(word, fallback))
        parser = cast(CliParser, parser.commands[word])
    print(parser.format_help(), end="")
    return NO_STDOUT


def build_parser() -> CliParser:
    parser = CliParser(
        prog="garmin", description="Read and change Garmin Connect data as JSON."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show the full traceback for unexpected errors",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"garmin {importlib.metadata.version('garmin-cli')}",
    )
    # Subparsers are CliParsers too; the cast matches the invariant type the
    # `register` functions take.
    nouns = cast(
        "argparse._SubParsersAction[argparse.ArgumentParser]",
        parser.add_subparsers(dest="command", required=True),
    )

    def group(
        name: str, help: str
    ) -> "argparse._SubParsersAction[argparse.ArgumentParser]":
        return nouns.add_parser(name, help=help).add_subparsers(
            dest="verb", required=True
        )

    auth.register(group("auth", "log in, check the saved login, log out"))
    weight = group("weight", "weigh-ins: list, log and delete")
    bp = group("bp", "blood pressure readings: list, log and delete")
    health.register(weight, bp)
    weight_create.register(weight)
    weight_delete.register(weight)
    bp_create.register(bp)
    bp_delete.register(bp)
    night = group("sleep", "sleep window, sleep score and stages for one night")
    sleep.register(night)
    sleep_set.register(night)
    activity = group("activity", "activities: laps, HR zones and recordings")
    activities.register(activity)
    activity_create.register(activity)
    activity_edit.register(activity)
    activity_delete.register(activity)
    stats.register(
        group("stats", "daily summary: calories, resting HR, body battery, stress")
    )
    recovery.register(
        group(
            "recovery",
            "training readiness, training status, recovery time and HRV status",
        )
    )
    workout = group("workout", "the workout library and the workout calendar")
    workouts.register(workout)
    workout_create.register(workout)
    workout_edit.register(workout)
    workout_delete.register(workout)
    workout_schedule.register(workout)
    workout_unschedule.register(workout)
    exercises.register(
        group(
            "exercise", "strength exercise names for 'garmin workout create --strength'"
        )
    )
    course = group("course", "courses: GPX routes the watch can follow")
    courses.register(course)
    course_create.register(course)
    course_push.register(course)
    course_delete.register(course)
    course_edit.register(course)
    plan = group(
        "pacepro", "PacePro pacing plans: list, view, create, edit, delete and push"
    )
    pacepro.register(plan)
    pacepro_create.register(plan)
    pacepro_edit.register(plan)
    pacepro_delete.register(plan)
    pacepro_push.register(plan)
    devices.register(group("device", "devices: the watches registered to the account"))
    help_parser = nouns.add_parser(
        "help",
        help="show help for garmin or for one command",
        description="Prints the help of garmin or of a command: 'garmin help "
        "workout create' prints what 'garmin workout create --help' prints.",
        epilog="example:\n  garmin help workout create",
    )
    help_parser.add_argument("words", nargs="*", metavar="COMMAND")
    help_parser.set_defaults(run=show_help, root=parser)
    # `CliParser.explain` names a missing command by the metavar, which by
    # default lists every choice.
    for noun in (parser, *parser.commands.values()):
        group_parser = cast(CliParser, noun)
        if not group_parser.commands:
            continue
        choices = cast(argparse.Action, group_parser.subparsers)
        choices.metavar = f"{{{','.join(group_parser.listed)}}}"
    return parser


def main(argv: list[str] | None = None, connect: Connect = auth.connect) -> int:
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    parser.reject_early_option(argv)
    args, extras = parser.parse_known_args(argv)
    if extras:
        parser.reject(argv, args, extras[0])
    try:
        result = args.run(args, connect)
    except GarminCliError as error:
        message = str(error)
    # Subclasses RequestException, so it goes before the network branch.
    except requests.exceptions.JSONDecodeError:
        message = (
            "Garmin Connect sent a response garmin-cli could not read. Try again in "
            "a few minutes; if it keeps failing, rerun with --debug and report it at "
            f"{ISSUES}."
        )
    except (
        GarminConnectAuthenticationError,
        GarminConnectTooManyRequestsError,
        GarminConnectConnectionError,
        requests.exceptions.RequestException,
    ) as error:
        status = status_of(error)
        if status in (401, 403):
            message = str(auth.not_logged_in())
        elif status == 429:
            message = RATE_LIMITED
        elif status:
            if args.debug:
                raise
            message = (
                f"Garmin Connect rejected the request (HTTP {status}). Check the "
                "values you gave, or rerun with --debug to see Garmin's response."
            )
        else:
            message = (
                f"Could not reach Garmin Connect ({reason(error)}). "
                "Check your internet connection and try again."
            )
    except KeyboardInterrupt:
        message = "Interrupted."
    except Exception as error:
        if args.debug:
            raise
        message = (
            f"Unexpected error ({reason(error)}). "
            f"Rerun with --debug and report it at {ISSUES}."
        )
    else:
        if not getattr(args, "raw", False):
            result = round_floats(result)
        try:
            if result is not NO_STDOUT:
                try:
                    print(json.dumps(result, indent=2, ensure_ascii=False))
                except UnicodeEncodeError:
                    # A stdout in a legacy code page (cp1252 on Windows) cannot
                    # hold every character, so fall back to \u escapes.
                    print(json.dumps(result, indent=2))
            sys.stdout.flush()
        except (BrokenPipeError, KeyboardInterrupt) as error:
            # The reader closed the pipe, as `| head` does, or Ctrl-C stopped a
            # write to a full pipe, as under `| less`. Python flushes stdout again
            # at exit, so stdout goes to /dev/null: that write must neither fail
            # nor block.
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            if isinstance(error, BrokenPipeError):
                return 1
            message = "Interrupted."
        else:
            return 0
    print(f"garmin: {message}", file=sys.stderr)
    return 1
