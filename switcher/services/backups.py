"""Verified backups of Claude Desktop's sidebar folder (claude-code-sessions), and restore from them.

Layout, one folder per backup, all private (0700 / 0600):
    <root>/<id>/sessions.tar.gz   the folder, as it was
    <root>/<id>/manifest.json     what is in it: every file's size and SHA-256, why and when it was made
The manifest is written last, after the archive was read back and checked against it. A folder without a
valid manifest is reported as incomplete, never as a usable backup.

Restore never runs a shell command. It needs Claude Desktop fully closed, makes a verified safety backup of
the current folder first, unpacks into a staging folder beside it, checks every file, then swaps folders
with renames. The replaced folder is kept (renamed), and each step is journaled so a restore that was cut
off is found on the next start. Nothing under ~/.claude is ever read or written here.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import secrets
import shutil
import tarfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from switcher import __version__

log = logging.getLogger(__name__)

STORE = "claude-code-sessions"
ARCHIVE = "sessions.tar.gz"
MANIFEST = "manifest.json"
JOURNAL = "restore-in-progress.json"
RESTORED = "last-restore"      # time in ms: deletions made before it are undone, sync must not repeat them
FORMAT = 1
ID_RE = re.compile(r"^\d{8}-\d{6}-[a-z-]+-[0-9a-f]{6}$")
# Made by version 0.1.0 before manifests existed: one archive, no checksum record.
LEGACY_RE = re.compile(r"^claude-code-sessions-backup-(\d{8})-(\d{6})\.tar\.gz$")
KINDS = {"before-sync": "Before session sync", "before-restore": "Safety copy before a restore",
         "manual": "Made by you"}


KEEP_DAYS, KEEP_NEWEST = 30, 5     # prune(): older automatic backups go, but never the newest usable ones


class BackupError(Exception):
    pass


@dataclass
class Backup:
    id: str
    path: Path
    status: str                 # "verified" | "checked" (older format) | "incomplete" | "corrupted"
    problem: str = ""
    kind: str = ""
    created: float = 0.0
    note: str = ""
    op_id: str | None = None
    file_count: int = 0
    content_bytes: int = 0      # size of the files it holds
    size_bytes: int = 0         # size on disk
    accounts: dict = field(default_factory=dict)   # account uuid -> number of sidebar entries

    legacy: bool = False

    @property
    def usable(self) -> bool:
        return self.status in ("verified", "checked")


@dataclass
class RestoreResult:
    ok: bool
    message: str
    safety_backup: str | None = None
    previous_folder: str | None = None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_private(path: Path, data: bytes) -> None:
    """Atomic: written to a temp file created 0600, flushed, then renamed into place."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def scan(store: Path) -> tuple[dict[str, dict], list[str]]:
    """{relative path: {size, sha256}} for every file, and the folders, under store. Refuses links and
    special files: the sidebar folder holds only plain JSON files, anything else means something is off."""
    files, dirs = {}, []
    for root, dnames, fnames in os.walk(store):
        rel_root = Path(root).relative_to(store)
        for d in sorted(dnames):
            p = Path(root) / d
            if p.is_symlink():
                raise BackupError(f"{p} is a link; refusing to back up a folder with links")
            dirs.append((rel_root / d).as_posix())
        for n in sorted(fnames):
            p = Path(root) / n
            if p.is_symlink() or not p.is_file():
                raise BackupError(f"{p} is not a regular file")
            data = p.read_bytes()
            files[(rel_root / n).as_posix()] = {"size": len(data), "sha256": _sha(data), "mtime": p.stat().st_mtime}
    return files, dirs


def accounts_in(files: dict) -> dict[str, int]:
    out: dict[str, int] = {}
    for rel in files:
        parts = rel.split("/")
        if len(parts) == 3 and parts[2].startswith("local_") and parts[2].endswith(".json"):
            out[parts[0]] = out.get(parts[0], 0) + 1
    return out


def check_tree(store: Path, manifest: dict) -> str:
    """'' if the folder holds exactly the files in the manifest, byte for byte; else what differs."""
    try:
        files, _ = scan(store)
    except (OSError, BackupError) as e:
        return str(e)
    want = manifest["files"]
    missing, extra = set(want) - set(files), set(files) - set(want)
    if missing or extra:
        return f"{len(missing)} file(s) missing, {len(extra)} unexpected"
    bad = [r for r in want if files[r]["sha256"] != want[r]["sha256"]]
    return f"{len(bad)} file(s) differ" if bad else ""


