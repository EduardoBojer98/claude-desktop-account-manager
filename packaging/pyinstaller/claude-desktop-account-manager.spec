# PyInstaller spec: one folder per platform, plus a .app bundle on macOS.
# Build from the project root:  pyinstaller packaging/pyinstaller/claude-desktop-account-manager.spec
# Status: prepared, not yet built or tested (see docs/PACKAGING.md).
import sys
from pathlib import Path

root = Path(SPECPATH).parents[1]
ui = root / "switcher" / "ui"
name = "claude-desktop-account-manager"
icon = {"win32": root / "assets" / f"{name}.ico", "darwin": root / "assets" / f"{name}.icns"}.get(sys.platform)

a = Analysis(
    [str(root / "packaging" / "pyinstaller" / "entry.py")],
    pathex=[str(root)],
    datas=[(str(ui / "qml"), "switcher/ui/qml"), (str(ui / "fonts"), "switcher/ui/fonts")],
    hiddenimports=["PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickControls2", "PySide6.QtNetwork"],
    # Qt parts the app never uses: keeps the build smaller.
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf", "tkinter"],
    noarchive=False,
)
# Use the system's C++ runtime, as AppImages usually do: the system's graphics drivers load into this process and
# need a runtime at least as new as their own (Arch's Mesa failed to load with Ubuntu 22.04's, so no window).
# Any system new enough for the build's glibc has a runtime at least as new as the build machine's.
# libxkbcommon and libxkbcommon-x11 share private structures, so both must come from the same system: Ubuntu 22.04's
# with Arch's aborted at start on X11. Every system whose X11 or Wayland session can run Qt has them.
SYSTEM_LIBS = ("libstdc++.so.6", "libgcc_s.so.1", "libxkbcommon.so.0", "libxkbcommon-x11.so.0")
a.binaries = [b for b in a.binaries if Path(b[0]).name not in SYSTEM_LIBS]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False,
          icon=str(icon) if icon else None)
coll = COLLECT(exe, a.binaries, a.datas, name=name)
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Claude Desktop Account Manager.app", icon=str(icon), bundle_identifier="io.github.claude-desktop-account-manager",
                 info_plist={"LSUIElement": False, "NSHighResolutionCapable": True})
