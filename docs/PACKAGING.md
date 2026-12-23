# Packaging

| Format | Files | Status |
|---|---|---|
| Linux AppImage (x86_64) | `packaging/appimage/`, `packaging/pyinstaller/` | **released**. Built by CI on Ubuntu 22.04; each release's AppImage is tested by hand on Arch Linux before it is published |
| Linux from source | `scripts/install-linux.sh` | tested (`tests/test_install.py` in a throwaway HOME, and on a real machine) |
| Windows, macOS | the same PyInstaller spec, `assets/*.ico`, `assets/*.icns` | **not supported**: no platform layer, nothing built |
| Flatpak | — | not planned: the sandbox would need `~/.config/Claude` and host process access |

## How a release is made

1. Update `switcher/__init__.py` (`__version__`), `CHANGELOG.md` and `packaging/release-notes/v<version>.md`.
2. Push a tag `v<version>`. The `build` workflow:
   - runs the tests and lint;
   - checks that the tag matches `__version__`;
   - builds the AppImage on Ubuntu 22.04 with pinned tools (PySide6, PyInstaller, appimagetool by SHA-256);
   - opens the AppImage's window on a virtual X11 display in an Arch Linux container (`packaging/appimage/check-x11.sh`);
   - writes `Claude-Desktop-Account-Manager-<version>-x86_64.AppImage.sha256`, attests the build (GitHub artifact attestation), and
     creates a **draft** release with both files.
3. The maintainer downloads the draft's AppImage, checks it against its `.sha256`, tests it in an isolated
   environment (see below), and only then publishes the release. The app's update check ignores drafts.

## Building locally

```bash
.venv/bin/pip install pyinstaller
APPIMAGETOOL=/path/to/appimagetool-x86_64.AppImage packaging/appimage/build.sh
```

Output: `dist/Claude-Desktop-Account-Manager-<version>-x86_64.AppImage`. It bundles Python, Qt, the QML files, fonts and license texts
(`usr/share/doc/claude-desktop-account-manager/`). A local build uses your system's libraries, so it may not run on older distributions;
CI builds on an older base for that reason.

## Isolated test

Run a copy outside the project with `env -i` and a throwaway `HOME`, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR` and
`TMPDIR`, so it can't reach an installed copy, its socket or real data, on the real display and session bus.
Checks:
- `--version`, `--status` and `--running` give the right answers;
- the tray item is registered, with the right icon and tooltip;
- a second launch with `--page backups` opens the running copy's window;
- settings survive a restart;
- `--quit` exits and removes the PID file and socket.

## AppImage desktop integration

`Claude-Desktop-Account-Manager-….AppImage --install-desktop-entry` writes `~/.local/share/applications/claude-desktop-account-manager.desktop`
(the same name as the source install, so the menu never shows two Claude Desktop Account Managers) and copies the icons. It refuses to
replace an entry it didn't write unless you add `--replace`. `--remove-desktop-entry` removes only its own entry.

## Start at login

Settings → Startup writes `~/.config/autostart/claude-desktop-account-manager.desktop` with the path of the AppImage
file itself (`$APPIMAGE`), not its temporary mount. Writing this entry is tested in a temp folder; an actual
login with the AppImage hasn't been tested yet.

## Updates

See [SECURITY.md](SECURITY.md#network). From an AppImage, the app can download, verify and install a new
version, keeping the previous file as `<name>.previous`. From a source install it only downloads and verifies the
AppImage and points you to the release page.
