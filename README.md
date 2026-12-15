<p align="center">
  <img src="assets/claude-account-switcher.svg" width="96" height="96" alt="Duolune logo">
</p>

<h1 align="center">Duolune</h1>

<p align="center"><strong>All your accounts. One seamless desktop companion.</strong></p>

<p align="center">
  <a href="https://github.com/EduardoBojer98/duolune/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/EduardoBojer98/duolune?label=release"></a>
  <a href="https://github.com/EduardoBojer98/duolune/actions/workflows/build.yml"><img alt="Build" src="https://github.com/EduardoBojer98/duolune/actions/workflows/build.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Linux" src="https://img.shields.io/badge/platform-Linux-informational">
</p>

Duolune is a desktop companion for people who use two or more Claude Desktop accounts. There is no fixed limit on
how many. It keeps a profile for each account, shows which one Claude Desktop is on, walks you through switching, brings your Claude Code
sessions along, and makes a verified backup before it changes anything.

**Version 0.1.0** · **Linux** (tested on Arch Linux with Hyprland and Quickshell) · Windows and macOS are not
supported.

> Duolune is an independent project. It is not affiliated with, endorsed by or supported by Anthropic.

<p align="center"><img src="screenshots/overview.png" width="820" alt="Duolune's Overview page with three account profiles"></p>

## How switching works

Claude Desktop has no supported way for another app to change the account it is signed in to, so Duolune
never signs you in or out. A switch goes like this:

1. You start the switch in Duolune.
2. You sign out and sign in to the other account inside Claude Desktop yourself.
3. Duolune checks which account Claude Desktop now reports.
4. Once Claude Desktop has closed, Duolune backs up its session list and adds the other account's sessions to
   the sidebar, then reopens Desktop.
5. You confirm the account Desktop shows. Until you do, the switch is recorded as "not confirmed".

## Features

- **Account profiles** for as many accounts as you use: a name, colour, icon, description and email label for each. Reorder them and
  pick a default. A profile is linked to an account only when Claude Desktop reports that account.
- **Account detection:** the account Claude Desktop last recorded, and every account seen on this computer.
- **Guided switching** with a step-by-step progress window. You can cancel at any time, and Duolune always asks
  before it force-closes Desktop.
- **Session synchronization:** sidebar entries missing from the current account are copied in. Existing
  entries are never overwritten or deleted.
- **Backup and recovery:** every backup is checked file by file (SHA-256), and one is made before each sync and
  restore. Inspect, restore or delete backups from the Backups page. Nothing is deleted automatically.
- **Switch history** with results and recovery steps.
- **System tray** with account states, quick switching, and a light or dark icon.
- **Dark, light and system themes**, and a short introduction on first start.
- **Profile and settings export/import** as JSON, with a preview of the changes. Credentials are never
  included.
- **Diagnostics export** you review before saving it. Secrets are removed and emails masked.
- **Update checks** against GitHub Releases, once a day or on demand. Downloads are checked against the
  release's SHA-256 file.
- **Linux AppImage**, plus a script to run from source.

| | |
|---|---|
| <img src="screenshots/accounts.png" alt="Accounts page"> | <img src="screenshots/backups.png" alt="Backups page"> |
| <img src="screenshots/switching.png" alt="Switch progress window"> | <img src="screenshots/settings-updates.png" alt="Update settings"> |
| <img src="screenshots/usage.png" alt="Usage page"> | <img src="screenshots/overview-light.png" alt="Overview in the light theme"> |

## Install

### AppImage (recommended)

