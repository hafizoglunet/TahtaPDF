# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - Dosya ▾, Silgi ▾, Sığdır ▾ ve Odakla ▾ mini ayar kutuları (pencere içi child overlay, metin giriş kutusu yok)."""
from __future__ import annotations

import os
from typing import Sequence

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

POPUP_CSS = (
    "QFrame#QuickPopup{background:#0F172A;border:2px solid #475569;border-radius:16px;}"
    "QLabel#QuickTitle{color:#F8FAFC;font-size:16px;font-weight:800;}"
    "QLabel#QuickSub{color:#94A3B8;font-size:11px;font-weight:700;}"
    "QPushButton[qp=\"card\"]{background:#1E293B;color:#F8FAFC;border:2px solid #334155;border-radius:10px;"
    "font-size:14px;font-weight:700;min-height:48px;padding:0 12px;text-align:left;}"
    "QPushButton[qp=\"card\"]:checked{background:#2563EB;border:2px solid #93C5FD;color:#FFFFFF;}"
    "QPushButton[qp=\"card\"]:disabled{background:#151F32;color:#64748B;border-color:#1E293B;}"
    "QPushButton[qp=\"recent\"]{background:#151F32;color:#E2E8F0;border:1px solid #334155;border-radius:8px;"
    "font-size:13px;font-weight:600;min-height:42px;padding:0 10px;text-align:left;}"
    "QPushButton[qp=\"recent\"]:pressed{background:#2563EB;color:#FFFFFF;}"
    "QPushButton[qp=\"danger\"]{background:#B91C1C;color:#FFFFFF;border:2px solid #FCA5A5;border-radius:10px;"
    "font-size:15px;font-weight:800;min-height:54px;}"
    "QPushButton[qp=\"danger\"]:pressed{background:#7F1D1D;}"
    "QPushButton#QuickClose{background:#1E293B;color:#F8FAFC;border:1px solid #334155;border-radius:8px;"
    "font-size:16px;font-weight:800;}"
)

ERASER_SIZES = {"normal": 20.0, "wide": 44.0}


def _head(frame: QFrame, title: str) -> QVBoxLayout:
    v = QVBoxLayout(frame)
    v.setContentsMargins(14, 12, 14, 14)
    v.setSpacing(8)
    h = QHBoxLayout()
    lb = QLabel(title, frame)
    lb.setObjectName("QuickTitle")
    h.addWidget(lb, 1)
    x = QPushButton("✕", frame)
    x.setObjectName("QuickClose")
    x.setFixedSize(40, 40)
    x.setFocusPolicy(Qt.NoFocus)
    x.clicked.connect(frame.hide)
    h.addWidget(x)
    v.addLayout(h)
    return v


def _card(parent: QWidget, text: str, checkable: bool = True, role: str = "card") -> QPushButton:
    b = QPushButton(text, parent)
    b.setProperty("qp", role)
    b.setCheckable(checkable)
    b.setFocusPolicy(Qt.NoFocus)
    return b


