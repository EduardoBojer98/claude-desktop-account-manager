"""Show the other account's Code-tab sessions in the sidebar of the account you switched to. Built in, no tools.

Transcripts and memory live in ~/.claude and are shared by every login on this machine; nothing here reads or
writes them. Only the sidebar list is kept per account: <Desktop data>/claude-code-sessions/<account>/<org>/
local_*.json, each pointing at a shared transcript. After a verified backup (services.backups), sync:
- adds the entries the active account/org is missing;
- gives its entries the newest archived/unarchived state any account set (archiveSetAtMs);
- removes a session deleted in one account from every list, unless it was used, or a backup restored, after that.
  Desktop records a deletion as a file deleted_<session id> holding the time in ms.

shortcut: relies on Claude Desktop's undocumented file layout; a Desktop update can break it.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
from pathlib import Path
from typing import Callable

from switcher.core.models import Identity, SyncResult
from switcher.platform.base import recorded_identity
from switcher.services.backups import STORE, BackupError, BackupStore

log = logging.getLogger(__name__)

# Connector ids and environment ids belong to the account that made the session.
ACCOUNT_BOUND = ("remoteMcpServersConfig", "startedFromEnvironmentId")
USED = ("createdAt", "lastActivityAt", "lastTurnEdgeAt", "workedElsewhereAt")
ARCHIVE_INDEX = "archived-sessions.idx"     # Desktop's cache of archived ids; it loads without it and writes a new one


def _cli_id(f: Path) -> str | None:
    try:
        d = json.loads(f.read_text())
        return d.get("cliSessionId") if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _ms(d: dict, key: str) -> float:
    v = d.get(key)
    return v if isinstance(v, (int, float)) else 0


def _entries(store: Path) -> dict[str, dict[Path, dict]]:
    """Every readable entry: {file name: {file: content}}, one file per account list that has the session."""
    out: dict[str, dict[Path, dict]] = {}
    for f in store.glob("*/*/local_*.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            out.setdefault(f.name, {})[f] = d
    return out


def _marks(store: Path, after: int) -> dict[str, int]:
    """Desktop's deletion markers of all accounts made after this time: {id: newest time in ms}. An unreadable one
    deletes nothing."""
    out: dict[str, int] = {}
    for f in store.glob("*/*/deleted_*"):
        try:
            out[f.name[8:]] = max(int(f.read_text()), out.get(f.name[8:], 0))
        except (OSError, ValueError):
            continue
    return {i: at for i, at in out.items() if at > after}


def deleted(store: Path, marks: dict[str, int]) -> dict[str, dict[Path, dict]]:
    """The entries of sessions deleted in some account and not used in any account since."""
    return {name: copies for name, copies in _entries(store).items()
            if marks.get(name[6:-5], 0) > max(_ms(d, k) for d in copies.values() for k in USED)}


def remove(copies: dict[Path, dict], marks: dict[str, int]) -> None:
    """Delete one session from every list, each with Desktop's own marker so that it doesn't recover the session."""
    for f, d in copies.items():
        for i in {f.name[6:-5], d.get("cliSessionId")} & marks.keys():
            mark = f.with_name(f"deleted_{i}")
            if not mark.exists():
                _write(mark, str(marks[i]))
        (f.parent / ARCHIVE_INDEX).unlink(missing_ok=True)
        f.unlink()


def archive_changes(store: Path, to_dir: Path) -> list[tuple[Path, dict]]:
    """(file, new content) for the entries of to_dir that another account archived or unarchived later."""
    out = []
    for name, copies in _entries(store).items():
        mine = copies.get(to_dir / name)
        if mine is None:
            continue
        last = max(copies.values(), key=lambda d: _ms(d, "archiveSetAtMs"))
        if (_ms(last, "archiveSetAtMs") > _ms(mine, "archiveSetAtMs")
                and bool(last.get("isArchived")) != bool(mine.get("isArchived"))):
            new = {**mine, "isArchived": bool(last.get("isArchived")), "archiveSetAtMs": last["archiveSetAtMs"]}
            new.pop("archivedInTerminalAtMs", None)     # as Desktop does when it sets the state
            out.append((to_dir / name, new))
    return out


def plan(store: Path, to_dir: Path, gone: dict) -> list[tuple[Path, Path]]:
    """(source, destination) for every session missing from to_dir. Newest copy wins; entries already listed
    there (same file name, or same transcript id) are left alone, deleted sessions (gone) are left out."""
    mine = list(to_dir.glob("local_*.json"))
    have = {p.name for p in mine}
    have_cli = {c for c in map(_cli_id, mine) if c}
    found: dict[str, Path] = {}
    for f in store.glob("*/*/local_*.json"):
        if f.parent == to_dir or f.name in have or f.name in gone:
            continue
        if f.name not in found or f.stat().st_mtime > found[f.name].stat().st_mtime:
            found[f.name] = f
    return [(f, to_dir / name) for name, f in sorted(found.items())
            if not (cid := _cli_id(f)) or cid not in have_cli]


def _write(dst: Path, text: str, replace: bool = False) -> None:
    """Write dst atomically (0600 from creation), over an existing file only if asked: hard-link then unlink."""
    tmp = dst.with_name(f".{dst.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if replace:
            os.replace(tmp, dst)
        else:
            os.link(tmp, dst)      # FileExistsError if dst appeared: an existing entry is never replaced
    finally:
        tmp.unlink(missing_ok=True)


def copy(src: Path, dst: Path) -> None:
    """Add src to another account's list, without what belongs to the first account."""
    d = json.loads(src.read_text())
    if not isinstance(d, dict):
        raise ValueError("not a session entry")
    for k in ACCOUNT_BOUND:
        d.pop(k, None)
    _write(dst, json.dumps(d))


