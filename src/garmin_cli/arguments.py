import argparse
from collections.abc import Callable
from typing import NoReturn


def fail(args: argparse.Namespace, message: str) -> NoReturn:
    """Exits 2 with `garmin: <message>` on stderr, as an argument error of the
    parsed command."""
    parser: argparse.ArgumentParser = args.parser
    parser.exit(2, f"garmin: {message}\n")


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(
            f"Invalid --limit '{value}'. Use a whole number of 1 or more."
        )
    return number


def positive_id(what: str, hint: str) -> Callable[[str], int]:
    """An argparse `type` that takes an ID of 1 or more, and otherwise fails with
    `Invalid <what> ID '<value>'. <hint>`."""

    def parse(value: str) -> int:
        try:
            number = int(value)
        except ValueError:
            number = 0
        if number < 1:
            raise argparse.ArgumentTypeError(f"Invalid {what} ID '{value}'. {hint}")
        return number

    return parse


def add_raw_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--raw", action="store_true", help="print the full Garmin response"
    )


def add_limit_argument(parser: argparse.ArgumentParser, things: str) -> None:
    parser.add_argument(
        "--limit",
        type=positive_int,
        default=20,
        help=f"max {things} to return (default: 20)",
    )


def source_of(args: argparse.Namespace) -> str:
    """How messages name the `--file` argument."""
    return "stdin" if args.file == "-" else f"'{args.file}'"


def local_name(tag: str) -> str:
    """`{http://www.topografix.com/GPX/1/1}trkpt` -> `trkpt`."""
    return tag.rpartition("}")[2]