class FileMenuPopup(QFrame):
    """Üst şeritteki Dosya ▾ dokunmatik açılır menüsü (Aç, Kaydet, Farklı Kaydet, Yazdır, Son Dosyalar)."""

    openRequested = pyqtSignal()
    saveRequested = pyqtSignal()
    saveAsRequested = pyqtSignal()
    printRequested = pyqtSignal()
    recentSelected = pyqtSignal(str)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("QuickPopup")
        self.setStyleSheet(POPUP_CSS)
        v = _head(self, "Dosya")

        self.open_btn = _card(self, "📂  Aç (PDF, EPUB, Görsel...)", False)
        self.save_btn = _card(self, "💾  Kaydet (_Cozumlu.pdf)", False)
        self.save_as_btn = _card(self, "📑  Farklı Kaydet...", False)
        self.print_btn = _card(self, "🖨️  Yazdır (Çizimlerle Birlikte)", False)

        self.open_btn.clicked.connect(lambda: (self.hide(), self.openRequested.emit()))
        self.save_btn.clicked.connect(lambda: (self.hide(), self.saveRequested.emit()))
        self.save_as_btn.clicked.connect(lambda: (self.hide(), self.saveAsRequested.emit()))
        self.print_btn.clicked.connect(lambda: (self.hide(), self.printRequested.emit()))

        for b in (self.open_btn, self.save_btn, self.save_as_btn, self.print_btn):
            v.addWidget(b)

        self._rec_title = QLabel("Son Dosyalar", self)
        self._rec_title.setObjectName("QuickSub")
        v.addWidget(self._rec_title)

        self._rec_box = QWidget(self)
        self._rec_lay = QVBoxLayout(self._rec_box)
        self._rec_lay.setContentsMargins(0, 0, 0, 0)
        self._rec_lay.setSpacing(6)
        v.addWidget(self._rec_box)
        self.recent_btns: list[QPushButton] = []

        self.setFixedWidth(360)
        self.hide()

    def open_for(self, has_doc: bool, recent_items: Sequence[dict]) -> None:
        for b in (self.save_btn, self.save_as_btn, self.print_btn):
            b.setEnabled(bool(has_doc))
        for b in self.recent_btns:
            b.setParent(None)
            b.deleteLater()
        self.recent_btns.clear()

        valid = [it for it in (recent_items or []) if isinstance(it, dict) and it.get("path")][:5]
        if not valid:
            self._rec_title.hide()
            self._rec_box.hide()
        else:
            self._rec_title.show()
            self._rec_box.show()
            for it in valid:
                path = str(it["path"])
                name = os.path.basename(path)
                if len(name) > 34:
                    name = name[:31] + "..."
                lp = int(it.get("last_page", 1))
                pgs = int(it.get("pages", 0))
                meta = f" (S.{lp}/{pgs})" if pgs > 0 else f" (S.{lp})"
                rb = _card(self._rec_box, f"📄 {name}{meta}", False, role="recent")
                rb.setToolTip(path)
                rb.clicked.connect(lambda _c=False, p=path: (self.hide(), self.recentSelected.emit(p)))
                self._rec_lay.addWidget(rb)
                self.recent_btns.append(rb)
        self.adjustSize()
        self.show()
        self.raise_()


class EraserPopup(QFrame):
    """Normal / Geniş silgi + tek dokunuşla sayfa temizleme (tek Geri Al ile geri gelir)."""
    sizeChanged = pyqtSignal(str)
    clearPageRequested = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("QuickPopup")
        self.setStyleSheet(POPUP_CSS)
        self.size_key = "normal"
        v = _head(self, "Silgi Ayarları")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.normal_btn = _card(self, "Normal Silgi", True)
        self.wide_btn = _card(self, "Geniş Silgi", True)
        for k, b in (("normal", self.normal_btn), ("wide", self.wide_btn)):
            b.clicked.connect(lambda _c=False, key=k: self.set_size(key, True))
            row.addWidget(b, 1)
        v.addLayout(row)
        self.clear_btn = _card(self, "🧹 Bu Sayfadaki Çizimleri Temizle", False, "danger")
        self.clear_btn.clicked.connect(self.clearPageRequested)
        v.addWidget(self.clear_btn)
        self.setFixedWidth(380)
        self.set_size("normal", False)
        self.hide()

    def set_size(self, key: str, emit: bool = False) -> None:
        self.size_key = key if key in ERASER_SIZES else "normal"
        self.normal_btn.setChecked(self.size_key == "normal")
        self.wide_btn.setChecked(self.size_key == "wide")
        if emit:
            self.sizeChanged.emit(self.size_key)

    def open_for(self, size_key: str) -> None:
        self.set_size(size_key, False)
        self.adjustSize()
        self.show()
        self.raise_()


