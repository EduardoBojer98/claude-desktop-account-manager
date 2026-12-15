"""The whole switch lifecycle against fakes: no real Desktop, no real processes, no real session data."""
import unittest

from switcher.core.engine import State, SwitchEngine
from switcher.core.journal import Journal
from switcher.core.models import DesktopStatus, SyncResult
from switcher.core.registry import AccountRegistry
from switcher.core.settings import Settings
from switcher.platform.base import IMPLEMENTED, Capability

from .fakes import A, B, C, FakePlatform, tmpdir


class Desktop(FakePlatform):
    """Fake Desktop process. quit: 'graceful' | 'hang' | 'error'. launch: 'ok' | 'error' | 'never'."""

    def __init__(self, root):
        super().__init__(root)
        self.quit_mode, self.launch_mode = "graceful", "ok"
        self.pid = 100
        self.calls = []
        self.identity_on_launch = None   # None = keep config.json as it is

    def desktop_status(self):
        return DesktopStatus(self.running, self.pid if self.running else None, "")

    def request_quit(self, pid):
        self.calls.append(("quit", pid))
        if self.quit_mode == "error":
            raise PermissionError("not allowed")
        if self.quit_mode == "graceful":
            self.running = False

    def force_quit(self, pid):
        self.calls.append(("force", pid))
        self.running = False

    def launch_desktop(self, command=None):
        self.calls.append(("launch", command))
        if self.launch_mode == "error":
            raise FileNotFoundError("claude-desktop")
        if self.launch_mode == "ok":
            self.running = True
            self.pid += 1
            if self.identity_on_launch:
                self.sign_in(self.identity_on_launch)

    def capabilities(self):
        return {"switching": Capability(IMPLEMENTED)}


class Sessions:
    def __init__(self):
        self.preview = SyncResult("preview", would_copy=2)
        self.real = SyncResult("done", copied=2, backup="20261215-120000-before-sync-abcdef")
        self.calls = []

    def sync(self, data_dir, dry_run, op_id=None, note=""):
        self.calls.append(dry_run)
        return self.preview if dry_run else self.real


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tmpdir(self)
        self.p = Desktop(self.root)
        self.p.sign_in(A)
        self.reg = AccountRegistry(self.root / "app" / "accounts.json")
        self.a = self.reg.add("Personal", A)
        self.b = self.reg.add("Work", B)
        self.c = self.reg.add("Backup", C)
        self.settings = Settings(self.root / "app" / "settings.json")
        self.tk, self.clock = Sessions(), Clock()
        self.journal = Journal(self.root / "app" / "journal.jsonl")
        self.notes, self.changes = [], []
        self.e = self.engine()

    def engine(self):
        class N:
            def notify(_, kind, title, body="", level="info"):
                self.notes.append(kind)
        return SwitchEngine(self.p, self.reg, self.settings, self.tk, self.journal, N(),
                            on_change=lambda op: self.changes.append(op.state), clock=self.clock)

    def tick(self, n=1, advance=1.0):
        for _ in range(n):
            self.clock.t += advance
            self.e.tick()

    def run_to_end(self, answer="yes", limit=60):
        """Tick until done. answer: what the user says at the final check ("yes" | "no" | None = never answers)."""
        for _ in range(limit):
            if not self.e.busy:
                break
            if self.e.op.needs == "confirm_final" and answer is not None:
                self.e.confirm_final(answer == "yes")
                continue
            self.tick()
        return self.e.op

    def start(self, acct, confirm=True):
        ok, msg = self.e.start(acct.id)
        self.assertTrue(ok, msg)
        if confirm:
            self.e.confirm()
        return self.e.op

    def journal_states(self):
        return [r["state"] for r in self.journal.records()]


