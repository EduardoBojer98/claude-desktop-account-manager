"""Windows and macOS: paths only, until Phase 7. Everything they can't do says so instead of guessing."""
from __future__ import annotations

import os
from pathlib import Path

from switcher.core.models import DesktopStatus
from switcher.core.storage import ensure_private_dir

from .base import NOT_IMPLEMENTED, Capability, Platform


class _Stub(Platform):
    def desktop_status(self) -> DesktopStatus:
        return DesktopStatus(None, None, f"detection is not implemented on {self.name} yet")

    def autostart_enabled(self) -> bool:
        return False

    def set_autostart(self, enabled: bool, command: list[str]) -> None:
        raise NotImplementedError(f"start at login is not implemented on {self.name} yet")

    def capabilities(self) -> dict[str, Capability]:
        return {k: Capability(NOT_IMPLEMENTED, "Phase 7") for k in
                ("desktop_detection", "identity", "tray", "autostart", "graceful_quit", "switching", "usage")}


class WindowsPlatform(_Stub):
    name = "windows"

    def claude_data_dir(self) -> Path | None:
        # Unverified: the classic install uses %APPDATA%\Claude; the MSIX package uses a folder under
        # %LOCALAPPDATA%\Packages\...\LocalCache\Roaming\Claude. Phase 7 checks both on a real machine.
        appdata = os.environ.get("APPDATA")
        return Path(appdata) / "Claude" if appdata else None

    def app_config_dir(self) -> Path:
        base = os.environ.get("APPDATA") or str(self.home / "AppData" / "Roaming")
        return ensure_private_dir(Path(base) / "claude-desktop-account-manager")


class MacPlatform(_Stub):
    name = "macos"

    def claude_data_dir(self) -> Path:
        return self.home / "Library" / "Application Support" / "Claude"  # unverified

    def app_config_dir(self) -> Path:
        return ensure_private_dir(self.home / "Library" / "Application Support" / "claude-desktop-account-manager")