1. Download `Duolune-<version>-x86_64.AppImage` from the
   [latest release](https://github.com/EduardoBojer98/duolune/releases/latest).
2. Optionally check the download:
   `sha256sum -c Duolune-<version>-x86_64.AppImage.sha256`
3. Make it executable and start it:

   ```bash
   chmod +x Duolune-*-x86_64.AppImage
   ./Duolune-*-x86_64.AppImage
   ```

4. Optional: add it to your application menu with
   `./Duolune-*-x86_64.AppImage --install-desktop-entry`. This uses the file where it is now, so move it
   somewhere permanent first (for example `~/Applications/`).

It needs a system tray that supports StatusNotifierItem: Quickshell, Waybar's `tray`, KDE Plasma, or GNOME
with the AppIndicator extension. If the AppImage doesn't start because FUSE is missing, install your
distribution's `fuse3` package, or start it with `--appimage-extract-and-run`.

**Update:** Settings → Updates downloads the new AppImage, checks it, and replaces the one you are running.
The previous version is kept next to it as `….previous`. Restart Duolune to finish.

**Uninstall:**
1. Run `--remove-desktop-entry` if you added the menu entry.
2. Turn off Settings → Startup → Start at login if you turned it on.
3. Delete the AppImage.

Your profiles, settings and backups stay in `~/.config/claude-account-switcher/` until you delete that folder.

### From source

```bash
git clone https://github.com/EduardoBojer98/duolune.git ~/Applications/duolune
~/Applications/duolune/scripts/install-linux.sh
```

The installer creates a virtual environment with PySide6, links `~/.local/bin/claude-account-switcher` and adds a
menu entry and icons. To update, run `git pull` and then the installer again. To uninstall, run
`scripts/install-linux.sh --uninstall`, which keeps your data. Add `--purge` to also delete settings or backups;
it asks first.

The command, the settings folder and the menu entry keep the name `claude-account-switcher`, so earlier setups
continue to work.

## Using Duolune

- **Profiles:** Accounts → Add account. When Claude Desktop reports an account that has no profile, Duolune
  offers to name it.
- **Switching:** Overview → Switch next to an account, or the tray menu. Follow the progress window, and
  confirm the result at the end.
- **Backups:** the Backups page lists every backup with its status. Restoring asks for confirmation, needs
  Claude Desktop to be fully closed, saves the current session list first, and keeps your previous folder.
  Details: [docs/BACKUPS.md](docs/BACKUPS.md).
- **Export/import:** Settings → Advanced. An import shows every change before applying it and saves your
  current settings first. Format: [docs/EXPORT-FORMAT.md](docs/EXPORT-FORMAT.md).
- **Command line:**
  - `--status` prints what Duolune detects, as JSON.
  - `--page <name>` opens a page.
  - `--check-updates` asks GitHub for the latest release.
  - `--running` and `--quit` talk to the running app.
- **Global shortcut:** Duolune doesn't register one. Bind `claude-account-switcher --page accounts` in your
  desktop instead. In Hyprland:
  `bind = SUPER SHIFT, A, exec, claude-account-switcher --page accounts`

## Security and privacy

- Duolune never reads or changes Claude's sign-in data (cookies, tokens, keyring). Claude Desktop stays in
  charge of sign-in.
- It never changes `~/.claude` or your conversations. Its only change to Claude Desktop's files is adding
  missing entries to the session list, after a verified backup.
- Its own files live in `~/.config/claude-account-switcher/` and are private to you (mode 0700/0600).
- Its only network request is the update check: an anonymous request to GitHub's public release list. Nothing
  about you or your accounts is sent. You can turn it off.

Details: [docs/SECURITY.md](docs/SECURITY.md) · Reporting a vulnerability: [SECURITY.md](SECURITY.md)

**Terms of service:** Anthropic says plan limits "assume ordinary, individual usage", and its terms forbid
evading payment or bypassing protective measures. How you use more than one account is your decision and your
responsibility.

## Limitations

- **Sign-in is manual**, every time. Claude Desktop offers no supported way to automate it.
- **Account detection** reads Claude Desktop files that are not documented. A Desktop update can change them.
- **Usage monitoring** is not implemented. The Usage page says "Unavailable" instead of guessing.
- **Linux only**, and tested on Arch Linux. The AppImage is built on Ubuntu 22.04 to run on more distributions,
  but other distributions haven't been tested yet.
- **Windows and macOS** are not supported.
- **The AppImage is unsigned.** The `.sha256` file catches a damaged download, but it doesn't prove who made the
  file. Each release's build is attested on GitHub:
  `gh attestation verify <file> --repo EduardoBojer98/duolune`.
- **The tray** can't tell what colour your bar is. Pick the icon colour in Settings → Tray.

What has been tested where: [docs/STATUS.md](docs/STATUS.md).

## Development

Requires Python 3.11 or newer, on Linux.

```bash
python3 -m venv .venv
.venv/bin/pip install "PySide6-Essentials>=6.8" pyflakes
bin/claude-account-switcher                                           # run from the checkout
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
.venv/bin/python -m pyflakes switcher tests
```

To build the AppImage, install `pyinstaller` into `.venv`, get
[appimagetool](https://github.com/AppImage/appimagetool/releases), and run
`APPIMAGETOOL=/path/to/appimagetool packaging/appimage/build.sh`. Details are in
[docs/PACKAGING.md](docs/PACKAGING.md).

Code layout:
- `switcher/core`: accounts, settings, the switch engine. No Qt.
- `switcher/services`: backups, sync, updates, import/export. No Qt.
- `switcher/platform`: Linux integration.
- `switcher/ui`: Qt and QML.

More: [docs/UI-ARCHITECTURE.md](docs/UI-ARCHITECTURE.md) and [docs/SWITCHING.md](docs/SWITCHING.md).

## Contributing and support

- Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
- Questions and bugs: [GitHub Issues](https://github.com/EduardoBojer98/duolune/issues).

## License

[MIT](LICENSE) © 2026 Eduardo Eugen Bojer. Bundled fonts and libraries keep their own licenses: see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
