# Privacy and security

## What the app reads

| Source | What | Why |
|---|---|---|
| `config.json` in `~/.config/Claude` and `~/.config/Claude-accounts/*` | `lastKnownAccountUuid`, `lastActiveOrgUuid`, `windowSizeWasSignedIn` | which account a folder belongs to and whether it is signed in |
| `~/.config/Claude/claude-code-sessions/` | folder names, entry files | accounts seen on this computer; backup and sync |
| `plan-usage-history.json` in the same folders | usage percentages, time, organization | the Usage page |
| `~/.claude.json` | `oauthAccount` email, org name, plan for the same UUID | profile details, if the Claude Code CLI uses the same account |
| `/proc` | process names and owners | whether Claude Desktop is running |

It never uses other keys of `config.json`, never opens cookies, tokens, the keyring, KWallet or
`~/.claude/.credentials.json`. Of each running `claude` process it reads one environment variable, `CLAUDE_CONFIG_DIR`.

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

Changes to Claude Desktop's own files, only during a switch: whole data folders are exchanged between
`~/.config/Claude` and `~/.config/Claude-accounts/` (0700). **Each waiting folder holds a valid Claude login**, exactly as
Desktop stored it; keep it out of backups you share. Removing a profile or uninstalling doesn't delete these folders.
Also, after a verified backup, missing entries are added to `claude-code-sessions/<account>/<org>/`, newer archive states are applied there, and sessions
deleted in one account are removed from every account's list. A restore,
which you start yourself, replaces that one folder and keeps the old one next to it.

Changes to Claude Code's files, only during a switch and only with "Switch the terminal and VS Code too" on:
`~/.claude/.credentials.json` is moved (never opened) to `~/.claude-accounts/<account>/` and the target's file is moved in;
`oauthAccount` in `~/.claude.json` is changed to match, and nothing else in it. **Each waiting folder holds a valid login.**
If you have a rule that keeps tools away from `~/.claude/.credentials.json`, add `~/.claude-accounts/` to it.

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
