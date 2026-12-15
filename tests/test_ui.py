"""Qt parts, offscreen: no tray host and no display needed."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PySide6.QtWidgets import QApplication  # noqa: E402

from switcher.core.detection import AccountDetector  # noqa: E402
from switcher.core.models import AccountView, DesktopStatus, Snapshot  # noqa: E402
from switcher.core.registry import AccountRegistry  # noqa: E402
from switcher.ui.icons import STATES, tray_icon  # noqa: E402
from switcher.ui.tray import Tray, account_text, icon_state  # noqa: E402

from .fakes import A, B, FakePlatform, tmpdir  # noqa: E402

app = QApplication.instance() or QApplication([])


class Icons(unittest.TestCase):
    def test_every_state_renders_at_every_size(self):
        for s in STATES:
            icon = tray_icon(s, frame=3)
            for size in (16, 22, 32, 64):
                self.assertFalse(icon.pixmap(size, size).isNull(), (s, size))
        with self.assertRaises(ValueError):
            tray_icon("sparkly")

    def test_states_look_different(self):
        imgs = {s: tray_icon(s).pixmap(32, 32).toImage() for s in STATES}
        self.assertEqual(len({bytes(i.constBits()) for i in imgs.values()}), len(STATES))


class Menu(unittest.TestCase):
    def setUp(self):
        root = tmpdir(self)
        self.p = FakePlatform(root)
        self.r = AccountRegistry(root / "app" / "accounts.json")
        self.d = AccountDetector(self.p, self.r)
        self.tray = Tray()

    def texts(self):
        return [a.text() for a in self.tray.menu.actions() if not a.isSeparator()]

    def test_menu_lists_accounts_and_marks_active(self):
        self.p.add_sessions(A, 20)
        self.p.add_sessions(B, 7)
        self.p.sign_in(B)
        self.r.add("Work", B)
        self.tray.render(self.d.snapshot(), "Sync turned off", "Usage: n/a", False)
        acts = {a.text(): a for a in self.tray.menu.actions()}
        self.assertIn("Claude Desktop: running", acts)
        self.assertIn("Active account: Work", acts)
        self.assertTrue(acts["Work  ·  7 sessions"].isChecked())
        unnamed = acts["Unnamed account aaaaaaaa  ·  20 sessions  ·  name it…"]
        self.assertFalse(unnamed.isChecked())
        self.assertTrue(unnamed.isEnabled())
        self.assertFalse(acts["Claude Desktop: running"].isEnabled(), "status lines are not clickable")
        self.assertIn("Start at login", acts)
        self.assertEqual(icon_state(self.d.snapshot()), "active")

    def test_click_emits_view_and_render_skips_identical(self):
        self.p.sign_in(A)
        got = []
        self.tray.account_clicked.connect(got.append)
        self.tray.render(self.d.snapshot(), "t", "u", None)
        first = self.tray.menu.actions()
        self.tray.render(self.d.snapshot(), "t", "u", None)
        self.assertEqual(first, self.tray.menu.actions(), "no rebuild when nothing changed")
        next(a for a in first if a.text().startswith("Unnamed")).trigger()
        self.assertEqual(got[0].account_uuid, A)
        self.assertNotIn("Start at login", self.texts(), "hidden where the platform can't do it")

    def test_offline_and_empty(self):
        self.p.running = False
        s = self.d.snapshot()
        self.tray.render(s, "t", "u", None)
        self.assertIn("Claude Desktop: closed", self.texts())
        self.assertIn("No accounts yet: sign in to Claude Desktop", self.texts())
        self.assertEqual(icon_state(s), "offline")

    def test_text_variants(self):
        v = AccountView("uuid:x", "Unnamed account", A, "unregistered", 1)
        self.assertEqual(account_text(v), "Unnamed account aaaaaaaa  ·  1 session  ·  name it…")
        unknown = Snapshot(DesktopStatus(None, None, "?"), None, None, (), ("problem",))
        self.assertEqual(icon_state(unknown), "warning")


if __name__ == "__main__":
    unittest.main()


class Progress(unittest.TestCase):
    def test_window_follows_engine_through_a_switch_and_failure(self):
        from switcher.ui.dialogs import SwitchProgressWindow, step_view
        from .test_engine import Base

        class Run(Base):
            def runTest(self):
                pass
        b = Run()
        b.setUp()
        actions = []
        w = SwitchProgressWindow(actions.append)
        b.e.on_change = lambda op: w.update(op, False)
        b.start(b.b, confirm=False)
        self.assertEqual(w.window.property("needs"), "confirm_start")
        w.window.action.emit("confirm")
        self.assertEqual(actions, ["confirm"])
        b.e.confirm()
        rows = step_view(b.e.op)
        self.assertEqual([r["status"] for r in rows][:3], ["done", "current", "pending"])
        b.p.sign_in(B)
        b.run_to_end()
        self.assertEqual(w.window.property("stateName"), "COMPLETED")
        self.assertTrue(w.window.property("terminal"))
        self.assertEqual({r["status"] for r in step_view(b.e.op)}, {"done"})

        b.tk.real = __import__("switcher.core.models", fromlist=["SyncResult"]).SyncResult("failed", reason="boom")
        b.start(b.a)
        b.p.sign_in(A)
        b.run_to_end()
        statuses = [r["status"] for r in step_view(b.e.op)]
        self.assertEqual(statuses, ["done"] * 4 + ["failed", "pending", "pending"])
        self.assertIn("signed in as Personal", w.window.property("recovery"))
        b.doCleanups()

    def test_final_question_and_inconclusive_steps(self):
        from switcher.ui.dialogs import SwitchProgressWindow, step_view
        from .test_engine import Base

        class Run(Base):
            def runTest(self):
                pass
        b = Run()
        b.setUp()
        w = SwitchProgressWindow(lambda n: None)
        b.e.on_change = lambda op: w.update(op, False)
        b.start(b.b)
        b.p.sign_in(B)
        b.run_to_end(answer=None, limit=20)
        self.assertEqual(w.window.property("needs"), "confirm_final")
        self.assertEqual(step_view(b.e.op)[-1]["status"], "asking")
        self.assertEqual(len(w.window.property("checks")), 3)
        b.e.cancel()
        self.assertEqual(step_view(b.e.op)[-1]["status"], "unconfirmed")
        self.assertEqual(w.window.property("stateName"), "INCONCLUSIVE")
        b.doCleanups()

    def test_cancelled_marks_the_stopped_step(self):
        from switcher.ui.dialogs import step_view
        from .test_engine import Base

        class Run(Base):
            def runTest(self):
                pass
        b = Run()
        b.setUp()
        b.start(b.b)
        b.e.cancel()
        self.assertEqual([r["status"] for r in step_view(b.e.op)][:3], ["done", "stopped", "pending"])
        b.doCleanups()
