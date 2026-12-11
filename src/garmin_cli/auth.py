import argparse
import getpass
import os
import subprocess
import tempfile
import warnings
from typing import Any, cast

from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)
from garminconnect.client import token_file_path

from garmin_cli.client import Connect, GarminClient
from garmin_cli.errors import GarminCliError
from garmin_cli.output import note


def tokenstore() -> str:
    return os.environ.get("GARMINTOKENS", "~/.garminconnect")


def tokenstore_name() -> str:
    """The tokenstore for output. GARMINTOKENS may hold the token JSON itself, so
    its value is never printed."""
    if "GARMINTOKENS" in os.environ:
        return "the token store in GARMINTOKENS"
    return tokenstore()


def holds_token_json(value: str) -> bool:
    """Whether a GARMINTOKENS value is the token JSON itself, the way
    garminconnect tells it from a path."""
    return value.strip().startswith(("{", "["))


def not_logged_in() -> GarminCliError:
    return GarminCliError(
        f"Not logged in: no valid saved login in {tokenstore_name()}.",
        "Run 'garmin auth login'.",
    )


def connect() -> GarminClient:
    client = Garmin()
    try:
        client.login(tokenstore())
    except GarminConnectAuthenticationError:
        # Garmin reports missing and expired tokens the same way.
        raise not_logged_in() from None
    # garminconnect ships no py.typed, so `Garmin` is Any to mypy.
    return cast(GarminClient, client)


def ask_mfa_code() -> str:
    try:
        code = input("MFA code: ")
    except EOFError:
        code = ""
    if not code:
        raise GarminCliError(
            "No MFA code entered.",
            "Run 'garmin auth login' in a terminal and type the code from your Garmin "
            "app or email.",
        )
    return code


