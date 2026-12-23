# Changelog

All notable changes to Claude Desktop Account Manager (called Duolune in 0.1.0). The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project uses [semantic versioning](https://semver.org/).

## [0.3.1] - unreleased

### Fixed
- The AppImage aborted at start on X11 on distributions with a newer libxkbcommon than Ubuntu's, such as Arch Linux
  (`xkb_context_ref: Assertion 'ctx->refcnt' failed`). It now uses the system's libxkbcommon. Wayland was not affected.

## [0.3.0] - 2026-12-23

### Added
- **One-click switching.** Each account keeps its own Claude Desktop data folder, so you sign in to it once. A
  switch closes Desktop, exchanges the two folders, brings the session list, settings and downloads along, and
  reopens Desktop. The app asks first only when Claude Code sessions are open or a sign-in is needed.
- `--switch NAME` (profile name or email) for a keyboard shortcut or a script.
- **The terminal and VS Code follow the switch.** Claude Code's login outside Desktop is moved along, with one sign-in per
  account; settings and conversations stay shared. Skipped while a Claude session is open there. Can be turned off.
- **Plan usage** per account (5-hour and 7-day limits) on the Usage page, in the Overview and in the tray menu. It is read
  from a file Claude Desktop writes: no login, no network request, no estimate.
- The Accounts page and `--status` show which accounts have a saved login.
- **Delete several backups at once.** Tick them on the Backups page and press Delete…, or press the Delete key on one. The
  confirmation says how much is deleted and warns when no usable backup would be left. Deleting waits while a switch runs or
  a cut-off restore is unfinished.
- Keyboard and screen readers: the theme, colour and icon choices, Settings tabs and lists work with Tab, Enter and Space;
  pages scroll to the focused control; every switch and field has a name.

### Changed
- Automatic backups older than 30 days are deleted after a sync, except the 5 newest usable ones. Backups you made yourself
  are kept.
- The app reads from Claude Desktop whether it is signed in, so it no longer asks you to confirm each switch. The
  "Final confirmation timeout" setting is gone. A login page is no longer shown as an active account.
- The progress window closes by itself after a clean switch. When a switch fails, what to do is shown with what went wrong.
- Clearer pages: stronger text contrast, aligned columns, a larger Switch button, and fewer repeated banners and labels.
- Enter on a delete confirmation answers Cancel, not Delete.
- About shows the license (MIT) and the project page.
- Don't sign out in Claude Desktop to change account any more: that ends the login being kept.

### Fixed
- In a small window, Settings → About and the buttons of some accounts could not be reached, History hid the account switched
  to, and the account editor was cut off.
- The progress window kept the old theme when you changed it.
- Sessions deleted in one account came back at the next switch. Deleting, archiving and unarchiving now apply to all
  accounts, after the usual verified backup.
- Signing out by hand while the app waits for Continue ended the login without a word. The window now says not to, and
  tells you when it happened.
- A second switch hung at "Closing Claude Desktop" until the app was restarted: the Desktop it had started stayed
  in the process list after exiting and was counted as still running.

## [0.2.0] - 2026-12-16

### Changed
- **New name: Claude Desktop Account Manager** (was Duolune), because the app handles any number of accounts,
  not two. The command, settings folder, menu entry, start-at-login entry, AppImage and repository are now
  `claude-desktop-account-manager`.
- **New logo:** one solid disc (the account Claude Desktop is on) in front of smaller rings (your other accounts).
  The tray uses the same mark; while switching, the disc turns into a rotating arc.

### Migration from 0.1.0
- On first start, `~/.config/claude-account-switcher` is renamed to `~/.config/claude-desktop-account-manager`
  (one rename: profiles, settings, backups and history move together). Paths in the switch history are updated.
  If both folders exist, nothing is moved.
- An enabled start-at-login entry from 0.1.0 is replaced by one for the new command; a disabled one is removed.
- `--install-desktop-entry` removes the 0.1.0 menu entry and icons it wrote.
- Profile exports from 0.1.0 still import.
- The 0.1.0 update check can't see this release (the name and repository changed): download it once by hand.

### Fixed
- The AppImage built on Ubuntu 22.04 failed to open its window on Arch Linux ("EGL not available"): it now uses
  the system's C++ runtime, so the graphics drivers load.
- The update check failed on distributions that keep CA certificates outside `/usr/lib/ssl`; it now finds the
  system's certificate bundle.

## [0.1.0] - 2026-12-15

First public release. Linux only (tested on Arch Linux with Hyprland and Quickshell).

### Added
- **Account profiles:** name, colour, icon, description and an email label for each Claude Desktop account;
  reorder, set a default, remove. A profile links to an account only when Claude Desktop reports it.
- **Account detection:** the account Claude Desktop last recorded, and the accounts seen on this computer, read
  from Desktop's local files.
- **Guided switching:** you sign out and in inside Claude Desktop; Duolune checks the account, closes Desktop,
  adds the other account's sessions to the sidebar and reopens it. You confirm the result. Force-closing always
  asks first.
- **Session synchronization:** missing sidebar entries are copied; existing entries are never overwritten or
  deleted; `~/.claude` is never changed.
- **Backup and recovery:** a verified backup (SHA-256 per file) before every sync and restore; a Backups page
  to inspect, restore or delete them; recovery after a cut-off restore. No automatic deletion.
- **Switch history** with results and recovery steps.
- **Tray icon** with states, a menu and quick switching; light or dark glyph.
- **Window** with Overview, Accounts, Usage, History, Backups and Settings; dark, light or system theme;
  first-run introduction.
- **Profiles and settings export/import** (JSON, no credentials), with a preview of the changes and a backup of
  your current settings.
- **Diagnostics report** you review before saving; secrets removed, emails masked.
- **Update checks** against GitHub Releases: once a day (can be turned off) or on demand. Downloads are checked
  against the release's SHA-256 file; the AppImage can replace itself and keeps the previous version.
- **Linux AppImage**, an install script for running from source, and an optional menu entry for the AppImage.

### Known limitations
- Claude Desktop has no supported way to switch accounts, so signing in is always done by you.
- Usage monitoring is not implemented ("Usage unavailable").
- Windows and macOS are not supported.
- The AppImage is unsigned and has been tested only on the system it was built for (see the release notes).

[0.1.0]: https://github.com/EduardoBojer98/duolune/releases/tag/v0.1.0
