"""Native tray menu (QMenu -> DBusMenu on Linux). Rebuilt only when what it shows changes."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from switcher import APP_NAME
from switcher.core.models import AccountView, Snapshot

from .icons import tray_icon

SEP = "  ·  "


def color_dot(hex_color: str, size: int = 16) -> QIcon:
    """The account colour as a small dot for menu entries (where the platform menu shows icons)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(hex_color))
    p.drawEllipse(QRectF(size * 0.2, size * 0.2, size * 0.6, size * 0.6))
    p.end()
    return QIcon(pm)


def account_text(v: AccountView) -> str:
    parts = [v.label if v.state != "unregistered" and v.account else f"{v.label} {v.short_uuid}"]
    if v.account and v.account.email:
        parts.append(v.account.email)
    if v.session_count:
        parts.append(f"{v.session_count} session{'s' if v.session_count != 1 else ''}")
    if v.state == "unverified":
        parts.append("not yet verified")
    if v.state == "unregistered" or (v.state == "active" and v.account is None):
        parts.append("name it…")
    return SEP.join(parts)


def desktop_text(s: Snapshot) -> str:
    if s.desktop.running is None:
        return f"Claude Desktop: unknown ({s.desktop.detail})"
    return "Claude Desktop: running" if s.desktop.running else "Claude Desktop: closed"


def icon_state(s: Snapshot) -> str:
    if s.problems:
        return "warning"
    if not s.desktop.running:
        return "offline"
    return "active" if s.active_view is not None and s.active_view.account is not None else "normal"


class Tray(QObject):
    account_clicked = Signal(object)   # AccountView
    refresh_requested = Signal()
    autostart_toggled = Signal(bool)
    open_logs = Signal()
    quit_requested = Signal()
    show_progress = Signal()
    cancel_switch = Signal()
    open_window = Signal()
    open_settings = Signal()

    def __init__(self, fg: str = "#E8E8E8"):
        super().__init__()
        self.fg = fg
        self.icon = QSystemTrayIcon()
        self.menu = QMenu()
        self.icon.setContextMenu(self.menu)
        self._key = None
        self._state = "offline"
        self._flash = QTimer(self, singleShot=True, interval=2500)
        self._flash.timeout.connect(lambda: self._set_icon(self._state))
        self._frame = 0
        self._spin = QTimer(self, interval=120)
        self._spin.timeout.connect(self._next_frame)
        self._set_icon("offline")
        self.icon.setToolTip(APP_NAME)

    def show(self):
        self.icon.show()

    def set_color(self, fg: str):
        self.fg = fg
        self._set_icon(self._state)

    def _set_icon(self, state: str):
        self.icon.setIcon(tray_icon(state, self.fg))

    def _next_frame(self):
        self._frame += 1
        self.icon.setIcon(tray_icon("switching", self.fg, self._frame))

    def set_switching(self, on: bool):
        if on and not self._spin.isActive():
            self._spin.start()
        elif not on and self._spin.isActive():
            self._spin.stop()
            self._set_icon(self._state)

    def flash(self, state: str):
        """Brief success/warning/error, then back to the steady state."""
        self._set_icon(state)
        self._flash.start()

    def message(self, level: str, title: str, body: str):
        kind = {"warning": QSystemTrayIcon.Warning, "error": QSystemTrayIcon.Critical}.get(level, QSystemTrayIcon.Information)
        self.icon.showMessage(title, body, kind, 6000)

    def render(self, s: Snapshot, sync_summary: str, usage_summary: str, autostart: bool | None,
               switching: str | None = None, show_info: bool = True, tooltip_account: bool = True,
               title: str = APP_NAME, colors: dict | None = None):
        """switching: one status line while a switch runs (account items are then disabled)."""
        colors = colors or {}
        key = (s.key(), sync_summary, usage_summary, autostart, switching, show_info, tooltip_account, title,
               tuple(sorted(colors.items())))
        if key == self._key:
            return
        self._key = key
        self._state = icon_state(s)
        if not self._flash.isActive() and not self._spin.isActive():
            self._set_icon(self._state)
        active = s.active_view
        tip = title
        if tooltip_account:
            tip += "\n" + desktop_text(s) + (f"\nActive: {active.label}" if active and active.account else "")
        self.icon.setToolTip(tip)

        m = self.menu
        m.clear()
        m.addAction(f"Open {title}").triggered.connect(self.open_window.emit)
        if show_info:
            m.addSeparator()
            self._info(m, desktop_text(s))
            if active is None:
                self._info(m, "Active account: none detected")
            else:
                self._info(m, f"Active account: {active.label if active.account else 'unnamed ' + active.short_uuid}")
        for p in s.problems:
            self._info(m, f"⚠ {p}")
        if switching:
            self._header(m, "Switching")
            self._info(m, switching)
            m.addAction("Show switch progress…").triggered.connect(self.show_progress.emit)
            m.addAction("Cancel switch").triggered.connect(self.cancel_switch.emit)

        self._header(m, "Accounts")
        group = QActionGroup(m)
        group.setExclusive(True)
        if not s.views:
            self._info(m, "No accounts yet: sign in to Claude Desktop")
        for v in s.views:
            a = QAction(account_text(v), m)
            a.setCheckable(True)
            a.setChecked(v.state == "active")
            a.setActionGroup(group)
            a.setEnabled(not switching)
            if v.account is not None and v.account.id in colors:
                a.setIcon(color_dot(colors[v.account.id]))
            a.triggered.connect(lambda _=False, v=v: self.account_clicked.emit(v))
            m.addAction(a)

        self._header(m, "Usage")
        for line in usage_summary.splitlines():
            self._info(m, line)
        self._header(m, "Sessions")
        self._info(m, sync_summary)

        m.addSeparator()
        m.addAction("Settings…").triggered.connect(self.open_settings.emit)
        m.addAction("Refresh status").triggered.connect(self.refresh_requested.emit)
        if autostart is not None:
            a = m.addAction("Start at login")
            a.setCheckable(True)
            a.setChecked(autostart)
            a.toggled.connect(self.autostart_toggled.emit)
        m.addAction("Open log folder").triggered.connect(self.open_logs.emit)
        m.addSeparator()
        m.addAction("Quit").triggered.connect(self.quit_requested.emit)

    @classmethod
    def _header(cls, m: QMenu, title: str):
        # QMenu.addSection titles are dropped by DBusMenu (Linux trays): a separator + a disabled line instead.
        m.addSeparator()
        cls._info(m, title.upper())

    @staticmethod
    def _info(m: QMenu, text: str):
        a = m.addAction(text)
        a.setEnabled(False)
