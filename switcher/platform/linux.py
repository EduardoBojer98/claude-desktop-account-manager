from __future__ import annotations

import ctypes
import os
import signal
import subprocess
import socket
from pathlib import Path

from switcher import APP_ID, OLD_APP_ID
from switcher.core.models import DesktopStatus
from switcher.core.storage import ensure_private_dir

from . import child_env
from .base import IMPLEMENTED, Capability, Platform

AUTOSTART_NAME = f"{APP_ID}.desktop"


def move_old_config(old: Path, new: Path) -> bool:
    """Moves the settings folder of a version before 0.2.0 to the new name, once. One rename in the same folder:
    nothing is copied, so nothing can be half-moved. Paths to it in the switch history are updated too."""
    if new.exists() or old.is_symlink() or not old.is_dir():
        return False
    os.rename(old, new)
    journal = new / "journal.jsonl"
    try:
        text = journal.read_text(encoding="utf-8")
    except OSError:
        return True
    if f"{old}/" in text:
        tmp = journal.with_name(".journal.jsonl.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text.replace(f"{old}/", f"{new}/"))
        os.replace(tmp, journal)
    return True


def _desktop_quote(arg: str) -> str:
    """Desktop Entry spec: double quotes only, with " ` $ \\ escaped; % doubled (field codes)."""
    arg = arg.replace("%", "%%")
    if arg and not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'):
        return arg
    return '"' + "".join("\\" + c if c in '"`$\\' else c for c in arg) + '"'


class LinuxPlatform(Platform):
    name = "linux"

    def __init__(self, home: Path | None = None, env: dict | None = None, proc: Path = Path("/proc"),
                 hostname: str | None = None):
        super().__init__(home)
        self.env = os.environ if env is None else env
        self.proc = proc
        self.hostname = hostname or socket.gethostname()
        self._children: list[subprocess.Popen] = []

    def _xdg_config(self) -> Path:
        v = self.env.get("XDG_CONFIG_HOME")
        return Path(v) if v and os.path.isabs(v) else self.home / ".config"

    def claude_data_dir(self) -> Path:
        return self._xdg_config() / "Claude"

    def app_config_dir(self) -> Path:
        new = self._xdg_config() / APP_ID
        move_old_config(self._xdg_config() / OLD_APP_ID, new)
        return ensure_private_dir(new)

    def desktop_status(self) -> DesktopStatus:
        """Chromium's SingletonLock -> '<host>-<pid>'. Can outlive a crash, so the pid must be a live claude-desktop."""
        self._reap()
        lock = self.claude_data_dir() / "SingletonLock"
        try:
            target = os.readlink(lock)
        except FileNotFoundError:
            return self._no_lock()
        except OSError as e:
            return DesktopStatus(None, None, f"cannot read the lock: {e.strerror}")
        host, _, pid_s = target.rpartition("-")
        if not pid_s.isdigit():
            return DesktopStatus(None, None, "unexpected lock format")
        if host != self.hostname:
            return DesktopStatus(None, None, f"lock belongs to another host ({host})")
        pid = int(pid_s)
        try:
            comm = (self.proc / str(pid) / "comm").read_text().strip()
        except OSError:
            return self._no_lock("stale lock")
        if comm != "claude-desktop":
            return self._no_lock("stale lock")
        return DesktopStatus(True, pid, "running")

    def _reap(self) -> None:
        """A Desktop we started stays in /proc as a zombie named claude-desktop until we collect its exit code."""
        self._children = [c for c in self._children if c.poll() is None]

    def _pids(self, name: str) -> list[int] | None:
        """Every process of ours with this name. None if /proc can't be read."""
        uid = os.getuid()
        pids = []
        try:
            entries = list(self.proc.iterdir())
        except OSError:
            return None
        for d in entries:
            if not d.name.isdigit():
                continue
            try:
                if (d / "comm").read_text().strip() == name and d.stat().st_uid == uid:
                    pids.append(int(d.name))
            except OSError:
                continue          # exited while we looked
        return pids

    def _no_lock(self, why: str = "") -> DesktopStatus:
        """No live lock. Desktop counts as closed only when none of its processes (helpers too) are left."""
        pids = self._pids("claude-desktop")   # main and helpers
        if pids is None:
            return DesktopStatus(None, None, "cannot list processes")
        if pids:
            return DesktopStatus(True, None, f"{len(pids)} Claude Desktop process(es) still running")
        return DesktopStatus(False, None, f"closed ({why})" if why else "closed")

    def runs_inside_desktop(self, pid: int | None = None) -> bool:
        """Descends from Claude Desktop, or shares its systemd scope (stopping the scope would kill us too)."""
        pid = os.getpid() if pid is None else pid
        st = self.desktop_status()
        if st.running and st.pid:
            try:
                mine = (self.proc / str(pid) / "cgroup").read_text().strip()
                theirs = (self.proc / str(st.pid) / "cgroup").read_text().strip()
                if mine == theirs and mine.rstrip("/").endswith(".scope"):
                    return True
            except OSError:
                pass
        return self._descends_from_desktop(pid)

    def _descends_from_desktop(self, pid: int) -> bool:
        for _ in range(64):  # bounded walk up the parent chain
            try:
                stat = (self.proc / str(pid) / "stat").read_text()
            except OSError:
                return False
            comm = stat[stat.index("(") + 1:stat.rindex(")")]
            if comm == "claude-desktop":
                return True
            pid = int(stat[stat.rindex(")") + 2:].split()[1])  # field 4: ppid
            if pid <= 1:
                return False
        return False

    def code_sessions(self) -> int:
        return sum(self._descends_from_desktop(p) for p in self._pids("claude") or [])

    def terminal_sessions(self) -> int:
        return sum(not self._descends_from_desktop(p) and not self._own_config_dir(p) for p in self._pids("claude") or [])

    def _own_config_dir(self, pid: int) -> bool:
        """True if this Claude Code uses another CLAUDE_CONFIG_DIR, so another login (or none, as with local models)."""
        try:
            env = (self.proc / str(pid) / "environ").read_bytes().split(b"\0")
        except OSError:
            return False
        v = next((os.fsdecode(e[18:]) for e in env if e.startswith(b"CLAUDE_CONFIG_DIR=")), "")
        return bool(v) and Path(v).resolve() != (self.home / ".claude").resolve()

    def exchange(self, a: Path, b: Path) -> None:
        libc = ctypes.CDLL(None, use_errno=True)
        at_fdcwd, rename_exchange = -100, 2
        if libc.renameat2(at_fdcwd, os.fsencode(a), at_fdcwd, os.fsencode(b), rename_exchange):
            e = ctypes.get_errno()
            raise OSError(e, os.strerror(e), str(a))

    def _signal(self, pid: int, sig: int) -> None:
        # Re-check right before signalling: the pid must still be Claude Desktop's main process (not reused).
        st = self.desktop_status()
        if not st.running or st.pid != pid:
            raise ProcessLookupError(f"process {pid} is no longer Claude Desktop")
        os.kill(pid, sig)

    def request_quit(self, pid: int) -> None:
        self._signal(pid, signal.SIGTERM)  # Electron runs its normal quit path on SIGTERM

    def force_quit(self, pid: int) -> None:
        self._signal(pid, signal.SIGKILL)

    def launch_desktop(self, command: list[str] | None = None) -> None:
        self._children.append(subprocess.Popen(
            command or ["claude-desktop"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True, env=child_env()))

    def _autostart_file(self) -> Path:
        return self._xdg_config() / "autostart" / AUTOSTART_NAME

    def autostart_enabled(self) -> bool:
        return self._autostart_file().is_file()

    def autostart_method(self) -> str:
        return f"XDG autostart ({self._autostart_file()})"

    def autostart_command(self) -> str | None:
        """The Exec= line of the autostart entry, or None."""
        try:
            for line in self._autostart_file().read_text(encoding="utf-8").splitlines():
                if line.startswith("Exec="):
                    return line[5:]
        except OSError:
            pass
        return None

    def take_old_autostart(self) -> bool:
        """Removes the entry written before 0.2.0; True if it was on, so the caller writes the new one."""
        old = self._xdg_config() / "autostart" / f"{OLD_APP_ID}.desktop"
        try:
            text = old.read_text(encoding="utf-8")
        except OSError:
            return False
        old.unlink()
        return "X-GNOME-Autostart-enabled=false" not in text and "\nHidden=true" not in text

    def set_autostart(self, enabled: bool, command: list[str]) -> None:
        f = self._autostart_file()
        if not enabled:
            f.unlink(missing_ok=True)
            return
        f.parent.mkdir(parents=True, exist_ok=True)
        exec_line = " ".join(_desktop_quote(c) for c in command)
        f.write_text("[Desktop Entry]\nType=Application\nName=Claude Desktop Account Manager\n"
                     "Comment=Tray utility for your Claude accounts\n"
                     f"Exec={exec_line}\nIcon={APP_ID}\nTerminal=false\n"
                     "X-GNOME-Autostart-enabled=true\n", encoding="utf-8")

    def capabilities(self) -> dict[str, Capability]:
        return {
            "desktop_detection": Capability(IMPLEMENTED, "SingletonLock + /proc"),
            "identity": Capability(IMPLEMENTED, "config.json lastKnownAccountUuid and windowSizeWasSignedIn"),
            "tray": Capability(IMPLEMENTED, "StatusNotifierItem via Qt"),
            "autostart": Capability(IMPLEMENTED, "XDG autostart (~/.config/autostart)"),
            "graceful_quit": Capability(IMPLEMENTED, "SIGTERM to the main pid"),
            "switching": Capability(IMPLEMENTED, "one data folder per account, exchanged while Desktop is closed"),
            "usage": Capability(IMPLEMENTED, "plan-usage-history.json, written by Claude Desktop"),
        }
