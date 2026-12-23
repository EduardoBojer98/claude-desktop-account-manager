"""The whole switch lifecycle against fakes: no real Desktop, no real processes, no real session data."""
import unittest

from switcher.core.engine import State, SwitchEngine
from switcher.core.journal import Journal
from switcher.core.models import DesktopStatus, SyncResult
from switcher.core.registry import AccountRegistry
from switcher.core.settings import Settings
from switcher.platform.base import IMPLEMENTED, Capability
from switcher.services.logins import LoginStore
from switcher.services.terminal import TerminalLogins

from .fakes import A, B, C, FakePlatform, tmpdir


class Desktop(FakePlatform):
    """Fake Desktop process. quit: 'graceful' | 'hang' | 'error'. launch: 'ok' | 'error' | 'never'."""

    def __init__(self, root):
        super().__init__(root)
        self.quit_mode, self.launch_mode = "graceful", "ok"
        self.pid = 100
        self.calls = []
        self.sign_in_on_launch = None    # the account the user signs in to once Desktop shows its login page
        self.sessions_open = 0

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
            if self.sign_in_on_launch and self.active_identity() is None:
                self.sign_in(self.sign_in_on_launch)

    def code_sessions(self):
        return self.sessions_open

    def capabilities(self):
        return {"switching": Capability(IMPLEMENTED)}


class Sessions:
    def __init__(self):
        self.preview = SyncResult("preview", would_copy=2)
        self.real = SyncResult("done", copied=2, backup="20261215-120000-before-sync-abcdef")
        self.calls = []

    def sync(self, data_dir, dry_run, op_id=None, note="", into=None):
        self.calls.append(dry_run)
        self.into = into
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
        return SwitchEngine(self.p, self.reg, self.settings, self.tk, LoginStore(self.p), self.journal, N(),
                            on_change=lambda op: self.changes.append(op.state), clock=self.clock)

    def tick(self, n=1, advance=1.0):
        for _ in range(n):
            self.clock.t += advance
            self.e.tick()

    def run_to_end(self, limit=60):
        for _ in range(limit):
            if not self.e.busy:
                break
            self.tick()
        return self.e.op

    def start(self, acct, confirm=True):
        ok, msg = self.e.start(acct.id)
        self.assertTrue(ok, msg)
        if confirm:
            self.e.confirm()
        return self.e.op

    def switch(self, acct=None, uuid=B):
        """A switch where the user signs in to the target if Desktop asks."""
        self.p.sign_in_on_launch = uuid
        self.start(acct or self.b)
        return self.run_to_end()

    def journal_states(self):
        return [r["state"] for r in self.journal.records()]


