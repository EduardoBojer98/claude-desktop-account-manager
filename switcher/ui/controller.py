"""Wires services to the tray and the main window, and owns the app lifecycle.

Event-driven: file watches with a debounce, a 500 ms tick only while a switch runs, and one slow safety tick.
"""
from __future__ import annotations

import logging
from typing import Callable

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QSystemTrayIcon

from switcher.core import logs
from switcher.core.engine import LABELS, TERMINAL, State, SwitchEngine
from switcher.services.notifications import Notifier

from .backend import Backend, fmt_epoch
from .dialogs import SwitchProgressWindow
from .tray import Tray
from .updates import Updates

log = logging.getLogger("switcher")
DONE_CLOSE_MS = 3000
TRAY_FG = {"light": "#E8E8E8", "dark": "#1B1C1E"}   # glyph colour for dark / light bars


class Controller(QObject):
    def __init__(self, svc, quit_app: Callable[[], None], launcher: Callable[[], list[str]],
                 tray_available: Callable[[], bool] = QSystemTrayIcon.isSystemTrayAvailable,
                 start_update_timers: bool = True):
        super().__init__()
        self.svc, self.quit_app, self.launcher, self.tray_available = svc, quit_app, launcher, tray_available
        self.tray = Tray(TRAY_FG[svc.settings.get("tray_icon_color")])
        self.notifier = Notifier(svc.settings, self.tray.message)
        self.window = None
        self.progress = None
        self.last_active, self.first = None, True
        self.watcher = QFileSystemWatcher(self)
        self.debounce = QTimer(self, singleShot=True, interval=400)
        self.debounce.timeout.connect(self.refresh)
        if svc.platform.take_old_autostart():   # keeps start at login on across the rename
            self.set_autostart(True)
        self.watcher.fileChanged.connect(lambda *_: (self.debounce.start(), self.tick_engine()))
        self.watcher.directoryChanged.connect(lambda *_: (self.debounce.start(), self.tick_engine()))
        self.engine = SwitchEngine(svc.platform, svc.registry, svc.settings, svc.sessions, svc.logins, svc.journal, self.notifier,
                                   on_change=self.on_switch_change, terminal=svc.terminal)
        self.updates = Updates(svc.settings, svc.config_dir, start_timers=start_update_timers)
        self.backend = Backend(svc, self.engine, self)
        self.updates.changed.connect(self.backend.updateChanged)
        self.switch_timer = QTimer(self, interval=500)
        self.switch_timer.timeout.connect(self.tick_engine)
        # A crash leaves the lock file behind and changes nothing on disk: one slow check catches it.
        self.tick = QTimer(self, interval=60_000)
        self.tick.timeout.connect(self.refresh)
        self.tick.start()
        t = self.tray
        t.account_clicked.connect(self.on_account)
        t.refresh_requested.connect(lambda: self.refresh(force=True))
        t.autostart_toggled.connect(lambda on: (self.set_autostart(on), self.refresh(force=True)))
        t.open_logs.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(svc.config_dir / "logs"))))
        t.quit_requested.connect(self.request_quit)
        t.show_progress.connect(self.show_progress)
        t.cancel_switch.connect(self.engine.cancel)
        t.open_window.connect(lambda: self.show_window())
        t.open_settings.connect(lambda: self.show_window("settings"))
        t.icon.activated.connect(self.on_tray_activated)
        for i in self.engine.interrupted:
            self.tray.message("warning", f"A switch to {i['target']} was interrupted",
                              f"It stopped at: {LABELS[i['stage']]}. {i['recovery']}")

    # ------------------------------------------------------------ state
    def tray_usable(self) -> bool:
        return bool(self.svc.settings.get("tray_enabled") and self.tray_available())

    def watch(self, renew: bool = False):
        """renew: a switch puts another folder at the same path, and a watch follows the old folder."""
        if renew and (old := self.watcher.files() + self.watcher.directories()):
            self.watcher.removePaths(old)
        want = [str(p) for p in self.svc.platform.watch_paths() if p.exists()]
        have = set(self.watcher.files()) | set(self.watcher.directories())
        missing = [p for p in want if p not in have]  # atomic replaces drop file watches
        if missing:
            self.watcher.addPaths(missing)

    def refresh(self, force: bool = False):
        svc = self.svc
        self.watch(renew=force)
        try:
            snap = svc.detector.snapshot()
        except Exception:  # detection must never take the app down
            log.exception("detection failed")
            self.tray.flash("error")
            return
        if force:
            self.tray._key = None
        autostart = None
        try:
            autostart = svc.platform.autostart_enabled()
        except NotImplementedError:
            pass
        op = self.engine.op
        switching = f"{op.label}: {LABELS[op.state]}" if self.engine.busy else None
        s = svc.settings
        colors = {a.id: svc.registry.color_of(a) for a in svc.registry.accounts}
        sync = "Synced after each switch, after a backup" if s.get("sync_sessions") else "Sync turned off"
        used = svc.usage()
        usage = "\n".join(f"{a.nickname}: {used[a.id].short()} ({fmt_epoch(used[a.id].at)})"
                          for a in svc.registry.accounts if a.id in used) or "Nothing recorded by Claude Desktop yet"
        self.tray.render(snap, sync, usage, autostart, switching,
                         show_info=s.get("tray_show_account_info"), tooltip_account=s.get("tray_tooltip_account"),
                         colors=colors)
        self.backend.update(snap)
        active = snap.active.account_uuid if snap.active else None
        if not self.first and active != self.last_active and snap.active_view is not None:
            v = snap.active_view
            label = v.label if v.account else f"unnamed {v.short_uuid}"
            self.notifier.notify("account_changed", "Claude account changed", f"Claude Desktop now reports: {label}")
        if active != self.last_active:
            log.info("active account: %s", active[:8] if active else None)
        self.last_active, self.first = active, False

    # ------------------------------------------------------------ window
    def show_window(self, page: str | None = None):
        if self.window is None:
            from .main_window import MainWindow
            try:
                self.window = MainWindow(self.backend, self.svc.settings)
            except RuntimeError:
                log.exception("main window")
                self.tray.message("error", "Could not open the window", "See the log folder.")
                return None
            self.refresh(force=True)
        self.window.show(page or (None if self.window.shown_once else self.backend.start_page()))
        return self.window

    def shutdown(self):
        """Release QML before the Python objects it binds to, so nothing evaluates against a dead backend."""
        from PySide6.QtCore import QCoreApplication, QEvent
        for holder in (self.window, self.progress):
            if holder is None:
                continue
            for root in holder.engine.rootObjects():
                root.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            holder.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.window = self.progress = None

    def hide_window(self):
        if self.window is not None:
            self.window.hide()

    def on_tray_activated(self, reason):
        # Left click (Trigger) and double click open or restore; right click opens the menu natively.
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def on_account(self, v):
        """Tray click on an account."""
        self.refresh(force=True)   # undo the radio check the click made; state comes from detection only
        if v.state == "active" and v.account is not None:
            return
        if v.account is None:
            if self.show_window("accounts"):
                self.backend.request.emit("name", v.key)
            return
        self._start(v.account)

    def switch_to(self, name: str):
        """--switch NAME: a profile name or its email label."""
        want = name.strip().casefold()
        a = next((a for a in self.svc.registry.accounts if want in (a.nickname.casefold(), (a.email or "").casefold())), None)
        if a is None:
            self.tray.message("warning", "Switch account", f"No profile is called {name!r}.")
        else:
            self._start(a)

    def _start(self, account):
        ok, msg = self.engine.start(account.id)
        if not ok:
            self.tray.message("info", f"Switch to {account.nickname}", msg)

    # ------------------------------------------------------------ switching
    def tick_engine(self):
        if self.engine.busy:
            self.engine.tick()

    def show_progress(self):
        if self.progress is not None:
            self.progress.show()

    def close_progress(self, op):
        """A switch that went well needs no click; anything else stays on screen."""
        if self.progress is not None and self.engine.op is op:
            self.progress.close()

    def on_switch_change(self, op):
        s = self.svc.settings
        if self.progress is None:
            try:
                self.progress = SwitchProgressWindow(self.on_progress_action, s.get("theme"))
            except RuntimeError:
                log.exception("progress window")
        if self.progress is not None:
            self.progress.update(op, self.svc.platform.desktop_status().running is False,
                                 allow_force=s.get("allow_force_close"))
            if op.state == State.PREPARING:
                self.progress.show()
        busy = op.state not in TERMINAL
        self.tray.set_switching(busy)
        if busy and not self.switch_timer.isActive():
            self.switch_timer.start()
        if not busy:
            self.switch_timer.stop()
            if op.state == State.COMPLETED and not op.warnings:
                QTimer.singleShot(DONE_CLOSE_MS, lambda: self.close_progress(op))
            self.tray.flash("success" if op.state == State.COMPLETED else "error"
                            if op.state == State.FAILED else "warning")
        QTimer.singleShot(0, lambda: self.refresh(force=True))  # never re-enter the engine from its callback

    def on_progress_action(self, name):
        e = self.engine
        if name == "confirm":
            e.confirm()
        elif name == "cancel":
            e.cancel()
        elif name == "wait":
            e.wait_longer()
        elif name == "force" and self.svc.settings.get("allow_force_close"):
            e.force_close(confirmed=True)   # reachable only through the two-step button in the window
        elif name == "open_desktop":
            from .app import desktop_cmd
            try:
                self.svc.platform.launch_desktop(desktop_cmd(self.svc))
            except (OSError, NotImplementedError) as err:
                self.tray.message("error", "Could not open Claude Desktop", str(err))
            if self.progress:
                self.progress.close()
        elif name == "close" and self.progress:
            self.progress.close()

    # ------------------------------------------------------------ settings side effects
    def setting_changed(self, key: str):
        svc, s = self.svc, self.svc.settings
        if key in ("debug_logging", "log_retention"):
            logs.apply(s.get("debug_logging"), s.get("log_retention"))
        elif key == "theme" and self.progress is not None:
            self.progress.window.setProperty("themeMode", s.get("theme"))
        elif key == "tray_icon_color":
            self.tray.set_color(TRAY_FG[s.get("tray_icon_color")])
        elif key == "tray_enabled":
            self.tray.icon.setVisible(self.tray_usable())
            if not self.tray_usable():
                self.show_window()   # never leave the app running with nothing on screen
        elif key == "launch_minimized":
            try:
                if svc.platform.autostart_enabled():
                    self.set_autostart(True)   # rewrite the entry with or without --hidden
            except NotImplementedError:
                pass
        self.refresh(force=True)

    def autostart_command(self) -> list[str]:
        cmd = self.launcher()
        return cmd + ["--hidden"] if self.svc.settings.get("launch_minimized") else cmd

    def set_autostart(self, enabled: bool) -> str:
        try:
            self.svc.platform.set_autostart(enabled, self.autostart_command())
            log.info("start at login %s", "on" if enabled else "off")
            return ""
        except NotImplementedError:
            return f"Start at login is not available on {self.svc.platform.name} yet."
        except OSError as e:
            self.tray.message("error", "Start at login", str(e))
            return f"Could not change start at login: {e}"

    # ------------------------------------------------------------ exit
    def request_quit(self):
        """Tray Quit, or closing the window when it doesn't hide to the tray."""
        if self.svc.settings.get("confirm_exit") and self.show_window():
            self.backend.request.emit("confirm_exit", self.engine.busy)
            return
        self.quit()

    def quit(self):
        if self.engine.busy:
            self.engine.cancel()   # recorded as cancelled, with recovery steps, instead of "interrupted"
        log.info("quit")
        self.quit_app()
