"""Main window, tray clicks and the app lifecycle, offscreen."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from pathlib import Path  # noqa: E402

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QUrl  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

from switcher.ui.app import Services, ask_running_instance, listen  # noqa: E402
from switcher.ui.controller import Controller  # noqa: E402

from .fakes import A, B, C, ORG, FakePlatform, tmpdir  # noqa: E402

app = QApplication.instance() or QApplication([])
Reason = QSystemTrayIcon.ActivationReason


def spin(n=30, ms=0):
    import time
    end = time.monotonic() + ms / 1000
    for _ in range(n):
        app.processEvents()
    while time.monotonic() < end:   # let popup transitions finish
        app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class Base(unittest.TestCase):
    def setUp(self):
        root = tmpdir(self)
        self.p = FakePlatform(root)
        self.p.add_sessions(A, 2)
        self.p.add_sessions(B, 3)
        self.p.sign_in(B)
        self.svc = Services(self.p, config_dir=root / "app")
        self.quits = []
        self.c = Controller(self.svc, lambda: self.quits.append(1), lambda: ["/usr/bin/claude-desktop-account-manager"],
                            tray_available=lambda: True, start_update_timers=False)
        self.c.refresh()
        self.addCleanup(lambda: (self.c.tray._spin.stop(), self.c.tray._flash.stop(), self.c.switch_timer.stop(),
                                 self.c.tick.stop(), self.c.shutdown(), self.c.tray.icon.hide(), self.c.tray.menu.deleteLater(),
                                 self.c.tray.icon.deleteLater(), self.c.deleteLater(), spin()))

    @property
    def win(self):
        return self.c.window.window

    def qml(self, name):
        return self.win.findChild(QObject, name)


class TrayAndWindow(Base):
    def test_left_click_opens_and_restores_the_window(self):
        self.assertIsNone(self.c.window, "the window is created on first use only")
        self.c.on_tray_activated(Reason.Trigger)
        spin()
        self.assertTrue(self.win.isVisible())
        self.win.showMinimized()
        spin()
        self.c.on_tray_activated(Reason.Trigger)
        spin()
        self.assertTrue(self.win.isVisible())
        from PySide6.QtGui import QWindow
        self.assertNotEqual(self.win.visibility(), QWindow.Visibility.Minimized)

    def test_right_click_is_the_native_menu(self):
        self.c.on_tray_activated(Reason.Context)
        self.assertIsNone(self.c.window, "right click never opens the window")
        menu = self.c.tray.icon.contextMenu()
        self.assertIs(menu, self.c.tray.menu)
        labels = [a.text() for a in menu.actions()]
        self.assertEqual(labels[0], "Open Claude Desktop Account Manager")
        for want in ("Settings…", "Quit", "Start at login"):
            self.assertIn(want, labels)

    def test_tray_menu_uses_profile_names_and_quick_switch(self):
        self.svc.registry.add("Work", B, icon="briefcase")
        self.svc.registry.add("Personal", A, color="#CC6B7A")
        self.c.refresh(force=True)
        labels = [a.text() for a in self.c.tray.menu.actions()]
        self.assertTrue(any(t.startswith("Work") for t in labels))
        personal = next(a for a in self.c.tray.menu.actions() if a.text().startswith("Personal"))
        self.assertFalse(personal.icon().isNull(), "the account colour is shown as a dot")
        self.assertIn("Active account: Work", labels)

    def test_closing_hides_to_tray_and_app_keeps_running(self):
        self.c.show_window()
        spin()
        self.win.close()
        spin()
        self.assertFalse(self.win.isVisible())
        self.assertEqual(self.quits, [])
        self.c.show_window()
        spin()
        self.assertTrue(self.win.isVisible())

    def test_closing_quits_when_close_to_tray_is_off(self):
        self.svc.settings.set("close_to_tray", False)
        self.c.show_window()
        spin()
        self.win.close()
        spin()
        self.assertEqual(self.quits, [1])

    def test_closing_quits_when_there_is_no_tray(self):
        self.c.tray_available = lambda: False
        self.c.show_window()
        spin()
        self.win.close()
        spin()
        self.assertEqual(self.quits, [1])

    def test_quit_from_tray_exits_and_cancels_a_running_switch(self):
        self.svc.registry.add("Personal", A)
        self.c.refresh(force=True)
        self.c.backend.switchTo(self.svc.registry.accounts[0].id)
        self.assertTrue(self.c.engine.busy)
        self.c.request_quit()
        self.assertEqual(self.quits, [1])
        self.assertFalse(self.c.engine.busy)
        self.assertEqual(self.c.engine.op.state.value, "CANCELLED")

    def test_confirm_before_exit(self):
        self.svc.settings.set("confirm_exit", True)
        asked = []
        self.c.backend.request.connect(lambda kind, arg: asked.append(kind))
        self.c.request_quit()
        self.assertEqual(self.quits, [])
        self.assertIn("confirm_exit", asked)
        self.c.backend.quitNow()
        self.assertEqual(self.quits, [1])

    def test_tray_icon_colour_follows_the_setting(self):
        self.assertEqual(self.c.tray.fg, "#E8E8E8")
        self.assertTrue(self.c.backend.setSetting("tray_icon_color", "dark") == "")
        self.assertEqual(self.c.tray.fg, "#1B1C1E")
        self.assertNotEqual(self.c.backend.setSetting("tray_icon_color", "pink"), "")
        self.assertEqual(self.c.tray.fg, "#1B1C1E")

    def test_turning_the_tray_off_shows_the_window(self):
        self.c.backend.setSetting("tray_enabled", False)
        spin()
        self.assertTrue(self.win.isVisible(), "never leave the app running with nothing on screen")
        self.assertFalse(self.c.backend.closeHides)


class Pages(Base):
    def test_window_loads_every_page_without_qml_errors(self):
        warnings = []
        from PySide6.QtCore import qInstallMessageHandler
        old = qInstallMessageHandler(lambda mode, ctx, msg: warnings.append(msg) if "qml" in msg.lower() or "TypeError" in msg else None)
        try:
            self.c.show_window()
            for page in ("overview", "accounts", "usage", "history", "backups", "settings"):
                self.c.backend.request.emit("page", page)
                spin()
                self.assertEqual(self.win.property("page"), page)
        finally:
            qInstallMessageHandler(old)
        self.assertEqual([w for w in warnings if "raise()" not in w], [])

    def test_usage_is_shown_on_the_page_the_overview_and_the_tray(self):
        import json
        import time
        self.svc.registry.add("Work", B)
        self.svc.registry.add("Home", A)
        (self.p.data / "plan-usage-history.json").write_text(json.dumps({"version": 2, "samples": [
            {"t": time.time() * 1000, "org": ORG, "u": {"fh": 80, "sd": 12}}]}))
        self.c.refresh()
        b = self.c.backend
        rows = {r["name"]: r for r in b.usage}
        self.assertEqual(rows["Work"]["fiveHour"], {"percent": 80, "label": "80% used"})
        self.assertEqual((rows["Home"]["fiveHour"]["label"], rows["Home"]["updated"]), ("Not recorded", "Never"))
        self.assertEqual({r["name"]: r["usage"] for r in b.accounts}, {"Work": "5 h 80%, 7 d 12%", "Home": ""})
        self.assertTrue(any(a.text().startswith("Work: 5 h 80%, 7 d 12% (Today") for a in self.c.tray.menu.actions()))

    def test_default_size_follows_the_screen(self):
        from PySide6.QtCore import QSize
        from switcher.ui.main_window import default_size
        self.assertEqual(default_size(QSize(1920, 1040)), QSize(1344, 780))
        self.assertEqual(default_size(QSize(3840, 2100)), QSize(1360, 900), "capped on big screens")
        self.assertEqual(default_size(QSize(1280, 680)), QSize(896, 520))
        self.assertEqual(default_size(QSize(700, 500)), QSize(700, 500), "never larger than the screen")
        self.assertNotIn("window_width", self.svc.settings.all())

    def test_last_page_is_remembered(self):
        self.c.show_window()
        self.c.backend.request.emit("page", "history")
        self.c.backend.pageShown("history")
        self.assertEqual(self.c.backend.start_page(), "history")
        self.svc.settings.set("remember_last_page", False)
        self.assertEqual(self.c.backend.start_page(), "overview")

    def test_theme_change_applies_to_the_window(self):
        self.c.show_window()
        spin()
        dark = self.win.property("color").name()
        self.assertEqual(self.c.backend.setSetting("theme", "light"), "")
        spin()
        self.assertNotEqual(self.win.property("color").name(), dark)
        self.assertEqual(self.c.backend.setSetting("theme", "neon"), "Must be one of dark, light, system.")

    def test_settings_persist_with_type_coercion(self):
        self.assertEqual(self.c.backend.setSetting("graceful_timeout_s", 45.0), "")
        self.assertEqual(self.svc.settings.get("graceful_timeout_s"), 45)
        self.assertIn("between", self.c.backend.setSetting("graceful_timeout_s", 1))
        self.assertEqual(self.c.backend.setSetting("last_page", "history"), "Unknown setting.")

    def test_old_settings_file_migrates_and_keeps_preferences(self):
        import json
        from switcher.core.settings import Settings
        f = self.svc.config_dir / "old.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"schema": 2, "toolkit_path": "/x", "window_width": 900, "confirm_exit": True,
                                 "app_display_name": "Old name"}))
        st = Settings(f)
        data = json.loads(f.read_text())
        self.assertEqual(data["schema"], 5)
        self.assertNotIn("app_display_name", data, "the name is no longer a setting")
        self.assertNotIn("toolkit_path", data)
        self.assertNotIn("window_width", data)
        self.assertTrue(st.get("confirm_exit"), "other preferences survive")

    def test_add_pending_link_edit_reorder_default_remove(self):
        b = self.c.backend
        self.assertEqual(b.addAccount("Work", "", "", "", "", B), "", "name the detected, signed-in account")
        self.assertEqual(b.addAccount("Backup", "b@example.com", "spare", "#C9824A", "shield", ""), "")
        self.assertIn("already called", b.addAccount("backup", "", "", "", "", ""))
        self.assertIn("no longer detected", b.addAccount("Ghost", "", "", "", "", C))
        backup = next(r for r in b.accounts if r["name"] == "Backup")
        self.assertEqual((backup["state"], backup["stateLabel"]), ("pending", "Pending verification"))
        self.assertIn("no longer reports", b.linkAccount(backup["id"], A), "only the reported account can be linked")
        self.p.sign_in(A)
        self.c.refresh(force=True)
        self.assertEqual(b.overview["linkOffer"]["uuid"], A)
        self.assertEqual(b.linkAccount(backup["id"], A), "")
        backup = next(r for r in b.accounts if r["name"] == "Backup")
        self.assertEqual((backup["uuid"], backup["state"], backup["verified"]), (A, "active", True))
        self.assertEqual(len(b.accounts), 2, "no duplicate profile for the linked account")

        self.assertEqual(b.updateProfile(backup["id"], "Spare", "", "now main", "#5B8BD9", "star"), "")
        self.assertEqual(b.moveAccount(backup["id"], 0), "")
        self.assertEqual([r["name"] for r in b.accounts], ["Spare", "Work"])
        self.assertEqual(b.setDefault(backup["id"]), "")
        self.assertTrue(b.accounts[0]["isDefault"])
        self.assertEqual(b.removeAccount(backup["id"]), "")
        self.assertEqual([r["name"] for r in b.accounts], ["Work"])
        self.assertEqual([r["uuid"] for r in b.detected], [A], "removed profile: account shows as unnamed again")
        self.assertTrue(any((self.p.data / "claude-code-sessions" / A).iterdir()), "sessions untouched")

    def test_switch_from_the_dashboard_uses_the_engine(self):
        b = self.c.backend
        b.addAccount("Work", "", "", "", "", B)
        b.addAccount("Personal", "", "", "", "", A)
        work = next(r for r in b.accounts if r["name"] == "Work")
        self.assertIn("already the active account", b.switchTo(work["key"]))
        personal = next(r for r in b.accounts if r["name"] == "Personal")
        self.assertEqual(b.switchTo(personal["key"]), "")
        self.assertTrue(b.busy)
        self.assertNotEqual(b.switchTo(personal["key"]), "", "one switch at a time")


class HonestLabels(Base):
    """A row says signed in only when Claude Desktop recorded it."""

    def row(self):
        self.c.refresh(force=True)
        return next(r for r in self.c.backend.accounts if r["name"] == "Work")

    def test_sign_in_is_what_desktop_recorded(self):
        self.c.backend.addAccount("Work", "", "", "", "", B)
        self.assertEqual((self.row()["signIn"], self.row()["confirmed"]), ("Signed in, reported by Claude Desktop", True))
        self.p.sign_in(B, signed_in=None)
        self.assertEqual((self.row()["signIn"], self.row()["confirmed"]), ("Not confirmed", False))
        self.p.sign_in(B, signed_in=False)
        self.assertFalse(self.row()["active"], "a login page is not an active account")
        self.p.sign_in(B)
        self.p.running = False
        self.assertEqual(self.row()["stateLabel"], "Last active", "Desktop closed: only what it last recorded")

    def test_saved_login_is_shown(self):
        self.p.sign_in(A)
        self.c.backend.addAccount("Work", "", "", "", "", B)
        self.assertEqual((self.row()["signIn"], self.row()["confirmed"]), ("No saved login: you sign in once", False))
        self.p.save_login(B)
        self.assertEqual((self.row()["signIn"], self.row()["confirmed"]), ("Saved: one-click switch", True))


class SwitchCommand(Base):
    def setUp(self):
        super().setUp()
        self.svc.registry.add("Work", B)
        self.personal = self.svc.registry.add("Marija's account", A, email="m@example.com")

    def test_by_name_or_email_and_unknown(self):
        for name in ("marija's ACCOUNT", " m@example.com "):
            self.c.switch_to(name)
            self.assertEqual(self.c.engine.op.account.id, self.personal.id)
            self.c.engine.cancel()
        op = self.c.engine.op
        self.c.switch_to("nobody")
        self.c.switch_to("")
        self.assertIs(self.c.engine.op, op)

    def test_reaches_the_running_instance(self):
        from switcher.ui.app import send_to_instance
        got = []
        server = listen("cdam-test-switch", lambda p=None: None, on_switch=got.append)
        self.addCleanup(server.close)
        self.assertTrue(send_to_instance("switch Marija's account", "cdam-test-switch"))
        spin(ms=100)
        self.assertEqual(got, ["Marija's account"])

    def test_window_closes_itself_after_a_clean_switch_only(self):
        self.c.switch_to("m@example.com")
        op, shown = self.c.engine.op, self.c.progress.window
        self.assertTrue(shown.isVisible())
        self.c.close_progress(object())
        self.assertTrue(shown.isVisible(), "a newer switch keeps its window")
        self.c.close_progress(op)
        self.assertFalse(shown.isVisible())

    def test_file_watch_follows_the_folder_that_was_put_in_place(self):
        self.p.save_login(A)
        self.svc.logins.activate(A)
        self.c.refresh(force=True)
        seen = []
        self.c.watcher.fileChanged.connect(seen.append)
        with open(self.p.data / "config.json", "a") as f:
            f.write(" ")
        spin(ms=300)
        self.assertEqual(seen, [str(self.p.data / "config.json")])


class QmlActions(Base):
    """The real QML paths, failing on any QML warning."""

    def setUp(self):
        super().setUp()
        from PySide6.QtCore import qInstallMessageHandler
        self.warnings = []
        old = qInstallMessageHandler(lambda mode, ctx, msg: self.warnings.append(msg)
                                     if ("qml" in msg.lower() or "Error" in msg) and "raise()" not in msg else None)
        self.addCleanup(lambda: qInstallMessageHandler(old))

    def js(self, scope, code):
        from PySide6.QtQml import QQmlExpression
        e = QQmlExpression(self.c.window.engine.rootContext(), scope, code)
        value = e.evaluate()
        self.assertFalse(e.hasError(), e.error().toString())
        e.deleteLater()
        spin(ms=300)
        return value

    def test_name_from_tray_click_save_then_remove_with_confirmation(self):
        unnamed = next(v for v in self.svc.detector.snapshot().views if v.account is None and v.account_uuid == A)
        self.c.on_account(unnamed)          # tray click on "Unnamed account …"
        spin()
        editor = self.qml("accountEditor")
        self.assertTrue(editor.property("visible"))
        self.assertEqual(editor.property("mode"), "name")
        editor.setProperty("fName", "Personal")
        editor.setProperty("fIcon", "home")
        self.js(editor, "save()")
        self.assertFalse(editor.property("visible"))
        a = self.svc.registry.by_uuid(A)
        self.assertEqual((a.nickname, a.icon), ("Personal", "home"))

        self.js(self.win, f"confirm('Remove?', 'text', 'Remove profile', true, () => backend.removeAccount('{a.id}'))")
        dialog = self.qml("confirmDialog")
        self.assertTrue(dialog.property("visible"))
        self.assertIsNotNone(self.svc.registry.get(a.id), "nothing happens before you confirm")
        self.js(dialog, "close(); onConfirm()")
        self.assertIsNone(self.svc.registry.get(a.id))
        self.assertEqual(self.warnings, [])

    def test_overview_row_buttons_work(self):
        """Name… and Switch on Overview's rows (AccountRow.qml) reach the window and the engine."""
        self.c.show_window()
        spin()
        detected = next(r for r in self.c.backend.detected if r["uuid"] == A)
        def walk(item):   # Repeater rows have no QObject parent: search the visual tree
            yield item
            for child in item.childItems():
                yield from walk(child)
        from PySide6.QtQuick import QQuickItem
        root = self.win.findChild(QQuickItem)
        row = next((i for i in walk(root) if i.objectName() == "accountRow:" + detected["key"]), None)
        self.assertIsNotNone(row, "Overview shows the unnamed account")
        button = next(i for i in walk(row) if i.property("text") == "Name…")
        button.clicked.emit()               # runs the button's own onClicked, with its file's imports
        spin(ms=300)
        self.assertEqual(self.qml("accountEditor").property("mode"), "name")
        self.assertEqual(self.warnings, [])

    def test_editor_shows_registry_errors_inline(self):
        self.svc.registry.add("Work", B)
        self.c.show_window()
        spin()
        self.js(self.win, "addAccount()")
        editor = self.qml("accountEditor")
        editor.setProperty("fName", "work")
        self.js(editor, "save()")
        self.assertTrue(editor.property("visible"), "stays open on an error")
        self.assertIn("already called", editor.property("error"))
        self.assertEqual(self.warnings, [])


