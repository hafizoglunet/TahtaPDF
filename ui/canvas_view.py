# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - Dokunmatik tuval: kesintisiz dikey akış + tek sayfa, ataletli kaydırma, pinch zoom, çizim, Odakla."""
from __future__ import annotations

from bisect import bisect_right
import math
import os
import sys
import threading
import time
from typing import Optional

from PyQt5.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QScroller,
                             QVBoxLayout, QWidget)

from core.ink_store import (
    DASH_PATTERN,
    FILLED_TYPES,
    HL_ALPHA,
    SHAPE_TYPES,
    InkStore,
    Stroke,
    TextPatch,
    build_patch_qtextdocument,
    resolve_patch_font_size,
)
from core.recent_and_usb import find_usb_pdfs
from core.pdf_engine import MAX_RENDER_DIM, PdfEngine

ERASER_PX = 20.0
PAGE_GAP = 14.0           # Kesintisiz dikey akışta sayfalar arası koyu gri boşluk (px)
SPREAD_GAP = 18.0         # 2 Sayfa Yan Yana görünümünde sol ve sağ sayfa arası ayırıcı boşluk (px)
INERTIA_FRICTION = 0.90   # Kinetik kaydırma sürtünme katsayısı
BG = QColor("#475569")


def paint_laser(p: QPainter, pts: list, alpha: float = 1.0) -> None:
    """Lazer işaretçi: parlak beyaz çekirdek + sarı/neon kırmızı hale."""
    if not pts:
        return
    p.setBrush(Qt.NoBrush)
    path = QPainterPath(pts[0])
    for q in pts[1:]:
        path.lineTo(q)
    for width, rgb, a in ((28, (255, 40, 40), 0.20), (17, (255, 70, 30), 0.38),
                          (9, (255, 214, 10), 0.62), (4, (255, 255, 255), 1.0)):
        c = QColor(*rgb)
        c.setAlphaF(max(0.0, min(1.0, a * alpha)))
        p.setPen(QPen(c, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if len(pts) == 1:
            p.drawPoint(pts[0])
        else:
            p.drawPath(path)


def paint_stroke(p: QPainter, s: Stroke, scale: float, ox: float, oy: float) -> None:
    """Bir darbeyi (sayfa pt koordinatları) ölçek/öteleme ile çizer. Tuval ve ayar önizlemesi ortak kullanır."""
    col = QColor(s.color)
    col.setAlphaF(s.alpha)
    if s.pen_type in FILLED_TYPES:
        path = s.build_path()
        if path is None:
            return
        p.save()
        p.translate(ox, oy)
        p.scale(scale, scale)
        p.setBrush(col)
        # kaligrafi: 35° geçişlerde şerit incelse bile kaybolmasın diye kozmetik kıl çizgi
        p.setPen(QPen(col, 0) if s.pen_type == "calligraphy" else Qt.NoPen)
        p.drawPath(path)
        p.restore()
        return

    def w(x: float, y: float) -> QPointF:
        return QPointF(x * scale + ox, y * scale + oy)

    wpx = max(1.0, s.width * scale)
    if s.pen_type == "rect" and len(s.pts) >= 2:      # köşeleri net, içi boş vurgu dikdörtgeni
        (x0, y0), (x1, y1) = s.pts[0], s.pts[-1]
        p.setPen(QPen(col, wpx, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(w(x0, y0), w(x1, y1)).normalized())
        return
    if s.pen_type == "dashed":
        pen = QPen(col, wpx, Qt.CustomDashLine, Qt.FlatCap, Qt.RoundJoin)
        pen.setDashPattern([DASH_PATTERN[0], DASH_PATTERN[1]])
    else:
        pen = QPen(col, wpx, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    pts = s.pts
    if len(pts) == 1:
        p.drawPoint(w(*pts[0]))
        return
    path = QPainterPath(w(*pts[0]))
    for i in range(1, len(pts) - 1):
        a, b = w(*pts[i]), w(*pts[i + 1])
        path.quadTo(w(*pts[i]), (a + b) / 2)
    path.lineTo(w(*pts[-1]))
    p.drawPath(path)


def paint_text_patch(p: QPainter, patch: TextPatch, screen_rect: QRectF, scale: float, show_hint: bool = False) -> None:
    """
    Bir metin yamasını (TextPatch) önce temizlenmiş zemin dokusu (bg_png) veya düz zemin rengiyle kapatır,
    ardından QTextDocument ile Serif/Sans, '• Kalın Başlık:' ve gerçek punto stilini koruyarak çizer.
    """
    if screen_rect.isEmpty() or screen_rect.width() < 2.0 or screen_rect.height() < 2.0 or scale <= 0.01:
        return
    p.save()

    # 1) Arka plan: doku koruma ('texture') veya düz renk ('solid')
    bg_img = patch.get_bg_qimage() if patch.bg_mode == "texture" else None
    if bg_img is not None and not bg_img.isNull():
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawImage(screen_rect, bg_img, QRectF(0, 0, bg_img.width(), bg_img.height()))
    else:
        bg = QColor(patch.bg_color)
        bg.setAlpha(255)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRect(screen_rect)

    if show_hint:
        hint_pen = QPen(QColor(56, 189, 248, 170), 1.5, Qt.DashLine)
        p.setPen(hint_pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(screen_rect.adjusted(0.75, 0.75, -0.75, -0.75))

    txt = patch.text or ""
    if txt.strip():
        x0, y0, x1, y1 = patch.bounds()
        bw, bh = max(8.0, x1 - x0), max(8.0, y1 - y0)
        pad_pt = min(4.0, max(1.0, min(bw, bh) * 0.04))
        avail_w_pt = max(8.0, bw - 2.0 * pad_pt)
        avail_h_pt = max(6.0, bh - 2.0 * pad_pt)
        fs_pt = max(6.0, resolve_patch_font_size(patch, bw, bh))

        doc = build_patch_qtextdocument(patch, avail_w_pt, fs_pt)
        doc_h = doc.size().height()
        y_off_pt = max(0.0, (avail_h_pt - doc_h) * 0.5)

        p.setClipRect(screen_rect)
        p.translate(screen_rect.left() + pad_pt * scale, screen_rect.top() + (pad_pt + y_off_pt) * scale)
        p.scale(scale, scale)
        doc.drawContents(p, QRectF(0.0, -y_off_pt, avail_w_pt, avail_h_pt + y_off_pt))
    p.restore()


class CanvasView(QWidget):
    LASER_HOLD_MS = 1200      # parmak kalktıktan sonra iz bu kadar kalır
    LASER_FADE_MS = 300       # sonra bu sürede solar
    PRERENDER_IDLE_MS = 120   # sayfada 120 ms hareketsiz kalınca N+1 arka plan ön-hazırlama
    SCROLL_FRAME_S = 0.024 if sys.platform.startswith("linux") else 0.016  # Linux X11/XWayland bant genişliği koruması (~42 FPS) / Windows 60 FPS
    PAGE_GAP = PAGE_GAP
    SPREAD_GAP = SPREAD_GAP

    pageChanged = pyqtSignal(int)
    openRequested = pyqtSignal()
    focusChanged = pyqtSignal(bool)
    fitChanged = pyqtSignal(str)
    viewModeChanged = pyqtSignal(str)
    twoPageChanged = pyqtSignal(bool)
    coverPageChanged = pyqtSignal(bool)
    inkChanged = pyqtSignal()
    touched = pyqtSignal()
    regionSelected = pyqtSignal(int, QRectF, QRectF)
    patchTapped = pyqtSignal(int, object)
    tapAtPagePoint = pyqtSignal(int, object)

    def __init__(self, engine: PdfEngine, ink: InkStore, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.engine, self.ink = engine, ink
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setFocusPolicy(Qt.NoFocus)

        self.eraser_px = ERASER_PX
        self.warm_paper = False            # Sıcak Kağıt (sepya) katmanı: yeniden render yok
        self.dark_paper = False            # Koyu Kağıt (ters renk) göz koruma katmanı: yeniden render yok
        self.edge_tap_nav = False          # Yalnızca Sunum Modu + Kaydır aracında sağ/sol kenar dokunuşuyla sayfa çevirme
        self.view_mode = "continuous"      # continuous (varsayılan dikey akış) | single (slayt)
        self.two_page = False              # True -> 2 Sayfa Yan Yana (Çift Sayfa / Kitap Görünümü)
        self.cover_page = False            # True -> 1. sayfa tek kapak (1 | 2-3, 4-5), False -> doğrudan (1-2, 3-4)
        self.laser_hold_ms = self.LASER_HOLD_MS
        self.laser_fade_ms = self.LASER_FADE_MS
        self._laser_pts: list[QPointF] = []
        self._laser_alpha = 1.0
        self._laser_fading = False
        self._laser_timer = QTimer(self)
        self._laser_timer.setSingleShot(False)
        self._laser_timer.timeout.connect(self._laser_tick)

        self.tool = "pan"                 # pan | pen | hl | eraser | focus
        # Kalem ve Fosforlu ayarları birbirinden BAĞIMSIZDIR (uç türü, renk, kalınlık[pt])
        self.pen_cfg = {"type": "round", "color": "#EF4444", "width": 3.0}
        self.hl_cfg = {"type": "highlighter_flat", "color": "#FACC15", "width": 24.0}
        self.page = 0
        self.scale = 1.0
        self.off_x = 0.0
        self.off_y = 0.0
        self.scroll_y = 0.0
        self.y_offsets: list[float] = []
        self._page_w_px: list[float] = []
        self._page_h_px: list[float] = []
        self._rows: list[tuple[int, ...]] = []
        self._page_to_row: list[int] = []
        self._row_y_offsets: list[float] = []
        self._row_w_px: list[float] = []
        self._row_h_px: list[float] = []
        self._layout_sig: Optional[tuple] = None
        self.total_doc_height = 0.0
        self._max_pw = 0.0

        self.fit_mode = "page"            # page | width | custom
        self.focus_rect: Optional[QRectF] = None
        self._focus_pix = None
        self._detail = None               # list of (page, QRectF pdf, QPixmap) veya tek kayıt

        self._g: Optional[str] = None     # aktif hareket: pan|pen|erase|rb|laser
        self._p0 = QPointF()
        self._pan_t0 = 0.0
        self._pan_max_dist = 0.0
        self._o0 = (0.0, 0.0)
        self._scroll0 = 0.0
        self._over = 0.0
        self._stroke: Optional[Stroke] = None
        self._stroke_page: int = 0
        self._trail: list[QPointF] = []
        self._erase_by_page: dict[int, list] = {}
        self._erase_pos: Optional[QPointF] = None
        self._rb: Optional[QRectF] = None
        self.pending_selection: Optional[tuple[int, QRectF]] = None
        self._pinching = False
        self._touch_live = False
        self._touch_last = 0.0
        self._pinch = (1.0, 1.0, 0, 0.0, 0.0)  # d0, s0, anchor_pg, anchor_x, anchor_y

        # Kinetik (ataletli) kaydırma zamanlayıcısı — hareketsizken tamamen kapalıdır (%0 CPU)
        self._vel_samples: list[tuple[float, float]] = []
        self._vel_y = 0.0
        self._inertia_t = 0.0
        self._inertia_timer = QTimer(self)
        self._inertia_timer.setInterval(16)
        self._inertia_timer.timeout.connect(self._inertia_tick)

        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(80)
        self._settle.timeout.connect(self._on_settle_render)
        self._prerender_timer = QTimer(self)
        self._prerender_timer.setSingleShot(True)
        self._prerender_timer.setInterval(self.PRERENDER_IDLE_MS)
        self._prerender_timer.timeout.connect(self._on_prerender_idle)
        self._scroll_frame_timer = QTimer(self)
        self._scroll_frame_timer.setSingleShot(True)
        self._scroll_frame_timer.timeout.connect(self._flush_scroll_frame)
        self._scroll_frame_pending = False
        self._last_scroll_frame_t = 0.0
        self._display_cache: dict[int, tuple[int, int, int, QPixmap]] = {}
        self._last_dpr = 1.0
        self._cached_dpr = 0.0
        self._last_single_wrect: Optional[QRectF] = None
        if hasattr(self.engine, "page_rects_refined"):
            self.engine.page_rects_refined.connect(self._on_page_rects_refined)
        if hasattr(self.engine, "page_rendered"):
            self.engine.page_rendered.connect(self._on_engine_page_rendered)
        if hasattr(self.engine, "document_closed"):
            self.engine.document_closed.connect(self._display_cache.clear)

    MAX_RENDER_DIM = MAX_RENDER_DIM

    # ------------------------------------------------------------ yardımcılar & sanal dikey düzen
    @property
    def focus_active(self) -> bool:
        return self.focus_rect is not None

    @property
    def is_continuous(self) -> bool:
        return self.view_mode == "continuous" and self.focus_rect is None

    def _refresh_dpr(self) -> float:
        w_dpr = float(self.devicePixelRatioF()) if hasattr(self, "devicePixelRatioF") else float(self.devicePixelRatio())
        wh = self.window().windowHandle() if self.window() is not None else None
        s_dpr = float(wh.devicePixelRatio()) if wh is not None else 1.0
        app = QGuiApplication.instance()
        a_dpr = float(app.devicePixelRatio()) if app is not None else 1.0
        self._cached_dpr = max(1.0, w_dpr, s_dpr, a_dpr)
        return self._cached_dpr

    def _dpr(self) -> float:
        if self._cached_dpr > 0.0:
            return self._cached_dpr
        return self._refresh_dpr()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self._refresh_dpr()

    def _page_rect(self, page_idx: Optional[int] = None) -> QRectF:
        sz = self.engine.get_page_size(self.page if page_idx is None else page_idx)
        return QRectF(0, 0, sz.width(), sz.height())

    def _content(self) -> QRectF:
        return self.focus_rect if self.focus_rect is not None else self._page_rect()

    def spread_pages_for(self, page_idx: Optional[int] = None) -> tuple[int, ...]:
        """Verilen sayfanın içinde yer aldığı tekli veya ikili yan yana sayfa grubunu (0-tabanlı) döndürür."""
        if not self.engine.is_open or self.engine.page_count <= 0:
            return ()
        n = self.engine.page_count
        pg = max(0, min(n - 1, self.page if page_idx is None else int(page_idx)))
        if not self.two_page or n <= 1:
            return (pg,)
        if self.cover_page:
            if pg == 0:
                return (0,)
            left = 1 + ((pg - 1) // 2) * 2
        else:
            left = (pg // 2) * 2
        if left + 1 < n:
            return (left, left + 1)
        return (left,)

    def _build_spread_rows(self) -> list[tuple[int, ...]]:
        if not self.engine.is_open or self.engine.page_count <= 0:
            return []
        n = self.engine.page_count
        if not self.two_page or n <= 1:
            return [(i,) for i in range(n)]
        rows: list[tuple[int, ...]] = []
        i = 0
        if self.cover_page:
            rows.append((0,))
            i = 1
        while i < n:
            if i + 1 < n:
                rows.append((i, i + 1))
                i += 2
            else:
                rows.append((i,))
                i += 1
        return rows

    def _fit_target_metrics_pt(self, target_pg: int) -> tuple[float, float, float]:
        """Sığdırma hesabı için (toplam_genişlik_pt, maks_yükseklik_pt, yatay_boşluk_px) döndürür."""
        n = self.engine.page_count if self.engine.is_open else 0
        if not self.two_page or n <= 1:
            r = self._page_rect(target_pg)
            return (r.width(), r.height(), 0.0)
        sp = self.spread_pages_for(target_pg)
        if len(sp) == 2:
            r0, r1 = self._page_rect(sp[0]), self._page_rect(sp[1])
            return (r0.width() + r1.width(), max(r0.height(), r1.height()), self.SPREAD_GAP)
        r0 = self._page_rect(sp[0] if sp else target_pg)
        return (r0.width() * 2.0, r0.height(), self.SPREAD_GAP)

    def _active_spread_size_px(self) -> tuple[float, float]:
        """Tek satır / slayt modunda aktif görünümün (1 veya 2 sayfa) toplam piksel boyutunu döndürür."""
        s = self.scale
        if self.focus_rect is not None:
            return (self.focus_rect.width() * s, self.focus_rect.height() * s)
        sp = self.spread_pages_for(self.page)
        if len(sp) == 2:
            r0, r1 = self._page_rect(sp[0]), self._page_rect(sp[1])
            return ((r0.width() + r1.width()) * s + self.SPREAD_GAP, max(r0.height(), r1.height()) * s)
        r0 = self._page_rect(sp[0] if sp else self.page)
        return (r0.width() * s, r0.height() * s)

    def _rebuild_layout(self) -> None:
        """Tüm sayfaların/satırların PDF boyutlarından (render etmeden) yerleşim ve yüksekliği hesaplar."""
        self.y_offsets = []
        self._page_w_px = []
        self._page_h_px = []
        self._rows = []
        self._page_to_row = []
        self._row_y_offsets = []
        self._row_w_px = []
        self._row_h_px = []
        self.total_doc_height = 0.0
        self._max_pw = 0.0
        if not self.engine.is_open:
            self._layout_sig = None
            return
        rects = self.engine.page_rects
        n = len(rects)
        s = self.scale
        self._page_w_px = [sz.width() * s for sz in rects]
        self._page_h_px = [sz.height() * s for sz in rects]
        self._rows = self._build_spread_rows()
        self._page_to_row = [0] * n
        self.y_offsets = [0.0] * n
        cur_y = 0.0
        max_rw = 0.0
        num_rows = len(self._rows)
        for r_idx, sp in enumerate(self._rows):
            if len(sp) == 2:
                p_l, p_r = sp[0], sp[1]
                rw = self._page_w_px[p_l] + self.SPREAD_GAP + self._page_w_px[p_r]
                rh = max(self._page_h_px[p_l], self._page_h_px[p_r])
            else:
                p0 = sp[0]
                rw = self._page_w_px[p0]
                rh = self._page_h_px[p0]
            self._row_y_offsets.append(cur_y)
            self._row_w_px.append(rw)
            self._row_h_px.append(rh)
            if rw > max_rw:
                max_rw = rw
            for pg in sp:
                self._page_to_row[pg] = r_idx
                self.y_offsets[pg] = cur_y + (rh - self._page_h_px[pg]) * 0.5
            cur_y += rh + (PAGE_GAP if r_idx < num_rows - 1 else 0.0)
        self._max_pw = max_rw
        self.total_doc_height = cur_y
        self._layout_sig = (n, round(s, 6), self.two_page, self.cover_page, getattr(self.engine, "rects_version", 0))

    def _ensure_layout(self) -> None:
        if not self.engine.is_open:
            return
        sig = (
            self.engine.page_count,
            round(self.scale, 6),
            self.two_page,
            self.cover_page,
            getattr(self.engine, "rects_version", 0),
        )
        if len(self.y_offsets) != self.engine.page_count or self._layout_sig != sig:
            self._rebuild_layout()

    def _max_scroll_y(self) -> float:
        self._ensure_layout()
        return max(0.0, self.total_doc_height - float(max(1, self.height())))

    def _page_wrect(self, page_idx: int) -> QRectF:
        """İstenen sayfanın tuval (ekran) üzerindeki dikdörtgeni."""
        if not self.engine.is_open or self.engine.page_count <= 0:
            return QRectF()
        if self.focus_rect is not None:
            c = self.focus_rect
            return QRectF(c.left() * self.scale + self.off_x, c.top() * self.scale + self.off_y,
                          c.width() * self.scale, c.height() * self.scale)
        n = self.engine.page_count
        idx = max(0, min(n - 1, int(page_idx)))
        s = self.scale
        if not self.is_continuous:
            active_sp = self.spread_pages_for(self.page)
            sp = active_sp if idx in active_sp else self.spread_pages_for(idx)
            if len(sp) == 2:
                p_l, p_r = sp[0], sp[1]
                r_l, r_r = self._page_rect(p_l), self._page_rect(p_r)
                w_l, h_l = r_l.width() * s, r_l.height() * s
                w_r, h_r = r_r.width() * s, r_r.height() * s
                row_h = max(h_l, h_r)
                if idx == p_l:
                    return QRectF(self.off_x, self.off_y + (row_h - h_l) * 0.5, w_l, h_l)
                return QRectF(self.off_x + w_l + self.SPREAD_GAP, self.off_y + (row_h - h_r) * 0.5, w_r, h_r)
            r0 = self._page_rect(idx)
            return QRectF(self.off_x, self.off_y, r0.width() * s, r0.height() * s)

        self._ensure_layout()
        if not self._rows:
            return QRectF()
        r_idx = self._page_to_row[idx]
        sp = self._rows[r_idx]
        rw = self._row_w_px[r_idx]
        pw = self._page_w_px[idx]
        ph = self._page_h_px[idx]
        vw = float(max(1, self.width()))
        vh = float(max(1, self.height()))
        if rw <= vw and (self._max_pw <= vw or self.fit_mode != "custom"):
            row_left = (vw - rw) * 0.5
        elif self._max_pw <= vw:
            row_left = (vw - rw) * 0.5
        else:
            row_left = self.off_x + (self._max_pw - rw) * 0.5
        if len(sp) == 2 and idx == sp[1]:
            left = row_left + self._page_w_px[sp[0]] + self.SPREAD_GAP
        else:
            left = row_left
        if self.total_doc_height <= vh:
            top = (vh - self.total_doc_height) * 0.5 + self.y_offsets[idx]
        else:
            top = self.y_offsets[idx] - self.scroll_y
        return QRectF(left, top, pw, ph)

    @property
    def visible_pages(self) -> list[int]:
        """Görünür dikdörtgene (viewport) giren tüm sayfa indeksleri."""
        if not self.engine.is_open:
            return []
        if self.focus_rect is not None:
            return [self.page]
        if not self.is_continuous:
            sp = self.spread_pages_for(self.page)
            return list(sp) if sp else [self.page]
        self._ensure_layout()
        num_rows = len(self._rows)
        if num_rows == 0:
            return []
        vh = float(max(1, self.height()))
        if self.total_doc_height <= vh:
            return list(range(self.engine.page_count))
        v_top = self.scroll_y
        v_bot = self.scroll_y + vh
        start_r = max(0, bisect_right(self._row_y_offsets, v_top) - 1)
        vis: list[int] = []
        for r_idx in range(start_r, num_rows):
            y0 = self._row_y_offsets[r_idx]
            if y0 >= v_bot:
                break
            if y0 + self._row_h_px[r_idx] > v_top:
                vis.extend(self._rows[r_idx])
        if vis:
            return vis
        sp = self.spread_pages_for(self.page)
        return list(sp) if sp else [self.page]

    def _row_at_doc_y(self, doc_y: float) -> int:
        self._ensure_layout()
        num_rows = len(self._row_y_offsets)
        if num_rows <= 1:
            return 0
        r_idx = bisect_right(self._row_y_offsets, doc_y) - 1
        if r_idx < 0:
            return 0
        if r_idx >= num_rows - 1:
            return num_rows - 1
        bot = self._row_y_offsets[r_idx] + self._row_h_px[r_idx]
        if doc_y <= bot:
            return r_idx
        return r_idx if (doc_y - bot) <= PAGE_GAP * 0.5 else r_idx + 1

    def _page_at_doc_y(self, doc_y: float) -> int:
        self._ensure_layout()
        if not self._rows:
            return 0
        r_idx = self._row_at_doc_y(doc_y)
        return self._rows[r_idx][0]

    def screen_to_page(self, pos) -> tuple[int, QPointF]:
        """Ekran noktasını (page_idx, pdf_point) çiftine dönüştürür (tek ve 2 sayfa yan yana uyumlu)."""
        p = QPointF(pos)
        if not self.engine.is_open:
            return (0, QPointF(0.0, 0.0))
        if self.focus_rect is not None:
            return (self.page, QPointF((p.x() - self.off_x) / self.scale, (p.y() - self.off_y) / self.scale))
        if not self.is_continuous:
            sp = self.spread_pages_for(self.page)
        else:
            self._ensure_layout()
            vh = float(max(1, self.height()))
            doc_origin_y = (vh - self.total_doc_height) * 0.5 if self.total_doc_height <= vh else -self.scroll_y
            doc_y = p.y() - doc_origin_y
            r_idx = self._row_at_doc_y(doc_y)
            sp = self._rows[r_idx] if self._rows else (self.page,)
        if len(sp) == 2:
            r_l = self._page_wrect(sp[0])
            r_r = self._page_wrect(sp[1])
            mid_x = (r_l.right() + r_r.left()) * 0.5
            pg = sp[0] if p.x() < mid_x else sp[1]
        else:
            pg = sp[0] if sp else self.page
        r = self._page_wrect(pg)
        return (pg, QPointF((p.x() - r.left()) / self.scale, (p.y() - r.top()) / self.scale))

    def page_to_screen(self, page_idx: int, x: float, y: float) -> QPointF:
        """Belirli bir sayfadaki PDF (pt) noktasını ekran koordinatına dönüştürür."""
        if self.focus_rect is not None:
            return QPointF(x * self.scale + self.off_x, y * self.scale + self.off_y)
        r = self._page_wrect(page_idx)
        return QPointF(r.left() + x * self.scale, r.top() + y * self.scale)

    def _w(self, x: float, y: float, page: Optional[int] = None) -> QPointF:
        return self.page_to_screen(self.page if page is None else page, x, y)

    def _to_page(self, p: QPointF, page: Optional[int] = None) -> tuple[float, float]:
        if self.focus_rect is not None:
            return (p.x() - self.off_x) / self.scale, (p.y() - self.off_y) / self.scale
        if page is None:
            _, pt = self.screen_to_page(p)
            return pt.x(), pt.y()
        r = self._page_wrect(page)
        return (p.x() - r.left()) / self.scale, (p.y() - r.top()) / self.scale

    def _content_wrect(self) -> QRectF:
        return self._page_wrect(self.page)

    def _fit_page_scale(self) -> float:
        sum_w, max_h, gap_px = self._fit_target_metrics_pt(self.page)
        avail_w = max(20.0, float(max(1, self.width())) - gap_px)
        vh = float(max(1, self.height()))
        return max(0.01, min(avail_w / max(1.0, sum_w), vh / max(1.0, max_h)))

    def _clamp(self) -> None:
        vw, vh = float(max(1, self.width())), float(max(1, self.height()))
        if self.is_continuous:
            self._ensure_layout()
            if self._max_pw <= vw:
                self.off_x = (vw - self._max_pw) * 0.5
            else:
                self.off_x = min(0.0, max(vw - self._max_pw, self.off_x))
            self.scroll_y = max(0.0, min(self._max_scroll_y(), self.scroll_y))
            self.off_y = -self.scroll_y
            return
        if self.focus_rect is not None:
            c = self.focus_rect
            s = self.scale
            cw, ch = c.width() * s, c.height() * s
            left = (vw - cw) * 0.5
            top = (vh - ch) * 0.5
            self.off_x = left - c.left() * s
            self.off_y = top - c.top() * s
            return
        cw, ch = self._active_spread_size_px()
        if cw <= vw:
            self.off_x = (vw - cw) * 0.5
        else:
            self.off_x = min(0.0, max(vw - cw, self.off_x))
        if ch <= vh:
            self.off_y = (vh - ch) * 0.5
        else:
            self.off_y = min(0.0, max(vh - ch, self.off_y))

    def _update_active_from_scroll(self) -> None:
        """Ekran merkez çizgisini (viewport_center_y) kaplayan satır/sayfayı aktif sayfa yapar."""
        if not self.engine.is_open or not self.is_continuous:
            return
        self._ensure_layout()
        if not self._rows:
            return
        vh = float(max(1, self.height()))
        if self.total_doc_height <= vh:
            center_doc_y = self.total_doc_height * 0.5
        else:
            center_doc_y = self.scroll_y + vh * 0.5
        r_idx = self._row_at_doc_y(center_doc_y)
        sp = self._rows[r_idx]
        if self.page in sp:
            return
        self.page = sp[0]
        self.pageChanged.emit(self.page)

    def _flush_scroll_frame(self) -> None:
        self._scroll_frame_pending = False
        self._last_scroll_frame_t = time.perf_counter()
        if not self.engine.is_open:
            return
        if self.is_continuous:
            self._update_active_from_scroll()
            self.engine.set_viewport_pages(self.visible_pages, self.page)
        self.update()

    def _request_scroll_frame(self) -> None:
        """125-500 Hz kaydırma/sürükleme olaylarını tek 16 ms (60 FPS) boyama penceresinde birleştirir."""
        now = time.perf_counter()
        elapsed = now - self._last_scroll_frame_t
        if elapsed >= self.SCROLL_FRAME_S and not self._scroll_frame_timer.isActive():
            self._flush_scroll_frame()
            return
        self._scroll_frame_pending = True
        if not self._scroll_frame_timer.isActive():
            rem_ms = max(1, int(round((self.SCROLL_FRAME_S - max(0.0, elapsed)) * 1000.0)))
            self._scroll_frame_timer.start(rem_ms)

    def set_scroll_y(self, y: float) -> None:
        """Kesintisiz dikey modda dikey kaydırma konumunu ayarlar ve görünür sayfaları 60 FPS ile günceller."""
        if not self.engine.is_open:
            return
        if self._inertia_timer.isActive():
            self._inertia_timer.stop()
            self._vel_y = 0.0
            self._vel_samples.clear()
        if not self.is_continuous:
            self.off_y = -float(y)
            self._clamp()
            self._request_scroll_frame()
            return
        self._ensure_layout()
        self.scroll_y = max(0.0, min(self._max_scroll_y(), float(y)))
        self.off_y = -self.scroll_y
        self._detail = None
        self._update_active_from_scroll()
        self._reset_prerender_timer(start=False)
        self._settle.start()
        self._request_scroll_frame()

    def _dirty(self, r: QRectF, m: float = 4.0) -> None:
        """Dirty-rect: yalnızca değişen kareyi yeniler; PDF görseli yeniden render edilmez."""
        self.update(r.adjusted(-m, -m, m, m).toAlignedRect())

    # ------------------------------------------------------------ sayfa / görünüm / sığdırma
    def _stop_inertia(self) -> None:
        if self._inertia_timer.isActive():
            self._inertia_timer.stop()
        if self._scroll_frame_timer.isActive():
            self._scroll_frame_timer.stop()
        if self._scroll_frame_pending:
            self._flush_scroll_frame()
        self._vel_y = 0.0
        self._vel_samples.clear()

    def set_view_mode(self, mode: str) -> None:
        """'continuous' (Kesintisiz Dikey) veya 'single' (Tek Sayfa Slayt) görünümüne geçer."""
        if mode not in ("continuous", "single") or mode == self.view_mode:
            return
        self._stop_inertia()
        if self.focus_rect is not None:
            self.exit_focus()
        cur_page = self.page
        self.view_mode = mode
        self._detail = None
        if self.engine.is_open:
            self._apply_fit(align_page=cur_page)
            self._request_visible_async(bump=True)
        else:
            self.update()
        self.viewModeChanged.emit(mode)

    def set_two_page(self, on: bool) -> None:
        """Tek Sayfa (False) veya 2 Sayfa Yan Yana (True) görünümüne geçer."""
        flag = bool(on)
        if flag == self.two_page:
            return
        self._stop_inertia()
        if self.focus_rect is not None:
            self.exit_focus()
        cur_page = self.page
        self.two_page = flag
        self.y_offsets = []
        self._layout_sig = None
        self._detail = None
        fit_reset = False
        if self.engine.is_open:
            if self.fit_mode == "custom":
                self.fit_mode = "page"
                fit_reset = True
            self._apply_fit(align_page=cur_page)
            self._request_visible_async(bump=True)
        else:
            self.update()
        if fit_reset:
            self.fitChanged.emit(self.fit_mode)
        self.twoPageChanged.emit(flag)

    def toggle_two_page(self) -> bool:
        self.set_two_page(not self.two_page)
        return self.two_page

    def set_cover_page(self, on: bool) -> None:
        """2 Sayfa Yan Yana modunda 1. sayfayı tek kapak (1 | 2-3) veya doğrudan ikili (1-2 | 3-4) eşler."""
        flag = bool(on)
        if flag == self.cover_page:
            return
        self._stop_inertia()
        if self.focus_rect is not None:
            self.exit_focus()
        cur_page = self.page
        self.cover_page = flag
        self.y_offsets = []
        self._layout_sig = None
        self._detail = None
        if self.engine.is_open:
            if self.fit_mode != "custom":
                self._apply_fit(align_page=cur_page)
            else:
                self._rebuild_layout()
                self._clamp()
            self._request_visible_async(bump=True)
        else:
            self.update()
        self.coverPageChanged.emit(flag)

    def toggle_cover_page(self) -> bool:
        self.set_cover_page(not self.cover_page)
        return self.cover_page

    def reload(self, page: int = 0, sync: bool = True) -> None:
        self._stop_inertia()
        self._reset_prerender_timer(start=False)
        self._display_cache.clear()
        self._focus_pix = None
        self.focus_rect = None
        self._detail = None
        self._g = None
        self._stroke = None
        self.y_offsets = []
        self._layout_sig = None
        if not self.engine.is_open:
            self.update()
            return
        self.page = max(0, min(self.engine.page_count - 1, page))
        self._apply_fit(align_page=self.page)
        if sync:
            self._refresh()
        else:
            self._request_visible_async(bump=True)
        self.pageChanged.emit(self.page)

    def invalidate(self) -> None:
        self._detail = None
        self._display_cache.clear()
        self.engine.invalidate_cache()
        self._rebuild_layout()
        self._request_visible_async(bump=True)

    def _on_page_rects_refined(self) -> None:
        if not self.engine.is_open:
            return
        self._rebuild_layout()
        self._clamp()
        self.update()

    def go_to(self, i: int, bottom: bool = False) -> None:
        if not self.engine.is_open:
            return
        self._stop_inertia()
        i = max(0, min(self.engine.page_count - 1, i))
        if self.focus_rect is not None:
            self.exit_focus()
        changed = (i != self.page)
        old_sp = self.spread_pages_for(self.page)
        self.page = i
        self._detail = None
        if self.is_continuous:
            self._ensure_layout()
            r_idx = self._page_to_row[i] if i < len(self._page_to_row) else 0
            row_y = self._row_y_offsets[r_idx] if r_idx < len(self._row_y_offsets) else 0.0
            row_h = self._row_h_px[r_idx] if r_idx < len(self._row_h_px) else 0.0
            target_y = max(0.0, row_y + row_h - self.height()) if bottom else row_y
            self.scroll_y = max(0.0, min(self._max_scroll_y(), target_y))
            self.off_y = -self.scroll_y
            self._clamp()
        else:
            if not changed:
                return
            new_sp = self.spread_pages_for(i)
            if new_sp != old_sp or bottom:
                self._apply_fit(bottom=bottom)
        self._request_visible_async(bump=True)
        if changed:
            self.pageChanged.emit(i)

    def next_page(self) -> None:
        if not self.engine.is_open:
            return
        if self.two_page and self.focus_rect is None:
            sp = self.spread_pages_for(self.page)
            nxt = (sp[-1] + 1) if sp else (self.page + 1)
            if nxt < self.engine.page_count:
                self.go_to(nxt)
            return
        self.go_to(self.page + 1)

    def prev_page(self, bottom: bool = False) -> None:
        if not self.engine.is_open:
            return
        if self.two_page and self.focus_rect is None:
            sp = self.spread_pages_for(self.page)
            first = sp[0] if sp else self.page
            if first > 0:
                prev_sp = self.spread_pages_for(first - 1)
                self.go_to(prev_sp[0], bottom=bottom)
            return
        self.go_to(self.page - 1, bottom=bottom)

    def _apply_fit(
        self,
        bottom: bool = False,
        align_page: Optional[int] = None,
        preserve_scroll: bool = False,
    ) -> None:
        if not self.engine.is_open:
            return
        target_pg = self.page if align_page is None else max(0, min(self.engine.page_count - 1, align_page))
        rel_y = 0.0
        if preserve_scroll:
            if self.is_continuous and target_pg < len(self.y_offsets) and self._page_h_px[target_pg] > 1.0:
                rel_y = (self.scroll_y - self.y_offsets[target_pg]) / self._page_h_px[target_pg]
            elif not self.is_continuous:
                _, old_ch = self._active_spread_size_px()
                if old_ch > 1.0 and self.off_y < 0.0:
                    rel_y = -self.off_y / old_ch

        sum_w, max_h, gap_px = self._fit_target_metrics_pt(target_pg)
        vw, vh = float(max(1, self.width())), float(max(1, self.height()))
        avail_w = max(20.0, vw - gap_px)
        if self.fit_mode == "page":
            self.scale = min(avail_w / max(1.0, sum_w), vh / max(1.0, max_h))
            while sum_w * self.scale + gap_px > vw or max_h * self.scale > vh:
                self.scale = math.nextafter(self.scale, 0.0)
        elif self.fit_mode == "width":
            self.scale = avail_w / max(1.0, sum_w)
            while sum_w * self.scale + gap_px > vw:
                self.scale = math.nextafter(self.scale, 0.0)
        self.scale = max(0.02, self.scale)
        self._rebuild_layout()
        self.off_x = 0.0
        if self.is_continuous:
            r_idx = self._page_to_row[target_pg] if target_pg < len(self._page_to_row) else 0
            row_y = self._row_y_offsets[r_idx] if r_idx < len(self._row_y_offsets) else 0.0
            row_h = self._row_h_px[r_idx] if r_idx < len(self._row_h_px) else 0.0
            y0 = self.y_offsets[target_pg] if target_pg < len(self.y_offsets) else row_y
            if preserve_scroll and target_pg < len(self._page_h_px):
                y0 = y0 + rel_y * self._page_h_px[target_pg]
            elif bottom:
                y0 = max(0.0, row_y + row_h - vh)
            else:
                y0 = row_y
            self.scroll_y = y0
            self._clamp()
        else:
            _, new_ch = self._active_spread_size_px()
            if preserve_scroll and new_ch > vh:
                self.off_y = -rel_y * new_ch
            else:
                self.off_y = -1e9 if bottom else 0.0
            self._clamp()

    def toggle_fit(self) -> None:
        if not self.engine.is_open or self.focus_rect is not None:
            return
        self._stop_inertia()
        self.fit_mode = "width" if self.fit_mode == "page" else "page"
        self._apply_fit(align_page=self.page)
        self._detail = None
        self._request_visible_async(bump=True)
        self.fitChanged.emit(self.fit_mode)

    # ------------------------------------------------------------ render (asenkron & anında ölçekleme)
    def _schedule_instant_refresh(self) -> None:
        """Mevcut QPixmap'i <2 ms içinde hedef boyuta çiz; 80 ms sonra arka plan işçisinden keskin render iste."""
        if not self.engine.is_open:
            return
        self._detail = None
        self._reset_prerender_timer(start=False)
        self.engine.cancel_async_renders()
        if self.is_continuous or self.two_page:
            self.engine.set_viewport_pages(self.visible_pages, self.page)
        else:
            self.engine.set_active_page(self.page)
        self.update()
        self._settle.start(80)

    def schedule_fit_refresh(self, preserve_scroll: bool = False) -> None:
        """Panel aç/kapa veya boyut değişimi sonrası UI thread'i bloklamadan anında sığdırıp 80 ms debounce ile keskinleştir."""
        if not self.engine.is_open:
            return
        if self.fit_mode != "custom" and not self.focus_active:
            self._apply_fit(align_page=self.page, preserve_scroll=preserve_scroll)
        else:
            self._rebuild_layout()
            self._clamp()
        self._schedule_instant_refresh()

    def _request_visible_async(self, bump: bool = True) -> None:
        """Görünür sayfaları UI thread'i bloklamadan önbellekten çizer; eksikleri arka plan işçisine gönderir."""
        if not self.engine.is_open:
            return
        self._settle.stop()
        dpr = self._dpr()
        if self.focus_rect is not None:
            self.engine.set_active_page(self.page)
            self._focus_pix = self.engine.render_clip_pixmap(self.page, self.focus_rect, self.scale, dpr)
            self.update()
            return
        if self.is_continuous or self.two_page:
            vis = self.visible_pages
            self.engine.set_viewport_pages(vis, self.page)
        else:
            vis = [self.page]
            self.engine.set_active_page(self.page)

        all_cached = True
        first_bump = bump
        for pg in vis:
            if self.engine.get_cached_pixmap(pg, self.scale, dpr) is None:
                all_cached = False
                self.engine.request_page_async(pg, self.scale, dpr, priority=0, bump_generation=first_bump)
                first_bump = False
        if not self.is_continuous and not self.two_page and self.focus_rect is None:
            new_r = self._page_wrect(self.page)
            old_r = self._last_single_wrect
            self._last_single_wrect = QRectF(new_r)
            if old_r is not None and not old_r.isEmpty() and not new_r.isEmpty():
                dirty_r = old_r.united(new_r).adjusted(-6.0, -6.0, 6.0, 6.0).toAlignedRect()
                self.update(dirty_r)
            else:
                self.update()
        else:
            self._last_single_wrect = None
            self.update()
        self._reset_prerender_timer(start=all_cached)

    def _on_settle_render(self) -> None:
        """80 ms debounce sonrası keskin render isteğini tamamen arka plan işçisine gönderir (UI thread = 0 blokaj)."""
        if not self.engine.is_open:
            return
        dpr = self._dpr()
        if self.focus_rect is not None:
            self.engine.set_active_page(self.page)
            self._focus_pix = self.engine.render_clip_pixmap(self.page, self.focus_rect, self.scale, dpr)
            self.update()
            return
        if self.is_continuous or self.two_page:
            vis = self.visible_pages
            self.engine.set_viewport_pages(vis, self.page)
        else:
            vis = [self.page]
            self.engine.set_active_page(self.page)
        pending = False
        first_bump = True
        for pg in vis:
            if self.engine.get_cached_pixmap(pg, self.scale, dpr) is None:
                pending = True
                self.engine.request_page_async(pg, self.scale, dpr, priority=0, bump_generation=first_bump)
                first_bump = False
        if not pending:
            self._update_detail()
            self.update()
            self._reset_prerender_timer(start=True)

    def _on_engine_page_rendered(self, page_idx: int) -> None:
        if not self.engine.is_open:
            return
        if page_idx in self.visible_pages:
            if not self.is_continuous and not self.two_page and self.focus_rect is None:
                pr = self._page_wrect(page_idx).adjusted(-6.0, -6.0, 6.0, 6.0).toAlignedRect()
                self.update(pr)
            else:
                self.update()
            if page_idx == self.page and not self._settle.isActive():
                self._reset_prerender_timer(start=True)

    def _refresh(self) -> None:
        if not self.engine.is_open:
            return
        if self.focus_rect is not None:
            self.engine.set_active_page(self.page)
            self._focus_pix = self.engine.render_clip_pixmap(self.page, self.focus_rect, self.scale, self._dpr())
        elif self.is_continuous or self.two_page:
            vis = self.visible_pages
            self.engine.set_viewport_pages(vis, self.page)
            for pg in vis:
                self.engine.get_page_pixmap(pg, self.scale, self._dpr())
            self._update_detail()
        else:
            self.engine.set_active_page(self.page)
            self.engine.get_page_pixmap(self.page, self.scale, self._dpr())
            self._update_detail()
        self.update()
        self._reset_prerender_timer(start=True)

    def _reset_prerender_timer(self, start: bool = True) -> None:
        self._prerender_timer.stop()
        self.engine.cancel_prefetch()
        if start and self.engine.is_open and self._g is None and not self._pinching and self.focus_rect is None:
            self._prerender_timer.start()

    def _on_prerender_idle(self) -> None:
        """Sayfada 120 ms hareketsiz kalınca N+1 ve N-1 sayfalarını arka plan işçisinde ön-hazırlar."""
        if not self.engine.is_open or self._g is not None or self._pinching or self.focus_rect is not None:
            return
        n = self.engine.page_count
        if n <= 1:
            return
        dpr = self._dpr()
        candidates: list[int] = []
        low_core = (os.cpu_count() or 4) <= 4
        if self.two_page:
            sp = self.spread_pages_for(self.page)
            nxt_start = (sp[-1] + 1) if sp else (self.page + 1)
            prv_end = (sp[0] - 1) if sp else (self.page - 1)
            if nxt_start < n:
                candidates.extend(self.spread_pages_for(nxt_start))
            if not low_core and prv_end >= 0:
                candidates.extend(self.spread_pages_for(prv_end))
        else:
            if self.page + 1 < n:
                candidates.append(self.page + 1)
            if not low_core and self.page - 1 >= 0:
                candidates.append(self.page - 1)
        for pg in candidates:
            if not self.engine.is_open or self._g is not None or self._pinching:
                return
            self.engine.prerender_page(pg, self.scale, dpr)

    def _update_detail(self) -> None:
        """Yalnızca yüksek özel yakınlaştırmada (MAX_RENDER_DIM aşıldığında) görünen bölgeyi clip ile keskinleştirir."""
        self._detail = None
        if self.focus_rect is not None or self.fit_mode != "custom":
            return
        dpr = self._dpr()
        s = self.scale
        details = []
        for pg in self.visible_pages:
            pix = self.engine.get_fallback_pixmap(pg)
            r = self._page_wrect(pg)
            if pix is None or max(r.width(), r.height()) * dpr <= self.MAX_RENDER_DIM * 1.08:
                continue
            if pix.width() >= 0.92 * r.width() * dpr:
                continue
            vis = QRectF(self.rect()).intersected(r)
            if vis.isEmpty():
                continue
            pr = QRectF((vis.left() - r.left()) / s, (vis.top() - r.top()) / s, vis.width() / s, vis.height() / s)
            dp = self.engine.render_clip_pixmap(pg, pr, s, dpr)
            if dp is not None:
                details.append((pg, pr, dp))
        if details:
            self._detail = details

    # ------------------------------------------------------------ Soru Odakla & Akıllı Bölge
    def clear_pending_selection(self) -> None:
        if self.pending_selection is not None:
            self.pending_selection = None
            self.update()

    def pending_selection_screen_rect(self) -> QRectF:
        if self.pending_selection is None:
            return QRectF()
        pg, pr = self.pending_selection
        tl = self.page_to_screen(pg, pr.left(), pr.top())
        br = self.page_to_screen(pg, pr.right(), pr.bottom())
        return QRectF(tl, br).normalized()

    def enter_focus_pdf(self, focus_pg: int, pdf_rect: QRectF) -> None:
        """Sayfa indeksi ve PDF koordinatındaki dikdörtgene doğrudan odaklanır."""
        self._stop_inertia()
        self.clear_pending_selection()
        r = pdf_rect.normalized().intersected(self._page_rect(focus_pg))
        if r.width() < 10 or r.height() < 10:
            return
        page_changed = (focus_pg != self.page)
        self.page = focus_pg
        s = min(self.width() / r.width(), self.height() / r.height()) * 0.97
        self.focus_rect = r
        self.scale = s
        self._clamp()
        self._detail = None
        self._refresh()
        if page_changed:
            self.pageChanged.emit(self.page)
        self.focusChanged.emit(True)

    def enter_focus(self, wrect: QRectF) -> None:
        self._stop_inertia()
        focus_pg, _ = self.screen_to_page(wrect.center())
        a = self._to_page(wrect.topLeft(), page=focus_pg)
        b = self._to_page(wrect.bottomRight(), page=focus_pg)
        r = QRectF(QPointF(*a), QPointF(*b)).normalized().intersected(self._page_rect(focus_pg))
        self.enter_focus_pdf(focus_pg, r)

    def exit_focus(self) -> None:
        if self.focus_rect is None:
            return
        self.focus_rect = None
        self._focus_pix = None
        if self.fit_mode == "custom":
            self.fit_mode = "page"
        self._apply_fit(align_page=self.page)
        self._refresh()
        self.focusChanged.emit(False)

    # ------------------------------------------------------------ geri al / ileri al / bölge kırpma
    def undo(self) -> bool:
        pg = self.ink.undo()
        if pg is None:
            return False
        if pg != self.page and pg not in self.visible_pages:
            self.go_to(pg)
        self.update()
        self.inkChanged.emit()
        return True

    def redo(self) -> bool:
        pg = self.ink.redo()
        if pg is None:
            return False
        if pg != self.page and pg not in self.visible_pages:
            self.go_to(pg)
        self.update()
        self.inkChanged.emit()
        return True

    def render_region_image(self, page_idx: int, pdf_rect: QRectF, dpi: int = 200):
        """Seçili PDF bölgesini üzerindeki metin yamaları ve çizimlerle birlikte keskin QImage olarak üretir."""
        from PyQt5.QtGui import QImage
        r = pdf_rect.normalized()
        if not self.engine.is_open or r.width() < 2.0 or r.height() < 2.0:
            return QImage()
        scale = max(1.0, float(dpi) / 72.0)
        pix = self.engine.render_clip_pixmap(page_idx, r, scale, 1.0)
        if pix is None or pix.isNull():
            return QImage()
        img = pix.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        ox = -r.left() * scale
        oy = -r.top() * scale
        for ptch in self.ink.patches_on(page_idx):
            x0, y0, x1, y1 = ptch.bounds()
            sr = QRectF(ox + x0 * scale, oy + y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale)
            paint_text_patch(p, ptch, sr, scale, show_hint=False)
        for s in self.ink.strokes(page_idx):
            paint_stroke(p, s, scale, ox, oy)
        p.end()
        return img

    def _get_1to1_display_pixmap(
        self,
        pg: int,
        src_pix: QPixmap,
        phys_w: int,
        phys_h: int,
        dpr: float,
    ) -> Optional[QPixmap]:
        """%125 / %150 DPR'da her karede CPU ölçeklemesini önleyen 1:1 fiziksel piksel (Format_RGB32) ekran önbelleği."""
        if phys_w <= 0 or phys_h <= 0 or src_pix.isNull():
            return None
        ck = int(src_pix.cacheKey())
        if src_pix.width() == phys_w and src_pix.height() == phys_h:
            if abs(src_pix.devicePixelRatio() - dpr) <= 1e-3:
                return src_pix
            cached = self._display_cache.get(pg)
            if cached is not None and cached[0] == ck and cached[1] == phys_w and cached[2] == phys_h:
                return cached[3]
            dp = QPixmap(src_pix)
            dp.setDevicePixelRatio(dpr)
            self._display_cache[pg] = (ck, phys_w, phys_h, dp)
            return dp
        if phys_w * phys_h > 6_000_000:
            return None
        cached = self._display_cache.get(pg)
        if cached is not None and cached[0] == ck and cached[1] == phys_w and cached[2] == phys_h:
            return cached[3]
        dp = src_pix.scaled(phys_w, phys_h, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        dp.setDevicePixelRatio(dpr)
        self._display_cache[pg] = (ck, phys_w, phys_h, dp)
        return dp
    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        er = e.rect()
        ev_rect = QRectF(er)
        if not self.engine.is_open:
            p.fillRect(er, BG)
            p.setPen(QColor("#E2E8F0"))
            f = QFont(self.font())
            f.setPixelSize(26)
            f.setBold(True)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter,
                       "PDF açmak için [Aç] düğmesine dokunun\nveya dosyayı bu pencereye sürükleyin")
            return

        dpr = self._dpr()
        if abs(dpr - self._last_dpr) > 0.01:
            self._last_dpr = dpr
            self._settle.start()
        detail_map = {d[0]: d for d in (self._detail or [])} if isinstance(self._detail, list) else {}

        if self.focus_rect is not None:
            pages_to_draw = [self.page]
        else:
            pages_to_draw = self.visible_pages

        if len(pages_to_draw) == 1:
            single_r = self._page_wrect(pages_to_draw[0])
            ri = single_r.toAlignedRect().adjusted(1, 1, -1, -1).intersected(er)
            if ri.isEmpty():
                p.fillRect(er, BG)
            else:
                if ri.top() > er.top():
                    p.fillRect(er.left(), er.top(), er.width(), ri.top() - er.top(), BG)
                if ri.bottom() < er.bottom():
                    p.fillRect(er.left(), ri.bottom() + 1, er.width(), er.bottom() - ri.bottom(), BG)
                if ri.left() > er.left():
                    p.fillRect(er.left(), ri.top(), ri.left() - er.left(), ri.height(), BG)
                if ri.right() < er.right():
                    p.fillRect(ri.right() + 1, ri.top(), er.right() - ri.right(), ri.height(), BG)
        else:
            p.fillRect(er, BG)

        if len(self._display_cache) > 4:
            keep = set(pages_to_draw)
            for k in list(self._display_cache.keys()):
                if k not in keep:
                    self._display_cache.pop(k, None)

        ev_px0 = int(math.floor(er.left() * dpr))
        ev_py0 = int(math.floor(er.top() * dpr))
        ev_px1 = int(math.ceil((er.left() + er.width()) * dpr))
        ev_py1 = int(math.ceil((er.top() + er.height()) * dpr))
        ev_phys = QRect(ev_px0, ev_py0, max(1, ev_px1 - ev_px0), max(1, ev_py1 - ev_py0))

        drawn_rects: dict[int, QRectF] = {}
        for pg in pages_to_draw:
            r = self._page_wrect(pg)
            if not r.intersects(ev_rect):
                continue
            drawn_rects[pg] = r
            is_exact_hit = False
            if self.focus_rect is not None:
                pix = self._focus_pix
            else:
                pix = self.engine.get_cached_pixmap(pg, self.scale, dpr)
                if pix is not None:
                    is_exact_hit = True
                else:
                    pix = self.engine.get_fallback_pixmap(pg)
                    if not self._settle.isActive():
                        self.engine.request_page_async(pg, self.scale, dpr, priority=0)
            if pix is not None:
                p.setRenderHint(QPainter.SmoothPixmapTransform, False)
                px = int(round(r.left() * dpr))
                py = int(round(r.top() * dpr))
                pw = max(1, int(round(r.width() * dpr)))
                ph = max(1, int(round(r.height() * dpr)))
                disp = (
                    self._get_1to1_display_pixmap(pg, pix, pw, ph, dpr)
                    if (is_exact_hit and self.focus_rect is None)
                    else None
                )
                if disp is not None:
                    vis_p = QRect(px, py, pw, ph).intersected(ev_phys)
                    if not vis_p.isEmpty():
                        sx = vis_p.x() - px
                        sy = vis_p.y() - py
                        p.drawPixmap(
                            QPointF(vis_p.x() / dpr, vis_p.y() / dpr),
                            disp,
                            QRectF(sx, sy, vis_p.width(), vis_p.height()),
                        )
                else:
                    p.drawPixmap(r, pix, QRectF(0, 0, pix.width(), pix.height()))
            else:
                p.fillRect(r, Qt.white)

            det = detail_map.get(pg)
            if det is not None and self.focus_rect is None:
                pr, dpix = det[1], det[2]
                tl = self.page_to_screen(pg, pr.left(), pr.top())
                p.drawPixmap(QRectF(tl.x(), tl.y(), pr.width() * self.scale, pr.height() * self.scale),
                             dpix, QRectF(0, 0, dpix.width(), dpix.height()))

            if self.dark_paper:   # Difference ile göz dostu koyu kağıt (ters renk): yeniden render yok (0 MB ek RAM)
                p.save()
                p.setCompositionMode(QPainter.CompositionMode_Difference)
                p.fillRect(r.intersected(ev_rect), QColor(236, 240, 246))
                p.restore()
            elif self.warm_paper:   # Multiply ile hafif krem katman: PDF yeniden render edilmez (0 MB ek RAM)
                p.save()
                p.setCompositionMode(QPainter.CompositionMode_Multiply)
                p.fillRect(r.intersected(ev_rect), QColor(246, 233, 205, 55))
                p.restore()

            self._paint_page_patches(p, pg, ev_rect, r)
            self._paint_page_ink(p, pg, ev_rect, r)
            if self.focus_rect is None:
                p.setBrush(Qt.NoBrush)
                if self.two_page and pg == self.page and len(self.spread_pages_for(pg)) == 2:
                    p.setPen(QPen(QColor(56, 189, 248, 195), 1.8))
                else:
                    p.setPen(QPen(QColor(15, 23, 42, 150), 1.0))
                p.drawRect(r)

        if self.two_page and self.focus_rect is None and len(drawn_rects) >= 2:
            seen_spreads: set[tuple[int, ...]] = set()
            p.save()
            p.setRenderHint(QPainter.Antialiasing, True)
            for pg in drawn_rects:
                sp = self.spread_pages_for(pg)
                if len(sp) == 2 and sp not in seen_spreads and sp[0] in drawn_rects and sp[1] in drawn_rects:
                    seen_spreads.add(sp)
                    r_l, r_r = drawn_rects[sp[0]], drawn_rects[sp[1]]
                    mid_x = (r_l.right() + r_r.left()) * 0.5
                    top_y = min(r_l.top(), r_r.top()) + 4.0
                    bot_y = max(r_l.bottom(), r_r.bottom()) - 4.0
                    if bot_y > top_y:
                        p.setPen(QPen(QColor(15, 23, 42, 130), 2.0, Qt.SolidLine, Qt.RoundCap))
                        p.drawLine(QPointF(mid_x, top_y), QPointF(mid_x, bot_y))
            p.restore()

        if self._laser_pts:
            paint_laser(p, self._laser_pts, self._laser_alpha)
        if self._g == "erase" and self._erase_pos is not None:
            p.setPen(QPen(QColor("#1E293B"), 2))
            p.setBrush(QColor(255, 255, 255, 60))
            p.drawEllipse(self._erase_pos, self.eraser_px, self.eraser_px)
        if self._g == "rb" and self._rb is not None:
            rb = self._rb.normalized()
            p.setBrush(QColor(37, 99, 235, 40))
            pen = QPen(QColor("#2563EB"), 3, Qt.DashLine)
            p.setPen(pen)
            p.drawRect(rb)
        elif self.pending_selection is not None:
            sr = self.pending_selection_screen_rect()
            if not sr.isEmpty():
                p.setBrush(QColor(56, 189, 248, 36))
                p.setPen(QPen(QColor("#38BDF8"), 2.5, Qt.DashLine))
                p.drawRect(sr)

    def _paint_page_patches(self, p: QPainter, page_idx: int, ev_rect: QRectF, page_rect: QRectF) -> None:
        clip = page_rect.intersected(ev_rect)
        if clip.isEmpty():
            return
        patches = self.ink.patches_on(page_idx)
        if not patches:
            return
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.save()
        p.setClipRect(clip)
        show_hint = (self.tool == "focus")
        for ptch in patches:
            x0, y0, x1, y1 = ptch.bounds()
            tl = self.page_to_screen(page_idx, x0, y0)
            br = self.page_to_screen(page_idx, x1, y1)
            sr = QRectF(tl, br).normalized()
            if not sr.adjusted(-2, -2, 2, 2).intersects(ev_rect):
                continue
            paint_text_patch(p, ptch, sr, self.scale, show_hint=show_hint)
        p.restore()

    def _paint_page_ink(self, p: QPainter, page_idx: int, ev_rect: QRectF, page_rect: QRectF) -> None:
        clip = page_rect.intersected(ev_rect)
        if clip.isEmpty():
            return
        strokes = list(self.ink.strokes(page_idx))
        if self._stroke is not None and self._stroke_page == page_idx:
            strokes.append(self._stroke)
        if not strokes:
            return
        p.setRenderHint(QPainter.Antialiasing, True)
        p.save()
        p.setClipRect(clip)
        origin = self.page_to_screen(page_idx, 0.0, 0.0)
        ox, oy = origin.x(), origin.y()
        s_scale = self.scale
        for s in strokes:
            b = s.bounds()
            tl = QPointF(ox + b[0] * s_scale, oy + b[1] * s_scale)
            br = QPointF(ox + b[2] * s_scale, oy + b[3] * s_scale)
            if not QRectF(tl, br).adjusted(-4, -4, 4, 4).intersects(ev_rect):
                continue
            paint_stroke(p, s, s_scale, ox, oy)
        p.restore()

    def _draw_stroke(self, p: QPainter, s: Stroke) -> None:
        r = self._page_wrect(self.page)
        paint_stroke(p, s, self.scale, r.left(), r.top())

    # ------------------------------------------------------------ giriş: fare
    def _mouse_blocked(self, e) -> bool:
        """Dokunmatik dizi sürerken (ve hemen sonrasında) sistemin ürettiği yapay fare olaylarını yoksay:
        xcb altında tek kaydırmada çift sayfa atlamasını önler."""
        if e.source() == Qt.MouseEventNotSynthesized:
            return False
        return self._touch_live or (time.monotonic() - self._touch_last) < 0.35

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if not self._mouse_blocked(e) and e.button() == Qt.LeftButton:
            self._press(QPointF(e.pos()))

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if not self._mouse_blocked(e) and (e.buttons() & Qt.LeftButton):
            self._move(QPointF(e.pos()))

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if not self._mouse_blocked(e) and e.button() == Qt.LeftButton:
            self._release(QPointF(e.pos()))

    def wheelEvent(self, e) -> None:  # noqa: N802
        if not self.engine.is_open:
            return
        dy = e.angleDelta().y()
        if e.modifiers() & Qt.ControlModifier:
            self._zoom_at(1.15 if dy > 0 else 1 / 1.15, QPointF(e.pos()))
            return
        if self.is_continuous:
            self.set_scroll_y(self.scroll_y - dy)
            return
        _, sh = self._active_spread_size_px()
        if sh <= self.height() + 1 or self.focus_rect is not None:
            if dy < 0:
                self.next_page()
            elif dy > 0:
                self.prev_page()
        else:
            self.off_y += dy
            self._clamp()
            self._reset_prerender_timer(start=False)
            self._settle.start()
            self._request_scroll_frame()

    # ------------------------------------------------------------ giriş: dokunmatik
    def event(self, e) -> bool:  # noqa: N802
        if e.type() in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel):
            self._touch(e)
            e.accept()
            return True
        return super().event(e)

    def _touch(self, e) -> None:
        t = e.type()
        self._touch_live = t in (QEvent.TouchBegin, QEvent.TouchUpdate)
        self._touch_last = time.monotonic()
        pts = e.touchPoints()
        active = [q for q in pts if q.state() != Qt.TouchPointReleased]
        if len(active) >= 2:
            a, b = active[0].pos(), active[1].pos()
            d = max(1.0, math.hypot(a.x() - b.x(), a.y() - b.y()))
            c = (a + b) / 2
            if not self._pinching:
                self._cancel_gesture()
                self._stop_inertia()
                self._reset_prerender_timer(start=False)
                self._pinching = True
                apg, apt = self.screen_to_page(c)
                self._pinch = (d, self.scale, apg, apt.x(), apt.y())
            elif self.focus_rect is None and self.engine.is_open:
                d0, s0, apg, ax, ay = self._pinch
                fs = self._fit_page_scale()
                self.scale = max(fs * 0.5, min(fs * 6.0, s0 * d / d0))
                self._apply_zoom_anchor(c, apg, ax, ay)
                self.fit_mode = "custom"
                self.update()
            return
        if self._pinching:
            if t in (QEvent.TouchEnd, QEvent.TouchCancel) or not active:
                self._pinching = False
                self._settle.start()
                self.fitChanged.emit("custom")
            return
        if not pts:
            return
        pos = pts[0].pos()
        if t == QEvent.TouchBegin:
            self._press(pos)
        elif t == QEvent.TouchUpdate:
            if pts[0].state() != Qt.TouchPointReleased:
                self._move(pos)
        elif t == QEvent.TouchEnd:
            self._release(pos)
        else:
            self._cancel_gesture()

    def _apply_zoom_anchor(self, c: QPointF, anchor_pg: int, ax: float, ay: float) -> None:
        if self.is_continuous:
            self._rebuild_layout()
            self._clamp()
            cur_pt = self.page_to_screen(anchor_pg, ax, ay)
            self.off_x += c.x() - cur_pt.x()
            self.scroll_y += cur_pt.y() - c.y()
            self._clamp()
            self._update_active_from_scroll()
            self.engine.set_viewport_pages(self.visible_pages, self.page)
        else:
            self._clamp()
            cur_pt = self.page_to_screen(anchor_pg, ax, ay)
            self.off_x += c.x() - cur_pt.x()
            self.off_y += c.y() - cur_pt.y()
            self._clamp()
            if self.two_page and self.focus_rect is None:
                self.engine.set_viewport_pages(self.visible_pages, self.page)

    def _zoom_at(self, factor: float, c: QPointF) -> None:
        if self.focus_rect is not None:
            return
        self._stop_inertia()
        apg, apt = self.screen_to_page(c)
        fs = self._fit_page_scale()
        self.scale = max(fs * 0.5, min(fs * 6.0, self.scale * factor))
        self._apply_zoom_anchor(c, apg, apt.x(), apt.y())
        self.fit_mode = "custom"
        self._detail = None
        self._reset_prerender_timer(start=False)
        self.engine.cancel_async_renders()
        self.update()
        self._settle.start(80)
        self.fitChanged.emit("custom")

    def zoom_in(self, factor: float = 1.20) -> None:
        """Görünüm merkezini sabit tutarak yakınlaştırır (tek sayfa ve 2 sayfa yan yana uyumlu)."""
        if not self.engine.is_open or self.focus_rect is not None:
            return
        c = QPointF(max(1.0, float(self.width())) * 0.5, max(1.0, float(self.height())) * 0.5)
        self._zoom_at(max(1.02, float(factor)), c)

    def zoom_out(self, factor: float = 1.20) -> None:
        """Görünüm merkezini sabit tutarak uzaklaştırır (tek sayfa ve 2 sayfa yan yana uyumlu)."""
        if not self.engine.is_open or self.focus_rect is not None:
            return
        c = QPointF(max(1.0, float(self.width())) * 0.5, max(1.0, float(self.height())) * 0.5)
        self._zoom_at(1.0 / max(1.02, float(factor)), c)

    # ------------------------------------------------------------ kinetik (ataletli) kaydırma
    def _record_velocity(self, py: float) -> None:
        now = time.perf_counter()
        self._vel_samples.append((now, py))
        cutoff = now - 0.11
        while len(self._vel_samples) > 2 and self._vel_samples[0][0] < cutoff:
            self._vel_samples.pop(0)

    def _start_inertia_if_needed(self) -> None:
        if len(self._vel_samples) < 2:
            self._settle.start()
            return
        now = time.perf_counter()
        t_last, y_last = self._vel_samples[-1]
        if now - t_last > 0.09:
            self._settle.start()
            return
        t0, y0 = self._vel_samples[0]
        dt = max(1e-3, t_last - t0)
        # Parmağı yukarı çekmek (y_last < y0) scroll_y'yi artırır (aşağı kaydırır)
        vy = -(y_last - y0) / dt
        if abs(vy) < 140.0:
            self._settle.start()
            return
        self._vel_y = max(-4200.0, min(4200.0, vy))
        self._inertia_t = now
        self._inertia_timer.start()

    def _inertia_tick(self) -> None:
        if not self.engine.is_open or not self.is_continuous:
            self._stop_inertia()
            return
        now = time.perf_counter()
        dt = min(0.05, max(0.005, now - self._inertia_t))
        self._inertia_t = now
        max_sy = self._max_scroll_y()
        new_sy = max(0.0, min(max_sy, self.scroll_y + self._vel_y * dt))
        hit_edge = (new_sy <= 0.0 and self._vel_y < 0) or (new_sy >= max_sy and self._vel_y > 0)
        self.scroll_y = new_sy
        self.off_y = -self.scroll_y
        self._vel_y *= INERTIA_FRICTION
        self._update_active_from_scroll()
        self.engine.set_viewport_pages(self.visible_pages, self.page)
        self.update()
        if hit_edge or abs(self._vel_y) < 25.0:
            self._stop_inertia()
            self._settle.start()

    # ------------------------------------------------------------ ortak hareket mantığı
    def _cancel_gesture(self) -> None:
        if self._g == "laser":
            self._laser_end()
        if self._g == "pen":
            self._stroke = None
        elif self._g == "erase":
            for pg, evs in self._erase_by_page.items():
                self.ink.commit_erase(pg, evs)
            self._erase_by_page.clear()
        self._g = None
        self._rb = None
        self._erase_pos = None
        self.update()

    def _press(self, p: QPointF) -> None:
        self._reset_prerender_timer(start=False)
        self._stop_inertia()
        self.touched.emit()
        if not self.engine.is_open:
            self.openRequested.emit()
            return
        t = self.tool
        if t == "pan":
            self._g = "pan"
            self._p0 = p
            self._pan_t0 = time.perf_counter()
            self._pan_max_dist = 0.0
            self._o0 = (self.off_x, self.off_y)
            self._scroll0 = self.scroll_y
            self._over = 0.0
            self._vel_samples.clear()
            self._record_velocity(p.y())
            self._detail = None if self.focus_rect is None else self._detail
        elif t == "pen" and self.pen_cfg["type"] == "laser":
            self._g = "laser"
            self._laser_start(p)
        elif t in ("pen", "hl"):
            self._g = "pen"
            hl = t == "hl"
            pg, pt = self.screen_to_page(p)
            self._stroke_page = pg
            if self.two_page and self.focus_rect is None and pg != self.page and pg in self.visible_pages:
                self.page = pg
                self.pageChanged.emit(pg)
            cfg = self.hl_cfg if hl else self.pen_cfg
            self._stroke = Stroke("hl" if hl else "pen", cfg["color"], float(cfg["width"]), [(pt.x(), pt.y())],
                                  HL_ALPHA if hl else 1.0, cfg["type"], [], [time.perf_counter()])
            self._trail = [p]
            self._dirty(QRectF(p, p), self._stroke.max_width() * self.scale / 2 + 8)
        elif t == "eraser":
            self._g = "erase"
            self._erase_by_page = {}
            self._erase(p)
        elif t == "focus":
            self._g = "rb"
            self._rb = QRectF(p, p)

    def _move(self, p: QPointF) -> None:
        if self._prerender_timer.isActive():
            self._prerender_timer.stop()
        g = self._g
        if g == "pan":
            dist = math.hypot(p.x() - self._p0.x(), p.y() - self._p0.y())
            if dist > self._pan_max_dist:
                self._pan_max_dist = dist
            if self.focus_rect is not None:
                return
            if self.is_continuous:
                self.off_x = self._o0[0] + p.x() - self._p0.x()
                self.scroll_y = self._scroll0 - (p.y() - self._p0.y())
                self._clamp()
                self._record_velocity(p.y())
                self._update_active_from_scroll()
                self._request_scroll_frame()
                return
            rx = self._o0[0] + p.x() - self._p0.x()
            ry = self._o0[1] + p.y() - self._p0.y()
            self.off_x, self.off_y = rx, ry
            self._clamp()
            _, sh = self._active_spread_size_px()
            self._over = ry - self.off_y if sh > self.height() + 1 else 0.0
            self._request_scroll_frame()
        elif g == "laser":
            self._laser_move(p)
        elif g == "pen" and self._stroke is not None and self._stroke.pen_type in SHAPE_TYPES:
            self._shape_move(p)
        elif g == "pen" and self._stroke is not None:
            last = self._trail[-1]
            if math.hypot(p.x() - last.x(), p.y() - last.y()) < 1.2:
                return
            x, y = self._to_page(p, page=self._stroke_page)
            self._stroke.add(x, y, time.perf_counter())   # nokta hızı için zaman damgası
            self._trail.append(p)
            self._trail = self._trail[-4:]
            xs = [q.x() for q in self._trail]
            ys = [q.y() for q in self._trail]
            margin = self._stroke.max_width() * self.scale / 2 + 8
            if self._stroke.pen_type == "brush" and len(self._stroke.pts) < 30:
                b = self._stroke.bounds()
                tl = self.page_to_screen(self._stroke_page, b[0], b[1])
                br = self.page_to_screen(self._stroke_page, b[2], b[3])
                self._dirty(QRectF(tl, br).normalized(), margin)
            else:
                self._dirty(QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)), margin)
        elif g == "erase":
            self._erase(p)
        elif g == "rb" and self._rb is not None:
            old = self._rb.normalized()
            self._rb.setBottomRight(p)
            self._dirty(old.united(self._rb.normalized()), 6)

    def _erase(self, p: QPointF) -> None:
        old = self._erase_pos
        self._erase_pos = p
        pg, pt = self.screen_to_page(p)
        ev = self.ink.erase_at(pg, pt.x(), pt.y(), self.eraser_px / self.scale)
        if ev:
            self._erase_by_page.setdefault(pg, []).extend(ev)
            self.update()
        else:
            r = QRectF(p, p)
            if old is not None:
                r = r.united(QRectF(old, old))
            self._dirty(r, self.eraser_px + 6)

    def _release(self, p: QPointF) -> None:
        g, self._g = self._g, None
        if self._scroll_frame_timer.isActive():
            self._scroll_frame_timer.stop()
        if self._scroll_frame_pending:
            self._flush_scroll_frame()
        self._reset_prerender_timer(start=True)
        if g == "laser":
            self._laser_end()
            return
        if g == "pen" and self._stroke is not None:
            s, self._stroke = self._stroke, None
            target_pg = self._stroke_page
            if s.pen_type in SHAPE_TYPES and math.hypot(s.pts[-1][0] - s.pts[0][0],
                                                       s.pts[-1][1] - s.pts[0][1]) < 3.0 / self.scale:
                self.update()      # dokunuş çok kısa: şekil oluşturma
                return
            s.finalize()      # orta-nokta yumuşatması + hız duyarlı kalınlıklar
            self.ink.add(target_pg, s)
            self.inkChanged.emit()
            self.update()
        elif g == "erase":
            self._erase_pos = None
            if self._erase_by_page:
                for pg, evs in self._erase_by_page.items():
                    self.ink.commit_erase(pg, evs)
                self.inkChanged.emit()
            self._erase_by_page.clear()
            self.update()
        elif g == "rb" and self._rb is not None:
            rb, self._rb = self._rb.normalized(), None
            self.update()
            if rb.width() < 12 and rb.height() < 12:
                pg_tap, pt_tap = self.screen_to_page(p)
                hit_patch = self.ink.patch_at(pg_tap, pt_tap, margin=4.0 / max(0.1, self.scale))
                if hit_patch is not None:
                    self.clear_pending_selection()
                    self.patchTapped.emit(pg_tap, hit_patch)
                return
            if rb.width() >= 14 and rb.height() >= 10:
                sel_pg, _ = self.screen_to_page(rb.center())
                a = self._to_page(rb.topLeft(), page=sel_pg)
                b = self._to_page(rb.bottomRight(), page=sel_pg)
                pr = QRectF(QPointF(*a), QPointF(*b)).normalized().intersected(self._page_rect(sel_pg))
                if pr.width() >= 8.0 and pr.height() >= 8.0:
                    tl_s = self.page_to_screen(sel_pg, pr.left(), pr.top())
                    br_s = self.page_to_screen(sel_pg, pr.right(), pr.bottom())
                    sr = QRectF(tl_s, br_s).normalized()
                    self.pending_selection = (sel_pg, pr)
                    self.update()
                    self.regionSelected.emit(sel_pg, pr, sr)
        elif g == "pan":
            end_dist = math.hypot(p.x() - self._p0.x(), p.y() - self._p0.y())
            max_dist = max(self._pan_max_dist, end_dist)
            elapsed = time.perf_counter() - self._pan_t0
            if max_dist < 12.0 and elapsed < 0.45:
                if (
                    self.edge_tap_nav
                    and self.tool == "pan"
                    and self.focus_rect is None
                    and self.pending_selection is None
                    and self.width() > 0
                ):
                    edge_w = min(self.width() * 0.20, max(80.0, self.width() * 0.08))
                    if p.x() <= edge_w:
                        self.prev_page()
                        return
                    if p.x() >= self.width() - edge_w:
                        self.next_page()
                        return
                if max_dist < 10.0:
                    pg_tap, pt_tap = self.screen_to_page(p)
                    if self._page_rect(pg_tap).adjusted(-4.0, -4.0, 4.0, 4.0).contains(pt_tap):
                        if self.two_page and self.focus_rect is None and pg_tap != self.page and pg_tap in self.visible_pages:
                            self.page = pg_tap
                            self.pageChanged.emit(pg_tap)
                            self.update()
                        self.tapAtPagePoint.emit(pg_tap, pt_tap)
                if self.focus_rect is None:
                    self._settle.start()
                return
            if self.focus_rect is not None:
                return
            if self.is_continuous:
                self._record_velocity(p.y())
                self._start_inertia_if_needed()
                return
            dx, dy = p.x() - self._p0.x(), p.y() - self._p0.y()
            cw, _ = self._active_spread_size_px()
            if self._over > 110:
                self.prev_page(bottom=True)
            elif self._over < -110:
                self.next_page()
            elif cw <= self.width() + 1 and abs(dx) > max(90.0, self.width() * 0.07) and abs(dx) > 1.6 * abs(dy):
                if dx < 0:
                    self.next_page()
                else:
                    self.prev_page()
            else:
                self._settle.start()

    # ------------------------------------------------------------ düz şekiller (canlı önizleme)
    def _shape_move(self, p: QPointF) -> None:
        s = self._stroke
        pg = self._stroke_page
        b0 = s.bounds()
        x, y = self._to_page(p, page=pg)
        s.set_end(x, y)
        b1 = s.bounds()
        a = self.page_to_screen(pg, min(b0[0], b1[0]), min(b0[1], b1[1]))
        b = self.page_to_screen(pg, max(b0[2], b1[2]), max(b0[3], b1[3]))
        self._dirty(QRectF(a, b).normalized(), s.max_width() * self.scale / 2 + 8)

    # ------------------------------------------------------------ lazer işaretçi (InkStore'a GİRMEZ)
    def _laser_rect(self) -> QRectF:
        xs = [q.x() for q in self._laser_pts]
        ys = [q.y() for q in self._laser_pts]
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def _laser_start(self, p: QPointF) -> None:
        self._laser_timer.stop()
        if self._laser_pts:
            self._dirty(self._laser_rect(), 24)
        self._laser_pts = [p]
        self._laser_alpha = 1.0
        self._laser_fading = False
        self._dirty(QRectF(p, p), 24)

    def _laser_move(self, p: QPointF) -> None:
        if not self._laser_pts:
            return
        old = self._laser_pts[-1]
        self._laser_pts.append(p)
        del self._laser_pts[:-240]
        self._dirty(QRectF(old, p).normalized(), 24)

    def _laser_end(self) -> None:
        """Parmak kalktı: hold_ms bekle (zamanlayıcı bu sürede tek atış), sonra fade_ms içinde sol."""
        if not self._laser_pts:
            return
        self._laser_fading = False
        self._laser_timer.start(self.laser_hold_ms)

    def _laser_tick(self) -> None:
        if not self._laser_fading:
            self._laser_fading = True
            self._laser_t0 = time.perf_counter()
            self._laser_timer.setInterval(30)
        el = (time.perf_counter() - self._laser_t0) * 1000.0
        if el >= self.laser_fade_ms or not self._laser_pts:
            self.laser_clear()
            return
        self._laser_alpha = 1.0 - el / self.laser_fade_ms
        self._dirty(self._laser_rect(), 24)

    def laser_clear(self) -> None:
        """İz bitti: QTimer tamamen durur (boşta %0 CPU)."""
        self._laser_timer.stop()
        if self._laser_pts:
            self._dirty(self._laser_rect(), 24)
        self._laser_pts = []
        self._laser_alpha = 1.0
        self._laser_fading = False

    def set_fit_mode(self, mode: str) -> None:
        if mode not in ("page", "width") or not self.engine.is_open or self.focus_rect is not None:
            return
        self._stop_inertia()
        self.fit_mode = mode
        self._apply_fit(align_page=self.page)
        self._detail = None
        self._request_visible_async(bump=True)
        self.fitChanged.emit(mode)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._refresh_dpr()
        if not self.engine.is_open:
            return
        cur_pg = self.page
        if self.focus_rect is not None:
            r = self.focus_rect
            self.scale = min(self.width() / r.width(), self.height() / r.height()) * 0.97
            self._clamp()
        elif self.fit_mode != "custom":
            self._apply_fit(align_page=cur_pg, preserve_scroll=True)
        else:
            rel_y = 0.0
            if self.is_continuous and cur_pg < len(self.y_offsets) and self._page_h_px[cur_pg] > 1.0:
                rel_y = (self.scroll_y - self.y_offsets[cur_pg]) / self._page_h_px[cur_pg]
            self._rebuild_layout()
            if self.is_continuous and cur_pg < len(self.y_offsets):
                self.scroll_y = self.y_offsets[cur_pg] + rel_y * self._page_h_px[cur_pg]
            self._clamp()
        self._detail = None
        self._reset_prerender_timer(start=False)
        self.engine.cancel_async_renders()
        self.update()
        self._settle.start(80)


class WelcomePanel(QWidget):
    """Karşılama ekranı: Takılı USB Bellek + Son Açılan Dersler. Tuvalin KARDEŞİ olarak (sahne üzerinde) kullanılır:
    tuval dokunmatik olayları kabul ettiği için çocuk düğmeler dokunuşu alamazdı.
    Arka plan yükü yok: tarama yalnızca panel görününce ve [Yenile]'de yapılır."""
    openFile = pyqtSignal(str)
    openDialog = pyqtSignal()
    browseRequested = pyqtSignal(str)
    _usbScanDone = pyqtSignal(int, object)

    CSS = (
        "QWidget#Welcome{background:#334155;}"
        "QFrame#WelcomeCard{background:#1E293B;border:2px solid #475569;border-radius:16px;}"
        "QLabel#WelcomeTitle{color:#F8FAFC;font-size:26px;font-weight:800;}"
        "QLabel#WelcomeCardTitle{color:#F8FAFC;font-size:18px;font-weight:800;}"
        "QLabel#WelcomeHint{color:#94A3B8;font-size:14px;}"
        "QPushButton[wp=\"row\"]{background:#0F172A;color:#F8FAFC;border:1px solid #334155;border-radius:10px;"
        "font-size:14px;font-weight:700;text-align:left;padding:8px 14px;min-height:50px;}"
        "QPushButton[wp=\"row\"]:pressed{background:#2563EB;}"
        "QPushButton[wp=\"act\"]{background:#334155;color:#F8FAFC;border:1px solid #475569;border-radius:10px;"
        "font-size:14px;font-weight:700;min-height:46px;padding:0 14px;}"
        "QPushButton[wp=\"act\"]:pressed{background:#2563EB;}"
        "QPushButton[wp=\"big\"]{background:#16A34A;color:#FFFFFF;border:2px solid #4ADE80;border-radius:12px;"
        "font-size:17px;font-weight:800;min-height:54px;padding:0 24px;}"
        "QScrollArea{border:none;background:transparent;}"
    )

    def __init__(self, parent: QWidget, recent, usb_finder=None) -> None:
        super().__init__(parent)
        self.setObjectName("Welcome")
        self.setStyleSheet(self.CSS)
        self.recent = recent
        self.usb_finder = usb_finder or find_usb_pdfs
        self.usb_rows: list[QPushButton] = []
        self.recent_rows: list[QPushButton] = []
        self._usb_paths: list[str] = []
        self._usb_scan_gen = 0
        self._usbScanDone.connect(self._apply_usb_results)

        v = QVBoxLayout(self)
        v.setContentsMargins(40, 28, 40, 28)
        v.setSpacing(16)
        head = QHBoxLayout()
        t = QLabel("TahtaPDF", self)
        t.setObjectName("WelcomeTitle")
        head.addWidget(t, 1)
        big = QPushButton("📂 Belge / Görsel Aç", self)
        big.setProperty("wp", "big")
        big.setFocusPolicy(Qt.NoFocus)
        big.clicked.connect(self.openDialog)
        head.addWidget(big)
        v.addLayout(head)
        row = QHBoxLayout()
        row.setSpacing(18)
        v.addLayout(row, 1)

        self.usb_card, self.usb_list, usb_btns = self._card("🔌 Takılı USB Bellek")
        b1 = self._act("📂 USB Klasörünü Aç")
        b1.clicked.connect(lambda: self.browseRequested.emit(self._usb_paths[0] if self._usb_paths else ""))
        b2 = self._act("🔄 Yenile")
        b2.clicked.connect(self.refresh)
        usb_btns.addWidget(b1, 1)
        usb_btns.addWidget(b2, 1)
        self.recent_card, self.recent_list, rec_btns = self._card("🕘 Son Açılan Dersler")
        b3 = self._act("Temizle")
        b3.clicked.connect(self._clear_recent)
        rec_btns.addStretch(1)
        rec_btns.addWidget(b3)
        row.addWidget(self.usb_card, 1)
        row.addWidget(self.recent_card, 1)
        self.hide()

    def _act(self, text: str) -> QPushButton:
        b = QPushButton(text, self)
        b.setProperty("wp", "act")
        b.setFocusPolicy(Qt.NoFocus)
        return b

    def _card(self, title: str):
        card = QFrame(self)
        card.setObjectName("WelcomeCard")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(10)
        lb = QLabel(title, card)
        lb.setObjectName("WelcomeCardTitle")
        cv.addWidget(lb)
        sa = QScrollArea(card)
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 8, 0)
        il.setSpacing(8)
        il.addStretch(1)
        sa.setWidget(inner)
        QScroller.grabGesture(sa.viewport(), QScroller.LeftMouseButtonGesture)
        cv.addWidget(sa, 1)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        cv.addLayout(btns)
        return card, il, btns

    @staticmethod
    def _clear_layout(il: QVBoxLayout) -> None:
        while il.count():
            it = il.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _row(self, text: str, path: str) -> QPushButton:
        b = QPushButton(text, self)
        b.setProperty("wp", "row")
        b.setFocusPolicy(Qt.NoFocus)
        b.setToolTip(path)
        b.clicked.connect(lambda _c=False, p=path: self.openFile.emit(p))
        return b

    def _apply_usb_results(self, gen: int, found_obj: object) -> None:
        if gen != self._usb_scan_gen:
            return
        from core.format_loader import format_badge_for_path
        found = list(found_obj or [])
        self._clear_layout(self.usb_list)
        self.usb_rows = []
        self._usb_paths = sorted({os.path.dirname(p) for p, _ in found})[:1]
        if not found:
            h = QLabel("USB bellek ya da desteklenen ders dosyası bulunamadı.\nBelleği takıp [Yenile]'ye dokunun.", self)
            h.setObjectName("WelcomeHint")
            self.usb_list.addWidget(h)
        for path, name in found:
            fmt_badge = format_badge_for_path(path)
            b = self._row(
                "📄 [%s] %s\n      %s" % (fmt_badge, name, os.path.basename(os.path.dirname(path)) or path),
                path,
            )
            self.usb_rows.append(b)
            self.usb_list.addWidget(b)
        self.usb_list.addStretch(1)

    def refresh(self) -> None:
        """USB belleği tara ve son dersleri yeniden listele (varsayılan USB taraması GUI'yi kilitlemez)."""
        from core.format_loader import format_badge_for_path
        self._usb_scan_gen += 1
        gen = self._usb_scan_gen
        self._clear_layout(self.recent_list)
        self.recent_rows = []
        items = self.recent.list()
        if not items:
            h = QLabel("Henüz ders açılmadı.", self)
            h.setObjectName("WelcomeHint")
            self.recent_list.addWidget(h)
        for it in items:
            pages = int(it.get("pages", 0))
            last = int(it.get("last_page", 1))
            badge = "Sayfa %d / %d" % (last, pages) if pages else "Sayfa %d" % last
            fmt_badge = format_badge_for_path(it["path"])
            b = self._row("📄 [%s] %s      [ %s ]" % (fmt_badge, os.path.basename(it["path"]), badge), it["path"])
            self.recent_rows.append(b)
            self.recent_list.addWidget(b)
        self.recent_list.addStretch(1)

        finder = self.usb_finder
        if finder is find_usb_pdfs:
            self._clear_layout(self.usb_list)
            self.usb_rows = []
            wait_lbl = QLabel("USB bellek kontrol ediliyor...", self)
            wait_lbl.setObjectName("WelcomeHint")
            self.usb_list.addWidget(wait_lbl)
            self.usb_list.addStretch(1)

            def _scan_worker() -> None:
                try:
                    res = list(finder())
                except Exception:
                    res = []
                try:
                    self._usbScanDone.emit(gen, res)
                except RuntimeError:
                    pass

            threading.Thread(target=_scan_worker, daemon=True).start()
        else:
            self._apply_usb_results(gen, list(finder()))

    def _clear_recent(self) -> None:
        self.recent.clear()
        self.refresh()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        QTimer.singleShot(30, self.refresh)    # panel önce çizilsin, tarama sonra
