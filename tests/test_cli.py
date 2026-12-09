import ast
import importlib.metadata
import io
import os
import re
import shlex
import sys
from pathlib import Path
from typing import cast

import pytest
import requests
from conftest import FakeClient, run, run_json
from garminconnect import (
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectNotFoundError,
    GarminConnectTooManyRequestsError,
)

from garmin_cli import output, stats
from garmin_cli.cli import CliParser, build_parser, main, round_floats
from garmin_cli.errors import GarminCliError


def test_help_exits_0(capsys: pytest.CaptureFixture[str]) -> None:
    help = help_output(["--help"], capsys)

    assert "usage: garmin" in help
    assert (
        "{auth,weight,bp,sleep,activity,stats,recovery,workout,exercise,course,"
        "pacepro,device,help}" in help
    )
    assert "sleep set" not in help


def test_parsed_command_fails_with_the_parser_of_its_verb() -> None:
    parser = build_parser()
    args = parser.parse_args(["workout", "calendar"])
    workout = cast(CliParser, parser.commands["workout"])
    assert args.parser is workout.commands["calendar"]


def command_paths() -> list[list[str]]:
    """Every noun, and every noun with each of its verbs."""
    paths = []
    for noun, group in build_parser().commands.items():
        paths.append([noun])
        paths += [[noun, verb] for verb in cast(CliParser, group).commands]
    return paths


def help_output(argv: list[str], capsys: pytest.CaptureFixture[str]) -> str:
    code, out, err = run(argv, None, capsys)
    assert (code, err) == (0, "")
    return out


def test_help_command_prints_the_overview(capsys: pytest.CaptureFixture[str]) -> None:
    overview = help_output(["help"], capsys)

    assert overview.startswith("usage: garmin [-h]")
    assert overview == help_output(["--help"], capsys)


def test_help_command_covers_every_command(capsys: pytest.CaptureFixture[str]) -> None:
    paths = command_paths()

    assert ["workout", "create"] in paths
    assert ["help"] in paths
    for path in paths:
        shown = help_output(["help", *path], capsys)
        assert shown.startswith(f"usage: garmin {' '.join(path)}"), path
        assert shown == help_output([*path, "--help"], capsys), path


def test_every_command_help_has_a_description_and_an_example_that_parses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    leaves = [path for path in command_paths() if len(path) == 2 or path == ["help"]]

    assert len(leaves) == 42
    for path in leaves:
        shown = help_output(["help", *path], capsys)
        example = re.search(r"\nexample:\n  (garmin .+)\n$", shown)
        assert example, path
        words = shlex.split(example[1])[1:]
        assert words[: len(path)] == path, example[1]
        # Parsing alone exits 2 on a bad example and never calls Garmin.
        build_parser().parse_args(words)
        command = build_parser()
        for word in path:
            command = cast(CliParser, command.commands[word])
        assert command.description, path


@pytest.mark.parametrize(
    ("words", "message"),
    [
        (["activty"], "Unknown command 'activty'. Did you mean 'activity'?"),
        (["nope"], "Unknown command 'nope'. Run 'garmin help' to see all commands."),
        (
            ["workout", "nope"],
            "Unknown command 'nope'. Run 'garmin help workout' to see its commands.",
        ),
        (["workout", "craete"], "Unknown command 'craete'. Did you mean 'create'?"),
        (
            ["stats", "view", "extra"],
            "'garmin stats view' has no command 'extra'. Run 'garmin help stats view'.",
        ),
    ],
)
def test_help_command_unknown_command_exits_2(
    words: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["help", *words], None, capsys) == (2, "", f"garmin: {message}\n")


def test_version_prints_the_installed_version(
    capsys: pytest.CaptureFixture[str],
) -> None:
    version = importlib.metadata.version("garmin-cli")

    assert run(["--version"], None, capsys) == (0, f"garmin {version}\n", "")


COMMANDS = (
    "auth, weight, bp, sleep, activity, stats, recovery, workout, exercise, course, "
    "pacepro, device, help"
)
SLEEP_HELP = "Run 'garmin sleep view --help' for all options."
INVALID_DATE = "Use today, yesterday, tomorrow or YYYY-MM-DD."
INVALID_LIMIT = "Use a whole number of 1 or more."
INVALID_WEIGHT = "Use a number above 0, like 82.4."
CONFLICT = (
    "Give either a date or --night-of, not both. Use 'garmin sleep view DATE' for "
    "the wake-up date or 'garmin sleep view --night-of DATE' for the lights-out "
    "date."
)


BAD_IDS = ["abc", "0", "-5", "1.5"]


