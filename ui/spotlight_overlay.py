# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF v1.3.4 - Sıfır-Kasma Spot Işığı (Fener) Katmanı (SpotlightOverlay).

Yalnızca kullanıcı Spot Işığı'nı açtığında lazy-load olarak oluşturulur (kapalıyken 0 RAM ve 0 CPU yükü).
- Dikdörtgen modunda QPainterPath kullanılmaz; yalnızca 4 çakışmayan fillRect şeridi çizilir.
- Daire modunda QRegion farkı ile tek fillRect uygulanır.
- Sürükleme/boyutlandırma boyunca alttaki tuvalin tek seferlik QPixmap anlık görüntüsü (snapshot kilidi)
  ve WA_OpaquePaintEvent=True ile alttaki PDF yeniden çizilmez; hayalet çizgi oluşması imkansızdır.
"""
from __future__ import annotations

import math
from typing import Callable, Optional

from PyQt5.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap, QRegion
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QPushButton, QWidget


DIM_COLOR = QColor(8, 15, 30, 195)
BORDER_COLOR = QColor("#38BDF8")
HANDLE_FILL = QColor("#0284C7")
HANDLE_STROKE = QColor("#FFFFFF")


class SpotlightOverlay(QWidget):
    """Parmakla taşınabilir, boyutlandırılabilir dairesel/dikdörtgen Spot Işığı (Fener) katmanı."""

    closed = pyqtSignal()

    MIN_R = 55.0
    MAX_R = 520.0
    HANDLE_HIT_R = 30.0
    DIRTY_MARGIN = 12

    def __init__(
        self,
        parent: QWidget,
        snapshot_provider: Optional[Callable[[], QPixmap]] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SpotlightOverlay")
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)

        self._snapshot_provider = snapshot_provider
        self._bg_snapshot: Optional[QPixmap] = None
        self._bar_was_visible = False
        self._circle_reg_key: Optional[tuple] = None
        self._circle_reg: Optional[QRegion] = None

        self.shape = "circle"  # "circle" | "rect"
        self._center = QPointF(480.0, 360.0)
        self._rx = 165.0
        self._ry = 165.0
        self._initialized = False

        self._drag_mode: Optional[str] = None  # "move" | "resize"
        self._drag_start = QPointF()
        self._start_center = QPointF()
        self._start_rx = 165.0
        self._start_ry = 165.0

        # Üst kompakt kontrol çubuğu (gölge/blur efekti yok, düz 2 px kenarlık)
        self.bar = QFrame(self)
        self.bar.setObjectName("SpotlightBar")
        self.bar.setStyleSheet(
            "QFrame#SpotlightBar{background:#0F172A;border:2px solid #38BDF8;border-radius:12px;}"
            "QPushButton[sp=\"btn\"]{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:8px;font-size:13px;font-weight:700;min-height:40px;padding:0 12px;}"
            "QPushButton[sp=\"btn\"]:pressed{background:#2563EB;border-color:#93C5FD;color:#FFFFFF;}"
            "QPushButton[sp=\"close\"]{background:#DC2626;color:#FFFFFF;border:2px solid #FCA5A5;"
            "border-radius:8px;font-size:13px;font-weight:800;min-height:40px;padding:0 14px;}"
            "QPushButton[sp=\"close\"]:pressed{background:#991B1B;}"
        )
        hb = QHBoxLayout(self.bar)
        hb.setContentsMargins(10, 6, 10, 6)
        hb.setSpacing(6)

        self.shape_btn = self._mk("▢ Dikdörtgen Yap", "btn", self.toggle_shape)
        self.smaller_btn = self._mk("− Küçült", "btn", lambda: self.adjust_size(-30.0))
        self.larger_btn = self._mk("+ Büyüt", "btn", lambda: self.adjust_size(30.0))
        self.close_btn = self._mk("✕ Kapat", "close", self.close_spotlight)
        for b in (self.shape_btn, self.smaller_btn, self.larger_btn, self.close_btn):
            hb.addWidget(b)

        self._sync_ui()
        self.hide()

    def _mk(self, text: str, role: str, fn) -> QPushButton:
        b = QPushButton(text, self.bar)
        b.setProperty("sp", role)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(fn)
        return b

    def _sync_ui(self) -> None:
        self.shape_btn.setText("◯ Daire Yap" if self.shape == "rect" else "▢ Dikdörtgen Yap")

    def spot_rect(self) -> QRectF:
        rx = self._rx
        ry = self._rx if self.shape == "circle" else self._ry
        return QRectF(self._center.x() - rx, self._center.y() - ry, 2.0 * rx, 2.0 * ry)

    def _spot_int_rect(self) -> QRect:
        sr = self.spot_rect()
        x0 = int(round(sr.left()))
        y0 = int(round(sr.top()))
        x1 = int(round(sr.right()))
        y1 = int(round(sr.bottom()))
        return QRect(x0, y0, max(2, x1 - x0), max(2, y1 - y0))

    def _handle_pos(self) -> QPointF:
        sr = self.spot_rect()
        if self.shape == "circle":
            ang = math.radians(45.0)
            return QPointF(self._center.x() + self._rx * math.cos(ang), self._center.y() + self._rx * math.sin(ang))
        return sr.bottomRight()

    def _clamp(self) -> None:
        w = max(200.0, float(self.width()))
        h = max(200.0, float(self.height()))
        max_rx = min(self.MAX_R, w * 0.48)
        max_ry = min(self.MAX_R, h * 0.48)
        self._rx = max(self.MIN_R, min(self._rx, max_rx))
        self._ry = self._rx if self.shape == "circle" else max(self.MIN_R, min(self._ry, max_ry))
        cx = max(self._rx * 0.25, min(self._center.x(), w - self._rx * 0.25))
        cy = max(self._ry * 0.25, min(self._center.y(), h - self._ry * 0.25))
        self._center = QPointF(cx, cy)

    def _dirty_bounds(self) -> QRect:
        """Aydınlık alan, 2 px çerçeve ve tutamacı +12 px güvenli marjla kapsayan kirli dikdörtgen."""
        m = self.DIRTY_MARGIN
        sr = self._spot_int_rect().adjusted(-m, -m, m, m)
        hp = self._handle_pos()
        hr = QRect(int(hp.x()) - 18 - m, int(hp.y()) - 18 - m, 36 + 2 * m, 36 + 2 * m)
        return sr.united(hr).intersected(self.rect())

    def _update_dirty(self, old_box: QRect) -> None:
        new_box = self._dirty_bounds()
        dirty = old_box.united(new_box) if not old_box.isEmpty() else new_box
        if dirty.isEmpty():
            self.update()
        else:
            self.update(dirty)

    # ------------------------------------------------------------ anlık görüntü (snapshot) kilidi
    def _begin_snapshot_lock(self) -> None:
        if self._bg_snapshot is not None:
            return
        snap = None
        if self._snapshot_provider is not None:
            try:
                snap = self._snapshot_provider()
            except Exception:  # noqa: BLE001
                snap = None
        if snap is None or snap.isNull():
            parent = self.parentWidget()
            if parent is not None:
                was_vis = self.isVisible()
                if was_vis:
                    self.hide()
                snap = parent.grab()
                if was_vis:
                    self.show()
        if snap is not None and not snap.isNull():
            self._bg_snapshot = snap
            self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self._bar_was_visible = self.bar.isVisible()
        if self._bar_was_visible:
            bar_dirty = self.bar.geometry().adjusted(-4, -4, 4, 4)
            self.bar.hide()
            self.update(bar_dirty)

    def _end_snapshot_lock(self) -> None:
        had_snap = self._bg_snapshot is not None
        self._bg_snapshot = None
        if had_snap:
            self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        if self._bar_was_visible:
            self.bar.show()
            self._bar_was_visible = False
        self.update()

    # ------------------------------------------------------------ durum / kontrol
    def set_shape(self, shape: str) -> None:
        old_box = self._dirty_bounds()
        self.shape = "rect" if shape == "rect" else "circle"
        if self.shape == "rect" and abs(self._ry - self._rx) < 1.0:
            self._rx = min(self.MAX_R, self._rx * 1.35)
            self._ry = max(self.MIN_R, self._ry * 0.78)
        elif self.shape == "circle":
            self._rx = max(self.MIN_R, (self._rx + self._ry) * 0.5)
            self._ry = self._rx
        self._clamp()
        self._sync_ui()
        self._update_dirty(old_box)

    def toggle_shape(self) -> str:
        self.set_shape("rect" if self.shape == "circle" else "circle")
        return self.shape

    def adjust_size(self, delta: float) -> None:
        old_box = self._dirty_bounds()
        self._rx = self._rx + float(delta)
        self._ry = self._ry + float(delta)
        self._clamp()
        self._update_dirty(old_box)

    def move_to(self, center: QPointF) -> None:
        old_box = self._dirty_bounds()
        self._center = QPointF(center)
        self._clamp()
        self._update_dirty(old_box)

    def relayout(self) -> None:
        p = self.parentWidget()
        if p is None or p.width() <= 0 or p.height() <= 0:
            return
        if self.width() != p.width() or self.height() != p.height() or self.x() != 0 or self.y() != 0:
            self.setGeometry(0, 0, p.width(), p.height())
            if self._bg_snapshot is not None:
                self._end_snapshot_lock()
        if not self._initialized:
            self._center = QPointF(p.width() * 0.5, p.height() * 0.52)
            self._initialized = True
        self._clamp()
        self.bar.adjustSize()
        self.bar.move(max(12, (self.width() - self.bar.width()) // 2), 18)

    def open_spotlight(self) -> None:
        self.relayout()
        self.show()
        self.raise_()
        self.update()

    def close_spotlight(self) -> None:
        self._drag_mode = None
        if self._bg_snapshot is not None:
            self._bg_snapshot = None
            self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self._bar_was_visible = False
        self.bar.show()
        self.hide()
        self.closed.emit()

    def toggle(self) -> None:
        if self.isVisible():
            self.close_spotlight()
        else:
            self.open_spotlight()

    # ------------------------------------------------------------ boyama (QPainterPath YOK, sıfır hayalet çizgi)
    def paintEvent(self, e) -> None:  # noqa: N802
        ev = e.rect().intersected(self.rect())
        if ev.isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)

        # 1) Sürükleme/boyutlandırma anlık görüntü kilidi: yalnızca ev alanını önbellekten 1:1 dönüşümsüz kopyala
        snap = self._bg_snapshot
        if snap is not None and not snap.isNull():
            dpr = max(1.0, float(snap.devicePixelRatio()))
            src = QRectF(ev.x() * dpr, ev.y() * dpr, ev.width() * dpr, ev.height() * dpr)
            p.drawPixmap(QPointF(ev.x(), ev.y()), snap, src)

        sr_i = self._spot_int_rect()
        hp = self._handle_pos()

        # 2) Karartma maskesi — dış alan her iki modda da 4 çakışmayan fillRect şeridi (en hızlı yol)
        w, h = self.width(), self.height()
        x0 = max(0, sr_i.left())
        y0 = max(0, sr_i.top())
        x1 = min(w, sr_i.left() + sr_i.width())
        y1 = min(h, sr_i.top() + sr_i.height())
        strips = (
            QRect(0, 0, w, y0),                              # üst şerit
            QRect(0, y1, w, max(0, h - y1)),                 # alt şerit
            QRect(0, y0, x0, max(0, y1 - y0)),               # sol şerit
            QRect(x1, y0, max(0, w - x1), max(0, y1 - y0)),  # sağ şerit
        )
        for st in strips:
            clipped = st.intersected(ev)
            if not clipped.isEmpty():
                p.fillRect(clipped, DIM_COLOR)

        if self.shape == "rect":
            # Düz, net 2 px kenarlık (gölge/blur yok)
            if ev.intersects(sr_i.adjusted(-4, -4, 4, 4)):
                p.setPen(QPen(BORDER_COLOR, 2))
                p.setBrush(Qt.NoBrush)
                p.drawRect(sr_i)
        else:
            # Daire modu: QRegion yalnızca dairenin sıkı kutusunda (sr_i) 4 köşe üçgeni için uygulanır (önbellekli)
            inner_ev = sr_i.intersected(ev)
            if not inner_ev.isEmpty():
                rkey = (sr_i.x(), sr_i.y(), sr_i.width(), sr_i.height())
                if self._circle_reg_key != rkey or self._circle_reg is None:
                    self._circle_reg = QRegion(sr_i) - QRegion(sr_i, QRegion.Ellipse)
                    self._circle_reg_key = rkey
                reg = self._circle_reg.intersected(inner_ev)
                if not reg.isEmpty():
                    p.save()
                    p.setClipRegion(reg)
                    p.fillRect(inner_ev, DIM_COLOR)
                    p.restore()

            if ev.intersects(sr_i.adjusted(-4, -4, 4, 4)):
                p.setRenderHint(QPainter.Antialiasing, True)
                p.setPen(QPen(BORDER_COLOR, 2.0))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QRectF(sr_i))

        # 3) Sağ alt boyutlandırma tutamacı (yalnızca kirli bölgeyle kesişiyorsa)
        h_box = QRect(int(hp.x()) - 18, int(hp.y()) - 18, 36, 36)
        if ev.intersects(h_box):
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(HANDLE_STROKE, 2.0))
            p.setBrush(HANDLE_FILL)
            p.drawEllipse(hp, 12.0, 12.0)
            p.drawLine(QPointF(hp.x() - 4.0, hp.y() - 4.0), QPointF(hp.x() + 4.0, hp.y() + 4.0))

        p.end()

    # ------------------------------------------------------------ taşıma / boyutlandırma (olay birleştirmeli)
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.LeftButton:
            return
        pt = QPointF(e.pos())
        hp = self._handle_pos()
        if math.hypot(pt.x() - hp.x(), pt.y() - hp.y()) <= self.HANDLE_HIT_R:
            self._drag_mode = "resize"
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            self._drag_mode = "move"
            self.setCursor(Qt.ClosedHandCursor)
        self._drag_start = pt
        self._start_center = QPointF(self._center)
        self._start_rx = self._rx
        self._start_ry = self._ry
        self._begin_snapshot_lock()
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pt = QPointF(e.pos())
        if self._drag_mode == "resize" and (e.buttons() & Qt.LeftButton):
            old_box = self._dirty_bounds()
            if self.shape == "circle":
                self._rx = max(self.MIN_R, math.hypot(pt.x() - self._center.x(), pt.y() - self._center.y()))
                self._ry = self._rx
            else:
                self._rx = max(self.MIN_R, abs(pt.x() - self._center.x()))
                self._ry = max(self.MIN_R, abs(pt.y() - self._center.y()))
            self._clamp()
            self._update_dirty(old_box)
            e.accept()
            return
        if self._drag_mode == "move" and (e.buttons() & Qt.LeftButton):
            old_box = self._dirty_bounds()
            self._center = self._start_center + (pt - self._drag_start)
            self._clamp()
            self._update_dirty(old_box)
            e.accept()
            return
        hp = self._handle_pos()
        if math.hypot(pt.x() - hp.x(), pt.y() - hp.y()) <= self.HANDLE_HIT_R:
            self.setCursor(Qt.SizeFDiagCursor)
        elif self.spot_rect().contains(pt):
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        was_dragging = self._drag_mode is not None
        self._drag_mode = None
        self.setCursor(Qt.OpenHandCursor)
        if was_dragging:
            self._end_snapshot_lock()
        e.accept()

    def wheelEvent(self, e) -> None:  # noqa: N802
        delta = 22.0 if e.angleDelta().y() > 0 else -22.0
        self.adjust_size(delta)
        e.accept()
