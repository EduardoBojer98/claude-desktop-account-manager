# Switching

`switcher/core/engine.py` (`SwitchEngine`) is a state machine with no Qt. It advances on `tick()`: every
500 ms while a switch runs, and on every change to Claude Desktop's files. Each transition is written to the
log (`~/.config/claude-desktop-account-manager/logs/switcher.log`) and to `journal.jsonl`, and is shown in the tray
menu and the progress window.

## States

| State | What happens | Leaves when | Can fail with |
|---|---|---|---|
| PREPARING | Validates. Refuses if this instance runs inside Claude Desktop's process tree or systemd scope. Asks only if Claude Code sessions are open in Desktop or the account has no saved login (never, if `confirm_before_switch` is off). | at once, or you press Continue | — |
| CLOSING_DESKTOP | SIGTERM to Desktop's main pid only, after re-checking that the pid is still `claude-desktop`. After `graceful_timeout_s` (30 s) it **asks**: Wait longer / Force close… (two clicks) / Cancel. It never forces on its own. | no `claude-desktop` process of yours is left (helpers included) | can't tell whether Desktop runs; quit request refused |
| SYNCHRONIZING | Makes a **verified backup** and updates the target account's sidebar entries (see [BACKUPS.md](BACKUPS.md) and below), then exchanges the data folders (below). "Skipped" is shown as skipped, never as synced. | both done | Desktop open again; backup could not be made; folders can't be exchanged (everything is put back) |
| RESTARTING_DESKTOP | Launches Desktop (`desktop_command`, default `claude-desktop`). | Desktop's process runs | launch error; not running after `launch_timeout_s` (60 s) |
| WAITING_FOR_SIGN_IN | Waits 6 s for Desktop to record its state, then checks it. With a valid login this passes by itself; otherwise it asks you to sign in and names a wrong account if you pick one. | Desktop reports the target account, signed in | timeout (`sign_in_timeout_s`, 600 s) |
| FINAL_VERIFICATION | Checks the account and that Desktop still runs. | — | another account; Desktop stopped |
| COMPLETED | Desktop reports the target account, signed in. | — | — |
| INCONCLUSIVE | Switched, but nothing says it is signed in: Desktop wasn't reopened (setting), or it doesn't record it. | — | — |
| FAILED / CANCELLED | End states. FAILED names the stage and gives recovery steps. | — | — |

### Data folders

`switcher/services/logins.py`. `~/.config/Claude` is always the account in use, so Desktop's launcher, links and
paths keep working. The other accounts' folders wait in `~/.config/Claude-accounts/`, found by the account Desktop
recorded in their `config.json`, not by folder name.

1. The items in `SHARED` (session lists, Desktop settings, extensions, Claude Code and VM downloads) are renamed into
   the target's folder. Everything not listed stays with its login.
2. The two folders are exchanged in one atomic step (`renameat2` with `RENAME_EXCHANGE`).
3. The folder that was in use is named after its account.

If a step fails, the earlier ones are undone. After a crash in between, the next start or switch brings the shared
items back. Nothing is ever replaced: a name that is taken gets a number.

### Claude Code outside Desktop

`switcher/services/terminal.py`. The terminal and VS Code share one login, `~/.claude/.credentials.json`; the account it belongs to
is `oauthAccount` in `~/.claude.json`. While Desktop is closed, the login file is moved out to `~/.claude-accounts/<account>/`,
the account details are changed, and the target's login file is moved in. In that order a crash leaves no login in place,
never one under the wrong account.

- Without a saved login for the target, the terminal is signed out: run `claude` and sign in once.
- If a Claude session is open there, the login stays: a running session renews it and would write the old one back.
  Sessions with their own `CLAUDE_CONFIG_DIR` don't count.
- A problem here is shown as a warning. It never fails the switch of Desktop.

### How the app knows you are signed in

`config.json` has `lastKnownAccountUuid`, which Desktop keeps when a login ends, and `windowSizeWasSignedIn`, which it
sets to `false` about 2 s after it shows its login page (measured on Desktop 19.39161 in a sandbox). The app needs
both. They are undocumented: if the flag disappears, switches end as INCONCLUSIVE instead of claiming a sign-in.

**Rules the tests enforce:**
- No COMPLETED unless Desktop recorded the target account as signed in.
- One switch at a time.
- Switching to the active account does nothing.
- No force-close without an explicit confirmation.
- No relaunch after a failed sync.
- The account is switched only after the sync succeeded.
- Only Claude Desktop's main process is signalled, never Claude Code terminal sessions.

**Interrupted switches:** if the app stops mid-switch (crash, logout), the next start finds the unfinished
journal entry. It records the switch as failed, says the stage, and gives recovery steps. It does nothing on
its own. Quitting from the tray during a switch records it as cancelled.

## Recovery information

- Before any sidebar entry is added, changed or removed, the whole sidebar folder (`~/.config/Claude/claude-code-sessions`) is
  archived into the app's backup folder and **read back and checked file by file** (SHA-256). If that fails,
  nothing is changed and the switch stops at Synchronizing sessions.
- An entry is added only if no entry with the same file name or the same transcript id is there.
- **Archived or unarchived:** the newest state (`archiveSetAtMs`) wins. Nothing else in an existing entry changes, so
  titles and turn counts can differ between accounts.
- **Deleted:** Desktop leaves a file `deleted_<session id>` with the time. That session is removed from every account's
  list, unless it was used in any account, or a backup was restored, after that time. A marker that can't be read deletes nothing.
- Desktop's `archived-sessions.idx` is removed from a list that changed: it is a cache that Desktop writes again.
- To undo a sync, open **Backups**, pick the backup made at that time (History shows its id) and press Restore.
  See [BACKUPS.md](BACKUPS.md).
- Session history (`~/.claude/…`) is never opened by the app. Login data (cookies, `Local State`, keyring) is
  never opened: it moves inside its folder.

## Manual test of a real switch

This quits Claude Desktop, which **ends every Code-tab session in it**, including any Claude session you are
talking to there. Transcripts stay in `~/.claude`, so `claude --resume <id>` still works afterwards.

**Before you start:**
1. In each Code-tab session you want to continue, note its id (`claude --resume <id>` works afterwards).
2. Open **your own terminal**, not Claude Desktop's terminal panel and not a Claude session, and start the app
   from your launcher or with `claude-desktop-account-manager`. If it runs inside Desktop's process tree it refuses
   to switch, because it would be closed together with Desktop.
3. Check it: `claude-desktop-account-manager --status | grep -E '"inside_desktop"|"uuid"|"state"'` must show
   `"inside_desktop": false` and both accounts.
4. Name both accounts (Accounts → "Found on this computer" → Name…).
5. Optional: watch the log with `tail -f ~/.config/claude-desktop-account-manager/logs/switcher.log`.

**Run it:**
1. Press Switch next to the other account. If it has no saved login, press Continue and sign in when Desktop reopens.
2. Switch back. This time nothing should be asked (unless Claude Code sessions are open) and Desktop should reopen
   signed in, with both accounts' sessions in the sidebar.
3. Do step 2 once more without restarting Account Manager.

**If something fails:**
- The window names the stage and what to do. The log has every step.
- To go back, press Switch next to the previous account: its login is kept.
- By hand, with Claude Desktop and Account Manager closed: the folders in `~/.config/Claude-accounts/` are complete
  Claude Desktop data folders. Rename them, then move `claude-code-sessions` and the other shared items across.
- The backup made before the sync is on the Backups page.