class HappyPaths(Base):
    def test_a_to_b_full_lifecycle(self):
        op = self.start(self.b)
        self.assertEqual(op.state, State.WAITING_FOR_SIGN_IN)
        self.assertEqual(op.message, "In Claude Desktop, sign out, then sign in as Work.")
        self.tick(3)
        self.assertEqual(op.state, State.WAITING_FOR_SIGN_IN, "nothing happens until the account changes")
        self.assertEqual(self.p.calls, [], "Desktop is never touched while waiting")
        self.p.sign_in(B)
        op = self.run_to_end()
        self.assertEqual(op.state, State.COMPLETED, op.message)
        self.assertEqual(op.message, "Signed in as Work, confirmed by you. Synced 2 sessions.")
        self.assertEqual(self.p.calls, [("quit", 100), ("launch", None)], "graceful quit, no force")
        self.assertEqual(self.tk.calls, [True, False], "dry run first, then the real sync")
        self.assertEqual(self.journal_states(), ["PREPARING", "WAITING_FOR_SIGN_IN", "VERIFYING_ACCOUNT",
                                                 "CLOSING_DESKTOP", "SYNCHRONIZING", "RESTARTING_DESKTOP",
                                                 "FINAL_VERIFICATION", "FINAL_VERIFICATION", "COMPLETED"],
                         "the second FINAL_VERIFICATION record holds the evidence")
        self.assertEqual(self.notes, ["switch_started", "auth_required", "sync_completed", "switch_completed"])
        self.assertIsNotNone(self.reg.get(self.b.id).last_used_at)

    def test_b_to_a_and_a_to_c(self):
        for acct, uuid in ((self.b, B), (self.a, A), (self.c, C)):
            self.start(acct)
            self.p.sign_in(uuid)
            self.assertEqual(self.run_to_end().state, State.COMPLETED, acct.nickname)

    def test_never_completes_before_final_check_settles(self):
        self.start(self.b)
        self.p.sign_in(B)
        for _ in range(4):
            self.tick(advance=0.5)
        self.assertIn(self.e.op.state, (State.RESTARTING_DESKTOP, State.FINAL_VERIFICATION))
        self.assertNotIn("switch_completed", self.notes)

    def test_no_confirmation_setting_and_closed_desktop_is_opened_for_sign_in(self):
        self.settings.set("confirm_before_switch", False)
        self.p.running = False
        ok, _ = self.e.start(self.b.id)
        self.assertTrue(ok)
        self.assertEqual(self.e.op.state, State.WAITING_FOR_SIGN_IN)
        self.assertEqual(self.p.calls, [("launch", None)])

    def test_nothing_to_sync_skips_the_real_run(self):
        self.tk.preview = SyncResult("preview", would_copy=0)
        self.start(self.b)
        self.p.sign_in(B)
        self.assertEqual(self.run_to_end().state, State.COMPLETED)
        self.assertEqual(self.tk.calls, [True])

    def test_custom_desktop_command(self):
        self.settings.set("desktop_command", "/opt/claude/run --flag")
        self.start(self.b)
        self.p.sign_in(B)
        self.run_to_end()
        self.assertIn(("launch", ["/opt/claude/run", "--flag"]), self.p.calls)


class Refusals(Base):
    def test_already_active_does_nothing(self):
        ok, msg = self.e.start(self.a.id)
        self.assertFalse(ok)
        self.assertIn("already the signed-in account", msg)
        self.assertIsNone(self.e.op)
        self.assertEqual(self.journal.records(), [])

    def test_unverifiable_and_unknown_accounts(self):
        spare = self.reg.add("Spare")
        self.assertFalse(self.e.start(spare.id)[0])
        self.assertFalse(self.e.start("nope")[0])

    def test_simultaneous_requests(self):
        self.start(self.b)
        ok, msg = self.e.start(self.c.id)
        self.assertFalse(ok)
        self.assertIn("already in progress", msg)
        self.assertEqual(self.e.op.account.id, self.b.id)

    def test_platform_without_switching(self):
        self.p.capabilities = lambda: {"switching": Capability("not implemented")}
        self.assertIn("not implemented", self.e.start(self.b.id)[1])

    def test_no_desktop_data(self):
        for f in self.p.data.iterdir():
            f.unlink()
        self.p.data.rmdir()
        self.assertFalse(self.e.start(self.b.id)[0])