class BackupStore:
    def __init__(self, root: Path, clock: Callable[[], float] = time.time):
        self.root = root
        self.clock = clock
        self._cache: dict[tuple, Backup] = {}

    # ------------------------------------------------------------------ create
    def _prepare_root(self):
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)

    def create(self, store: Path, kind: str, note: str = "", op_id: str | None = None) -> Backup:
        """Archive store, read the archive back, check it, then write the manifest. Raises BackupError."""
        if kind not in KINDS:
            raise ValueError(kind)
        if not store.is_dir():
            raise BackupError(f"{store} does not exist")
        try:
            self._prepare_root()
            files, dirs = scan(store)
            now = self.clock()
            bid = f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}-{kind}-{secrets.token_hex(3)}"
            folder = self.root / bid
            folder.mkdir(mode=0o700)          # fails if it exists: never overwrites a backup
        except OSError as e:
            raise BackupError(f"could not prepare the backup: {e}") from None
        try:
            archive = folder / ARCHIVE
            with tarfile.open(archive, "x:gz") as tar:
                for d in dirs:
                    ti = tarfile.TarInfo(f"{STORE}/{d}")
                    ti.type, ti.mode, ti.mtime = tarfile.DIRTYPE, 0o700, int(now)
                    tar.addfile(ti)
                for rel, meta in files.items():
                    data = (store / rel).read_bytes()
                    if _sha(data) != meta["sha256"]:
                        raise BackupError(f"{rel} changed while it was being backed up (is Claude Desktop open?)")
                    ti = tarfile.TarInfo(f"{STORE}/{rel}")
                    ti.size, ti.mode, ti.mtime = len(data), 0o600, meta["mtime"]
                    tar.addfile(ti, io.BytesIO(data))
            os.chmod(archive, 0o600)
            manifest = {"format": FORMAT, "id": bid, "kind": kind, "note": note, "op_id": op_id,
                        "created": now, "app_version": __version__, "source": str(store),
                        "dirs": dirs, "files": {r: {"size": m["size"], "sha256": m["sha256"]} for r, m in files.items()},
                        "file_count": len(files), "content_bytes": sum(m["size"] for m in files.values())}
            problem = self._check_archive(archive, manifest)
            if problem:
                raise BackupError(f"the backup did not read back correctly: {problem}")
            _write_private(folder / MANIFEST, json.dumps(manifest, indent=1).encode())
        except (OSError, tarfile.TarError, BackupError) as e:
            shutil.rmtree(folder, ignore_errors=True)   # our own half-written folder, never anything else
            raise BackupError(str(e) if isinstance(e, BackupError) else f"could not write the backup: {e}") from None
        b = self.get(bid)
        if not b.usable:
            raise BackupError(f"the backup could not be verified: {b.problem}")
        return b

    # ------------------------------------------------------------------ read / verify
    @staticmethod
    def _members_ok(m: tarfile.TarInfo) -> bool:
        name = m.name
        return (name == STORE or name.startswith(STORE + "/")) and ".." not in name.split("/") \
            and not name.startswith("/") and (m.isfile() or m.isdir())

    def _read_archive(self, archive: Path) -> dict[str, dict]:
        """{relative path: {size, sha256}} of every file, reading the whole archive (gzip checks its CRC)."""
        seen = {}
        with tarfile.open(archive, "r:gz") as tar:
            for m in tar:
                if not self._members_ok(m):
                    raise BackupError(f"unexpected entry {m.name!r}")
                if m.isfile():
                    data = tar.extractfile(m).read()
                    seen[m.name[len(STORE) + 1:]] = {"size": len(data), "sha256": _sha(data)}
        return seen

    def _check_archive(self, archive: Path, manifest: dict) -> str:
        """'' if the archive holds exactly the manifest's files with the same bytes."""
        try:
            seen = {k: v["sha256"] for k, v in self._read_archive(archive).items()}
        except (OSError, tarfile.TarError, EOFError, BackupError) as e:
            return f"archive unreadable ({e})"
        want = manifest.get("files")
        if not isinstance(want, dict):
            return "manifest has no file list"
        if set(seen) != set(want):
            return f"archive holds {len(seen)} files, manifest lists {len(want)}"
        bad = [r for r in want if seen[r] != want[r].get("sha256")]
        return f"{len(bad)} file(s) do not match their checksum" if bad else ""

    def _load_manifest(self, folder: Path) -> dict:
        m = json.loads((folder / MANIFEST).read_text())
        if not isinstance(m, dict) or m.get("format") != FORMAT or m.get("id") != folder.name:
            raise ValueError("manifest does not belong to this backup")
        return m

    def _legacy(self, bid: str) -> Backup:
        archive = self.root / bid
        m = LEGACY_RE.match(bid)
        created = time.mktime(time.strptime(m[1] + m[2], "%Y%m%d%H%M%S"))
        size = archive.stat().st_size
        key = (bid, archive.stat().st_mtime, size)
        if key in self._cache:
            return self._cache[key]
        try:
            files = self._read_archive(archive)
            b = Backup(bid, archive, "checked", "Older format: the archive was read completely and is undamaged, "
                       "but it has no per-file checksum record.", "before-sync", created,
                       "Made before a session sync (version 0.1.0)", None, len(files),
                       sum(f["size"] for f in files.values()), size, accounts_in(files), legacy=True)
        except (OSError, tarfile.TarError, EOFError, BackupError) as e:
            b = Backup(bid, archive, "corrupted", f"archive unreadable ({e})", "before-sync", created,
                       size_bytes=size, legacy=True)
        self._cache[key] = b
        return b

    def _manifest_of(self, b: Backup) -> dict:
        if b.legacy:   # its own contents are the reference: what restore unpacks must match them
            return {"files": self._read_archive(b.path)}
        return self._load_manifest(b.path)

    def get(self, bid: str) -> Backup:
        if LEGACY_RE.match(bid or "") and (self.root / bid).is_file():
            return self._legacy(bid)
        folder = self._folder(bid)
        archive = folder / ARCHIVE
        size = sum(p.stat().st_size for p in folder.iterdir() if p.is_file()) if folder.is_dir() else 0
        try:
            manifest = self._load_manifest(folder)
        except (OSError, ValueError) as e:
            return Backup(bid, folder, "incomplete", f"no valid record of its contents ({e.__class__.__name__}); "
                          "it was probably cut off while being made", size_bytes=size)
        key = (bid, archive.stat().st_mtime if archive.exists() else None, size)
        if key in self._cache:
            return self._cache[key]
        problem = self._check_archive(archive, manifest) if archive.exists() else "archive file is missing"
        b = Backup(bid, folder, "corrupted" if problem else "verified", problem, manifest.get("kind", ""),
                   manifest.get("created", 0.0), manifest.get("note", ""), manifest.get("op_id"),
                   manifest.get("file_count", 0), manifest.get("content_bytes", 0), size,
                   accounts_in(manifest.get("files", {})))
        self._cache[key] = b
        return b

    def list(self) -> list[Backup]:
        """Newest first."""
        if not self.root.is_dir():
            return []
        out = [self.get(p.name) for p in self.root.iterdir()
               if (p.is_dir() and ID_RE.match(p.name)) or (p.is_file() and LEGACY_RE.match(p.name))]
        return sorted(out, key=lambda b: (b.created or 0, b.id), reverse=True)

    def recommended(self) -> Backup | None:
        """The newest verified backup taken before a sync: the state before the app last changed the sidebar."""
        return next((b for b in self.list() if b.usable and b.kind == "before-sync"), None)

    def _folder(self, bid: str) -> Path:
        if not ID_RE.match(bid or ""):
            raise BackupError(f"not a backup id: {bid!r}")
        return self.root / bid

    # ------------------------------------------------------------------ delete
    def delete(self, bid: str) -> None:
        """One backup, by id. Only ever a direct child of the backup folder."""
        if LEGACY_RE.match(bid or ""):
            f = self.root / bid
            if f.is_symlink() or not f.is_file():
                raise BackupError("backup not found")
            f.unlink()
            self._cache = {k: v for k, v in self._cache.items() if k[0] != bid}
            return
        folder = self._folder(bid)
        if folder.parent.resolve() != self.root.resolve() or folder.is_symlink() or not folder.is_dir():
            raise BackupError("backup not found")
        shutil.rmtree(folder)
        self._cache = {k: v for k, v in self._cache.items() if k[0] != bid}

    def prune(self) -> list[str]:
        """Delete the automatic backups older than KEEP_DAYS. Kept: the KEEP_NEWEST newest usable ones, those you made
        yourself, those without a known date, and all of them while a cut-off restore may still need one."""
        if (self.root / JOURNAL).exists():      # even a damaged note
            return []
        items = self.list()
        keep = {b.id for b in [b for b in items if b.usable and b.kind != "manual"][:KEEP_NEWEST]}
        gone = []
        for b in items:
            if (b.id in keep or b.kind not in ("before-sync", "before-restore") or not b.created
                    or self.clock() - b.created < KEEP_DAYS * 86400):
                continue
            try:
                self.delete(b.id)
                gone.append(b.id)
            except (OSError, BackupError) as e:
                log.warning("could not delete old backup %s: %s", b.id, e)
        if gone:
            log.info("deleted %d backups older than %d days: %s", len(gone), KEEP_DAYS, ", ".join(gone))
        return gone

    # ------------------------------------------------------------------ restore
    def interrupted_restore(self) -> dict | None:
        try:
            j = json.loads((self.root / JOURNAL).read_text())
            return j if isinstance(j, dict) else None
        except (OSError, ValueError):
            return None

    def restored_at(self) -> int:
        """When a backup was last restored, in ms; 0 if never."""
        try:
            return int((self.root / RESTORED).read_text())
        except (OSError, ValueError):
            return 0

    def _journal(self, **state) -> None:
        self._prepare_root()
        _write_private(self.root / JOURNAL, json.dumps({**state, "at": self.clock()}).encode())

    def restore(self, bid: str, store: Path, desktop_running: Callable[[], bool | None]) -> RestoreResult:
        """Put the sidebar folder back as it was in backup bid. Explicit user action only."""
        if self.interrupted_restore():
            return RestoreResult(False, "An earlier restore was interrupted. Finish that recovery first.")
        if desktop_running() is not False:
            return RestoreResult(False, "Claude Desktop must be completely closed (or its state could not be "
                                        "determined). Quit it and try again.")
        b = self.get(bid)
        if not b.usable:
            return RestoreResult(False, f"This backup can't be used: {b.problem or b.status}.")
        try:
            manifest = self._manifest_of(b)
        except (OSError, ValueError, tarfile.TarError, BackupError) as e:
            return RestoreResult(False, f"This backup can't be read: {e}")

        safety = None
        if store.exists():
            try:
                safety = self.create(store, "before-restore", note=f"Sidebar before restoring {bid}")
            except BackupError as e:
                return RestoreResult(False, f"Nothing was changed: the safety backup failed ({e}).")
        rid = secrets.token_hex(3)
        staging = store.parent / f".{STORE}.restoring-{rid}"
        previous = store.parent / f"{STORE}.before-restore-{rid}"
        self._journal(step="staging", backup=bid, safety=safety and safety.id, store=str(store),
                      staging=str(staging), previous=str(previous))
        try:
            staging.mkdir(mode=0o700)
            with tarfile.open(b.path if b.legacy else b.path / ARCHIVE, "r:gz") as tar:
                members = [m for m in tar.getmembers()]
                if not all(self._members_ok(m) for m in members):
                    raise BackupError("the archive holds unexpected entries")
                tar.extractall(staging, members=members, filter="data")
            problem = check_tree(staging / STORE, manifest)
            if problem:
                raise BackupError(f"unpacked files did not match the backup: {problem}")
        except (OSError, tarfile.TarError, BackupError) as e:
            shutil.rmtree(staging, ignore_errors=True)    # our staging folder only; the sidebar is untouched
            (self.root / JOURNAL).unlink(missing_ok=True)
            return RestoreResult(False, f"Nothing was changed: {e}", safety and safety.id)

        self._journal(step="swapping", backup=bid, safety=safety and safety.id, store=str(store),
                      staging=str(staging), previous=str(previous))
        moved = False
        try:
            _write_private(self.root / RESTORED, str(int(self.clock() * 1000)).encode())   # first: a cut-off swap counts
            if store.exists():
                os.rename(store, previous)
                moved = True
            os.rename(staging / STORE, store)
            staging.rmdir()
        except OSError as e:
            return RestoreResult(False, f"The restore stopped while swapping folders ({e}). Your previous sidebar "
                                        f"is in {previous if moved else store}. Open Backups to finish the recovery.",
                                 safety and safety.id, str(previous) if moved else None)
        problem = check_tree(store, manifest)
        if problem:
            return RestoreResult(False, f"The restored folder does not match the backup ({problem}). Your previous "
                                        f"sidebar is kept in {previous}.", safety and safety.id, str(previous))
        (self.root / JOURNAL).unlink(missing_ok=True)
        return RestoreResult(True, f"Restored the sidebar from {bid}.", safety and safety.id,
                             str(previous) if moved else None)

    def finish_interrupted(self, desktop_running: Callable[[], bool | None]) -> str:
        """After a restore was cut off: put a complete sidebar folder back in place. Returns what was done.
        Explicit user action only, and only while Desktop is closed: it renames folders Desktop reads."""
        j = self.interrupted_restore()
        if not j:
            return "Nothing to recover."
        if desktop_running() is not False:
            return ("Nothing changed: Claude Desktop must be completely closed (or its state could not be "
                    "determined). Quit it and try again.")
        try:
            store, staging, previous = Path(j["store"]), Path(j["staging"]), Path(j["previous"])
        except (KeyError, TypeError):
            return "The recovery note is damaged. Nothing changed; see docs/BACKUPS.md to recover by hand."
        if not (staging.parent == previous.parent == store.parent and ".restoring-" in staging.name
                and ".before-restore-" in previous.name):
            return "The recovery note doesn't match this app's folders. Nothing changed; see docs/BACKUPS.md."
        if store.exists():
            done = "The sidebar folder is in place."
        elif previous.exists():
            os.rename(previous, store)            # back to what you had before the restore started
            done = "Put your previous sidebar folder back."
        else:
            return (f"Neither {store} nor {previous} exists. Restore the safety backup {j.get('safety')} "
                    "from the list.")
        shutil.rmtree(staging, ignore_errors=True)
        (self.root / JOURNAL).unlink(missing_ok=True)
        return done
