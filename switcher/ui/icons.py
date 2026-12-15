"""Tray icon, drawn in code from the brand mark (scripts/build-icons.py) so every state is crisp at any size:
a disc (the account Desktop is on) and a ring (the other one), the ring cut out of the disc where they meet.

States: offline (dimmed), normal (Desktop running, no account identified: the disc is only an outline),
active (account identified: the full mark), switching (the ring turns into a rotating arc),
success / warning / error (a status dot).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap

STATES = ("offline", "normal", "active", "switching", "success", "warning", "error")
DOT = {"success": "#4CC38A", "warning": "#E5A23A", "error": "#E5534B"}
SIZES = (16, 22, 24, 32, 48, 64)

# Same geometry as the brand glyph (GLYPH in scripts/build-icons.py), on a 64 grid; small sizes get thicker lines.
DISC, RING, STROKE, GAP = (18.5, 32, 14), (43.5, 32, 13), 6.0, 3.0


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
    bite = _band(*RING, stroke + 2 * GAP).united(_circle(RING[0], RING[1], RING[2]))   # ring area plus its gap
    if state == "normal":   # no account identified: the disc is only an outline
        disc = _band(DISC[0], DISC[1], DISC[2] - stroke / 2, stroke).subtracted(bite)
    else:
        disc = _circle(*DISC).subtracted(bite)
    p.fillPath(disc, color)
    pen = QPen(color, stroke)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    rect = QRectF(RING[0] - RING[2], RING[1] - RING[2], 2 * RING[2], 2 * RING[2])
    if state == "switching":
        p.drawArc(rect, (-(frame * 30) % 360) * 16, 250 * 16)
    else:
        p.drawEllipse(rect)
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
