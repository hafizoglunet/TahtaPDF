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
MAX_PAGE_MEMORY = 100  # en son kalınan sayfa hafızası (son 100 belge)
RECENT_KEY = "recent/items"
PAGE_MEMORY_KEY = "recent/page_memory"
BOOKMARKS_KEY = "recent/bookmarks"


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


# ---------------------------------------------------------------- son açılanlar, 100 belge sayfa hafızası ve yer imleri
class RecentStore:
    """Son 10 PDF listesi, son 100 belge için kaldığı sayfa hafızası ve sayfa yer imleri (yıldızlı sayfalar)."""

    def __init__(self) -> None:
        self._s = QSettings("Hafizoglu", "TahtaPDF")
        self._recent_cache: Optional[list[dict]] = None
        self._page_mem_cache: Optional[dict[str, int]] = None
        self._bm_cache: Optional[dict[str, list[int]]] = None
        self._dirty_recent = False
        self._dirty_page_mem = False

    @staticmethod
    def _norm(path: str) -> str:
        return os.path.normcase(os.path.abspath(path))

    def _ensure_recent(self) -> list[dict]:
        if self._recent_cache is None:
            raw = self._s.value(RECENT_KEY, "[]")
            try:
                items = json.loads(raw) if isinstance(raw, str) else []
            except ValueError:
                items = []
            self._recent_cache = [i for i in items if isinstance(i, dict) and i.get("path")]
        return self._recent_cache

    def list(self) -> list[dict]:
        return [dict(i) for i in self._ensure_recent()]

    def _save(self, items: list[dict], sync_disk: bool = True) -> None:
        self._recent_cache = items[:MAX_RECENT]
        if sync_disk:
            self._s.setValue(RECENT_KEY, json.dumps(self._recent_cache, ensure_ascii=False))
            self._s.sync()
            self._dirty_recent = False
        else:
            self._dirty_recent = True

    def _load_page_memory(self) -> dict[str, int]:
        if self._page_mem_cache is None:
            raw = self._s.value(PAGE_MEMORY_KEY, "{}")
            try:
                data = json.loads(raw) if isinstance(raw, str) else {}
            except ValueError:
                data = {}
            out: dict[str, int] = {}
            if isinstance(data, dict):
                for k, v in data.items():
                    try:
                        out[str(k)] = max(1, int(v))
                    except (TypeError, ValueError):
                        continue
            self._page_mem_cache = out
        return self._page_mem_cache

    def _save_page_memory(self, mem: dict[str, int], sync_disk: bool = True) -> None:
        while len(mem) > MAX_PAGE_MEMORY:
            mem.pop(next(iter(mem)))
        self._page_mem_cache = mem
        if sync_disk:
            self._s.setValue(PAGE_MEMORY_KEY, json.dumps(mem, ensure_ascii=False))
            self._s.sync()
            self._dirty_page_mem = False
        else:
            self._dirty_page_mem = True

    def _remember_page(self, path: str, last_page: int, sync_disk: bool = True) -> None:
        key = self._norm(path)
        mem = self._load_page_memory()
        if mem.get(key) == max(1, int(last_page)) and not sync_disk:
            return
        mem.pop(key, None)
        mem[key] = max(1, int(last_page))
        self._save_page_memory(mem, sync_disk=sync_disk)

    def flush(self) -> None:
        """Bellekte biriken sayfa hafızası değişikliklerini tek seferde diske yazar."""
        wrote = False
        if self._dirty_page_mem and self._page_mem_cache is not None:
            self._s.setValue(PAGE_MEMORY_KEY, json.dumps(self._page_mem_cache, ensure_ascii=False))
            self._dirty_page_mem = False
            wrote = True
        if self._dirty_recent and self._recent_cache is not None:
            self._s.setValue(RECENT_KEY, json.dumps(self._recent_cache[:MAX_RECENT], ensure_ascii=False))
            self._dirty_recent = False
            wrote = True
        if wrote:
            self._s.sync()

    def get(self, path: str) -> Optional[dict]:
        p = self._norm(path)
        for i in self._ensure_recent():
            if self._norm(i["path"]) == p:
                return dict(i)
        mem = self._load_page_memory()
        if p in mem:
            return {"path": os.path.abspath(path), "pages": 0, "last_page": mem[p]}
        return None

    def touch(self, path: str, pages: int, last_page: int) -> None:
        """Dosyayı listenin başına alır / günceller ve 100 belgelik sayfa hafızasına işler."""
        p = os.path.abspath(path)
        lp = max(1, int(last_page))
        items = [i for i in self._ensure_recent() if self._norm(i["path"]) != self._norm(p)]
        items.insert(0, {"path": p, "pages": int(pages), "last_page": lp})
        self._save(items, sync_disk=False)
        self._remember_page(p, lp, sync_disk=False)
        self.flush()

    def update_page(self, path: str, last_page: int, flush: bool = False) -> None:
        """Sayfa geçişlerinde sıfır disk G/Ç ile yalnızca bellekteki sözlüğü günceller (flush=True ile diske yazar)."""
        lp = max(1, int(last_page))
        self._remember_page(path, lp, sync_disk=False)
        items = self._ensure_recent()
        p = self._norm(path)
        for i in items:
            if self._norm(i["path"]) == p:
                if i.get("last_page") != lp:
                    i["last_page"] = lp
                    self._dirty_recent = True
                break
        if flush:
            self.flush()

    # ------------------------------------------------------------ yer imleri (yıldızlı sayfalar)
    def _load_all_bookmarks(self) -> dict[str, list[int]]:
        if self._bm_cache is None:
            raw = self._s.value(BOOKMARKS_KEY, "{}")
            try:
                data = json.loads(raw) if isinstance(raw, str) else {}
            except ValueError:
                data = {}
            out: dict[str, list[int]] = {}
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, list):
                        out[str(k)] = sorted({int(x) for x in v if isinstance(x, int) and x >= 0})
            self._bm_cache = out
        return self._bm_cache

    def _save_all_bookmarks(self, bm: dict[str, list[int]]) -> None:
        while len(bm) > MAX_PAGE_MEMORY:
            bm.pop(next(iter(bm)))
        self._bm_cache = bm
        self._s.setValue(BOOKMARKS_KEY, json.dumps(bm, ensure_ascii=False))
        self._s.sync()

    def get_bookmarks(self, path: str) -> list[int]:
        if not path:
            return []
        return list(self._load_all_bookmarks().get(self._norm(path), []))

    def is_bookmarked(self, path: str, page_idx: int) -> bool:
        return int(page_idx) in self.get_bookmarks(path)

    def toggle_bookmark(self, path: str, page_idx: int) -> bool:
        if not path or page_idx < 0:
            return False
        key = self._norm(path)
        bm = self._load_all_bookmarks()
        cur = set(bm.pop(key, []))
        pg = int(page_idx)
        if pg in cur:
            cur.remove(pg)
            added = False
        else:
            cur.add(pg)
            added = True
        if cur:
            bm[key] = sorted(cur)
        self._save_all_bookmarks(bm)
        return added

    def clear_bookmarks(self, path: str) -> None:
        if not path:
            return
        bm = self._load_all_bookmarks()
        if bm.pop(self._norm(path), None) is not None:
            self._save_all_bookmarks(bm)

    def clear(self) -> None:
        self._recent_cache = []
        self._page_mem_cache = {}
        self._bm_cache = {}
        self._dirty_recent = False
        self._dirty_page_mem = False
        self._save([], sync_disk=True)
        self._s.remove(PAGE_MEMORY_KEY)
        self._s.remove(BOOKMARKS_KEY)
        self._s.sync()
