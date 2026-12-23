"""Backups, restore and session sync. Temp folders and synthetic entries only: never real Claude Desktop data."""
import json
import os
import tarfile
import unittest
from pathlib import Path
from unittest import mock

from switcher.services import backups as B
from switcher.services.backups import BackupError, BackupStore, check_tree
from switcher.services.session_sync import SessionSync

from .fakes import A as OTHER, B as ME, C as ORG2, ORG, tmpdir


def snapshot(folder: Path) -> dict:
    """Every file's bytes and mode, for byte-for-byte comparisons."""
    return {p.relative_to(folder).as_posix(): (p.read_bytes(), p.stat().st_mode & 0o777)
            for p in sorted(folder.rglob("*")) if p.is_file()}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = tmpdir(self)
        self.data = self.root / "Claude"
        self.store = self.data / "claude-code-sessions"
        self.data.mkdir()
        (self.data / "config.json").write_text(json.dumps({"lastKnownAccountUuid": ME, "lastActiveOrgUuid": ORG2}))
        self.running = False
        self.bs = BackupStore(self.root / "backups")
        self.s = SessionSync(self.bs, lambda: self.running)

    def entry(self, acct, org, name, mtime=None, **extra):
        d = self.store / acct / org
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"local_{name}.json"
        f.write_text(json.dumps({"title": name, "cliSessionId": f"cli-{name}", "remoteMcpServersConfig": {"x": 1},
                                 "startedFromEnvironmentId": "env", **extra}))
        os.chmod(f, 0o600)
        if mtime:
            os.utime(f, (mtime, mtime))
        return f


class Backups(Fixture):
    def test_backup_is_verified_private_and_described(self):
        self.entry(OTHER, ORG, "one")
        self.entry(ME, ORG2, "two")
        b = self.bs.create(self.store, "manual", note="test", op_id="op1")
        self.assertEqual((b.status, b.file_count, b.op_id, b.kind), ("verified", 2, "op1", "manual"))
        self.assertEqual(b.accounts, {OTHER: 1, ME: 1})
        self.assertEqual(b.path.stat().st_mode & 0o777, 0o700)
        for f in b.path.iterdir():
            self.assertEqual(f.stat().st_mode & 0o777, 0o600, f.name)
        self.assertEqual(self.bs.list()[0].id, b.id)

    def test_two_backups_in_the_same_second_never_collide(self):
        self.entry(OTHER, ORG, "one")
        self.bs.clock = lambda: 1_800_000_000.0
        a = self.bs.create(self.store, "manual")
        b = self.bs.create(self.store, "manual")
        self.assertNotEqual(a.id, b.id)
        self.assertTrue(a.usable and self.bs.get(a.id).usable)

    def test_failure_leaves_nothing_half_written(self):
        self.entry(OTHER, ORG, "one")
        with mock.patch.object(B.tarfile.TarFile, "addfile", side_effect=OSError("disk full")):
            with self.assertRaises(BackupError):
                self.bs.create(self.store, "manual")
        self.assertEqual(list((self.root / "backups").iterdir()), [])
        with self.assertRaises(BackupError):
            self.bs.create(self.root / "missing", "manual")

    def test_old_automatic_backups_are_pruned_but_never_the_last_usable_ones(self):
        self.entry(OTHER, ORG, "one")
        day, now = 86400, 1_800_000_000

        def at(days, kind="before-sync"):
            self.bs.clock = lambda: now - days * day
            b = self.bs.create(self.store, kind)
            self.bs.clock = lambda: now
            return b.id
        mine = at(90, "manual")
        old = [at(d) for d in (80, 70, 60, 50, 40, 31)] + [at(35, "before-restore")]
        self.assertEqual(sorted(self.bs.prune()), sorted(old[:2]), "the 5 newest stay, however old")
        recent = [at(d) for d in (29, 5, 4, 3, 2, 1)]
        damaged = self.bs.get(recent[0]).path
        (damaged / B.ARCHIVE).write_bytes(b"damaged")
        (self.root / "backups" / "20200101-000000-before-sync-abcdef").mkdir()     # incomplete: no date
        (self.root / "backups" / B.JOURNAL).write_text("{}")
        self.assertEqual(self.bs.prune(), [], "nothing while a restore is unfinished")
        (self.root / "backups" / B.JOURNAL).unlink()
        self.assertEqual(sorted(self.bs.prune()), sorted(old[2:]))
        self.assertEqual({b.id for b in self.bs.list()}, {mine, *recent, "20200101-000000-before-sync-abcdef"})

    def test_links_in_the_folder_are_refused(self):
        self.entry(OTHER, ORG, "one")
        os.symlink("/etc/passwd", self.store / OTHER / ORG / "local_link.json")
        with self.assertRaises(BackupError):
            self.bs.create(self.store, "manual")

    def test_incomplete_and_corrupted_backups_are_never_usable(self):
        self.entry(OTHER, ORG, "one")
        good = self.bs.create(self.store, "manual")
        (self.root / "backups" / "20261215-120000-manual-abcdef").mkdir()     # cut off before its manifest
        self.assertEqual(self.bs.get("20261215-120000-manual-abcdef").status, "incomplete")
        bad = self.bs.create(self.store, "manual")
        archive = bad.path / B.ARCHIVE
        with tarfile.open(archive, "w:gz") as tar:      # same names, different bytes
            data = b'{"title": "tampered"}'
            ti = tarfile.TarInfo(f"claude-code-sessions/{OTHER}/{ORG}/local_one.json")
            ti.size = len(data)
            import io
            tar.addfile(ti, io.BytesIO(data))
        self.assertEqual(self.bs.get(bad.id).status, "corrupted")
        archive.write_bytes(b"not gzip")
        self.assertEqual(self.bs.get(bad.id).status, "corrupted")
        self.assertEqual(self.bs.get(good.id).status, "verified")
        self.assertEqual([b.id for b in self.bs.list() if b.usable], [good.id])

    def test_delete_only_removes_that_backup(self):
        self.entry(OTHER, ORG, "one")
        a = self.bs.create(self.store, "manual")
        b = self.bs.create(self.store, "manual")
        self.bs.delete(a.id)
        self.assertEqual([x.id for x in self.bs.list()], [b.id])
        for evil in ("..", "../Claude", "/etc", "x"):
            with self.assertRaises(BackupError):
                self.bs.delete(evil)
        self.assertTrue(self.store.exists())

    def test_recommended_is_newest_verified_before_sync(self):
        self.entry(OTHER, ORG, "one")
        times = iter([1000.0, 2000.0, 3000.0])
        self.bs.clock = lambda: next(times)
        old = self.bs.create(self.store, "before-sync")
        new = self.bs.create(self.store, "before-sync")
        self.bs.create(self.store, "before-restore")
        self.assertEqual(self.bs.recommended().id, new.id)
        (new.path / B.ARCHIVE).write_bytes(b"broken")
        self.assertEqual(self.bs.recommended().id, old.id)


