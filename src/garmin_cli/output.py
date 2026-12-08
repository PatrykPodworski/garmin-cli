import sys
from collections.abc import Callable
from typing import Any

# A command returns this after writing stdout itself, so `main` prints nothing.
NO_STDOUT = object()


def note(message: str) -> None:
    """Prints `garmin: <message>` to stderr, the one line a command adds to its
    output."""
    print(f"garmin: {message}", file=sys.stderr)


def compact(record: dict[str, Any]) -> dict[str, Any]:
    """`record` without its `None` values: a summary omits a field Garmin left out."""
    return {key: value for key, value in record.items() if value is not None}


def delete_or_preview(
    dry_run: bool, what: str, record_id: int, delete: Callable[[], Any]
) -> dict[str, int]:
    """The end of a delete command: with --dry-run it names `what` and deletes
    nothing, otherwise it calls `delete` and confirms."""
    if dry_run:
        note(f"Would delete {what}.")
        return {"would_delete": record_id}
    delete()
    note(f"Deleted {what}.")
    return {"deleted": record_id}
