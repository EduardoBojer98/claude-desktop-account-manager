import json
import os
import stat
import unittest

from switcher.core import logs
from switcher.core.detection import AccountDetector
from switcher.core.models import Account, Identity
from switcher.core.registry import AccountRegistry, RegistryError
from switcher.core.settings import Settings
from switcher.core.verification import verify

from .fakes import A, B, C, ORG, FakePlatform, tmpdir


class Registry(unittest.TestCase):
    def setUp(self):
        self.path = tmpdir(self) / "app" / "accounts.json"
        self.r = AccountRegistry(self.path)

    def test_add_rename_reorder_default_remove_persist(self):
        a = self.r.add("Personal", A)
        b = self.r.add("Work", B, "w@example.com")
        c = self.r.add("Backup")
        self.r.rename(a.id, "  Home   base ")
        self.r.move(c.id, 0)
        self.r.set_default(b.id)
        again = AccountRegistry(self.path)
        self.assertEqual([x.nickname for x in again.accounts], ["Backup", "Home base", "Work"])
        self.assertEqual(again.default().id, b.id)
        self.assertEqual(again.get(b.id).email_source, "user")
        again.remove(c.id)
        self.assertEqual(len(AccountRegistry(self.path).accounts), 2)

    def test_file_is_private(self):
        self.r.add("Personal", A)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)

    def test_rejects_duplicates_bad_input(self):
        self.r.add("Personal", A)
        for args in (("Again", A), ("", None), ("x" * 41, None), ("Bad", "not-a-uuid")):
            with self.assertRaises(RegistryError, msg=args):
                self.r.add(*args)
        with self.assertRaises(RegistryError):
            self.r.add("Mail", None, "no-at-sign")
        with self.assertRaises(RegistryError):
            self.r.rename("missing", "x")

    def test_new_accounts_are_unverified_until_seen(self):
        a = self.r.add("Personal", A, "typed@example.com")
        self.assertFalse(a.verified, "a typed email or a known UUID is not verification")
        self.r.mark_seen(A, ORG)
        self.assertTrue(self.r.get(a.id).verified)

    def test_bind_unverified_entry_and_refuse_double_bind(self):
        x = self.r.add("Backup")
        y = self.r.add("Work", B)
        self.r.bind(x.id, A)
        self.assertTrue(self.r.get(x.id).verified)
        with self.assertRaises(RegistryError):
            self.r.bind(x.id, B)
        self.assertEqual(self.r.get(y.id).account_uuid, B)

    def test_cli_details_only_for_same_account_and_user_email_wins(self):
        a = self.r.add("Personal", A)
        b = self.r.add("Work", B, "mine@example.com")
        self.r.enrich_from_cli(A, "cli@example.com", "Org", "stripe")
        self.r.enrich_from_cli(B, "other@example.com", None, None)
        self.assertEqual((self.r.get(a.id).email, self.r.get(a.id).email_source), ("cli@example.com", "cli"))
        self.assertEqual(self.r.get(b.id).email, "mine@example.com")
        self.r.enrich_from_cli(C, "nobody@example.com", None, None)  # unknown account: no-op

    def test_corrupt_file_is_kept_aside(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("{nope")
        r = AccountRegistry(self.path)
        self.assertEqual(r.accounts, [])
        self.assertTrue(self.path.with_suffix(".json.corrupt").exists())

    def test_frequent_refresh_does_not_rewrite(self):
        self.r.add("Personal", A)
        self.r.mark_seen(A, ORG)
        before = self.path.stat().st_mtime_ns
        self.r.mark_seen(A, ORG)
        self.assertEqual(self.path.stat().st_mtime_ns, before)


class Detection(unittest.TestCase):
    def setUp(self):
        root = tmpdir(self)
        self.p = FakePlatform(root)
        self.r = AccountRegistry(root / "app" / "accounts.json")
        self.d = AccountDetector(self.p, self.r)

    def test_active_registered_and_unregistered_accounts(self):
        self.p.add_sessions(A, 3)
        self.p.add_sessions(B, 2)
        self.p.sign_in(B)
        work = self.r.add("Work", B)
        s = self.d.snapshot()
        states = {v.account_uuid: (v.state, v.session_count) for v in s.views}
        self.assertEqual(states, {B: ("active", 2), A: ("unregistered", 3)})
        self.assertEqual(s.active_view.account.id, work.id)
        self.assertTrue(self.r.get(work.id).verified, "being signed in verifies it")

    def test_three_accounts_and_unverified_entry(self):
        for u in (A, B, C):
            self.p.add_sessions(u, 1)
        self.p.sign_in(C)
        self.r.add("Personal", A)
        self.r.add("Work", B)
        self.r.add("Spare")
        s = self.d.snapshot()
        self.assertEqual([(v.label, v.state) for v in s.views],
                         [("Personal", "unverified"), ("Work", "unverified"), ("Spare", "unverified"),
                          ("Unnamed account", "active")])

    def test_signed_in_account_with_no_sidebar_folder_still_shows(self):
        self.p.sign_in(C)
        s = self.d.snapshot()
        self.assertEqual([(v.account_uuid, v.state) for v in s.views], [(C, "active")])

    def test_no_desktop_data(self):
        (self.p.data).rmdir()
        s = self.d.snapshot()
        self.assertIsNone(s.active)
        self.assertIn("Claude Desktop data folder not found", s.problems)

    def test_garbage_config_means_no_identity(self):
        (self.p.data / "config.json").write_text(json.dumps({"lastKnownAccountUuid": "../../etc"}))
        self.assertIsNone(self.d.snapshot().active)

    def test_cli_profile_fills_email_only_for_matching_account(self):
        self.p.sign_in(A)
        a = self.r.add("Personal", A)
        self.p.set_cli(B, "b@example.com")
        self.d.snapshot()
        self.assertIsNone(self.r.get(a.id).email)
        self.p.set_cli(A, "a@example.com")
        self.d.snapshot()
        self.assertEqual(self.r.get(a.id).email, "a@example.com")

    def test_snapshot_key_changes_only_when_menu_would(self):
        self.p.sign_in(A)
        k1 = self.d.snapshot().key()
        self.assertEqual(k1, self.d.snapshot().key())
        self.p.sign_in(B)
        self.assertNotEqual(k1, self.d.snapshot().key())


class Verify(unittest.TestCase):
    def test_cases(self):
        acct = Account(id="1", nickname="Work", account_uuid=B)
        self.assertTrue(verify(acct, Identity(B, ORG)).ok)
        self.assertFalse(verify(acct, Identity(A, ORG)).ok)
        self.assertFalse(verify(acct, None).ok)
        self.assertFalse(verify(Account(id="2", nickname="New"), Identity(B)).ok)


class SettingsAndLogs(unittest.TestCase):
    def test_defaults_types_and_unknown_keys(self):
        path = tmpdir(self) / "s.json"
        path.write_text(json.dumps({"graceful_timeout_s": "soon", "mine": 1}))
        s = Settings(path)
        self.assertEqual(s.get("graceful_timeout_s"), 30, "wrong type falls back to the default")
        s.set("graceful_timeout_s", 45)
        self.assertEqual(Settings(path).get("graceful_timeout_s"), 45)
        self.assertEqual(json.loads(path.read_text())["mine"], 1)
        with self.assertRaises(ValueError):
            s.set("nope", 1)
        with self.assertRaises(ValueError):
            s.set("sync_sessions", "yes")

    def test_log_redacts_secrets_and_is_private(self):
        d = tmpdir(self) / "logs"
        path = logs.setup(d)
        import logging
        key = "sk-ant-oat01-" + "Q" * 50
        logging.getLogger("t").info("token %s and Bearer abcdefgh12345678 and uuid %s", key, A)
        for h in logging.getLogger().handlers:
            h.flush()
        text = path.read_text()
        self.assertNotIn(key, text)
        self.assertNotIn("abcdefgh12345678", text)
        self.assertIn(A, text, "UUIDs are not secrets and stay readable")
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        for h in logging.getLogger().handlers:
            h.close()
        logging.getLogger().handlers.clear()


if __name__ == "__main__":
    unittest.main()
