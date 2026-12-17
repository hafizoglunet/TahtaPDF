# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF v1.3.3 - Spot Işığı (Fener) Katmanı (SpotlightOverlay).

Yalnızca kullanıcı Spot Işığı'nı açtığında lazy-load olarak oluşturulur (kapalıyken 0 RAM ve 0 CPU yükü).
Sayfanın geri kalanını yarı saydam koyu bir katmanla karartıp parmakla taşınabilir ve boyutu
ayarlanabilir dairesel/dikdörtgen aydınlık alan sunar. Tek dokunuşla kapatılabilir.
"""
from __future__ import annotations

import math
from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QPushButton, QWidget


class SpotlightOverlay(QWidget):
    """Parmakla taşınabilir, boyutlandırılabilir dairesel/dikdörtgen Spot Işığı (Fener) katmanı."""

    closed = pyqtSignal()

    MIN_R = 55.0
    MAX_R = 520.0
    HANDLE_HIT_R = 30.0

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("SpotlightOverlay")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)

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

        # Üst kompakt kontrol çubuğu
        self.bar = QFrame(self)
        self.bar.setObjectName("SpotlightBar")
        self.bar.setStyleSheet(
            "QFrame#SpotlightBar{background:rgba(15,23,42,238);border:2px solid #38BDF8;border-radius:14px;}"
            "QPushButton[sp=\"btn\"]{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:9px;font-size:13px;font-weight:700;min-height:40px;padding:0 12px;}"
            "QPushButton[sp=\"btn\"]:pressed{background:#2563EB;border-color:#93C5FD;color:#FFFFFF;}"
            "QPushButton[sp=\"close\"]{background:#DC2626;color:#FFFFFF;border:2px solid #FCA5A5;"
            "border-radius:9px;font-size:13px;font-weight:800;min-height:40px;padding:0 14px;}"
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

    def set_shape(self, shape: str) -> None:
        self.shape = "rect" if shape == "rect" else "circle"
        if self.shape == "rect" and abs(self._ry - self._rx) < 1.0:
            self._rx = min(self.MAX_R, self._rx * 1.35)
            self._ry = max(self.MIN_R, self._ry * 0.78)
        elif self.shape == "circle":
            self._rx = max(self.MIN_R, (self._rx + self._ry) * 0.5)
            self._ry = self._rx
        self._clamp()
        self._sync_ui()
        self.update()

    def toggle_shape(self) -> str:
        self.set_shape("rect" if self.shape == "circle" else "circle")
        return self.shape

    def adjust_size(self, delta: float) -> None:
        self._rx = self._rx + float(delta)
        self._ry = self._ry + float(delta)
        self._clamp()
        self.update()

    def move_to(self, center: QPointF) -> None:
        self._center = QPointF(center)
        self._clamp()
        self.update()

    def relayout(self) -> None:
        p = self.parentWidget()
        if p is None or p.width() <= 0 or p.height() <= 0:
            return
        self.setGeometry(0, 0, p.width(), p.height())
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
        self.hide()
        self.closed.emit()

    def toggle(self) -> None:
        if self.isVisible():
            self.close_spotlight()
        else:
            self.open_spotlight()

    # ------------------------------------------------------------ boyama
    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing)
        outer = QPainterPath()
        outer.setFillRule(Qt.OddEvenFill)
        outer.addRect(QRectF(0.0, 0.0, float(self.width()), float(self.height())))

        sr = self.spot_rect()
        if self.shape == "circle":
            outer.addEllipse(sr)
        else:
            outer.addRoundedRect(sr, 16.0, 16.0)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 198))
        p.drawPath(outer)

        # Aydınlatılan bölge çerçevesi
        p.setPen(QPen(QColor("#38BDF8"), 2.5))
        p.setBrush(Qt.NoBrush)
        if self.shape == "circle":
            p.drawEllipse(sr)
        else:
            p.drawRoundedRect(sr, 16.0, 16.0)

        # Sağ alt boyutlandırma tutamacı (dokunmatik dostu)
        hp = self._handle_pos()
        p.setPen(QPen(QColor("#FFFFFF"), 2.0))
        p.setBrush(QColor("#0284C7"))
        p.drawEllipse(hp, 13.0, 13.0)
        p.setPen(QPen(QColor("#FFFFFF"), 2.0))
        p.drawLine(QPointF(hp.x() - 4.0, hp.y() - 4.0), QPointF(hp.x() + 4.0, hp.y() + 4.0))
        p.end()

    # ------------------------------------------------------------ taşıma / boyutlandırma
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
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        pt = QPointF(e.pos())
        if self._drag_mode == "resize" and (e.buttons() & Qt.LeftButton):
            if self.shape == "circle":
                self._rx = max(self.MIN_R, math.hypot(pt.x() - self._center.x(), pt.y() - self._center.y()))
                self._ry = self._rx
            else:
                self._rx = max(self.MIN_R, abs(pt.x() - self._center.x()))
                self._ry = max(self.MIN_R, abs(pt.y() - self._center.y()))
            self._clamp()
            self.update()
            e.accept()
            return
        if self._drag_mode == "move" and (e.buttons() & Qt.LeftButton):
            self._center = self._start_center + (pt - self._drag_start)
            self._clamp()
            self.update()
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
        self._drag_mode = None
        self.setCursor(Qt.OpenHandCursor)
        e.accept()

    def wheelEvent(self, e) -> None:  # noqa: N802
        delta = 22.0 if e.angleDelta().y() > 0 else -22.0
        self.adjust_size(delta)
        e.accept()
