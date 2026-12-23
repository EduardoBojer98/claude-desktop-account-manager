"""The one interface the core uses to reach the OS. Adapters subclass Platform.

Reading Claude Desktop's identity and sidebar folders is plain file parsing and lives here, shared. Where those
files are, whether Desktop runs, and startup integration are per OS.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from switcher.core.models import CliProfile, DesktopStatus, Identity, is_uuid

IMPLEMENTED, UNVERIFIED, NOT_IMPLEMENTED = "implemented", "unverified", "not implemented"


@dataclass(frozen=True)
class Capability:
    status: str   # IMPLEMENTED | UNVERIFIED | NOT_IMPLEMENTED
    note: str = ""


def recorded_identity(folder: Path) -> Identity | None:
    """The account Desktop recorded in a data folder. It keeps the UUID when the login ends and sets
    windowSizeWasSignedIn to false within about 2 s of showing its login page (seen on 19.39161).

    shortcut: relies on undocumented config.json keys; re-check after Desktop updates."""
    try:
        c = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        acct, org, signed_in = (c.get(k) for k in ("lastKnownAccountUuid", "lastActiveOrgUuid", "windowSizeWasSignedIn"))
    except (OSError, ValueError, AttributeError):
        return None
    if not is_uuid(acct):
        return None
    return Identity(acct, org if is_uuid(org) else None, signed_in if isinstance(signed_in, bool) else None)


class Platform:
    name = "unknown"

    def __init__(self, home: Path | None = None):
        self.home = home or Path.home()

    # where things are
    def claude_data_dir(self) -> Path | None:
        raise NotImplementedError

    def app_config_dir(self) -> Path:
        raise NotImplementedError

    def watch_paths(self) -> list[Path]:
        """Files/folders whose change should trigger a refresh (no polling)."""
        d = self.claude_data_dir()
        return [] if d is None else [d, d / "config.json", d / "claude-code-sessions"]

    # Claude Desktop
    def desktop_status(self) -> DesktopStatus:
        raise NotImplementedError

    def active_identity(self) -> Identity | None:
        """The account in use, or None when Desktop is signed out."""
        d = self.claude_data_dir()
        ident = recorded_identity(d) if d else None
        return None if ident is None or ident.signed_in is False else ident

    def known_accounts(self) -> dict[str, int]:
        """Account UUIDs that have a sidebar folder (ever signed in here) -> number of sidebar sessions."""
        d = self.claude_data_dir()
        out: dict[str, int] = {}
        root = d / "claude-code-sessions" if d else None
        if root is None or not root.is_dir():
            return out
        for acct in root.iterdir():
            if acct.is_dir() and is_uuid(acct.name):
                out[acct.name] = sum(1 for _ in acct.glob("*/local_*.json"))
        return out

    def cli_profile(self) -> CliProfile | None:
        """Only the non-secret profile keys; never the credentials file."""
        try:
            c = json.loads((self.home / ".claude.json").read_text(encoding="utf-8"))
            o = c.get("oauthAccount") or {}
        except (OSError, ValueError, AttributeError):
            return None
        if not is_uuid(o.get("accountUuid")):
            return None
        s = lambda k: o.get(k) if isinstance(o.get(k), str) and o.get(k) else None  # noqa: E731
        return CliProfile(o["accountUuid"], s("emailAddress"), s("organizationName"), s("billingType"))

    def runs_inside_desktop(self) -> bool:
        """True if this process descends from Claude Desktop (it would die when Desktop quits)."""
        return False

    def code_sessions(self) -> int:
        """Claude Code processes running inside Desktop: they stop when it closes."""
        return 0

    def terminal_sessions(self) -> int:
        """Claude Code processes outside Desktop that use the default login: in a terminal, VS Code…"""
        return 0

    def exchange(self, a: Path, b: Path) -> None:
        """Swap two folders in one step. Raises OSError, with nothing changed, if the file system can't."""
        raise NotImplementedError

    # Desktop lifecycle. Each acts on Claude Desktop's main process only, never on Claude Code CLI processes.
    def request_quit(self, pid: int) -> None:
        """Ask Desktop to quit like a normal close. Raises OSError if it can't be asked."""
        raise NotImplementedError

    def force_quit(self, pid: int) -> None:
        """Kill Desktop. Only ever called after the user confirmed it."""
        raise NotImplementedError

    def launch_desktop(self, command: list[str] | None = None) -> None:
        """Start Desktop detached. Raises OSError if it can't be started."""
        raise NotImplementedError

    # startup integration
    def autostart_enabled(self) -> bool:
        raise NotImplementedError

    def take_old_autostart(self) -> bool:
        """Removes a start-at-login entry left by a version before 0.2.0; True if it was on."""
        return False

    def set_autostart(self, enabled: bool, command: list[str]) -> None:
        raise NotImplementedError

    def autostart_method(self) -> str:
        """How start at login is done here, for the Settings page."""
        raise NotImplementedError

    def capabilities(self) -> dict[str, Capability]:
        raise NotImplementedError
