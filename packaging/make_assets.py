# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""Uygulama simgesi varlıkları: assets/tahtapdf.ico (16/32/48/256 PNG katmanlı) ve PNG boyutları.

Harici kütüphane yok: yalnızca PyQt5 (QImage/QBuffer) + struct.pack.
    python packaging/make_assets.py
"""
from __future__ import annotations

import io
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
    from ui.icons import app_icon_image  # noqa: E402
    _HAS_PYQT5 = True
except ImportError:
    _HAS_PYQT5 = False

ICO_SIZES = (16, 32, 48, 256)
DEB_SIZES = (48, 64, 128, 256, 512)


def png_bytes(size: int) -> bytes:
    if _HAS_PYQT5:
        img = app_icon_image(size)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        buf.close()
        return bytes(ba)
    base_png = os.path.join(ROOT, "assets", "tahtapdf_512.png")
    if size == 512 and os.path.isfile(base_png):
        with open(base_png, "rb") as fh:
            return fh.read()
    from PIL import Image
    with Image.open(base_png) as im:
        resized = im.convert("RGBA").resize((size, size), Image.LANCZOS)
        out = io.BytesIO()
        resized.save(out, format="PNG")
        return out.getvalue()


def build_ico(sizes=ICO_SIZES) -> bytes:
    pngs = [(s, png_bytes(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, payload = b"", b""
    for s, data in pngs:
        entries += struct.pack("<BBBBHHII", 0 if s >= 256 else s, 0 if s >= 256 else s, 0, 0, 1, 32,
                               len(data), offset)
        payload += data
        offset += len(data)
    return header + entries + payload


def write_assets() -> str:
    out = os.path.join(ROOT, "assets")
    os.makedirs(out, exist_ok=True)
    ico = os.path.join(out, "tahtapdf.ico")
    with open(ico, "wb") as fh:
        fh.write(build_ico())
    with open(os.path.join(out, "tahtapdf_512.png"), "wb") as fh:
        fh.write(png_bytes(512))
    return ico


if __name__ == "__main__":
    print("Üretildi:", write_assets())