class SignIn(Base):
    def test_cancel_while_waiting_touches_nothing(self):
        self.start(self.b)
        self.assertTrue(self.e.cancel())
        self.assertEqual(self.e.op.state, State.CANCELLED)
        self.assertEqual(self.p.calls, [])
        self.assertIn("Still signed in as Personal", self.e.op.recovery)
        self.assertFalse(self.e.cancel(), "nothing left to cancel")
        self.assertTrue(self.e.start(self.c.id)[0], "a new switch can start after a cancel")

    def test_cancel_before_confirming(self):
        self.start(self.b, confirm=False)
        self.assertEqual(self.e.op.needs, "confirm_start")
        self.tick(5)
        self.assertEqual(self.e.op.state, State.PREPARING, "waits for the user")
        self.e.cancel()
        self.assertEqual(self.e.op.state, State.CANCELLED)

    def test_wrong_account_keeps_waiting_with_a_clear_message(self):
        self.start(self.b)
        self.p.sign_in(C)
        self.tick()
        self.assertEqual(self.e.op.state, State.WAITING_FOR_SIGN_IN)
        self.assertEqual(self.e.op.message, "That is Backup, not Work. Sign out and sign in as Work.")
        (self.p.data / "config.json").unlink()
        self.tick()
        self.assertEqual(self.e.op.message, "Signed out. Now sign in as Work.")
        self.p.sign_in(B)
        self.assertEqual(self.run_to_end().state, State.COMPLETED)
        self.assertEqual(self.p.calls[0], ("quit", 100), "Desktop is only closed after the right account")

    def test_sign_in_timeout(self):
        self.settings.set("sign_in_timeout_s", 60)
        self.start(self.b)
        self.tick(62)
        op = self.e.op
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.WAITING_FOR_SIGN_IN))
        self.assertIn("Timed out", op.message)
        self.assertEqual(self.p.calls, [])
        self.assertIn("switch_failed", self.notes)

    def test_launch_for_sign_in_fails(self):
        self.p.running = False
        self.p.launch_mode = "error"
        self.start(self.b)
        self.assertEqual((self.e.op.state, self.e.op.failed_stage), (State.FAILED, State.WAITING_FOR_SIGN_IN))


class Closing(Base):
    def go_to_closing(self):
        self.start(self.b)
        self.p.sign_in(B)
        self.tick()
        self.tick()

    def test_shutdown_timeout_asks_and_never_forces_on_its_own(self):
        self.settings.set("graceful_timeout_s", 5)
        self.p.quit_mode = "hang"
        self.go_to_closing()
        self.assertEqual(self.e.op.state, State.CLOSING_DESKTOP)
        self.tick(10)
        self.assertEqual(self.e.op.needs, "confirm_force")
        self.tick(100)
        self.assertNotIn("force", [c[0] for c in self.p.calls], "never forced without confirmation")
        self.assertFalse(self.e.force_close(confirmed=False))
        self.e.wait_longer()
        self.assertIsNone(self.e.op.needs)
        self.tick(10)
        self.assertEqual(self.e.op.needs, "confirm_force")
        self.assertTrue(self.e.force_close(confirmed=True))
        self.assertEqual([c for c in self.p.calls if c[0] == "force"], [("force", 100)])
        self.assertEqual(self.run_to_end().state, State.COMPLETED)

    def test_force_refused_when_not_asked(self):
        self.go_to_closing()
        self.assertFalse(self.e.force_close(confirmed=True))

    def test_user_closes_desktop_while_asked(self):
        self.settings.set("graceful_timeout_s", 5)
        self.p.quit_mode = "hang"
        self.go_to_closing()
        self.tick(7)
        self.p.running = False
        self.assertEqual(self.run_to_end().state, State.COMPLETED)

    def test_quit_request_error(self):
        self.p.quit_mode = "error"
        self.go_to_closing()
        op = self.e.op
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.CLOSING_DESKTOP))
        self.assertIn("You stay signed in", op.recovery)

    def test_cancel_after_close_says_reopen(self):
        self.p.quit_mode = "hang"
        self.go_to_closing()
        self.e.cancel()
        self.assertIn("open it again yourself", self.e.op.recovery)

    def test_unknown_desktop_state_fails_safely(self):
        self.start(self.b)
        self.p.sign_in(B)
        self.p.desktop_status = lambda: DesktopStatus(None, None, "lock belongs to another host")
        self.tick(2)
        self.assertEqual(self.e.op.failed_stage, State.CLOSING_DESKTOP)
        self.assertEqual(self.p.calls, [])


