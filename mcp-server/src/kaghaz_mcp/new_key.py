"""``kaghaz-mcp new-key``: sign in, make a key, and print the settings for Claude Desktop."""

import json
import shutil
import sys
from getpass import getpass
from pathlib import Path

import httpx

_API = "http://127.0.0.1:8000"
_TIMEOUT = 30.0


def run() -> None:
    """Ask for the login and whether notices may be read. The password is not stored."""
    _say("Make a key so that another program can look things up in Kaghaz.")
    email = input("Your Kaghaz email: ").strip()
    password = getpass("Your Kaghaz password (not shown while you type): ")
    _say(
        "The program may always search the law. It can also read your notices, with names and "
        "numbers hidden. The hiding is not perfect, and Claude sends what it reads to Anthropic."
    )
    notices = input("Let it read your notices? [y/N] ").strip().lower() in {"y", "yes"}
    try:
        with httpx.Client(base_url=f"{_API}/api/v1", timeout=_TIMEOUT) as http:
            key = make_key(http, email, password, reads_notices=notices)
    except httpx.TransportError:
        raise SystemExit("Kaghaz is not running. Start it, then try again.") from None
    _say("\nAdd this to the settings file of Claude Desktop. The key is shown only this once:\n")
    _say(json.dumps(desktop_settings(key), indent=2))


def make_key(http: httpx.Client, email: str, password: str, *, reads_notices: bool) -> str:
    """Sign in and create a key that works for a year.

    Raises:
        SystemExit: The login is wrong, or the account is not an admin.
    """
    login = http.post("/auth/login", json={"email": email, "password": password})
    if not login.is_success:
        raise SystemExit("Kaghaz does not accept this email and password.")
    made = http.post(
        "/api-keys",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        json={"name": "Claude Desktop", "reads_notices": reads_notices},
    )
    if made.status_code == httpx.codes.FORBIDDEN:
        raise SystemExit("Only an admin of your firm can make a key.")
    if not made.is_success:
        raise SystemExit("Kaghaz could not make a key.")
    return str(made.json()["key"])


def desktop_settings(key: str) -> dict[str, object]:
    """The entry for ``claude_desktop_config.json``, with the full path of this program."""
    command = shutil.which(sys.argv[0]) or shutil.which("kaghaz-mcp") or "kaghaz-mcp"
    entry = {"command": str(Path(command).resolve()), "env": {"KAGHAZ_MCP_API_KEY": key}}
    return {"mcpServers": {"kaghaz": entry}}


def _say(text: str) -> None:
    sys.stdout.write(f"{text}\n")
