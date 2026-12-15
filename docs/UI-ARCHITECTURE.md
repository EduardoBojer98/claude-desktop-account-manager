# Application window: architecture

The window and the tray are two views onto the same services. The app is standalone: it needs only Python and
PySide6 (or a frozen build of both).

## Layers

```
core/        (no Qt)  registry (accounts + profiles), settings (schema, validation, migration),
                      history (switch history from journal.jsonl), engine, detection, verification
services/    (no Qt)  backups (verified store, restore, recovery), session_sync (adds missing sidebar entries),
                      profile_io (export/import), updater (GitHub Releases), notifications, diagnostics
platform/             paths, Desktop lifecycle, start at login (Linux: XDG autostart)
ui/backend.py         Backend(QObject): read-only data for QML + slots that call core. No business logic.
ui/controller.py      Controller: tray, main window, engine, file watching, lifecycle (close to tray, quit)
ui/main_window.py     loads Main.qml, show / hide / restore
ui/qml/               Main.qml, pages/, components/, Theme.qml (tokens; dark + light)
```

QML never writes files and never decides anything. It calls `backend.<slot>()`. Each slot returns `""` on
success or an error message to show inline. Python validates every value: QML input is untrusted.

## Account identity vs profile

One record per account in `accounts.json` (registry v2, migrated from v1 on load):

| Technical identity (set by detection only) | Custom profile (set by you) |
|---|---|
| `account_uuid` (the permanent key) | `nickname` (display name) |
| `org_uuid` | `description` |
| `verified_at` (Desktop reported it signed in) | `color`, `icon` |
| `email` from the CLI (`email_source: "cli"`) | `email` label (`email_source: "user"`) |
| | order (position in the list), `is_default` |

- Editing a profile goes through `registry.update_profile()`, which can't change the identity fields.
- A profile can be created before sign-in (pending verification). It is bound to a UUID only when Desktop
  reports that UUID as signed in.
- A UUID can belong to only one profile, and display names must be unique (case-insensitive).
- Removing a profile only deletes its `accounts.json` entry. The sidebar folder, transcripts and login are
  untouched.

## Account states shown everywhere

The app can read only which account UUID Claude Desktop last recorded. That is evidence, not proof of
sign-in (Desktop may keep it on its login screen), so no label says "signed in" or "verified".

| State | Meaning |
|---|---|
| Active in Desktop / Last active | Desktop's account file names this UUID now (Last active: Desktop is closed) |
| Seen in Desktop | Desktop's account file has named this UUID before |
| Not seen yet | Linked to a UUID found on disk, never named in the account file |
| Pending verification | Profile with no UUID yet |
| Unnamed | Desktop has a folder for this UUID, but it has no profile |

Sign-in is shown separately: **Confirmed by you** (with the time) when a switch to that UUID ended with your
"Yes, it shows …" answer, otherwise **Not confirmed**. Only confirmed accounts get a filled status dot.

## Pages

- **Overview:** active account (name, email label, organisation, verification), Desktop status, number of
  accounts, last successful switch, and one compact row per account with Switch.
- **Accounts:** list ordered by drag and drop; Add, Edit (dialog with live preview), Set default, Remove
  (with a warning), plus UUID, org UUID, sessions and last active.
- **Usage:** one row per account. "Usage unavailable" with the reason. Nothing is simulated.
- **History:** switches from `journal.jsonl`: from, to, time, duration, result, sync, failure, recovery. A
  detail panel opens for one switch.
- **Backups:** every backup with its status (verified, checked, incomplete, corrupted), the recommended one, and
  a detail dialog to restore or delete (both confirmed). A banner reports a restore that was cut off.
- **Settings:** General, Startup, Tray, Switching, Notifications, Claude Desktop, Advanced (export/import,
  diagnostics with preview), About (version, platform, licenses, "Show introduction").
- **Introduction** (`Onboarding.qml`): three short steps on the first start, skippable; sets `onboarding_done`.

## Lifecycle

- Launcher / `claude-desktop-account-manager`: opens the window. If the app is already running, it sends `show [page]`
  to the running instance over the local socket. `--quit` sends `quit`; `--running` only asks.
- The app writes its PID to `$XDG_RUNTIME_DIR/claude-desktop-account-manager.pid` (0600) and removes it on exit, but
  only if it still holds its own PID.
- Nothing switches or syncs at startup. A switch that was cut off by a quit or crash is recorded as such and shown
  on the next start; a cut-off restore shows a banner.
- `--hidden` (used by start at login when "Launch minimized" is on): starts in the tray only.
- Closing the window hides it when "Keep running in the tray" is on; otherwise it quits (asking first if
  "Confirm before exiting" is on).
- Tray left-click opens or restores the window; right-click opens the native menu. Tray → Quit always exits.

## Platform status

Start at login is implemented for Linux (XDG autostart). Windows (Startup folder / Run key) and macOS (Login
Items) are adapter stubs and are shown as "not available on this platform yet".

## Brand

`scripts/build-icons.py` draws every icon from one geometry: a disc (the account Desktop is on) and a ring (the
other account), with the ring knocked out of the disc. App icon: on a dark rounded tile (`assets/*.svg`, PNG
16–512, `.ico`, `.icns`). Tray and symbolic: the glyph alone (`assets/tray/`, `-symbolic.svg`). The live tray icon
is drawn in `ui/icons.py` with the same geometry, in the bar's text colour, plus a status dot.
