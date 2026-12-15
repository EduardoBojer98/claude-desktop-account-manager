"""Account profiles (custom identity) vs technical identity, settings schema, history, diagnostics."""
import json
import unittest

from switcher.core.history import last_success, last_sync, switches
from switcher.core.journal import Journal
from switcher.core.registry import ICONS, PALETTE, AccountRegistry, RegistryError
from switcher.core.settings import DEFAULTS, SCHEMA, Settings, validate
from switcher.services import diagnostics

from .fakes import A, B, C, ORG, tmpdir


class Profiles(unittest.TestCase):
    def setUp(self):
        self.path = tmpdir(self) / "accounts.json"
        self.r = AccountRegistry(self.path)

    def reload(self):
        return AccountRegistry(self.path)

    def test_custom_names_and_full_profile_persist_after_restart(self):
        a = self.r.add("Development", A, "dev@example.com", description="Experiments", color="#a877c9", icon="flask")
        b = self.reload().get(a.id)
        self.assertEqual((b.nickname, b.email, b.description, b.color, b.icon, b.account_uuid),
                         ("Development", "dev@example.com", "Experiments", "#A877C9", "flask", A))

    def test_duplicate_display_names_are_refused_case_insensitively(self):
        a = self.r.add("Work")
        with self.assertRaisesRegex(RegistryError, "already called Work"):
            self.r.add("work")
        b = self.r.add("Personal")
        with self.assertRaises(RegistryError):
            self.r.rename(b.id, "WORK")
        with self.assertRaises(RegistryError):
            self.r.update_profile(b.id, "Work ")
        self.r.update_profile(a.id, "WORK")   # renaming itself (case change) is fine
        self.assertEqual(self.r.get(a.id).nickname, "WORK")

    def test_colors(self):
        a = self.r.add("Work")
        self.assertEqual(self.r.color_of(a), PALETTE[0], "no colour chosen: palette by position")
        self.r.update_profile(a.id, "Work", color="#5b8bd9")
        self.assertEqual(self.r.get(a.id).color, "#5B8BD9")
        for bad in ("red", "#12345", "#GGGGGG", "javascript:alert(1)"):
            with self.assertRaises(RegistryError, msg=bad):
                self.r.update_profile(a.id, "Work", color=bad)
        self.assertEqual(self.reload().get(a.id).color, "#5B8BD9")

    def test_icons(self):
        a = self.r.add("Work", icon="briefcase")
        for icon in ICONS:
            self.r.update_profile(a.id, "Work", icon=icon)
        with self.assertRaises(RegistryError):
            self.r.update_profile(a.id, "Work", icon="../../etc/passwd")
        self.r.reset_appearance(a.id)
        self.assertEqual((self.r.get(a.id).icon, self.r.get(a.id).color), ("", ""))

    def test_description_changes(self):
        a = self.r.add("Work", description="  client   work ")
        self.assertEqual(a.description, "client work")
        self.r.update_profile(a.id, "Work", description="")
        self.assertEqual(self.reload().get(a.id).description, "")
        with self.assertRaises(RegistryError):
            self.r.update_profile(a.id, "Work", description="x" * 201)

    def test_profile_edits_never_touch_identity(self):
        a = self.r.add("Work", A, org_uuid=ORG)
        self.r.mark_seen(A, ORG)
        before = (a.account_uuid, a.org_uuid, a.verified_at, a.id)
        self.r.update_profile(a.id, "Renamed", "new", "#CC6B7A", "star", "x@example.com")
        self.r.rename(a.id, "Again")
        self.r.reset_appearance(a.id)
        b = self.reload().get(a.id)
        self.assertEqual((b.account_uuid, b.org_uuid, b.verified_at, b.id), before)
        self.assertTrue(b.verified)

    def test_reorder_and_default(self):
        w, p, d = self.r.add("Work"), self.r.add("Personal"), self.r.add("Development")
        self.r.move(d.id, 0)
        self.assertEqual([a.nickname for a in self.reload().accounts], ["Development", "Work", "Personal"])
        self.r.move(d.id, 99)
        self.assertEqual(self.r.accounts[-1].id, d.id)
        self.r.set_default(p.id)
        self.r.set_default(w.id)
        self.assertEqual([a.nickname for a in self.reload().accounts if a.is_default], ["Work"])
        self.r.set_default(None)
        self.assertIsNone(self.reload().default())

    def test_pending_profile_is_linked_to_the_newly_verified_uuid(self):
        p = self.r.add("Backup")
        self.assertFalse(p.verified)
        self.r.bind(p.id, C)
        b = self.reload().get(p.id)
        self.assertEqual(b.account_uuid, C)
        self.assertTrue(b.verified)
        self.assertEqual(len(self.r.accounts), 1, "linking reuses the profile")

    def test_no_duplicate_profiles_for_a_verified_account(self):
        self.r.add("Work", B)
        with self.assertRaises(RegistryError):
            self.r.add("Work 2", B)
        other = self.r.add("Pending")
        with self.assertRaisesRegex(RegistryError, "already registered as Work"):
            self.r.bind(other.id, B)

    def test_removing_a_profile_leaves_claude_data_alone(self):
        root = self.path.parent
        sessions = root / "Claude" / "claude-code-sessions" / A / ORG
        sessions.mkdir(parents=True)
        (sessions / "local_1.json").write_text("{}")
        a = self.r.add("Work", A)
        self.r.remove(a.id)
        self.assertTrue((sessions / "local_1.json").exists())
        self.assertEqual(self.reload().accounts, [])

    def test_version_1_file_loads_with_default_appearance(self):
        self.path.write_text(json.dumps({"version": 1, "accounts": [
            {"id": "x1", "nickname": "Old", "account_uuid": A, "description": 5}]}))
        a = AccountRegistry(self.path).get("x1")
        self.assertEqual((a.nickname, a.description, a.color, a.icon), ("Old", "", "", ""))


