import os
import sys
import unittest

from switcher.platform.linux import LinuxPlatform
from switcher.platform.stubs import MacPlatform, WindowsPlatform
from switcher.services.notifications import Notifier
from switcher.core.settings import Settings

from .fakes import A, ORG, tmpdir


class Linux(unittest.TestCase):
    def setUp(self):
        self.root = tmpdir(self)
        self.proc = self.root / "proc"
        self.proc.mkdir(parents=True)
        self.p = LinuxPlatform(home=self.root / "home", env={"XDG_CONFIG_HOME": str(self.root / "cfg")},
                               proc=self.proc, hostname="box")
        self.data = self.p.claude_data_dir()
        self.data.mkdir(parents=True)

    def lock(self, target, comm=None, pid=4242):
        (self.data / "SingletonLock").unlink(missing_ok=True)
        os.symlink(target, self.data / "SingletonLock")
        if comm:
            (self.proc / str(pid)).mkdir(parents=True, exist_ok=True)
            (self.proc / str(pid) / "comm").write_text(comm + "\n")

    def test_paths_follow_xdg(self):
        self.assertEqual(self.data, self.root / "cfg" / "Claude")
        self.assertEqual(self.p.app_config_dir(), self.root / "cfg" / "claude-desktop-account-manager")
        relative = LinuxPlatform(home=self.root / "home", env={"XDG_CONFIG_HOME": "rel"})
        self.assertEqual(relative.claude_data_dir(), self.root / "home" / ".config" / "Claude")

    def test_desktop_running_closed_stale_and_foreign(self):
        self.assertEqual(self.p.desktop_status().running, False)
        self.lock("box-4242", "claude-desktop")
        st = self.p.desktop_status()
        self.assertEqual((st.running, st.pid), (True, 4242))
        (self.proc / "4242" / "comm").write_text("bash\n")            # Desktop exited (pid reused)
        self.lock("box-4243")
        self.assertEqual(self.p.desktop_status().running, False, "lock left by a crash")
        self.lock("box-4244", "bash", pid=4244)
        self.assertEqual(self.p.desktop_status().running, False, "pid reused by another program")
        self.lock("otherhost-4242", "claude-desktop")
        self.assertIsNone(self.p.desktop_status().running)
        self.lock("garbage")
        self.assertIsNone(self.p.desktop_status().running)

    def test_closed_only_when_no_helper_is_left(self):
        (self.proc / "5110").mkdir(parents=True)
        (self.proc / "5110" / "comm").write_text("claude-desktop\n")   # a helper outliving the main process
        st = self.p.desktop_status()
        self.assertEqual((st.running, st.pid), (True, None), "running, but there is no main pid to signal")
        (self.proc / "5110" / "comm").write_text("bash\n")
        self.assertIs(self.p.desktop_status().running, False)
        unreadable = LinuxPlatform(home=self.root / "home", env={"XDG_CONFIG_HOME": str(self.root / "cfg")},
                                   proc=self.root / "no-proc", hostname="box")
        self.assertIsNone(unreadable.desktop_status().running, "can't list processes: unknown, never closed")

    def test_identity_and_known_accounts_from_files(self):
        (self.data / "config.json").write_text(f'{{"lastKnownAccountUuid": "{A}", "lastActiveOrgUuid": "{ORG}"}}')
        d = self.data / "claude-code-sessions" / A / ORG
        d.mkdir(parents=True)
        for n in ("local_1.json", "local_2.json", "deleted_x", "account-plugins-sent.json"):
            (d / n).write_text("{}")
        (self.data / "claude-code-sessions" / "not-a-uuid").mkdir()
        self.assertEqual(self.p.active_identity().account_uuid, A)
        self.assertEqual(self.p.known_accounts(), {A: 2})

    def test_cli_profile_reads_only_profile(self):
        h = self.root / "home"
        h.mkdir()
        (h / ".claude.json").write_text('{"oauthAccount": {"accountUuid": "%s", "emailAddress": "a@x.io"}}' % A)
        self.assertEqual(self.p.cli_profile().email, "a@x.io")
        (h / ".claude.json").write_text('{"oauthAccount": {"accountUuid": "nope"}}')
        self.assertIsNone(self.p.cli_profile())

    def test_autostart_entry(self):
        self.assertFalse(self.p.autostart_enabled())
        self.p.set_autostart(True, ["/opt/my app/run", "--x", "50%", 'a"$b'])
        f = self.root / "cfg" / "autostart" / "claude-desktop-account-manager.desktop"
        self.assertIn('Exec="/opt/my app/run" --x 50%% "a\\"\\$b"', f.read_text())
        self.assertTrue(self.p.autostart_enabled())
        self.p.set_autostart(False, [])
        self.assertFalse(f.exists())


class Stubs(unittest.TestCase):
    def test_stubs_say_not_implemented_instead_of_guessing(self):
        for P in (WindowsPlatform, MacPlatform):
            p = P(home=tmpdir(self))
            self.assertIsNone(p.desktop_status().running)
            self.assertFalse(p.autostart_enabled())
            with self.assertRaises(NotImplementedError):
                p.set_autostart(True, ["x"])
            self.assertTrue(all(c.status == "not implemented" for c in p.capabilities().values()))


class Notifications(unittest.TestCase):
    def test_policy(self):
        got = []
        s = Settings(tmpdir(self) / "s.json")
        n = Notifier(s, lambda *a: got.append(a))
        self.assertTrue(n.notify("switch_completed", "Done", "ok"))
        s.set("notify_switch_completed", False)
        self.assertFalse(n.notify("switch_completed", "Done", "ok"))
        with self.assertRaises(ValueError):
            n.notify("made_up", "x")
        self.assertEqual(got, [("info", "Done", "ok")])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(sys.platform.startswith("linux") and os.path.exists("/usr/bin/sleep"), "Linux only")
