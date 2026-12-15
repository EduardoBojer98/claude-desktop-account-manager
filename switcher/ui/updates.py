"""Update checks for the window: network work runs in a thread, results come back as Qt signals.

Automatic checks: once a day while the app runs (first one a couple of minutes after start), never at startup itself.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QTimer, Signal

from switcher import __version__
from switcher.platform import child_env
from switcher.services import updater as U

log = logging.getLogger("switcher")
FIRST_CHECK_MS = 120_000
POLL_MS = 3_600_000          # look once an hour whether a day has passed since the last check


def running_appimage() -> Path | None:
    p = os.environ.get("APPIMAGE")
    return Path(p) if p and Path(p).is_file() else None


def downloads_folder() -> Path:
    d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    return Path(d) if d else Path.home() / "Downloads"


class Updates(QObject):
    changed = Signal()
    _finished = Signal(str, object)       # (job, result or exception), from the worker thread
    _progress = Signal(int, int)

    def __init__(self, settings, config_dir: Path, opener=None, clock=time.time, start_timers=True):
        super().__init__()
        self.settings, self.clock = settings, clock
        self.opener = opener or U.urllib.request.urlopen
        self.cache = U.Cache(config_dir / "update-check.json")
        self.version_check = U.version_of     # runs the verified download with --version
        self.result = self.cache.load()
        self.job = ""                      # checking, downloading, installing
        self.error = ""
        self.downloaded: Path | None = None
        self.installed = ""                # version installed and waiting for a restart
        self.done_bytes = 0
        self._finished.connect(self._on_finished)
        self._progress.connect(self._on_progress)
        self.timer = QTimer(self, interval=POLL_MS)
        self.timer.timeout.connect(self.maybe_check)
        if start_timers:
            QTimer.singleShot(FIRST_CHECK_MS, self.maybe_check)
            self.timer.start()

    # ------------------------------------------------------------ jobs
    def _run(self, job: str, fn) -> bool:
        if self.job:
            return False
        self.job, self.error = job, ""
        self.changed.emit()

        def work():
            try:
                out = fn()
            except Exception as e:       # reported in the window; never crashes the app
                out = e
            self._finished.emit(job, out)
        threading.Thread(target=work, name=f"update-{job}", daemon=True).start()
        return True

    def maybe_check(self):
        if self.settings.get("update_check") and U.due(self.result, self.clock()):
            self.check()

    def check(self) -> bool:
        pre = self.settings.get("update_prereleases")
        return self._run("checking", lambda: U.check(__version__, pre, self.opener, self.clock))

    def download(self) -> str:
        r = self.result.release if self.result and self.result.state == "available" else None
        if r is None:
            return "There is no update to download."
        if r.appimage is None:
            return "This release has no Linux AppImage: download it from the release page."
        folder = downloads_folder()
        self.done_bytes = 0
        self._run("downloading", lambda: U.download(r, folder, self.opener,
                                                    progress=lambda d, t: self._progress.emit(d, t)))
        return ""

    def install(self) -> str:
        target = running_appimage()
        if target is None:
            return "Duolune isn't running from an AppImage here, so install the update yourself (see the release page)."
        if self.downloaded is None:
            return "Download the update first."
        version = self.result.release.version
        self._run("installing", lambda: U.install(self.downloaded, target, version, self.version_check))
        return ""

    def restart(self) -> str:
        """Start the updated AppImage once this process has exited, then quit."""
        target = running_appimage()
        if target is None or not self.installed:
            return "Nothing to restart into."
        subprocess.Popen([str(target), "--after-update", str(os.getpid())], env=child_env(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
        return ""

    def _on_progress(self, done: int, total: int):
        self.done_bytes = done
        self.changed.emit()

    def _on_finished(self, job: str, out):
        self.job = ""
        if isinstance(out, Exception):
            self.error = str(out) if isinstance(out, U.UpdateError) else f"Something went wrong: {type(out).__name__}"
            log.warning("update %s failed: %s", job, self.error)
        elif job == "checking":
            self.result = out
            self.downloaded, self.installed = None, ""
            try:
                self.cache.save(out)
            except OSError as e:
                log.warning("could not save the update check: %s", e)
            log.info("update check: %s", out.state)
        elif job == "downloading":
            self.downloaded = out
            log.info("update downloaded and verified: %s", out)
        elif job == "installing":
            if out.ok:
                self.installed = self.result.release.version
            else:
                self.error = out.message
            log.info("update install: %s", out.message)
        self.changed.emit()

    # ------------------------------------------------------------ for QML
    def state(self) -> dict:
        r = self.result
        rel = r.release if r else None
        status = {"checking": "checking", "downloading": "downloading", "installing": "installing"}.get(self.job)
        if not status:
            if self.installed:
                status = "installed"
            elif self.error:
                status = "error"
            elif self.downloaded:
                status = "downloaded"
            else:
                status = r.state if r else "never"
        a = rel.appimage if rel else None
        return {
            "status": status,
            "current": __version__,
            "latest": rel.version if rel else "",
            "published": rel.published[:10] if rel else "",
            "notes": rel.notes if rel else "",
            "page": rel.page if rel else U.RELEASES_PAGE,
            "size": (f"{a.size / 1_000_000:.0f} MB" if a.size >= 10_000_000 else f"{a.size / 1_000_000:.1f} MB") if a else "",
            "hasAsset": bool(a and rel.checksum),
            "progress": (self.done_bytes / a.size) if a and self.job == "downloading" else 0,
            "message": self.error or (r.message if r else "Not checked yet."),
            "checked": time.strftime("%d %b, %H:%M", time.localtime(r.checked_at)) if r and r.checked_at else "",
            "downloaded": str(self.downloaded or ""),
            "appimage": running_appimage() is not None,
            "installed": self.installed,
            "frozen": bool(getattr(sys, "frozen", False)),
        }
