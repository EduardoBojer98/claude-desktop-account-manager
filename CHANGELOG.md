# Changelog

All notable changes to Duolune. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project uses [semantic versioning](https://semver.org/).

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