class Restore(Fixture):
    def setUp(self):
        super().setUp()
        self.entry(OTHER, ORG, "one", mtime=1000)
        self.entry(ME, ORG2, "two", mtime=2000)
        self.before = snapshot(self.store)
        self.backup = self.bs.create(self.store, "before-sync")
        self.entry(ME, ORG2, "added-later")          # what changed after the backup
        (self.store / OTHER / ORG / "local_one.json").write_text("{}")

    def test_restore_is_byte_for_byte_and_keeps_what_it_replaced(self):
        current = snapshot(self.store)
        r = self.bs.restore(self.backup.id, self.store, lambda: False)
        self.assertTrue(r.ok, r.message)
        self.assertEqual(snapshot(self.store), self.before, "files, bytes and modes as backed up")
        self.assertEqual(int((self.store / OTHER / ORG / "local_one.json").stat().st_mtime), 1000, "mtimes kept")
        self.assertEqual(snapshot(Path(r.previous_folder)), current, "the replaced folder is kept")
        safety = self.bs.get(r.safety_backup)
        self.assertEqual((safety.status, safety.kind), ("verified", "before-restore"))
        self.assertIsNone(self.bs.interrupted_restore())
        self.assertEqual([p.name for p in self.data.iterdir() if ".restoring-" in p.name], [], "no staging left")

    def test_refused_while_desktop_runs_or_unknown(self):
        current = snapshot(self.store)
        for state in (True, None):
            r = self.bs.restore(self.backup.id, self.store, lambda: state)
            self.assertFalse(r.ok)
            self.assertIn("completely closed", r.message)
        self.assertEqual(snapshot(self.store), current)

    def test_no_safety_backup_no_restore(self):
        current = snapshot(self.store)
        real_create = self.bs.create
        with mock.patch.object(self.bs, "create", side_effect=BackupError("disk full")):
            r = self.bs.restore(self.backup.id, self.store, lambda: False)
        self.assertFalse(r.ok)
        self.assertIn("safety backup failed", r.message)
        self.assertEqual(snapshot(self.store), current)
        self.assertTrue(real_create)

    def test_corrupted_backup_is_refused_untouched(self):
        current = snapshot(self.store)
        (self.backup.path / B.ARCHIVE).write_bytes(b"garbage")
        r = self.bs.restore(self.backup.id, self.store, lambda: False)
        self.assertFalse(r.ok)
        self.assertIn("can't be used", r.message)
        self.assertEqual(snapshot(self.store), current)

    def test_failed_unpack_changes_nothing(self):
        current = snapshot(self.store)
        with mock.patch.object(B.tarfile.TarFile, "extractall", side_effect=OSError("no space")):
            r = self.bs.restore(self.backup.id, self.store, lambda: False)
        self.assertFalse(r.ok)
        self.assertIn("Nothing was changed", r.message)
        self.assertEqual(snapshot(self.store), current)
        self.assertIsNone(self.bs.interrupted_restore())

    def test_restore_cut_off_mid_swap_is_found_and_recovered(self):
        current = snapshot(self.store)
        real_rename = os.rename
        calls = []

        def crash_on_second(a, b):
            calls.append((a, b))
            if len(calls) == 2:
                raise OSError("power cut")
            return real_rename(a, b)
        with mock.patch.object(B.os, "rename", side_effect=crash_on_second):
            r = self.bs.restore(self.backup.id, self.store, lambda: False)
        self.assertFalse(r.ok)
        self.assertFalse(self.store.exists(), "cut off between the two renames")
        self.assertEqual(self.bs.interrupted_restore()["step"], "swapping", "found on the next start")
        blocked = self.bs.restore(self.backup.id, self.store, lambda: False)
        self.assertIn("interrupted", blocked.message)
        for state in (True, None):
            self.assertIn("Nothing changed", self.bs.finish_interrupted(lambda: state))
            self.assertFalse(self.store.exists(), "never touched while Desktop runs or its state is unknown")
        self.assertEqual(self.bs.finish_interrupted(lambda: False), "Put your previous sidebar folder back.")
        self.assertEqual(snapshot(self.store), current)
        self.assertIsNone(self.bs.interrupted_restore())

    def test_archive_with_entries_outside_the_folder_is_refused(self):
        evil = self.bs.create(self.store, "manual")
        manifest = json.loads((evil.path / B.MANIFEST).read_text())
        (evil.path / B.ARCHIVE).unlink()
        with tarfile.open(evil.path / B.ARCHIVE, "w:gz") as tar:
            import io
            ti = tarfile.TarInfo("../escape.json")
            tar.addfile(ti, io.BytesIO(b""))
        self.assertEqual(self.bs.get(evil.id).status, "corrupted")
        self.assertTrue(manifest)
        r = self.bs.restore(evil.id, self.store, lambda: False)
        self.assertFalse(r.ok)
        self.assertFalse((self.data / "escape.json").exists())


