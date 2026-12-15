#!/usr/bin/env python3
"""Build every icon from one mark: a solid disc (the account you are on) and a ring (the other one), the
ring cut cleanly out of the disc where they overlap. Small sizes use their own pixel-fitted geometry.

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
NAME = "claude-account-switcher"

INK, JADE, PAPER = "#14201B", "#7DB59D", "#E9EFEC"   # brand: tile, current account, other account


def mark(size: float, disc: tuple, ring: tuple, stroke: float, gap: float, tile: tuple | None,
         disc_color=JADE, ring_color=PAPER, tile_color=INK) -> str:
    """tile = (inset, radius) or None for the bare glyph (tray, symbolic)."""
    (dx, dy, dr), (rx, ry, rr) = disc, ring
    cut = stroke + 2 * gap
    tile_svg = ""
    if tile:
        inset, radius = tile
        tile_svg = (f'<rect x="{inset}" y="{inset}" width="{size - 2 * inset}" height="{size - 2 * inset}" '
                    f'rx="{radius}" fill="{tile_color}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size:g}" height="{size:g}" viewBox="0 0 {size:g} {size:g}">'
            f'<defs><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="{size:g}" height="{size:g}">'
            f'<rect width="{size:g}" height="{size:g}" fill="#fff"/>'
            f'<circle cx="{rx}" cy="{ry}" r="{rr}" fill="none" stroke="#000" stroke-width="{cut}"/></mask></defs>'
            f'{tile_svg}'
            f'<circle cx="{dx}" cy="{dy}" r="{dr}" fill="{disc_color}" mask="url(#m)"/>'
            f'<circle cx="{rx}" cy="{ry}" r="{rr}" fill="none" stroke="{ring_color}" stroke-width="{stroke}"/></svg>')


# Geometry per design size (viewBox units). 16 and 24 are fitted to whole pixels.
TILED = {
    64: dict(disc=(20.5, 32, 12), ring=(42, 32, 11), stroke=5, gap=2.5, tile=(4, 13)),
    24: dict(disc=(7.75, 12, 4.5), ring=(15.5, 12, 4.25), stroke=2, gap=1, tile=(1, 5)),
    16: dict(disc=(5, 8, 3), ring=(10.5, 8, 2.75), stroke=1.5, gap=0.75, tile=(0, 3.5)),
}
GLYPH = {   # no tile: for trays and symbolic icons
    64: dict(disc=(18.5, 32, 14), ring=(43.5, 32, 13), stroke=6, gap=3, tile=None),
    22: dict(disc=(6.25, 11, 5), ring=(15, 11, 4.75), stroke=2, gap=1, tile=None),
    16: dict(disc=(4.625, 8, 3.5), ring=(10.875, 8, 3.25), stroke=1.5, gap=0.75, tile=None),
}


def master() -> str:
    return mark(64, **TILED[64])


def tiled_for(px: int) -> str:
    design = 16 if px < 20 else 24 if px < 32 else 64
    return mark(design, **TILED[design])


def glyph(px: int, color: str) -> str:
    design = 16 if px < 20 else 22 if px < 32 else 64
    return mark(design, **GLYPH[design], disc_color=color, ring_color=color)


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
