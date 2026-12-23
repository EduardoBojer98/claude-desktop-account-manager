"""Moving the terminal login: a fake home folder and fake logins only."""
import json
import os
import unittest
from unittest import mock

from switcher.services import terminal as T

from .fakes import A, B, C, FakePlatform, tmpdir


class Terminal(unittest.TestCase):
    def setUp(self):
        self.p = FakePlatform(tmpdir(self))
        self.home = self.p.home
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text("mine")
        self.t = T.TerminalLogins(self.p)
        self.sign_in(A)

    def sign_in(self, uuid):
        """As /login does."""
        d = json.loads(self.t.config.read_text()) if self.t.config.exists() else {"mcpServers": {"x": {"é": 1}}, "projects": {}}
        d["oauthAccount"] = {"accountUuid": uuid, "emailAddress": f"{uuid[:1]}@x.io"}
        self.t.config.write_text(json.dumps(d))
        self.t.login.write_text(f"login {uuid}")
        os.chmod(self.t.login, 0o600)

    def tree(self):
        return {str(f.relative_to(self.home)): f.read_text() for f in self.home.rglob("*") if f.is_file()}

    def test_sign_in_once_then_both_ways(self):
        self.assertEqual(self.t.activate(B), "signed_out")
        self.assertFalse(self.t.login.exists())
        self.assertIsNone(self.t.account())
        self.sign_in(B)
        for uuid in (A, B, A):
            self.assertEqual(self.t.activate(uuid), "switched")
            self.assertEqual((self.t.account(), self.t.login.read_text()), (uuid, f"login {uuid}"))
        d = json.loads(self.t.config.read_text())
        self.assertEqual(d, {"mcpServers": {"x": {"é": 1}}, "projects": {},
                             "oauthAccount": {"accountUuid": A, "emailAddress": "a@x.io"}}, "nothing else changes")
        self.assertEqual((self.home / ".claude" / "settings.json").read_text(), "mine")
        for f in (self.t.config, self.t.login, self.t.root / B / T.CREDENTIALS, self.t.root / B / T.DETAILS):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600, f)
        self.assertEqual((self.t.root / B).stat().st_mode & 0o777, 0o700)

    def test_nothing_to_do(self):
        before = self.tree()
        self.assertEqual(self.t.activate(A), "unchanged")
        self.assertEqual(self.tree(), before)
        self.t.login.unlink()
        self.t.config.unlink()
        self.assertEqual(self.t.activate(B), "unused", "Claude Code is not used outside Desktop")

    def test_refuses_what_it_does_not_understand(self):
        def link():
            os.rename(self.t.login, self.home / "real")
            self.t.login.symlink_to(self.home / "real")

        def damaged():
            d = self.t.root / B
            d.mkdir(parents=True)
            (d / T.CREDENTIALS).write_text("login B")
            (d / T.DETAILS).write_text(json.dumps({"accountUuid": C}))
        for break_it in (lambda: self.t.config.write_text("{}"), link, damaged):
            self.setUp()
            break_it()
            before = self.tree()
            with self.assertRaises(OSError):
                self.t.activate(B)
            self.assertEqual(self.tree(), before)
        with self.assertRaises(OSError):
            self.t.activate("../x")

    def test_every_failing_step_is_undone(self):
        self.t.activate(B)
        self.sign_in(B)
        self.t.activate(A)
        state = lambda: (self.t.account(), self.t.login.read_text(), json.loads(self.t.config.read_text()),  # noqa: E731
                         self.t.saved(A), self.t.saved(B))
        before = state()
        with mock.patch.object(T, "_replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.t.activate(B)
        self.assertEqual(state(), before)
        real = os.rename

        def fail(a, b):
            if B in str(a):
                raise OSError("no")
            real(a, b)
        with mock.patch.object(T.os, "rename", fail), self.assertRaises(OSError):
            self.t.activate(B)
        self.assertEqual(state(), before)

    def test_crash_halfway_is_repaired_by_the_next_switch(self):
        self.t.activate(B)
        self.sign_in(B)
        with mock.patch.object(T, "_replace", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.t.activate(A)
        self.assertIsNone(self.t.account(), "no login in place, so none is filed under the wrong account")
        self.assertEqual(self.t.activate(B), "switched")
        self.assertEqual((self.t.account(), self.t.login.read_text()), (B, f"login {B}"))

    def test_setups_with_links_are_kept(self):
        """Settings, skills and even ~/.claude.json or ~/.claude itself can be links into a dotfiles folder."""
        dots = self.home / "dotfiles"
        dots.mkdir()
        os.rename(self.t.config, dots / "claude.json")
        self.t.config.symlink_to(dots / "claude.json")
        os.rename(self.home / ".claude", dots / "claude")
        (self.home / ".claude").symlink_to(dots / "claude")
        (dots / "claude" / "skills").symlink_to(dots)
        self.t.activate(B)
        self.sign_in(B)
        self.assertEqual(self.t.activate(A), "switched")
        self.assertTrue(self.t.config.is_symlink() and (self.home / ".claude").is_symlink())
        self.assertTrue((dots / "claude" / "skills").is_symlink())
        self.assertEqual((self.t.account(), self.t.login.read_text()), (A, f"login {A}"))


if __name__ == "__main__":
    unittest.main()
