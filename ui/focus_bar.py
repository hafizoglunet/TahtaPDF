# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - Odakla modu üst-orta çubuğu: [✖ Odaktan Çık] + mini soru kronometresi."""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QPushButton, QWidget

CSS = (
    "QPushButton#FocusExitBtn{background:#F59E0B;color:#111827;border:3px solid #FDE68A;border-radius:14px;"
    "font-size:17px;font-weight:800;}"
    "QPushButton#FocusExitBtn:pressed{background:#B45309;color:#fff;}"
    "QPushButton#FocusLinkBtn{background:#16A34A;color:#FFFFFF;border:2px solid #4ADE80;border-radius:12px;"
    "font-size:15px;font-weight:800;padding:0 14px;}"
    "QPushButton#FocusLinkBtn:pressed{background:#15803D;}"
    "QPushButton[ft=\"btn\"]{background:#1E293B;color:#F8FAFC;border:2px solid #475569;border-radius:12px;"
    "font-size:15px;font-weight:800;}"
    "QPushButton[ft=\"btn\"]:pressed{background:#2563EB;}"
    "QPushButton#FocusClock{background:#0F172A;color:#FDE68A;border:3px solid #F59E0B;border-radius:12px;"
    "font-size:22px;font-weight:800;}"
    "QPushButton#FocusClock[urgent=\"true\"]{background:#7F1D1D;color:#FFFFFF;border:3px solid #EF4444;}"
    "QPushButton#FocusClock[done=\"true\"]{background:#DC2626;color:#FFFFFF;border:3px solid #FCA5A5;}"
)


class FocusBar(QWidget):
    """exit_btn: Odaktan Çık. Sayaç: 1000 ms QTimer; son 10 sn kırmızı; 00:00'da 'Süre Doldu'."""
    linkClicked = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setStyleSheet(CSS)
        self.remaining = 0
        self.running = False
        self.done = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.exit_btn = QPushButton("✖ Odaktan Çık", self)
        self.exit_btn.setObjectName("FocusExitBtn")
        self.exit_btn.setFixedSize(220, 56)
        h.addWidget(self.exit_btn)
        self.link_btn = QPushButton("🌐 Bağlantıyı Aç", self)
        self.link_btn.setObjectName("FocusLinkBtn")
        self.link_btn.setFixedHeight(56)
        self.link_btn.setFocusPolicy(Qt.NoFocus)
        self.link_btn.clicked.connect(self.linkClicked)
        self.link_btn.hide()
        h.addWidget(self.link_btn)
        self.preset_btns: dict[int, QPushButton] = {}
        for sec, text in ((60, "⏱️ 1 dk"), (120, "2 dk"), (180, "3 dk")):
            b = self._btn(text, 92 if sec == 60 else 70)
            b.clicked.connect(lambda _c=False, s=sec: self.start(s))
            self.preset_btns[sec] = b
            h.addWidget(b)
        self.plus_btn = self._btn("+30 sn", 84)
        self.plus_btn.clicked.connect(lambda: self.add(30))
        h.addWidget(self.plus_btn)
        self.clock = QPushButton("", self)
        self.clock.setObjectName("FocusClock")
        self.clock.setFixedSize(190, 56)
        self.clock.setFocusPolicy(Qt.NoFocus)
        self.clock.clicked.connect(self._clock_tapped)
        self.clock.hide()
        h.addWidget(self.clock)
        self.setFixedHeight(56)
        self.adjustSize()
        self.hide()

    def _btn(self, text: str, w: int) -> QPushButton:
        b = QPushButton(text, self)
        b.setProperty("ft", "btn")
        b.setFixedSize(w, 56)
        b.setFocusPolicy(Qt.NoFocus)
        return b

    # ---------------------------------------------------------------- sayaç
    def start(self, seconds: int) -> None:
        self.remaining = int(seconds)
        self.done = False
        self.running = True
        self._timer.start()
        self._render()

    def add(self, seconds: int) -> None:
        if self.done or (not self.running and self.remaining <= 0):
            self.start(seconds)
            return
        self.remaining += int(seconds)
        if not self.running:
            self.running = True
            self._timer.start()
        self._render()

    def _tick(self) -> None:
        if not self.running:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self.remaining = 0
            self.running = False
            self.done = True
            self._timer.stop()
        self._render()

    def _clock_tapped(self) -> None:
        """Çalışırken dokun = duraklat; duraklatılmışken/doldu dokun = sıfırla ve gizle."""
        if self.running:
            self.running = False
            self._timer.stop()
            self._render()
        else:
            self.reset()

    def set_has_link(self, has_link: bool) -> None:
        self.link_btn.setVisible(bool(has_link))
        self.adjustSize()

    def reset(self) -> None:
        self._timer.stop()
        self.running = False
        self.done = False
        self.remaining = 0
        self.clock.hide()
        self.link_btn.hide()
        self.adjustSize()

    def _render(self) -> None:
        m, s = divmod(max(0, self.remaining), 60)
        if self.done:
            self.clock.setText("⏰ Süre Doldu!")
        else:
            self.clock.setText("%02d:%02d%s" % (m, s, "" if self.running else "  ⏸"))
        self.clock.setProperty("urgent", "true" if (self.running and 0 < self.remaining <= 10) else "false")
        self.clock.setProperty("done", "true" if self.done else "false")
        self.clock.style().unpolish(self.clock)
        self.clock.style().polish(self.clock)
        self.clock.show()
        self.adjustSize()

    def hideEvent(self, e) -> None:  # noqa: N802
        """Odaktan çıkınca sayaç otomatik kapanır."""
        self.reset()
        super().hideEvent(e)