class OneClick(Base):
    """The target has a saved login: start() is the only thing the user does."""

    def setUp(self):
        super().setUp()
        self.p.save_login(B)

    def test_one_call_switches_without_any_question(self):
        ok, msg = self.e.start(self.b.id)
        self.assertTrue(ok, msg)
        self.assertIsNone(self.e.op.needs)
        op = self.run_to_end()
        self.assertEqual((op.state, op.message), (State.COMPLETED, "Signed in as Work. Synced 2 sessions."))
        self.assertEqual(self.p.active_identity().account_uuid, B)
        self.assertEqual(self.p.calls, [("quit", 100), ("launch", None)], "graceful quit, no force")
        self.assertEqual(self.tk.calls, [True, False], "dry run first, then the real sync")
        self.assertEqual(self.tk.into.account_uuid, B, "the list that is filled is the target's")
        self.assertEqual(self.journal_states(), ["PREPARING", "CLOSING_DESKTOP", "SYNCHRONIZING", "RESTARTING_DESKTOP",
                                                 "WAITING_FOR_SIGN_IN", "FINAL_VERIFICATION", "FINAL_VERIFICATION",
                                                 "COMPLETED"], "the second FINAL_VERIFICATION record holds the evidence")
        self.assertEqual(self.notes, ["switch_started", "sync_completed", "switch_completed"])
        self.assertIsNotNone(self.reg.get(self.b.id).last_used_at)

    def test_and_back_again(self):
        for acct, uuid in ((self.b, B), (self.a, A), (self.b, B)):
            self.assertTrue(self.e.start(acct.id)[0])
            self.assertEqual(self.run_to_end().state, State.COMPLETED, acct.nickname)
            self.assertEqual(self.p.active_identity().account_uuid, uuid)
        self.assertNotIn("auth_required", self.notes)

    def test_archive_changes_and_deletions_alone_are_synced(self):
        self.tk.preview = SyncResult("preview", would_change=1)
        self.switch()
        self.assertEqual(self.tk.calls, [True, False])

    def test_open_code_sessions_are_asked_about_first(self):
        self.p.sessions_open = 2
        self.start(self.b, confirm=False)
        self.assertEqual(self.e.op.needs, "confirm_start")
        self.assertIn("2 Claude Code sessions are open in it and will stop", self.e.op.message)
        self.tick(5)
        self.assertEqual(self.p.calls, [], "Desktop is not touched before the answer")
        self.e.confirm()
        self.assertEqual(self.run_to_end().state, State.COMPLETED)

    def test_never_asks_when_turned_off(self):
        self.p.sessions_open = 2
        self.settings.set("confirm_before_switch", False)
        self.start(self.b, confirm=False)
        self.assertEqual(self.run_to_end().state, State.COMPLETED)

    def test_login_that_ended_waits_for_a_sign_in(self):
        """Desktop starts with the old flag and clears it about 2 s later: that must not count as signed in."""
        self.start(self.b)
        while self.e.op.state != State.WAITING_FOR_SIGN_IN:
            self.tick()
        self.tick(2)
        self.p.sign_in(B, signed_in=False)
        self.tick(10)
        self.assertEqual(self.e.op.state, State.WAITING_FOR_SIGN_IN)
        self.assertIn("sign in as Work", self.e.op.message)
        self.assertEqual(self.notes.count("auth_required"), 1)
        self.p.sign_in(B)
        self.assertEqual(self.run_to_end().state, State.COMPLETED)

    def test_desktop_that_does_not_record_sign_in_is_not_called_confirmed(self):
        f = self.root / "Claude-accounts" / B / "config.json"
        f.write_text(f.read_text().replace(', "windowSizeWasSignedIn": true', ""))
        self.start(self.b)
        op = self.run_to_end()
        self.assertEqual(op.state, State.INCONCLUSIVE)
        self.assertIsNone(op.checks[2]["ok"])

    def test_folder_that_cannot_be_exchanged_changes_nothing(self):
        def no(a, b):
            raise OSError(22, "Invalid argument")
        self.p.exchange = no
        self.start(self.b)
        op = self.run_to_end()
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.SYNCHRONIZING))
        self.assertEqual(self.p.active_identity().account_uuid, A)
        self.assertIn("still on Personal", op.recovery)
        self.assertNotIn("launch", [c[0] for c in self.p.calls])


class Terminal(Base):
    """The login of Claude Code outside Desktop goes along, and never makes the switch fail."""

    def setUp(self):
        super().setUp()
        self.p.save_login(B)
        self.p.save_login(C)
        self.p.set_cli(A)
        (self.p.home / ".claude").mkdir()
        self.t = TerminalLogins(self.p)
        self.t.login.write_text("login A")
        self.open = 0
        self.p.terminal_sessions = lambda: self.open
        self.e = self.engine()
        self.e.terminal = self.t

    def give(self, uuid):
        """A login saved by an earlier switch."""
        d = self.t.root / uuid
        d.mkdir(parents=True)
        (d / ".credentials.json").write_text(f"login of {uuid}")
        (d / "account.json").write_text('{"accountUuid": "%s"}' % uuid)

    def test_saved_login_switches_without_a_question(self):
        self.give(B)
        self.start(self.b, confirm=False)
        self.assertIsNone(self.e.op.needs)
        op = self.run_to_end()
        self.assertEqual((op.state, op.warnings), (State.COMPLETED, []))
        self.assertIn("Terminal and VS Code switched too.", op.message)
        self.assertEqual((self.t.account(), self.t.login.read_text()), (B, f"login of {B}"))

    def test_first_time_says_that_a_sign_in_is_needed(self):
        self.start(self.b, confirm=False)
        self.assertEqual(self.e.op.needs, "confirm_start")
        self.assertIn("no saved login for Work", self.e.op.message)
        self.assertIn("The login of Personal is kept", self.e.op.message)
        self.e.confirm()
        op = self.run_to_end()
        self.assertEqual(op.state, State.COMPLETED)
        self.assertIn("sign in as Work once", op.warnings[0])
        self.assertTrue(self.t.saved(A))

    def test_open_terminal_session_keeps_its_login(self):
        self.give(B)
        self.open = 1
        self.start(self.b, confirm=False)
        self.assertIn("1 Claude session is open in a terminal or VS Code: close it", self.e.op.message)
        self.e.confirm()
        op = self.run_to_end()
        self.assertEqual((op.state, self.t.account(), self.t.login.read_text()), (State.COMPLETED, A, "login A"))
        self.assertIn("stay on Personal", op.warnings[0])

    def test_desktops_own_sessions_get_a_moment_to_end(self):
        self.give(B)
        self.start(self.b, confirm=False)
        self.open = 1
        self.tick(2)
        self.assertEqual((self.e.op.state, self.tk.calls), (State.SYNCHRONIZING, []))
        self.open = 0
        self.assertEqual(self.run_to_end().warnings, [])
        self.assertEqual(self.t.account(), B)

    def test_a_problem_there_does_not_stop_the_switch(self):
        self.p.set_cli("")
        self.start(self.b)
        op = self.run_to_end()
        self.assertEqual((op.state, self.t.login.read_text()), (State.COMPLETED, "login A"))

    def test_turned_off(self):
        self.give(B)
        self.settings.set("switch_terminal", False)
        self.start(self.b)
        self.assertEqual((self.run_to_end().state, self.t.account()), (State.COMPLETED, A))


