"""Switch the login of Claude Code outside Desktop (terminal, VS Code) together with Desktop.

Claude Code has one login for this user: ~/.claude/.credentials.json (never opened here, only moved) and the account's
details under "oauthAccount" in ~/.claude.json. The other accounts' logins wait in ~/.claude-accounts/<account uuid>/.
Settings, skills and conversations stay in ~/.claude, shared by all accounts.

A login file in place always belongs to the account named in ~/.claude.json: the file is moved out, then the name is
changed, then the other file is moved in. A crash in between leaves no login in place, which the next switch repairs.

Call activate() only while no Claude Code runs: a running one renews its login and would write the old account's back.

shortcut: default locations only (no CLAUDE_CONFIG_DIR), and an undocumented file layout; re-check after updates.
"""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from switcher.core.models import is_uuid
from switcher.core.storage import ensure_private_dir, write_json

CREDENTIALS = ".credentials.json"
DETAILS = "account.json"


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class TerminalLogins:
    def __init__(self, platform):
        self.platform = platform
        self.root = platform.home / ".claude-accounts"
        self.login = platform.home / ".claude" / CREDENTIALS
        self.config = platform.home / ".claude.json"

    def account(self) -> str | None:
        """The account Claude Code is signed in to outside Desktop."""
        p = self.platform.cli_profile() if self.login.is_file() else None
        return p.account_uuid if p else None

    def saved(self, account_uuid: str) -> bool:
        return (self.root / account_uuid / CREDENTIALS).is_file()

    def activate(self, account_uuid: str) -> str:
        """"unchanged" | "switched" | "signed_out" (no saved login: the user signs in once) | "unused" (Claude Code has
        no login at all). Raises OSError with everything back where it was."""
        if not is_uuid(account_uuid):
            raise OSError("not an account id")
        here, saved = self.account(), self.saved(account_uuid)
        if here == account_uuid:
            return "unchanged"
        if self.login.is_symlink():
            raise OSError(f"{self.login} is a symbolic link")
        if self.login.exists() and here is None:
            raise OSError("can't tell which account its login belongs to")
        if here is None and not saved:
            return "unused"
        config = self.config.resolve()
        before = config.read_bytes()
        try:
            data = json.loads(before)
            details = json.loads((self.root / account_uuid / DETAILS).read_bytes()) if saved else None
            if not isinstance(data, dict) or (saved and details["accountUuid"] != account_uuid):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise OSError("its account details can't be read") from None
        kept = None
        if here:
            ensure_private_dir(self.root)
            write_json(self.root / here / DETAILS, data["oauthAccount"])
            kept = self.root / here / CREDENTIALS
            os.replace(self.login, kept)     # an older login of the same account may be there: this one is newer
        written = False
        try:
            data.pop("oauthAccount", None)
            if saved:
                data["oauthAccount"] = details
            _replace(config, json.dumps(data, indent=2, ensure_ascii=False).encode())
            written = True
            if saved:
                os.rename(self.root / account_uuid / CREDENTIALS, self.login)
        except OSError:
            if written:
                _replace(config, before)     # if this fails too, no login is in place: safe, and kept in its folder
            if kept:
                os.rename(kept, self.login)
            raise
        return "switched" if saved else "signed_out"
