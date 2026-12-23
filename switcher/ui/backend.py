"""The window's view of the app: plain data for QML, and slots that call the services.

No business rules live here: the registry validates profiles, Settings validates values, the engine decides
about switching. Every slot returns "" on success or a message to show next to the control.
"""
from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from switcher import __version__
from switcher.core import history
from switcher.core.engine import LABELS
from switcher.core.registry import ICONS, PALETTE, RegistryError
from switcher.core.settings import CHOICES, DEFAULTS, LIMITS, NOTIFICATION_KINDS
from switcher.services import diagnostics, profile_io
from switcher.services.backups import KINDS, STORE, BackupError

log = logging.getLogger(__name__)

# What the app can see: the account and the signed-in flag Claude Desktop records. "confirmed" in a row means that
# flag is on: for the account in use, or for the saved login a switch would use.
STATE_LABELS = {"active": "Active in Desktop", "available": "Seen in Desktop", "unverified": "Not seen yet",
                "pending": "Pending verification", "unregistered": "Unnamed"}
PAGES = CHOICES["last_page"]


def fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        t = datetime.fromisoformat(iso).astimezone()
    except ValueError:
        return iso
    now = datetime.now().astimezone()
    if t.date() == now.date():
        return f"Today, {t:%H:%M}"
    return f"{t:%-d %b}, {t:%H:%M}" if t.year == now.year else f"{t:%-d %b %Y}, {t:%H:%M}"


def fmt_epoch(t: float) -> str:
    return fmt_time(datetime.fromtimestamp(t).astimezone().isoformat())


def fmt_duration(s) -> str:
    if not isinstance(s, (int, float)):
        return ""
    s = int(round(s))
    return f"{s} s" if s < 60 else f"{s // 60} min {s % 60} s" if s < 3600 else f"{s // 3600} h {s % 3600 // 60} min"


def fmt_size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n} {unit}" if unit == "bytes" else f"{n:.1f} {unit}".replace(".0 ", " ")
        n /= 1024


BACKUP_STATUS = {"verified": "Verified", "checked": "Checked (older format)", "incomplete": "Incomplete",
                 "corrupted": "Corrupted"}


def initials(name: str) -> str:
    parts = [p for p in name.split() if p[:1].isalnum()]
    return ("".join(p[0] for p in parts[:2]) or name[:1] or "?").upper()


