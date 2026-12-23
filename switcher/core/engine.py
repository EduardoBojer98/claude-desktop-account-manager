"""Switching engine: a state machine driven by tick(). No Qt, no OS calls except through the Platform.

Order: close Desktop -> sync the session list and put the account's own data folder in place (services.logins) ->
reopen -> sign in only if that folder has no valid login -> check what Desktop reports. Nothing is ever force-closed
without force_close(confirmed=True).
"""
from __future__ import annotations

import logging
import time
import uuid as uuidlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from .journal import Journal
from .models import Account, Identity, SyncResult, now_iso
from .registry import AccountRegistry
from .settings import Settings
from .verification import verify

log = logging.getLogger(__name__)


class State(str, Enum):
    IDLE = "IDLE"
    PREPARING = "PREPARING"
    WAITING_FOR_SIGN_IN = "WAITING_FOR_SIGN_IN"
    VERIFYING_ACCOUNT = "VERIFYING_ACCOUNT"   # only in history written before 0.3.0
    CLOSING_DESKTOP = "CLOSING_DESKTOP"
    SYNCHRONIZING = "SYNCHRONIZING"
    RESTARTING_DESKTOP = "RESTARTING_DESKTOP"
    FINAL_VERIFICATION = "FINAL_VERIFICATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    INCONCLUSIVE = "INCONCLUSIVE"   # everything ran, but sign-in could not be confirmed


TERMINAL = {State.COMPLETED, State.FAILED, State.CANCELLED, State.INCONCLUSIVE}
STEPS = (State.PREPARING, State.CLOSING_DESKTOP, State.SYNCHRONIZING, State.RESTARTING_DESKTOP,
         State.WAITING_FOR_SIGN_IN, State.FINAL_VERIFICATION)
LABELS = {
    State.IDLE: "Idle",
    State.PREPARING: "Preparing switch",
    State.WAITING_FOR_SIGN_IN: "Checking sign-in",
    State.VERIFYING_ACCOUNT: "Verifying account",
    State.CLOSING_DESKTOP: "Closing Claude Desktop",
    State.SYNCHRONIZING: "Switching account and sessions",
    State.RESTARTING_DESKTOP: "Restarting Claude Desktop",
    State.FINAL_VERIFICATION: "Verifying final account",
    State.COMPLETED: "Completed",
    State.FAILED: "Failed",
    State.CANCELLED: "Cancelled",
    State.INCONCLUSIVE: "Sign-in not confirmed",
}
SETTLE_S = 6            # Desktop records an ended login about 2 s after it starts; before that the file is old
TERMINAL_WAIT_S = 5     # Desktop's own Claude Code sessions can outlive it for a moment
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
    closed_by_us: bool = False
    done_states: list[State] = field(default_factory=list)
    switched: bool = False              # the target's data folder is in place
    sign_in_asked: bool = False
    terminal_open: int = 0              # Claude Code sessions outside Desktop when the switch was asked for
    terminal_note: str = ""
    checks: list[dict] = field(default_factory=list)   # final evidence: {name, value, ok: True|False|None}

    @property
    def label(self) -> str:
        return self.account.nickname

    @property
    def active(self) -> bool:
        return self.state not in TERMINAL