def keychain_password(email: str) -> str | None:
    """The password in the macOS Keychain, `None` on a machine without one."""
    try:
        # No shell, and the email is a single argument.
        keychain = subprocess.run(  # noqa: S603
            [
                "/usr/bin/security",
                "find-generic-password",
                "-s",
                "garmin",
                "-a",
                email,
                "-w",
            ],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return None
    if keychain.returncode != 0:
        raise GarminCliError(
            f"No Keychain password for account {email} (service 'garmin').",
            f"Add it with 'security add-generic-password -s garmin -a {email} -w'.",
        )
    return keychain.stdout.rstrip("\n")


def ask_password(email: str) -> str:
    try:
        with warnings.catch_warnings():
            # Without a terminal getpass warns, then reads stdin with echo.
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass(f"Garmin password for {email}: ")
    except (EOFError, getpass.GetPassWarning):
        password = ""
    if not password:
        raise GarminCliError(
            "No password entered.",
            "Run 'garmin auth login' in a terminal and type the password, or set "
            "GARMIN_PASSWORD.",
        )
    return password


def login(_args: argparse.Namespace, _connect: Connect) -> dict[str, str]:
    email = os.environ.get("GARMIN_EMAIL")
    if not email:
        raise GarminCliError(
            "GARMIN_EMAIL is not set.",
            "Run 'export GARMIN_EMAIL=you@example.com' with your Garmin account email.",
        )
    path = tokenstore()
    password = keychain_password(email)
    if holds_token_json(path):
        raise GarminCliError(
            "GARMINTOKENS holds the token JSON itself, so 'garmin auth login' has no "
            "folder to save the new login to.",
            "Set GARMINTOKENS to a token folder path, or unset it, and run "
            "'garmin auth login' again.",
        )
    if password is not None:
        rejected_fix = (
            "Check the Keychain password for service 'garmin' and run "
            "'garmin auth login' again."
        )
    elif password := os.environ.get("GARMIN_PASSWORD"):
        rejected_fix = "Check GARMIN_PASSWORD and run 'garmin auth login' again."
    else:
        password = ask_password(email)
        rejected_fix = "Run 'garmin auth login' again and retype the password."
    client = Garmin(email, password, prompt_mfa=ask_mfa_code)
    try:
        # Garmin.login resumes any session saved in its token store and skips
        # the credential login without checking whose session it is. An empty
        # store makes it log in as GARMIN_EMAIL; a failed login leaves the
        # saved session alone.
        with tempfile.TemporaryDirectory() as empty_store:
            client.login(empty_store)
    except GarminConnectAuthenticationError:
        raise GarminCliError(
            f"Garmin rejected the login for {email}.", rejected_fix
        ) from None
    except GarminConnectTooManyRequestsError:
        raise GarminCliError(
            "Garmin is rate-limiting logins from this machine.",
            "Wait about an hour, then run 'garmin auth login' again.",
        ) from None
    except GarminConnectConnectionError as error:
        # garminconnect wraps what prompt_mfa raises in a connection error, but
        # turns it into an auth error when its text contains "authentication",
        # "401", "unauthorized" or "login failed"; the MFA message avoids them.
        if isinstance(error.__cause__, GarminCliError):
            raise error.__cause__ from None
        raise
    try:
        client.client.dump(path)
    except OSError as error:
        raise GarminCliError(
            f"Logged in, but could not save the login to {tokenstore_name()} "
            f"({error.strerror}).",
            "Make sure you can write there, then run 'garmin auth login' again.",
        ) from None
    return {"tokenstore": tokenstore_name()}


def status(_args: argparse.Namespace, connect: Connect) -> dict[str, Any]:
    client = connect()
    return {
        "logged_in": True,
        "display_name": client.display_name,
        "full_name": client.full_name or None,
        "tokenstore": tokenstore_name(),
    }


def logout(args: argparse.Namespace, _connect: Connect) -> dict[str, Any]:
    name = tokenstore_name()
    if holds_token_json(tokenstore()):
        raise GarminCliError(
            "GARMINTOKENS holds the token JSON itself, so 'garmin auth logout' has no "
            "saved login to delete.",
            "Unset GARMINTOKENS to stop using that login.",
        )
    try:
        # The same file garminconnect saves to, with its symlink checks.
        path = token_file_path(tokenstore())
    except ValueError:
        raise GarminCliError(
            f"garmin-cli does not use {name}: it is a symlink or in another user's "
            "home folder.",
            "Point GARMINTOKENS at a token folder of your own.",
        ) from None
    if not path.is_file():
        raise GarminCliError(
            f"No saved login in {name}.",
            "Check the path in GARMINTOKENS."
            if "GARMINTOKENS" in os.environ
            else "Set GARMINTOKENS if the login is saved elsewhere.",
        )
    if args.dry_run:
        note(f"Would delete the saved login in {name}.")
        return {"tokenstore": name, "would_delete": True}
    try:
        path.unlink()
    except OSError as error:
        raise GarminCliError(
            f"Could not delete the saved login in {name} ({error.strerror}).",
            "Make sure you can write there, then run 'garmin auth logout' again.",
        ) from None
    note(f"Deleted the saved login in {name}. The Keychain password stays.")
    return {"tokenstore": name, "deleted": True}


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    login_parser = commands.add_parser(
        "login",
        help="log in as GARMIN_EMAIL, save tokens",
        description="Logs in to Garmin Connect as GARMIN_EMAIL with the password "
        "stored in the macOS Keychain (service 'garmin'). On a machine without the "
        "Keychain it takes the password from GARMIN_PASSWORD, or asks for it when "
        "that is not set. Asks for an MFA code when the account has one, and saves "
        "the tokens to ~/.garminconnect or the GARMINTOKENS path.",
        epilog="example:\n  garmin auth login",
    )
    login_parser.set_defaults(run=login)
    status_parser = commands.add_parser(
        "status",
        help="check the saved login and show the account it belongs to",
        description="Logs in with the saved tokens in ~/.garminconnect or the "
        "GARMINTOKENS path and prints the account's display name and full name. "
        "Exits 0 when the saved login works and 1 when it is missing or expired.",
        epilog="example:\n  garmin auth status",
    )
    status_parser.set_defaults(run=status)
    logout_parser = commands.add_parser(
        "logout",
        help="delete the saved tokens, keep the Keychain password",
        description="Deletes the saved login (garmin_tokens.json) from "
        "~/.garminconnect or the GARMINTOKENS path without asking. Other files in "
        "the folder and the Keychain password stay. --dry-run shows what would be "
        "deleted.",
        epilog="example:\n  garmin auth logout --dry-run",
    )
    logout_parser.add_argument(
        "--dry-run", action="store_true", help="check the saved login, delete nothing"
    )
    logout_parser.set_defaults(run=logout)
