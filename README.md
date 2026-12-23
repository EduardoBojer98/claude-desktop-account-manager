<p align="center">
  <img src="assets/claude-desktop-account-manager.svg" width="96" height="96" alt="Claude Desktop Account Manager logo">
</p>

<h1 align="center">Claude Desktop Account Manager</h1>

<p align="center"><strong>Profiles, one-click switching, session sync and verified backups for every Claude Desktop account you use.</strong></p>

<p align="center">
  <a href="https://github.com/EduardoBojer98/claude-desktop-account-manager/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/EduardoBojer98/claude-desktop-account-manager?label=release"></a>
  <a href="https://github.com/EduardoBojer98/claude-desktop-account-manager/actions/workflows/build.yml"><img alt="Build" src="https://github.com/EduardoBojer98/claude-desktop-account-manager/actions/workflows/build.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Linux" src="https://img.shields.io/badge/platform-Linux-informational">
  <img alt="Python 3.11 or newer" src="https://img.shields.io/badge/python-3.11%2B-blue">
  <img alt="Built with PySide6 and QML" src="https://img.shields.io/badge/UI-PySide6%20%2B%20QML-41CD52">
  <a href="CONTRIBUTING.md"><img alt="Pull requests welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#using-account-manager">Use</a> ·
  <a href="#security-and-privacy">Security</a> ·
  <a href="#limitations">Limitations</a> ·
  <a href="#development">Develop</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

Claude Desktop Account Manager (Account Manager for short) is a desktop companion for people who use two or more Claude Desktop accounts. There is no fixed limit on
how many. It keeps a profile for each account, shows which one Claude Desktop is on, walks you through switching, brings your Claude Code
sessions along, and makes a verified backup before it changes anything.

**Version 0.3.1** · **Linux** (tested on Arch Linux with Hyprland and Quickshell) · Windows and macOS are not
supported.

> Claude Desktop Account Manager is an independent project. It is not affiliated with, endorsed by or supported by Anthropic.

<p align="center"><img src="screenshots/overview.png" width="820" alt="Claude Desktop Account Manager's Overview page with three account profiles"></p>

## How switching works

Claude Desktop keeps one sign-in per data folder. Account Manager gives each account its own folder, so you sign in
to each account **once**. After that, a switch is one click:

1. You press Switch, click the account in the tray menu, or run `--switch NAME`.
2. Account Manager closes Claude Desktop. It asks first if Claude Code sessions are open in it.
3. It backs up the session list, adds the other account's sessions to the sidebar, and puts the target account's folder in
   place (`~/.config/Claude` is always the account in use; the others wait in `~/.config/Claude-accounts`).
4. It reopens Desktop and checks that Desktop reports the right account, signed in.

If an account has no saved login yet, or it has expired, Desktop opens on its login page and you sign in there. Use Switch instead
of signing out: signing out ends the login that is being kept.

## Features

- **Account profiles** for as many accounts as you use: a name, colour, icon, description and email label for each. Reorder them and
  pick a default. A profile is linked to an account only when Claude Desktop reports that account.
- **Account detection:** the account Claude Desktop last recorded, and every account seen on this computer.
- **One-click switching** with a saved login per account and a progress window. You can cancel at any time, and
  Account Manager always asks before it force-closes Desktop.
- **Terminal and VS Code too:** Claude Code outside Desktop follows the switch, with one sign-in per account. Settings,
  skills and conversations stay shared. An open session there keeps its login until the next switch. You can turn this off.
- **Session synchronization:** sidebar entries missing from the target account are copied in. Archiving,
  unarchiving or deleting a session in one account applies to the others at the next switch. Conversations are never changed.
- **Backup and recovery:** every backup is checked file by file (SHA-256), and one is made before each sync and
  restore. Inspect and restore backups from the Backups page, or tick several and delete them together. Automatic backups older than 30 days are
  deleted, except the 5 newest.
- **Plan usage** per account (5-hour and 7-day limits), as Claude Desktop last recorded it: on the Usage page, in the
  Overview and in the tray menu.
- **Switch history** with results and recovery steps.
- **System tray** with account states, quick switching, and a light or dark icon.
- **Dark, light and system themes**, full keyboard use, and a short introduction on first start.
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

