# Switching

`switcher/core/engine.py` (`SwitchEngine`) is a state machine with no Qt. It advances on `tick()`: every
500 ms while a switch runs, and on every change to Claude Desktop's files. Each transition is written to the
log (`~/.config/claude-desktop-account-manager/logs/switcher.log`) and to `journal.jsonl`, and is shown in the tray
menu and the progress window.

## States

| State | What happens | Leaves when | Can fail with |
|---|---|---|---|
| PREPARING | Validates. Refuses if this instance runs inside Claude Desktop's process tree or systemd scope. Shows what will happen and any warnings (for example, sync turned off → skipped). | You press Continue (or `confirm_before_switch` is off) | — |
| WAITING_FOR_SIGN_IN | Opens Desktop if it is closed. Tells you to sign out and sign in as the target. Watches `config.json`. Names a wrong account if you pick one. | Desktop's account file shows the target UUID | timeout (`sign_in_timeout_s`, 600 s); Desktop can't be opened |
| VERIFYING_ACCOUNT | Checks the UUID again. If it changed in between, it goes back to waiting instead of failing. | it matches | — |
| CLOSING_DESKTOP | SIGTERM to Desktop's main pid only, after re-checking that the pid is still `claude-desktop`. After `graceful_timeout_s` (30 s) it **asks**: Wait longer / Force close… (two clicks) / Cancel. It never forces on its own. | no `claude-desktop` process of yours is left (helpers included) | can't tell whether Desktop runs; quit request refused |
| SYNCHRONIZING | Checks Desktop is completely closed (main and helper processes). Previews what is missing, then, if anything is, makes a **verified backup** and adds the missing sidebar entries (see [BACKUPS.md](BACKUPS.md)). Retries for up to 15 s while Desktop's helpers exit. "Skipped" (turned off, no data folder) is shown as skipped, never as synced. | sync done or skipped | Desktop open again; backup could not be made or verified (`backup_failed`, nothing copied); Desktop still running after 15 s |
| RESTARTING_DESKTOP | Launches Desktop (`desktop_command`, default `claude-desktop`). | Desktop's process runs | launch error; not running after `launch_timeout_s` (60 s) |
| FINAL_VERIFICATION | Collects **evidence**, then asks you (see below). | your answer | account file shows another account; Desktop stopped after the restart; you answer No |
| COMPLETED | Only after you confirmed that Desktop shows the target account. | — | — |
| INCONCLUSIVE | Every step ran, but sign-in was not confirmed: you answered Not sure, or there was no answer within `final_confirm_timeout_s` (15 min). | — | — |
| FAILED / CANCELLED | End states. FAILED names the stage and gives recovery steps. | — | — |

### Final verification: evidence versus proof

The app can observe two things. Neither proves you are signed in:

| Check | Source | What it proves |
|---|---|---|
| Process | Desktop's main process is running | Desktop started. **Not** that anyone is signed in. |
| Account file | `config.json` → `lastKnownAccountUuid` is the target, and whether Desktop rewrote the file after the restart | The last account Desktop recorded. It may keep that value on a login screen. |
| Sign-in | **You**, looking at Claude Desktop | The only confirmation the app accepts. |

The window shows these three lines and asks: *"Is it signed in as Work, and not showing a login screen?"*
- **Yes** → COMPLETED ("confirmed by you").
- **No** → FAILED at Verifying final account.
- **Not sure**, closing without answering, or no answer in 15 min → INCONCLUSIVE.

The log and the journal record the evidence lines (`final evidence: …`).

**Rules the tests enforce:**
- No COMPLETED without your answer.
- One switch at a time.
- Switching to the active account does nothing.
- No force-close without an explicit confirmation.
- No relaunch after a failed sync.
- Authentication is never rolled back.
- Only Claude Desktop's main process is signalled, never Claude Code terminal sessions.

**Interrupted switches:** if the app stops mid-switch (crash, logout), the next start finds the unfinished
journal entry. It records the switch as failed, says the stage, and gives recovery steps. It does nothing on
its own. Quitting from the tray during a switch records it as cancelled.

## Recovery information

- Before any sidebar entry is added, the whole sidebar folder (`~/.config/Claude/claude-code-sessions`) is
  archived into the app's backup folder and **read back and checked file by file** (SHA-256). If that fails,
  nothing is copied and the switch stops at Synchronizing sessions.
- Existing sidebar entries are never changed or deleted. An entry is added only if no entry with the same
  file name or the same transcript id is there.
- To undo a sync, open **Backups**, pick the backup made at that time (History shows its id) and press Restore.
  See [BACKUPS.md](BACKUPS.md).
- Session history (`~/.claude/…`) is never opened by the app. Login data (cookies, `Local State`, keyring) is
  never read or written.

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
1. Press Switch next to the other account on Overview (or right-click the tray icon and click it). The progress window opens at
   "Preparing switch" and says Desktop will be closed. Press Continue.
2. "Waiting for sign-in": in Claude Desktop, sign out, then sign in with the other account. The window
   follows along and names a wrong account if you pick one.
3. On its own it goes through:
   - Verifying account
   - Closing Claude Desktop (Desktop quits; if it takes more than the timeout, you choose Wait longer or
     Force close…)
   - Synchronizing sessions
   - Restarting Claude Desktop
4. "Verifying final account": the window shows Process, Account file and Sign-in. Look at Claude Desktop and
   answer **Yes** only if it shows the other account and not a login screen.

**Stop and report if:**
- It stays on "Waiting for sign-in" for more than about 30 s after you signed in to the right account. That
  means Desktop doesn't update `lastKnownAccountUuid` until it quits, and the agreed switch order doesn't work.
  Press Cancel switch: nothing has been closed or synced at that point.

**What to report back:**
- Did Desktop close gracefully (log: `asked Claude Desktop (pid …) to quit`, then `SYNCHRONIZING`), or did it
  need Force close?
- At sign-out, did the log show `active account: None` (UUID cleared) or no change (UUID kept)?
- Was the target account detected (`WAITING_FOR_SIGN_IN -> VERIFYING_ACCOUNT`)?
- Did sync complete (`Synced N sessions`, and a new verified entry on the Backups page)?
- Did both accounts' sessions appear in the sidebar?
- Did Desktop reopen signed in? What did the Account file line say: rewritten or unchanged?

**If something fails:**
- The window names the stage and what to do.
- The backup made before the sync is on the Backups page; Restore puts the sidebar back as it was.
- Nothing is rolled back automatically.
