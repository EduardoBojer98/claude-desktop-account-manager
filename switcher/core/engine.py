"""Switching engine: a state machine driven by tick(). No Qt, no OS calls except through the Platform.

Order (Phase 1 decision): the user signs in while Desktop runs -> verify -> close Desktop -> sync -> relaunch ->
verify again. Success is reported only after the final identity check. Nothing is ever force-closed without
force_close(confirmed=True), and authentication is never rolled back.
"""
from __future__ import annotations

import logging
import time
import uuid as uuidlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from .journal import Journal
from .models import Account, SyncResult, now_iso
from .registry import AccountRegistry
from .settings import Settings
from .verification import verify

log = logging.getLogger(__name__)


class State(str, Enum):
    IDLE = "IDLE"
    PREPARING = "PREPARING"
    WAITING_FOR_SIGN_IN = "WAITING_FOR_SIGN_IN"
    VERIFYING_ACCOUNT = "VERIFYING_ACCOUNT"
    CLOSING_DESKTOP = "CLOSING_DESKTOP"
    SYNCHRONIZING = "SYNCHRONIZING"
    RESTARTING_DESKTOP = "RESTARTING_DESKTOP"
    FINAL_VERIFICATION = "FINAL_VERIFICATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    INCONCLUSIVE = "INCONCLUSIVE"   # everything ran, but sign-in could not be confirmed


TERMINAL = {State.COMPLETED, State.FAILED, State.CANCELLED, State.INCONCLUSIVE}
STEPS = (State.PREPARING, State.WAITING_FOR_SIGN_IN, State.VERIFYING_ACCOUNT, State.CLOSING_DESKTOP,
         State.SYNCHRONIZING, State.RESTARTING_DESKTOP, State.FINAL_VERIFICATION)
LABELS = {
    State.IDLE: "Idle",
    State.PREPARING: "Preparing switch",
    State.WAITING_FOR_SIGN_IN: "Waiting for sign-in",
    State.VERIFYING_ACCOUNT: "Verifying account",
    State.CLOSING_DESKTOP: "Closing Claude Desktop",
    State.SYNCHRONIZING: "Synchronizing sessions",
    State.RESTARTING_DESKTOP: "Restarting Claude Desktop",
    State.FINAL_VERIFICATION: "Verifying final account",
    State.COMPLETED: "Completed",
    State.FAILED: "Failed",
    State.CANCELLED: "Cancelled",
    State.INCONCLUSIVE: "Sign-in not confirmed",
}
FINAL_SETTLE_S = 3      # Desktop may rewrite config.json while it starts
FINAL_WAIT_S = 30       # how long a missing identity after relaunch is tolerated
SYNC_EXIT_WAIT_S = 15   # Electron helper processes can outlive the main one; the sync tool sees them as running
# States where Desktop may have been closed by us, so recovery must say "open it again".
DESKTOP_MAYBE_CLOSED = {State.CLOSING_DESKTOP, State.SYNCHRONIZING, State.RESTARTING_DESKTOP}


@dataclass
class Operation:
    id: str
    account: Account
    from_uuid: str | None
    state: State = State.PREPARING
    message: str = ""
    needs: str | None = None            # "confirm_start" | "confirm_force"
    warnings: list[str] = field(default_factory=list)
    failed_stage: State | None = None
    recovery: str = ""
    sync: object | None = None          # core.models.SyncResult
    started: float = 0.0
    entered: float = 0.0
    desktop_pid: int | None = None
    quit_requested: bool = False
    launched: bool = False
    closed_by_us: bool = False
    done_states: list[State] = field(default_factory=list)
    identity_mtime_before: int | None = None
    checks: list[dict] = field(default_factory=list)   # final evidence: {name, value, ok: True|False|None}

    @property
    def label(self) -> str:
        return self.account.nickname

    @property
    def active(self) -> bool:
        return self.state not in TERMINAL


