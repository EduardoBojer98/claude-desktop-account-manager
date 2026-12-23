"""Entry point: wires the services to the tray. Event-driven: file watches, a debounce, and one slow safety tick."""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import time
from dataclasses import asdict
from pathlib import Path

from switcher import APP_NAME, __version__
from switcher.core import logs
from switcher.core.detection import AccountDetector
from switcher.core.journal import Journal
from switcher.core.registry import AccountRegistry
from switcher.core.settings import CHOICES, Settings
from switcher.platform import Platform, current
from switcher.services.backups import BackupStore
from switcher.services.logins import LoginStore
from switcher.services.session_sync import SessionSync
from switcher.services.terminal import TerminalLogins
from switcher.services.usage import Usage, per_account

log = logging.getLogger("switcher")
REPO_LAUNCHER = Path(__file__).resolve().parents[2] / "bin" / "claude-desktop-account-manager"


class Services:
    """Everything except Qt. Also used by --status, so it can run without a display."""

    def __init__(self, platform: Platform, config_dir: Path | None = None):
        self.platform = platform
        self.config_dir = config_dir or platform.app_config_dir()
        self.settings = Settings(self.config_dir / "settings.json")
        self.registry = AccountRegistry(self.config_dir / "accounts.json")
        self.detector = AccountDetector(platform, self.registry)
        self.backup_dir = self.config_dir / "backups"
        self.backups = BackupStore(self.backup_dir)
        self.sessions = SessionSync(self.backups, lambda: platform.desktop_status().running)
        self.logins = LoginStore(platform)
        self.terminal = TerminalLogins(platform)
        self.journal = Journal(self.config_dir / "journal.jsonl")

    def usage(self) -> dict[str, Usage]:
        data = self.platform.claude_data_dir()
        return per_account(self.registry.accounts, [data, *self.logins.folders()]) if data else {}


def desktop_cmd(svc: Services) -> list[str] | None:
    cmd = svc.settings.get("desktop_command").strip()
    return cmd.split() if cmd else None


def launcher_command() -> list[str]:
    """How start-at-login runs this app: the AppImage file, the frozen executable, the installed link, or Python."""
    if os.environ.get("APPIMAGE"):           # set by the AppImage runtime; sys.executable is inside a temporary mount
        return [os.environ["APPIMAGE"]]
    if getattr(sys, "frozen", False):        # PyInstaller build
        return [sys.executable]
    installed = shutil.which("claude-desktop-account-manager")
    if installed:
        return [str(Path(installed).absolute())]  # the link, not its target: survives moving the checkout
    if REPO_LAUNCHER.is_file():
        return [str(REPO_LAUNCHER)]
    return [sys.executable, "-m", "switcher"]


def status_dict(svc: Services) -> dict:
    s = svc.detector.snapshot()
    return {
        "version": __version__,
        "platform": svc.platform.name,
        "desktop": asdict(s.desktop),
        "active": asdict(s.active) if s.active else None,
        "terminal_account": (svc.terminal.account() or "")[:8] or None,
        "accounts": [{"label": v.label, "uuid": v.short_uuid, "state": v.state, "sessions": v.session_count,
                      "saved_login": bool(v.account_uuid and svc.logins.saved(v.account_uuid))}
                     for v in s.views],
        "problems": list(s.problems),
        "inside_desktop": svc.platform.runs_inside_desktop(),  # True = switching is refused from this instance
        "session_sync": svc.settings.get("sync_sessions"),
        "capabilities": {k: asdict(v) for k, v in svc.platform.capabilities().items()},
    }


def status_json(svc: Services) -> str:
    return json.dumps(status_dict(svc), indent=2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="claude-desktop-account-manager")
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--status", action="store_true", help="print detection results as JSON and exit (no GUI)")
    ap.add_argument("--hidden", action="store_true", help="start in the tray without opening the window")
    ap.add_argument("--page", choices=PAGES, help="open the window on this page (also in a running instance)")
    ap.add_argument("--switch", metavar="NAME", help="switch Claude Desktop to this account (profile name or email); "
                                                     "for a keyboard shortcut or a script")
    ap.add_argument("--running", action="store_true", help="exit 0 if an instance is running, 3 if not")
    ap.add_argument("--quit", action="store_true", help="ask a running instance to quit (a switch in progress is "
                                                         "cancelled and recorded); exit 3 if none runs")
    ap.add_argument("--install-desktop-entry", action="store_true",
                    help="AppImage only: add Claude Desktop Account Manager to your application menu")
    ap.add_argument("--remove-desktop-entry", action="store_true", help="remove the entry added by the option above")
    ap.add_argument("--replace", action="store_true", help="with --install-desktop-entry: replace an existing entry")
    ap.add_argument("--check-updates", action="store_true",
                    help="look for a newer release on GitHub, print the result as JSON and exit")
    ap.add_argument("--after-update", type=int, metavar="PID", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.check_updates:
        from switcher.services import updater
        r = updater.check(__version__)
        print(json.dumps({"state": r.state, "message": r.message, "current": r.current,
                          "latest": r.release.version if r.release else None,
                          "appimage": r.release.appimage.name if r.release and r.release.appimage else None},
                         indent=2))
        return 1 if r.state == "failed" else 0
    if a.after_update:
        wait_for_exit(a.after_update)
    if a.install_desktop_entry or a.remove_desktop_entry:
        from switcher.platform import desktop_entry
        if a.remove_desktop_entry:
            print(desktop_entry.remove())
            return 0
        if not os.environ.get("APPIMAGE"):
            print("--install-desktop-entry is for the AppImage; the source install adds its own menu entry.")
            return 2
        try:
            print(desktop_entry.install(os.environ["APPIMAGE"], os.environ.get("APPDIR"), a.replace))
        except (OSError, ValueError) as e:
            print(f"Nothing changed: {e}")
            return 1
        return 0
    if a.running or a.quit:
        from PySide6.QtCore import QCoreApplication
        qapp = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])   # the socket needs one
        sent = send_to_instance("quit" if a.quit else "ping")
        qapp.processEvents()
        return 0 if sent else 3

    svc = Services(current())
    logs.setup(svc.config_dir / "logs", svc.settings.get("debug_logging"), svc.settings.get("log_retention"))
    if a.status:
        print(status_json(svc))
        return 0
    return run_gui(svc, hidden=a.hidden or bool(a.switch), page=a.page, switch=a.switch)


