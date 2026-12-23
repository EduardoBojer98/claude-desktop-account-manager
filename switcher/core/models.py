"""Plain data shared by every service. No Qt, no OS calls."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_uuid(value) -> bool:
    return isinstance(value, str) and bool(UUID_RE.match(value))


@dataclass(frozen=True)
class Identity:
    """Who Claude Desktop says is signed in. UUIDs only: Desktop exposes no email or plan."""
    account_uuid: str
    org_uuid: str | None = None
    signed_in: bool | None = None   # Desktop's own record; None = not recorded


@dataclass(frozen=True)
class DesktopStatus:
    running: bool | None  # None = cannot tell on this platform
    pid: int | None = None
    detail: str = ""


@dataclass(frozen=True)
class CliProfile:
    """Non-secret profile of the Claude Code CLI login (~/.claude.json oauthAccount). May be another account."""
    account_uuid: str
    email: str | None = None
    org_name: str | None = None
    billing_type: str | None = None


@dataclass
class Account:
    id: str
    nickname: str
    account_uuid: str | None = None   # Desktop account UUID; None = never seen signed in
    org_uuid: str | None = None
    email: str | None = None          # a label; never proof of identity
    email_source: str | None = None   # "user" | "cli"
    org_name: str | None = None
    plan: str | None = None
    is_default: bool = False
    added_at: str = field(default_factory=now_iso)
    verified_at: str | None = None    # last time Desktop reported this UUID as signed in
    last_used_at: str | None = None
    # custom profile: never used to identify the account
    description: str = ""
    color: str = ""                   # "" = automatic (from the palette, by position)
    icon: str = ""                    # "" = initials

    @property
    def verified(self) -> bool:
        return self.account_uuid is not None and self.verified_at is not None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Account":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        a = cls(**known)
        for k in ("description", "color", "icon"):   # registry v1 files, or hand-edited values
            if not isinstance(getattr(a, k), str):
                setattr(a, k, "")
        return a


@dataclass(frozen=True)
class AccountView:
    """One row of the tray menu."""
    key: str                      # registry id, or "uuid:<uuid>" for an unregistered account
    label: str
    account_uuid: str | None
    state: str                    # "active" | "available" | "unverified" | "unregistered"
    session_count: int = 0
    account: Account | None = None

    @property
    def short_uuid(self) -> str:
        return self.account_uuid[:8] if self.account_uuid else "—"


@dataclass(frozen=True)
class Snapshot:
    desktop: DesktopStatus
    active: Identity | None
    active_view: AccountView | None
    views: tuple[AccountView, ...]
    problems: tuple[str, ...] = ()

    def key(self):
        """What the menu shows; equal keys mean no rebuild is needed."""
        return (self.desktop.running, self.active,
                tuple((v.key, v.label, v.state, v.session_count) for v in self.views), self.problems)


@dataclass(frozen=True)
class SyncResult:
    status: str                # "preview" | "done" | "skipped" | "failed"
    reason: str = ""
    error_code: str | None = None
    would_copy: int = 0
    would_change: int = 0      # archive changes and deletions
    copied: int = 0
    archived: int = 0          # entries archived or unarchived, as in the other account
    removed: int = 0           # sessions deleted in one account, removed from all lists
    skipped: int = 0           # entries that could not be synced (each one is logged)
    backup: str | None = None   # backup id (Backups page)

    def summary(self) -> str:
        if self.status == "done":
            s = f"Synced {self.copied} session{'s' if self.copied != 1 else ''}"
            if self.archived:
                s += f", {self.archived} archive change{'s' if self.archived != 1 else ''}"
            if self.removed:
                s += f", {self.removed} deleted"
            return s + (f", {self.skipped} could not be synced" if self.skipped else "")
        if self.status == "preview":
            n = self.would_copy + self.would_change
            return f"{n} session{'s' if n != 1 else ''} to sync"
        return f"Sync {self.status}: {self.reason}"
