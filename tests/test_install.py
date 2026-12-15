"""scripts/install-linux.sh in a throwaway home: install, uninstall, purge. Never the real home folder."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install-linux.sh"
NAME = "claude-desktop-account-manager"


@unittest.skipUnless(sys.platform.startswith("linux") and (ROOT / ".venv" / "bin" / "python").exists(),
                     "Linux with the project venv")
class Install(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.run_dir = self.home / "run"
        self.run_dir.mkdir()
        self.env = {**os.environ, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config"),
                    "XDG_DATA_HOME": str(self.home / ".local/share"), "XDG_BIN_HOME": str(self.home / ".local/bin"),
                    "XDG_RUNTIME_DIR": str(self.run_dir), "TMPDIR": str(self.run_dir)}  # TMPDIR: own app socket

    def sh(self, *args):
        return subprocess.run(["bash", str(SCRIPT), *args], env=self.env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)

    def installed(self):
        return [self.home / ".local/bin" / NAME, self.home / ".local/share/applications" / f"{NAME}.desktop",
                self.home / ".local/share/icons/hicolor/scalable/apps" / f"{NAME}.svg"]

    def test_install_then_uninstall_keeps_data_and_ignores_unrelated_processes(self):
        r = self.sh()
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in self.installed():
            self.assertTrue(f.exists() or f.is_symlink(), f)
        entry = (self.home / ".local/share/applications" / f"{NAME}.desktop").read_text()
        self.assertIn(f"Exec={self.home}/.local/bin/{NAME}", entry)
        if shutil.which("desktop-file-validate"):
            v = subprocess.run(["desktop-file-validate", str(self.installed()[1])], capture_output=True, text=True)
            self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertFalse((self.home / ".config/autostart").exists(), "start at login stays off")

        data = self.home / ".config" / NAME / "backups" / "20261215-120000-manual-abcdef"
        data.mkdir(parents=True)
        (data / "manifest.json").write_text("{}")
        # A stale pid file pointing at an unrelated python process: must be ignored, never stopped.
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(lambda: (other.kill(), other.wait()))
        (self.run_dir / f"{NAME}.pid").write_text(f"{other.pid}\n")
        r = self.sh("--uninstall")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNone(other.poll(), "unrelated process still running")
        self.assertFalse((self.run_dir / f"{NAME}.pid").exists(), "stale pid file removed")
        for f in self.installed():
            self.assertFalse(f.exists() or f.is_symlink(), f)
        self.assertTrue(data.exists(), "backups kept")
        self.assertIn("kept", r.stdout)

    def test_running_app_is_never_stopped_without_a_terminal_answer(self):
        self.assertEqual(self.sh().returncode, 0)
        app = subprocess.Popen([str(ROOT / ".venv/bin/python"), "-m", "switcher"],
                               cwd=ROOT, env={**self.env, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT)},
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (app.poll() is None and app.terminate(), app.wait(10)))
        for _ in range(100):
            if (self.run_dir / f"{NAME}.pid").exists():
                break
            subprocess.run(["sleep", "0.1"])
        self.assertEqual((self.run_dir / f"{NAME}.pid").read_text().strip(), str(app.pid))
        r = self.sh("--uninstall")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Not uninstalled", r.stderr)
        self.assertIsNone(app.poll(), "still running: no answer, no stop")
        self.assertTrue(self.installed()[0].is_symlink(), "nothing removed")
        # The app's own quit message is how it is stopped (what the uninstaller sends after a yes).
        q = subprocess.run([str(ROOT / "bin" / NAME), "--quit"], env=self.env, capture_output=True, timeout=30)
        self.assertEqual(q.returncode, 0)
        self.assertEqual(app.wait(15), 0)
        self.assertFalse((self.run_dir / f"{NAME}.pid").exists(), "removed on exit")
        self.assertEqual(self.sh("--uninstall").returncode, 0)

    def test_purge_never_deletes_without_a_terminal(self):
        d = self.home / ".config" / NAME
        (d / "backups").mkdir(parents=True)
        (d / "settings.json").write_text("{}")
        r = self.sh("--purge")
        self.assertEqual(r.returncode, 1)
        self.assertTrue((d / "settings.json").exists())
        self.assertTrue((d / "backups").exists())


if __name__ == "__main__":
    unittest.main()
