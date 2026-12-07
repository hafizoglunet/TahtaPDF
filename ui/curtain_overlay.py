# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - Yüzen Serbest Sınıf Perdesi (CurtainOverlay).

Özellikler:
- %100 Tam Örtücülük: QColor(15, 23, 42, 255) (#0F172A, alpha=255), sıfır şeffaflık, 2px #475569 dış çerçeve.
- Serbest Kaydırma: İç gövdeden (merkez alan) sürükleyerek (x, y) taşıma, ekran içi sınırlama (clamp).
- 8 Yönlü Manuel Boyutlandırma: HANDLE_SIZE = 28 px (NW, N, NE, E, SE, S, SW, W), 140x84 px .. %100 tam ekran.
- Üst Sağ Kontroller: [ ⛶ ] Tam Ekran / Önceki Boyut (36x36) ve [ ✖ ] Perdeyi Kapat (36x36).
- Oturum Hafızası ve Orantılı Uyarlama: Pencere / F5 tam ekran geçişlerinde orantılı konum/boyut koruma.
"""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPoint, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QPushButton, QWidget

from ui.icons import get_icon
from ui.top_bar import dpr_of

HANDLE_SIZE = 28
MIN_W = 140
MIN_H = 84
BTN_SIZE = 36
HINT_MIN_W = 280
HINT_MIN_H = 150

BG_COLOR = QColor(15, 23, 42, 255)       # #0F172A — %100 mat (alpha=255)
BORDER_COLOR = QColor("#475569")         # 2px dış çerçeve
CORNER_COLOR = QColor("#38BDF8")         # 4 köşe parlak turkuaz L tutamaçları
EDGE_PILL_COLOR = QColor("#94A3B8")      # 4 kenar ortası hap çizgileri
HINT_COLOR = QColor("#64748B")           # soluk bilgi yazısı/ikonu

HINT_TEXT = "Taşımak için ortadan, boyutlandırmak için kenarlardan sürükleyin"

BTN_CSS = (
    "QPushButton#CurtainFullBtn{"
    "background:#1E293B;color:#F8FAFC;border:1px solid #64748B;border-radius:8px;padding:0px;}"
    "QPushButton#CurtainFullBtn:hover{background:#334155;border-color:#38BDF8;}"
    "QPushButton#CurtainFullBtn:pressed,QPushButton#CurtainFullBtn:checked{"
    "background:#2563EB;border:2px solid #93C5FD;}"
    "QPushButton#CurtainCloseBtn{"
    "background:#DC2626;color:#FFFFFF;border:2px solid #FCA5A5;border-radius:8px;padding:0px;}"
    "QPushButton#CurtainCloseBtn:hover{background:#B91C1C;}"
    "QPushButton#CurtainCloseBtn:pressed{background:#7F1D1D;}"
)

_CURSORS = {
    "NW": Qt.SizeFDiagCursor,
    "SE": Qt.SizeFDiagCursor,
    "NE": Qt.SizeBDiagCursor,
    "SW": Qt.SizeBDiagCursor,
    "N": Qt.SizeVerCursor,
    "S": Qt.SizeVerCursor,
    "E": Qt.SizeHorCursor,
    "W": Qt.SizeHorCursor,
    "MOVE": Qt.SizeAllCursor,
}


class CurtainOverlay(QWidget):
    """Serbest taşınabilir, 8 yönlü boyutlandırılabilir ve %100 opak sınıf perdesi."""

    closed = pyqtSignal()
    geometryUpdated = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("CurtainOverlay")
        # %100 mat çizim: WA_TranslucentBackground veya QGraphicsOpacityEffect KESİNLİKLE kullanılmaz.
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setMouseTracking(True)
        self.setStyleSheet(BTN_CSS)

        self._initialized = False
        self._is_fullscreen = False
        # (rx, ry, rw, rh): başlangıçta %60 genişlik x %40 yükseklik, yatay ortalı, alt-orta konumda
        self._norm: tuple[float, float, float, float] = (0.20, 0.50, 0.60, 0.40)
        self._restore_norm: Optional[tuple[float, float, float, float]] = None
        self._restore_rect: Optional[QRect] = None
        self._restore_stage_size: Optional[tuple[int, int]] = None

        self._dragging = False
        self._drag_mode = ""
        self._press_parent = QPoint()
        self._press_geom = QRect()

        d = dpr_of(self)
        self.fullscreen_btn = QPushButton("", self)
        self.fullscreen_btn.setObjectName("CurtainFullBtn")
        self.fullscreen_btn.setCheckable(True)
        self.fullscreen_btn.setFixedSize(BTN_SIZE, BTN_SIZE)
        self.fullscreen_btn.setIconSize(QSize(20, 20))
        self.fullscreen_btn.setFocusPolicy(Qt.NoFocus)
        self.fullscreen_btn.setCursor(Qt.PointingHandCursor)
        self.fullscreen_btn.setToolTip("Tam Ekran / Önceki Boyut")
        self.fullscreen_btn.clicked.connect(self.toggle_fullscreen)
        self.max_btn = self.fullscreen_btn

        self.close_btn = QPushButton("", self)
        self.close_btn.setObjectName("CurtainCloseBtn")
        self.close_btn.setFixedSize(BTN_SIZE, BTN_SIZE)
        self.close_btn.setIcon(get_icon("close", "#FFFFFF", 18, d))
        self.close_btn.setIconSize(QSize(18, 18))
        self.close_btn.setFocusPolicy(Qt.NoFocus)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("Perdeyi Kapat")
        self.close_btn.clicked.connect(self.close_curtain)

        self._sync_fullscreen_btn()
        self.hide()

    # ---------------------------------------------------------------- durum / sorgu
    @property
    def is_fullscreen_curtain(self) -> bool:
        return self._is_fullscreen

    @property
    def hint_visible(self) -> bool:
        return self.width() > HINT_MIN_W and self.height() > HINT_MIN_H

    def _stage_size(self) -> tuple[int, int]:
        p = self.parentWidget()
        if p is None:
            return (1280, 800)
        return (max(1, p.width()), max(1, p.height()))

    def _sync_fullscreen_btn(self) -> None:
        d = dpr_of(self)
        icon_name = "restore" if self._is_fullscreen else "expand"
        self.fullscreen_btn.blockSignals(True)
        self.fullscreen_btn.setChecked(self._is_fullscreen)
        self.fullscreen_btn.blockSignals(False)
        self.fullscreen_btn.setIcon(get_icon(icon_name, "#F8FAFC", 20, d))

    def _layout_buttons(self) -> None:
        w = self.width()
        # Sağ üstte dar boyutta (140x84) bile taşmayan, geniş boyutta 28px NE köşesini açık bırakan yerleşim
        right_pad = min(HANDLE_SIZE, max(12, w - 126))
        top_pad = 12
        cx = max(4, w - right_pad - BTN_SIZE)
        fx = max(4, cx - 6 - BTN_SIZE)
        self.close_btn.move(cx, top_pad)
        self.fullscreen_btn.move(fx, top_pad)

    # ---------------------------------------------------------------- konum / boyut yönetimi
    def _clamp_rect(self, r: QRect, pw: int, ph: int) -> QRect:
        min_w = min(MIN_W, pw)
        min_h = min(MIN_H, ph)
        w = max(min_w, min(pw, r.width()))
        h = max(min_h, min(ph, r.height()))
        x = max(0, min(pw - w, r.x()))
        y = max(0, min(ph - h, r.y()))
        return QRect(x, y, w, h)

    def _save_norm_from_rect(self, r: QRect, pw: int, ph: int) -> None:
        if pw > 0 and ph > 0:
            self._norm = (r.x() / pw, r.y() / ph, r.width() / pw, r.height() / ph)

    def _rect_from_norm(self, norm: tuple[float, float, float, float], pw: int, ph: int) -> QRect:
        rx, ry, rw, rh = norm
        raw = QRect(int(round(rx * pw)), int(round(ry * ph)), int(round(rw * pw)), int(round(rh * ph)))
        return self._clamp_rect(raw, pw, ph)

    def set_curtain_geometry(self, rect: QRect, update_norm: bool = True) -> None:
        """Perdeyi sahne sınırları içinde konumlandırır ve oturum oranlarını günceller."""
        pw, ph = self._stage_size()
        clamped = self._clamp_rect(rect, pw, ph)
        self._initialized = True
        if update_norm and not self._is_fullscreen:
            self._save_norm_from_rect(clamped, pw, ph)
        self.setGeometry(clamped)
        self._layout_buttons()
        self.update()
        self.geometryUpdated.emit()

    def relayout(self) -> None:
        """Pencere, QSplitter veya F5 tam ekran boyutu değiştiğinde perdeyi yeni tuvale orantılı uyarlar."""
        p = self.parentWidget()
        if p is None or p.width() <= 0 or p.height() <= 0:
            return
        if not self._initialized and not self.isVisible():
            return
        pw, ph = p.width(), p.height()
        self._initialized = True
        if self._is_fullscreen:
            target = QRect(0, 0, pw, ph)
        else:
            target = self._rect_from_norm(self._norm, pw, ph)
        self.setGeometry(target)
        self._layout_buttons()
        self.update()

    def toggle_fullscreen(self) -> None:
        """[ ⛶ ]: Tüm alanı %100 kapatır; tekrar dokunulunca önceki manuel boyuta/konuma döner."""
        pw, ph = self._stage_size()
        if not self._is_fullscreen:
            cur = self.geometry()
            self._restore_rect = QRect(cur)
            self._restore_stage_size = (pw, ph)
            self._restore_norm = (cur.x() / pw, cur.y() / ph, cur.width() / pw, cur.height() / ph)
            self._is_fullscreen = True
            self._sync_fullscreen_btn()
            self.setGeometry(0, 0, pw, ph)
            self._layout_buttons()
            self.update()
            self.geometryUpdated.emit()
        else:
            self._is_fullscreen = False
            self._sync_fullscreen_btn()
            if self._restore_rect is not None and self._restore_stage_size == (pw, ph):
                restored = self._clamp_rect(self._restore_rect, pw, ph)
            elif self._restore_norm is not None:
                restored = self._rect_from_norm(self._restore_norm, pw, ph)
            else:
                restored = self._rect_from_norm((0.20, 0.50, 0.60, 0.40), pw, ph)
            # Önceki boyut zaten tam ekransa makul varsayılan boyuta dön
            if restored.width() >= pw and restored.height() >= ph:
                restored = self._rect_from_norm((0.20, 0.50, 0.60, 0.40), pw, ph)
            self.set_curtain_geometry(restored, update_norm=True)

    def open_curtain(self) -> None:
        pw, ph = self._stage_size()
        if not self._initialized:
            self._initialized = True
            self._is_fullscreen = False
            self._sync_fullscreen_btn()
            init_rect = self._rect_from_norm(self._norm, pw, ph)
            self.setGeometry(init_rect)
        else:
            self.relayout()
        self._layout_buttons()
        self.show()
        self.geometryUpdated.emit()

    def close_curtain(self) -> None:
        self._dragging = False
        self._drag_mode = ""
        self.hide()
        self.closed.emit()

    def toggle(self) -> None:
        if self.isVisible():
            self.close_curtain()
        else:
            self.open_curtain()

    # ---------------------------------------------------------------- 8 yönlü yakalama & sürükleme
    def hit_zone(self, pos: QPoint) -> str:
        """(x, y) noktasının hangi tutamaç/gövde bölgesinde olduğunu döndürür:
        'NW', 'N', 'NE', 'E', 'SE', 'S', 'SW', 'W' veya 'MOVE'."""
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        on_l = x < HANDLE_SIZE
        on_r = x >= w - HANDLE_SIZE
        on_t = y < HANDLE_SIZE
        on_b = y >= h - HANDLE_SIZE
        if on_t and on_l:
            return "NW"
        if on_t and on_r:
            return "NE"
        if on_b and on_r:
            return "SE"
        if on_b and on_l:
            return "SW"
        if on_t:
            return "N"
        if on_b:
            return "S"
        if on_l:
            return "W"
        if on_r:
            return "E"
        return "MOVE"

    def _update_cursor(self, pos: QPoint) -> None:
        zone = self.hit_zone(pos)
        self.setCursor(_CURSORS.get(zone, Qt.SizeAllCursor))

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_mode = self.hit_zone(e.pos())
            self._press_parent = self.mapToParent(e.pos())
            self._press_geom = QRect(self.geometry())
            self._update_cursor(e.pos())
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if not self._dragging:
            self._update_cursor(e.pos())
            e.accept()
            return
        if e.spontaneous() and not (e.buttons() & Qt.LeftButton):
            self._dragging = False
            self._drag_mode = ""
            self._update_cursor(e.pos())
            e.accept()
            return
        cur_parent = self.mapToParent(e.pos())
        dx = cur_parent.x() - self._press_parent.x()
        dy = cur_parent.y() - self._press_parent.y()
        self._apply_drag_delta(dx, dy)
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._dragging = False
            self._drag_mode = ""
            self._update_cursor(e.pos())
        e.accept()

    def leaveEvent(self, e) -> None:  # noqa: N802
        if not self._dragging:
            self.unsetCursor()
        super().leaveEvent(e)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._layout_buttons()

    def _apply_drag_delta(self, dx: int, dy: int) -> None:
        pw, ph = self._stage_size()
        min_w = min(MIN_W, pw)
        min_h = min(MIN_H, ph)
        g0 = self._press_geom
        mode = self._drag_mode

        if mode == "MOVE":
            w, h = g0.width(), g0.height()
            nx = max(0, min(pw - w, g0.x() + dx))
            ny = max(0, min(ph - h, g0.y() + dy))
            new_rect = QRect(nx, ny, w, h)
        else:
            l, t = g0.x(), g0.y()
            r, b = g0.x() + g0.width(), g0.y() + g0.height()
            if "W" in mode:
                l = max(0, min(r - min_w, l + dx))
            elif "E" in mode:
                r = max(l + min_w, min(pw, r + dx))
            if "N" in mode:
                t = max(0, min(b - min_h, t + dy))
            elif "S" in mode:
                b = max(t + min_h, min(ph, b + dy))
            new_rect = QRect(l, t, r - l, b - t)
            if self._is_fullscreen and (new_rect.width() < pw or new_rect.height() < ph):
                self._is_fullscreen = False
                self._sync_fullscreen_btn()

        self.set_curtain_geometry(new_rect, update_norm=not self._is_fullscreen)

    # ---------------------------------------------------------------- çizim (%100 mat)
    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        w, h = self.width(), self.height()

        # 1) %100 mat gövde (#0F172A, alpha=255) — alttaki içerik %0 görünür
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(0, 0, w, h, BG_COLOR)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        # 2) 2px solid #475569 dış çerçeve (siyah zeminli sunumlarda net sınır)
        p.setRenderHint(QPainter.Antialiasing, False)
        border_pen = QPen(BORDER_COLOR, 2, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin)
        p.setPen(border_pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(1, 1, max(1, w - 2), max(1, h - 2))

        # 3) 4 köşede parlak turkuaz (#38BDF8) kalın L tutamaçları
        arm = max(12, min(22, w // 5, h // 4))
        ins = 3
        l_pen = QPen(CORNER_COLOR, 4, Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin)
        p.setPen(l_pen)
        # NW
        p.drawLine(ins, ins + arm, ins, ins)
        p.drawLine(ins, ins, ins + arm, ins)
        # NE
        p.drawLine(w - 1 - ins - arm, ins, w - 1 - ins, ins)
        p.drawLine(w - 1 - ins, ins, w - 1 - ins, ins + arm)
        # SE
        p.drawLine(w - 1 - ins - arm, h - 1 - ins, w - 1 - ins, h - 1 - ins)
        p.drawLine(w - 1 - ins, h - 1 - ins, w - 1 - ins, h - 1 - ins - arm)
        # SW
        p.drawLine(ins, h - 1 - ins - arm, ins, h - 1 - ins)
        p.drawLine(ins, h - 1 - ins, ins + arm, h - 1 - ins)

        # 4) 4 kenarın ortasında #94A3B8 hap çizgileri
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(EDGE_PILL_COLOR)
        hw = max(16, min(36, w // 5))
        vh = max(14, min(32, h // 4))
        p.drawRoundedRect(QRectF((w - hw) / 2.0, 5.0, hw, 4.0), 2.0, 2.0)           # N
        p.drawRoundedRect(QRectF((w - hw) / 2.0, h - 9.0, hw, 4.0), 2.0, 2.0)       # S
        p.drawRoundedRect(QRectF(5.0, (h - vh) / 2.0, 4.0, vh), 2.0, 2.0)           # W
        p.drawRoundedRect(QRectF(w - 9.0, (h - vh) / 2.0, 4.0, vh), 2.0, 2.0)       # E

        # 5) Yeterince büyükken (w > 280 ve h > 150) ortada soluk bilgi ikonu + yazısı
        if w > HINT_MIN_W and h > HINT_MIN_H:
            cx, cy = w / 2.0, h / 2.0
            # Hafif soluk dört yönlü taşıma/bilgi ikonu (cy - 18 etrafında)
            iy = cy - 18.0
            ip = QPen(HINT_COLOR, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(ip)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPoint(int(cx - 12), int(iy)), QPoint(int(cx + 12), int(iy)))
            p.drawLine(QPoint(int(cx), int(iy - 12)), QPoint(int(cx), int(iy + 12)))
            for dx_, dy_, ax1, ay1, ax2, ay2 in (
                (-12, 0, 4, -4, 4, 4),
                (12, 0, -4, -4, -4, 4),
                (0, -12, -4, 4, 4, 4),
                (0, 12, -4, -4, 4, -4),
            ):
                tip = QPoint(int(cx + dx_), int(iy + dy_))
                p.drawLine(tip, QPoint(tip.x() + ax1, tip.y() + ay1))
                p.drawLine(tip, QPoint(tip.x() + ax2, tip.y() + ay2))

            f = QFont(self.font())
            f.setPixelSize(13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(HINT_COLOR)
            text_rect = QRectF(36.0, cy + 6.0, w - 72.0, min(48.0, h - (cy + 14.0)))
            p.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, HINT_TEXT)

        p.end()