class ViewPopup(QFrame):
    """Sayfa Düzeni (Tek / 2 Sayfa Yan Yana + Kapak) + Akış + Sığdırma + Sıcak/Koyu Kağıt + Spot Işığı + Yer İmi."""
    viewModeRequested = pyqtSignal(str)
    twoPageToggled = pyqtSignal(bool)
    coverModeToggled = pyqtSignal(bool)
    fitRequested = pyqtSignal(str)
    warmToggled = pyqtSignal(bool)
    darkPaperToggled = pyqtSignal(bool)
    spotlightToggled = pyqtSignal(bool)
    bookmarkToggled = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("QuickPopup")
        self.setStyleSheet(POPUP_CSS)
        v = _head(self, "Görünüm & Sınıf Araçları")

        sub_cols = QLabel("Sayfa Düzeni (Tek / Çift Sayfa)", self)
        sub_cols.setObjectName("QuickSub")
        v.addWidget(sub_cols)
        col_row = QHBoxLayout()
        col_row.setSpacing(8)
        self.one_page_btn = _card(self, "📄 Tek Sayfa", True)
        self.two_page_btn = _card(self, "📖 2 Sayfa Yan Yana", True)
        self.one_page_btn.clicked.connect(lambda: self.twoPageToggled.emit(False))
        self.two_page_btn.clicked.connect(lambda: self.twoPageToggled.emit(True))
        col_row.addWidget(self.one_page_btn, 1)
        col_row.addWidget(self.two_page_btn, 1)
        v.addLayout(col_row)

        self.cover_btn = _card(self, "📕 İlk Sayfa Tek Kapak (1 | 2-3)", True)
        self.cover_btn.clicked.connect(lambda: self.coverModeToggled.emit(self.cover_btn.isChecked()))
        v.addWidget(self.cover_btn)

        sub_flow = QLabel("Sayfa Geçiş Modu", self)
        sub_flow.setObjectName("QuickSub")
        v.addWidget(sub_flow)
        flow_row = QHBoxLayout()
        flow_row.setSpacing(8)
        self.continuous_btn = _card(self, "📜 Kesintisiz Dikey", True)
        self.single_btn = _card(self, "🖼️ Tek Satır (Slayt)", True)
        self.continuous_btn.clicked.connect(lambda: self.viewModeRequested.emit("continuous"))
        self.single_btn.clicked.connect(lambda: self.viewModeRequested.emit("single"))
        flow_row.addWidget(self.continuous_btn, 1)
        flow_row.addWidget(self.single_btn, 1)
        v.addLayout(flow_row)

        sub_fit = QLabel("Yakınlaştırma & Göz Koruma", self)
        sub_fit.setObjectName("QuickSub")
        v.addWidget(sub_fit)
        fit_row = QHBoxLayout()
        fit_row.setSpacing(8)
        self.width_btn = _card(self, "↔ Genişliğe Sığdır", True)
        self.page_btn = _card(self, "▢ Tam Sayfa", True)
        self.width_btn.clicked.connect(lambda: self.fitRequested.emit("width"))
        self.page_btn.clicked.connect(lambda: self.fitRequested.emit("page"))
        fit_row.addWidget(self.width_btn, 1)
        fit_row.addWidget(self.page_btn, 1)
        v.addLayout(fit_row)

        eye_row = QHBoxLayout()
        eye_row.setSpacing(8)
        self.warm_btn = _card(self, "📜 Sıcak Kağıt", True)
        self.dark_paper_btn = _card(self, "🌙 Koyu Kağıt", True)
        self.warm_btn.clicked.connect(lambda: self.warmToggled.emit(self.warm_btn.isChecked()))
        self.dark_paper_btn.clicked.connect(lambda: self.darkPaperToggled.emit(self.dark_paper_btn.isChecked()))
        eye_row.addWidget(self.warm_btn, 1)
        eye_row.addWidget(self.dark_paper_btn, 1)
        v.addLayout(eye_row)

        sub_geo = QLabel("Spot Işığı & Yer İmi", self)
        sub_geo.setObjectName("QuickSub")
        v.addWidget(sub_geo)
        self.spotlight_btn = _card(self, "🔦 Spot Işığı (Fener)", True)
        self.spotlight_btn.clicked.connect(lambda: self.spotlightToggled.emit(self.spotlight_btn.isChecked()))
        v.addWidget(self.spotlight_btn)

        self.bookmark_btn = _card(self, "⭐ Bu Sayfayı Yıldızla (Yer İmi)", True)
        self.bookmark_btn.clicked.connect(lambda: self.bookmarkToggled.emit())
        v.addWidget(self.bookmark_btn)

        self.setFixedWidth(420)
        self.hide()

    def open_for(
        self,
        fit_mode: str,
        warm: bool,
        view_mode: str = "continuous",
        two_page: bool = False,
        cover_page: bool = False,
        dark_paper: bool = False,
        spotlight_on: bool = False,
        bookmarked: bool = False,
    ) -> None:
        self.one_page_btn.setChecked(not two_page)
        self.two_page_btn.setChecked(bool(two_page))
        self.cover_btn.setChecked(bool(cover_page))
        self.continuous_btn.setChecked(view_mode == "continuous")
        self.single_btn.setChecked(view_mode == "single")
        self.width_btn.setChecked(fit_mode == "width")
        self.page_btn.setChecked(fit_mode == "page")
        self.warm_btn.setChecked(bool(warm))
        self.dark_paper_btn.setChecked(bool(dark_paper))
        self.spotlight_btn.setChecked(bool(spotlight_on))
        self.bookmark_btn.setChecked(bool(bookmarked))
        self.bookmark_btn.setText("★ Sayfa Yıldızlı (Kaldır)" if bookmarked else "⭐ Bu Sayfayı Yıldızla (Yer İmi)")
        self.adjustSize()
        self.show()
        self.raise_()