class Sync(Base):
    def switch(self):
        self.start(self.b)
        self.p.sign_in(B)
        return self.run_to_end()

    def test_skipped_sync_is_reported_as_skipped(self):
        self.tk.preview = SyncResult("skipped", reason="Claude Desktop's data folder is not known on this system")
        op = self.switch()
        self.assertEqual(op.state, State.COMPLETED)
        self.assertEqual(op.sync.status, "skipped")
        self.assertIn("Sync skipped: Claude Desktop's data folder is not known", op.message)
        self.assertNotIn("Synced", op.message)
        self.assertTrue(any("skipped" in w for w in op.warnings))

    def test_turned_off(self):
        self.settings.set("sync_sessions", False)
        op = self.switch()
        self.assertEqual((op.sync.status, self.tk.calls), ("skipped", []))

    def test_failed_sync_stops_and_keeps_desktop_closed(self):
        self.tk.real = SyncResult("failed", reason="could not write the backup", error_code="backup_failed")
        op = self.switch()
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.SYNCHRONIZING))
        self.assertNotIn("launch", [c[0] for c in self.p.calls], "no relaunch after a failed sync")
        self.assertIn("signed in as Work", op.recovery)
        self.assertIn("Open Claude Desktop yourself", op.recovery)
        self.assertNotIn("claude-desktop-sync", op.recovery, "no external tools named")

    def test_failed_preview(self):
        self.tk.preview = SyncResult("failed", reason="no result")
        self.assertEqual(self.switch().failed_stage, State.SYNCHRONIZING)

    def test_desktop_reopened_before_sync(self):
        self.start(self.b)
        self.p.sign_in(B)
        real = self.p.request_quit

        def quit_then_reopen(pid):
            real(pid)
            self.p.desktop_status = lambda: DesktopStatus(False, None, "") if self.e.op.state == State.CLOSING_DESKTOP \
                else DesktopStatus(True, 5, "")
        self.p.request_quit = quit_then_reopen
        op = self.run_to_end()
        self.assertEqual(op.failed_stage, State.SYNCHRONIZING)
        self.assertEqual(self.tk.calls, [])


class Restart(Base):
    def switch(self):
        self.start(self.b)
        self.p.sign_in(B)
        return self.run_to_end()

    def test_launch_error(self):
        self.p.launch_mode = "error"
        op = self.switch()
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.RESTARTING_DESKTOP))
        self.assertIn("Start Claude Desktop yourself", op.recovery)

    def test_launch_never_starts(self):
        self.settings.set("launch_timeout_s", 10)
        self.p.launch_mode = "never"
        op = self.switch()
        self.assertEqual(op.failed_stage, State.RESTARTING_DESKTOP)
        self.assertIn("did not start within 10 s", op.message)

    def test_final_check_catches_wrong_account_after_relaunch(self):
        self.p.identity_on_launch = A
        op = self.switch()
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.FINAL_VERIFICATION))
        self.assertNotIn("switch_completed", self.notes)

    def test_not_reopening_still_verifies(self):
        self.settings.set("open_desktop_after_switch", False)
        op = self.switch()
        self.assertEqual(op.state, State.COMPLETED)
        self.assertNotIn("launch", [c[0] for c in self.p.calls])


class Interrupted(Base):
    def test_unfinished_switch_is_closed_and_explained_on_next_start(self):
        self.start(self.b)
        self.p.sign_in(B)
        self.p.quit_mode = "hang"
        self.tick(2)
        self.assertEqual(self.e.op.state, State.CLOSING_DESKTOP)
        # the app dies here; a new one starts
        e2 = self.engine()
        self.assertEqual(len(e2.interrupted), 1)
        info = e2.interrupted[0]
        self.assertEqual((info["target"], info["stage"]), ("Work", State.CLOSING_DESKTOP))
        self.assertIn("may still be closed", info["recovery"])
        self.assertEqual(self.journal_states()[-1], "FAILED")
        self.assertEqual(self.engine().interrupted, [], "reported once")
        self.assertEqual(self.p.calls, [("quit", 100)], "recovery never acts on its own")

    def test_torn_journal_line_is_ignored(self):
        self.journal.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.journal.path, "a") as f:
            f.write('{"op": "x", "state": "SYNCHRO')
        self.assertEqual(self.engine().interrupted, [])

    def test_bug_in_a_step_fails_visibly(self):
        self.start(self.b)
        self.p.active_identity = lambda: 1 / 0
        self.tick()
        self.assertEqual(self.e.op.state, State.FAILED)
        self.assertIn("Unexpected error", self.e.op.message)


if __name__ == "__main__":
    unittest.main()


