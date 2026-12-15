#!/usr/bin/env python3
"""Build every icon from one mark: a solid disc (the account Claude Desktop is on) in front of a row of
rings that get smaller (your other accounts). Each shape is cut cleanly out of the ones behind it.

  .venv/bin/python scripts/build-icons.py      writes assets/ (SVGs, PNGs, .ico, .icns)

Standard library + PySide6 (QtSvg) only. ICO and ICNS hold PNG images; both are written by hand below.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
NAME = "claude-desktop-account-manager"

INK, JADE, PAPER = "#14201B", "#7DB59D", "#E9EFEC"   # brand: tile, current account, other account


def mark(size: float, items: list, stroke: float, gap: float, tile: tuple | None,
         disc_color=JADE, ring_color=PAPER, tile_color=INK) -> str:
    """items back to front: ("disc" | "ring", cx, cy, r). tile = (inset, radius) or None for the bare glyph."""
    defs, body = "", ""
    if tile:
        inset, radius = tile
        body += (f'<rect x="{inset}" y="{inset}" width="{size - 2 * inset}" height="{size - 2 * inset}" '
                 f'rx="{radius}" fill="{tile_color}"/>')
    for n, (kind, cx, cy, r) in enumerate(items):
        cuts = "".join(f'<circle cx="{x}" cy="{y}" r="{q + gap}" fill="#000"/>' if k == "disc" else
                       f'<circle cx="{x}" cy="{y}" r="{q}" fill="none" stroke="#000" stroke-width="{stroke + 2 * gap}"/>'
                       for k, x, y, q in items[n + 1:])
        m = ""
        if cuts:
            defs += (f'<mask id="m{n}" maskUnits="userSpaceOnUse" x="0" y="0" width="{size:g}" height="{size:g}">'
                     f'<rect width="{size:g}" height="{size:g}" fill="#fff"/>{cuts}</mask>')
            m = f' mask="url(#m{n})"'
        body += (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{disc_color}"{m}/>' if kind == "disc" else
                 f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{ring_color}" stroke-width="{stroke}"{m}/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size:g}" height="{size:g}" viewBox="0 0 {size:g} {size:g}">'
            f'<defs>{defs}</defs>{body}</svg>')


# Geometry on a 64 grid, used at every size.
TILED = dict(items=[("ring", 47.5, 32, 8), ("ring", 34.5, 32, 10.5), ("disc", 18.5, 32, 12)],
             stroke=5, gap=2.5, tile=(4, 13))
GLYPH = dict(items=[("ring", 49, 32, 9.5), ("ring", 33, 32, 12), ("disc", 15, 32, 13)],   # no tile: trays, symbolic
             stroke=6, gap=3, tile=None)


def master() -> str:
    return mark(64, **TILED)


def tiled_for(px: int) -> str:
    return master()


def glyph(px: int, color: str) -> str:
    return mark(64, **GLYPH, disc_color=color, ring_color=color)


def render(svg: str, px: int) -> QImage:
    img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, px, px))
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def ico(images: dict[int, bytes]) -> bytes:
    """Windows .ico with PNG entries (Vista and later)."""
    head = struct.pack("<HHH", 0, 1, len(images))
    entries, blobs, offset = b"", b"", 6 + 16 * len(images)
    for px, data in sorted(images.items()):
        dim = 0 if px >= 256 else px
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    return head + entries + blobs


ICNS_TYPES = {16: b"icp4", 32: b"icp5", 64: b"icp6", 128: b"ic07", 256: b"ic08", 512: b"ic09", 1024: b"ic10"}


def icns(images: dict[int, bytes]) -> bytes:
    """macOS .icns with PNG entries."""
    body = b"".join(ICNS_TYPES[px] + struct.pack(">I", 8 + len(d)) + d for px, d in sorted(images.items()))
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    (ASSETS / "icons").mkdir(parents=True, exist_ok=True)
    (ASSETS / "tray").mkdir(parents=True, exist_ok=True)
    (ASSETS / f"{NAME}.svg").write_text(master() + "\n")
    (ASSETS / f"{NAME}-16.svg").write_text(tiled_for(16) + "\n")
    (ASSETS / f"{NAME}-24.svg").write_text(tiled_for(24) + "\n")
    (ASSETS / f"{NAME}-symbolic.svg").write_text(glyph(16, "#2E3436") + "\n")
    ui = ROOT / "switcher" / "ui" / "qml" / "images"     # shipped inside the package: window, About, sidebar
    ui.mkdir(exist_ok=True)
    (ui / "app-icon.svg").write_text(master() + "\n")
    pngs = {}
    for px in (16, 22, 24, 32, 48, 64, 128, 256, 512, 1024):
        pngs[px] = png_bytes(render(tiled_for(px), px))
        if px <= 512:
            (ASSETS / "icons" / f"{NAME}-{px}.png").write_bytes(pngs[px])
    (ASSETS / f"{NAME}.ico").write_bytes(ico({s: pngs[s] for s in (16, 24, 32, 48, 64, 128, 256)}))
    (ASSETS / f"{NAME}.icns").write_bytes(icns({s: pngs[s] for s in ICNS_TYPES}))
    for tone, color in (("light", "#F2F4F3"), ("dark", "#1B1C1E")):   # for dark bars / light bars
        for px in (16, 22, 24, 32, 48):
            (ASSETS / "tray" / f"tray-{tone}-{px}.png").write_bytes(png_bytes(render(glyph(px, color), px)))
    app.processEvents()
    print(f"wrote icons to {ASSETS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