class FirstTime(Base):
    """No saved login yet: Desktop reopens on its login page, once."""

    def test_sign_in_once_and_the_old_login_is_kept(self):
        self.start(self.b, confirm=False)
        self.assertEqual(self.e.op.needs, "confirm_start")
        self.assertIn("Work has no valid saved login", self.e.op.message)
        self.e.confirm()
        self.tick(12)
        self.assertEqual(self.e.op.state, State.WAITING_FOR_SIGN_IN)
        self.assertIn("sign in as Work", self.e.op.message)
        self.assertIn("auth_required", self.notes)
        self.p.sign_in(C)
        self.tick()
        self.assertEqual(self.e.op.message, "That is Backup, not Work. Sign out and sign in as Work.")
        self.p.sign_in(B)
        self.assertEqual(self.run_to_end().state, State.COMPLETED)
        self.assertTrue(self.e.logins.saved(A))

    def test_signing_out_by_hand_before_continue_is_pointed_out(self):
        self.start(self.b, confirm=False)
        self.assertIn("Don't sign out yourself", self.e.op.message)
        self.p.sign_in(A, signed_in=False)
        self.tick()
        self.assertIn("You signed out of Personal yourself, so its login is not kept", self.e.op.message)
        self.assertIn("sign in as Work when Claude Desktop reopens", self.e.op.message)
        self.p.sign_in(B)
        self.tick()
        self.assertIn("Press Continue to finish the switch to Work.", self.e.op.message)
        self.assertEqual((self.e.op.needs, self.p.calls), ("confirm_start", []))
        self.e.confirm()
        self.assertEqual(self.run_to_end().state, State.COMPLETED)

    def test_three_accounts(self):
        for acct, uuid in ((self.b, B), (self.c, C), (self.a, A)):
            self.assertEqual(self.switch(acct, uuid).state, State.COMPLETED, acct.nickname)
        self.assertEqual(self.notes.count("auth_required"), 0)
        self.assertTrue(self.e.logins.saved(B) and self.e.logins.saved(C))

    def test_unknown_organization_skips_the_sync(self):
        self.start(self.b)
        op = self.run_to_end(limit=5)
        self.assertEqual(op.sync.status, "skipped")
        self.assertIn("only after signing in", op.sync.reason)
        self.assertEqual(self.tk.calls, [])

    def test_sign_in_timeout(self):
        self.settings.set("sign_in_timeout_s", 60)
        self.start(self.b)
        self.tick(80)
        op = self.e.op
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.WAITING_FOR_SIGN_IN))
        self.assertIn("switch to Personal: its login is kept", op.recovery)

    def test_cancel_at_the_login_page_then_go_back(self):
        self.start(self.b)
        self.tick(12)
        self.assertTrue(self.e.cancel())
        self.assertEqual(self.e.op.state, State.CANCELLED)
        self.assertIn("switch to Personal: its login is kept", self.e.op.recovery)
        self.assertFalse(self.e.cancel(), "nothing left to cancel")
        self.assertTrue(self.e.start(self.a.id)[0])
        self.assertEqual(self.run_to_end().state, State.COMPLETED)
        self.assertEqual(self.p.active_identity().account_uuid, A)


class Details(Base):
    def setUp(self):
        super().setUp()
        self.p.save_login(B)

    def test_nothing_to_sync_skips_the_real_run(self):
        self.tk.preview = SyncResult("preview", would_copy=0)
        self.assertEqual(self.switch().state, State.COMPLETED)
        self.assertEqual(self.tk.calls, [True])

    def test_custom_desktop_command(self):
        self.settings.set("desktop_command", "/opt/claude/run --flag")
        self.switch()
        self.assertIn(("launch", ["/opt/claude/run", "--flag"]), self.p.calls)

    def test_closed_desktop_is_just_opened_on_the_other_account(self):
        self.p.running = False
        self.assertEqual(self.switch().state, State.COMPLETED)
        self.assertEqual(self.p.calls, [("launch", None)])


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