def invalid_ids(
    argv: list[str], what: str, hint: str, values: list[str] = BAD_IDS
) -> list[tuple[list[str], str]]:
    """A row per value: `argv` with `{}` replaced by it, and the error that names
    `what` with `hint`."""
    return [
        (
            [arg.replace("{}", value) for arg in argv],
            f"Invalid {what} ID '{value}'. {hint}",
        )
        for value in values
    ]


def missing_id(argv: list[str], noun: str, listing: str) -> tuple[list[str], str]:
    prog = " ".join(["garmin", *argv[:2]])
    return (
        argv,
        f"Missing {noun} ID. Run '{listing}' to list IDs, then '{prog} <id>'.",
    )


LIST = {
    noun: f"garmin {noun} list" for noun in ("activity", "course", "pacepro", "workout")
}
LIST_HINT = {noun: f"Run '{listing}' to list IDs." for noun, listing in LIST.items()}
BY_DATE = {
    noun: f"garmin {noun} list --from DATE --to DATE" for noun in ("bp", "weight")
}
DEVICE_HINT = "Run 'garmin device list' to list IDs."
ID_ERRORS = [
    *invalid_ids(["activity", "view", "{}"], "activity", LIST_HINT["activity"]),
    *invalid_ids(
        ["activity", "view", "{}", "--raw"], "activity", LIST_HINT["activity"]
    ),
    *invalid_ids(["activity", "delete", "{}"], "activity", LIST_HINT["activity"]),
    missing_id(["activity", "delete"], "activity", LIST["activity"]),
    *invalid_ids(
        ["bp", "delete", "{}", "--date", "2026-07-05"],
        "reading",
        f"Run '{BY_DATE['bp']}' to list IDs.",
    ),
    missing_id(["bp", "delete", "--date", "2026-07-05"], "bp", BY_DATE["bp"]),
    *invalid_ids(
        ["weight", "delete", "{}", "--date", "2026-07-05"],
        "weigh-in",
        f"Run '{BY_DATE['weight']}' to list IDs.",
    ),
    missing_id(
        ["weight", "delete", "--date", "2026-07-05"], "weight", BY_DATE["weight"]
    ),
    *invalid_ids(
        ["course", "view", "--", "{}"], "course", LIST_HINT["course"], ["x", "0", "-5"]
    ),
    missing_id(["course", "view"], "course", LIST["course"]),
    *invalid_ids(["course", "delete", "--", "{}"], "course", LIST_HINT["course"]),
    missing_id(["course", "delete"], "course", LIST["course"]),
    *invalid_ids(
        ["course", "push", "{}", "--device", "3333"],
        "course",
        LIST_HINT["course"],
        ["abc"],
    ),
    *invalid_ids(
        ["course", "push", "111", "--device={}"],
        "device",
        DEVICE_HINT,
        ["x", "0", "-1"],
    ),
    *invalid_ids(
        ["pacepro", "view", "--", "{}"],
        "PacePro plan",
        LIST_HINT["pacepro"],
        ["x", "0", "-5"],
    ),
    missing_id(["pacepro", "view"], "pacepro", LIST["pacepro"]),
    *invalid_ids(
        ["pacepro", "delete", "--", "{}"], "PacePro plan", LIST_HINT["pacepro"]
    ),
    missing_id(["pacepro", "delete"], "pacepro", LIST["pacepro"]),
    *invalid_ids(
        ["pacepro", "push", "--device", "3333", "--", "{}"],
        "PacePro plan",
        LIST_HINT["pacepro"],
        ["abc", "0", "-5"],
    ),
    *invalid_ids(
        ["pacepro", "push", "501", "--device={}"],
        "device",
        DEVICE_HINT,
        ["x", "0", "-1"],
    ),
    missing_id(["pacepro", "push", "--device", "3333"], "pacepro", LIST["pacepro"]),
    *invalid_ids(
        ["workout", "view", "{}"], "workout", LIST_HINT["workout"], ["abc", "0"]
    ),
    missing_id(["workout", "view"], "workout", LIST["workout"]),
    *invalid_ids(["workout", "delete", "{}"], "workout", LIST_HINT["workout"]),
    missing_id(["workout", "delete"], "workout", LIST["workout"]),
    (
        ["course"],
        "No command given. Run 'garmin course <command>', one of: list, view, "
        "create, push, delete, edit.",
    ),
    (
        ["pacepro"],
        "No command given. Run 'garmin pacepro <command>', one of: list, view, "
        "create, edit, delete, push.",
    ),
    (["device"], "No command given. Run 'garmin device <command>', one of: list."),
    (
        ["recovery"],
        "No command given. Run 'garmin recovery <command>', one of: view.",
    ),
    (
        ["exercise"],
        "No command given. Run 'garmin exercise <command>', one of: list.",
    ),
]


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        ([], "No command given. Run 'garmin help' to see all commands."),
        (["slep"], "Unknown command 'slep'. Did you mean 'sleep'?"),
        (
            ["xyz"],
            f"Unknown command 'xyz'. Run 'garmin <command>', one of: {COMMANDS}.",
        ),
        (
            ["sleep", "view", "--nigth-of", "today"],
            "Unknown option '--nigth-of' for 'garmin sleep view'. "
            f"Did you mean '--night-of'? {SLEEP_HELP}",
        ),
        (
            ["sleep", "view", "--xyz"],
            f"Unknown option '--xyz' for 'garmin sleep view'. {SLEEP_HELP}",
        ),
        (
            ["help", "--foo"],
            "Unknown option '--foo' for 'garmin help'. "
            "Run 'garmin help --help' for all options.",
        ),
        (
            ["help", "workout", "--foo"],
            "Unknown option '--foo' for 'garmin help'. "
            "Run 'garmin help --help' for all options.",
        ),
        (
            ["stats", "view", "today", "extra"],
            "Unexpected argument 'extra' for 'garmin stats view'. "
            "Run 'garmin stats view --help' for all options.",
        ),
        (["sleep", "view", "soon"], f"Invalid date 'soon'. {INVALID_DATE}"),
        (
            ["weight", "list", "--from", "2026-13-01"],
            f"Invalid date '2026-13-01'. {INVALID_DATE}",
        ),
        (["activity", "list", "--limit", "x"], f"Invalid --limit 'x'. {INVALID_LIMIT}"),
        (["activity", "list", "--limit", "0"], f"Invalid --limit '0'. {INVALID_LIMIT}"),
        (
            ["activity", "list", "--limit", "-1"],
            f"Invalid --limit '-1'. {INVALID_LIMIT}",
        ),
        (
            ["activity", "view"],
            "Missing activity ID. Run 'garmin activity list' to list IDs, "
            "then 'garmin activity view <id>'.",
        ),
        (["sleep", "view", "2026-07-05", "--night-of", "2026-07-04"], CONFLICT),
        (["sleep", "view", "--night-of", "2026-07-04", "2026-07-05"], CONFLICT),
        (
            ["activity", "list", "--limit"],
            "Option '--limit' needs a value. Run 'garmin activity list --help'.",
        ),
        (["sleep", "view", "--raw=1"], "Option '--raw' takes no value. Remove '=1'."),
        (
            ["activity", "list", "--lim", "3"],
            "Unknown option '--lim' for 'garmin activity list'. "
            "Did you mean '--limit'? Run 'garmin activity list --help' for all "
            "options.",
        ),
        (
            ["--raw", "sleep", "view"],
            "Option '--raw' goes after the command. Run 'garmin sleep view --raw'.",
        ),
        (
            ["--debug", "--raw", "sleep", "view", "2026-07-05"],
            "Option '--raw' goes after the command. "
            "Run 'garmin --debug sleep view --raw 2026-07-05'.",
        ),
        (["weight", "create", "0"], f"Invalid weight '0'. {INVALID_WEIGHT}"),
        (["weight", "create", "-5"], f"Invalid weight '-5'. {INVALID_WEIGHT}"),
        (["weight", "create", "x"], f"Invalid weight 'x'. {INVALID_WEIGHT}"),
        (["weight", "create", "inf"], f"Invalid weight 'inf'. {INVALID_WEIGHT}"),
        (
            ["weight", "create", "82.4", "--at", "2026-07-05"],
            "Invalid --at '2026-07-05'. Use 'YYYY-MM-DD HH:MM' in local time.",
        ),
        (
            ["weight", "create", "82.4", "--unit", "st"],
            "Invalid --unit 'st'. Use kg or lbs.",
        ),
        (
            ["weight", "create"],
            "Missing weight for 'garmin weight create'. "
            "Run 'garmin weight create --help'.",
        ),
        (["weight", "creat"], "Unknown command 'creat'. Did you mean 'create'?"),
        (
            ["weight", "82.4"],
            "Unknown command '82.4'. Run 'garmin weight <command>', one of: list, "
            "create, delete.",
        ),
        (
            ["weight", "create", "82.4", "--from", "today"],
            "Unknown option '--from' for 'garmin weight create'. "
            "Run 'garmin weight create --help' for all options.",
        ),
        (
            ["--limit=3", "activity", "list"],
            "Option '--limit=3' goes after the command. "
            "Run 'garmin activity list --limit=3'.",
        ),
        (
            ["login"],
            f"Unknown command 'login'. Run 'garmin <command>', one of: {COMMANDS}.",
        ),
        (["activities"], "Unknown command 'activities'. Did you mean 'activity'?"),
        (
            ["activity", "123"],
            "Unknown command '123'. Run 'garmin activity "
            "<command>', one of: list, view, download, create, edit, delete.",
        ),
        (
            ["activity", "add", "--type", "running"],
            "Unknown command 'add'. Run 'garmin activity <command>', one of: list, "
            "view, download, create, edit, delete.",
        ),
        (["workouts"], "Unknown command 'workouts'. Did you mean 'workout'?"),
        (
            ["workout", "123"],
            "Unknown command '123'. Run 'garmin workout "
            "<command>', one of: list, view, calendar, create, edit, delete, "
            "schedule, unschedule.",
        ),
        (
            ["workout", "add", "--file", "w.json"],
            "Unknown command 'add'. Run 'garmin workout <command>', one of: list, "
            "view, calendar, create, edit, delete, schedule, unschedule.",
        ),
        (
            ["weight", "add", "82.4"],
            "Unknown command 'add'. Run 'garmin weight "
            "<command>', one of: list, create, delete.",
        ),
        (
            ["sleep", "today"],
            "Unknown command 'today'. Run 'garmin sleep <command>', one of: view, set.",
        ),
        (
            ["stats", "today"],
            "Unknown command 'today'. Run 'garmin stats <command>', one of: view.",
        ),
        (
            ["course", "send", "1", "--device", "2"],
            "Unknown command 'send'. Run 'garmin course <command>', one of: list, "
            "view, create, push, delete, edit.",
        ),
        (
            ["pacepro", "send", "1", "--device", "2"],
            "Unknown command 'send'. Run 'garmin pacepro <command>', one of: list, "
            "view, create, edit, delete, push.",
        ),
        (
            ["weight"],
            "No command given. Run 'garmin weight <command>', one of: "
            "list, create, delete.",
        ),
        (
            ["bp"],
            "No command given. Run 'garmin bp <command>', one of: list, "
            "create, delete.",
        ),
        (
            ["weight", "--from", "2026-07-01", "--to", "2026-07-05"],
            "Option '--from' belongs to 'garmin weight list'. Move it after 'list'.",
        ),
        (
            ["course", "--raw", "view", "1"],
            "Option '--raw' belongs to 'garmin course list'. Move it after 'list'.",
        ),
        (
            ["weight", "--unit=lbs", "create", "82.4"],
            "Option '--unit=lbs' belongs to 'garmin weight create'. "
            "Move it after 'create'.",
        ),
        *ID_ERRORS,
    ],
)
def test_argument_error_exits_2_with_one_line(
    argv: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient()

    assert run(argv, client, capsys) == (2, "", f"garmin: {message}\n")
    assert client.calls == []


def test_reads_sys_argv_by_default(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["garmin", "--raw", "sleep", "view"])

    with pytest.raises(SystemExit):
        main(connect=FakeClient)

    assert capsys.readouterr().err == (
        "garmin: Option '--raw' goes after the command. "
        "Run 'garmin sleep view --raw'.\n"
    )


def test_missing_argument_generic_message(capsys: pytest.CaptureFixture[str]) -> None:
    parser = CliParser(prog="garmin demo")
    parser.add_argument("name")

    with pytest.raises(SystemExit) as exit:
        parser.parse_args([])

    assert exit.value.code == 2
    assert capsys.readouterr().err == (
        "garmin: Missing name for 'garmin demo'. Run 'garmin demo --help'.\n"
    )


def test_invalid_choice_on_subcommand_generic_message(
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = CliParser(prog="garmin")
    demo = parser.add_subparsers().add_parser("demo")
    demo.add_argument("--unit", choices=["kg", "lb"])

    with pytest.raises(SystemExit) as exit:
        parser.parse_args(["demo", "--unit", "st"])

    assert exit.value.code == 2
    # Python 3.12 patch releases differ in how they quote the choices.
    err = capsys.readouterr().err
    assert err.startswith("garmin: Argument --unit: invalid choice: 'st' (choose from")
    assert err.endswith("). Run 'garmin demo --help'.\n")
    assert err.count("\n") == 1


def test_prints_nothing_for_a_command_that_wrote_stdout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(stats, "stats", lambda _args, _connect: output.NO_STDOUT)

    assert main(["stats", "view"], connect=lambda: FakeClient()) == 0
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "")


def test_prints_json_indented_by_2(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(get_stats={"totalSteps": [1]})

    assert main(["stats", "view", "--raw"], connect=lambda: client) == 0
    assert capsys.readouterr().out == '{\n  "totalSteps": [\n    1\n  ]\n}\n'


@pytest.mark.parametrize(
    ("argv", "key"),
    [(["activity", "list"], "name"), (["activity", "list", "--raw"], "activityName")],
)
def test_prints_non_ascii_text_as_is(
    argv: list[str], key: str, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(get_activities=[{"activityName": "Bieg w Łodzi"}])

    assert main(argv, connect=lambda: client) == 0
    assert capsys.readouterr().out == f'[\n  {{\n    "{key}": "Bieg w Łodzi"\n  }}\n]\n'


@pytest.mark.parametrize("encoding", ["cp1252", "ascii"])
def test_escapes_text_the_stdout_cannot_encode(
    encoding: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    stdout = io.TextIOWrapper(io.BytesIO(), encoding=encoding, newline="\n")
    monkeypatch.setattr(sys, "stdout", stdout)
    client = FakeClient(get_activities=[{"activityName": "Bieg w Łodzi"}])

    assert main(["activity", "list"], connect=lambda: client) == 0
    stdout.flush()
    assert stdout.buffer.getvalue() == (
        b'[\n  {\n    "name": "Bieg w \\u0141odzi"\n  }\n]\n'
    )


@pytest.mark.parametrize(
    "command",
    [
        ["activity", "list"],
        ["activity", "view"],
        ["sleep", "view"],
        ["stats", "view"],
        ["weight", "list"],
        ["bp", "list"],
        ["workout", "list"],
        ["workout", "view"],
    ],
)
def test_raw_help_on_every_data_command(
    command: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    help_text = " ".join(help_output([*command, "--help"], capsys).split())

    assert "--raw print the full Garmin response" in help_text


NETWORK = "Check your internet connection and try again."
REJECTED = "Check the values you gave, or rerun with --debug to see Garmin's response."
RATE_LIMITED = (
    "Garmin is rate-limiting requests from this machine. "
    "Wait a few minutes and try again."
)
NOT_LOGGED_IN = (
    "Not logged in: no valid saved login in ~/.garminconnect. Run 'garmin auth login'."
)
UNEXPECTED = (
    "Rerun with --debug and report it at "
    "https://github.com/PatrykPodworski/garmin-cli/issues."
)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (GarminCliError("Not synced.", "Sync it."), "Not synced. Sync it."),
        (
            GarminConnectTooManyRequestsError("Rate limit exceeded: 429"),
            RATE_LIMITED,
        ),
        (
            GarminConnectConnectionError("Stats server error (503)\nbody"),
            "Could not reach Garmin Connect (GarminConnectConnectionError: "
            f"Stats server error (503)). {NETWORK}",
        ),
        # garminconnect's messages: `Garmin.connectapi` wraps the HTTP client's
        # `API Error <status> - <detail>`.
        (
            GarminConnectNotFoundError("API call client error (404): API Error 404"),
            f"Garmin Connect rejected the request (HTTP 404). {REJECTED}",
        ),
        (
            GarminConnectConnectionError(
                "API call client error (422): API Error 422 - Invalid date"
            ),
            f"Garmin Connect rejected the request (HTTP 422). {REJECTED}",
        ),
        (
            GarminConnectConnectionError("API call HTTP error: API Error 503"),
            "Could not reach Garmin Connect (GarminConnectConnectionError: API call "
            f"HTTP error: API Error 503). {NETWORK}",
        ),
        (
            GarminConnectConnectionError(
                "Connection error: HTTPSConnectionPool(host='connectapi.garmin.com', "
                "port=443): Read timed out."
            ),
            "Could not reach Garmin Connect (GarminConnectConnectionError: Connection "
            f"error: HTTPSConnectionPool(host='connectapi.garmin.com', po). {NETWORK}",
        ),
        (GarminConnectConnectionError("API Error 429"), RATE_LIMITED),
        (
            requests.exceptions.ConnectionError("connection refused"),
            f"Could not reach Garmin Connect (ConnectionError: connection refused). "
            f"{NETWORK}",
        ),
        (
            requests.exceptions.Timeout("x" * 200),
            f"Could not reach Garmin Connect (Timeout: {'x' * 91}). {NETWORK}",
        ),
        (
            requests.exceptions.ConnectionError(
                "Max retries exceeded with url: /sso?ticket=ST-0000-fake (refused)"
            ),
            "Could not reach Garmin Connect (ConnectionError: Max retries exceeded "
            f"with url: /sso?… (refused)). {NETWORK}",
        ),
        (
            GarminConnectConnectionError("401 for Authorization: Bearer fake.token"),
            "Could not reach Garmin Connect (GarminConnectConnectionError: 401 for "
            f"Authorization: Bearer …). {NETWORK}",
        ),
        (
            RuntimeError("first line\nsecond line with fake-secret"),
            f"Unexpected error (RuntimeError: first line). {UNEXPECTED}",
        ),
        (
            requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0),
            "Garmin Connect sent a response garmin-cli could not read. Try again in "
            "a few minutes; if it keeps failing, rerun with --debug and report it at "
            "https://github.com/PatrykPodworski/garmin-cli/issues.",
        ),
        (
            PermissionError(13, "Permission denied"),
            "Unexpected error (PermissionError: [Errno 13] Permission denied). "
            f"{UNEXPECTED}",
        ),
        (
            KeyError("x"),
            f"Unexpected error (KeyError: 'x'). {UNEXPECTED}",
        ),
    ],
)
def test_error_exits_1_with_message(
    error: Exception, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient(get_stats=error)

    assert main(["stats", "view"], connect=lambda: client) == 1
    out = capsys.readouterr()
    assert out.err == f"garmin: {message}\n"
    assert out.out == ""


def test_expired_token_during_data_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    client = FakeClient(get_stats=GarminConnectAuthenticationError("401"))

    assert main(["stats", "view"], connect=lambda: client) == 1
    out = capsys.readouterr()
    assert out.err == (
        "garmin: Not logged in: no valid saved login in ~/.garminconnect. "
        "Run 'garmin auth login'.\n"
    )
    assert out.out == ""


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_login_on_a_write_says_not_logged_in(
    status: int, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    # Writes call garminconnect's HTTP client, which raises a 401 or 403 as
    # a connection error after its own token refresh.
    client = FakeClient(get_stats=GarminConnectConnectionError(f"API Error {status}"))

    assert main(["stats", "view"], connect=lambda: client) == 1
    assert capsys.readouterr().err == f"garmin: {NOT_LOGGED_IN}\n"


def test_debug_reraises_rejected_request() -> None:
    error = GarminConnectConnectionError("API Error 400 - Invalid weight")
    client = FakeClient(get_stats=error)

    with pytest.raises(GarminConnectConnectionError) as raised:
        main(["--debug", "stats", "view"], connect=lambda: client)

    assert raised.value is error


def test_debug_keeps_network_error_message(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(
        get_stats=GarminConnectConnectionError("API call HTTP error: API Error 500")
    )

    assert main(["--debug", "stats", "view"], connect=lambda: client) == 1
    assert capsys.readouterr().err == (
        "garmin: Could not reach Garmin Connect (GarminConnectConnectionError: API "
        f"call HTTP error: API Error 500). {NETWORK}\n"
    )


def test_debug_reraises_unexpected_error() -> None:
    client = FakeClient(get_stats=KeyError("x"))

    with pytest.raises(KeyError):
        main(["--debug", "stats", "view"], connect=lambda: client)


@pytest.mark.parametrize(
    "argv",
    [
        ["stats", "--debug", "view"],
        ["stats", "view", "--debug"],
        ["stats", "view", "2026-07-05", "--debug"],
    ],
)
def test_debug_after_the_command_reraises_unexpected_error(argv: list[str]) -> None:
    client = FakeClient(get_stats=KeyError("x"))

    with pytest.raises(KeyError):
        main(argv, connect=lambda: client)


def test_without_debug_unexpected_error_is_one_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(get_stats=KeyError("x"))

    assert main(["stats", "view"], connect=lambda: client) == 1
    assert (
        capsys.readouterr().err
        == f"garmin: Unexpected error (KeyError: 'x'). {UNEXPECTED}\n"
    )


def test_debug_keeps_expected_error_message(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(get_stats=GarminCliError("Not synced.", "Sync it."))

    assert main(["--debug", "stats", "view"], connect=lambda: client) == 1
    assert capsys.readouterr().err == "garmin: Not synced. Sync it.\n"


def test_interrupt_exits_1_with_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    client = FakeClient(get_stats=KeyboardInterrupt())

    assert main(["stats", "view"], connect=lambda: client) == 1
    out = capsys.readouterr()
    assert out.err == "garmin: Interrupted.\n"
    assert out.out == ""


class FailingStdout(io.StringIO):
    """A stdout whose `write` or `flush` raises `error` once. A closed pipe, as with
    `garmin … | head`, fails on the flush for a small result and already on the
    write for a large one. Ctrl-C hits the write while a full pipe blocks it, as
    with `garmin … | less`."""

    def __init__(self, fd: int, failing: str, error: type[BaseException]) -> None:
        super().__init__()
        self.fd = fd
        self.failing = failing
        self.error = error

    def write(self, text: str) -> int:
        if self.failing == "write":
            self.failing = ""
            raise self.error
        return super().write(text)

    def flush(self) -> None:
        if self.failing == "flush":
            self.failing = ""
            raise self.error

    def fileno(self) -> int:
        return self.fd


@pytest.mark.parametrize("failing", ["write", "flush"])
def test_closed_pipe_exits_1_quietly(
    failing: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(get_stats={"totalSteps": 1})
    stdout = tmp_path / "stdout"

    with stdout.open("w") as file:
        closed = FailingStdout(file.fileno(), failing, BrokenPipeError)
        monkeypatch.setattr(sys, "stdout", closed)
        assert main(["stats", "view", "--raw"], connect=lambda: client) == 1
        # Python flushes stdout again at exit; that write must not reach the pipe.
        os.write(file.fileno(), b"flushed at exit")

    assert capsys.readouterr().err == ""
    assert stdout.read_text() == ""


@pytest.mark.parametrize("failing", ["write", "flush"])
def test_interrupt_while_printing_exits_1_with_one_line(
    failing: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient(get_stats={"totalSteps": 1})
    stdout = tmp_path / "stdout"

    with stdout.open("w") as file:
        blocked = FailingStdout(file.fileno(), failing, KeyboardInterrupt)
        monkeypatch.setattr(sys, "stdout", blocked)
        assert main(["stats", "view", "--raw"], connect=lambda: client) == 1
        # Python flushes stdout again at exit; that write must not block on the
        # full pipe.
        os.write(file.fileno(), b"flushed at exit")

    assert capsys.readouterr().err == "garmin: Interrupted.\n"
    assert stdout.read_text() == ""


LONG_TOKENS = '{"di_token": "' + "f" * 120 + '"}'
QUESTION_MARK_TOKENS = '{"a": "x?y", "b": "fake-secret"}'


@pytest.mark.parametrize(
    ("tokens", "error", "shown"),
    [
        pytest.param(
            '{"fake": "token"}',
            ValueError('bad tokens {"fake": "token"}'),
            "ValueError: bad tokens GARMINTOKENS",
            id="token-json",
        ),
        pytest.param(
            LONG_TOKENS,
            RuntimeError(f"bad {LONG_TOKENS}"),
            "RuntimeError: bad GARMINTOKENS",
            id="hidden-before-the-cap",
        ),
        pytest.param(
            QUESTION_MARK_TOKENS,
            RuntimeError(f"bad {QUESTION_MARK_TOKENS}"),
            "RuntimeError: bad GARMINTOKENS",
            id="with-question-mark",
        ),
    ],
)
def test_error_message_hides_garmintokens(
    tokens: str,
    error: Exception,
    shown: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GARMINTOKENS", tokens)
    client = FakeClient(get_stats=error)

    assert main(["stats", "view"], connect=lambda: client) == 1
    assert (
        capsys.readouterr().err == f"garmin: Unexpected error ({shown}). {UNEXPECTED}\n"
    )


def test_debug_help(capsys: pytest.CaptureFixture[str]) -> None:
    help_text = " ".join(help_output(["--help"], capsys).split())

    assert "--debug show the full traceback for unexpected errors" in help_text


def test_round_floats_walks_dicts_and_lists() -> None:
    value = {
        "a": 0.800000011920929,
        "b": [4056.409912109375, {"c": 124.0}],
        "d": 7,
        "e": "x",
        "f": None,
        "g": True,
    }

    result = round_floats(value)

    assert result == {
        "a": 0.8,
        "b": [4056.41, {"c": 124.0}],
        "d": 7,
        "e": "x",
        "f": None,
        "g": True,
    }
    assert result["g"] is True


@pytest.mark.parametrize(
    ("argv", "key", "expected"),
    [
        (["activity", "list"], "aerobic_te", 0.8),
        (["activity", "list", "--raw"], "aerobicTrainingEffect", 0.800000011920929),
    ],
)
def test_activities_rounds_summary_not_raw(
    argv: list[str], key: str, expected: float, capsys: pytest.CaptureFixture[str]
) -> None:
    activity = {"activityId": 1, "aerobicTrainingEffect": 0.800000011920929}

    result = run_json(argv, FakeClient(get_activities=[activity]), capsys)

    assert result[0][key] == expected


def test_weight_rounds_summary_not_raw(capsys: pytest.CaptureFixture[str]) -> None:
    weigh_ins = {
        "dailyWeightSummaries": [
            {
                "allWeightMetrics": [
                    {
                        "calendarDate": "2026-07-05",
                        "date": 1783236900000,
                        "weight": 70412.3456,
                        "bodyFat": 18.500000476837158,
                    }
                ]
            }
        ]
    }
    client = FakeClient(get_weigh_ins=weigh_ins)

    [record] = run_json(["weight", "list"], client, capsys)
    raw = run_json(["weight", "list", "--raw"], client, capsys)

    assert record["weight_kg"] == 70.41
    assert raw == weigh_ins


VERBS = {
    "list",
    "view",
    "create",
    "edit",
    "delete",
    "set",
    "login",
    "logout",
    "status",
    "schedule",
    "unschedule",
    "calendar",
    "download",
    "push",
}


def test_every_command_is_a_noun_with_known_verbs() -> None:
    nouns = build_parser().commands

    assert list(nouns) == [
        "auth",
        "weight",
        "bp",
        "sleep",
        "activity",
        "stats",
        "recovery",
        "workout",
        "exercise",
        "course",
        "pacepro",
        "device",
        "help",
    ]
    # `garmin help` is a command of its own, as in gh (#122).
    for noun, group in list(nouns.items())[:-1]:
        verbs = cast(CliParser, group).commands
        assert verbs, f"'garmin {noun}' is not a group of commands"
        for verb, command in verbs.items():
            assert verb in VERBS, f"'garmin {noun} {verb}' uses an unknown verb"
            assert not cast(CliParser, command).commands


def format_string(node: ast.JoinedStr) -> str:
    return "".join(
        str(part.value) if isinstance(part, ast.Constant) else "{…}"
        for part in node.values
    )


def quoted_commands() -> list[tuple[str, str]]:
    """`(file, command)` for each `'garmin …'` in the strings of `src/garmin_cli`.
    Adjacent string literals are one string in the syntax tree."""
    found = []
    for path in sorted(Path("src/garmin_cli").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.JoinedStr):
                text = format_string(node)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value
            else:
                continue
            found += [
                (path.name, command)
                for command in re.findall(r"'(garmin [^']*)'", text)
            ]
    return found


def resolves(command: str) -> bool:
    """Whether the words of `command` name a command of `build_parser()`. A group
    takes a verb or a `<command>` or `{…}` placeholder; a command's arguments and
    options are not command words."""
    parser = build_parser()
    for word in command.split()[1:]:
        if not parser.commands:
            return True
        if word == "<command>" or word.startswith("{"):
            return True
        if word not in parser.commands:
            return False
        parser = cast(CliParser, parser.commands[word])
    return not parser.commands


def test_messages_name_existing_commands() -> None:
    commands = quoted_commands()

    assert ("auth.py", "garmin auth login") in commands
    assert [
        (file, command) for file, command in commands if not resolves(command)
    ] == []


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("garmin auth login", True),
        ("garmin sleep view --night-of DATE", True),
        ("garmin workout <command> --help", True),
        ("garmin {…} list", True),
        ("garmin activity view {…}", True),
        ("garmin login", False),
        ("garmin sleep", False),
        ("garmin workout ID --raw", False),
        ("garmin weight --from DATE --to DATE", False),
        ("garmin course send", False),
    ],
)
def test_resolves_command_words(command: str, expected: bool) -> None:
    assert resolves(command) is expected


WRITE_COMMANDS = [
    ["weight", "create", "82.4"],
    ["weight", "delete", "1", "--date", "2026-07-05"],
    ["bp", "create", "121", "79"],
    ["bp", "delete", "1", "--date", "2026-07-05"],
]


@pytest.mark.parametrize(
    "option", [["--from", "2026-07-01"], ["--to", "2026-07-05"], ["--raw"]]
)
@pytest.mark.parametrize("command", WRITE_COMMANDS)
def test_list_option_before_a_write_verb_exits_2(
    option: list[str], command: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeClient()
    noun, *rest = command

    assert run([noun, *option, *rest], client, capsys) == (
        2,
        "",
        f"garmin: Option '{option[0]}' belongs to 'garmin {noun} list'. "
        "Move it after 'list'.\n",
    )
    assert client.calls == []