class SwitchEngine:
    def __init__(self, platform, registry: AccountRegistry, settings: Settings, sessions, logins,
                 journal: Journal, notifier=None,
                 on_change: Callable[[Operation], None] | None = None, clock: Callable[[], float] = time.monotonic,
                 terminal=None):
        self.platform = platform
        self.registry = registry
        self.settings = settings
        self.sessions = sessions          # services.session_sync.SessionSync
        self.logins = logins              # services.logins.LoginStore
        self.terminal = terminal          # services.terminal.TerminalLogins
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
        running = self.platform.code_sessions() if self.settings.get("warn_active_work") else 0
        saved = self.logins.saved(acct.account_uuid)
        msg = "Claude Desktop will be closed and reopened."
        if not saved:
            msg += f" {acct.nickname} has no valid saved login. Don't sign out yourself: sign in when it reopens, then it is kept."
        if running:
            msg += (f" {running} Claude Code session{'s are' if running != 1 else ' is'} open in it and will stop: "
                    "finish or save any work you want to continue first.")
        terminal_msg = self._terminal_preview()
        self._enter(State.PREPARING, msg + terminal_msg)
        if self.settings.get("confirm_before_switch") and (running or not saved or terminal_msg):
            self.op.needs = "confirm_start"
            self._changed()
        else:
            self.confirm()
        return True, msg

    def confirm(self) -> None:
        if self.busy and self.op.state == State.PREPARING:
            self.op.needs = None
            self._notify("switch_started", f"Switching to {self.op.label}", "")
            self._enter(State.CLOSING_DESKTOP, "Closing Claude Desktop…")
            self._tick_closing()

    def cancel(self) -> bool:
        if not self.busy:
            return False
        op = self.op
        op.recovery = self._where()
        if (op.closed_by_us or op.switched) and self.platform.desktop_status().running is False:
            op.recovery += " Claude Desktop was closed by the switch: open it again yourself."
        self._enter(State.CANCELLED, f"Switch to {op.label} cancelled at: {LABELS[op.state]}.")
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
                State.PREPARING: self._tick_preparing,
                State.WAITING_FOR_SIGN_IN: self._tick_waiting,
                State.CLOSING_DESKTOP: self._tick_closing,
                State.SYNCHRONIZING: self._tick_sync,
                State.RESTARTING_DESKTOP: self._tick_restarting,
                State.FINAL_VERIFICATION: self._tick_final,
            }[self.op.state]()
        except Exception as e:  # a bug must stop the switch visibly, never leave it half-done in silence
            log.exception("switch engine error")
            self._fail(f"Unexpected error: {e}", f"See the log folder. {self._where()}")

    # ---------------------------------------------------------------- states
    def _tick_preparing(self):
        """Signing out by hand before Continue ends the login that the switch would have kept: say so."""
        op = self.op
        ident = self.platform.active_identity()
        now = ident.account_uuid if ident else None
        if not op.from_uuid or now == op.from_uuid:
            return
        msg = (f"You signed out of {self._name(op.from_uuid)} yourself, so its login is not kept: you will sign in to it "
               "once more next time. ")
        msg += (f"Press Continue to finish the switch to {op.label}." if now == op.account.account_uuid
                else f"Press Continue, then sign in as {op.label} when Claude Desktop reopens.")
        if msg != op.message:
            op.message = msg
            self._changed()

    def _tick_waiting(self):
        op = self.op
        if not op.sign_in_asked and self._elapsed() < SETTLE_S:
            return
        ident = self.platform.active_identity()
        if ident is not None and ident.account_uuid == op.account.account_uuid:
            return self._enter(State.FINAL_VERIFICATION, "Checking what Claude Desktop reports…")
        if self._elapsed() > self.settings.get("sign_in_timeout_s"):
            return self._fail("Timed out waiting for sign-in.", self._where())
        if ident is None:
            msg = f"In Claude Desktop, sign in as {op.label}. The login is kept for next time."
        else:
            msg = f"That is {self._name(ident.account_uuid)}, not {op.label}. Sign out and sign in as {op.label}."
        if not op.sign_in_asked:
            op.sign_in_asked = True
            self._notify("auth_required", f"Sign in as {op.label}", "Claude Desktop has no valid login for this account.")
        if msg != op.message:
            op.message = msg
            self._changed()

    def _tick_closing(self):
        op = self.op
        st = self.platform.desktop_status()
        if st.running is False:
            self._enter(State.SYNCHRONIZING, "Claude Desktop is closed. Switching account and sessions…")
            return self._tick_sync()
        if st.running is None:
            return self._fail(f"Cannot tell whether Claude Desktop is running ({st.detail}).",
                              "Close Claude Desktop yourself, then start the switch again. Nothing was changed.")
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
                                  "Close Claude Desktop yourself, then start the switch again. Nothing was changed.")
        if op.needs is None and self._elapsed() > self.settings.get("graceful_timeout_s"):
            op.needs = "confirm_force"
            op.message = (f"Claude Desktop hasn't closed after {self.settings.get('graceful_timeout_s')} s. "
                          "Wait longer, close it yourself, or force close it.")
            self._changed()

    def _tick_sync(self):
        op = self.op
        st = self.platform.desktop_status()
        if st.running is not False:
            return self._fail("Claude Desktop is open again, so the account can't be switched safely.",
                              "Nothing was changed. Close Claude Desktop and start the switch again.")
        if (self._terminal_on() and self._elapsed() < TERMINAL_WAIT_S
                and self.platform.terminal_sessions() > op.terminal_open):
            return
        if not self.settings.get("sync_sessions"):
            op.sync = SyncResult("skipped", reason="turned off in settings")
        elif (into := self._target_identity()) is None:
            op.sync = SyncResult("skipped", reason=f"the organization of {op.label} is known only after signing in")
        else:
            # shortcut: runs in the UI thread; sync takes about a second. Move to a worker if it grows.
            data = self.platform.claude_data_dir()
            preview = self.sessions.sync(data, dry_run=True, op_id=op.id, into=into)
            if preview.status in ("skipped", "failed"):
                op.sync = preview
            elif preview.would_copy + preview.would_change == 0:
                op.sync = SyncResult("done", copied=0)
            else:
                op.message = f"Synchronizing {preview.would_copy + preview.would_change} sessions…"
                self._changed()
                op.sync = self.sessions.sync(data, dry_run=False, op_id=op.id, note=f"Before syncing into {op.label}",
                                             into=into)
        if (op.sync.status == "failed" and op.sync.error_code == "desktop_running"
                and self._elapsed() < SYNC_EXIT_WAIT_S):
            op.sync = None
            op.message = "Waiting for Claude Desktop to finish exiting…"
            self._changed()
            return  # retried on the next tick
        if op.sync.status == "failed":
            backup = f" Backup: {op.sync.backup}." if op.sync.backup else ""
            return self._fail(f"Session sync failed: {op.sync.reason}",
                              f"{self._where()} Session history in ~/.claude is untouched.{backup} "
                              "Open Claude Desktop yourself. The log (tray > Open log folder) has the details.")
        if op.sync.status == "skipped":
            op.warnings.append(f"Session sync skipped: {op.sync.reason}")
        elif op.sync.status == "done":
            self._notify("sync_completed", op.sync.summary(), op.sync.backup and f"Backup: {op.sync.backup}" or "")
        try:
            self.logins.activate(op.account.account_uuid)
        except (OSError, NotImplementedError) as e:
            return self._fail(f"Could not switch the account folder: {e}",
                              f"{self._where()} Open Claude Desktop yourself.")
        op.switched = True
        self._switch_terminal()
        self._enter(State.RESTARTING_DESKTOP, op.sync.summary() + f".{op.terminal_note} Restarting Claude Desktop…")
        self._start_desktop()

    def _start_desktop(self):
        if not self.settings.get("open_desktop_after_switch"):
            return self._inconclusive("Claude Desktop was not reopened (turned off in settings).")
        try:
            self.platform.launch_desktop(self._desktop_command())
        except (OSError, NotImplementedError) as e:
            self._fail(f"Could not start Claude Desktop: {e}",
                       f"{self._where()} Start Claude Desktop yourself.")

    def _tick_restarting(self):
        if self.platform.desktop_status().running:
            return self._enter(State.WAITING_FOR_SIGN_IN, "Claude Desktop is running. Checking the sign-in…")
        if self._elapsed() > self.settings.get("launch_timeout_s"):
            self._fail(f"Claude Desktop did not start within {self.settings.get('launch_timeout_s')} s.",
                       f"{self._where()} Start Claude Desktop yourself.")

    def _tick_final(self):
        op = self.op
        ident = self.platform.active_identity()
        v = verify(op.account, ident)
        if not v.ok:
            return self._fail(f"Final check failed: {v.reason}.", self._where())
        if self.platform.desktop_status().running is not True:
            return self._fail("Claude Desktop stopped running after the restart.",
                              f"{self._where()} Open Claude Desktop yourself.")
        op.checks = [
            {"name": "Process", "value": "Claude Desktop is running", "ok": True},
            {"name": "Account", "value": op.label, "ok": True},
            {"name": "Sign-in", "value": "signed in, reported by Claude Desktop" if ident.signed_in
             else "not reported by this version of Claude Desktop", "ok": ident.signed_in},
        ]
        self.journal.append(op.id, State.FINAL_VERIFICATION.value, target=op.label, evidence=op.checks)
        a = self.registry.mark_seen(ident.account_uuid, ident.org_uuid)
        if a is not None:
            a.last_used_at = now_iso()
            self.registry.save()
        if not ident.signed_in:
            return self._inconclusive("Claude Desktop doesn't say whether it is signed in.")
        self._enter(State.COMPLETED, f"Signed in as {op.label}. {op.sync.summary()}.{op.terminal_note}")
        self._notify("switch_completed", f"Switched to {op.label}", op.sync.summary())

    def _inconclusive(self, why: str):
        op = self.op
        op.recovery = f"Look at Claude Desktop. If it shows a login screen, sign in as {op.label}."
        self._enter(State.INCONCLUSIVE, f"{why} The account was switched, but sign-in as {op.label} is not confirmed.")
        self._notify("switch_completed", f"Switch to {op.label} not confirmed", "Check Claude Desktop yourself.", "warning")

    # ---------------------------------------------------------------- Claude Code outside Desktop
    def _terminal_on(self) -> bool:
        return self.terminal is not None and self.settings.get("switch_terminal")

    def _terminal_preview(self) -> str:
        """What the user must know before the terminal login is switched too; "" if nothing."""
        op, uuid = self.op, self.op.account.account_uuid
        if not self._terminal_on() or (here := self.terminal.account()) == uuid:
            return ""
        op.terminal_open = self.platform.terminal_sessions()
        if not (here or self.terminal.saved(uuid)):
            return ""
        if op.terminal_open:
            n = op.terminal_open
            return (f" {n} Claude session{'s are' if n != 1 else ' is'} open in a terminal or VS Code: close "
                    f"{'them' if n != 1 else 'it'} before you press Continue, or that login is not switched.")
        if not self.terminal.saved(uuid):
            return (f" The terminal and VS Code have no saved login for {op.label}: run claude there and sign in once. "
                    f"The login of {self._name(here)} is kept.")
        return ""

    def _switch_terminal(self):
        """Never fails the switch: Desktop's account is already in place."""
        op = self.op
        if not self._terminal_on():
            return
        here = self.terminal.account()
        stays = f"The terminal and VS Code stay on {self._name(here)}" if here else "The terminal login was not switched"
        try:
            if (here != op.account.account_uuid and (here or self.terminal.saved(op.account.account_uuid))
                    and self.platform.terminal_sessions()):
                op.warnings.append(f"{stays}: a Claude session is open there. Close it before the next switch.")
                return
            result = self.terminal.activate(op.account.account_uuid)
        except OSError as e:
            log.warning("switch %s: terminal login: %s", op.id[:8], e)
            op.warnings.append(f"{stays}: {e}.")
            return
        log.info("switch %s: terminal login: %s", op.id[:8], result)
        if result == "switched":
            op.terminal_note = " Terminal and VS Code switched too."
        elif result == "signed_out":
            op.warnings.append(f"Terminal and VS Code: run claude in a terminal and sign in as {op.label} once. "
                               "After that this login switches too.")

    # ---------------------------------------------------------------- helpers
    def _elapsed(self) -> float:
        return self.clock() - self.op.entered

    def _desktop_command(self) -> list[str] | None:
        cmd = self.settings.get("desktop_command").strip()
        return cmd.split() if cmd else None  # shortcut: no quoting support; use a path without spaces

    def _name(self, account_uuid: str) -> str:
        a = self.registry.by_uuid(account_uuid)
        return a.nickname if a else f"account {account_uuid[:8]}"

    def _where(self) -> str:
        """Which account Claude Desktop is on now, for recovery texts."""
        op = self.op
        if not op.switched:
            return f"Claude Desktop is still on {self._name(op.from_uuid) if op.from_uuid else 'the same login'}."
        back = f" To go back, switch to {self._name(op.from_uuid)}: its login is kept." if op.from_uuid else ""
        return f"Claude Desktop is now set to {op.label}.{back}"

    def _target_identity(self) -> Identity | None:
        """The account and organization whose session list to fill: what its own folder says, else the registry."""
        a = self.op.account
        saved = self.logins.identity(a.account_uuid)
        org = (saved and saved.org_uuid) or a.org_uuid
        return Identity(a.account_uuid, org) if org else None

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
            recovery = "Check which account Claude Desktop shows. Every saved login is kept."
            if stage in DESKTOP_MAYBE_CLOSED:
                recovery += (" Claude Desktop may still be closed: open it. If sync had started, a backup is on "
                             "the Backups page.")
            self.journal.append(r["op"], State.FAILED.value, target=r.get("target"), target_uuid=r.get("target_uuid"),
                                message="Interrupted: the app stopped during the switch.", failed_stage=stage.value,
                                recovery=recovery)
            log.warning("switch %s was interrupted at %s", r["op"][:8], stage.value)
            found.append({"target": r.get("target"), "stage": stage, "recovery": recovery})
        if found and self.platform.desktop_status().running is False:
            try:
                self.logins.heal()
                active = self.platform.active_identity()
                if self._terminal_on() and active and not self.terminal.account() and not self.platform.terminal_sessions():
                    self.terminal.activate(active.account_uuid)
            except OSError:
                log.exception("could not bring shared items back")
        return found
