"""The application window: one QML engine, created on first open and kept (closing only hides it)."""
from __future__ import annotations

from PySide6.QtCore import QSize, QUrl
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine

from .dialogs import QML_DIR


MIN, MAX = QSize(760, 520), QSize(1360, 900)


def default_size(available: QSize | None = None) -> QSize:
    """About 70 % of the usable screen, within sensible bounds. The user can resize freely from there."""
    if available is None:
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry().size() if screen else QSize(1280, 800)
    w = max(MIN.width(), min(MAX.width(), int(available.width() * 0.7)))
    h = max(MIN.height(), min(MAX.height(), int(available.height() * 0.75)))
    return QSize(min(w, available.width()), min(h, available.height()))


class MainWindow:
    def __init__(self, backend, settings):
        self.backend = backend
        self.engine = QQmlApplicationEngine()
        self.engine.rootContext().setContextProperty("backend", backend)
        size = default_size()
        self.engine.setInitialProperties({"width": size.width(), "height": size.height()})
        self.engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
        roots = self.engine.rootObjects()
        if not roots:
            raise RuntimeError("could not load Main.qml (see log)")
        self.window = roots[0]
        self.shown_once = False

    def show(self, page: str | None = None):
        if page:
            self.backend.request.emit("page", page)
        w = self.window
        if w.visibility() in (QWindow.Visibility.Minimized, QWindow.Visibility.Hidden):
            w.showNormal()
        w.show()
        w.raise_()
        w.requestActivate()
        self.shown_once = True

    def hide(self):
        self.window.hide()

    @property
    def visible(self) -> bool:
        return self.window.isVisible()
