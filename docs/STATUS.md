# Status

Levels: **implemented** (code exists) → **tests pass** (automated, fake Desktop data) → **tested on a real OS** →
**fully verified** (real OS, every scenario). Nothing is "supported" on compile or tests alone.

Last update: 2026-12-23. Version 0.3.0. Real system: Arch Linux (CachyOS kernel 6.18), Hyprland 0.57,
Quickshell tray, Python 3.14, PySide6 6.12.

| Feature | Linux | Windows | macOS |
|---|---|---|---|
| Desktop running / closed (main process + helpers) | running and closed: seen on real OS; helpers-only: tests pass | not implemented | not implemented |
| Active account UUID, accounts seen | tested on real OS | not implemented | not implemented |
| Profiles (add, edit, order, default, remove) | tests pass; used on real OS | pure Python, not run | same |
| Window, all pages, dark/light, 760 px to full width | tests pass; rendered offscreen; window checked live on Hyprland before the 0.3.0 redesign. Screen reader names are set but not tried with a real screen reader | not run | not run |
| Introduction (first run) | tests pass; rendered offscreen | — | — |
| Tray icon + menu | tested on real OS (left-click, right-click menu, close to tray) | not implemented | not implemented |
| Second instance, `--page`, `--running`, `--quit`, PID file | tests pass; second launch checked live | — | — |
| One-click switch (a data folder per account) | tested on real OS with two real logins (2026-12-23): one sign-in for each account, then switches both ways without one. How long a saved login lasts is not tested (see below) | not implemented | not implemented |
| Session sync (built in, backup first) | tested on real OS (2026-12-23): 22 archive changes and 18 deletions applied in one switch, then identical lists in both accounts | not implemented | not implemented |
| Backups: create, verify, list, recommended, delete one or several | tests pass; backups from pre-release builds are read and listed as "Checked (older format)" | pure Python, not run | same |
| Restore (safety backup, staged swap, verify, cut-off recovery) | tests pass; one real backup restored into a temporary copy of the real list. **Not run on the live folder** | — | — |
| Profiles export / import | tests pass | — | — |
| Diagnostics export with preview | tests pass | — | — |
| Start at login | tests pass (temp dir); entry rewritten for the AppImage on the development machine during the 0.2.0 migration. A real login with the AppImage is not tested yet | not implemented | not implemented |
| Install / uninstall script | tests pass in a throwaway HOME (incl. stale PID file and a running app); install run on real machine | — | — |
| AppImage | released; each release tested in isolation ([PACKAGING.md](PACKAGING.md)) and installed on the development machine | not supported | not supported |
| Update check, download, verify, install | tests pass (mocked GitHub, temp folders); the check against the real GitHub API works. Download and install through the UI not yet tried with a real release | — | — |
| AppImage menu entry (`--install-desktop-entry`) | tests pass; used on the development machine (replaced the 0.1.0 entry) |
| Migration from 0.1.0 (Duolune) | tests pass; done on the development machine: settings folder, history paths, start at login and menu entry carried over, data byte-identical | — | — |
| Tray icon colour (light/dark) | tests pass | — | — |
| Terminal and VS Code login follows the switch | tests pass with fake logins. **Not yet run with real logins** | — | — |
| Plan usage (last recorded values) | tests pass; read from two real accounts. Reset times and warnings: not implemented | — | — |
| Global shortcut | not in the app; bind `--switch NAME` in your desktop (README) | — | — |

## Unverified behaviour

1. How long a waiting login stays valid. Claude ends logins after about four weeks; the app then asks you to sign in.
2. A Chromium `SingletonLock` left behind after a crash: handled in code, never seen for real.
3. Whether the CLI `oauthAccount.accountUuid` equals the Desktop UUID for the same account.
4. Notification delivery through Qt's tray `showMessage` under Quickshell.
5. Windows paths (`%APPDATA%\Claude` vs the MSIX folder) and macOS (`~/Library/Application Support/Claude`).
6. The sync and backup run in the UI thread; with a large session list the window pauses for that time
   (real list, about 480 files and 12 MB: 1 to 2 s on this machine).
7. `desktop_command` is split on spaces (no quoting); use a path without spaces.
8. An instance started from inside Claude Desktop stays in Desktop's systemd scope; the switch refuses to run
   from there. Start it from your own terminal or the launcher.
9. Drag-and-drop reordering was checked through the same code path as Move up/down, not with a real mouse drag.
10. English only. The Language setting is shown but disabled.
11. Editing `settings.json` by hand needs a restart.
12. The tray can't detect the bar's colour: choose a light or dark glyph in Settings → Tray.
