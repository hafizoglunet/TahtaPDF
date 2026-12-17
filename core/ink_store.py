# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""Sayfa bazlı vektörel çizim + Akıllı Zengin Metin Yaması (TextPatch) verisi, Geri Al yığını ve PDF'e işleme.

Uç türleri (basınç sensörü gerektirmez - Faz 1 IR uyumlu):
  round, dashed             : sabit kalınlıklı çizgi
  calligraphy               : sabit -35° kesik hat ucu (dörtgen şeritlerin birleşimi)
  fountain                  : hıza duyarlı dolma kalem (yavaş = kalın)
  brush                     : uçları incelen, hıza duyarlı fırça
  highlighter_flat / _round : tek dış hat poligonu, sabit şeffaflık (üst üste binince kararmaz)

TextPatch v1.3 zengin stil desteği:
  - font_family_kind : "serif" (Georgia / Liberation Serif) | "sans" (Arial / DejaVu Sans)
  - lead_bold        : "• Başlık: Açıklama" yapısında iki noktaya kadar kalın, sonrası normal
  - italic, bold     : İtalik ve tam kalın yazı
  - bg_mode, bg_png  : "texture" (parşömen/zemin dokusunu koruyan inpaint) | "solid" (düz renk)
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import math
import os
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Union

Pt = tuple[float, float]

NIB_ANGLE = math.radians(-35)          # kaligrafi uç açısı
HL_ALPHA = 0.34                        # fosforlu şeffaflığı
HIGHLIGHTER_TYPES = ("highlighter_flat", "highlighter_round")
SHAPE_TYPES = ("line", "arrow", "rect")
FILLED_TYPES = ("calligraphy", "fountain", "brush", "arrow") + HIGHLIGHTER_TYPES
PEN_TYPES = ("round", "calligraphy", "fountain", "brush", "dashed")
TOOL_TYPES = ("laser", "line", "arrow", "rect")
V_MAX = 1200.0
FOUNTAIN_RANGE = (1.35, 0.45)
BRUSH_RANGE = (1.55, 0.30)
DASH_PATTERN = (2.2, 1.6)


def chaikin(pts: list[Pt], times: list[float]) -> tuple[list[Pt], list[float]]:
    """Orta-nokta (Chaikin) yumuşatması: IR titreşimini giderir, uç noktaları korur."""
    if len(pts) < 3:
        return list(pts), list(times)
    out, ot = [pts[0]], [times[0]]
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        t0, t1 = times[i], times[i + 1]
        out.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
        ot.append(0.75 * t0 + 0.25 * t1)
        out.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        ot.append(0.25 * t0 + 0.75 * t1)
    out.append(pts[-1])
    ot.append(times[-1])
    return out, ot


def calligraphy_quads(pts: list[Pt], w: float) -> list[list[Pt]]:
    nx, ny = (w / 2) * math.cos(NIB_ANGLE), (w / 2) * math.sin(NIB_ANGLE)
    quads = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        q = [(x0 - nx, y0 - ny), (x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny)]
        area = 0.0
        for (ax, ay), (bx, by) in zip(q, q[1:] + q[:1]):
            area += ax * by - bx * ay
        if area < 0:
            q.reverse()
        quads.append(q)
    return quads


def quad_area(q: list[Pt]) -> float:
    a = 0.0
    for (ax, ay), (bx, by) in zip(q, q[1:] + q[:1]):
        a += ax * by - bx * ay
    return abs(a) / 2


def _norm_rect(r: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = float(r[0]), float(r[1]), float(r[2]), float(r[3])
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    return (x0, y0, x1, y1)


def _hex_to_rgb01(hexc: str) -> tuple[float, float, float]:
    h = (hexc or "#000000").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) < 6:
        return (0.0, 0.0, 0.0)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


@dataclass
class TextPatch:
    """Sayfa üzerindeki eski metni doku/zemin rengiyle örtüp üzerine zengin Türkçe metin yazan yama."""
    rect: tuple[float, float, float, float]   # (x0, y0, x1, y1) PDF görünür sayfa koordinatı (pt)
    text: str
    bg_color: str = "#FFFFFF"                 # "#RRGGBB"
    fg_color: str = "#0F172A"                 # "#RRGGBB"
    font_size: float = 0.0                    # 0 = kutuya otomatik sığdır; >0 = hedef punto (pt)
    bold: bool = False
    align: str = "left"                       # "left" | "center"
    font_family_kind: str = "sans"            # "serif" | "sans"
    italic: bool = False
    lead_bold: bool = False                   # ":" öncesi kalın başlık, sonrası normal gövde
    bg_mode: str = "solid"                    # "texture" | "solid"
    bg_png: bytes = b""                       # doku koruyan temizlenmiş arka plan PNG baytları
    line_spacing: float = 1.20                # satır aralığı çarpanı
    _bg_qimg: Optional[object] = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.rect = _norm_rect(self.rect)
        if self.align not in ("left", "center"):
            self.align = "left"
        if self.font_family_kind not in ("serif", "sans"):
            self.font_family_kind = "sans"
        if self.bg_mode not in ("texture", "solid"):
            self.bg_mode = "texture" if self.bg_png else "solid"
        self.font_size = max(0.0, float(self.font_size))
        self.line_spacing = max(1.0, min(2.0, float(self.line_spacing or 1.20)))

    def bounds(self) -> tuple[float, float, float, float]:
        return _norm_rect(self.rect)

    def contains(self, x: float, y: float, margin: float = 0.0) -> bool:
        x0, y0, x1, y1 = self.bounds()
        return (x0 - margin) <= x <= (x1 + margin) and (y0 - margin) <= y <= (y1 + margin)

    def get_bg_qimage(self):
        """bg_png baytlarını tek sefer decode edip derin kopyalı QImage olarak önbellekte tutar."""
        if not self.bg_png:
            return None
        if self._bg_qimg is not None:
            return self._bg_qimg
        try:
            from PyQt5.QtGui import QImage
            im = QImage.fromData(self.bg_png, "PNG")
            if not im.isNull():
                self._bg_qimg = im.copy()
                return self._bg_qimg
        except Exception:
            pass
        return None

    def clone(self) -> "TextPatch":
        return TextPatch(
            rect=self.bounds(),
            text=str(self.text),
            bg_color=str(self.bg_color),
            fg_color=str(self.fg_color),
            font_size=float(self.font_size),
            bold=bool(self.bold),
            align=str(self.align),
            font_family_kind=str(self.font_family_kind),
            italic=bool(self.italic),
            lead_bold=bool(self.lead_bold),
            bg_mode=str(self.bg_mode),
            bg_png=bytes(self.bg_png),
            line_spacing=float(self.line_spacing),
        )


