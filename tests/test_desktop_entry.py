"""AppImage menu entry: never a duplicate, never another install's entry overwritten silently."""
import unittest

from switcher.platform import desktop_entry as de

from .fakes import tmpdir


class DesktopEntry(unittest.TestCase):
    def setUp(self):
        self.root = tmpdir(self)
        self.env = {"HOME": str(self.root / "home"), "XDG_DATA_HOME": str(self.root / "data")}
        self.app = self.root / "My Apps" / "Claude-Desktop-Account-Manager-0.1.0-x86_64.AppImage"
        self.app.parent.mkdir()
        self.app.write_bytes(b"\x7fELF")
        self.appdir = self.root / "mnt"
        icons = self.appdir / "usr/share/icons/hicolor"
        (icons / "48x48/apps").mkdir(parents=True)
        (icons / "48x48/apps/claude-desktop-account-manager.png").write_bytes(b"png")
        (icons / "scalable/apps").mkdir(parents=True)
        (icons / "scalable/apps/claude-desktop-account-manager.svg").write_text("<svg/>")

    def test_install_remove_and_reinstall(self):
        msg = de.install(str(self.app), str(self.appdir), env=self.env)
        self.assertIn("2 icons", msg)
        text = de.entry_path(self.env).read_text()
        self.assertIn(f'Exec="{self.app}"', text, "a path with spaces is quoted")
        self.assertIn("Name=Claude Desktop Account Manager", text)
        self.assertTrue((self.root / "data/icons/hicolor/48x48/apps/claude-desktop-account-manager.png").exists())
        de.install(str(self.app), str(self.appdir), env=self.env)   # again: same file, no duplicate
        self.assertEqual(len(list((self.root / "data/applications").iterdir())), 1)
        self.assertIn("Removed", de.remove(self.env))
        self.assertFalse(de.entry_path(self.env).exists())
        self.assertIn("No menu entry", de.remove(self.env))

    def test_existing_source_install_entry_is_kept(self):
        path = de.entry_path(self.env)
        path.parent.mkdir(parents=True)
        path.write_text("[Desktop Entry]\nName=Claude Desktop Account Manager\nExec=claude-desktop-account-manager\n")
        with self.assertRaises(ValueError):
            de.install(str(self.app), str(self.appdir), env=self.env)
        self.assertIn("left alone", de.remove(self.env))
        self.assertIn("Exec=claude-desktop-account-manager\n", path.read_text())
        de.install(str(self.app), str(self.appdir), replace=True, env=self.env)
        self.assertIn(de.MARK, path.read_text())

    def test_refuses_a_relative_or_missing_file(self):
        for bad in ("Claude-Desktop-Account-Manager.AppImage", str(self.root / "missing.AppImage")):
            with self.assertRaises(ValueError):
                de.install(bad, None, env=self.env)


class ChildEnvironment(unittest.TestCase):
    def test_programs_we_start_get_the_original_library_path(self):
        from switcher.platform import child_env
        frozen = {"PATH": "/usr/bin", "LD_LIBRARY_PATH": "/tmp/.mount_x/usr/lib", "LD_LIBRARY_PATH_ORIG": "/opt/lib",
                  "APPDIR": "/tmp/.mount_x", "APPIMAGE": "/a/Claude-Desktop-Account-Manager.AppImage", "HOME": "/h"}
        env = child_env(frozen)
        self.assertEqual(env["LD_LIBRARY_PATH"], "/opt/lib")
        self.assertNotIn("APPDIR", env)
        self.assertNotIn("APPIMAGE", env)
        self.assertEqual((env["PATH"], env["HOME"]), ("/usr/bin", "/h"))
        del frozen["LD_LIBRARY_PATH_ORIG"]
        self.assertNotIn("LD_LIBRARY_PATH", child_env(frozen), "no original value: drop the bundled one")
        self.assertEqual(child_env({"LD_LIBRARY_PATH": "/mine"})["LD_LIBRARY_PATH"], "/mine", "from source: untouched")
