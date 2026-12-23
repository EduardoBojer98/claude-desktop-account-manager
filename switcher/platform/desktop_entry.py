"""Optional menu entry for the AppImage (Linux): `--install-desktop-entry` / `--remove-desktop-entry`.

The entry uses the same file name as the source install (claude-desktop-account-manager.desktop), so there is never a
second Claude Desktop Account Manager in the menu. An entry this module did not write is left alone unless you pass --replace.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from switcher import APP_ID, OLD_APP_ID

from .linux import _desktop_quote

NAME = APP_ID
MARK = "X-Claude-Desktop-Account-Manager=true"
OLD_MARK = "X-Duolune-AppImage=true"   # entries written by 0.1.0 (Duolune)
SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)


def _data_home(env) -> Path:
    return Path(env.get("XDG_DATA_HOME") or Path(env.get("HOME", str(Path.home()))) / ".local" / "share")


def entry_path(env=os.environ) -> Path:
    return _data_home(env) / "applications" / f"{NAME}.desktop"


def install(appimage: str, appdir: str | None, replace: bool = False, env=os.environ) -> str:
    """Write the menu entry and icons for this AppImage. Returns what was done (raises ValueError if refused)."""
    exe = Path(appimage)
    if not exe.is_absolute() or not exe.is_file():
        raise ValueError(f"not an AppImage file: {appimage}")
    path = entry_path(env)
    if path.exists() and MARK not in path.read_text(errors="replace") and not replace:
        raise ValueError(f"{path} already exists (from another install). Nothing changed; "
                         "use --replace to point it at this AppImage")
    icons = _data_home(env) / "icons" / "hicolor"
    copied = 0
    if appdir:
        src = Path(appdir) / "usr" / "share" / "icons" / "hicolor"
        for rel in [f"{s}x{s}/apps/{NAME}.png" for s in SIZES] + [f"scalable/apps/{NAME}.svg"]:
            if (src / rel).is_file():
                (icons / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src / rel, icons / rel)
                copied += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("[Desktop Entry]\nType=Application\nName=Claude Desktop Account Manager\nGenericName=Account Manager\n"
                   "Comment=Profiles and one-click switching for your Claude Desktop accounts\n"
                   f"Exec={_desktop_quote(str(exe))}\nIcon={NAME}\nTerminal=false\nCategories=Utility;\n"
                   f"Keywords=claude;account;switch;profile;\nStartupWMClass={NAME}\n"
                   f"SingleMainWindow=true\n{MARK}\n")
    os.replace(tmp, path)
    old = _remove_old(env)
    return f"Menu entry written: {path} (runs {exe}); {copied} icons installed in {icons}" + old


def _remove_old(env) -> str:
    """The 0.1.0 entry and its icons, so the menu never shows the app twice. Only an entry 0.1.0 wrote."""
    path = _data_home(env) / "applications" / f"{OLD_APP_ID}.desktop"
    try:
        if OLD_MARK not in path.read_text(errors="replace"):
            return ""
    except OSError:
        return ""
    path.unlink()
    icons = _data_home(env) / "icons" / "hicolor"
    for rel in [f"{s}x{s}/apps/{OLD_APP_ID}.png" for s in SIZES] + [f"scalable/apps/{OLD_APP_ID}.svg"]:
        (icons / rel).unlink(missing_ok=True)
    return f"; removed the old entry {path.name}"


def remove(env=os.environ) -> str:
    path = entry_path(env)
    if not path.exists():
        return "No menu entry to remove."
    if MARK not in path.read_text(errors="replace"):
        return f"{path} was not made by --install-desktop-entry; left alone (the source install removes it)."
    path.unlink()
    return f"Removed {path}. Icons stay in the icon theme folder; your settings and backups are not touched."
