"""0.2.0 renamed the app (Duolune / claude-account-switcher -> claude-desktop-account-manager): old installs carry over."""
import json
import os
import unittest

from switcher.platform import desktop_entry as de
from switcher.platform.linux import LinuxPlatform, move_old_config
from switcher.services import profile_io

from .fakes import tmpdir


class ConfigFolder(unittest.TestCase):
    def setUp(self):
        self.cfg = tmpdir(self) / "cfg"
        self.old, self.new = self.cfg / "claude-account-switcher", self.cfg / "claude-desktop-account-manager"
        (self.old / "backups").mkdir(parents=True)
        (self.old / "settings.json").write_text('{"schema": 4}')
        (self.old / "backups" / "b.tar.gz").write_bytes(b"data")
        (self.old / "journal.jsonl").write_text(json.dumps({"undo": f"tar -xzf '{self.old}/backups/b.tar.gz'",
                                                            "other": "/elsewhere/claude-account-switcher/x"}) + "\n")

    def test_moves_the_old_folder_once_and_updates_history_paths(self):
        p = LinuxPlatform(home=self.cfg.parent, env={"XDG_CONFIG_HOME": str(self.cfg)})
        self.assertEqual(p.app_config_dir(), self.new)
        self.assertFalse(self.old.exists())
        self.assertEqual((self.new / "backups" / "b.tar.gz").read_bytes(), b"data")
        j = json.loads((self.new / "journal.jsonl").read_text())
        self.assertEqual(j["undo"], f"tar -xzf '{self.new}/backups/b.tar.gz'")
        self.assertEqual(j["other"], "/elsewhere/claude-account-switcher/x", "only paths into the moved folder")
        self.assertEqual(os.stat(self.new / "journal.jsonl").st_mode & 0o777, 0o600)
        self.assertFalse(move_old_config(self.old, self.new), "nothing left to move")

    def test_leaves_both_alone_when_the_new_folder_already_exists(self):
        self.new.mkdir()
        self.assertFalse(move_old_config(self.old, self.new))
        self.assertTrue((self.old / "settings.json").exists())

    def test_ignores_a_link(self):
        link = self.cfg / "linked"
        link.symlink_to(self.old)
        self.assertFalse(move_old_config(link, self.new))
        self.assertFalse(self.new.exists())


class StartAtLogin(unittest.TestCase):
    def setUp(self):
        self.cfg = tmpdir(self) / "cfg"
        (self.cfg / "autostart").mkdir(parents=True)
        self.old = self.cfg / "autostart" / "claude-account-switcher.desktop"
        self.p = LinuxPlatform(home=self.cfg.parent, env={"XDG_CONFIG_HOME": str(self.cfg)})

    def test_an_enabled_old_entry_is_taken_over(self):
        self.old.write_text("[Desktop Entry]\nExec=/x/claude-account-switcher --hidden\nX-GNOME-Autostart-enabled=true\n")
        self.assertTrue(self.p.take_old_autostart())
        self.assertFalse(self.old.exists())
        self.assertFalse(self.p.take_old_autostart(), "only once")

    def test_a_disabled_old_entry_is_removed_and_stays_off(self):
        self.old.write_text("[Desktop Entry]\nExec=x\nX-GNOME-Autostart-enabled=false\n")
        self.assertFalse(self.p.take_old_autostart())
        self.assertFalse(self.old.exists())


class MenuEntry(unittest.TestCase):
    def setUp(self):
        root = tmpdir(self)
        self.env = {"HOME": str(root / "home"), "XDG_DATA_HOME": str(root / "data")}
        self.app = root / "app.AppImage"
        self.app.write_bytes(b"\x7fELF")
        self.apps = root / "data" / "applications"
        self.apps.mkdir(parents=True)
        self.icon = root / "data/icons/hicolor/48x48/apps/claude-account-switcher.png"
        self.icon.parent.mkdir(parents=True)
        self.icon.write_bytes(b"png")

    def test_the_old_appimage_entry_and_icons_go(self):
        (self.apps / "claude-account-switcher.desktop").write_text("[Desktop Entry]\nX-Duolune-AppImage=true\n")
        self.assertIn("removed the old entry", de.install(str(self.app), None, env=self.env))
        self.assertFalse((self.apps / "claude-account-switcher.desktop").exists())
        self.assertFalse(self.icon.exists())

    def test_an_old_entry_it_did_not_write_stays(self):
        (self.apps / "claude-account-switcher.desktop").write_text("[Desktop Entry]\nExec=other\n")
        de.install(str(self.app), None, env=self.env)
        self.assertTrue((self.apps / "claude-account-switcher.desktop").exists())
        self.assertTrue(self.icon.exists())


class OldExports(unittest.TestCase):
    def test_profiles_exported_before_the_rename_still_import(self):
        f = tmpdir(self) / "old.json"
        f.write_text(json.dumps({"format": "claude-account-switcher/profiles", "version": 1}))
        self.assertEqual(profile_io.read(f)["format"], "claude-account-switcher/profiles")