class OlderFormat(Fixture):
    """Version 0.1.0 wrote one tar.gz per sync, with no manifest. They stay listed and restorable."""

    def legacy(self, stamp="20261215-154116"):
        self.bs._prepare_root()
        f = self.root / "backups" / f"claude-code-sessions-backup-{stamp}.tar.gz"
        with tarfile.open(f, "w:gz") as tar:            # exactly how 0.1.0 made them
            tar.add(self.store, arcname="claude-code-sessions")
        os.chmod(f, 0o600)
        return f

    def test_listed_checked_restorable_and_deletable(self):
        self.entry(OTHER, ORG, "one")
        before = snapshot(self.store)
        f = self.legacy()
        self.entry(ME, ORG2, "later")
        b = self.bs.list()[0]
        self.assertEqual((b.id, b.status, b.legacy, b.file_count, b.kind), (f.name, "checked", True, 1, "before-sync"))
        self.assertTrue(b.usable)
        self.assertIn("no per-file checksum", b.problem)
        r = self.bs.restore(b.id, self.store, lambda: False)
        self.assertTrue(r.ok, r.message)
        self.assertEqual(snapshot(self.store), before)
        self.bs.delete(b.id)
        self.assertFalse(f.exists())
        self.assertEqual([x.kind for x in self.bs.list()], ["before-restore"], "only the safety copy is left")

    def test_damaged_older_backup_is_corrupted(self):
        self.entry(OTHER, ORG, "one")
        f = self.legacy()
        data = bytearray(f.read_bytes())
        data[len(data) // 2] ^= 0xFF
        f.write_bytes(bytes(data))
        b = self.bs.get(f.name)
        self.assertEqual(b.status, "corrupted")
        self.assertFalse(self.bs.restore(b.id, self.store, lambda: False).ok)


class Sync(Fixture):
    def test_preview_then_copy_after_a_verified_backup(self):
        self.entry(OTHER, ORG, "one")
        self.entry(OTHER, ORG, "two")
        mine = self.entry(ME, ORG2, "two", note="mine")          # already listed: never overwritten
        before_mine = mine.read_bytes()
        before = snapshot(self.store)
        self.assertEqual(self.s.sync(self.data, dry_run=True).would_copy, 1)
        self.assertFalse((self.root / "backups").exists(), "a preview writes nothing")
        r = self.s.sync(self.data, dry_run=False, op_id="op9", note="Before syncing into Work")
        self.assertEqual((r.status, r.copied, r.skipped), ("done", 1, 0))
        copied = self.store / ME / ORG2 / "local_one.json"
        d = json.loads(copied.read_text())
        self.assertEqual(d["title"], "one")
        self.assertNotIn("remoteMcpServersConfig", d, "account-bound keys are dropped")
        self.assertNotIn("startedFromEnvironmentId", d)
        self.assertEqual(copied.stat().st_mode & 0o777, 0o600)
        self.assertEqual(mine.read_bytes(), before_mine)
        b = self.bs.get(r.backup)
        self.assertEqual((b.status, b.kind, b.op_id), ("verified", "before-sync", "op9"))
        for rel, (data, _) in before.items():
            self.assertEqual((self.store / rel).read_bytes(), data, "no existing file changed or deleted")
        self.assertEqual(self.s.sync(self.data, dry_run=True).would_copy, 0, "second run has nothing to do")
        self.assertEqual([p.name for p in (self.store / ME / ORG2).iterdir() if p.name.endswith(".tmp")], [])

    def test_backup_restores_the_state_before_sync(self):
        self.entry(OTHER, ORG, "one")
        before = snapshot(self.store)
        r = self.s.sync(self.data, dry_run=False)
        self.assertNotEqual(snapshot(self.store), before)
        self.assertTrue(self.bs.restore(r.backup, self.store, lambda: False).ok)
        self.assertEqual(snapshot(self.store), before)

    def test_newest_copy_wins_and_same_transcript_is_not_duplicated(self):
        self.entry(OTHER, ORG, "s", mtime=1000, title="old")
        self.entry("cccc", ORG, "s", mtime=2000, title="new")
        self.entry(OTHER, ORG, "dup", cliSessionId="cli-shared")
        self.entry(ME, ORG2, "mine", cliSessionId="cli-shared")   # same transcript, other file name
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual(r.copied, 1)
        self.assertEqual(json.loads((self.store / ME / ORG2 / "local_s.json").read_text())["title"], "new")
        self.assertFalse((self.store / ME / ORG2 / "local_dup.json").exists())

    def test_refuses_while_desktop_runs_or_is_unknown(self):
        self.entry(OTHER, ORG, "one")
        for state in (True, None):
            self.running = state
            r = self.s.sync(self.data, dry_run=False)
            self.assertEqual((r.status, r.error_code), ("failed", "desktop_running"))
        self.assertFalse((self.store / ME).exists(), "nothing copied")
        self.assertFalse((self.root / "backups").exists())

    def test_failed_backup_copies_nothing(self):
        self.entry(OTHER, ORG, "one")
        (self.root / "backups").write_text("a file where the folder should be")
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.status, r.error_code), ("failed", "backup_failed"))
        self.assertFalse((self.store / ME / ORG2 / "local_one.json").exists())

    def test_corrupted_and_unwritable_entries_are_counted_not_fatal(self):
        self.entry(OTHER, ORG, "good")
        (self.store / OTHER / ORG / "local_bad.json").write_text("{not json")
        (self.store / OTHER / ORG / "local_list.json").write_text("[1, 2]")
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.status, r.copied, r.skipped), ("done", 1, 2))
        self.assertEqual(r.summary(), "Synced 1 session, 2 could not be synced")

    def test_permission_error_on_destination(self):
        self.entry(OTHER, ORG, "one")
        dest = self.store / ME / ORG2
        dest.mkdir(parents=True)
        os.chmod(dest, 0o500)
        self.addCleanup(os.chmod, dest, 0o700)
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.status, r.copied, r.skipped), ("done", 0, 1))
        self.assertTrue(self.bs.get(r.backup).usable)

    def test_atomic_write_failure_leaves_no_partial_file(self):
        self.entry(OTHER, ORG, "one")
        with mock.patch("switcher.services.session_sync.os.link", side_effect=OSError("disk full")):
            r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.copied, r.skipped), (0, 1))
        self.assertEqual(list((self.store / ME / ORG2).iterdir()), [], "no temp or half-written entry")

    def test_existing_destination_appearing_meanwhile_is_never_replaced(self):
        self.entry(OTHER, ORG, "one")
        from switcher.services import session_sync
        dst = self.store / ME / ORG2 / "local_one.json"
        real_plan = session_sync.plan

        def plan_then_race(store, to_dir, gone):
            todo = real_plan(store, to_dir, gone)
            to_dir.mkdir(parents=True, exist_ok=True)
            dst.write_text("written by someone else")
            return todo
        with mock.patch.object(session_sync, "plan", plan_then_race):
            r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.copied, r.skipped), (0, 1))
        self.assertEqual(dst.read_text(), "written by someone else")

    def test_no_account_missing_sources_and_no_data_dir(self):
        self.assertEqual(self.s.sync(self.data, dry_run=False).status, "done", "nothing to copy: no backup needed")
        self.assertFalse((self.root / "backups").exists())
        (self.data / "config.json").write_text("{}")
        self.assertEqual(self.s.sync(self.data, dry_run=True).error_code, "no_account")
        self.assertEqual(self.s.sync(None, dry_run=True).status, "skipped")

    def mark(self, acct, org, name, at):
        d = self.store / acct / org
        d.mkdir(parents=True, exist_ok=True)
        (d / f"deleted_{name}").write_text(str(at))
        os.chmod(d / f"deleted_{name}", 0o600)

    def names(self, acct, org):
        return sorted(p.name for p in (self.store / acct / org).iterdir())

    def test_deleted_session_is_removed_from_every_list_and_never_comes_back(self):
        self.entry(OTHER, ORG, "s", lastActivityAt=1000)
        self.entry(ME, ORG2, "s", lastActivityAt=1000)
        (self.store / ME / ORG2 / "archived-sessions.idx").write_text("{}")
        os.chmod(self.store / ME / ORG2 / "archived-sessions.idx", 0o600)
        self.mark(OTHER, ORG, "s", 2000)                # an earlier sync brought it back here
        self.mark(OTHER, ORG, "cli-s", 2000)
        before = snapshot(self.store)
        self.assertEqual(self.s.sync(self.data, dry_run=True).would_change, 1)
        self.assertEqual(snapshot(self.store), before, "a preview writes nothing")
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.status, r.copied, r.removed, r.skipped), ("done", 0, 1, 0))
        self.assertEqual(r.summary(), "Synced 0 sessions, 1 deleted")
        for where in ((OTHER, ORG), (ME, ORG2)):
            self.assertEqual(self.names(*where), ["deleted_cli-s", "deleted_s"])
        self.assertEqual((self.store / ME / ORG2 / "deleted_s").read_text(), "2000")
        again = self.s.sync(self.data, dry_run=True)
        self.assertEqual((again.would_copy, again.would_change), (0, 0))
        self.assertTrue(self.bs.restore(r.backup, self.store, lambda: False).ok)
        self.assertEqual(snapshot(self.store), before)

    def test_restoring_a_backup_undoes_a_deletion_for_good(self):
        self.entry(OTHER, ORG, "s", lastActivityAt=1000)
        self.entry(ME, ORG2, "s", lastActivityAt=1000)
        self.mark(OTHER, ORG, "s", 2000)
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual(r.removed, 1)
        self.assertTrue(self.bs.restore(r.backup, self.store, lambda: False).ok)
        self.assertEqual(self.s.sync(self.data, dry_run=False).removed, 0, "the next switch keeps what was restored")
        self.assertTrue((self.store / ME / ORG2 / "local_s.json").exists())
        self.mark(ME, ORG2, "s", self.bs.restored_at() + 1)
        self.assertEqual(self.s.sync(self.data, dry_run=False).removed, 1, "deleting it again works")

    def test_deleted_here_is_not_copied_back_from_the_other_account(self):
        self.entry(OTHER, ORG, "s", lastActivityAt=1000)
        self.mark(ME, ORG2, "s", 2000)
        self.assertEqual(self.s.sync(self.data, dry_run=False).copied, 0)
        self.assertFalse((self.store / ME / ORG2 / "local_s.json").exists())

    def test_session_used_after_the_deletion_or_with_a_damaged_marker_is_kept(self):
        self.entry(OTHER, ORG, "used", lastActivityAt=3000)
        self.entry(ME, ORG2, "used", lastActivityAt=1000)
        self.mark(ME, ORG2, "used", 2000)
        self.entry(ME, ORG2, "odd", lastActivityAt=1000)
        self.mark(OTHER, ORG, "odd", "not a time")
        before = snapshot(self.store)
        self.assertEqual(self.s.sync(self.data, dry_run=False).removed, 0)
        self.assertEqual({k: v for k, v in snapshot(self.store).items() if k in before}, before)

    def test_newest_archive_state_wins_and_nothing_else_changes(self):
        self.entry(OTHER, ORG, "arch", isArchived=True, archiveSetAtMs=2000, title="theirs")
        self.entry(ME, ORG2, "arch", isArchived=False, title="mine")
        self.entry(OTHER, ORG, "back", isArchived=False, archiveSetAtMs=2000)
        self.entry(ME, ORG2, "back", isArchived=True, archiveSetAtMs=1000)
        self.entry(OTHER, ORG, "stale", isArchived=True, archiveSetAtMs=1000)
        self.entry(ME, ORG2, "stale", isArchived=False, archiveSetAtMs=2000)
        (self.store / ME / ORG2 / "archived-sessions.idx").write_text("{}")
        theirs = snapshot(self.store / OTHER)
        r = self.s.sync(self.data, dry_run=False)
        self.assertEqual((r.copied, r.archived, r.removed), (0, 2, 0))
        self.assertEqual(r.summary(), "Synced 0 sessions, 2 archive changes")
        got = {n: json.loads((self.store / ME / ORG2 / f"local_{n}.json").read_text()) for n in ("arch", "back", "stale")}
        self.assertEqual({n: d["isArchived"] for n, d in got.items()}, {"arch": True, "back": False, "stale": False})
        self.assertEqual((got["arch"]["title"], got["arch"]["archiveSetAtMs"]), ("mine", 2000))
        self.assertIn("remoteMcpServersConfig", got["arch"], "the rest of the entry is kept")
        self.assertFalse((self.store / ME / ORG2 / "archived-sessions.idx").exists())
        self.assertEqual(snapshot(self.store / OTHER), theirs)
        self.assertEqual(self.s.sync(self.data, dry_run=True).would_change, 0)

    def test_changes_need_a_verified_backup_too(self):
        self.entry(ME, ORG2, "s", lastActivityAt=1000)
        self.mark(OTHER, ORG, "s", 2000)
        (self.root / "backups").write_text("a file where the folder should be")
        self.assertEqual(self.s.sync(self.data, dry_run=False).error_code, "backup_failed")
        self.assertTrue((self.store / ME / ORG2 / "local_s.json").exists())

    def test_interrupted_sync_is_recoverable_from_its_backup(self):
        for n in ("a", "b", "c"):
            self.entry(OTHER, ORG, n)
        before = snapshot(self.store)
        from switcher.services import session_sync
        real_copy, n = session_sync.copy, []

        def crash_after_one(src, dst):
            if n:
                raise KeyboardInterrupt   # the app was killed halfway
            n.append(1)
            real_copy(src, dst)
        with mock.patch.object(session_sync, "copy", crash_after_one):
            with self.assertRaises(KeyboardInterrupt):
                self.s.sync(self.data, dry_run=False)
        b = self.bs.recommended()
        self.assertTrue(b.usable)
        self.assertTrue(self.bs.restore(b.id, self.store, lambda: False).ok)
        self.assertEqual(snapshot(self.store), before)
        self.assertEqual(check_tree(self.store, json.loads((b.path / B.MANIFEST).read_text())), "")


if __name__ == "__main__":
    unittest.main()