class LinuxLifecycle(unittest.TestCase):
    """A throwaway process named claude-desktop (a copy of `sleep`) stands in for the app. Never the real one."""

    def setUp(self):
        import shutil, socket, subprocess
        self.root = tmpdir(self)
        fake = self.root / "claude-desktop"
        shutil.copy("/usr/bin/sleep", fake)
        self.proc = subprocess.Popen([str(fake), "60"])
        self.addCleanup(lambda: (self.proc.kill(), self.proc.wait()))
        self.p = LinuxPlatform(home=self.root / "home", env={"XDG_CONFIG_HOME": str(self.root / "cfg")})
        data = self.p.claude_data_dir()
        data.mkdir(parents=True)
        os.symlink(f"{socket.gethostname()}-{self.proc.pid}", data / "SingletonLock")

    def test_graceful_quit_reaches_the_process(self):
        st = self.p.desktop_status()
        self.assertEqual((st.running, st.pid), (True, self.proc.pid))
        self.p.request_quit(self.proc.pid)
        self.assertEqual(self.proc.wait(5), -15, "SIGTERM, not SIGKILL")

    def test_a_desktop_we_started_counts_as_closed_once_it_exits(self):
        """It stays in /proc as a zombie until its exit code is collected: the second switch used to hang on it."""
        import time
        (self.p.claude_data_dir() / "SingletonLock").unlink()
        self.proc.kill()
        self.proc.wait()
        self.p.launch_desktop([str(self.root / "claude-desktop"), "0.1"])
        self.assertIsNot(self.p.desktop_status().running, None)
        pid = self.p._children[0].pid
        for _ in range(60):
            if open(f"/proc/{pid}/stat").read().split()[2] == "Z":
                break
            time.sleep(0.05)
        self.p.desktop_status()
        self.assertFalse(os.path.exists(f"/proc/{pid}"))

    def test_force_quit(self):
        self.p.force_quit(self.proc.pid)
        self.assertEqual(self.proc.wait(5), -9)

    def test_refuses_a_pid_that_is_not_desktop(self):
        with self.assertRaises(ProcessLookupError):
            self.p.request_quit(os.getpid())
        self.assertIsNone(self.proc.poll(), "the real target was not touched either")

    def test_launch_detached(self):
        marker = self.root / "launched"
        self.p.launch_desktop([sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"])
        for _ in range(50):
            if marker.exists():
                break
            import time; time.sleep(0.05)
        self.assertTrue(marker.exists())
        for c in self.p._children:
            c.wait(5)
        with self.assertRaises(FileNotFoundError):
            self.p.launch_desktop([str(self.root / "missing")])


class InsideDesktop(unittest.TestCase):
    def test_parent_chain(self):
        root = tmpdir(self)
        proc = root / "proc"
        for pid, comm, ppid in ((50, "python", 40), (40, "claude", 30), (30, "claude-desktop", 1),
                                (70, "python", 60), (60, "fish", 1)):
            (proc / str(pid)).mkdir(parents=True)
            (proc / str(pid) / "stat").write_text(f"{pid} ({comm}) S {ppid} 0 0\n")
        p = LinuxPlatform(home=root, env={}, proc=proc)
        self.assertTrue(p.runs_inside_desktop(50))
        self.assertFalse(p.runs_inside_desktop(70))
        self.assertFalse(p.runs_inside_desktop(999))
        self.assertIsInstance(LinuxPlatform().runs_inside_desktop(), bool)
        for pid, comm in ((40, "claude"), (60, "claude")):
            (proc / str(pid) / "comm").write_text(comm + "\n")
        self.assertEqual(p.code_sessions(), 1, "a claude in a terminal outside Desktop is not counted")
        self.assertEqual(p.terminal_sessions(), 1)
        env = proc / "60" / "environ"
        env.write_bytes(b"A=1\0CLAUDE_CONFIG_DIR=" + str(root / ".claude").encode() + b"\0")
        self.assertEqual(p.terminal_sessions(), 1, "the default folder, named explicitly")
        env.write_bytes(b"A=1\0CLAUDE_CONFIG_DIR=" + str(root / ".claude-local").encode() + b"\0")
        self.assertEqual(p.terminal_sessions(), 0, "its own config folder: it can't touch the login")

    def test_same_systemd_scope_as_desktop(self):
        root = tmpdir(self)
        proc = root / "proc"
        scope = "0::/user.slice/user@1000.service/app.slice/app-com.anthropic.Claude-1.scope\n"
        for pid, comm, ppid, cg in ((80, "python", 1, scope), (30, "claude-desktop", 1, scope),
                                    (90, "python", 1, "0::/user.slice/user@1000.service/app.slice/app-kitty-5.scope\n")):
            (proc / str(pid)).mkdir(parents=True)
            (proc / str(pid) / "stat").write_text(f"{pid} ({comm}) S {ppid} 0 0\n")
            (proc / str(pid) / "comm").write_text(comm + "\n")
            (proc / str(pid) / "cgroup").write_text(cg)
        p = LinuxPlatform(home=root, env={"XDG_CONFIG_HOME": str(root / "cfg")}, proc=proc, hostname="h")
        p.claude_data_dir().mkdir(parents=True)
        os.symlink("h-30", p.claude_data_dir() / "SingletonLock")
        self.assertTrue(p.runs_inside_desktop(80), "reparented to init but still in Desktop's scope")
        self.assertFalse(p.runs_inside_desktop(90))