class Closing(Base):
    def setUp(self):
        super().setUp()
        self.p.save_login(B)

    def go_to_closing(self):
        self.start(self.b)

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
        self.p.quit_mode = "hang"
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
        self.assertIn("Nothing was changed", op.recovery)

    def test_cancel_after_close_says_reopen(self):
        self.p.quit_mode = "hang"
        self.go_to_closing()
        self.p.running = False
        self.e.cancel()
        self.assertIn("open it again yourself", self.e.op.recovery)
        self.assertIn("still on Personal", self.e.op.recovery)

    def test_unknown_desktop_state_fails_safely(self):
        self.p.desktop_status = lambda: DesktopStatus(None, None, "lock belongs to another host")
        self.start(self.b)
        self.tick(2)
        self.assertEqual(self.e.op.failed_stage, State.CLOSING_DESKTOP)
        self.assertEqual(self.p.calls, [])


class Sync(Base):
    def setUp(self):
        super().setUp()
        self.p.save_login(B)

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
        self.assertIn("still on Personal", op.recovery)
        self.assertEqual(self.p.active_identity().account_uuid, A, "the account is switched only after the sync")
        self.assertIn("Open Claude Desktop yourself", op.recovery)
        self.assertNotIn("claude-desktop-sync", op.recovery, "no external tools named")

    def test_failed_preview(self):
        self.tk.preview = SyncResult("failed", reason="no result")
        self.assertEqual(self.switch().failed_stage, State.SYNCHRONIZING)

    def test_desktop_reopened_before_sync(self):
        real = self.p.request_quit

        def quit_then_reopen(pid):
            real(pid)
            self.p.desktop_status = lambda: DesktopStatus(False, None, "") if self.e.op.state == State.CLOSING_DESKTOP \
                else DesktopStatus(True, 5, "")
        self.p.request_quit = quit_then_reopen
        op = self.switch()
        self.assertEqual(op.failed_stage, State.SYNCHRONIZING)
        self.assertEqual(self.tk.calls, [])


class Restart(Base):
    def setUp(self):
        super().setUp()
        self.p.save_login(B)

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

    def test_not_reopening_switches_but_confirms_nothing(self):
        self.settings.set("open_desktop_after_switch", False)
        op = self.switch()
        self.assertEqual(op.state, State.INCONCLUSIVE)
        self.assertEqual(self.p.active_identity().account_uuid, B)
        self.assertNotIn("launch", [c[0] for c in self.p.calls])

    def test_desktop_dying_after_restart_fails(self):
        self.start(self.b)
        while self.e.op.state != State.WAITING_FOR_SIGN_IN:
            self.tick()
        self.p.running = False
        self.tick(10)
        self.assertEqual((self.e.op.state, self.e.op.failed_stage), (State.FAILED, State.FINAL_VERIFICATION))


class Interrupted(Base):
    def test_unfinished_switch_is_closed_and_explained_on_next_start(self):
        self.p.quit_mode = "hang"
        self.start(self.b)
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
        self.tick(12)
        self.assertEqual(self.e.op.state, State.FAILED)
        self.assertIn("Unexpected error", self.e.op.message)


class Fixes(Base):
    def test_sync_waits_for_desktop_helpers_to_exit(self):
        seq = [SyncResult("failed", reason="quit the Claude desktop app first", error_code="desktop_running")] * 2 \
            + [SyncResult("done", copied=2)]
        self.tk.sync = lambda d, dry_run, **_: (self.tk.calls.append(dry_run), self.tk.preview if dry_run else seq.pop(0))[1]
        self.p.save_login(B)
        op = self.switch()
        self.assertEqual(op.state, State.COMPLETED, op.message)
        self.assertEqual(self.tk.calls.count(False), 3)

    def test_sync_gives_up_when_desktop_keeps_running(self):
        self.tk.real = SyncResult("failed", reason="quit the Claude desktop app first", error_code="desktop_running")
        self.p.save_login(B)
        op = self.switch()
        self.assertEqual((op.state, op.failed_stage), (State.FAILED, State.SYNCHRONIZING))
        self.assertNotIn("launch", [c[0] for c in self.p.calls])

    def test_refuses_when_running_inside_desktop(self):
        self.p.runs_inside_desktop = lambda: True
        ok, msg = self.e.start(self.b.id)
        self.assertFalse(ok)
        self.assertIn("started from inside Claude Desktop", msg)


if __name__ == "__main__":
    unittest.main()
