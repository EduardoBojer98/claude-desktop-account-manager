"""One data folder per account: what moves, what stays, and what happens when a step fails."""
import json
import os
import unittest

from switcher.services.logins import LoginStore

from .fakes import A, B, C, FakePlatform, tmpdir


class Logins(unittest.TestCase):
    def setUp(self):
        self.p = FakePlatform(tmpdir(self))
        self.p.running = False
        self.p.sign_in(A)
        self.p.add_sessions(A, 2)
        self.data = self.p.data
        (self.data / "Cookies").write_text(f"login of {A}")
        (self.data / "claude_desktop_config.json").write_text("settings")
        self.s = LoginStore(self.p)

    def tree(self):
        root = self.p.root
        return {str(f.relative_to(root)): f.read_text() for f in root.rglob("*") if f.is_file()}

    def test_new_account_gets_an_empty_login_and_the_shared_items(self):
        self.s.activate(B)
        self.assertEqual(sorted(p.name for p in self.data.iterdir()), ["claude-code-sessions", "claude_desktop_config.json"])
        self.assertEqual(self.data.stat().st_mode & 0o777, 0o700)
        kept = self.s.root / A
        self.assertEqual((kept / "Cookies").read_text(), f"login of {A}")
        self.assertFalse((kept / "claude-code-sessions").exists(), "shared items exist once")
        self.assertEqual(self.s.root.stat().st_mode & 0o777, 0o700)

    def test_round_trip_restores_everything(self):
        self.p.save_login(B)
        before = self.tree()
        self.s.activate(B)
        self.assertEqual((self.data / "Cookies").read_text(), f"login of {B}")
        self.assertEqual(self.p.known_accounts(), {A: 2}, "the session list came along")
        self.assertTrue(self.s.saved(A) and not self.s.saved(B))
        self.s.activate(A)
        self.assertEqual(self.tree(), before)

    def test_failed_exchange_puts_everything_back(self):
        self.p.save_login(B)
        before = self.tree()

        def no(a, b):
            raise OSError(22, "Invalid argument")
        self.p.exchange = no
        with self.assertRaises(OSError):
            self.s.activate(B)
        self.assertEqual(self.tree(), before)

    def test_crash_between_the_renames_heals(self):
        d = self.p.save_login(B)
        before = self.tree()
        os.rename(self.data / "claude-code-sessions", d / "claude-code-sessions")
        self.s.heal()
        self.assertEqual(self.tree(), before)

    def test_nothing_is_replaced(self):
        d = self.p.save_login(B)
        (d / "claude_desktop_config.json").write_text("other")
        self.s.activate(B)
        self.assertEqual((self.data / "claude_desktop_config.json").read_text(), "settings")
        self.assertEqual((self.data / "claude_desktop_config.json.old").read_text(), "other")
        stale = self.s.root / A
        self.p.sign_in(A)                       # signed in to A by hand in B's folder: two folders for A
        self.s.activate(C)
        self.assertTrue(stale.is_dir() and (self.s.root / f"{A}-2").is_dir())

    def test_abandoned_sign_in_leaves_one_empty_folder(self):
        for _ in range(3):
            self.s.activate(B)                  # nobody signs in
            self.s.activate(A)
        self.assertEqual([p.name for p in self.s.root.iterdir()], ["new"])

    def test_folder_is_found_by_what_desktop_recorded_not_by_name(self):
        os.rename(self.p.save_login(B), self.s.root / "anything")
        self.assertTrue(self.s.saved(B))
        self.p.save_login(C, signed_in=False)
        self.assertFalse(self.s.saved(C), "Desktop recorded that this login ended")
        self.assertIsNotNone(self.s.find(C))

    def test_signed_out_is_no_active_account(self):
        self.p.sign_in(A, signed_in=False)
        self.assertIsNone(self.p.active_identity())
        (self.data / "config.json").write_text(json.dumps(["not an object"]))
        self.assertIsNone(self.p.active_identity())

    def test_symlinked_data_folder_is_refused(self):
        real = self.p.root / "elsewhere"
        os.rename(self.data, real)
        self.data.symlink_to(real)
        with self.assertRaises(OSError):
            self.s.activate(B)


if __name__ == "__main__":
    unittest.main()