def _format_inline_rich_line(raw_line: str, lead_bold: bool, all_bold: bool) -> str:
    """
    Tek bir paragraf satırını HTML'e çevirir:
      - '**kalın**' işaretlerini <b>...</b> yapar.
      - lead_bold aktifse (ve all_bold kapalıysa) ilk ':' karakterine kadar olan başlığı kalın yapar.
    """
    if not raw_line:
        return "&nbsp;"

    def _esc_with_md_bold(seg: str) -> str:
        esc = html.escape(seg)
        return re.sub(r"\*\*(.+?)\*\*", r"<b style='font-weight:700;'>\1</b>", esc)

    if lead_bold and not all_bold:
        cpos = raw_line.find(":")
        if 1 <= cpos <= 55 and len(raw_line) > cpos + 1:
            head = html.escape(raw_line[:cpos + 1])
            tail = _esc_with_md_bold(raw_line[cpos + 1:])
            return f"<b style='font-weight:700;'>{head}</b><span style='font-weight:400;'>{tail}</span>"

    return _esc_with_md_bold(raw_line)


def build_patch_html(patch: TextPatch, family_name: str, size_val: float, unit: str = "px") -> str:
    """QTextDocument (unit='px') ve PyMuPDF insert_htmlbox (unit='pt') için ortak zengin HTML üretir."""
    safe_size = max(6.0, float(size_val))
    fallback_generic = "serif" if patch.font_family_kind == "serif" else "sans-serif"
    weight = "700" if patch.bold else "400"
    fstyle = "italic" if patch.italic else "normal"
    align = "center" if patch.align == "center" else "left"
    lh_pct = int(round(max(1.0, min(2.0, patch.line_spacing)) * 100))

    paras = []
    for ln in (patch.text or "").split("\n"):
        inner_html = _format_inline_rich_line(ln, lead_bold=patch.lead_bold, all_bold=patch.bold)
        paras.append(
            f"<p style=\"margin:0; padding:0; line-height:{lh_pct}%; text-align:{align};\">{inner_html}</p>"
        )
    body = "".join(paras) if paras else "<p style=\"margin:0;\"></p>"
    return (
        f"<div style=\"margin:0; padding:0; font-family:'{html.escape(family_name)}', {fallback_generic}; "
        f"font-size:{safe_size:.2f}{unit}; font-weight:{weight}; font-style:{fstyle}; "
        f"color:{patch.fg_color}; text-align:{align}; line-height:{lh_pct}%;\">{body}</div>"
    )


def build_patch_qtextdocument(patch: TextPatch, width_pt: float, font_size_pt: float):
    """PDF nokta (pt) uzayında düzenlenmiş, yakınlaştırmadan bağımsız QTextDocument oluşturur."""
    from PyQt5.QtGui import QFont, QTextDocument, QTextOption
    from core.ocr_patch_engine import ensure_style_qfont_family

    fam = ensure_style_qfont_family(patch.font_family_kind)
    doc = QTextDocument()
    doc.setDocumentMargin(0.0)
    base_font = QFont(fam)
    base_font.setPixelSize(max(6, int(round(max(6.0, font_size_pt)))))
    base_font.setBold(bool(patch.bold))
    base_font.setItalic(bool(patch.italic))
    doc.setDefaultFont(base_font)

    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(opt)
    doc.setTextWidth(max(12.0, float(width_pt)))
    doc.setHtml(build_patch_html(patch, fam, max(6.0, font_size_pt), unit="px"))
    return doc


def resolve_patch_font_size(patch: TextPatch, box_w: float, box_h: float) -> float:
    """
    - font_size > 0 ise: algılanan/seçilen gerçek puntoyu korur; yalnızca metin kutudan taşıyorsa
      taşmayacak kadar nazikçe küçültür.
    - font_size == 0 (Otomatik) ise: QTextDocument ile kutuya sığan en uygun puntoyu bulur.
    """
    txt = (patch.text or "").strip()
    pad = min(4.0, max(1.0, min(box_w, box_h) * 0.04))
    avail_w = max(10.0, box_w - 2.0 * pad)
    avail_h = max(8.0, box_h - 2.0 * pad)
    if not txt:
        return max(8.0, min(32.0, patch.font_size if patch.font_size > 0.5 else avail_h * 0.65))

    try:
        from PyQt5.QtGui import QGuiApplication
        if QGuiApplication.instance() is not None:
            if patch.font_size > 0.5:
                target = max(6.0, min(72.0, float(patch.font_size)))
                doc = build_patch_qtextdocument(patch, avail_w, target)
                if doc.size().height() <= avail_h * 1.08 + 2.0:
                    return round(target, 1)
                # Metin kullanıcı tarafından uzatıldıysa kutudan taşmaması için üst sınırı target yaparak sığdır
                lo, hi = 6.0, target
            else:
                lo, hi = 6.0, min(64.0, max(8.0, avail_h * 0.90))

            best = lo
            for _ in range(12):
                mid = (lo + hi) * 0.5
                doc = build_patch_qtextdocument(patch, avail_w, mid)
                if doc.size().height() <= avail_h + 1.5:
                    best = mid
                    lo = mid
                else:
                    hi = mid
            return round(max(6.0, best), 1)
    except Exception:
        pass

    if patch.font_size > 0.5:
        return max(6.0, float(patch.font_size))
    lines = txt.splitlines() or [txt]
    est_lines = max(len(lines), int(math.ceil(len(txt) / max(4.0, avail_w / 7.5))))
    return max(6.0, min(48.0, (avail_h / max(1, est_lines)) * 0.72))


