# Privacy and security

## What the app reads

| Source | What | Why |
|---|---|---|
| `~/.config/Claude/config.json` | `lastKnownAccountUuid`, `lastActiveOrgUuid` | which account Desktop is on (evidence, not proof of sign-in) |
| `~/.config/Claude/claude-code-sessions/` | folder names, entry files | accounts seen on this computer; backup and sync |
| `~/.claude.json` | `oauthAccount` email, org name, plan for the same UUID | profile details, if the Claude Code CLI uses the same account |
| `/proc` | process names and owners | whether Claude Desktop is running |

It never reads cookies, tokens, the keyring, KWallet or `~/.claude/.credentials.json`, and never changes
`~/.claude` or Claude's sign-in state.

## What the app writes

Everything lives in `~/.config/claude-desktop-account-manager` (folders 0700, files 0600):

| Path | Contents |
|---|---|
| `accounts.json` | profiles: name, description, colour, icon, email label, account/org UUIDs |
| `settings.json` | preferences |
| `journal.jsonl` | switch history |
| `logs/switcher.log` | log (rotated; token-shaped strings are masked) |
| `backups/` | session-list backups ([BACKUPS.md](BACKUPS.md)) |
| `settings-backups/` | your settings before each import |
| `diagnostics/` | reports, only when you export diagnostics |
| `update-check.json` | the last update check result (versions and release links only) |

Outside it: `$XDG_RUNTIME_DIR/claude-desktop-account-manager.pid` (0600, so the uninstaller can find the app), and,
only if you turn on start at login, `~/.config/autostart/claude-desktop-account-manager.desktop`.

The only change to Claude Desktop's own files: during a switch, and after a verified backup, missing entries are
added to `claude-code-sessions/<account>/<org>/`. Existing entries are never changed or deleted. A restore,
which you start yourself, replaces that one folder and keeps the old one next to it.

## Network

One kind of request only: the update check (`switcher/services/updater.py`).
- `GET https://api.github.com/repos/EduardoBojer98/claude-desktop-account-manager/releases`, anonymous (no token, no cookies), with the
  header `User-Agent: Claude Desktop Account Manager/<version>`. Nothing about you or your accounts is sent.
- Automatically at most once a day while the app runs, the first time a couple of minutes after it starts; or
  when you press "Check now". Turn it off in Settings → Updates.
- Downloads happen only when you press Download: over HTTPS, only from this repository's release downloads,
  into your Downloads folder, and checked against the release's `.sha256` file. A file that doesn't match is
  deleted. The `.sha256` file lives in the same release, so it catches damage, not a forged release; build
  provenance can be checked with `gh attestation verify`.
- Installing an update (AppImage only) replaces the AppImage file in one rename and keeps the old one as
  `<name>.previous`. It never touches your settings, profiles, backups, Claude's files or `~/.claude`.

## Diagnostics export

Settings → Advanced → Export diagnostics shows the whole report before saving it. It holds the app status,
settings, the last 50 switches and the last 300 log lines. Token-shaped strings are removed, emails are masked
(`e***@example.com`) and your home folder is written as `~`. Account UUIDs are included: they identify an
account but grant no access. Nothing is uploaded.

## Processes

Subprocesses run with explicit argument lists, never through a shell. The app sends SIGTERM only to Claude
Desktop's main process, and only during a switch you started. Force-closing always needs your click.
