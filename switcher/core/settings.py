"""User settings: a flat JSON file with defaults, validation and migrations.

Unknown keys are kept. A stored value of the wrong type, out of range or not an allowed choice falls back to the
default when read, so a hand-edited file can never break the app.
"""
from __future__ import annotations

from pathlib import Path

from .storage import read_json, write_json

SCHEMA = 5   # 1 = Phase 2/3 (no "schema" key)

NOTIFICATION_KINDS = ("switch_started", "switch_completed", "switch_failed", "auth_required",
                      "sync_completed", "usage_warning", "usage_reset", "account_changed")

DEFAULTS: dict = {
    # general
    "show_window_on_startup": True,   # when you start the app yourself (launcher, terminal)
    "launch_minimized": True,         # when it starts at login: tray only
    "close_to_tray": True,            # closing the window keeps the app running in the tray
    "confirm_exit": False,
    "remember_last_page": True,
    "onboarding_done": False,
    "last_page": "overview",
    "theme": "dark",
    "language": "en",
    # tray
    "tray_enabled": True,
    # updates
    "update_check": True,             # look for a new release once a day (GitHub, anonymous)
    "update_prereleases": False,
    "tray_icon_color": "light",       # light glyph for dark bars, dark glyph for light bars
    "tray_tooltip_account": True,
    "tray_show_account_info": True,   # status lines (Desktop, active account) at the top of the menu
    "notifications_enabled": True,
    # switching
    "confirm_before_switch": True,
    "warn_active_work": True,
    "allow_force_close": True,        # offers Force close… (always with a second confirmation)
    "graceful_timeout_s": 30,
    "sign_in_timeout_s": 600,
    "launch_timeout_s": 60,
    "desktop_command": "",            # empty = the platform default (Linux: claude-desktop)
    "sync_sessions": True,
    "switch_terminal": True,          # the login of Claude Code outside Desktop follows the switch
    "open_desktop_after_switch": True,
    # integration / advanced
    "debug_logging": False,
    "log_retention": 3,               # rotated log files kept
    **{f"notify_{k}": True for k in NOTIFICATION_KINDS},
}

LIMITS = {
    "graceful_timeout_s": (5, 600), "sign_in_timeout_s": (60, 3600), "launch_timeout_s": (10, 600),
    "log_retention": (1, 20),
}
CHOICES = {
    "theme": ("dark", "light", "system"),
    "tray_icon_color": ("light", "dark"),
    "language": ("en",),
    "last_page": ("overview", "accounts", "usage", "history", "backups", "settings"),
}
MAX_TEXT = {"desktop_command": 500}


def validate(key: str, value):
    """Return the value in its stored type, or raise ValueError. Ints may arrive as floats from QML."""
    if key not in DEFAULTS:
        raise ValueError(f"unknown setting {key}")
    default = DEFAULTS[key]
    if type(default) is int and type(value) is float and value.is_integer():
        value = int(value)
    if type(value) is not type(default):
        raise ValueError(f"{key} must be {type(default).__name__}")
    if key in LIMITS:
        lo, hi = LIMITS[key]
        if not lo <= value <= hi:
            raise ValueError(f"must be between {lo} and {hi}")
    if key in CHOICES and value not in CHOICES[key]:
        raise ValueError(f"must be one of {', '.join(CHOICES[key])}")
    if isinstance(value, str):
        value = value.strip()
        if len(value) > MAX_TEXT.get(key, 200):
            raise ValueError("too long")
    return value


def migrate(data: dict) -> tuple[dict, bool]:
    """Bring an older file up to SCHEMA. Returns (data, changed)."""
    version = data.get("schema", 1)
    version = version if type(version) is int else 1
    changed = False
    if version < 2:
        # v2 only adds keys (their defaults apply when missing); record the schema so later migrations know.
        data["schema"] = 2
        changed = True
    if version < 3:
        # v3: the app is standalone (no toolkit folder) and the window opens at a screen-based size.
        for key in ("toolkit_path", "window_width", "window_height"):
            data.pop(key, None)
        data["schema"] = 3
        changed = True
    if version < 4:
        # v4: the app has a fixed name (Claude Desktop Account Manager); the "Application name" setting is gone.
        data.pop("app_display_name", None)
        data["schema"] = 4
        changed = True
    if version < 5:
        # v5: the app reads the sign-in state from Claude Desktop, so it no longer waits for your answer.
        data.pop("final_confirm_timeout_s", None)
        data["schema"] = 5
        changed = True
    return data, changed


class Settings:
    def __init__(self, path: Path):
        self.path = path
        data = read_json(path, {})
        self._data = data if isinstance(data, dict) else {}
        if self._data:
            self._data, changed = migrate(self._data)
            if changed:
                write_json(self.path, self._data)

    def get(self, key: str):
        default = DEFAULTS[key]
        try:
            return validate(key, self._data.get(key, default))
        except ValueError:
            return default

    def set(self, key: str, value) -> None:
        try:
            value = validate(key, value)
        except ValueError as e:
            raise ValueError(f"bad setting {key}={value!r}: {e}") from None
        self._data[key] = value
        self._data["schema"] = SCHEMA
        write_json(self.path, self._data)

    def all(self) -> dict:
        return {k: self.get(k) for k in DEFAULTS}

    def reset(self) -> None:
        """Back to defaults. Accounts, history and start-at-login are not settings and are kept."""
        self._data = {"schema": SCHEMA}
        write_json(self.path, self._data)