SOCKET = f"claude-desktop-account-manager-{os.getuid() if hasattr(os, 'getuid') else os.getlogin()}"


PAGES = CHOICES["last_page"]


def wait_for_exit(pid: int, seconds: float = 20) -> None:
    """After an update: let the old version close (and free the single-instance socket) before starting."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            return
        time.sleep(0.2)


def send_to_instance(message: str, name: str = SOCKET) -> bool:
    """True if an instance of this app is listening and took the message: "ping", "quit", "show [page]", "switch <name>"."""
    from PySide6.QtNetwork import QLocalSocket
    probe = QLocalSocket()
    probe.connectToServer(name)
    if not probe.waitForConnected(300):
        return False
    probe.write(message.encode() + b"\n")
    probe.flush()
    probe.waitForBytesWritten(300)
    probe.disconnectFromServer()
    return True


def ask_running_instance(name: str = SOCKET, page: str | None = None) -> bool:
    """True if another instance is running; it is asked to show its window."""
    return send_to_instance(f"show {page}" if page else "show", name)


def pidfile() -> Path:
    """Lets the uninstaller find this app without matching process names."""
    run = os.environ.get("XDG_RUNTIME_DIR")
    return Path(run) / "claude-desktop-account-manager.pid" if run else Path.home() / ".cache" / "claude-desktop-account-manager.pid"


def write_pidfile(path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(f"{os.getpid()}\n")
    except OSError as e:
        log.warning("could not write %s: %s", path, e)


def remove_pidfile(path: Path) -> None:
    try:
        if path.read_text().strip() == str(os.getpid()):
            path.unlink()
    except OSError:
        pass


def listen(name: str, on_show, on_quit=lambda: None, on_switch=lambda name: None):
    """Accept "show [page]", "switch <name>" and "quit" from later launches (menu launcher, terminal, key binding)."""
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)

    def accept():
        conn = server.nextPendingConnection()
        if conn is None:
            return

        def read():
            cmd, _, arg = bytes(conn.readAll()).decode(errors="replace").strip().partition(" ")
            if cmd == "show":
                on_show(arg if arg in PAGES else None)
            elif cmd == "switch":
                on_switch(arg)
            elif cmd == "quit":
                on_quit()
            conn.disconnectFromServer()
        conn.readyRead.connect(read)
        conn.disconnected.connect(conn.deleteLater)
    server.newConnection.connect(accept)
    return server


def load_fonts(folder: Path):
    """Bundled Inter and Noto Sans Mono, so the window looks the same without them installed."""
    from PySide6.QtGui import QFont, QFontDatabase
    for f in folder.glob("*.ttf"):
        if QFontDatabase.addApplicationFont(str(f)) < 0:
            log.warning("could not load font %s", f.name)
    families = QFontDatabase.families()
    font = QFont(next((f for f in ("Inter", "Inter Variable") if f in families), QFont().family()))
    font.setPixelSize(13)
    return font


def run_gui(svc: Services, hidden: bool = False, page: str | None = None, switch: str | None = None) -> int:
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    from .controller import Controller

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)   # the tray item title; paths and the Wayland app id use their own names
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName("claude-desktop-account-manager")
    ui = Path(__file__).resolve().parent
    app.setWindowIcon(QIcon(str(ui / "qml" / "images" / "app-icon.svg")))
    app.setQuitOnLastWindowClosed(False)
    app.setFont(load_fonts(ui / "fonts"))

    if switch and send_to_instance(f"switch {switch}"):
        return 0
    if ask_running_instance(page=page):
        print("claude-desktop-account-manager is already running: showing its window", file=sys.stderr)
        return 0

    want_tray = svc.settings.get("tray_enabled")
    # At login the bar may start after us: wait up to a minute for a tray host, only when we need one now.
    waited = 0
    while want_tray and hidden and not QSystemTrayIcon.isSystemTrayAvailable() and waited < 60:
        app.processEvents()
        time.sleep(1)
        waited += 1

    c = Controller(svc, app.quit, launcher_command)
    server = listen(SOCKET, lambda p=None: c.show_window(p), lambda: QTimer.singleShot(0, c.quit),
                    lambda name: QTimer.singleShot(0, lambda: c.switch_to(name)))
    pid_path = pidfile()
    write_pidfile(pid_path)
    c.refresh()
    if c.tray_usable():
        c.tray.show()
    elif want_tray:
        log.warning("no system tray host found: running with the window only")
    # Without a tray the window is the only way in, so it always opens.
    if not c.tray_usable() or page or (not hidden and svc.settings.get("show_window_on_startup")):
        c.show_window(page)
    if switch:
        QTimer.singleShot(0, lambda: c.switch_to(switch))
    log.info("started %s on %s", __version__, svc.platform.name)
    rc = app.exec()
    server.close()
    remove_pidfile(pid_path)
    c.shutdown()
    app.processEvents()
    return rc
