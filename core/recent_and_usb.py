# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""Karşılama ekranı için USB bellek taraması ve son açılan dersler / kalınan sayfa hafızası.

Arka planda HİÇBİR şey çalışmaz: tarama yalnızca karşılama ekranı gösterilirken ve [Yenile]'ye basınca yapılır.
"""
from __future__ import annotations

import getpass
import glob
import json
import os
import sys
from typing import Optional

from PyQt5.QtCore import QSettings

MAX_USB_PDFS = 40
MAX_DEPTH = 2          # kök + en fazla 2 alt klasör
MAX_RECENT = 10
RECENT_KEY = "recent/items"


# ---------------------------------------------------------------- USB
def usb_roots() -> list[str]:
    """Takılı çıkarılabilir bellek kök dizinleri."""
    roots: list[str] = []
    if sys.platform == "win32":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            mask = k.GetLogicalDrives()
            for i in range(26):
                if mask & (1 << i):
                    root = "%s:\\" % chr(65 + i)
                    if k.GetDriveTypeW(root) == 2:      # DRIVE_REMOVABLE
                        roots.append(root)
        except Exception:
            pass
        return roots
    try:
        user = os.environ.get("USER") or getpass.getuser()
    except Exception:
        user = ""
    for base in ("/media/%s" % user, "/run/media/%s" % user):
        roots += [d for d in sorted(glob.glob(base + "/*")) if os.path.isdir(d)]
    for d in sorted(glob.glob("/media/*")):
        if os.path.isdir(d) and d != "/media/%s" % user and d not in roots:
            roots.append(d)
    return roots


def find_usb_pdfs(
    roots: Optional[list[str]] = None,
    max_files: int = MAX_USB_PDFS,
    max_depth: int = MAX_DEPTH,
    extensions: Optional[tuple[str, ...]] = None,
) -> list[tuple[str, str]]:
    """(tam_yol, görünen_ad) listesi. Kök + en fazla max_depth alt klasör, en çok max_files desteklenen ders dosyası."""
    if extensions is None:
        from core.format_loader import ALL_SUPPORTED_EXTS
        exts = ALL_SUPPORTED_EXTS
    else:
        exts = tuple(x.lower() for x in extensions)
    out: list[tuple[str, str]] = []
    for root in (usb_roots() if roots is None else roots):
        level = [root]
        for depth in range(max_depth + 1):
            nxt: list[str] = []
            for d in level:
                try:
                    entries = sorted(os.scandir(d), key=lambda e: e.name.lower())
                except OSError:
                    continue
                for e in entries:
                    try:
                        if e.name.startswith((".", "$")):
                            continue
                        if e.is_file() and e.name.lower().endswith(exts):
                            out.append((e.path, e.name))
                            if len(out) >= max_files:
                                return out
                        elif e.is_dir() and depth < max_depth:
                            nxt.append(e.path)
                    except OSError:
                        continue
            level = nxt
    return out


# ---------------------------------------------------------------- son açılanlar
class RecentStore:
    """Son 10 PDF: yol, sayfa sayısı ve en son kalınan sayfa (1-tabanlı last_page)."""

    def __init__(self) -> None:
        self._s = QSettings("Hafizoglu", "TahtaPDF")

    def list(self) -> list[dict]:
        raw = self._s.value(RECENT_KEY, "[]")
        try:
            items = json.loads(raw) if isinstance(raw, str) else []
        except ValueError:
            items = []
        return [i for i in items if isinstance(i, dict) and i.get("path")]

    def _save(self, items: list[dict]) -> None:
        self._s.setValue(RECENT_KEY, json.dumps(items[:MAX_RECENT], ensure_ascii=False))
        self._s.sync()

    def get(self, path: str) -> Optional[dict]:
        p = os.path.normcase(os.path.abspath(path))
        for i in self.list():
            if os.path.normcase(os.path.abspath(i["path"])) == p:
                return i
        return None

    def touch(self, path: str, pages: int, last_page: int) -> None:
        """Dosyayı listenin başına alır / günceller."""
        p = os.path.abspath(path)
        items = [i for i in self.list() if os.path.normcase(os.path.abspath(i["path"])) != os.path.normcase(p)]
        items.insert(0, {"path": p, "pages": int(pages), "last_page": max(1, int(last_page))})
        self._save(items)

    def update_page(self, path: str, last_page: int) -> None:
        """Sıralamayı bozmadan kalınan sayfayı günceller."""
        items = self.list()
        p = os.path.normcase(os.path.abspath(path))
        for i in items:
            if os.path.normcase(os.path.abspath(i["path"])) == p:
                i["last_page"] = max(1, int(last_page))
                self._save(items)
                return

    def clear(self) -> None:
        self._save([])
