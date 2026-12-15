"""Secondary windows (QML). One engine per open window; closed windows are released."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlApplicationEngine

QML_DIR = Path(__file__).parent / "qml"


def step_view(op) -> list[dict]:
    """Engine Operation -> rows for SwitchProgress.qml."""
    from switcher.core.engine import LABELS, STEPS, State
    rows, stopped = [], False
    for s in STEPS:
        if s in op.done_states:
            status = "done"
        elif op.state == State.FAILED and s == op.failed_stage:
            status = "failed"
        elif op.state == State.INCONCLUSIVE and s == State.FINAL_VERIFICATION:
            status = "unconfirmed"
        elif s == State.FINAL_VERIFICATION and op.state == s and op.needs == "confirm_final":
            status = "asking"
        elif s == op.state:
            status = "current"
        elif op.state == State.CANCELLED and not stopped:
            status, stopped = "stopped", True
        else:
            status = "pending"
        rows.append({"label": LABELS[s], "status": status})
    return rows


class SwitchProgressWindow:
    def __init__(self, on_action: Callable[[str], None], theme: str = "dark"):
        self.engine = QQmlApplicationEngine()
        self.engine.setInitialProperties({"themeMode": theme})
        self.engine.load(QUrl.fromLocalFile(str(QML_DIR / "SwitchProgress.qml")))
        roots = self.engine.rootObjects()
        if not roots:
            raise RuntimeError("could not load SwitchProgress.qml (see log)")
        self.window = roots[0]
        self.window.action.connect(on_action)

    def update(self, op, desktop_closed: bool, allow_force: bool = True):
        from switcher.core.engine import LABELS, TERMINAL
        w = self.window
        label = LABELS[op.state]
        if op.failed_stage is not None:
            label = f"Failed at: {LABELS[op.failed_stage]}"
        for k, v in (("target", op.label), ("stateName", op.state.value), ("stateLabel", label),
                     ("steps", step_view(op)), ("message", op.message),
                     ("warnings", list(op.warnings)),
                     ("recovery", op.recovery), ("needs", op.needs or ""), ("terminal", op.state in TERMINAL),
                     ("desktopClosed", desktop_closed), ("checks", list(op.checks)), ("allowForce", allow_force)):
            w.setProperty(k, v)

    def show(self):
        self.window.show()
        self.window.raise_()
        self.window.requestActivate()

    def close(self):
        self.window.close()