@dataclass
class Stroke:
    kind: str            # "pen" | "hl"
    color: str           # "#rrggbb"
    width: float         # sayfa birimi (pt)
    pts: list[Pt] = field(default_factory=list)
    alpha: float = 1.0
    pen_type: str = "round"
    widths: list[float] = field(default_factory=list)
    times: list[float] = field(default_factory=list)
    _b: Optional[tuple[float, float, float, float]] = field(default=None, repr=False)
    _geo: Optional[tuple] = field(default=None, repr=False)

    def add(self, x: float, y: float, t: Optional[float] = None) -> None:
        if len(self.times) != len(self.pts):
            self.times = self._times()
        self.pts.append((x, y))
        self.times.append(t if t is not None else (self.times[-1] + 0.012 if self.times else 0.0))
        self._b = None

    def _times(self) -> list[float]:
        if len(self.times) == len(self.pts):
            return self.times
        return [i * 0.012 for i in range(len(self.pts))]

    def max_width(self) -> float:
        mult = {"fountain": FOUNTAIN_RANGE[0], "brush": BRUSH_RANGE[0], "arrow": 4.8}.get(self.pen_type, 1.0)
        return self.width * mult

    def bounds(self) -> tuple[float, float, float, float]:
        if self._b is None:
            xs = [p[0] for p in self.pts]
            ys = [p[1] for p in self.pts]
            m = self.max_width() * 0.75 + 0.5
            self._b = (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)
        return self._b

    def segments(self) -> list[tuple[Pt, Pt]]:
        if self.pen_type == "rect" and len(self.pts) >= 2:
            (x0, y0), (x1, y1) = self.pts[0], self.pts[-1]
            c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            return list(zip(c, c[1:] + c[:1]))
        return list(zip(self.pts, self.pts[1:]))

    def set_end(self, x: float, y: float) -> None:
        self.pts = [self.pts[0], (x, y)]
        self._b = None
        self._geo = None

    def finalize(self) -> None:
        if self.pen_type in SHAPE_TYPES:
            self._b = None
            self._geo = None
            return
        ts = self._times()
        self.pts, self.times = chaikin(self.pts, ts)
        self._b = None
        self._geo = None
        if self.pen_type in ("fountain", "brush"):
            self.widths = self.compute_widths()

    def compute_widths(self) -> list[float]:
        n = len(self.pts)
        if n == 0:
            return []
        ts = self._times()
        v = [0.0] * n
        ema = 0.0
        for i in range(1, n):
            d = math.hypot(self.pts[i][0] - self.pts[i - 1][0], self.pts[i][1] - self.pts[i - 1][1])
            dt = max(1e-3, ts[i] - ts[i - 1])
            ema = d / dt if i == 1 else 0.7 * ema + 0.3 * (d / dt)
            v[i] = ema
        if n > 1:
            v[0] = v[1]
        slow, fast = FOUNTAIN_RANGE if self.pen_type == "fountain" else BRUSH_RANGE
        mult = [slow + (fast - slow) * min(1.0, vi / V_MAX) for vi in v]
        if self.pen_type == "brush" and n > 2:
            k = max(2.0, min(8.0, n / 3.0))
            for i in range(n):
                edge = min(i, n - 1 - i) / k
                mult[i] *= 0.25 + 0.75 * min(1.0, edge)
        sm = mult[:]
        for i in range(1, n - 1):
            sm[i] = (mult[i - 1] + 2 * mult[i] + mult[i + 1]) / 4
        return [self.width * m for m in sm]

    def build_path(self):
        if self.pen_type not in FILLED_TYPES or not self.pts:
            return None
        key = (len(self.pts), self.pen_type, round(self.width, 4))
        if self._geo is not None and self._geo[0] == key:
            return self._geo[1]
        from PyQt5.QtCore import QPointF, QRectF, Qt
        from PyQt5.QtGui import QPainterPath, QPainterPathStroker, QPolygonF
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        t = self.pen_type
        if len(self.pts) == 1:
            x, y = self.pts[0]
            r = self.width / 2
            if t == "highlighter_flat":
                path.addRect(QRectF(x - r, y - r, 2 * r, 2 * r))
            else:
                path.addEllipse(QPointF(x, y), r, r)
        elif t == "arrow":
            (x0, y0), (x1, y1) = self.pts[0], self.pts[-1]
            L = math.hypot(x1 - x0, y1 - y0) or 1.0
            ux, uy = (x1 - x0) / L, (y1 - y0) / L
            nx, ny = -uy, ux
            hl = min(max(4.5 * self.width, 12.0), L * 0.6)
            hw = max(2.4 * self.width, 6.0)
            sw = self.width / 2
            bx, by = x1 - ux * hl, y1 - uy * hl
            poly = [(x0 + nx * sw, y0 + ny * sw), (bx + nx * sw, by + ny * sw), (bx + nx * hw, by + ny * hw),
                    (x1, y1), (bx - nx * hw, by - ny * hw), (bx - nx * sw, by - ny * sw), (x0 - nx * sw, y0 - ny * sw)]
            path.addPolygon(QPolygonF([QPointF(*p) for p in poly]))
            path.closeSubpath()
        elif t == "calligraphy":
            for q in calligraphy_quads(self.pts, self.width):
                path.addPolygon(QPolygonF([QPointF(*p) for p in q]))
                path.closeSubpath()
        elif t in ("fountain", "brush"):
            ws = self.widths if len(self.widths) == len(self.pts) else self.compute_widths()
            self.widths = ws
            left, right = [], []
            n = len(self.pts)
            for i, (x, y) in enumerate(self.pts):
                xa, ya = self.pts[max(0, i - 1)]
                xb, yb = self.pts[min(n - 1, i + 1)]
                dx, dy = xb - xa, yb - ya
                ln = math.hypot(dx, dy) or 1.0
                nx, ny = -dy / ln, dx / ln
                h = ws[i] / 2
                left.append(QPointF(x + nx * h, y + ny * h))
                right.append(QPointF(x - nx * h, y - ny * h))
            path.addPolygon(QPolygonF(left + right[::-1]))
            path.closeSubpath()
        else:
            line = QPainterPath(QPointF(*self.pts[0]))
            for x, y in self.pts[1:]:
                line.lineTo(QPointF(x, y))
            st = QPainterPathStroker()
            st.setWidth(self.width)
            if t == "highlighter_flat":
                st.setCapStyle(Qt.FlatCap)
                st.setJoinStyle(Qt.BevelJoin)
            else:
                st.setCapStyle(Qt.RoundCap)
                st.setJoinStyle(Qt.RoundJoin)
            path = st.createStroke(line)
            path.setFillRule(Qt.WindingFill)
        self._geo = (key, path)
        return path

    def polygons(self) -> list[list[Pt]]:
        path = self.build_path()
        if path is None:
            return []
        out = []
        for poly in path.toSubpathPolygons():
            pts = [(poly.at(i).x(), poly.at(i).y()) for i in range(poly.count())]
            if len(pts) > 1 and pts[0] == pts[-1]:
                pts.pop()
            if len(pts) >= 3:
                out.append(pts)
        return out