class Backend(QObject):
    changed = Signal()
    settingsChanged = Signal()
    updateChanged = Signal()
    request = Signal(str, "QVariant")   # Python -> window: ("page", name) | ("edit", key) | ("confirm_exit", busy)

    def __init__(self, svc, engine, host):
        """host: the Controller (refresh, quit, start-at-login, tray updates)."""
        super().__init__()
        self.svc, self.engine, self.host = svc, engine, host
        self._snap = None
        self._data: dict = {}

    # ------------------------------------------------------------ data in
    def update(self, snap) -> None:
        """Called by the Controller after every detection refresh and switch change."""
        self._snap = snap
        svc, reg = self.svc, self.svc.registry
        hist = history.switches(svc.journal, reg)
        running = snap.desktop.running
        used = svc.usage()
        accounts, detected = [], []
        for v in snap.views:
            a = v.account
            state = v.state
            if a is not None and a.account_uuid is None:
                state = "pending"
            active_now = v.state == "active"
            saved = bool(v.account_uuid) and not active_now and svc.logins.saved(v.account_uuid)
            signed_in = active_now and bool(snap.active.signed_in)
            row = {
                "key": v.key, "id": a.id if a else "", "name": v.label if a else "Unnamed account",
                "description": a.description if a else "", "email": (a.email or "") if a else "",
                "emailSource": (a.email_source or "") if a else "",
                "color": reg.color_of(a) if a else "#6B6F76", "customColor": a.color if a else "",
                "icon": a.icon if a else "", "initials": initials(v.label) if a else "?",
                "uuid": v.account_uuid or "", "shortUuid": v.short_uuid if v.account_uuid else "",
                "orgUuid": (a.org_uuid or "") if a else (snap.active.org_uuid if v.state == "active" and snap.active else ""),
                "orgName": (a.org_name or "") if a else "", "plan": (a.plan or "") if a else "",
                "state": state,
                "stateLabel": "Last active" if state == "active" and running is False else STATE_LABELS[state],
                "active": v.state == "active",
                "signIn": ("Signed in, reported by Claude Desktop" if signed_in else "Not confirmed" if active_now
                           else "Saved: one-click switch" if saved else "No saved login: you sign in once"),
                "confirmed": signed_in or saved, "savedLogin": saved,
                "verified": bool(a and a.verified), "isDefault": bool(a and a.is_default),
                "sessions": v.session_count, "usage": used[a.id].short() if a and a.id in used else "",
                "lastActive": fmt_time(a.last_used_at or a.verified_at) if a else "",
                "seenAt": fmt_time(a.verified_at) if a else "", "addedAt": fmt_time(a.added_at) if a else "",
            }
            (accounts if a else detected).append(row)
        active = next((r for r in accounts + detected if r["active"]), None)
        pending = [r for r in accounts if r["state"] == "pending"]
        last_ok = history.last_success(hist)
        last_sync = history.last_sync(hist)
        desk = snap.desktop
        op = self.engine.op
        self._data = {
            "version": __version__, "platform": svc.platform.name,
            "desktop": "unknown" if desk.running is None else "running" if desk.running else "closed",
            "desktopDetail": desk.detail or "",
            "terminal": self._terminal(),
            "active": active, "accounts": accounts, "detected": detected,
            # Desktop is signed in to an account with no profile while profiles wait for one: offer to link
            "linkOffer": ({"uuid": active["uuid"], "shortUuid": active["shortUuid"]}
                          if active and not active["id"] and pending else None),
            "problems": list(snap.problems),
            "syncOn": svc.settings.get("sync_sessions"),
            "lastSwitch": ({"to": last_ok["to"], "when": fmt_time(last_ok["ended"])} if last_ok else None),
            "lastSync": ({"when": fmt_time(last_sync["ended"]), "summary": f"{last_sync['sync'].get('copied', 0)} sessions",
                          "backup": last_sync["sync"].get("backup") or ""}
                         if last_sync else None),
            "history": [self._history_row(h) for h in hist],
            "usage": [{"name": r["name"], "color": r["color"], "icon": r["icon"], "initials": r["initials"],
                       "active": r["active"], **self._usage_row(used.get(r["id"]))} for r in accounts],
            "busy": self.engine.busy,
            "switching": f"{op.label}: {LABELS[op.state]}" if self.engine.busy else "",
            "startup": self._startup(),
            "paths": self._paths(),
            "backups": self._backups(hist),
            "interruptedRestore": self._interrupted(),
            "about": self._about(),
        }
        self.changed.emit()

    def _terminal(self) -> str:
        """The account of Claude Code outside Desktop; "" if it isn't signed in."""
        uuid = self.svc.terminal.account()
        a = self.svc.registry.by_uuid(uuid) if uuid else None
        return a.nickname if a else f"account {uuid[:8]}" if uuid else ""

    @staticmethod
    def _usage_row(u) -> dict:
        """percent -1: no value to show; the label says why."""
        def limit(pct, reset):
            return ({"percent": -1, "label": "Not recorded"} if pct is None else
                    {"percent": -1, "label": f"Reset since (was {pct:.0f}%)"} if reset else
                    {"percent": pct, "label": f"{pct:.0f}% used"})
        if u is None:
            return {"fiveHour": limit(None, False), "sevenDay": limit(None, False), "updated": "Never"}
        return {"fiveHour": limit(u.five_hour, u.five_hour_reset), "sevenDay": limit(u.seven_day, u.seven_day_reset),
                "updated": fmt_epoch(u.at)}

    def _backups(self, hist) -> list:
        bs, reg = self.svc.backups, self.svc.registry
        names = {a.account_uuid: a.nickname for a in reg.accounts if a.account_uuid}
        try:
            items = bs.list()
        except OSError as e:
            log.warning("cannot list backups: %s", e)
            return []
        rec = next((b for b in items if b.usable and b.kind == "before-sync"), None)
        rows = []
        for b in items:
            h = next((x for x in hist if (b.op_id and x["id"] == b.op_id)
                      or (x.get("sync") or {}).get("backup") in (b.id, str(b.path))), None)
            created = b.created
            if not created:          # incomplete: no manifest, so read the time and reason from the folder name
                try:
                    created = datetime.strptime(b.id[:15], "%Y%m%d-%H%M%S").timestamp()
                except ValueError:
                    created = 0
                b.kind = next((k for k in KINDS if f"-{k}-" in b.id), "")
            when = datetime.fromtimestamp(created).astimezone().isoformat() if created else ""
            rows.append({
                "id": b.id, "when": fmt_time(when) or b.id, "kind": KINDS.get(b.kind, "Unknown"), "note": b.note,
                "size": fmt_size(b.size_bytes), "bytes": b.size_bytes, "files": b.file_count, "status": b.status,
                "statusLabel": BACKUP_STATUS.get(b.status, b.status), "problem": b.problem, "usable": b.usable,
                "legacy": b.legacy, "recommended": rec is not None and b.id == rec.id, "path": str(b.path),
                "accounts": [{"name": names.get(u, f"Account {u[:8]}"), "entries": n} for u, n in b.accounts.items()],
                "switch": (f"Switch to {h['to']}, {fmt_time(h['started'])}" if h else ""),
            })
        return rows

    def _interrupted(self) -> str:
        j = self.svc.backups.interrupted_restore()
        if not j:
            return ""
        return (f"A restore of backup {j.get('backup')} was interrupted at step \"{j.get('step')}\". "
                "Open Backups and press Finish recovery: it puts a complete session list back in place.")

    def _about(self) -> dict:
        import platform as pyplatform

        from PySide6 import __version__ as pyside
        return {"version": __version__, "platform": f"{self.svc.platform.name} ({pyplatform.system()} {pyplatform.release()})",
                "python": pyplatform.python_version(), "qt": pyside, "configDir": str(self.svc.config_dir)}

    def _history_row(self, h: dict) -> dict:
        sync = h["sync"]
        return {**h, "when": fmt_time(h["started"]), "duration": fmt_duration(h["duration_s"]),
                "failedStage": LABELS.get(_state(h["failed_stage"]), "") if h["failed_stage"] else "",
                "syncText": (f"Synced {sync.get('copied', 0)} sessions" if sync.get("status") == "done"
                             else f"Skipped: {sync.get('reason', '')}" if sync.get("status") == "skipped"
                             else f"Failed: {sync.get('reason', '')}" if sync.get("status") == "failed"
                             else "Not reached"),
                "steps": [{**s, "when": fmt_time(s["at"]), "label": LABELS.get(_state(s["state"]), s["state"])}
                          for s in h["steps"]]}

    def _startup(self) -> dict:
        p = self.svc.platform
        try:
            return {"supported": True, "enabled": p.autostart_enabled(), "method": p.autostart_method()}
        except NotImplementedError:
            return {"supported": False, "enabled": False,
                    "method": f"Not available on {p.name} yet"}

    def _paths(self) -> dict:
        p, s = self.svc.platform, self.svc.settings
        data = p.claude_data_dir()
        cmd = s.get("desktop_command").split()[:1] or ["claude-desktop"]
        found = shutil.which(cmd[0]) or ""
        return {"config": str(self.svc.config_dir), "logs": str(self.svc.config_dir / "logs"),
                "claudeData": str(data) if data else "", "backups": str(self.svc.backup_dir),
                "desktop": str(Path(found).resolve()) if found else f"{cmd[0]} (not found on PATH)"}

    # ------------------------------------------------------------ properties for QML
    def _get(self, key, default=None):
        return self._data.get(key, default)

    overview = Property("QVariant", lambda self: self._data, notify=changed)
    accounts = Property("QVariant", lambda self: self._get("accounts", []), notify=changed)
    detected = Property("QVariant", lambda self: self._get("detected", []), notify=changed)
    historyItems = Property("QVariant", lambda self: self._get("history", []), notify=changed)
    usage = Property("QVariant", lambda self: self._get("usage", []), notify=changed)
    busy = Property(bool, lambda self: self.engine.busy, notify=changed)
    settings = Property("QVariant", lambda self: self.svc.settings.all(), notify=settingsChanged)
    icons = Property("QVariant", lambda self: list(ICONS), constant=True)
    palette = Property("QVariant", lambda self: list(PALETTE), constant=True)
    limits = Property("QVariant", lambda self: {k: list(v) for k, v in LIMITS.items()}, constant=True)
    notificationKinds = Property("QVariant", lambda self: list(NOTIFICATION_KINDS), constant=True)

    def _close_hides(self) -> bool:
        return self.svc.settings.get("close_to_tray") and self.host.tray_usable()
    closeHides = Property(bool, _close_hides, notify=settingsChanged)

    # ------------------------------------------------------------ accounts
    def _find(self, key: str):
        return next((v for v in (self._snap.views if self._snap else ()) if v.key == key), None)

    @Slot(str, result=str)
    def switchTo(self, key: str) -> str:
        v = self._find(key)
        if v is None or v.account is None:
            return "Give this account a name first."
        if v.state == "active":
            return f"{v.label} is already the active account in Claude Desktop."
        ok, msg = self.engine.start(v.account.id)
        return "" if ok else msg

    @Slot(str, str, str, str, str, str, result=str)
    def addAccount(self, name, email, description, color, icon, uuid) -> str:
        """uuid: "" for a profile created before sign-in, or a UUID Desktop already knows (an unnamed account)."""
        known = {v.account_uuid for v in (self._snap.views if self._snap else ()) if v.account is None}
        if uuid and uuid not in known:
            return "That account is no longer detected. Refresh and try again."
        try:
            a = self.svc.registry.add(name, uuid or None, email or None, description=description,
                                      color=color, icon=icon)
        except RegistryError as e:
            return _sentence(e)
        log.info("added account %s (%s)", a.nickname, uuid[:8] if uuid else "pending")
        self.host.refresh(force=True)
        return ""

    @Slot(str, str, str, str, str, str, result=str)
    def updateProfile(self, account_id, name, email, description, color, icon) -> str:
        try:
            self.svc.registry.update_profile(account_id, name, description, color, icon, email or None)
        except RegistryError as e:
            return _sentence(e)
        self.host.refresh(force=True)
        return ""

    @Slot(str, str, result=str)
    def linkAccount(self, account_id: str, uuid: str) -> str:
        """Attach a pending profile to the account Desktop reports signed in now (the only way it is verified)."""
        snap = self._snap
        if not (snap and snap.active and snap.active.account_uuid == uuid):
            return "Claude Desktop no longer reports that account."
        try:
            self.svc.registry.bind(account_id, uuid)
        except RegistryError as e:
            return _sentence(e)
        log.info("linked profile %s to %s", account_id[:8], uuid[:8])
        self.host.refresh(force=True)
        return ""

    @Slot(str, result=str)
    def removeAccount(self, account_id: str) -> str:
        """Removes the profile only: sessions, history and the Claude login are untouched."""
        if self.engine.busy and self.engine.op.account.id == account_id:
            return "This account is being switched to. Wait for the switch to finish."
        try:
            self.svc.registry.remove(account_id)
        except RegistryError as e:
            return _sentence(e)
        self.host.refresh(force=True)
        return ""

    @Slot(str, int, result=str)
    def moveAccount(self, account_id: str, index: int) -> str:
        try:
            self.svc.registry.move(account_id, index)
        except RegistryError as e:
            return _sentence(e)
        self.host.refresh(force=True)
        return ""

    @Slot(str, result=str)
    def setDefault(self, account_id: str) -> str:
        try:
            self.svc.registry.set_default(account_id or None)
        except RegistryError as e:
            return _sentence(e)
        self.host.refresh(force=True)
        return ""

    # ------------------------------------------------------------ settings
    @Slot(str, "QVariant", result=str)
    def setSetting(self, key: str, value) -> str:
        if key not in DEFAULTS or key in ("last_page",):
            return "Unknown setting."
        try:
            self.svc.settings.set(key, value)
        except ValueError as e:
            return _sentence(str(e).split(": ", 1)[-1])
        self.host.setting_changed(key)
        self.settingsChanged.emit()
        return ""

    @Slot(bool, result=str)
    def setStartup(self, enabled: bool) -> str:
        err = self.host.set_autostart(enabled)
        self.host.refresh(force=True)
        return err

    @Slot(result=str)
    def resetPreferences(self) -> str:
        self.svc.settings.reset()
        for key in ("debug_logging", "tray_enabled", "theme"):
            self.host.setting_changed(key)
        self.settingsChanged.emit()
        return ""

    @Slot(str)
    def pageShown(self, page: str) -> None:
        if page in PAGES and self.svc.settings.get("remember_last_page") and self.svc.settings.get("last_page") != page:
            self.svc.settings.set("last_page", page)

    def start_page(self) -> str:
        s = self.svc.settings
        return s.get("last_page") if s.get("remember_last_page") else "overview"

    start_page_name = Property(str, lambda self: self.start_page(), constant=True)

    # ------------------------------------------------------------ backups
    backups = Property("QVariant", lambda self: self._get("backups", []), notify=changed)

    @Slot("double", result=str)
    def sizeText(self, n: float) -> str:
        return fmt_size(int(n))

    def _store(self) -> Path | None:
        data = self.svc.platform.claude_data_dir()
        return data / STORE if data else None

    @Slot(result=str)
    def backupNow(self) -> str:
        store = self._store()
        if store is None or not store.is_dir():
            return "Claude Desktop's session list was not found on this computer."
        try:
            b = self.svc.backups.create(store, "manual", note="Made by you")
        except BackupError as e:
            return f"No backup made: {e}"
        log.info("backup %s made by the user", b.id)
        self.host.refresh(force=True)
        return ""

    @Slot(str, result=str)
    def restoreBackup(self, bid: str) -> str:
        if self.engine.busy:
            return "A switch is running. Wait until it ends."
        store = self._store()
        if store is None:
            return "Claude Desktop's data folder is not known on this system."
        r = self.svc.backups.restore(bid, store, lambda: self.svc.platform.desktop_status().running)
        log.info("restore %s: %s (%s)", bid, "ok" if r.ok else "failed", r.message)
        self.host.refresh(force=True)
        return "" if r.ok else r.message

    @Slot(str, result=str)
    def deleteBackup(self, bid: str) -> str:
        return self.deleteBackups([bid])

    @Slot("QVariantList", result=str)
    def deleteBackups(self, ids: list) -> str:
        """The ones the user picked. A failure doesn't stop the others; the message says what is left."""
        if self.engine.busy:
            return "Not deleted: a switch is running. Wait until it ends."
        if self.svc.backups.interrupted_restore():
            return "Not deleted: a restore did not finish and may still need a backup. Finish the recovery first."
        failed = []
        for bid in ids:
            try:
                self.svc.backups.delete(bid)
                log.info("backup %s deleted by the user", bid)
            except (BackupError, OSError) as e:
                failed.append(str(e))
        self.host.refresh(force=True)
        if not failed:
            return ""
        done = len(ids) - len(failed)
        return (f"Deleted {done} of {len(ids)}. " if done else "") + f"Not deleted: {failed[0]}"

    @Slot(result=str)
    def finishRecovery(self) -> str:
        try:
            msg = self.svc.backups.finish_interrupted(lambda: self.svc.platform.desktop_status().running)
        except OSError as e:
            msg = f"Could not finish: {e}"
        log.info("finish interrupted restore: %s", msg)
        self.host.refresh(force=True)
        return msg

    # ------------------------------------------------------------ export / import
    @Slot(str, result=str)
    def exportProfiles(self, url: str) -> str:
        path = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        if path.suffix != ".json":
            path = path.with_suffix(".json")
        try:
            import json
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.fchmod(fd, 0o600)   # an existing file keeps its old mode otherwise
            with os.fdopen(fd, "w") as f:
                json.dump(profile_io.export(self.svc.registry, self.svc.settings), f, indent=1)
        except OSError as e:
            return f"Could not export: {e}"
        return ""

    @Slot(str, result="QVariant")
    def previewImport(self, url: str):
        """What importing this file would change. Nothing changes until applyImport()."""
        path = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        try:
            data = profile_io.read(path)
            plan = profile_io.plan(data, self.svc.registry, self.svc.settings,
                                   set(self.svc.platform.known_accounts()))
        except (OSError, ValueError) as e:
            self._import_plan = None
            return {"error": f"Can't import this file: {e}", "lines": []}
        self._import_plan = plan
        return {"error": "", "lines": plan.summary() or ["Nothing would change."],
                "changes": bool(plan.settings or any(c.action != "skip" for c in plan.profiles))}

    @Slot(result=str)
    def applyImport(self) -> str:
        plan = getattr(self, "_import_plan", None)
        if plan is None:
            return "Choose a file first."
        try:
            saved = profile_io.backup_current(self.svc.config_dir, self.svc.registry, self.svc.settings)
        except OSError as e:
            return f"Nothing imported: could not save a copy of your current settings ({e})."
        problems = profile_io.apply(plan, self.svc.registry, self.svc.settings)
        self._import_plan = None
        log.info("imported profiles (previous settings saved to %s)", saved.name)
        for key in plan.settings:
            self.host.setting_changed(key)
        self.settingsChanged.emit()
        self.host.refresh(force=True)
        return "; ".join(problems)

    # ------------------------------------------------------------ misc
    @Slot(result=str)
    def diagnosticsPreview(self) -> str:
        from .app import status_dict
        self._diag_text = diagnostics.build(status_dict(self.svc), self.svc.settings.all(),
                                 history.switches(self.svc.journal, self.svc.registry),
                                 self.svc.config_dir / "logs" / "switcher.log")
        return self._diag_text

    @Slot(result=str)
    def exportDiagnostics(self) -> str:
        """Saves the report last shown by diagnosticsPreview(), byte for byte."""
        text = getattr(self, "_diag_text", None) or self.diagnosticsPreview()
        try:
            path = diagnostics.export(self.svc.config_dir / "diagnostics", text)
        except OSError as e:
            return f"Could not export: {e}"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        return f"Saved {path.name} in {path.parent}"

    # ------------------------------------------------------------ updates
    updateInfo = Property("QVariant", lambda self: self.host.updates.state(), notify=updateChanged)

    @Slot(result=str)
    def checkForUpdates(self) -> str:
        return "" if self.host.updates.check() else "A check is already running."

    @Slot(result=str)
    def downloadUpdate(self) -> str:
        return self.host.updates.download()

    @Slot(result=str)
    def installUpdate(self) -> str:
        return self.host.updates.install()

    @Slot(result=str)
    def restartAfterUpdate(self) -> str:
        if self.engine.busy:
            return "A switch is running. Restart when it has ended."
        e = self.host.updates.restart()
        if not e:
            self.host.quit()
        return e

    @Slot(str)
    def openUrl(self, url: str) -> None:
        if url.startswith("https://github.com/EduardoBojer98/claude-desktop-account-manager"):   # only this project's pages
            QDesktopServices.openUrl(QUrl(url))

    @Slot(str)
    def showDownloaded(self, path: str) -> None:
        if path and Path(path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))

    @Slot(str)
    def openFolder(self, which: str) -> None:
        path = self._get("paths", {}).get(which)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str)
    def copy(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)

    @Slot()
    def refresh(self) -> None:
        self.host.refresh(force=True)

    @Slot()
    def showProgress(self) -> None:
        self.host.show_progress()

    @Slot()
    def cancelSwitch(self) -> None:
        self.engine.cancel()

    @Slot()
    def requestQuit(self) -> None:
        self.host.request_quit()

    @Slot()
    def quitNow(self) -> None:
        self.host.quit()


def _state(name: str):
    from switcher.core.engine import State
    try:
        return State(name)
    except ValueError:
        return None


def _sentence(e) -> str:
    text = str(e)
    return (text[:1].upper() + text[1:]).rstrip(".") + "."