class SwitchEngine:
    def __init__(self, platform, registry: AccountRegistry, settings: Settings, sessions,
                 journal: Journal, notifier=None,
                 on_change: Callable[[Operation], None] | None = None, clock: Callable[[], float] = time.monotonic):
        self.platform = platform
        self.registry = registry
        self.settings = settings
        self.sessions = sessions          # services.session_sync.SessionSync
        self.journal = journal
        self.notifier = notifier
        self.on_change = on_change
        self.clock = clock
        self.op: Operation | None = None
        self.interrupted = self._close_interrupted()

    # ---------------------------------------------------------------- public API
    @property
    def busy(self) -> bool:
        return self.op is not None and self.op.active

    def start(self, account_id: str) -> tuple[bool, str]:
        if self.busy:
            return False, f"A switch to {self.op.label} is already in progress ({LABELS[self.op.state]})."
        acct = self.registry.get(account_id)
        if acct is None:
            return False, "That account is not in the registry."
        if acct.account_uuid is None:
            return False, (f"{acct.nickname} has never been seen signed in, so a switch could not be verified. "
                           "Sign in to it once in Claude Desktop.")
        data = self.platform.claude_data_dir()
        if data is None or not data.is_dir():
            return False, "Claude Desktop's data folder was not found."
        caps = self.platform.capabilities()
        if caps.get("switching") and caps["switching"].status == "not implemented":
            return False, f"Switching is not implemented on {self.platform.name} yet."
        if self.platform.runs_inside_desktop():
            return False, ("This switcher was started from inside Claude Desktop (for example by a Claude session or "
                           "Desktop's terminal), so it could be closed together with Desktop halfway through. Quit it "
                           "from the tray and start it from your app launcher or your own terminal.")
        current = self.platform.active_identity()
        if current is not None and current.account_uuid == acct.account_uuid:
            return False, f"{acct.nickname} is already the signed-in account."

        now = self.clock()
        self.op = Operation(uuidlib.uuid4().hex, acct, current.account_uuid if current else None,
                            started=now, entered=now)
        if not self.settings.get("sync_sessions"):
            self.op.warnings.append("Session sync is turned off in settings: it will be skipped.")
        msg = (f"After you sign in as {acct.nickname}, Claude Desktop will be closed and reopened."
               + (" Every Code-tab session in it stops: finish or save any work you want to continue first."
                  if self.settings.get("warn_active_work") else ""))
        self._enter(State.PREPARING, msg)
        if self.settings.get("confirm_before_switch"):
            self.op.needs = "confirm_start"
            self._changed()
        else:
            self.confirm()
        return True, msg

    def confirm(self) -> None:
        if self.busy and self.op.state == State.PREPARING:
            self.op.needs = None
            self._notify("switch_started", f"Switching to {self.op.label}", "")
            self._enter_waiting()

    def cancel(self) -> bool:
        if not self.busy:
            return False
        op = self.op
        if op.state == State.FINAL_VERIFICATION and op.needs == "confirm_final":
            self._inconclusive("Closed without confirming what Claude Desktop shows.")
            return True
        recovery = f"Still signed in as {self._current_label()}. Nothing was rolled back."
        if op.closed_by_us or op.state in (State.SYNCHRONIZING, State.RESTARTING_DESKTOP):
            recovery += " Claude Desktop was closed by the switch: open it again yourself."
        op.recovery = recovery
        self._enter(State.CANCELLED, f"Switch to {op.label} cancelled at: {LABELS[op.state]}.")
        return True

    def confirm_final(self, shows_target: bool) -> bool:
        """The user's own look at Claude Desktop: the only confirmation of sign-in this app accepts."""
        op = self.op
        if not (self.busy and op.state == State.FINAL_VERIFICATION and op.needs == "confirm_final"):
            return False
        op.checks[-1] = {"name": "Sign-in", "value": "confirmed by you" if shows_target else "denied by you",
                         "ok": shows_target}
        if not shows_target:
            self._fail(f"You reported that Claude Desktop does not show {op.label}.",
                       f"Sign in as {op.label} in Claude Desktop. Synced sessions stay in place; nothing was rolled back.")
            return True
        a = self.registry.by_uuid(op.account.account_uuid)
        if a is not None:
            a.last_used_at = now_iso()
            self.registry.save()
        summary = op.sync.summary() if op.sync else "no sync"
        self._enter(State.COMPLETED, f"Signed in as {op.label}, confirmed by you. {summary}.")
        self._notify("switch_completed", f"Switched to {op.label}", summary)
        return True

    def wait_longer(self) -> None:
        if self.busy and self.op.needs == "confirm_force":
            self.op.needs = None
            self.op.entered = self.clock()
            self.op.message = "Waiting for Claude Desktop to close…"
            self._changed()

    def force_close(self, confirmed: bool) -> bool:
        """Only acts when the engine asked for it and the user explicitly confirmed."""
        op = self.op
        if not (self.busy and op.state == State.CLOSING_DESKTOP and op.needs == "confirm_force" and confirmed):
            return False
        try:
            self.platform.force_quit(op.desktop_pid)
            log.warning("switch %s: user confirmed force close of pid %s", op.id[:8], op.desktop_pid)
        except ProcessLookupError:
            pass  # it closed on its own meanwhile
        except (OSError, NotImplementedError) as e:
            self._fail(f"Could not force close Claude Desktop: {e}", "Close Claude Desktop yourself, then try again.")
            return False
        op.needs = None
        op.message = "Force close sent…"
        self._changed()
        return True

    def tick(self) -> None:
        if not self.busy:
            return
        try:
            {
                State.PREPARING: lambda: None,
                State.WAITING_FOR_SIGN_IN: self._tick_waiting,
                State.VERIFYING_ACCOUNT: self._tick_verifying,
                State.CLOSING_DESKTOP: self._tick_closing,
                State.SYNCHRONIZING: self._tick_sync,
                State.RESTARTING_DESKTOP: self._tick_restarting,
                State.FINAL_VERIFICATION: self._tick_final,
            }[self.op.state]()
        except Exception as e:  # a bug must stop the switch visibly, never leave it half-done in silence
            log.exception("switch engine error")
            self._fail(f"Unexpected error: {e}", "See the log folder. Nothing was rolled back.")

    # ---------------------------------------------------------------- states
    def _enter_waiting(self):
        op = self.op
        self._enter(State.WAITING_FOR_SIGN_IN, self._sign_in_instruction())
        st = self.platform.desktop_status()
        if st.running is False:
            try:
                self.platform.launch_desktop(self._desktop_command())
                op.launched = True
                op.message = f"Opening Claude Desktop so you can sign in as {op.label}…"
            except (OSError, NotImplementedError) as e:
                return self._fail(f"Could not open Claude Desktop to sign in: {e}",
                                  "Open Claude Desktop yourself and start the switch again.")
        self._notify("auth_required", f"Sign in as {op.label}",
                     "In Claude Desktop: sign out, then sign in with that account.")
        self._changed()

    def _sign_in_instruction(self) -> str:
        return f"In Claude Desktop, sign out, then sign in as {self.op.label}."

    def _tick_waiting(self):
        op = self.op
        if self._elapsed() > self.settings.get("sign_in_timeout_s"):
            return self._fail("Timed out waiting for sign-in.",
                              f"Nothing was changed. Still signed in as {self._current_label()}. Try again when ready.")
        ident = self.platform.active_identity()
        target = op.account.account_uuid
        if ident is not None and ident.account_uuid == target:
            return self._enter(State.VERIFYING_ACCOUNT, f"Signed in as {op.label}: verifying…")
        if ident is None:
            msg = f"Signed out. Now sign in as {op.label}."
        elif ident.account_uuid == op.from_uuid:
            msg = self._sign_in_instruction()
        else:
            other = self.registry.by_uuid(ident.account_uuid)
            name = other.nickname if other else f"account {ident.account_uuid[:8]}"
            msg = f"That is {name}, not {op.label}. Sign out and sign in as {op.label}."
        if msg != op.message:
            op.message = msg
            self._changed()

    def _tick_verifying(self):
        op = self.op
        v = verify(op.account, self.platform.active_identity())
        if not v.ok:  # changed again between ticks: keep waiting, don't fail
            log.info("switch %s: verification did not hold (%s); waiting again", op.id[:8], v.reason)
            op.state = State.WAITING_FOR_SIGN_IN
            op.message = v.reason
            self._changed()
            return
        ident = self.platform.active_identity()
        self.registry.mark_seen(ident.account_uuid, ident.org_uuid)
        self._enter(State.CLOSING_DESKTOP, f"Verified: signed in as {op.label}. Closing Claude Desktop…")
        self._tick_closing()

    def _tick_closing(self):
        op = self.op
        st = self.platform.desktop_status()
        if st.running is False:
            self._enter(State.SYNCHRONIZING, "Claude Desktop is closed. Synchronizing sessions…")
            return self._tick_sync()
        if st.running is None:
            return self._fail(f"Cannot tell whether Claude Desktop is running ({st.detail}).",
                              "Close Claude Desktop yourself, then start the switch again. You stay signed in.")
        if st.pid is not None and (not op.quit_requested or st.pid != op.desktop_pid):   # pid None: only helpers left
            op.desktop_pid = st.pid
            try:
                self.platform.request_quit(st.pid)
                op.quit_requested = op.closed_by_us = True
                log.info("switch %s: asked Claude Desktop (pid %s) to quit", op.id[:8], st.pid)
            except ProcessLookupError:
                return  # gone already; next tick sees it closed
            except (OSError, NotImplementedError) as e:
                return self._fail(f"Could not ask Claude Desktop to quit: {e}",
                                  "Close Claude Desktop yourself, then start the switch again. You stay signed in.")
        if op.needs is None and self._elapsed() > self.settings.get("graceful_timeout_s"):
            op.needs = "confirm_force"
            op.message = (f"Claude Desktop hasn't closed after {self.settings.get('graceful_timeout_s')} s. "
                          "Wait longer, close it yourself, or force close it.")
            self._changed()

    def _tick_sync(self):
        op = self.op
        st = self.platform.desktop_status()
        if st.running is not False:
            return self._fail("Claude Desktop is open again, so sessions can't be synchronized safely.",
                              f"You are signed in as {op.label}. Sessions were not synchronized: close "
                              "Claude Desktop and start the switch again to sync them.")
        if not self.settings.get("sync_sessions"):
            op.sync = SyncResult("skipped", reason="turned off in settings")
        else:
            # shortcut: runs in the UI thread; sync takes about a second. Move to a worker if it grows.
            data = self.platform.claude_data_dir()
            preview = self.sessions.sync(data, dry_run=True, op_id=op.id)
            if preview.status in ("skipped", "failed"):
                op.sync = preview
            elif preview.would_copy == 0:
                op.sync = SyncResult("done", copied=0)
            else:
                op.message = f"Synchronizing {preview.would_copy} sessions…"
                self._changed()
                op.sync = self.sessions.sync(data, dry_run=False, op_id=op.id, note=f"Before syncing into {op.label}")
        if (op.sync.status == "failed" and op.sync.error_code == "desktop_running"
                and self._elapsed() < SYNC_EXIT_WAIT_S):
            op.sync = None
            op.message = "Waiting for Claude Desktop to finish exiting…"
            self._changed()
            return  # retried on the next tick
        if op.sync.status == "failed":
            backup = f" Backup: {op.sync.backup}." if op.sync.backup else ""
            return self._fail(f"Session sync failed: {op.sync.reason}",
                              f"You are signed in as {op.label}. Session history in ~/.claude is untouched.{backup} "
                              "Open Claude Desktop yourself. The log (tray > Open log folder) has the details.")
        if op.sync.status == "skipped":
            op.warnings.append(f"Session sync skipped: {op.sync.reason}")
        elif op.sync.status == "done":
            self._notify("sync_completed", op.sync.summary(), op.sync.backup and f"Backup: {op.sync.backup}" or "")
        self._enter(State.RESTARTING_DESKTOP, op.sync.summary() + ". Restarting Claude Desktop…")
        self._start_desktop()

    def _start_desktop(self):
        op = self.op
        if not self.settings.get("open_desktop_after_switch"):
            op.warnings.append("Claude Desktop was not reopened (turned off in settings).")
            return self._enter(State.FINAL_VERIFICATION, "Verifying the signed-in account…")
        op.identity_mtime_before = self.platform.identity_mtime()
        try:
            self.platform.launch_desktop(self._desktop_command())
            op.launched = True
        except (OSError, NotImplementedError) as e:
            self._fail(f"Could not start Claude Desktop: {e}",
                       f"You are signed in as {op.label}. Start Claude Desktop yourself.")

    def _tick_restarting(self):
        op = self.op
        if self.platform.desktop_status().running:
            return self._enter(State.FINAL_VERIFICATION, "Claude Desktop is running. Verifying the account…")
        if self._elapsed() > self.settings.get("launch_timeout_s"):
            self._fail(f"Claude Desktop did not start within {self.settings.get('launch_timeout_s')} s.",
                       f"You are signed in as {op.label}. Start Claude Desktop yourself.")

    def _tick_final(self):
        """Process check and account-file check are evidence, not proof. Sign-in needs the user's confirmation."""
        op = self.op
        if op.needs == "confirm_final":
            if self._elapsed() > self.settings.get("final_confirm_timeout_s"):
                self._inconclusive("No answer about what Claude Desktop shows.")
            return
        if self._elapsed() < FINAL_SETTLE_S:
            return
        ident = self.platform.active_identity()
        if ident is None and self._elapsed() < FINAL_WAIT_S:
            return
        v = verify(op.account, ident)
        if not v.ok:
            return self._fail(f"Final check failed: {v.reason}.",
                              f"Sign in as {op.label} again in Claude Desktop. Synced sessions stay in place.")
        reopen = self.settings.get("open_desktop_after_switch")
        running = self.platform.desktop_status().running
        if reopen and running is not True:
            return self._fail("Claude Desktop stopped running after the restart.",
                              f"Open Claude Desktop yourself and check it shows {op.label}.")
        rewritten = (self.platform.identity_mtime() or 0) != (op.identity_mtime_before or 0)
        op.checks = [
            {"name": "Process", "value": "Claude Desktop is running" if running else "not reopened (setting)",
             "ok": True if running else None},
            {"name": "Account file", "value": f"{op.label} ({'rewritten' if rewritten else 'unchanged'} since the restart)",
             "ok": True},
            {"name": "Sign-in", "value": "not confirmed: the file can keep the old value on a login screen",
             "ok": None},
        ]
        for c in op.checks:
            log.info("switch %s: final evidence: %s: %s", op.id[:8], c["name"], c["value"])
        self.journal.append(op.id, State.FINAL_VERIFICATION.value, target=op.label, evidence=op.checks)
        op.needs = "confirm_final"
        op.entered = self.clock()
        op.message = (f"Look at Claude Desktop. Is it signed in as {op.label}, and not showing a login screen? "
                      "The app can't see this itself.")
        self._changed()

    def _inconclusive(self, why: str):
        op = self.op
        op.recovery = (f"Look at Claude Desktop. If it shows a login screen, sign in as {op.label}. "
                       "Synced sessions stay in place; nothing was rolled back.")
        self._enter(State.INCONCLUSIVE, f"{why} Every step ran, but sign-in as {op.label} is not confirmed.")
        self._notify("switch_completed", f"Switch to {op.label} not confirmed", "Check Claude Desktop yourself.", "warning")

    # ---------------------------------------------------------------- helpers
    def _elapsed(self) -> float:
        return self.clock() - self.op.entered

    def _desktop_command(self) -> list[str] | None:
        cmd = self.settings.get("desktop_command").strip()
        return cmd.split() if cmd else None  # shortcut: no quoting support; use a path without spaces

    def _current_label(self) -> str:
        ident = self.platform.active_identity()
        if ident is None:
            return "no account"
        a = self.registry.by_uuid(ident.account_uuid)
        return a.nickname if a else f"account {ident.account_uuid[:8]}"

    def _enter(self, state: State, message: str):
        op = self.op
        old = op.state
        if (old != state and old in STEPS and old not in op.done_states
                and state not in (State.FAILED, State.CANCELLED, State.INCONCLUSIVE)):
            op.done_states.append(old)
        op.state, op.message, op.entered = state, message, self.clock()
        if state in TERMINAL:
            op.needs = None
        log.info("switch %s: %s -> %s: %s", op.id[:8], old.value, state.value, message)
        self.journal.append(op.id, state.value, target=op.label, target_uuid=op.account.account_uuid,
                            from_uuid=op.from_uuid, message=message, failed_stage=op.failed_stage and op.failed_stage.value,
                            recovery=op.recovery or None,
                            sync=op.sync.__dict__ if op.sync is not None else None,
                            elapsed_s=round(self.clock() - op.started, 1))
        self._changed()

    def _fail(self, message: str, recovery: str):
        op = self.op
        op.failed_stage = op.state
        op.recovery = recovery
        self._enter(State.FAILED, message)
        self._notify("switch_failed", f"Switch to {op.label} failed", f"{LABELS[op.failed_stage]}: {message}", "error")

    def _changed(self):
        if self.on_change:
            self.on_change(self.op)

    def _notify(self, kind, title, body, level="info"):
        if self.notifier is not None:
            self.notifier.notify(kind, title, body, level)

    def _close_interrupted(self) -> list[dict]:
        """A switch the app never finished (crash, logout, reboot): record it as failed and explain."""
        found = []
        for r in self.journal.unfinished():
            try:
                stage = State(r["state"])
            except ValueError:
                stage = State.PREPARING
            recovery = "Nothing is rolled back automatically. Check which account Claude Desktop shows."
            if stage in DESKTOP_MAYBE_CLOSED:
                recovery += (" Claude Desktop may still be closed: open it. If sync had started, a backup is in "
                             "the Claude folder (claude-code-sessions-backup-*).")
            self.journal.append(r["op"], State.FAILED.value, target=r.get("target"), target_uuid=r.get("target_uuid"),
                                message="Interrupted: the app stopped during the switch.", failed_stage=stage.value,
                                recovery=recovery)
            log.warning("switch %s was interrupted at %s", r["op"][:8], stage.value)
            found.append({"target": r.get("target"), "stage": stage, "recovery": recovery})
        return found
