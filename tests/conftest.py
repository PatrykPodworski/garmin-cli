import json
import sys
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

# Python runs src/**/__pycache__/x.pyc when x.py has the mtime, in whole seconds,
# and the size it was compiled from. `mutmut apply`, an import and `git restore`
# within one second leave a mutant there that keeps both, and the tests then ran
# the mutant (#176). The tests compile src/ from source: they read bytecode from a
# folder that does not exist and write none.
sys.dont_write_bytecode = True
sys.pycache_prefix = str(Path(tempfile.gettempdir()) / f"garmin-cli-{uuid.uuid4()}")

from garmin_cli.cli import main  # noqa: E402


class FakeClient:
    """Returns `responses[name]` for any `client.name(...)`, raises it when it is
    an exception, or returns what it returns for the call's arguments when it is
    callable, and records the call."""

    # `Garmin.client`, the HTTP client; a test sets it when the command uses it.
    client: Any
    # Set by `Garmin.login`; a test sets them when the command reads them.
    display_name: str | None
    full_name: str | None

    def __init__(self, **responses: Any) -> None:
        self.responses = responses
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Callable[..., Any]:
        if name not in self.responses:
            raise AttributeError(name)

        def method(*args: Any, **kwargs: Any) -> Any:
            self.calls.append((name, args, kwargs))
            response = self.responses[name]
            if isinstance(response, BaseException):
                raise response
            if callable(response):
                return response(*args, **kwargs)
            return response

        return method


def never_connect() -> Any:
    raise AssertionError("connect was called")


def connect_to(client: Any) -> Callable[[], Any]:
    """Logs in to `client`; with `None`, a login fails the test."""
    return never_connect if client is None else lambda: client


def run(
    argv: list[str], client: Any, capsys: pytest.CaptureFixture[str]
) -> tuple[int, str, str]:
    """`(exit code, stdout, stderr)` of `garmin <argv>`, also when it exits through
    `SystemExit`. With `client` `None`, the command must not log in."""
    try:
        code = main(argv, connect=connect_to(client))
    except SystemExit as exit:
        code = int(exit.code or 0)
    out = capsys.readouterr()
    return code, out.out, out.err


def run_json(argv: list[str], client: Any, capsys: pytest.CaptureFixture[str]) -> Any:
    assert main(argv, connect=connect_to(client)) == 0
    return json.loads(capsys.readouterr().out)


def fail_after(client: FakeClient, write: str, read: str, error: BaseException) -> None:
    """Makes `client.<read>(...)` raise `error` once `client.<write>(...)` has run."""
    call = getattr(client, write)

    def write_then_fail(*args: Any, **kwargs: Any) -> Any:
        result = call(*args, **kwargs)
        client.responses[read] = error
        return result

    setattr(client, write, write_then_fail)
