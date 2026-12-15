"""Show the other account's Code-tab sessions in the sidebar of the account you switched to. Built in, no tools.

Transcripts and memory live in ~/.claude and are shared by every login on this machine; nothing here reads or
writes them. Only the sidebar list is kept per account: <Desktop data>/claude-code-sessions/<account>/<org>/
local_*.json, each pointing at a shared transcript. Sync adds the missing entries to the active account/org,
after a verified backup (services.backups). It never changes or deletes an existing entry.

shortcut: relies on Claude Desktop's undocumented file layout; a Desktop update can break it.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
from pathlib import Path
from typing import Callable

from switcher.core.models import SyncResult
from switcher.services.backups import STORE, BackupError, BackupStore

log = logging.getLogger(__name__)

# Connector ids and environment ids belong to the account that made the session.
ACCOUNT_BOUND = ("remoteMcpServersConfig", "startedFromEnvironmentId")


def _cli_id(f: Path) -> str | None:
    try:
        d = json.loads(f.read_text())
        return d.get("cliSessionId") if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def plan(store: Path, to_dir: Path) -> list[tuple[Path, Path]]:
    """(source, destination) for every session missing from to_dir. Newest copy wins; entries already listed
    there (same file name, or same transcript id) are left alone."""
    mine = list(to_dir.glob("local_*.json"))
    have = {p.name for p in mine}
    have_cli = {c for c in map(_cli_id, mine) if c}
    found: dict[str, Path] = {}
    for f in store.glob("*/*/local_*.json"):
        if f.parent == to_dir or f.name in have:
            continue
        if f.name not in found or f.stat().st_mtime > found[f.name].stat().st_mtime:
            found[f.name] = f
    return [(f, to_dir / name) for name, f in sorted(found.items())
            if not (cid := _cli_id(f)) or cid not in have_cli]


def copy(src: Path, dst: Path) -> None:
    """Write dst atomically (0600 from creation) and never over an existing file: hard-link then unlink."""
    d = json.loads(src.read_text())
    if not isinstance(d, dict):
        raise ValueError("not a session entry")
    for k in ACCOUNT_BOUND:
        d.pop(k, None)
    tmp = dst.with_name(f".{dst.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(d))
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, dst)          # FileExistsError if dst appeared: an existing entry is never replaced
    finally:
        tmp.unlink(missing_ok=True)


class SessionSync:
    def __init__(self, backups: BackupStore, desktop_running: Callable[[], bool | None]):
        self.backups = backups
        self.desktop_running = desktop_running   # None = unknown: treated as running

    def sync(self, data_dir: Path | None, dry_run: bool, op_id: str | None = None, note: str = "") -> SyncResult:
        """Never reports "done" unless the copy ran. No verified backup, no copy."""
        if data_dir is None:
            return SyncResult("skipped", reason="Claude Desktop's data folder is not known on this system")
        store = data_dir / STORE
        try:
            c = json.loads((data_dir / "config.json").read_text())
            to_dir = store / c["lastKnownAccountUuid"] / c["lastActiveOrgUuid"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            return SyncResult("failed", reason=f"cannot tell which account is active ({e})", error_code="no_account")
        todo = plan(store, to_dir)
        if dry_run or not todo:
            return SyncResult("preview" if dry_run else "done", would_copy=len(todo))
        if self.desktop_running() is not False:
            return SyncResult("failed", reason="Claude Desktop is running or its state is unknown (it rewrites these "
                                               "files while open)", error_code="desktop_running")
        try:
            backup = self.backups.create(store, "before-sync", note=note, op_id=op_id)
        except BackupError as e:
            return SyncResult("failed", reason=f"could not make a verified backup, nothing was copied ({e})",
                              error_code="backup_failed")
        try:
            to_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return SyncResult("failed", reason=f"cannot create {to_dir} ({e})", error_code="write_failed",
                              backup=backup.id)
        copied = skipped = 0
        for src, dst in todo:
            try:
                copy(src, dst)
                copied += 1
            except (OSError, ValueError) as e:
                skipped += 1
                log.warning("sync: could not copy %s: %s", src.name, e.__class__.__name__)
        return SyncResult("done", copied=copied, skipped=skipped, backup=backup.id)
