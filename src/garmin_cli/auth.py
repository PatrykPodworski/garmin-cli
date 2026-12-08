import argparse
import os
import subprocess
import tempfile
from typing import cast

from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

from garmin_cli.client import Connect, GarminClient
from garmin_cli.errors import GarminCliError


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


def login(_args: argparse.Namespace, _connect: Connect) -> dict[str, str]:
    email = os.environ.get("GARMIN_EMAIL")
    if not email:
        raise GarminCliError(
            "GARMIN_EMAIL is not set.",
            "Run 'export GARMIN_EMAIL=you@example.com' with your Garmin account email.",
        )
    path = tokenstore()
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
        raise GarminCliError(
            "'garmin auth login' reads the password from the macOS Keychain, which is "
            "not available here.",
            "Copy a token folder from a Mac that ran 'garmin auth login' and point "
            "GARMINTOKENS at it."
            if "GARMINTOKENS" in os.environ
            else f"Log in on a Mac and copy {tokenstore()} to this machine, or set "
            "GARMINTOKENS to a copied token folder.",
        ) from None
    if keychain.returncode != 0:
        raise GarminCliError(
            f"No Keychain password for account {email} (service 'garmin').",
            f"Add it with 'security add-generic-password -s garmin -a {email} -w'.",
        )
    if holds_token_json(path):
        raise GarminCliError(
            "GARMINTOKENS holds the token JSON itself, so 'garmin auth login' has no "
            "folder to save the new login to.",
            "Set GARMINTOKENS to a token folder path, or unset it, and run "
            "'garmin auth login' again.",
        )
    password = keychain.stdout.rstrip("\n")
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
            f"Garmin rejected the login for {email}.",
            "Check the Keychain password for service 'garmin' and run "
            "'garmin auth login' again.",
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


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    login_parser = commands.add_parser(
        "login",
        help="log in as GARMIN_EMAIL with the Keychain password, save tokens",
        description="Logs in to Garmin Connect as GARMIN_EMAIL with the password "
        "stored in the macOS Keychain (service 'garmin'), asks for an MFA code when "
        "the account has one, and saves the tokens to ~/.garminconnect or the "
        "GARMINTOKENS path.",
        epilog="example:\n  garmin auth login",
    )
    login_parser.set_defaults(run=login)