FOCUS_MODES = (
    ("ask", "✨ Bölge Seçince Sor (Varsayılan)"),
    ("zoom", "🔍 Doğrudan Büyüt"),
    ("capture", "📋 Doğrudan Metni Al"),
    ("patch", "✏️ Doğrudan Metni Düzenle"),
)


class FocusModePopup(QFrame):
    """Odakla ▾ ikinci dokunuşta açılan hızlı bölge seçim modu ve Spot Işığı kutusu."""
    modeSelected = pyqtSignal(str)
    spotlightToggled = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("QuickPopup")
        self.setStyleSheet(POPUP_CSS)
        self.mode_key = "ask"
        v = _head(self, "Odakla & Akıllı Bölge Modu")
        sub = QLabel("Çerçeve çizildiğinde yapılacak işlem:", self)
        sub.setObjectName("QuickSub")
        v.addWidget(sub)
        self.mode_btns: dict[str, QPushButton] = {}
        for key, title in FOCUS_MODES:
            b = _card(self, title, True)
            b.clicked.connect(lambda _c=False, k=key: self.set_mode(k, True))
            self.mode_btns[key] = b
            v.addWidget(b)
        self.spotlight_btn = _card(self, "🔦 Spot Işığı (Fener)", True)
        self.spotlight_btn.clicked.connect(lambda: (self.hide(), self.spotlightToggled.emit()))
        v.addWidget(self.spotlight_btn)
        self.setFixedWidth(380)
        self.set_mode("ask", False)
        self.hide()

    def set_mode(self, key: str, emit: bool = False) -> None:
        valid = {k for k, _ in FOCUS_MODES}
        self.mode_key = key if key in valid else "ask"
        for k, b in self.mode_btns.items():
            b.setChecked(k == self.mode_key)
        if emit:
            self.modeSelected.emit(self.mode_key)

    def open_for(self, key: str, spotlight_on: bool = False) -> None:
        self.set_mode(key, False)
        self.spotlight_btn.setChecked(bool(spotlight_on))
        self.adjustSize()
        self.show()
        self.raise_()