1. Download `Claude-Desktop-Account-Manager-<version>-x86_64.AppImage` from the
   [latest release](https://github.com/EduardoBojer98/claude-desktop-account-manager/releases/latest).
2. Optionally check the download:
   `sha256sum -c Claude-Desktop-Account-Manager-<version>-x86_64.AppImage.sha256`
3. Make it executable and start it:

   ```bash
   chmod +x Claude-Desktop-Account-Manager-*-x86_64.AppImage
   ./Claude-Desktop-Account-Manager-*-x86_64.AppImage
   ```

4. Optional: add it to your application menu with
   `./Claude-Desktop-Account-Manager-*-x86_64.AppImage --install-desktop-entry`. This uses the file where it is now, so move it
   somewhere permanent first (for example `~/Applications/`).

It needs a system tray that supports StatusNotifierItem: Quickshell, Waybar's `tray`, KDE Plasma, or GNOME
with the AppIndicator extension. If the AppImage doesn't start because FUSE is missing, install your
distribution's `fuse3` package, or start it with `--appimage-extract-and-run`.

**Update:** Settings → Updates downloads the new AppImage, checks it, and replaces the one you are running.
The previous version is kept next to it as `….previous`. Restart Account Manager to finish.

**Uninstall:**
1. Run `--remove-desktop-entry` if you added the menu entry.
2. Turn off Settings → Startup → Start at login if you turned it on.
3. Delete the AppImage.

Your profiles, settings and backups stay in `~/.config/claude-desktop-account-manager/` until you delete that folder. Saved
logins stay in `~/.config/Claude-accounts/` and `~/.claude-accounts/`: to end one, switch to it and sign out in Claude Desktop before you uninstall.

### From source

```bash
git clone https://github.com/EduardoBojer98/claude-desktop-account-manager.git ~/Applications/claude-desktop-account-manager
~/Applications/claude-desktop-account-manager/scripts/install-linux.sh
```

The installer creates a virtual environment with PySide6, links `~/.local/bin/claude-desktop-account-manager` and adds a
menu entry and icons. To update, run `git pull` and then the installer again. To uninstall, run
`scripts/install-linux.sh --uninstall`, which keeps your data. Add `--purge` to also delete settings or backups;
it asks first.

**Coming from Duolune (0.1.0)?** Version 0.2.0 renamed the app. On first start it moves
`~/.config/claude-account-switcher` to `~/.config/claude-desktop-account-manager` (profiles, settings, backups and
history included) and keeps start at login on if it was. 0.1.0 can't see the new release in Settings → Updates:
download 0.2.0 once by hand.

## Using Account Manager

- **Profiles:** Accounts → Add account. When Claude Desktop reports an account that has no profile, Account Manager
  offers to name it.
- **Switching:** Overview → Switch next to an account, or the tray menu. To never be asked first, turn off Settings →
  Switching → Confirm before switching.
- **Backups:** the Backups page lists every backup with its status. Restoring asks for confirmation, needs
  Claude Desktop to be fully closed, saves the current session list first, and keeps your previous folder.
  To delete backups, tick them and press Delete….
  Details: [docs/BACKUPS.md](docs/BACKUPS.md).
- **Export/import:** Settings → Advanced. An import shows every change before applying it and saves your
  current settings first. Format: [docs/EXPORT-FORMAT.md](docs/EXPORT-FORMAT.md).
- **Command line:**
  - `--status` prints what Account Manager detects, as JSON.
  - `--switch <name or email>` switches to that account.
  - `--page <name>` opens a page.
  - `--check-updates` asks GitHub for the latest release.
  - `--running` and `--quit` talk to the running app.
- **Keyboard:** <kbd>Ctrl</kbd>+<kbd>1</kbd> to <kbd>5</kbd> open the pages, <kbd>Ctrl</kbd>+<kbd>,</kbd> opens Settings,
  <kbd>Ctrl</kbd>+<kbd>R</kbd> refreshes. Tab, Enter and Space reach everything else; Delete removes the focused backup.
- **Global shortcut:** Account Manager doesn't register one. Bind a command in your desktop instead. In Hyprland:
  `bind = SUPER SHIFT, W, exec, claude-desktop-account-manager --switch "Work"`

## Security and privacy

- Account Manager never opens or copies Claude's sign-in data (cookies, tokens, keyring). It moves whole data folders;
  each holds the login of its account, so treat `~/.config/Claude-accounts` like `~/.config/Claude`: private.
- With **Switch the terminal and VS Code too** on, it moves Claude Code's login file (`~/.claude/.credentials.json`) to and from
  `~/.claude-accounts/` without opening it, and changes the account details in `~/.claude.json`. Keep that folder private too.
- It changes nothing else in `~/.claude`, and never your conversations. In Claude Desktop's files it adds missing entries to the
  session list, after a verified backup, and moves folders during a switch.
- Its own files live in `~/.config/claude-desktop-account-manager/` and are private to you (mode 0700/0600).
- Its only network request is the update check: an anonymous request to GitHub's public release list. Nothing
  about you or your accounts is sent. You can turn it off.

Details: [docs/SECURITY.md](docs/SECURITY.md) · Reporting a vulnerability: [SECURITY.md](SECURITY.md)

**Terms of service:** Anthropic says plan limits "assume ordinary, individual usage", and its terms forbid
evading payment or bypassing protective measures. How you use more than one account is your decision and your
responsibility.

## Limitations

- **The first sign-in is manual**, and again whenever Claude ends a login (they last about four weeks).
- **One account at a time.** Switching restarts Claude Desktop, which stops the Claude Code sessions open in it.
- **Disk space:** each extra account keeps its own browser cache, up to about 1 GB. Large downloads are shared.
- **Account detection** reads Claude Desktop files that are not documented. A Desktop update can change them.
- **Claude Code outside Desktop:** only the default login is switched. A session with its own `CLAUDE_CONFIG_DIR`, an API key or
  `CLAUDE_CODE_OAUTH_TOKEN` is not affected. Logins of MCP servers are in the same file, so they belong to each account.
  claude.ai in a browser is not switched.
- **Usage** is the last value Claude Desktop recorded for each account. It has no reset times, and the accounts not in use
  don't update until you switch to them. No usage warnings yet.
- **Linux only**, and tested on Arch Linux. The AppImage is built on Ubuntu 22.04 to run on more distributions,
  but other distributions haven't been tested yet.
- **Windows and macOS** are not supported.
- **The AppImage is unsigned.** The `.sha256` file catches a damaged download, but it doesn't prove who made the
  file. Each release's build is attested on GitHub:
  `gh attestation verify <file> --repo EduardoBojer98/claude-desktop-account-manager`.
- **The tray** can't tell what colour your bar is. Pick the icon colour in Settings → Tray.

What has been tested where: [docs/STATUS.md](docs/STATUS.md).

## Development

Requires Python 3.11 or newer, on Linux.

```bash
python3 -m venv .venv
.venv/bin/pip install "PySide6-Essentials>=6.8" pyflakes
bin/claude-desktop-account-manager                                           # run from the checkout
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

Where to read more:

| Document | What it covers |
|---|---|
| [docs/SWITCHING.md](docs/SWITCHING.md) | what a switch does, step by step, and how failures are handled |
| [docs/BACKUPS.md](docs/BACKUPS.md) | backups, restore, deletion and recovery by hand |
| [docs/SECURITY.md](docs/SECURITY.md) | what the app reads, writes and never touches |
| [docs/UI-ARCHITECTURE.md](docs/UI-ARCHITECTURE.md) | layers, pages and UI rules |
| [docs/EXPORT-FORMAT.md](docs/EXPORT-FORMAT.md) | the JSON export |
| [docs/PACKAGING.md](docs/PACKAGING.md) | building and releasing the AppImage |
| [docs/STATUS.md](docs/STATUS.md) | what has been tested, and where |

## Contributing and support

- Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
- Questions and bugs: [GitHub Issues](https://github.com/EduardoBojer98/claude-desktop-account-manager/issues).

## License

[MIT](LICENSE) © 2026 Eduardo Eugen Bojer. Bundled fonts and libraries keep their own licenses: see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