def _seg_dist(px: float, py: float, a: Pt, b: Pt) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class InkStore:
    """Sayfa başına çizgi + metin yaması listesi ve Geri Al yığını. Koordinatlar görünür sayfa pt uzayındadır."""

    UNDO_LIMIT = 300

    def __init__(self) -> None:
        self.pages: dict[int, list[Stroke]] = {}
        self.patches: dict[int, list[TextPatch]] = {}
        self._undo: list[tuple] = []
        self._redo: list[tuple] = []

    def strokes(self, page: int) -> list[Stroke]:
        return self.pages.get(page, [])

    def patches_on(self, page: int) -> list[TextPatch]:
        return self.patches.get(page, [])

    def has_ink(self) -> bool:
        return any(self.pages.values()) or any(self.patches.values())

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def clear(self) -> None:
        self.pages.clear()
        self.patches.clear()
        self._undo.clear()
        self._redo.clear()

    def _push(self, action: tuple) -> None:
        self._undo.append(action)
        self._redo.clear()
        if len(self._undo) > self.UNDO_LIMIT:
            del self._undo[0]

    def add(self, page: int, stroke: Stroke) -> None:
        self.pages.setdefault(page, []).append(stroke)
        self._push(("add", page, stroke))

    def add_patch(self, page_idx: int, patch: TextPatch) -> None:
        self.patches.setdefault(page_idx, []).append(patch)
        self._push(("add_patch", page_idx, patch))

    def update_patch(
        self,
        page_idx: int,
        target: Union[int, TextPatch],
        new_patch: TextPatch,
    ) -> bool:
        lst = self.patches.get(page_idx)
        if not lst:
            return False
        if isinstance(target, int):
            if not (0 <= target < len(lst)):
                return False
            idx = target
        else:
            try:
                idx = lst.index(target)
            except ValueError:
                return False
        old_patch = lst[idx]
        lst[idx] = new_patch
        self._push(("upd_patch", page_idx, (old_patch, new_patch)))
        return True

    def remove_patch(self, page_idx: int, patch: TextPatch) -> bool:
        lst = self.patches.get(page_idx)
        if not lst or patch not in lst:
            return False
        idx = lst.index(patch)
        lst.pop(idx)
        self._push(("del_patch", page_idx, (idx, patch)))
        return True

    def patch_at(self, page_idx: int, pdf_pt, y: Optional[float] = None, margin: float = 0.0) -> Optional[TextPatch]:
        if y is not None:
            px, py = float(pdf_pt), float(y)
        elif hasattr(pdf_pt, "x") and hasattr(pdf_pt, "y"):
            px = float(pdf_pt.x() if callable(pdf_pt.x) else pdf_pt.x)
            py = float(pdf_pt.y() if callable(pdf_pt.y) else pdf_pt.y)
        else:
            px, py = float(pdf_pt[0]), float(pdf_pt[1])
        for patch in reversed(self.patches.get(page_idx, [])):
            if patch.contains(px, py, margin=margin):
                return patch
        return None

    def erase_at(self, page: int, x: float, y: float, r: float) -> list[tuple[int, Union[Stroke, TextPatch]]]:
        events: list[tuple[int, Union[Stroke, TextPatch]]] = []
        lst = self.pages.get(page)
        if lst:
            i = len(lst) - 1
            while i >= 0:
                s = lst[i]
                b = s.bounds()
                if b[0] - r <= x <= b[2] + r and b[1] - r <= y <= b[3] + r:
                    lim = r + s.max_width() / 2
                    if len(s.pts) == 1:
                        hit = math.hypot(x - s.pts[0][0], y - s.pts[0][1]) <= lim
                    else:
                        hit = any(_seg_dist(x, y, a, c) <= lim for a, c in s.segments())
                    if hit:
                        events.append((i, lst.pop(i)))
                i -= 1

        plst = self.patches.get(page)
        if plst:
            j = len(plst) - 1
            while j >= 0:
                ptch = plst[j]
                if ptch.contains(x, y, margin=r):
                    events.append((j, plst.pop(j)))
                j -= 1
        return events

    def commit_erase(self, page: int, events: list[tuple[int, Union[Stroke, TextPatch]]]) -> None:
        if events:
            self._push(("del", page, events))

    def clear_page(self, page_idx: int) -> int:
        lst = self.pages.get(page_idx)
        plst = self.patches.get(page_idx)
        removed_strokes = list(lst) if lst else []
        removed_patches = list(plst) if plst else []
        if not removed_strokes and not removed_patches:
            return 0
        if lst:
            lst.clear()
        if plst:
            plst.clear()
        self._push(("clear", page_idx, (removed_strokes, removed_patches)))
        return len(removed_strokes) + len(removed_patches)

    def undo(self) -> Optional[int]:
        if not self._undo:
            return None
        action = self._undo.pop()
        kind, page, data = action
        if kind == "add":
            lst = self.pages.setdefault(page, [])
            if data in lst:
                lst.remove(data)
        elif kind == "add_patch":
            plst = self.patches.setdefault(page, [])
            if data in plst:
                plst.remove(data)
        elif kind == "upd_patch":
            old_p, new_p = data
            plst = self.patches.setdefault(page, [])
            if new_p in plst:
                plst[plst.index(new_p)] = old_p
        elif kind == "del_patch":
            idx, old_p = data
            plst = self.patches.setdefault(page, [])
            plst.insert(min(idx, len(plst)), old_p)
        elif kind == "clear":
            lst = self.pages.setdefault(page, [])
            plst = self.patches.setdefault(page, [])
            if isinstance(data, tuple) and len(data) == 2:
                rem_strokes, rem_patches = data
                lst[:0] = rem_strokes
                plst[:0] = rem_patches
            else:
                lst[:0] = data
        else:
            lst = self.pages.setdefault(page, [])
            plst = self.patches.setdefault(page, [])
            for idx, item in reversed(data):
                if isinstance(item, TextPatch):
                    plst.insert(min(idx, len(plst)), item)
                else:
                    lst.insert(min(idx, len(lst)), item)
        self._redo.append(action)
        if len(self._redo) > self.UNDO_LIMIT:
            del self._redo[0]
        return page

    def redo(self) -> Optional[int]:
        if not self._redo:
            return None
        action = self._redo.pop()
        kind, page, data = action
        if kind == "add":
            self.pages.setdefault(page, []).append(data)
        elif kind == "add_patch":
            self.patches.setdefault(page, []).append(data)
        elif kind == "upd_patch":
            old_p, new_p = data
            plst = self.patches.setdefault(page, [])
            if old_p in plst:
                plst[plst.index(old_p)] = new_p
        elif kind == "del_patch":
            _idx, old_p = data
            plst = self.patches.setdefault(page, [])
            if old_p in plst:
                plst.remove(old_p)
        elif kind == "clear":
            lst = self.pages.setdefault(page, [])
            plst = self.patches.setdefault(page, [])
            if isinstance(data, tuple) and len(data) == 2:
                rem_strokes, rem_patches = data
                for s in rem_strokes:
                    if s in lst:
                        lst.remove(s)
                for pt in rem_patches:
                    if pt in plst:
                        plst.remove(pt)
            else:
                for s in data:
                    if s in lst:
                        lst.remove(s)
        else:
            lst = self.pages.setdefault(page, [])
            plst = self.patches.setdefault(page, [])
            for _idx, item in data:
                if isinstance(item, TextPatch):
                    if item in plst:
                        plst.remove(item)
                else:
                    if item in lst:
                        lst.remove(item)
        self._undo.append(action)
        if len(self._undo) > self.UNDO_LIMIT:
            del self._undo[0]
        return page

    def _remap_pages(self, fn) -> None:
        new_pages: dict[int, list[Stroke]] = {}
        for p, v in self.pages.items():
            q = fn(p)
            if q is not None:
                new_pages[q] = v
        self.pages = new_pages

        new_patches: dict[int, list[TextPatch]] = {}
        for p, v in self.patches.items():
            q = fn(p)
            if q is not None:
                new_patches[q] = v
        self.patches = new_patches

        undo = []
        for act in self._undo:
            q = fn(act[1])
            if q is not None:
                undo.append((act[0], q, act[2]))
        self._undo = undo

        redo = []
        for act in self._redo:
            q = fn(act[1])
            if q is not None:
                redo.append((act[0], q, act[2]))
        self._redo = redo

    def on_pages_deleted(self, deleted_indices: set[int]) -> None:
        dels = set(deleted_indices)

        def fn(p: int):
            if p in dels:
                return None
            return p - sum(1 for d in dels if d < p)
        self._remap_pages(fn)

    def on_pages_inserted(self, insert_at: int, count: int) -> None:
        self._remap_pages(lambda p: p + count if p >= insert_at else p)

    def on_delete(self, i: int) -> None:
        self.on_pages_deleted({i})

    def on_insert(self, i: int) -> None:
        self.on_pages_inserted(i, 1)

    def on_move(self, src: int, dst: int) -> None:
        def m(p: int) -> int:
            if p == src:
                return dst
            if src < dst and src < p <= dst:
                return p - 1
            if dst < src and dst <= p < src:
                return p + 1
            return p
        self.pages = {m(p): v for p, v in self.pages.items()}
        self.patches = {m(p): v for p, v in self.patches.items()}
        self._undo.clear()
        self._redo.clear()

    def on_rotate(self, page: int, delta: int, w: float, h: float) -> None:
        delta %= 360

        def rot_pt(x: float, y: float) -> tuple[float, float]:
            if delta == 90:
                return (h - y, x)
            if delta == 270:
                return (y, w - x)
            if delta == 180:
                return (w - x, h - y)
            return (x, y)

        for s in self.pages.get(page, []):
            s.pts = [rot_pt(x, y) for x, y in s.pts]
            s._b = None
            s._geo = None

        for ptch in self.patches.get(page, []):
            x0, y0, x1, y1 = ptch.bounds()
            corners = [rot_pt(x0, y0), rot_pt(x1, y0), rot_pt(x1, y1), rot_pt(x0, y1)]
            xs = [c[0] for c in corners]
            ys = [c[1] for c in corners]
            ptch.rect = (min(xs), min(ys), max(xs), max(ys))
            if ptch.bg_png and delta in (90, 180, 270):
                try:
                    from PyQt5.QtGui import QTransform
                    from core.ocr_patch_engine import qimage_to_png_bytes
                    im = ptch.get_bg_qimage()
                    if im is not None:
                        rot_im = im.transformed(QTransform().rotate(delta)).copy()
                        ptch.bg_png = qimage_to_png_bytes(rot_im)
                        ptch._bg_qimg = rot_im
                except Exception:
                    ptch._bg_qimg = None

        self._undo.clear()
        self._redo.clear()

    on_page_rotated = on_rotate

    # ---- Sıfır-kasma ani kapanma / elektrik kesintisi kurtarma serileştirme
    def export_recovery_snapshot(self, source_path: str) -> Optional[dict]:
        """Ana GUI thread'inde çizim ve metin yamalarının hafif JSON uyumlu kopyasını üretir."""
        if not self.has_ink() or not source_path:
            return None
        pages_out: dict[str, list[dict]] = {}
        for pg, strokes in self.pages.items():
            if not strokes:
                continue
            arr = []
            for s in strokes:
                rec = {
                    "k": s.kind,
                    "c": s.color,
                    "w": round(float(s.width), 2),
                    "a": round(float(s.alpha), 3),
                    "t": s.pen_type,
                    "p": [[round(float(x), 2), round(float(y), 2)] for x, y in s.pts],
                }
                if s.widths:
                    rec["ws"] = [round(float(vw), 2) for vw in s.widths]
                arr.append(rec)
            if arr:
                pages_out[str(int(pg))] = arr

        patches_out: dict[str, list[dict]] = {}
        for pg, plist in self.patches.items():
            if not plist:
                continue
            arr = []
            for pt in plist:
                arr.append({
                    "r": [round(float(v), 2) for v in pt.bounds()],
                    "txt": pt.text,
                    "bg": pt.bg_color,
                    "fg": pt.fg_color,
                    "fs": round(float(pt.font_size), 2),
                    "b": bool(pt.bold),
                    "al": pt.align,
                    "ff": pt.font_family_kind,
                    "it": bool(pt.italic),
                    "lb": bool(pt.lead_bold),
                    "bm": pt.bg_mode,
                    "ls": round(float(pt.line_spacing), 2),
                    "png": base64.b64encode(pt.bg_png).decode("ascii") if pt.bg_png else "",
                })
            if arr:
                patches_out[str(int(pg))] = arr

        if not pages_out and not patches_out:
            return None
        return {
            "version": 1,
            "source_path": os.path.abspath(source_path),
            "saved_at": round(time.time(), 2),
            "pages": pages_out,
            "patches": patches_out,
        }

    def load_recovery_dict(self, data: dict) -> int:
        """Kurtarma JSON sözlüğündeki çizim ve metin yamalarını bellekten yükler; yüklenen öğe sayısını döner."""
        if not isinstance(data, dict):
            return 0
        self.clear()
        count = 0
        for pg_k, raw_strokes in (data.get("pages") or {}).items():
            try:
                pg = int(pg_k)
            except (TypeError, ValueError):
                continue
            if pg < 0 or not isinstance(raw_strokes, list):
                continue
            for item in raw_strokes:
                if not isinstance(item, dict):
                    continue
                pts = [(float(p[0]), float(p[1])) for p in (item.get("p") or []) if isinstance(p, (list, tuple)) and len(p) >= 2]
                if not pts:
                    continue
                ws = [float(x) for x in (item.get("ws") or [])]
                s = Stroke(
                    kind=str(item.get("k", "pen")),
                    color=str(item.get("c", "#EF4444")),
                    width=float(item.get("w", 3.0)),
                    pts=pts,
                    alpha=float(item.get("a", 1.0)),
                    pen_type=str(item.get("t", "round")),
                    widths=ws,
                )
                self.pages.setdefault(pg, []).append(s)
                self._undo.append(("add", pg, s))
                count += 1

        for pg_k, raw_patches in (data.get("patches") or {}).items():
            try:
                pg = int(pg_k)
            except (TypeError, ValueError):
                continue
            if pg < 0 or not isinstance(raw_patches, list):
                continue
            for item in raw_patches:
                if not isinstance(item, dict):
                    continue
                rect = item.get("r") or (0.0, 0.0, 100.0, 40.0)
                if not isinstance(rect, (list, tuple)) or len(rect) < 4:
                    continue
                b64 = item.get("png") or ""
                try:
                    bg_bytes = base64.b64decode(b64.encode("ascii")) if b64 else b""
                except Exception:
                    bg_bytes = b""
                pt = TextPatch(
                    rect=(float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])),
                    text=str(item.get("txt", "")),
                    bg_color=str(item.get("bg", "#FFFFFF")),
                    fg_color=str(item.get("fg", "#0F172A")),
                    font_size=float(item.get("fs", 0.0)),
                    bold=bool(item.get("b", False)),
                    align=str(item.get("al", "left")),
                    font_family_kind=str(item.get("ff", "sans")),
                    italic=bool(item.get("it", False)),
                    lead_bold=bool(item.get("lb", False)),
                    bg_mode=str(item.get("bm", "solid")),
                    bg_png=bg_bytes,
                    line_spacing=float(item.get("ls", 1.20)),
                )
                self.patches.setdefault(pg, []).append(pt)
                self._undo.append(("add_patch", pg, pt))
                count += 1
        return count

    # ---- PDF'e zengin metin + arka plan dokusu + vektörel çizim işleme
    @staticmethod
    def _burn_patch_text(page, patch: TextPatch) -> None:
        import fitz
        from core.ocr_patch_engine import find_style_font_files, qimage_to_png_bytes

        x0, y0, x1, y1 = patch.bounds()
        bw, bh = max(4.0, x1 - x0), max(4.0, y1 - y0)
        outer_rect = fitz.Rect(x0, y0, x1, y1)
        dm = page.derotation_matrix

        # 1) Arka plan: 'texture' modunda temizlenmiş parşömen/zemin dokusunu (bg_png),
        #    'solid' modunda veya bg_png yoksa düz zemin dikdörtgenini yerleştir.
        placed_texture = False
        if patch.bg_mode == "texture" and patch.bg_png:
            try:
                page.insert_image(outer_rect, stream=patch.bg_png, overlay=True)
                placed_texture = True
            except Exception:
                placed_texture = False

        if not placed_texture:
            bg_rgb = _hex_to_rgb01(patch.bg_color)
            sh = page.new_shape()
            corners = [
                fitz.Point(x0, y0) * dm,
                fitz.Point(x1, y0) * dm,
                fitz.Point(x1, y1) * dm,
                fitz.Point(x0, y1) * dm,
                fitz.Point(x0, y0) * dm,
            ]
            sh.draw_polyline(corners)
            sh.finish(color=None, fill=bg_rgb, fill_opacity=1.0, closePath=True)
            sh.commit()

        txt = patch.text or ""
        if not txt.strip():
            return

        pad = min(4.0, max(1.0, min(bw, bh) * 0.04))
        inner = fitz.Rect(x0 + pad, y0 + pad, max(x0 + pad + 4.0, x1 - pad), max(y0 + pad + 4.0, y1 - pad))
        fs = resolve_patch_font_size(patch, bw, bh)
        font_files = find_style_font_files(patch.font_family_kind)

        # 2) Gömülü Serif/Sans TTF ailesiyle (Normal + Bold + Italic + BoldItalic) vektörel HTML kutusu
        if hasattr(page, "insert_htmlbox") and font_files.get("regular"):
            reg_p = font_files["regular"]
            bld_p = font_files["bold"] or reg_p
            ita_p = font_files["italic"] or reg_p
            bi_p = font_files["bold_italic"] or bld_p
            font_dir = os.path.dirname(reg_p)
            arch = fitz.Archive(font_dir)
            fam_tag = "TahtaSerif" if patch.font_family_kind == "serif" else "TahtaSans"
            generic = "serif" if patch.font_family_kind == "serif" else "sans-serif"
            lh_css = f"{max(1.0, min(2.0, patch.line_spacing)):.2f}"
            align_css = "center" if patch.align == "center" else "left"
            weight_css = "700" if patch.bold else "400"
            style_css = "italic" if patch.italic else "normal"

            css = (
                f"@font-face {{ font-family: '{fam_tag}'; src: url('{os.path.basename(reg_p)}'); font-weight: 400; font-style: normal; }}\n"
                f"@font-face {{ font-family: '{fam_tag}'; src: url('{os.path.basename(bld_p)}'); font-weight: 700; font-style: normal; }}\n"
                f"@font-face {{ font-family: '{fam_tag}'; src: url('{os.path.basename(ita_p)}'); font-weight: 400; font-style: italic; }}\n"
                f"@font-face {{ font-family: '{fam_tag}'; src: url('{os.path.basename(bi_p)}'); font-weight: 700; font-style: italic; }}\n"
                f"body, div, p {{ margin: 0; padding: 0; font-family: '{fam_tag}', {generic}; "
                f"font-size: {fs:.2f}pt; font-weight: {weight_css}; font-style: {style_css}; "
                f"color: {patch.fg_color}; text-align: {align_css}; line-height: {lh_css}; }}\n"
                f"b {{ font-weight: 700; }}"
            )
            paras = [
                f"<p>{_format_inline_rich_line(ln, lead_bold=patch.lead_bold, all_bold=patch.bold)}</p>"
                for ln in txt.split("\n")
            ]
            html_body = "<div>" + "".join(paras) + "</div>"
            try:
                page.insert_htmlbox(inner, html_body, css=css, archive=arch, scale_low=0)
                return
            except Exception:
                pass

        # 3) Yedek: 300 DPI süper-keskin şeffaf QTextDocument katmanı + aranabilir metin
        try:
            from PyQt5.QtCore import Qt
            from PyQt5.QtGui import QGuiApplication, QImage, QPainter
            if QGuiApplication.instance() is not None:
                dpi_scale = 300.0 / 72.0
                iw = max(8, int(round(inner.width * dpi_scale)))
                ih = max(8, int(round(inner.height * dpi_scale)))
                timg = QImage(iw, ih, QImage.Format_ARGB32_Premultiplied)
                timg.fill(Qt.transparent)
                doc_qt = build_patch_qtextdocument(patch, inner.width, fs)
                qp = QPainter(timg)
                qp.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
                qp.scale(dpi_scale, dpi_scale)
                doc_qt.drawContents(qp)
                qp.end()
                page.insert_image(inner, stream=qimage_to_png_bytes(timg), overlay=True)
                return
        except Exception:
            pass

        fg_rgb = _hex_to_rgb01(patch.fg_color)
        reg_f = font_files.get("regular")
        font_obj = fitz.Font(fontfile=reg_f) if (reg_f and os.path.isfile(reg_f)) else fitz.Font("helv")
        tw = fitz.TextWriter(page.rect)
        tw.fill_textbox(inner, txt, font=font_obj, fontsize=max(6.0, fs))
        tw.write_text(page, color=fg_rgb)

    def burn(self, doc) -> None:
        """Metin yamalarını doku + zengin Serif/Sans metin, kalem darbelerini vektör poligon olarak gömer."""
        import fitz

        all_pages = sorted(set(self.pages.keys()) | set(self.patches.keys()))
        for pno in all_pages:
            if not (0 <= pno < doc.page_count):
                continue
            page = doc[pno]

            for ptch in self.patches.get(pno, []):
                self._burn_patch_text(page, ptch)

            strokes = self.pages.get(pno, [])
            if not strokes:
                continue
            dm = page.derotation_matrix
            sh = page.new_shape()

            def tp(pts):
                return [fitz.Point(x, y) * dm for x, y in pts]

            for s in strokes:
                rgb = _hex_to_rgb01(s.color)
                if s.pen_type in FILLED_TYPES:
                    polys = s.polygons()
                    if not polys:
                        continue
                    for poly in polys:
                        sh.draw_polyline(tp(poly))
                    sh.finish(color=None, fill=rgb, fill_opacity=s.alpha, even_odd=False, closePath=True)
                    continue
                if s.pen_type == "rect" and len(s.pts) >= 2:
                    (x0, y0), (x1, y1) = s.pts[0], s.pts[-1]
                    corners = tp([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
                    sh.draw_polyline(corners)
                    sh.finish(color=rgb, fill=None, width=s.width, closePath=True, lineCap=0, lineJoin=0,
                              stroke_opacity=s.alpha)
                    continue
                pts = tp(s.pts)
                if len(pts) == 1:
                    pts.append(fitz.Point(pts[0].x + 0.01, pts[0].y))
                sh.draw_polyline(pts)
                if s.pen_type == "dashed":
                    sh.finish(color=rgb, fill=None, width=s.width, closePath=False, lineCap=0, lineJoin=1,
                              stroke_opacity=s.alpha,
                              dashes="[%.2f %.2f] 0" % (s.width * DASH_PATTERN[0], s.width * DASH_PATTERN[1]))
                else:
                    sh.finish(color=rgb, fill=None, width=s.width, closePath=False,
                              lineCap=1, lineJoin=1, stroke_opacity=s.alpha)
            sh.commit()


# ==============================================================================
# Geçici Çizim Kurtarma Dosyası Yardımcıları (~/.cache/tahtapdf/recovery/)
# ==============================================================================
def get_recovery_dir(base_dir: Optional[str] = None) -> str:
    if base_dir:
        return os.path.abspath(base_dir)
    home_cache = os.path.join(os.path.expanduser("~"), ".cache", "tahtapdf", "recovery")
    try:
        parent = os.path.dirname(os.path.dirname(home_cache))
        if os.path.isdir(os.path.expanduser("~")) and (os.path.isdir(parent) or os.access(os.path.expanduser("~"), os.W_OK)):
            return home_cache
    except Exception:
        pass
    return os.path.join(tempfile.gettempdir(), "tahtapdf_recovery")


def recovery_path_for(source_path: str, recovery_dir: Optional[str] = None) -> str:
    norm = os.path.normcase(os.path.abspath(source_path))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    return os.path.join(get_recovery_dir(recovery_dir), f"{digest}.json")


def remove_recovery_file(source_path: Optional[str], recovery_dir: Optional[str] = None) -> None:
    if not source_path:
        return
    try:
        rp = recovery_path_for(source_path, recovery_dir)
        if os.path.isfile(rp):
            os.remove(rp)
    except OSError:
        pass


def read_recovery_file(source_path: Optional[str], recovery_dir: Optional[str] = None) -> Optional[dict]:
    if not source_path:
        return None
    rp = recovery_path_for(source_path, recovery_dir)
    if not os.path.isfile(rp):
        return None
    try:
        with open(rp, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or (not data.get("pages") and not data.get("patches")):
            remove_recovery_file(source_path, recovery_dir)
            return None
        return data
    except Exception:
        return None


def write_recovery_snapshot_atomic(snapshot: Optional[dict], target_path: str) -> None:
    """Arka plan thread'inden atomik (.tmp -> os.replace) kurtarma JSON yazımı."""
    if not snapshot or not target_path:
        return
    parent = os.path.dirname(target_path)
    tmp = f"{target_path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        os.makedirs(parent, exist_ok=True)
        payload = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
        os.replace(tmp, target_path)
    except OSError:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except OSError:
            pass
