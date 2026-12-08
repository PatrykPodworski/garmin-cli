import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import FakeClient, run_json
from garminconnect import (
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

from garmin_cli import auth
from garmin_cli.cli import main
from garmin_cli.errors import GarminCliError


def test_connect_logs_in_with_tokenstore(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    logins: list[str] = []

    class FakeGarmin:
        def login(self, tokenstore: str) -> None:
            logins.append(tokenstore)

    monkeypatch.setattr(auth, "Garmin", FakeGarmin)

    assert isinstance(auth.connect(), FakeGarmin)
    assert logins == ["~/.garminconnect"]


def test_connect_uses_garmintokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GARMINTOKENS", "/tokens")
    fake = FakeGarmin()
    monkeypatch.setattr(auth, "Garmin", lambda: fake)

    auth.connect()

    assert fake.tokenstore == "/tokens"


def test_connect_without_tokens_says_to_log_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)

    class NoTokens:
        def login(self, tokenstore: str) -> None:
            raise GarminConnectAuthenticationError("Username and password are required")

    monkeypatch.setattr(auth, "Garmin", NoTokens)

    with pytest.raises(GarminCliError) as error:
        auth.connect()

    assert str(error.value) == (
        "Not logged in: no valid saved login in ~/.garminconnect. Run 'garmin auth "
        "login'."
    )


# garminconnect also accepts the token JSON itself in GARMINTOKENS, so its value
# is never printed.
GARMINTOKENS_VALUES = ["/tokens", '{"di_token": "fake-token"}', '[{"di": "fake"}]']


@pytest.mark.parametrize("value", GARMINTOKENS_VALUES)
def test_connect_without_tokens_names_garmintokens(
    value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GARMINTOKENS", value)

    class ExpiredTokens:
        def login(self, tokenstore: str) -> None:
            raise GarminConnectAuthenticationError("expired")

    monkeypatch.setattr(auth, "Garmin", ExpiredTokens)

    with pytest.raises(GarminCliError) as error:
        auth.connect()

    assert str(error.value) == (
        "Not logged in: no valid saved login in the token store in GARMINTOKENS. "
        "Run 'garmin auth login'."
    )


class FakeTokenStore:
    """`Garmin.client`; records where the tokens are saved."""

    def __init__(self) -> None:
        self.saved: list[str] = []

    def dump(self, path: str) -> None:
        self.saved.append(path)


class FakeGarmin:
    def __init__(
        self,
        email: str | None = None,
        password: str | None = None,
        prompt_mfa: Callable[[], str] | None = None,
        needs_mfa: bool = False,
    ) -> None:
        self.email = email
        self.password = password
        self.prompt_mfa = prompt_mfa
        self.needs_mfa = needs_mfa
        self.tokenstore: str | None = None
        self.store_was_empty: bool | None = None
        self.mfa_code: str | None = None
        self.client = FakeTokenStore()

    def login(self, tokenstore: str) -> None:
        self.tokenstore = tokenstore
        self.store_was_empty = os.path.isdir(tokenstore) and not os.listdir(tokenstore)
        if self.needs_mfa:
            assert self.prompt_mfa is not None
            # garminconnect wraps whatever prompt_mfa raises.
            try:
                self.mfa_code = self.prompt_mfa()
            except Exception as error:
                raise GarminConnectConnectionError(f"Login failed: {error}") from error


def no_connect() -> Any:
    raise AssertionError("login must not load saved tokens")


def fake_keychain(
    monkeypatch: pytest.MonkeyPatch, returncode: int = 0, stdout: str = "fake-pass\n"
) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs == {"capture_output": True, "text": True}
        calls.append(args)
        return subprocess.CompletedProcess(args, returncode, stdout, "not found")

    monkeypatch.setattr(subprocess, "run", run)
    return calls


def fake_garmin(
    monkeypatch: pytest.MonkeyPatch, needs_mfa: bool = False
) -> list[FakeGarmin]:
    clients: list[FakeGarmin] = []

    def create(email: str, password: str, prompt_mfa: Callable[[], str]) -> FakeGarmin:
        client = FakeGarmin(email, password, prompt_mfa, needs_mfa)
        clients.append(client)
        return client

    monkeypatch.setattr(auth, "Garmin", create)
    return clients


def test_login_saves_tokens(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    calls = fake_keychain(monkeypatch)
    clients = fake_garmin(monkeypatch)

    code = main(["auth", "login"], connect=no_connect)

    assert code == 0
    assert calls == [
        [
            "/usr/bin/security",
            "find-generic-password",
            "-s",
            "garmin",
            "-a",
            "runner@example.com",
            "-w",
        ]
    ]
    [client] = clients
    assert (client.email, client.password) == ("runner@example.com", "fake-pass")
    assert client.store_was_empty
    assert client.client.saved == ["~/.garminconnect"]
    out = capsys.readouterr()
    assert json.loads(out.out) == {"tokenstore": "~/.garminconnect"}
    assert "fake-pass" not in out.out + out.err


def test_login_saves_tokens_to_garmintokens(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    monkeypatch.setenv("GARMINTOKENS", "/tokens")
    fake_keychain(monkeypatch)
    clients = fake_garmin(monkeypatch)

    assert main(["auth", "login"], connect=no_connect) == 0
    assert clients[0].store_was_empty
    assert clients[0].client.saved == ["/tokens"]
    assert json.loads(capsys.readouterr().out) == {
        "tokenstore": "the token store in GARMINTOKENS"
    }


def test_login_prompts_for_mfa_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch)
    clients = fake_garmin(monkeypatch, needs_mfa=True)
    prompts: list[str] = []

    def answer(prompt: str) -> str:
        prompts.append(prompt)
        return "123456"

    monkeypatch.setattr("builtins.input", answer)

    assert main(["auth", "login"], connect=no_connect) == 0
    assert prompts == ["MFA code: "]
    assert clients[0].mfa_code == "123456"


# Keychain passwords may end in any character; only the newline `security`
# appends is stripped.
@pytest.mark.parametrize("password", ["fake-pass ", "fake-passX"])
def test_login_keeps_trailing_password_characters(
    password: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch, stdout=password + "\n")
    clients = fake_garmin(monkeypatch)

    assert main(["auth", "login"], connect=no_connect) == 0
    assert clients[0].password == password


def assert_login_error(capsys: pytest.CaptureFixture[str], code: int, err: str) -> None:
    assert code == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == f"garmin: {err}\n"
    assert "fake-pass" not in out.err


def test_login_without_email_names_the_variable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GARMIN_EMAIL", raising=False)
    calls = fake_keychain(monkeypatch)

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "GARMIN_EMAIL is not set. Run 'export GARMIN_EMAIL=you@example.com' "
        "with your Garmin account email.",
    )
    assert calls == []


def test_login_without_keychain_entry(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch, returncode=44, stdout="")
    clients = fake_garmin(monkeypatch)

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "No Keychain password for account runner@example.com (service 'garmin'). "
        "Add it with 'security add-generic-password -s garmin -a "
        "runner@example.com -w'.",
    )
    assert clients == []


def test_login_without_security_tool(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    monkeypatch.delenv("GARMINTOKENS", raising=False)

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(2, "No such file or directory", "/usr/bin/security")

    monkeypatch.setattr(subprocess, "run", run)

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "'garmin auth login' reads the password from the macOS Keychain, which is not "
        "available here. Log in on a Mac and copy ~/.garminconnect to this machine, "
        "or set GARMINTOKENS to a copied token folder.",
    )


@pytest.mark.parametrize("value", GARMINTOKENS_VALUES)
def test_login_without_security_tool_names_garmintokens(
    value: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    monkeypatch.setenv("GARMINTOKENS", value)

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(2, "No such file or directory", "/usr/bin/security")

    monkeypatch.setattr(subprocess, "run", run)

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "'garmin auth login' reads the password from the macOS Keychain, which is not "
        "available here. Copy a token folder from a Mac that ran 'garmin auth login' "
        "and point GARMINTOKENS at it.",
    )


def failing_garmin(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> list[FakeGarmin]:
    clients: list[FakeGarmin] = []

    class FailingGarmin(FakeGarmin):
        def login(self, tokenstore: str) -> None:
            clients.append(self)
            raise error

    monkeypatch.setattr(auth, "Garmin", FailingGarmin)
    return clients


@pytest.mark.parametrize(
    ("tokens", "name"),
    [(None, "~/.garminconnect"), ("/tokens", "the token store in GARMINTOKENS")],
)
def test_login_reports_tokens_it_cannot_save(
    tokens: str | None,
    name: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    if tokens is None:
        monkeypatch.delenv("GARMINTOKENS", raising=False)
    else:
        monkeypatch.setenv("GARMINTOKENS", tokens)
    fake_keychain(monkeypatch)
    fake_garmin(monkeypatch)

    def unwritable(_self: FakeTokenStore, path: str) -> None:
        raise PermissionError(13, "Permission denied", path)

    monkeypatch.setattr(FakeTokenStore, "dump", unwritable)

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        f"Logged in, but could not save the login to {name} (Permission denied). "
        "Make sure you can write there, then run 'garmin auth login' again.",
    )


def test_login_rejected_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch)
    clients = failing_garmin(
        monkeypatch, GarminConnectAuthenticationError("401 fake-pass")
    )

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "Garmin rejected the login for runner@example.com. Check the Keychain "
        "password for service 'garmin' and run 'garmin auth login' again.",
    )
    assert clients[0].client.saved == []


