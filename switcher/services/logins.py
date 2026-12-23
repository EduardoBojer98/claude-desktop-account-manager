"""One Claude Desktop data folder per account, so switching needs no new sign-in.

~/.config/Claude is always the folder of the account in use. The others wait in ~/.config/Claude-accounts/, each
complete and signed in. A switch exchanges two whole folders while Desktop is closed. The app never opens, copies
or changes the login files inside them.

SHARED is what every account uses on this computer: it moves along to the folder in use, so session lists, settings
and the large downloads exist once. Anything not listed stays with its login, so an unknown new file can't leak from
one account to the other.

shortcut: relies on Claude Desktop's undocumented file layout; re-check SHARED after Desktop updates.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from switcher.core.models import Identity
from switcher.core.storage import ensure_private_dir
from switcher.platform.base import recorded_identity

log = logging.getLogger(__name__)

FOLDER = "Claude-accounts"
NEW = "new"     # a folder nobody has signed in to yet
SHARED = (
    "claude-code-sessions", "local-agent-mode-sessions", "scratch-workspaces", "scheduled-task-grants",
    "side-session-notes", "git-worktrees.json", "git-shadow", "ccd-session-presets.json", "plugin-list",
    "claude_desktop_config.json", "Claude Extensions", "Claude Extensions Settings",
    "claude-code", "claude-code-vm", "vm_bundles",
)


def _free(folder: Path, name: str) -> Path:
    """folder/name, or folder/name-2, -3… if taken: nothing is ever replaced."""
    p, n = folder / name, 2
    while os.path.lexists(p):
        p, n = folder / f"{name}-{n}", n + 1
    return p


class LoginStore:
    def __init__(self, platform):
        self.platform = platform

    @property
    def root(self) -> Path:
        return self.platform.claude_data_dir().parent / FOLDER

    def folders(self) -> list[Path]:
        try:
            return [d for d in self.root.iterdir() if d.is_dir() and not d.is_symlink()]
        except OSError:
            return []

    def find(self, account_uuid: str) -> Path | None:
        """The waiting folder of this account, by what Desktop recorded in it (folder names are only for people)."""
        found = [(i.signed_in is not False, (d / "config.json").stat().st_mtime_ns, d)
                 for d in self.folders() if (i := recorded_identity(d)) and i.account_uuid == account_uuid]
        return max(found)[2] if found else None

    def identity(self, account_uuid: str) -> Identity | None:
        d = self.find(account_uuid)
        return recorded_identity(d) if d else None

    def saved(self, account_uuid: str) -> bool:
        """True if a switch to this account should need no sign-in. Desktop can still find the login expired."""
        i = self.identity(account_uuid)
        return i is not None and i.signed_in is not False

    def heal(self) -> None:
        """A crash between the renames of activate() leaves shared items in a waiting folder: bring them back.
        Call only while Desktop is closed."""
        data = self.platform.claude_data_dir()
        for d in self.folders():
            for name in SHARED:
                if os.path.lexists(d / name) and not os.path.lexists(data / name):
                    os.rename(d / name, data / name)
                    log.warning("brought %s back from %s after an interrupted switch", name, d.name)

    def activate(self, account_uuid: str) -> None:
        """Put this account's folder in use; without one, an empty folder to sign in to. Desktop must be closed.
        Raises OSError with everything back where it was."""
        data, here = self.platform.claude_data_dir(), recorded_identity(self.platform.claude_data_dir())
        if data.is_symlink():
            raise OSError(f"{data} is a symbolic link")
        if here and here.account_uuid == account_uuid:
            return
        self.heal()
        slot = self.find(account_uuid)
        if slot is None:
            if here is None:
                return      # nobody has signed in to the folder in use: sign in there
            ensure_private_dir(self.root)
            slot = self.root / NEW
            if recorded_identity(slot):
                slot = _free(self.root, NEW)
            slot.mkdir(mode=0o700, exist_ok=True)
        moved = []
        try:
            for name in SHARED:
                src, dst = data / name, slot / name
                if not os.path.lexists(src):
                    continue
                if os.path.lexists(dst):
                    os.rename(dst, _free(slot, f"{name}.old"))
                os.rename(src, dst)
                moved.append((src, dst))
            self.platform.exchange(data, slot)
        except OSError:
            for src, dst in reversed(moved):
                os.rename(dst, src)
            raise
        try:    # slot now holds the folder that was in use: name it after its account
            os.rename(slot, _free(self.root, here.account_uuid if here else NEW))
        except OSError as e:
            log.warning("could not rename %s: %s", slot.name, e)
