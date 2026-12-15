"""Tray icon, drawn in code from the brand mark (scripts/build-icons.py) so every state is crisp at any size:
a disc (the account Desktop is on) in front of a row of smaller rings (your other accounts).

States: offline (dimmed), normal (Desktop running, no account identified: the disc is only an outline),
active (account identified: the full mark), switching (the disc turns into a rotating arc),
success / warning / error (a status dot).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap

STATES = ("offline", "normal", "active", "switching", "success", "warning", "error")
DOT = {"success": "#4CC38A", "warning": "#E5A23A", "error": "#E5534B"}
SIZES = (16, 22, 24, 32, 48, 64)

# Same geometry as the brand glyph (GLYPH in scripts/build-icons.py), on a 64 grid; small sizes get thicker lines.
FAR, NEAR, DISC, STROKE, GAP = (49, 32, 9.5), (33, 32, 12), (15, 32, 13), 6.0, 3.0


def _circle(cx, cy, r) -> QPainterPath:
    p = QPainterPath()
    p.addEllipse(QPointF(cx, cy), r, r)
    return p


def _band(cx, cy, r, width) -> QPainterPath:
    s = QPainterPathStroker()
    s.setWidth(width)
    return s.createStroke(_circle(cx, cy, r))


def _paint(size: int, state: str, fg: QColor, frame: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    color = QColor(fg)
    if state == "offline":
        color.setAlphaF(0.45)
    stroke = STROKE * (1.2 if size < 32 else 1.0)
    disc_cut = _circle(DISC[0], DISC[1], DISC[2] + GAP)
    near_cut = _band(*NEAR, stroke + 2 * GAP)
    far = _band(*FAR, stroke).subtracted(near_cut).subtracted(disc_cut)
    p.fillPath(far, color)
    p.fillPath(_band(*NEAR, stroke).subtracted(disc_cut), color)
    if state == "switching":   # the active account is changing: the disc becomes a turning arc
        pen = QPen(color, stroke)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        r = DISC[2] - stroke / 2
        p.drawArc(QRectF(DISC[0] - r, DISC[1] - r, 2 * r, 2 * r), (-(frame * 30) % 360) * 16, 250 * 16)
        p.setPen(Qt.NoPen)
    elif state == "normal":   # no account identified: the disc is only an outline
        p.fillPath(_band(DISC[0], DISC[1], DISC[2] - stroke / 2, stroke), color)
    else:
        p.fillPath(_circle(*DISC), color)
    if state in DOT:
        center, r = QPointF(51, 50), 11.0
        p.setCompositionMode(QPainter.CompositionMode_Clear)  # a gap around the dot, whatever the bar colour
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.black)
        p.drawEllipse(center, r + 3, r + 3)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setBrush(QColor(DOT[state]))
        p.drawEllipse(center, r, r)
    p.end()
    return pm


def tray_icon(state: str, fg: str = "#E8E8E8", frame: int = 0) -> QIcon:
    if state not in STATES:
        raise ValueError(state)
    icon = QIcon()
    for s in SIZES:
        icon.addPixmap(_paint(s, state, QColor(fg), frame))
    return icon