@pytest.mark.parametrize("value", [*GARMINTOKENS_VALUES[1:], ' {"di_token": "x"}'])
def test_login_with_token_json_in_garmintokens(
    value: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    monkeypatch.setenv("GARMINTOKENS", value)
    fake_keychain(monkeypatch)
    clients = fake_garmin(monkeypatch)

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "GARMINTOKENS holds the token JSON itself, so 'garmin auth login' has no "
        "folder to save the new login to. Set GARMINTOKENS to a token folder path, "
        "or unset it, and run 'garmin auth login' again.",
    )
    assert clients == []


def test_login_rate_limited(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch)
    failing_garmin(monkeypatch, GarminConnectTooManyRequestsError("429"))

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "Garmin is rate-limiting logins from this machine. Wait about an hour, "
        "then run 'garmin auth login' again.",
    )


def test_login_connection_error_passes_through(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch)
    failing_garmin(monkeypatch, GarminConnectConnectionError("Login failed: timeout"))

    code = main(["auth", "login"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "Could not reach Garmin Connect (GarminConnectConnectionError: Login failed: "
        "timeout). Check your internet connection and try again.",
    )


def mfa_answer(monkeypatch: pytest.MonkeyPatch, answer: Callable[[str], str]) -> None:
    monkeypatch.setenv("GARMIN_EMAIL", "runner@example.com")
    fake_keychain(monkeypatch)
    fake_garmin(monkeypatch, needs_mfa=True)
    monkeypatch.setattr("builtins.input", answer)


NO_MFA_CODE = (
    "No MFA code entered. Run 'garmin auth login' in a terminal and type the code from "
    "your Garmin app or email."
)


def test_login_mfa_end_of_input(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def end_of_input(prompt: str) -> str:
        raise EOFError

    mfa_answer(monkeypatch, end_of_input)

    assert_login_error(capsys, main(["auth", "login"], connect=no_connect), NO_MFA_CODE)


def test_login_mfa_empty_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mfa_answer(monkeypatch, lambda prompt: "")

    assert_login_error(capsys, main(["auth", "login"], connect=no_connect), NO_MFA_CODE)


def library_with_fake_io(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, rejected: bool = False
) -> list[str]:
    """Runs the real garminconnect login control flow with its I/O mocked. The
    token store in tmp_path holds a saved session of another account."""
    from garminconnect.client import Client

    (tmp_path / "garmin_tokens.json").write_text(
        json.dumps({"di_token": "fake-token-cached@example.invalid"})
    )
    monkeypatch.setenv("GARMINTOKENS", str(tmp_path))
    monkeypatch.setenv("GARMIN_EMAIL", "requested@example.invalid")
    fake_keychain(monkeypatch)
    credential_logins: list[str] = []

    def credential_login(
        self: Client, email: str, password: str, **kwargs: Any
    ) -> tuple[None, None]:
        credential_logins.append(email)
        if rejected:
            raise GarminConnectAuthenticationError("fake rejection")
        self.loads(json.dumps({"di_token": f"fake-token-{email}"}))
        return None, None

    def connectapi(self: Client, path: str, **kwargs: Any) -> dict[str, Any]:
        if "socialProfile" in path:
            return {"displayName": "fake-display-name", "profileId": 1}
        return {"userData": {"measurementSystem": "metric"}}

    def no_network(self: Client, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no network in tests")

    monkeypatch.setattr(Client, "login", credential_login)
    monkeypatch.setattr(Client, "connectapi", connectapi)
    monkeypatch.setattr(Client, "request", no_network)
    return credential_logins


def saved_token(tmp_path: Any) -> Any:
    return json.loads((tmp_path / "garmin_tokens.json").read_text())["di_token"]


def test_login_replaces_another_accounts_saved_session(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    credential_logins = library_with_fake_io(tmp_path, monkeypatch)

    assert main(["auth", "login"], connect=no_connect) == 0

    assert credential_logins == ["requested@example.invalid"]
    assert saved_token(tmp_path) == "fake-token-requested@example.invalid"
    assert json.loads(capsys.readouterr().out) == {
        "tokenstore": "the token store in GARMINTOKENS"
    }


def test_rejected_login_keeps_the_saved_session(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    credential_logins = library_with_fake_io(tmp_path, monkeypatch, rejected=True)

    assert main(["auth", "login"], connect=no_connect) == 1

    assert credential_logins == ["requested@example.invalid"]
    assert saved_token(tmp_path) == "fake-token-cached@example.invalid"
    assert capsys.readouterr().err.startswith("garmin: Garmin rejected the login")


def test_status_prints_the_account(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    client = FakeClient()
    client.display_name = "fake-runner"
    client.full_name = "Fake Runner"

    assert run_json(["auth", "status"], client, capsys) == {
        "logged_in": True,
        "display_name": "fake-runner",
        "full_name": "Fake Runner",
        "tokenstore": "~/.garminconnect",
    }


def test_status_without_full_name_prints_null(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMINTOKENS", "/tokens")
    client = FakeClient()
    client.display_name = "fake-runner"
    client.full_name = ""

    assert run_json(["auth", "status"], client, capsys) == {
        "logged_in": True,
        "display_name": "fake-runner",
        "full_name": None,
        "tokenstore": "the token store in GARMINTOKENS",
    }


def test_status_without_valid_tokens_says_to_log_in(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)

    class ExpiredTokens:
        def login(self, tokenstore: str) -> None:
            raise GarminConnectAuthenticationError("expired")

    monkeypatch.setattr(auth, "Garmin", ExpiredTokens)

    code = main(["auth", "status"])

    assert code == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == (
        "garmin: Not logged in: no valid saved login in ~/.garminconnect. "
        "Run 'garmin auth login'.\n"
    )


def home_tokens(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """A saved login in ~/.garminconnect, with HOME at `tmp_path`."""
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    store = tmp_path / ".garminconnect"
    store.mkdir()
    (store / "garmin_tokens.json").write_text('{"di_token": "fake-token"}')
    (store / "notes.txt").write_text("not a token")
    return store


def test_logout_deletes_the_saved_tokens(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = home_tokens(tmp_path, monkeypatch)
    calls = fake_keychain(monkeypatch)

    code = main(["auth", "logout"], connect=no_connect)

    assert code == 0
    assert sorted(path.name for path in store.iterdir()) == ["notes.txt"]
    assert calls == []
    out = capsys.readouterr()
    assert json.loads(out.out) == {"tokenstore": "~/.garminconnect", "deleted": True}
    assert out.err == (
        "garmin: Deleted the saved login in ~/.garminconnect. The Keychain password "
        "stays.\n"
    )


def test_logout_deletes_the_tokens_in_garmintokens(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMINTOKENS", str(tmp_path))
    (tmp_path / "garmin_tokens.json").write_text('{"di_token": "fake-token"}')

    assert main(["auth", "logout"], connect=no_connect) == 0

    assert list(tmp_path.iterdir()) == []
    out = capsys.readouterr()
    assert json.loads(out.out) == {
        "tokenstore": "the token store in GARMINTOKENS",
        "deleted": True,
    }
    assert str(tmp_path) not in out.out + out.err


def test_logout_dry_run_keeps_the_tokens(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = home_tokens(tmp_path, monkeypatch)

    assert main(["auth", "logout", "--dry-run"], connect=no_connect) == 0

    assert sorted(path.name for path in store.iterdir()) == [
        "garmin_tokens.json",
        "notes.txt",
    ]
    out = capsys.readouterr()
    assert json.loads(out.out) == {
        "tokenstore": "~/.garminconnect",
        "would_delete": True,
    }
    assert out.err == "garmin: Would delete the saved login in ~/.garminconnect.\n"


@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
def test_logout_without_saved_tokens(
    dry_run: list[str],
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("GARMINTOKENS", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))

    code = main(["auth", "logout", *dry_run], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "No saved login in ~/.garminconnect. Set GARMINTOKENS if the login is saved "
        "elsewhere.",
    )


def test_logout_without_saved_tokens_in_garmintokens(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMINTOKENS", str(tmp_path / "missing"))

    code = main(["auth", "logout"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "No saved login in the token store in GARMINTOKENS. Check the path in "
        "GARMINTOKENS.",
    )


@pytest.mark.parametrize("value", GARMINTOKENS_VALUES[1:])
def test_logout_with_token_json_in_garmintokens(
    value: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GARMINTOKENS", value)

    code = main(["auth", "logout"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "GARMINTOKENS holds the token JSON itself, so 'garmin auth logout' has no "
        "saved login to delete. Unset GARMINTOKENS to stop using that login.",
    )


def test_logout_refuses_a_symlinked_token_store(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    (store / "garmin_tokens.json").write_text('{"di_token": "fake-token"}')
    (tmp_path / "link").symlink_to(store)
    monkeypatch.setenv("GARMINTOKENS", str(tmp_path / "link"))

    code = main(["auth", "logout"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "garmin-cli does not use the token store in GARMINTOKENS: it is a symlink or "
        "in another user's home folder. Point GARMINTOKENS at a token folder of "
        "your own.",
    )
    assert (store / "garmin_tokens.json").exists()


def test_logout_reports_tokens_it_cannot_delete(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home_tokens(tmp_path, monkeypatch)

    def refuse(self: Path, *args: Any, **kwargs: Any) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "unlink", refuse)

    code = main(["auth", "logout"], connect=no_connect)

    assert_login_error(
        capsys,
        code,
        "Could not delete the saved login in ~/.garminconnect (Permission denied). "
        "Make sure you can write there, then run 'garmin auth logout' again.",
    )
