# Profiles export format

Settings → Advanced → Export writes a JSON file (mode 0600):

```json
{
  "format": "claude-desktop-account-manager/profiles",
  "version": 1,
  "app_version": "0.1.0",
  "exported": "2026-12-15T18:00:00+01:00",
  "settings": { "theme": "dark", "close_to_tray": true },
  "profiles": [
    { "name": "Work", "description": "", "color": "#7DB59D", "icon": "briefcase",
      "email": "me@work.example", "default": true, "account_uuid": "…" }
  ]
}
```

- **Included:** every preference except `last_page`, `schema` and `onboarding_done`; for each profile, its name,
  description, colour, icon, the email *you typed* (never one read from Claude Code), default flag and account UUID.
- **Never included:** credentials, tokens, cookies, session contents, history, backups.

## Import

1. The file is read (at most 1 MB) and checked: format, version, every setting against its allowed values,
   at most 50 profiles, no duplicate names or UUIDs. Any error stops the import.
2. You see the list of changes. Nothing is changed yet.
3. On Import, the current settings and profiles are saved to `settings-backups/before-import-<time>.json`.
   If that fails, nothing is imported.
4. A profile whose UUID already has a profile is updated (name, colour, icon, description, email label; never
   its identity). A profile whose name is taken by a different account is skipped. A new profile is linked to its
   UUID only if Claude Desktop has reported that account on this computer; otherwise it is created as
   "pending verification" and linked when Desktop reports it.
