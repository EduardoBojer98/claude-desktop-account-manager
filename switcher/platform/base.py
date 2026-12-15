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
        """shortcut: relies on undocumented config.json keys; re-check after Desktop updates."""
        d = self.claude_data_dir()
        if d is None:
            return None
        try:
            c = json.loads((d / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        acct, org = c.get("lastKnownAccountUuid"), c.get("lastActiveOrgUuid")
        if not is_uuid(acct):
            return None
        return Identity(acct, org if is_uuid(org) else None)

    def identity_mtime(self) -> int | None:
        """When config.json was last written (ns). Evidence only: it shows Desktop rewrote the file."""
        d = self.claude_data_dir()
        try:
            return (d / "config.json").stat().st_mtime_ns if d else None
        except OSError:
            return None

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