class Fixes(Base):
    def test_sync_waits_for_desktop_helpers_to_exit(self):
        seq = [SyncResult("failed", reason="quit the Claude desktop app first", error_code="desktop_running")] * 2 \
            + [SyncResult("done", copied=2)]
        self.tk.sync = lambda d, dry_run, **_: (self.tk.calls.append(dry_run), self.tk.preview if dry_run else seq.pop(0))[1]
        self.start(self.b)
        self.p.sign_in(B)
        op = self.run_to_end()
        self.assertEqual(op.state, State.COMPLETED, op.message)
        self.assertEqual(self.tk.calls.count(False), 3)

    def test_sync_gives_up_when_desktop_keeps_running(self):
        self.tk.real = SyncResult("failed", reason="quit the Claude desktop app first", error_code="desktop_running")
        self.start(self.b)
        self.p.sign_in(B)
        op = self.run_to_end()
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.SYNCHRONIZING))
        self.assertNotIn("launch", [c[0] for c in self.p.calls])

    def test_refuses_when_running_inside_desktop(self):
        self.p.runs_inside_desktop = lambda: True
        ok, msg = self.e.start(self.b.id)
        self.assertFalse(ok)
        self.assertIn("started from inside Claude Desktop", msg)


class FinalCheck(Base):
    """Process and account file are evidence only; sign-in is confirmed by the user or reported as inconclusive."""

    def to_final_question(self):
        self.start(self.b)
        self.p.sign_in(B)
        return self.run_to_end(answer=None, limit=20)

    def test_never_completed_without_the_users_answer(self):
        op = self.to_final_question()
        self.assertEqual((op.state, op.needs), (State.FINAL_VERIFICATION, "confirm_final"))
        self.assertEqual([c["name"] for c in op.checks], ["Process", "Account file", "Sign-in"])
        self.assertIsNone(op.checks[2]["ok"], "sign-in is unknown until the user looks")
        self.assertNotIn("switch_completed", self.notes)
        self.assertNotIn("COMPLETED", self.journal_states())
        evidence = [r for r in self.journal.records() if r.get("evidence")]
        self.assertEqual(len(evidence), 1)

    def test_yes_completes_and_records_who_confirmed(self):
        self.to_final_question()
        self.assertTrue(self.e.confirm_final(True))
        op = self.e.op
        self.assertEqual(op.state, State.COMPLETED)
        self.assertIn("confirmed by you", op.message)
        self.assertEqual(op.checks[2]["value"], "confirmed by you")

    def test_no_fails_at_final_without_rollback(self):
        self.to_final_question()
        self.e.confirm_final(False)
        op = self.e.op
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.FINAL_VERIFICATION))
        self.assertIn("nothing was rolled back", op.recovery)

    def test_not_sure_and_timeout_are_inconclusive(self):
        self.to_final_question()
        self.e.cancel()
        self.assertEqual(self.e.op.state, State.INCONCLUSIVE)
        self.assertIn("not confirmed", self.e.op.message)
        self.assertFalse(self.e.busy)
        self.settings.set("final_confirm_timeout_s", 60)
        self.p.sign_in(A)
        op = self.to_final_question()
        self.assertEqual(op.state, State.FINAL_VERIFICATION)  # second switch back to B needs A first
        self.tick(61)
        self.assertEqual(self.e.op.state, State.INCONCLUSIVE)

    def test_answer_only_accepted_when_asked(self):
        self.start(self.b)
        self.assertFalse(self.e.confirm_final(True))
        self.assertEqual(self.e.op.state, State.WAITING_FOR_SIGN_IN)

    def test_desktop_dying_after_restart_fails(self):
        self.start(self.b)
        self.p.sign_in(B)
        for _ in range(10):
            if self.e.op.state == State.FINAL_VERIFICATION:
                break
            self.tick()
        self.p.running = False
        self.tick(5)
        self.assertEqual((self.e.op.state, self.e.op.failed_stage), (State.FAILED, State.FINAL_VERIFICATION))

    def test_evidence_says_whether_desktop_rewrote_the_file(self):
        import os
        os.utime(self.p.data / "config.json", ns=(1, 1))
        self.p.identity_on_launch = B   # Desktop writes config.json when it starts
        op = self.to_final_question()
        self.assertIn("rewritten since the restart", op.checks[1]["value"])
