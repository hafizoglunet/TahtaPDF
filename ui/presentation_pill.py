# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF Faz 2 - Pencere içi (child overlay) kompakt Yüzen Sunum Hapı.

Genişlik 196 px, yükseklik <= 500 px. Küçültülünce [ ➕ Araçlar | ✖ Bitir ] kapsülü olur.
Şeffaflık: tek bir QGraphicsOpacityEffect; %100'de efekt kapalıdır (sıfır CPU yükü).
"""
from __future__ import annotations

import math
from typing import Optional

from PyQt5.QtCore import QPoint, QPointF, QSettings, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QPushButton,
                             QToolButton, QVBoxLayout, QWidget)

from ui.icons import get_hl_icon, get_toggle_icon
from ui.theme import PEN_COLORS
from ui.top_bar import ColorDot, dpr_of

EDGE_MARGIN = 20  # Faz 1 IR ölü köşe koruması
MAX_H = 500
PILL_W = 196
MARGIN = 8
BODY_W = PILL_W - 2 * MARGIN                 # 180
COL_W = (BODY_W - 5) // 2                    # 87
OPACITY_LEVELS = [1.0, 0.70, 0.45, 0.25]     # %100 -> %70 -> %45 -> %25 (Bitir hep görünür kalır)
SETTINGS_KEY = "presentation/pill_opacity"
MINI_DRAG_THRESHOLD_PX = 8.0
MINI_DRAG_TOOLTIP = "Araçları açmak için dokunun • Taşımak için basılı tutup sürükleyin"


class _MiniToolsButton(QToolButton):
    """Küçültülmüş kapsülde ek buton olmadan hem tıklama (< 8 px -> genişlet) hem sürükleme (>= 8 px -> taşı) sağlar."""

    def __init__(self, parent: QWidget, pill: "PresentationPill") -> None:
        super().__init__(parent)
        self._pill = pill
        self._press_global = QPoint()
        self._pill_start = QPoint()
        self._pressed = False
        self._dragging = False
        self.setObjectName("MiniToolsBtn")
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(MINI_DRAG_TOOLTIP)

    @property
    def is_dragging(self) -> bool:
        return self._dragging

    def enterEvent(self, e) -> None:  # noqa: N802
        if not self._dragging:
            self.setCursor(Qt.OpenHandCursor)
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._press_global = e.globalPos()
            self._pill_start = self._pill.pos()
            self._pressed = True
            self._dragging = False
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._pressed and (e.buttons() & Qt.LeftButton):
            delta = e.globalPos() - self._press_global
            if not self._dragging and math.hypot(delta.x(), delta.y()) >= MINI_DRAG_THRESHOLD_PX:
                self._dragging = True
                self.setDown(False)
                self.setCursor(Qt.ClosedHandCursor)
                self._pill.setCursor(Qt.ClosedHandCursor)
                self.update()
            if self._dragging:
                self._pill.move_mini_to(self._pill_start + delta)
                e.accept()
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        was_dragging = self._dragging
        self._pressed = False
        self._dragging = False
        self.setCursor(Qt.OpenHandCursor)
        if self._pill.minimized:
            self._pill.setCursor(Qt.OpenHandCursor)
        self.update()
        if was_dragging:
            self.setDown(False)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def paintEvent(self, e) -> None:  # noqa: N802
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        active = self._dragging or self.underMouse()
        p.setBrush(QColor("#38BDF8" if active else "#94A3B8"))
        cy = self.height() / 2.0
        r = 1.35
        for gx in (5.5, 9.2):
            for gy in (cy - 6.0, cy, cy + 6.0):
                p.drawEllipse(QPointF(gx, gy), r, r)
        p.end()


class _DragHandle(QToolButton):
    """Sürükle: YALNIZCA bu başlık sürüklemeyi yönetir; diğer butonların olaylarına dokunulmaz."""

    def __init__(self, pill: "PresentationPill") -> None:
        super().__init__(pill)
        self._pill = pill
        self._g0 = QPoint()
        self._p0 = QPoint()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._g0, self._p0 = e.globalPos(), self._pill.pos()
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons() & Qt.LeftButton:
            self._pill.move_within_parent(self._p0 + (e.globalPos() - self._g0))
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._pill.snap_to_edge()
        e.accept()


class PresentationPill(QFrame):
    prevClicked = pyqtSignal()
    nextClicked = pyqtSignal()
    pageNumClicked = pyqtSignal()
    toolSelected = pyqtSignal(str)
    colorSelected = pyqtSignal(str)
    undoClicked = pyqtSignal()
    focusClicked = pyqtSignal()
    blankClicked = pyqtSignal()
    finishClicked = pyqtSignal()
    opacityChanged = pyqtSignal(float)
    curtainClicked = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("PillFrame")
        self.edge = "right"
        self.minimized = False
        self._y: Optional[int] = None
        self._mini_pos: Optional[QPoint] = None
        self._frame_press_global = QPoint()
        self._frame_pill_start = QPoint()
        self._frame_pressed = False
        self._frame_dragging = False
        self._tools: dict[str, QToolButton] = {}
        self._dots: dict[str, ColorDot] = {}
        d = dpr_of(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        root.setSpacing(0)

        # ---- küçültülmüş kapsül: [ ⋮⋮ ➕ Araçlar | ✖ Bitir ] (ek taşıma butonu YOK)
        self.mini = QWidget(self)
        mh = QHBoxLayout(self.mini)
        mh.setContentsMargins(0, 0, 0, 0)
        mh.setSpacing(8)
        half = (BODY_W - 8) // 2
        self.tools_btn = _MiniToolsButton(self.mini, self)
        self._style(self.tools_btn, "util", "Araçlar", "plus", half, 56, d, 16,
                    style=Qt.ToolButtonTextBesideIcon)
        self.tools_btn.setToolTip(MINI_DRAG_TOOLTIP)
        self.tools_btn.clicked.connect(lambda: self.set_minimized(False))
        mh.addWidget(self.tools_btn)
        self.mini_finish = self._finish_btn(self.mini, half, "✖ Bitir")
        mh.addWidget(self.mini_finish)
        root.addWidget(self.mini)

        # ---- tam gövde
        self.body = QWidget(self)
        root.addWidget(self.body)
        v = QVBoxLayout(self.body)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(5)

        # üst satır: Sürükle | Kenar | Şeffaflık (3 x 56 + 2 x 6 = 180)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.setContentsMargins(0, 0, 0, 0)
        h = _DragHandle(self)
        self._style(h, "util", "Sürükle", "grip", 56, 46, d, 18)
        row.addWidget(h)
        sw = self._mk("util", "Kenar", "swap", 56, 46, d, 18)
        sw.clicked.connect(self.swap_edge)
        row.addWidget(sw)
        self.opacity_btn = self._mk("util", "%100", "opacity", 56, 46, d, 18)
        self.opacity_btn.setToolTip("Şeffaflık: %100 → %70 → %45 → %25")
        self.opacity_btn.clicked.connect(self.cycle_opacity)
        row.addWidget(self.opacity_btn)
        v.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(6)
        pv = self._mk("nav", "Önceki", "prev", COL_W, 56, d, 22)
        pv.clicked.connect(self.prevClicked)
        nx = self._mk("nav", "Sonraki", "next", COL_W, 56, d, 22)
        nx.clicked.connect(self.nextClicked)
        row.addWidget(pv)
        row.addWidget(nx)
        v.addLayout(row)

        # sayfa göstergesi satırı BÖLÜNDÜ (dikey boy artmaz): [ 32 / 47 ] 114 px + [ Perde ] 60 px
        prow = QHBoxLayout()
        prow.setSpacing(6)
        prow.setContentsMargins(0, 0, 0, 0)
        self.page_btn = QPushButton("– / –", self.body)
        self.page_btn.setProperty("pillRole", "page")
        self.page_btn.setFixedSize(114, 40)
        self.page_btn.setFocusPolicy(Qt.NoFocus)
        self.page_btn.clicked.connect(self.pageNumClicked)
        prow.addWidget(self.page_btn)
        self.curtain_btn = QPushButton("Perde", self.body)
        self.curtain_btn.setCheckable(True)
        self.curtain_btn.setFixedSize(60, 40)
        self.curtain_btn.setFocusPolicy(Qt.NoFocus)
        self.curtain_btn.setStyleSheet(
            "QPushButton{background:#1E293B;color:#F8FAFC;border:1px solid #334155;border-radius:10px;"
            "font-size:12px;font-weight:800;}QPushButton:checked{background:#2563EB;border:2px solid #93C5FD;}"
            "QPushButton:pressed{background:#0B1120;}")
        self.curtain_btn.clicked.connect(self.curtainClicked)
        prow.addWidget(self.curtain_btn)
        v.addLayout(prow)

        g = QGridLayout()
        g.setSpacing(5)
        g.setContentsMargins(0, 0, 0, 0)

        def tool(key, text, icon, r, c):
            b = self._mk("tool", text, icon, COL_W, 46, d, 18, checkable=True)
            b.clicked.connect(lambda _c=False, k=key: self.toolSelected.emit(k))
            self._tools[key] = b
            g.addWidget(b, r, c)

        tool("pan", "Kaydır", "hand", 0, 0)
        tool("pen", "Kalem ▾", "pen", 0, 1)
        dots = QHBoxLayout()
        dots.setSpacing(0)
        for key, (hexc, tip) in PEN_COLORS.items():
            db = ColorDot(hexc, tip, self.body, size=(40, 34))
            db.clicked.connect(lambda _c=False, k=key: self.colorSelected.emit(k))
            self._dots[key] = db
            dots.addWidget(db)
        g.addLayout(dots, 1, 0, 1, 2, Qt.AlignHCenter)
        tool("hl", "Fosforlu ▾", "highlighter", 2, 0)
        un = self._mk("util", "Geri Al", "undo", COL_W, 46, d, 18)
        un.clicked.connect(self.undoClicked)
        g.addWidget(un, 2, 1)
        tool("eraser", "Silgi ▾", "eraser", 3, 0)
        self.focus_btn = self._mk("tool", "Odakla ▾", "focus", COL_W, 46, d, 18, checkable=True)
        self.focus_btn.clicked.connect(self.focusClicked)
        g.addWidget(self.focus_btn, 3, 1)
        bl = self._mk("util", "Boş Sayfa", "blank_page", COL_W, 46, d, 18)
        bl.clicked.connect(self.blankClicked)
        g.addWidget(bl, 4, 0)
        mn = self._mk("util", "Küçült", "minimize", COL_W, 46, d, 18)
        mn.clicked.connect(lambda: self.set_minimized(True))
        g.addWidget(mn, 4, 1)
        v.addLayout(g)

        self.finish_btn = self._finish_btn(self.body, BODY_W, "✖ Sunumu Bitir")
        v.addWidget(self.finish_btn)

        # ---- şeffaflık: TEK efekt (başka QGraphicsEffect yok)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setEnabled(False)
        self.setGraphicsEffect(self._effect)
        self._settings = QSettings("Hafizoglu", "TahtaPDF")
        self._level = self._load_level()
        self._apply_opacity()

        self.set_minimized(False)

    # ---------------------------------------------------------------- şeffaflık
    @property
    def level(self) -> float:
        return OPACITY_LEVELS[self._level]

    def _load_level(self) -> int:
        try:
            v = float(self._settings.value(SETTINGS_KEY, 1.0))
        except (TypeError, ValueError):
            v = 1.0
        return min(range(len(OPACITY_LEVELS)), key=lambda i: abs(OPACITY_LEVELS[i] - v))

    def _apply_opacity(self) -> None:
        if self.level >= 0.999:
            self._effect.setEnabled(False)
        else:
            self._effect.setOpacity(self.level)
            self._effect.setEnabled(True)
        self.opacity_btn.setText("%%%d" % round(self.level * 100))

    def set_level_index(self, i: int) -> None:
        self._level = i % len(OPACITY_LEVELS)
        self._settings.setValue(SETTINGS_KEY, self.level)
        self._settings.sync()
        self._apply_opacity()

    def cycle_opacity(self) -> None:
        """Her dokunuşta ANINDA bir sonraki kademeye geçer."""
        self.set_level_index(self._level + 1)
        self.opacityChanged.emit(self.level)

    def set_curtain(self, on: bool) -> None:
        self.curtain_btn.setChecked(bool(on))

    def set_hl_color(self, hexc: str) -> None:
        """Fosforlu ikonunun alt çizgisi seçili fosforlu rengini gösterir."""
        self._tools["hl"].setIcon(get_hl_icon(hexc, "#F8FAFC", "#FFFFFF", 18, dpr_of(self)))

    def set_extra_color(self, hexc: str, tip: str = "Aktif Ekstra / Özel Kalem Rengi") -> None:
        """4. hızlı renk noktasını kalem kutusundan seçilen ekstra/özel renge günceller."""
        if "black" in self._dots:
            self._dots["black"].set_color(hexc, tip)

    # ---------------------------------------------------------------- yapı
    def _finish_btn(self, parent: QWidget, w: int, text: str) -> QToolButton:
        b = QToolButton(parent)
        b.setObjectName("PillFinish")
        b.setText(text)
        b.setFixedSize(w, 56)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(self.finishClicked)
        return b

    def _style(self, b: QToolButton, role: str, text: str, icon: str, w: int, h: int, d: float,
               isz: int = 18, checkable: bool = False, style=Qt.ToolButtonTextUnderIcon) -> QToolButton:
        b.setProperty("pillRole", role)
        b.setText(text)
        b.setCheckable(checkable)
        b.setFixedSize(w, h)
        b.setIcon(get_toggle_icon(icon, "#F8FAFC", "#FFFFFF", isz, d))
        b.setIconSize(QSize(isz, isz))
        b.setToolButtonStyle(style)
        b.setFocusPolicy(Qt.NoFocus)
        return b

    def _mk(self, role: str, text: str, icon: str, w: int, h: int, d: float,
            isz: int = 18, checkable: bool = False) -> QToolButton:
        return self._style(QToolButton(self.body), role, text, icon, w, h, d, isz, checkable)

    # ---------------------------------------------------------------- durum
    def sync(
        self,
        tool: str,
        color: str,
        focus_on: bool,
        page: int,
        total: int,
        spread: Optional[tuple] = None,
    ) -> None:
        for k, b in self._tools.items():
            b.setChecked(k == tool and not focus_on)
        for k, b in self._dots.items():
            b.setChecked(k == color)
            b.update()
        self.focus_btn.setChecked(focus_on)
        if total <= 0:
            txt = "– / –"
        elif spread is not None and len(spread) == 2:
            txt = "%d-%d / %d" % (spread[0] + 1, spread[1] + 1, total)
        else:
            txt = "%d / %d" % (page + 1, total)
        self.page_btn.setText(txt)

    def set_minimized(self, mini: bool) -> None:
        self.minimized = mini
        if not mini:
            self._mini_pos = None
            self.setCursor(Qt.ArrowCursor)
            self.setToolTip("")
        else:
            self.setCursor(Qt.OpenHandCursor)
            self.setToolTip(MINI_DRAG_TOOLTIP)
        self.body.setVisible(not mini)
        self.mini.setVisible(mini)
        self.layout().activate()
        self.setFixedSize(PILL_W, self.layout().sizeHint().height())
        self.clamp_to_parent()

    # ---------------------------------------------------------------- küçültülmüş gövde sürükleme / dokunma
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if self.minimized and e.button() == Qt.LeftButton:
            self._frame_press_global = e.globalPos()
            self._frame_pill_start = self.pos()
            self._frame_pressed = True
            self._frame_dragging = False
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self.minimized and self._frame_pressed and (e.buttons() & Qt.LeftButton):
            delta = e.globalPos() - self._frame_press_global
            if not self._frame_dragging and math.hypot(delta.x(), delta.y()) >= MINI_DRAG_THRESHOLD_PX:
                self._frame_dragging = True
                self.setCursor(Qt.ClosedHandCursor)
            if self._frame_dragging:
                self.move_mini_to(self._frame_pill_start + delta)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self.minimized and self._frame_pressed:
            was_dragging = self._frame_dragging
            self._frame_pressed = False
            self._frame_dragging = False
            self.setCursor(Qt.OpenHandCursor)
            if not was_dragging and e.button() == Qt.LeftButton:
                self.set_minimized(False)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    # ---------------------------------------------------------------- konum
    def move_mini_to(self, pos: QPoint) -> None:
        """Küçültülmüş kapsülü ekranın herhangi bir noktasına (kenar payı korunarak) akıcı taşır."""
        p = self.parentWidget()
        if p is None:
            return
        max_x = max(EDGE_MARGIN, p.width() - self.width() - EDGE_MARGIN)
        max_y = max(EDGE_MARGIN, p.height() - self.height() - EDGE_MARGIN)
        x = max(EDGE_MARGIN, min(pos.x(), max_x))
        y = max(EDGE_MARGIN, min(pos.y(), max_y))
        self._mini_pos = QPoint(x, y)
        self._y = y
        self.edge = "left" if (x + self.width() / 2.0) < (p.width() / 2.0) else "right"
        self.move(x, y)
        self.raise_()

    def clamp_to_parent(self) -> None:
        """Hapı konumlar ve her zaman pencere sınırlarından >= 20 px içeride tutar."""
        p = self.parentWidget()
        if p is None:
            return
        w, h = self.width(), self.height()
        max_x = max(EDGE_MARGIN, p.width() - w - EDGE_MARGIN)
        max_y = max(EDGE_MARGIN, p.height() - h - EDGE_MARGIN)
        if self.minimized and self._mini_pos is not None:
            x = max(EDGE_MARGIN, min(self._mini_pos.x(), max_x))
            y = max(EDGE_MARGIN, min(self._mini_pos.y(), max_y))
            self._mini_pos = QPoint(x, y)
            self._y = y
            self.move(x, y)
            self.raise_()
            return
        y = (p.height() - h) // 2 if self._y is None else self._y
        y = max(EDGE_MARGIN, min(y, max_y))
        self._y = y
        x = EDGE_MARGIN if self.edge == "left" else max_x
        self.move(x, y)
        self.raise_()

    reposition = clamp_to_parent

    def move_within_parent(self, pos: QPoint) -> None:
        p = self.parentWidget()
        x = max(EDGE_MARGIN, min(pos.x(), max(EDGE_MARGIN, p.width() - self.width() - EDGE_MARGIN)))
        y = max(EDGE_MARGIN, min(pos.y(), max(EDGE_MARGIN, p.height() - self.height() - EDGE_MARGIN)))
        self.move(x, y)

    def snap_to_edge(self) -> None:
        p = self.parentWidget()
        self._mini_pos = None
        self.edge = "left" if self.geometry().center().x() < p.width() / 2 else "right"
        self._y = self.y()
        self.clamp_to_parent()

    def swap_edge(self) -> None:
        self._mini_pos = None
        self.edge = "left" if self.edge == "right" else "right"
        self.clamp_to_parent()