class BackupsAndIntro(QmlActions):
    def test_introduction_shows_once_and_can_be_skipped(self):
        self.c.show_window()
        spin(ms=300)
        intro = self.qml("onboarding")
        self.assertTrue(intro.property("visible"), "first run shows the introduction")
        self.js(intro, "finish()")
        self.assertFalse(intro.property("visible"))
        self.assertTrue(self.svc.settings.get("onboarding_done"))
        self.js(self.win, "showIntro()")
        self.assertTrue(intro.property("visible"), "it can be opened again from About")
        self.assertEqual(intro.property("step"), 0)
        self.assertEqual(self.warnings, [])

    def test_backup_now_inspect_and_restore_refused_while_desktop_runs(self):
        self.svc.settings.set("onboarding_done", True)
        self.c.show_window("backups")
        spin()
        self.assertEqual(self.c.backend.backupNow(), "")
        [b] = self.c.backend.backups
        self.assertEqual((b["status"], b["files"]), ("verified", 5))
        page = self.qml("backupsPage")
        page.setProperty("selected", self.c.backend.backups[0])
        self.js(self.qml("backupDetail"), "open()")
        self.assertTrue(self.qml("backupDetail").property("visible"))
        self.js(page, "restore(backend.backups[0])")
        dialog = self.qml("confirmDialog")
        self.assertTrue(dialog.property("visible"), "a restore always asks first")
        self.js(dialog, "close(); onConfirm()")
        self.assertEqual(len(self.svc.backups.list()), 1, "no safety backup, nothing restored while Desktop runs")
        self.assertIn("Claude Desktop", self.c.backend.restoreBackup(b["id"]))
        self.p.running = False
        self.assertEqual(self.c.backend.restoreBackup(b["id"]), "")
        kinds = sorted(x.kind for x in self.svc.backups.list())
        self.assertEqual(kinds, ["before-restore", "manual"])
        self.assertEqual(self.warnings, [])

    def test_delete_needs_a_known_backup_id(self):
        self.assertIn("Not deleted", self.c.backend.deleteBackup("../../etc"))
        self.assertEqual(self.c.backend.backupNow(), "")
        [b] = self.c.backend.backups
        self.assertEqual(self.c.backend.deleteBackup(b["id"]), "")
        self.assertEqual(self.c.backend.backups, [])

    def test_ticked_backups_are_deleted_after_a_confirmation(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.svc.settings.set("onboarding_done", True)
        for _ in range(3):
            self.assertEqual(self.c.backend.backupNow(), "")
        self.c.show_window("backups")
        spin()
        keep, *old = [b["id"] for b in self.c.backend.backups]
        page, dialog = self.qml("backupsPage"), self.qml("confirmDialog")
        self.js(page, f"tick('{old[0]}', true); tick('{old[1]}', true)")
        self.js(page, "remove(chosen)")
        self.assertEqual(dialog.property("title"), "Delete 2 backups?")
        QTest.keyClick(self.win, Qt.Key.Key_Return)
        spin(ms=300)
        self.assertFalse(dialog.property("visible"))
        self.assertEqual(len(self.svc.backups.list()), 3, "Enter answers Cancel, never Delete")
        self.js(page, "remove(chosen)")
        self.js(dialog, "close(); onConfirm()")
        self.assertEqual([b.id for b in self.svc.backups.list()], [keep])
        self.js(page, "remove(items)")
        self.assertIn("No usable backup is left", dialog.property("text"))
        self.assertEqual(self.warnings, [])

    def test_delete_several_reports_what_failed_and_waits_for_a_recovery(self):
        from switcher.services.backups import JOURNAL
        b = self.c.backend
        self.assertEqual(b.backupNow(), "")
        [one] = [x["id"] for x in b.backups]
        note = self.svc.backups.root / JOURNAL
        note.write_text('{"step": "swapping", "backup": "x"}')
        self.assertIn("Finish the recovery first", b.deleteBackups([one]))
        self.assertEqual(len(b.backups), 1, "a cut-off restore may still need it")
        note.unlink()
        self.assertTrue(b.deleteBackups([one, "../../etc"]).startswith("Deleted 1 of 2. Not deleted: "))
        self.assertEqual(b.backups, [])

    def test_a_page_scrolls_to_the_control_that_gets_keyboard_focus(self):
        from PySide6.QtCore import Qt
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtTest import QTest
        self.svc.settings.set("onboarding_done", True)
        self.c.show_window("settings")
        self.win.resize(760, 520)
        self.assertIsInstance(self.win, QQuickWindow)
        self.qml("settingsPage").setProperty("section", "switching")
        spin(ms=300)
        for _ in range(45):
            QTest.keyClick(self.win, Qt.Key.Key_Tab)
            spin(3)
            f = self.win.activeFocusItem()
            y = f.mapToItem(self.win.contentItem(), 0, 0).y()
            self.assertTrue(0 <= y and y + f.height() <= self.win.height(), f"{f.metaObject().className()} at {y}")
        self.assertEqual(self.warnings, [])

    def test_export_preview_and_import_through_the_app(self):
        out = Path(self.svc.config_dir).parent / "profiles.json"
        self.svc.registry.add("Work", B)
        self.assertEqual(self.c.backend.exportProfiles(QUrl.fromLocalFile(str(out)).toString()), "")
        self.assertEqual(out.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("token", out.read_text().lower())
        w = self.svc.registry.by_uuid(B)
        self.svc.registry.rename(w.id, "Changed")
        preview = self.c.backend.previewImport(str(out))
        self.assertEqual(preview["error"], "")
        self.assertEqual(self.svc.registry.by_uuid(B).nickname, "Changed", "a preview changes nothing")
        self.assertEqual(self.c.backend.applyImport(), "")
        self.assertEqual(self.svc.registry.by_uuid(B).nickname, "Work")
        self.assertTrue(list((Path(self.svc.config_dir) / "settings-backups").glob("before-import-*.json")))
        bad = out.with_name("bad.json")
        bad.write_text("{not json")
        self.assertTrue(self.c.backend.previewImport(str(bad))["error"])
        self.assertEqual(self.c.backend.applyImport(), "Choose a file first.")

    def test_diagnostics_preview_hides_home_and_matches_the_file(self):
        text = self.c.backend.diagnosticsPreview()
        self.assertNotIn(str(Path.home()) + "/", text)
        self.assertIn('"settings"', text)
        from unittest import mock
        with mock.patch("switcher.ui.backend.QDesktopServices") as opener:   # never open a real file manager
            msg = self.c.backend.exportDiagnostics()
        opener.openUrl.assert_called_once()
        [saved] = (Path(self.svc.config_dir) / "diagnostics").glob("diagnostics-*.json")
        self.assertIn(saved.name, msg)
        self.assertEqual(saved.read_text(), text, "the file is exactly what you reviewed")


class UpdatesInTheWindow(QmlActions):
    """The Updates section end to end, with GitHub mocked and a fake AppImage in a temp folder."""

    def wait(self):
        import time
        end = time.monotonic() + 5
        while self.c.updates.job and time.monotonic() < end:
            spin(ms=20)
        spin()

    def test_check_download_install_and_restart(self):
        from unittest import mock

        from switcher.services import updater as U
        from switcher.ui import updates as UI

        from .test_updater import APPIMAGE, Opener, release, routes_for
        rel = release("v9.0.0")
        up = self.c.updates
        up.opener = Opener(routes_for(rel))
        up.version_check = lambda p: "9.0.0"
        root = Path(self.svc.config_dir).parent
        target = root / "apps" / "Claude-Desktop-Account-Manager.AppImage"
        target.parent.mkdir()
        target.write_bytes(APPIMAGE + b"old")
        self.svc.settings.set("onboarding_done", True)
        self.c.show_window("settings")
        self.qml("settingsPage").setProperty("section", "updates")
        spin()
        self.assertEqual(self.c.backend.updateInfo["status"], "never")
        self.assertEqual(self.c.backend.checkForUpdates(), "")
        self.wait()
        u = self.c.backend.updateInfo
        self.assertEqual((u["status"], u["latest"], u["hasAsset"]), ("available", "9.0.0", True))
        self.assertTrue((Path(self.svc.config_dir) / "update-check.json").exists(), "result cached")
        with mock.patch.object(UI, "downloads_folder", return_value=root / "Downloads"):
            self.assertEqual(self.c.backend.downloadUpdate(), "")
            self.wait()
        u = self.c.backend.updateInfo
        self.assertEqual(u["status"], "downloaded", u["message"])
        self.assertFalse(u["appimage"])
        self.assertIn("AppImage", self.c.backend.installUpdate(), "from source: manual install only")
        with mock.patch.dict(os.environ, {"APPIMAGE": str(target)}):
            self.assertEqual(self.c.backend.installUpdate(), "")
            self.wait()
            self.assertEqual(self.c.backend.updateInfo["status"], "installed", self.c.backend.updateInfo["message"])
            self.assertEqual(target.read_bytes(), APPIMAGE)
            self.assertTrue(target.with_name("Claude-Desktop-Account-Manager.AppImage.previous").exists())
            with mock.patch.object(UI.subprocess, "Popen") as popen:
                self.assertEqual(self.c.backend.restartAfterUpdate(), "")
            args = popen.call_args
            self.assertEqual(args.args[0], [str(target), "--after-update", str(os.getpid())])
            self.assertNotIn("APPIMAGE", args.kwargs["env"])
            self.assertEqual(self.quits, [1])
        self.assertIsInstance(U.RELEASES_PAGE, str)
        self.assertEqual(self.warnings, [])

    def test_failed_check_and_no_release_are_messages(self):
        from switcher.services import updater as U

        from .test_updater import Opener
        self.c.updates.opener = Opener({U.API: b"[]"})
        self.c.backend.checkForUpdates()
        self.wait()
        self.assertEqual(self.c.backend.updateInfo["status"], "no_release")
        self.c.updates.opener = Opener({U.API: OSError("offline")})
        self.c.backend.checkForUpdates()
        self.wait()
        u = self.c.backend.updateInfo
        self.assertEqual(u["status"], "failed")
        self.assertIn("internet", u["message"])

    def test_automatic_check_respects_the_setting_and_the_day(self):
        calls = []
        up = self.c.updates
        up.check = lambda: calls.append(1)
        self.svc.settings.set("update_check", False)
        up.maybe_check()
        self.assertEqual(calls, [], "off means no request at all")
        self.svc.settings.set("update_check", True)
        up.maybe_check()
        self.assertEqual(calls, [1])

    def test_links_open_only_this_project(self):
        from unittest import mock
        with mock.patch("switcher.ui.backend.QDesktopServices") as ds:
            self.c.backend.openUrl("https://evil.example/")
            self.c.backend.openUrl("https://github.com/EduardoBojer98/claude-desktop-account-manager/releases")
        self.assertEqual(ds.openUrl.call_count, 1)


class Startup(Base):
    def test_start_at_login_starts_minimized_by_default(self):
        self.assertEqual(self.c.backend.setStartup(True), "")
        self.assertEqual(self.p.autostart_cmd, ["/usr/bin/claude-desktop-account-manager", "--hidden"])
        self.c.backend.setSetting("launch_minimized", False)
        self.assertEqual(self.p.autostart_cmd, ["/usr/bin/claude-desktop-account-manager"], "entry rewritten")
        self.assertEqual(self.c.backend.setStartup(False), "")
        self.assertFalse(self.p.autostart)
        self.assertTrue(self.c.backend.overview["startup"]["supported"])

    def test_start_at_login_from_before_the_rename_is_kept_on(self):
        self.p.take_old_autostart = lambda: True
        c = Controller(self.svc, lambda: None, lambda: ["/usr/bin/claude-desktop-account-manager"],
                       tray_available=lambda: True, start_update_timers=False)
        self.addCleanup(lambda: (c.tray._spin.stop(), c.tray._flash.stop(), c.switch_timer.stop(), c.tick.stop(),
                                 c.shutdown(), c.tray.icon.hide(), c.tray.menu.deleteLater(), c.tray.icon.deleteLater(),
                                 c.deleteLater(), spin()))
        self.assertEqual(self.p.autostart_cmd, ["/usr/bin/claude-desktop-account-manager", "--hidden"])

    def test_start_at_login_runs_the_appimage_or_frozen_build_itself(self):
        import sys
        from unittest import mock

        from switcher.ui.app import launcher_command
        with mock.patch.dict(os.environ, {"APPIMAGE": "/opt/apps/Switcher.AppImage"}):
            self.assertEqual(launcher_command(), ["/opt/apps/Switcher.AppImage"])
        with mock.patch.dict(os.environ), mock.patch.object(sys, "frozen", True, create=True):
            os.environ.pop("APPIMAGE", None)
            self.assertEqual(launcher_command(), [sys.executable])

    def test_linux_autostart_entry(self):
        from switcher.platform.linux import LinuxPlatform
        root = tmpdir(self)
        lp = LinuxPlatform(home=root, env={"XDG_CONFIG_HOME": str(root / "cfg")})
        lp.set_autostart(True, ["/home/u/.local/bin/claude-desktop-account-manager", "--hidden"])
        self.assertEqual(lp.autostart_command(), "/home/u/.local/bin/claude-desktop-account-manager --hidden")
        self.assertIn("XDG autostart", lp.autostart_method())

    def test_unsupported_platform_says_so(self):
        from switcher.platform.stubs import MacPlatform
        svc = Services(MacPlatform(home=tmpdir(self)), config_dir=tmpdir(self))
        c = Controller(svc, lambda: None, lambda: ["x"], tray_available=lambda: True, start_update_timers=False)
        self.assertIn("not available", c.set_autostart(True))
        self.assertFalse(c.backend._startup()["supported"])
        c.shutdown()

    def test_second_launch_shows_the_running_instance(self):
        shown = []
        name = f"cas-test-{os.getpid()}"
        server = listen(name, lambda page=None: shown.append(page or 1))
        self.addCleanup(server.close)
        self.assertTrue(ask_running_instance(name))
        for _ in range(50):
            spin(2)
            if shown:
                break
        self.assertEqual(shown, [1])
        self.assertFalse(ask_running_instance(name + "-none"))

    def test_page_and_quit_messages(self):
        from switcher.ui.app import send_to_instance
        got = []
        name = f"cas-test-q-{os.getpid()}"
        server = listen(name, lambda page=None: got.append(("show", page)), lambda: got.append(("quit", None)))
        self.addCleanup(server.close)
        for msg in ("show accounts", "show ../../etc", "quit", "rm -rf ~"):
            self.assertTrue(send_to_instance(msg, name))
            for _ in range(50):
                spin(2)
        self.assertEqual(got, [("show", "accounts"), ("show", None), ("quit", None)], "unknown input does nothing")
        self.assertFalse(send_to_instance("quit", name + "-none"))

    def test_pidfile_is_private_and_only_removed_by_its_owner(self):
        from switcher.ui.app import remove_pidfile, write_pidfile
        f = tmpdir(self) / "run" / "x.pid"
        write_pidfile(f)
        self.assertEqual((f.read_text().strip(), f.stat().st_mode & 0o777), (str(os.getpid()), 0o600))
        f.write_text("1\n")
        remove_pidfile(f)
        self.assertTrue(f.exists(), "someone else's pid stays")
        f.write_text(f"{os.getpid()}\n")
        remove_pidfile(f)
        self.assertFalse(f.exists())


if __name__ == "__main__":
    unittest.main()
