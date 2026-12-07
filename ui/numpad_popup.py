# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Yerleşik Dokunmatik 0-9 Sayfa Atlama Aracı (Numpad Popup).

Ekran klavyesi (onboard/florence) gerektirmeden öğretmenin doğrudan dokunarak
istediği sayfa numarasına atlamasını sağlar.
"""

from typing import Optional

from PyQt5.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QGuiApplication, QKeyEvent
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.icons import get_icon


class NumpadPopup(QFrame):
    """Dokunmatik 0-9 sayfa numarası giriş penceresi."""

    page_selected = pyqtSignal(int)  # 0-tabanlı hedef sayfa indeksi
    view_mode_selected = pyqtSignal(str)  # "continuous" | "single"
    two_page_toggled = pyqtSignal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super(NumpadPopup, self).__init__(parent)  # pencere içi üst katman (child overlay)
        self.setObjectName("NumpadContainer")
        self.setAttribute(Qt.WA_TranslucentBackground, False)

        self._total_pages = 1
        self._current_page = 1
        self._buffer = ""

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(8)

        self._title_lbl = QLabel("Sayfaya Git (1 - 1)", self)
        self._title_lbl.setObjectName("NumpadTitle")
        self._title_lbl.setAlignment(Qt.AlignCenter)
        root.addWidget(self._title_lbl)

        self._display_lbl = QLabel("1", self)
        self._display_lbl.setObjectName("NumpadDisplay")
        self._display_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._display_lbl.setMinimumHeight(48)
        root.addWidget(self._display_lbl)

        grid = QGridLayout()
        grid.setSpacing(6)

        digits = [
            ("1", 0, 0), ("2", 0, 1), ("3", 0, 2),
            ("4", 1, 0), ("5", 1, 1), ("6", 1, 2),
            ("7", 2, 0), ("8", 2, 1), ("9", 2, 2),
        ]
        for text, row, col in digits:
            btn = QPushButton(text, self)
            btn.setProperty("numpadRole", "digit")
            btn.setMinimumSize(64, 52)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _checked=False, d=text: self._append_digit(d))
            grid.addWidget(btn, row, col)

        clear_btn = QPushButton("C", self)
        clear_btn.setProperty("numpadRole", "util")
        clear_btn.setMinimumSize(64, 52)
        clear_btn.setFocusPolicy(Qt.NoFocus)
        clear_btn.setToolTip("Temizle")
        clear_btn.clicked.connect(self._clear_buffer)
        grid.addWidget(clear_btn, 3, 0)

        zero_btn = QPushButton("0", self)
        zero_btn.setProperty("numpadRole", "digit")
        zero_btn.setMinimumSize(64, 52)
        zero_btn.setFocusPolicy(Qt.NoFocus)
        zero_btn.clicked.connect(lambda _checked=False: self._append_digit("0"))
        grid.addWidget(zero_btn, 3, 1)

        back_btn = QPushButton("", self)
        back_btn.setProperty("numpadRole", "util")
        back_btn.setIcon(get_icon("backspace", "#F8FAFC", 22))
        back_btn.setIconSize(QSize(22, 22))
        back_btn.setMinimumSize(64, 52)
        back_btn.setFocusPolicy(Qt.NoFocus)
        back_btn.setToolTip("Geri Sil")
        back_btn.clicked.connect(self._backspace)
        grid.addWidget(back_btn, 3, 2)

        root.addLayout(grid)

        self._go_btn = QPushButton("Sayfaya Git", self)
        self._go_btn.setObjectName("NumpadGoBtn")
        self._go_btn.setMinimumHeight(50)
        self._go_btn.setFocusPolicy(Qt.NoFocus)
        self._go_btn.clicked.connect(self._commit)
        root.addWidget(self._go_btn)

        flow_row = QHBoxLayout()
        flow_row.setSpacing(6)
        self.continuous_btn = QPushButton("📜 Dikey Akış", self)
        self.single_btn = QPushButton("🖼️ Slayt", self)
        self.two_page_btn = QPushButton("📖 2 Sayfa", self)
        btn_css = (
            "QPushButton{background:#1E293B;color:#F8FAFC;border:1px solid #334155;border-radius:8px;"
            "font-size:12px;font-weight:700;padding:0 8px;}"
            "QPushButton:checked{background:#2563EB;border:2px solid #93C5FD;color:#FFFFFF;}"
        )
        for fb, mode_k in ((self.continuous_btn, "continuous"), (self.single_btn, "single")):
            fb.setCheckable(True)
            fb.setMinimumHeight(40)
            fb.setFocusPolicy(Qt.NoFocus)
            fb.setStyleSheet(btn_css)
            fb.clicked.connect(lambda _c=False, m=mode_k: self._pick_flow(m))
            flow_row.addWidget(fb, 1)
        self.two_page_btn.setCheckable(True)
        self.two_page_btn.setMinimumHeight(40)
        self.two_page_btn.setFocusPolicy(Qt.NoFocus)
        self.two_page_btn.setStyleSheet(btn_css)
        self.two_page_btn.clicked.connect(self._toggle_two_page)
        flow_row.addWidget(self.two_page_btn, 1)
        root.addLayout(flow_row)

        cancel_btn = QPushButton("İptal", self)
        cancel_btn.setProperty("numpadRole", "util")
        cancel_btn.setMinimumHeight(46)
        cancel_btn.setFocusPolicy(Qt.NoFocus)
        cancel_btn.clicked.connect(self.close)
        root.addWidget(cancel_btn)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    def open_for_widget(
        self,
        anchor_widget: QWidget,
        current_page_one_based: int,
        total_pages: int,
        view_mode: str = "continuous",
        two_page: bool = False,
    ) -> None:
        """Numpad penceresini hedef butonun altına/yanına kenar korumalı olarak açar."""
        self.continuous_btn.setChecked(view_mode == "continuous")
        self.single_btn.setChecked(view_mode == "single")
        self.two_page_btn.setChecked(bool(two_page))
        self._total_pages = max(1, int(total_pages))
        self._current_page = max(1, min(self._total_pages, int(current_page_one_based)))
        self._buffer = ""
        self._title_lbl.setText("Sayfaya Git (1 - {})".format(self._total_pages))
        self._refresh_display()

        self.adjustSize()
        popup_w = self.sizeHint().width()
        popup_h = self.sizeHint().height()

        host = self.parentWidget()
        if host is None:
            self.show()
            return
        margin = 20  # Faz 1 IR ölü köşe koruması
        center = host.mapFromGlobal(anchor_widget.mapToGlobal(QPoint(anchor_widget.width() // 2, anchor_widget.height() + 6)))
        target_x = center.x() - popup_w // 2
        target_y = center.y()
        target_x = max(margin, min(host.width() - popup_w - margin, target_x))
        if target_y + popup_h > host.height() - margin:
            target_y = host.height() - popup_h - margin
        target_y = max(margin, target_y)

        self.setGeometry(target_x, target_y, popup_w, popup_h)
        self.show()
        self.raise_()
        self.setFocus(Qt.OtherFocusReason)
    def _refresh_display(self) -> None:
        if self._buffer:
            self._display_lbl.setText(self._buffer)
            self._display_lbl.setStyleSheet("color: #F8FAFC;")
        else:
            self._display_lbl.setText(str(self._current_page))
            self._display_lbl.setStyleSheet("color: #94A3B8;")

    def _append_digit(self, digit: str) -> None:
        max_digits = max(4, len(str(self._total_pages)) + 1)
        if len(self._buffer) >= max_digits:
            return
        if not self._buffer and digit == "0":
            return
        self._buffer += digit
        self._refresh_display()

    def _backspace(self) -> None:
        if self._buffer:
            self._buffer = self._buffer[:-1]
            self._refresh_display()

    def _clear_buffer(self) -> None:
        self._buffer = ""
        self._refresh_display()

    def _commit(self) -> None:
        raw_text = self._buffer if self._buffer else str(self._current_page)
        try:
            page_num = int(raw_text)
        except ValueError:
            self.close()
            return

        clamped_one_based = max(1, min(self._total_pages, page_num))
        self.close()
        self.page_selected.emit(clamped_one_based - 1)

    def _pick_flow(self, mode: str) -> None:
        self.continuous_btn.setChecked(mode == "continuous")
        self.single_btn.setChecked(mode == "single")
        self.view_mode_selected.emit(mode)
        self.close()

    def _toggle_two_page(self) -> None:
        self.two_page_toggled.emit(self.two_page_btn.isChecked())
        self.close()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        text = event.text()
        if text and text.isdigit():
            self._append_digit(text)
            event.accept()
            return
        if key == Qt.Key_Backspace:
            self._backspace()
            event.accept()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._commit()
            event.accept()
            return
        if key == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super(NumpadPopup, self).keyPressEvent(event)

