"""Export and import of preferences and profiles."""
import json
import unittest

from switcher.core.registry import AccountRegistry
from switcher.core.settings import Settings
from switcher.services import profile_io as io

from .fakes import A, B, C, tmpdir


class ProfileIO(unittest.TestCase):
    def setUp(self):
        self.dir = tmpdir(self)
        self.reg = AccountRegistry(self.dir / "accounts.json")
        self.settings = Settings(self.dir / "settings.json")
        self.work = self.reg.add("Work", B, "me@work.example", description="Client work", color="#5B8BD9", icon="briefcase")
        self.reg.mark_seen(B, "org")
        self.reg.set_default(self.work.id)
        self.settings.set("theme", "light")

    def roundtrip(self):
        path = self.dir / "export.json"
        path.write_text(json.dumps(io.export(self.reg, self.settings)))
        return io.read(path)

    def test_export_holds_profiles_and_preferences_only(self):
        data = self.roundtrip()
        text = json.dumps(data)
        self.assertEqual(data["profiles"][0], {"name": "Work", "description": "Client work", "color": "#5B8BD9",
                                               "icon": "briefcase", "email": "me@work.example", "default": True,
                                               "account_uuid": B})
        self.assertEqual(data["settings"]["theme"], "light")
        self.assertNotIn("last_page", data["settings"])
        for absent in ("verified_at", "org_uuid", "token", "cookie", "cliSessionId"):
            self.assertNotIn(absent, text)

    def test_import_into_a_fresh_install(self):
        data = self.roundtrip()
        data["profiles"].append({"name": "Backup", "account_uuid": C, "color": "#B5A642"})
        data["profiles"].append({"name": "Personal", "account_uuid": A})
        reg2 = AccountRegistry(self.dir / "new" / "accounts.json")
        s2 = Settings(self.dir / "new" / "settings.json")
        p = io.plan(data, reg2, s2, detected_uuids={A})
        self.assertEqual([(c.action, c.name, c.link_uuid) for c in p.profiles],
                         [("create", "Work", None), ("create", "Backup", None), ("create", "Personal", A)],
                         "a UUID is linked only if Desktop on this computer has it")
        self.assertEqual(p.settings, {"theme": "light"})
        self.assertEqual(io.apply(p, reg2, s2), [])
        self.assertEqual([a.nickname for a in reg2.accounts], ["Work", "Backup", "Personal"])
        work = reg2.accounts[0]
        self.assertEqual((work.account_uuid, work.verified_at, work.is_default), (None, None, True))
        self.assertIsNone(reg2.accounts[2].verified_at, "linked, but never marked seen by an import")
        self.assertEqual(s2.get("theme"), "light")

    def test_import_updates_appearance_never_identity(self):
        data = self.roundtrip()
        data["profiles"][0].update(name="Job", color="#CC6B7A", icon="rocket", account_uuid=B)
        data["profiles"].append({"name": "Other", "account_uuid": B})
        with self.assertRaises(ValueError):
            io.plan(data, self.reg, self.settings, set())
        data["profiles"].pop()
        p = io.plan(data, self.reg, self.settings, set())
        self.assertEqual(p.profiles[0].action, "update")
        verified = self.work.verified_at
        io.apply(p, self.reg, self.settings)
        a = self.reg.by_uuid(B)
        self.assertEqual((a.id, a.nickname, a.color, a.icon, a.verified_at), (self.work.id, "Job", "#CC6B7A", "rocket", verified))

    def test_name_linked_to_another_account_is_skipped(self):
        data = self.roundtrip()
        data["profiles"][0]["account_uuid"] = A
        p = io.plan(data, self.reg, self.settings, {A})
        self.assertEqual(p.profiles[0].action, "skip")
        io.apply(p, self.reg, self.settings)
        self.assertEqual(self.reg.by_uuid(B).nickname, "Work")
        self.assertIsNone(self.reg.by_uuid(A))

    def test_bad_files_and_values(self):
        f = self.dir / "x.json"
        for body in ("not json", "[]", json.dumps({"format": "other"}), json.dumps({"format": io.FORMAT, "version": 9})):
            f.write_text(body)
            with self.assertRaises(ValueError):
                io.read(f)
        base = {"format": io.FORMAT, "version": 1}
        for bad in ({"profiles": [{"name": ""}]}, {"profiles": [{"name": "a"}, {"name": "A"}]}, {"settings": []},
                    {"profiles": [{"name": str(i)} for i in range(60)]}):
            with self.assertRaises(ValueError):
                io.plan({**base, **bad}, self.reg, self.settings, set())
        p = io.plan({**base, "settings": {"theme": "neon", "made_up": 1, "graceful_timeout_s": 1, "last_page": "x"}},
                    self.reg, self.settings, set())
        self.assertEqual(p.settings, {})
        self.assertEqual(len(p.setting_notes), 4)
        p = io.plan({**base, "profiles": [{"name": "X", "color": "red", "icon": "nope"}]}, self.reg, self.settings, set())
        problems = io.apply(p, AccountRegistry(self.dir / "r.json"), self.settings)
        self.assertEqual(len(problems), 1, "an invalid colour is reported, not saved")
        self.assertTrue(problems[0].startswith("X: "))

    def test_backup_before_import_is_private(self):
        path = io.backup_current(self.dir, self.reg, self.settings)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(path.read_text())["profiles"][0]["name"], "Work")


if __name__ == "__main__":
    unittest.main()
