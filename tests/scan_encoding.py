# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""Projedeki .py dosyalarında bozuk (çift kodlanmış) Türkçe karakter arar. Kendi kendini yakalamaması için
desen Unicode kaçışlarıyla yazılmıştır (U+00C4, U+00C3, U+00C5 ve U+00E2 U+20AC); doğru Türkçe metinde bulunmazlar."""
from __future__ import annotations

import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD = re.compile("[\u00c4\u00c3\u00c5]|\u00e2\u20ac")


def find_mojibake() -> list[tuple[str, int, str]]:
    out = []
    for p in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
        if os.sep + "vendor" + os.sep in p:
            continue
        raw = open(p, "rb").read()
        text = raw.decode("utf-8")  # geçersiz UTF-8 ise burada patlar
        if raw.startswith(b"\xef\xbb\xbf"):
            out.append((p, 0, "BOM"))
        for i, ln in enumerate(text.splitlines(), 1):
            if BAD.search(ln):
                out.append((os.path.relpath(p, ROOT), i, ln.strip()[:80]))
    return out


if __name__ == "__main__":
    res = find_mojibake()
    for r in res:
        print(r)
    print("bozuk:", len(res))
