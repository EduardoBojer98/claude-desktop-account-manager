# PyInstaller spec: one folder per platform, plus a .app bundle on macOS.
# Build from the project root:  pyinstaller packaging/pyinstaller/claude-account-switcher.spec
# Status: prepared, not yet built or tested (see docs/PACKAGING.md).
import sys
from pathlib import Path

root = Path(SPECPATH).parents[1]
ui = root / "switcher" / "ui"
name = "claude-account-switcher"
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
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False,
          icon=str(icon) if icon else None)
coll = COLLECT(exe, a.binaries, a.datas, name=name)
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Duolune.app", icon=str(icon), bundle_identifier="io.github.claude-account-switcher",
                 info_plist={"LSUIElement": False, "NSHighResolutionCapable": True})