class SessionSync:
    def __init__(self, backups: BackupStore, desktop_running: Callable[[], bool | None]):
        self.backups = backups
        self.desktop_running = desktop_running   # None = unknown: treated as running

    def sync(self, data_dir: Path | None, dry_run: bool, op_id: str | None = None, note: str = "",
             into: Identity | None = None) -> SyncResult:
        """into: the account whose list is updated; default, the one Desktop is on. Never reports "done" unless the copy ran. No verified backup, no copy."""
        if data_dir is None:
            return SyncResult("skipped", reason="Claude Desktop's data folder is not known on this system")
        store = data_dir / STORE
        try:
            into = into or recorded_identity(data_dir)
            to_dir = store / into.account_uuid / into.org_uuid
        except (AttributeError, TypeError):
            return SyncResult("failed", reason="cannot tell which account is active", error_code="no_account")
        marks = _marks(store, after=self.backups.restored_at())
        gone = deleted(store, marks)
        todo = plan(store, to_dir, gone)
        changes = len(gone) + sum(f.name not in gone for f, _ in archive_changes(store, to_dir))
        if dry_run or not (todo or changes):
            return SyncResult("preview" if dry_run else "done", would_copy=len(todo), would_change=changes)
        if self.desktop_running() is not False:
            return SyncResult("failed", reason="Claude Desktop is running or its state is unknown (it rewrites these "
                                               "files while open)", error_code="desktop_running")
        try:
            backup = self.backups.create(store, "before-sync", note=note, op_id=op_id)
        except BackupError as e:
            return SyncResult("failed", reason=f"could not make a verified backup, nothing was changed ({e})",
                              error_code="backup_failed")
        try:
            to_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return SyncResult("failed", reason=f"cannot create {to_dir} ({e})", error_code="write_failed",
                              backup=backup.id)
        copied = archived = removed = skipped = 0
        for name, copies in gone.items():
            try:
                remove(copies, marks)
                removed += 1
            except OSError as e:
                skipped += 1
                log.warning("sync: could not remove %s: %s", name, e.__class__.__name__)
        for src, dst in todo:
            try:
                copy(src, dst)
                copied += 1
            except (OSError, ValueError) as e:
                skipped += 1
                log.warning("sync: could not copy %s: %s", src.name, e.__class__.__name__)
        for f, d in archive_changes(store, to_dir):     # read again: the copies just added count too
            try:
                (to_dir / ARCHIVE_INDEX).unlink(missing_ok=True)
                _write(f, json.dumps(d), replace=True)
                archived += 1
            except OSError as e:
                skipped += 1
                log.warning("sync: could not update %s: %s", f.name, e.__class__.__name__)
        try:
            self.backups.prune()
        except OSError as e:
            log.warning("could not clean up old backups: %s", e)
        return SyncResult("done", copied=copied, archived=archived, removed=removed, skipped=skipped, backup=backup.id)