class SettingsSchema(unittest.TestCase):
    def setUp(self):
        self.path = tmpdir(self) / "settings.json"

    def test_validation_and_coercion(self):
        self.assertEqual(validate("graceful_timeout_s", 30.0), 30, "QML numbers may arrive as floats")
        for key, bad in (("graceful_timeout_s", 0), ("graceful_timeout_s", 30.5), ("theme", "neon"),
                         ("confirm_exit", "yes"), ("app_display_name", "X"), ("nope", 1), ("log_retention", 99)):
            with self.assertRaises(ValueError, msg=(key, bad)):
                validate(key, bad)

    def test_persist_reset_and_bad_values_on_disk(self):
        s = Settings(self.path)
        s.set("theme", "light")
        s.set("close_to_tray", False)
        s2 = Settings(self.path)
        self.assertEqual((s2.get("theme"), s2.get("close_to_tray")), ("light", False))
        data = json.loads(self.path.read_text())
        data["graceful_timeout_s"] = 1          # hand-edited out of range
        data["user_note"] = "kept"
        self.path.write_text(json.dumps(data))
        s3 = Settings(self.path)
        self.assertEqual(s3.get("graceful_timeout_s"), DEFAULTS["graceful_timeout_s"])
        s3.set("debug_logging", True)
        self.assertEqual(json.loads(self.path.read_text())["user_note"], "kept")
        s3.reset()
        self.assertEqual(Settings(self.path).all(), DEFAULTS)

    def test_migration_from_phase_3_file(self):
        self.path.write_text(json.dumps({"graceful_timeout_s": 10, "notify_switch_started": False}))
        s = Settings(self.path)
        self.assertEqual(json.loads(self.path.read_text())["schema"], SCHEMA)
        self.assertEqual((s.get("graceful_timeout_s"), s.get("notify_switch_started"), s.get("theme")),
                         (10, False, "dark"))
        self.assertFalse(Settings(tmpdir(self) / "none.json").path.exists(), "no file is written for defaults")


class History(unittest.TestCase):
    def test_switches_from_the_journal_use_current_names(self):
        root = tmpdir(self)
        j = Journal(root / "journal.jsonl")
        r = AccountRegistry(root / "accounts.json")
        r.add("Personal", A)
        w = r.add("Work", B)
        j.append("op1", "PREPARING", target="Work", target_uuid=B, from_uuid=A, elapsed_s=0)
        j.append("op1", "COMPLETED", target="Work", target_uuid=B, from_uuid=A, elapsed_s=70,
                 sync={"status": "done", "copied": 3, "backup": "20261215-120000-before-sync-abcdef"})
        j.append("op2", "PREPARING", target="Personal", target_uuid=A, from_uuid=B, elapsed_s=0)
        j.append("op2", "INCONCLUSIVE", target="Personal", target_uuid=A, from_uuid=B, elapsed_s=9)
        r.rename(w.id, "Client")
        h = switches(j, r)
        self.assertEqual([(x["from"], x["to"], x["result"]) for x in h],
                         [("Client", "Personal", "Not confirmed"), ("Personal", "Client", "Completed")])
        self.assertEqual(last_success(h)["id"], "op1")
        self.assertEqual(last_sync(h)["sync"]["copied"], 3)
        self.assertEqual(j.unfinished(), [], "a not-confirmed switch is finished, not interrupted")


class Diagnostics(unittest.TestCase):
    def test_export_masks_emails_and_secrets(self):
        root = tmpdir(self)
        log = root / "switcher.log"
        log.write_text("token sk-ant-abcdefghijklmnop\nemail person@example.com\n")
        path = diagnostics.export(root / "out", diagnostics.build({"email": "someone@example.org"}, {"x": 1}, [], log))
        text = path.read_text()
        self.assertNotIn("sk-ant-abcdefghijklmnop", text)
        self.assertNotIn("person@example.com", text)
        self.assertNotIn("someone@example.org", text)
        self.assertIn("p***@example.com", text)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
