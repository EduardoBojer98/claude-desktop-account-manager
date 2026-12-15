# Backups and recovery

Switching accounts never touches your conversations: transcripts and memory live in `~/.claude`, which the
app never opens. The only Claude data the app changes is Claude Desktop's **sidebar list**
(`~/.config/Claude/claude-code-sessions/<account>/<org>/local_*.json`), when it adds the other account's
sessions after a switch. Every such change is preceded by a verified backup.

## Where backups are

`~/.config/claude-desktop-account-manager/backups/` (private to you: folders 0700, files 0600). One folder per
backup:

| File | What it is |
|---|---|
| `sessions.tar.gz` | The whole sidebar folder, as it was |
| `manifest.json` | When and why it was made, by which switch (operation id), the app version, and every file's size and SHA-256 |

The folder name says when and why: `20261215-154242-before-sync-3fa9c1`.

## When backups are made

- **Before a session sync**, during a switch, if there is anything to add. No backup, no copy.
- **Before a restore**: a safety copy of the sidebar as it is right now. If it fails, the restore doesn't start.

Backups are never deleted automatically. There is no retention limit: you delete them yourself on the
Backups page. A backup of the sidebar is small (a few hundred KB).

## What "verified" means

A backup is **Verified** only when its archive was read back completely and every file matched the checksum
recorded in its manifest. The app checks this when it makes the backup and again every time it lists it.

| Status | Meaning | Can be restored |
|---|---|---|
| Verified | Archive and manifest agree, file by file | Yes |
| Checked (older format) | Made by version 0.1.0, which wrote no manifest. The archive was read completely and is undamaged (gzip checksum), but there are no per-file checksums | Yes |
| Incomplete | No valid manifest: it was cut off while being made | No |
| Corrupted | The archive can't be read, or its files don't match the manifest | No |

The **recommended** backup is the newest verified one made before a sync: the sidebar as it was before the
app last changed it.

## Restoring

Open **Backups**, select a backup, press **Restore…** and confirm. The app then:

1. Refuses unless Claude Desktop is **completely** closed, helper processes included. If it can't tell, it refuses.
2. Checks the backup again.
3. Makes a verified safety backup of the current sidebar. If that fails, it stops: nothing changed.
4. Unpacks the backup into a staging folder next to the sidebar folder, refusing anything outside
   `claude-code-sessions/` and any link, then checks every unpacked file against the backup.
5. Renames the current folder to `claude-code-sessions.before-restore-<id>` (kept, not deleted) and moves the
   staging folder into place.
6. Checks the restored folder against the backup, byte for byte.

What a restore changes: the sidebar goes back to exactly that moment. Sessions added to the sidebar since
then disappear from the **list** only; their transcripts stay in `~/.claude` and `claude --resume <id>`
still works. Sign-in and settings are not affected.

### If a restore is cut off

Each step is recorded in `backups/restore-in-progress.json`. On the next start the app reports it. **Finish
recovery** on the Backups page puts a complete sidebar folder back: the restored one if the swap finished,
otherwise the folder you had before. Nothing else is restored automatically.

## Recovering by hand

If the app can't run, close Claude Desktop completely and, in a terminal:

```bash
cd ~/.config/Claude
mv claude-code-sessions claude-code-sessions.before-manual-restore
tar -xzf ~/.config/claude-desktop-account-manager/backups/<backup>/sessions.tar.gz
```

For an older-format backup, the archive is the `claude-code-sessions-backup-<time>.tar.gz` file itself.
