# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF v1.3.3 - PDF'ten Çıkmadan Tek Dokunuşla Geçici Boş Tahta (Beyaz / Yeşil / Kareli).

Yalnızca öğretmen [Tahta] düğmesine dokunduğunda oluşturulur (başlangıç maliyeti: 0 ms).
"""
from __future__ import annotations

import math
from typing import Optional

from PyQt5.QtCore import QPointF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QPushButton, QWidget


BOARD_THEMES = {
    "white": ("#FFFFFF", "#E2E8F0", "#0F172A"),   # (zemin, ızgara, varsayılan kalem)
    "green": ("#14532D", "#166534", "#FFFFFF"),
    "grid": ("#FFFFFF", "#CBD5E1", "#0F172A"),
}


class WhiteboardOverlay(QWidget):
    """Açık PDF sayfasını koruyarak üzerine tam ekran geçici çizim tahtası açar."""

    closed = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.NoFocus)
        self.board_kind = "white"   # "white" | "green" | "grid"
        self.tool = "pen"           # "pen" | "eraser"
        self.pen_color = "#EF4444"
        self.pen_width = 4.0
        self._strokes: list[tuple[str, float, list[QPointF]]] = []
        self._redo_stack: list[tuple[str, float, list[QPointF]]] = []
        self._active: Optional[tuple[str, float, list[QPointF]]] = None

        # Üst yüzen kompakt kontrol çubuğu
        self.bar = QFrame(self)
        self.bar.setObjectName("WhiteboardBar")
        self.bar.setStyleSheet(
            "QFrame#WhiteboardBar{background:rgba(15,23,42,235);border:2px solid #334155;border-radius:14px;}"
            "QPushButton[wb=\"btn\"]{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:9px;font-size:13px;font-weight:700;min-height:40px;padding:0 12px;}"
            "QPushButton[wb=\"btn\"]:checked{background:#2563EB;border:2px solid #93C5FD;color:#FFFFFF;}"
            "QPushButton[wb=\"back\"]{background:#16A34A;color:#FFFFFF;border:2px solid #4ADE80;"
            "border-radius:9px;font-size:13px;font-weight:800;min-height:40px;padding:0 14px;}"
            "QPushButton[wb=\"danger\"]{background:#991B1B;color:#FFFFFF;border:1px solid #FCA5A5;"
            "border-radius:9px;font-size:13px;font-weight:700;min-height:40px;padding:0 12px;}"
        )
        hb = QHBoxLayout(self.bar)
        hb.setContentsMargins(10, 6, 10, 6)
        hb.setSpacing(6)

        self.white_btn = self._mk("⬜ Beyaz", True, lambda: self.set_board_kind("white"))
        self.green_btn = self._mk("🟩 Yeşil", True, lambda: self.set_board_kind("green"))
        self.grid_btn = self._mk("▦ Kareli", True, lambda: self.set_board_kind("grid"))
        self.pen_btn = self._mk("✏️ Kalem", True, lambda: self.set_tool("pen"))
        self.eraser_btn = self._mk("🧽 Silgi", True, lambda: self.set_tool("eraser"))

        self._col_btns: dict[str, QPushButton] = {}
        for hx, name in (("#EF4444", "Kırmızı"), ("#2563EB", "Mavi"), ("#0F172A", "Siyah"), ("#FFFFFF", "Beyaz")):
            cb = QPushButton("", self.bar)
            cb.setToolTip(name)
            cb.setFixedSize(34, 34)
            cb.setFocusPolicy(Qt.NoFocus)
            cb.setStyleSheet(f"QPushButton{{background:{hx};border:2px solid #94A3B8;border-radius:17px;}}")
            cb.clicked.connect(lambda _c=False, c=hx: self.set_color(c))
            self._col_btns[hx] = cb

        self.undo_btn = self._mk("↶ Geri", False, self.undo)
        self.redo_btn = self._mk("↷ İleri", False, self.redo)
        self.clear_btn = self._mk("🧹 Temizle", False, self.clear_board, role="danger")
        self.back_btn = self._mk("📄 PDF'e Dön", False, self.close_board, role="back")

        for w in (self.white_btn, self.green_btn, self.grid_btn, self.pen_btn, self.eraser_btn):
            hb.addWidget(w)
        for cb in self._col_btns.values():
            hb.addWidget(cb)
        for w in (self.undo_btn, self.redo_btn, self.clear_btn, self.back_btn):
            hb.addWidget(w)

        self._sync_ui()
        self.hide()

    def _mk(self, text: str, checkable: bool, fn, role: str = "btn") -> QPushButton:
        b = QPushButton(text, self.bar)
        b.setProperty("wb", role)
        b.setCheckable(checkable)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(fn)
        return b

    def _sync_ui(self) -> None:
        self.white_btn.setChecked(self.board_kind == "white")
        self.green_btn.setChecked(self.board_kind == "green")
        self.grid_btn.setChecked(self.board_kind == "grid")
        self.pen_btn.setChecked(self.tool == "pen")
        self.eraser_btn.setChecked(self.tool == "eraser")
        self.undo_btn.setEnabled(bool(self._strokes))
        self.redo_btn.setEnabled(bool(self._redo_stack))

    def set_board_kind(self, kind: str) -> None:
        if kind not in BOARD_THEMES:
            kind = "white"
        self.board_kind = kind
        if kind == "green" and self.pen_color.upper() == "#0F172A":
            self.pen_color = "#FFFFFF"
        elif kind != "green" and self.pen_color.upper() == "#FFFFFF":
            self.pen_color = "#0F172A"
        self._sync_ui()
        self.update()

    def set_tool(self, tool: str) -> None:
        self.tool = "eraser" if tool == "eraser" else "pen"
        self._sync_ui()

    def set_color(self, hex_color: str) -> None:
        self.pen_color = hex_color
        self.tool = "pen"
        self._sync_ui()

    def undo(self) -> bool:
        if not self._strokes:
            return False
        self._redo_stack.append(self._strokes.pop())
        self._sync_ui()
        self.update()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._strokes.append(self._redo_stack.pop())
        self._sync_ui()
        self.update()
        return True

    def clear_board(self) -> None:
        self._strokes.clear()
        self._redo_stack.clear()
        self._sync_ui()
        self.update()

    def close_board(self) -> None:
        self.hide()
        self.closed.emit()

    def relayout(self) -> None:
        p = self.parentWidget()
        if p is not None:
            self.setGeometry(0, 0, p.width(), p.height())
            self.bar.adjustSize()
            bx = max(12, (self.width() - self.bar.width()) // 2)
            self.bar.move(bx, 16)

    def open_board(self) -> None:
        self.relayout()
        self.show()
        self.raise_()
        self.update()

    # ------------------------------------------------------------ boyama & çizim
    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing)
        bg_hex, grid_hex, _def_ink = BOARD_THEMES[self.board_kind]
        p.fillRect(self.rect(), QColor(bg_hex))

        if self.board_kind == "grid":
            p.setPen(QPen(QColor(grid_hex), 1.0))
            step = 36
            for x in range(0, self.width(), step):
                p.drawLine(x, 0, x, self.height())
            for y in range(0, self.height(), step):
                p.drawLine(0, y, self.width(), y)

        for col, wd, pts in self._strokes:
            self._draw_stroke(p, col, wd, pts)
        if self._active is not None:
            self._draw_stroke(p, *self._active)
        p.end()

    @staticmethod
    def _draw_stroke(p: QPainter, col: str, wd: float, pts: list[QPointF]) -> None:
        if not pts:
            return
        p.setPen(QPen(QColor(col), wd, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if len(pts) == 1:
            p.drawPoint(pts[0])
        else:
            for a, b in zip(pts, pts[1:]):
                p.drawLine(a, b)

    def _erase_near(self, pt: QPointF, radius: float = 22.0) -> None:
        kept = []
        changed = False
        for st in self._strokes:
            hit = any(math.hypot(pt.x() - q.x(), pt.y() - q.y()) <= radius for q in st[2])
            if hit:
                changed = True
            else:
                kept.append(st)
        if changed:
            self._strokes = kept
            self._sync_ui()
            self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.LeftButton:
            return
        pt = QPointF(e.pos())
        if self.tool == "eraser":
            self._erase_near(pt)
        else:
            self._active = (self.pen_color, self.pen_width, [pt])
            self.update()
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if not (e.buttons() & Qt.LeftButton):
            return
        pt = QPointF(e.pos())
        if self.tool == "eraser":
            self._erase_near(pt)
        elif self._active is not None:
            self._active[2].append(pt)
            self.update()
        e.accept()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._active is not None:
            self._strokes.append(self._active)
            self._redo_stack.clear()
            self._active = None
            self._sync_ui()
            self.update()
        e.accept()
