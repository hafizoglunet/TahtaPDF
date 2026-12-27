# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - 58 px Duyarlı (Responsive) Öğretmen Şeridi (4 mantıksal grup, 3+1 kademeli çakışma önleyici)."""
from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from ui.icons import get_hl_icon, get_toggle_icon
from ui.theme import PEN_COLORS, ensure_app_fonts

BAR_HEIGHT = 58
SAFE_MARGIN = 16       # Faz 1 IR ölü köşe koruması
TOUCH = 44             # minimum dokunma hedefi
TIER_A_MIN = 1460      # Kademe A: Simge + Metin (geniş ekran / 4K / Full HD %100-%125)
COMPACT_BELOW = 1180   # Kademe B -> C sınırı: Full HD %150 (1280 px) Kademe B'de yazılı kalır
DOT = 22               # varsayılan renk noktası çapı


def dpr_of(w: QWidget) -> float:
    try:
        wd = float(w.devicePixelRatioF()) if hasattr(w, "devicePixelRatioF") else float(w.devicePixelRatio())
        wh = w.window().windowHandle() if w.window() is not None else None
        sd = float(wh.devicePixelRatio()) if wh is not None else 1.0
        app = QGuiApplication.instance()
        ad = float(app.devicePixelRatio()) if app is not None else 1.0
        return max(1.0, wd, sd, ad)
    except Exception:
        return 1.0


class ColorDot(QPushButton):
    """Dairesel hızlı renk noktası. Kademeye göre çapı (22 px / 18 px) dinamik ölçeklenir."""

    def __init__(self, hexcolor: str, tip: str, parent: Optional[QWidget] = None,
                 size: tuple[int, int] = (30, 46), dot_px: int = DOT) -> None:
        super().__init__(parent)
        self._hex = hexcolor
        self._dot_px = max(12, min(int(dot_px), min(size) - 4))
        self.setCheckable(True)
        self.setFixedSize(*size)
        self.setToolTip(tip)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFlat(True)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")

    def set_dot_metrics(self, dot_px: int, cell_w: int, cell_h: int) -> None:
        self._dot_px = max(12, min(int(dot_px), min(cell_w, cell_h) - 3))
        self.setFixedSize(int(cell_w), int(cell_h))
        self.update()

    def set_color(self, hexcolor: str, tip: str = "") -> None:
        self._hex = hexcolor
        if tip:
            self.setToolTip(tip)
        self.update()

    @property
    def color_hex(self) -> str:
        return self._hex

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        d_px = float(self._dot_px)
        r = d_px / 2.0
        if self.isChecked():
            p.setPen(QPen(QColor("#FFFFFF"), 2.0))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(cx - r - 1.0, cy - r - 1.0, d_px + 2.0, d_px + 2.0))
            r -= 2.6
        col = QColor(self._hex)
        if col.lightness() < 55:
            p.setPen(QPen(QColor("#CBD5E1"), 1.8))
            r -= 1.0
        elif col.lightness() > 235:
            p.setPen(QPen(QColor("#94A3B8"), 1.8))
            r -= 1.0
        else:
            p.setPen(Qt.NoPen)
        r = max(3.0, r)
        p.setBrush(col)
        p.drawEllipse(QRectF(cx - r, cy - r, 2.0 * r, 2.0 * r))


# Kademe tanımları: (ad, icon_px, font_px, pad_v, pad_h, spacing, margin_h, dot_px, dot_w, btn_h, nav_w, page_min_w, page_pad_h, page_font_px, pres_font_px, pres_pad_h, icon_only_secondary)
_TIER_SPECS = (
    # Kademe A (width >= 1460 px: Full HD %100/%125, 4K %150): Simge + Metin, 20px ikon, 12px font, 22px nokta
    ("A", 20, 12, 5, 6, 4, 10, 22, 26, 46, 36, 80, 8, 14, 13, 10, False),
    # Kademe B (1180 <= width < 1460 px: Full HD %150 = 1280 px): Simge + Metin, 16px ikon, 11px font, padding 4px 4px, spacing 2px, 18px nokta
    ("B", 16, 11, 4, 4, 2, 6, 18, 21, 44, 29, 60, 5, 13, 12, 7, False),
    # Kademe C (width < 1180 px: %175-%200 = 960 px veya yarım ekran): ikincil araçlar sadece simge; Sunum ve < 1 / N > yazılı
    ("C", 18, 11, 4, 4, 2, 6, 18, 21, 42, 29, 58, 5, 12, 12, 8, True),
    # Kademe D (ultra dar pencere emniyet kademesi): sıfır çakışma garantisi
    ("D", 15, 11, 2, 2, 2, 4, 14, 17, 38, 24, 46, 4, 11, 11, 6, True),
)


class TopBar(QFrame):
    fileMenuClicked = pyqtSignal()
    openClicked = pyqtSignal()
    saveClicked = pyqtSignal()
    pagesClicked = pyqtSignal()
    prevClicked = pyqtSignal()
    nextClicked = pyqtSignal()
    pageNumClicked = pyqtSignal()
    fitClicked = pyqtSignal()
    zoomInClicked = pyqtSignal()
    zoomOutClicked = pyqtSignal()
    twoPageClicked = pyqtSignal()
    toolSelected = pyqtSignal(str)       # pan | pen | hl | eraser
    colorSelected = pyqtSignal(str)      # red | blue | yellow | black
    undoClicked = pyqtSignal()
    redoClicked = pyqtSignal()
    focusClicked = pyqtSignal()
    blankClicked = pyqtSignal()
    whiteboardClicked = pyqtSignal()
    presentClicked = pyqtSignal()
    aboutClicked = pyqtSignal()
    curtainClicked = pyqtSignal()
    spotlightClicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        ensure_app_fonts()
        self.setObjectName("TopBar")
        self.setFixedHeight(BAR_HEIGHT)
        self._labelled: list[QToolButton] = []
        self._secondary_labelled: list[QToolButton] = []
        self._btn_meta: list[tuple[QToolButton, str, str]] = []
        self._dividers: list[QFrame] = []
        self._compact = False
        self._tier = ""
        self._last_qss = ""
        self._icon_px = 20
        self._last_dpr = 1.0
        self._hl_hex = "#FACC15"
        self._fit_width_mode = False
        self._tools: dict[str, QToolButton] = {}
        self._dots: dict[str, ColorDot] = {}

        lay = QHBoxLayout(self)
        lay.setContentsMargins(SAFE_MARGIN, 0, SAFE_MARGIN, 0)
        lay.setSpacing(6)
        self._main_lay = lay

        # 1) Dosya & Düzen
        self.file_btn = self._btn(
            lay, "Dosya ▾", "open", self.fileMenuClicked,
            tip="Dosya Menüsü (Aç, Kaydet, Farklı Kaydet, Yazdır, Son Dosyalar)",
        )
        self._pages = self._btn(lay, "Sayfa", "pages", self.pagesClicked)
        self._sep(lay)
        # 2) Hızlı Gezinme
        self._prev = self._btn(lay, "", "prev", self.prevClicked, tip="Önceki sayfa")
        self.page_btn = QPushButton("– / –", self)
        self.page_btn.setObjectName("PageIndicatorBtn")
        self.page_btn.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.page_btn.setFocusPolicy(Qt.NoFocus)
        self.page_btn.setToolTip("Sayfaya git")
        self.page_btn.clicked.connect(self.pageNumClicked)
        lay.addWidget(self.page_btn)
        self._next = self._btn(lay, "", "next", self.nextClicked, tip="Sonraki sayfa")
        self._fit = self._btn(lay, "Sığdır ▾", "fit_width", self.fitClicked)

        # Altlı üstlü kompakt [ + / - ] yakınlaştırma bloğu (Sığdır ▾ ile 2 Sayfa arasında)
        self.zoom_stack = QFrame(self)
        self.zoom_stack.setObjectName("ZoomStack")
        self._zoom_icon_px = 14
        z_lay = QVBoxLayout(self.zoom_stack)
        z_lay.setContentsMargins(1, 1, 1, 1)
        z_lay.setSpacing(0)
        self.zoom_in_btn = QToolButton(self.zoom_stack)
        self.zoom_in_btn.setObjectName("ZoomInBtn")
        self.zoom_in_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.zoom_in_btn.setFocusPolicy(Qt.NoFocus)
        self.zoom_in_btn.setToolTip("Yakınlaştır (+)")
        self.zoom_in_btn.setAutoRepeat(True)
        self.zoom_in_btn.setAutoRepeatDelay(320)
        self.zoom_in_btn.setAutoRepeatInterval(110)
        self.zoom_in_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.zoom_in_btn.clicked.connect(lambda _c=False: self.zoomInClicked.emit())

        self._zoom_div = QFrame(self.zoom_stack)
        self._zoom_div.setObjectName("ZoomStackDivider")
        self._zoom_div.setFixedHeight(1)

        self.zoom_out_btn = QToolButton(self.zoom_stack)
        self.zoom_out_btn.setObjectName("ZoomOutBtn")
        self.zoom_out_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.zoom_out_btn.setFocusPolicy(Qt.NoFocus)
        self.zoom_out_btn.setToolTip("Uzaklaştır (-)")
        self.zoom_out_btn.setAutoRepeat(True)
        self.zoom_out_btn.setAutoRepeatDelay(320)
        self.zoom_out_btn.setAutoRepeatInterval(110)
        self.zoom_out_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.zoom_out_btn.clicked.connect(lambda _c=False: self.zoomOutClicked.emit())

        z_lay.addWidget(self.zoom_in_btn, 1)
        z_lay.addWidget(self._zoom_div)
        z_lay.addWidget(self.zoom_out_btn, 1)
        lay.addWidget(self.zoom_stack)

        self.two_page_btn = self._btn(
            lay, "2 Sayfa", "two_page", self.twoPageClicked,
            checkable=True, role="tool", tip="2 Sayfa Yan Yana (Çift Sayfa Görünümü)",
        )
        self._sep(lay)
        # 3) Ders Araçları
        self._tool(lay, "pan", "Kaydır", "hand")
        self._tool(lay, "pen", "Kalem ▾", "pen")
        self._color_capsule = QFrame(self)
        self._color_capsule.setObjectName("ColorCapsule")
        self._cap_lay = QHBoxLayout(self._color_capsule)
        self._cap_lay.setContentsMargins(5, 0, 5, 0)
        self._cap_lay.setSpacing(0)
        for key, (hexc, tip) in PEN_COLORS.items():
            d = ColorDot(hexc, tip, self._color_capsule)
            d.clicked.connect(lambda _c=False, k=key: self.colorSelected.emit(k))
            self._dots[key] = d
            self._cap_lay.addWidget(d)
        lay.addWidget(self._color_capsule)
        self._tool(lay, "hl", "Fosforlu ▾", "highlighter")
        self._undo = self._btn(lay, "Geri", "undo", self.undoClicked, tip="Geri Al (Ctrl+Z)")
        self._redo = self._btn(lay, "İleri", "redo", self.redoClicked, tip="İleri Al (Ctrl+Y)")
        self._tool(lay, "eraser", "Silgi ▾", "eraser")
        self.focus_btn = self._btn(lay, "Odakla ▾", "focus", self.focusClicked, checkable=True, role="tool")
        self._blank = self._btn(lay, "Boş+", "blank_page", self.blankClicked, tip="PDF içine boş sayfa ekle")
        self.board_btn = self._btn(
            lay, "Tahta", "whiteboard", self.whiteboardClicked,
            checkable=True, role="tool", tip="Boş Tahta (Beyaz / Yeşil / Kareli) — PDF'ten çıkmadan",
        )
        self.curtain_btn = self._btn(lay, "Perde", "curtain", self.curtainClicked, checkable=True, role="tool")
        self.spotlight_btn = self._btn(
            lay, "Spot", "spotlight", self.spotlightClicked,
            checkable=True, role="tool", tip="Spot Işığı (Fener) — Odak aydınlatma",
        )
        lay.addStretch(1)
        # 4) Sunum & Bilgi
        self._sep(lay)
        self._present = self._btn(lay, "Sunum", "present", self.presentClicked, icon_color="#FFFFFF",
                                  tip="Sunum (F5)", primary_keep_text=True)
        self._present.setObjectName("PresentBtn")
        self._about = self._btn(lay, "Bilgi", "info", self.aboutClicked, tip="Hakkında")
        self._about.setObjectName("AboutBtn")
        self._update_badge_ver = ""

        self._can_undo = False
        self._can_redo = False
        self._last_has_doc: Optional[bool] = None
        self._apply_responsive_layout(force=True)
        self.sync("pan", "red", False, -1, 0)
        self.set_hl_color("#FACC15")

    @property
    def current_tier(self) -> str:
        return self._tier

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Üst şerit Kademe A'dayken ana pencerenin 1280/960 px dar kademelere küçülmesini engellemez."""
        return QSize(320, BAR_HEIGHT)

    # ---------------------------------------------------------------- yardımcılar
    def _btn(self, lay: QHBoxLayout, text: str, icon: str, sig: pyqtSignal, checkable: bool = False,
             role: str = "action", icon_color: str = "#F8FAFC", tip: str = "",
             primary_keep_text: bool = False) -> QToolButton:
        b = QToolButton(self)
        b.setProperty("barRole", role)
        b.setText(text)
        b.setCheckable(checkable)
        b.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        b.setIcon(get_toggle_icon(icon, icon_color, "#FFFFFF", self._icon_px, dpr_of(self)))
        b.setIconSize(QSize(self._icon_px, self._icon_px))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon if text else Qt.ToolButtonIconOnly)
        b.setFocusPolicy(Qt.NoFocus)
        b.setToolTip(tip or text)
        b.clicked.connect(lambda _c=False: sig.emit())
        self._btn_meta.append((b, icon, icon_color))
        if text:
            self._labelled.append(b)
            if not primary_keep_text:
                self._secondary_labelled.append(b)
        lay.addWidget(b)
        return b

    def _tool(self, lay: QHBoxLayout, key: str, text: str, icon: str) -> None:
        b = self._btn(lay, text, icon, self.toolSelected, checkable=True, role="tool")
        b.clicked.disconnect()
        b.clicked.connect(lambda _c=False, k=key: self.toolSelected.emit(k))
        self._tools[key] = b

    def _sep(self, lay: QHBoxLayout) -> None:
        s = QFrame(self)
        s.setObjectName("TopBarDivider")
        s.setFixedSize(2, BAR_HEIGHT)
        self._dividers.append(s)
        lay.addWidget(s)

    def _refresh_icons(self) -> None:
        d = dpr_of(self)
        self._last_dpr = d
        isz = self._icon_px
        for b, icon_name, icon_color in self._btn_meta:
            if b is self._tools.get("hl"):
                b.setIcon(get_hl_icon(self._hl_hex, icon_color, "#FFFFFF", isz, d))
            elif b is self._fit:
                fit_icon = "fit_page" if self._fit_width_mode else "fit_width"
                b.setIcon(get_toggle_icon(fit_icon, icon_color, "#FFFFFF", isz, d))
            else:
                b.setIcon(get_toggle_icon(icon_name, icon_color, "#FFFFFF", isz, d))
            b.setIconSize(QSize(isz, isz))
        z_isz = self._zoom_icon_px
        self.zoom_in_btn.setIcon(get_toggle_icon("plus", "#F8FAFC", "#FFFFFF", z_isz, d))
        self.zoom_in_btn.setIconSize(QSize(z_isz, z_isz))
        self.zoom_out_btn.setIcon(get_toggle_icon("minus", "#F8FAFC", "#FFFFFF", z_isz, d))
        self.zoom_out_btn.setIconSize(QSize(z_isz, z_isz))

    def _apply_tier_spec(self, spec: tuple) -> None:
        (tier_name, icon_px, font_px, pad_v, pad_h, spacing, margin_h,
         dot_px, dot_w, btn_h, nav_w, page_min_w, page_pad_h, page_font_px,
         pres_font_px, pres_pad_h, icon_only_sec) = spec

        self._tier = tier_name
        self._compact = bool(icon_only_sec)
        need_icons = (icon_px != self._icon_px) or (abs(dpr_of(self) - self._last_dpr) > 0.01)
        self._icon_px = icon_px

        self._main_lay.setContentsMargins(margin_h, 0, margin_h, 0)
        self._main_lay.setSpacing(spacing)

        cap_m = 5 if tier_name == "A" else (3 if tier_name == "B" else 2)
        self._cap_lay.setContentsMargins(cap_m, 0, cap_m, 0)
        self._color_capsule.setFixedHeight(btn_h)
        for d in self._dots.values():
            d.set_dot_metrics(dot_px, dot_w, btn_h)

        sec_style = Qt.ToolButtonIconOnly if icon_only_sec else Qt.ToolButtonTextUnderIcon
        for b in self._secondary_labelled:
            b.setToolButtonStyle(sec_style)
            b.setMinimumSize(0, btn_h)
            b.setFixedHeight(btn_h)

        for nav_b in (self._prev, self._next):
            nav_b.setMinimumSize(nav_w, btn_h)
            nav_b.setFixedHeight(btn_h)

        zoom_w = 34 if tier_name == "A" else (28 if tier_name == "B" else (27 if tier_name == "C" else 23))
        z_isz = 14 if tier_name == "A" else (13 if tier_name in ("B", "C") else 11)
        if z_isz != self._zoom_icon_px:
            self._zoom_icon_px = z_isz
            need_icons = True
        self.zoom_stack.setFixedSize(zoom_w, btn_h)
        top_half_h = max(12, (btn_h - 3) // 2)
        bot_half_h = max(12, (btn_h - 3) - top_half_h)
        self.zoom_in_btn.setFixedHeight(top_half_h)
        self.zoom_out_btn.setFixedHeight(bot_half_h)

        # Sunum düğmesi Kademe A, B ve C'de her zaman yazılı kalır
        self._present.setToolButtonStyle(
            Qt.ToolButtonTextBesideIcon if icon_only_sec else Qt.ToolButtonTextUnderIcon
        )
        self._present.setMinimumSize(0, btn_h)
        self._present.setFixedHeight(btn_h)

        # < 1 / N > sayfa göstergesi her kademede yazılı kalır
        self.page_btn.setMinimumSize(page_min_w, btn_h)
        self.page_btn.setFixedHeight(btn_h)

        # Tüm QSS kurallarında yalnızca kontrollü tam sayı 'px' font boyutu kullanılır (çifte ölçeklenmeyi %100 önler)
        qss = (
            f"QFrame#TopBar QToolButton[barRole=\"action\"],"
            f"QFrame#TopBar QToolButton[barRole=\"tool\"] {{"
            f"  font-size: {font_px}px; padding: {pad_v}px {pad_h}px;"
            f"}}"
            f"QFrame#TopBar QToolButton#PresentBtn {{"
            f"  font-size: {pres_font_px}px; padding: {pad_v}px {pres_pad_h}px;"
            f"}}"
            f"QFrame#TopBar QPushButton#PageIndicatorBtn {{"
            f"  min-width: {page_min_w}px; padding: 0 {page_pad_h}px; font-size: {page_font_px}px;"
            f"}}"
        )
        if qss != self._last_qss:
            self._last_qss = qss
            self.setStyleSheet(qss)

        if need_icons:
            self._refresh_icons()
        else:
            for b, _in, _ic in self._btn_meta:
                b.setIconSize(QSize(icon_px, icon_px))
            self.zoom_in_btn.setIconSize(QSize(self._zoom_icon_px, self._zoom_icon_px))
            self.zoom_out_btn.setIconSize(QSize(self._zoom_icon_px, self._zoom_icon_px))

    def _apply_responsive_layout(self, force: bool = False) -> None:
        """Anlık genişliğe göre A/B/C kademesini seçer; minimumSize().width() > width() ise otomatik alt kademeye iner."""
        w = self.width()
        if w <= 0:
            start_idx = 0
        elif w >= TIER_A_MIN:
            start_idx = 0
        elif w >= COMPACT_BELOW:
            start_idx = 1
        else:
            start_idx = 2

        dpr_changed = abs(dpr_of(self) - self._last_dpr) > 0.01
        for idx in range(start_idx, len(_TIER_SPECS)):
            spec = _TIER_SPECS[idx]
            if force or dpr_changed or self._tier != spec[0]:
                self._apply_tier_spec(spec)
                dpr_changed = False
            self._main_lay.invalidate()
            self._main_lay.activate()
            if w <= 0 or self._main_lay.minimumSize().width() <= w:
                break
            force = True

    def set_compact(self, compact: bool) -> None:
        spec = _TIER_SPECS[2 if compact else 0]
        self._apply_tier_spec(spec)
        self._main_lay.invalidate()
        self._main_lay.activate()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._apply_responsive_layout()

    # ---------------------------------------------------------------- durum
    def sync(
        self,
        tool: str,
        color: str,
        focus_on: bool,
        page: int,
        total: int,
        spread: Optional[tuple] = None,
        two_page: Optional[bool] = None,
    ) -> None:
        # Aynı anda yalnızca TEK araç mavi; yalnızca değişen butonları güncelle (gereksiz repaint yok).
        for k, b in self._tools.items():
            want = (k == tool and not focus_on)
            if b.isChecked() != want:
                b.setChecked(want)
        for k, d in self._dots.items():
            want = (k == color)
            if d.isChecked() != want:
                d.setChecked(want)
                d.update()
        if self.focus_btn.isChecked() != bool(focus_on):
            self.focus_btn.setChecked(bool(focus_on))
        if two_page is not None and self.two_page_btn.isChecked() != bool(two_page):
            self.two_page_btn.setChecked(bool(two_page))
        self.set_page(page, total, spread=spread)

    def set_page(self, page: int, total: int, spread: Optional[tuple] = None) -> None:
        if total <= 0:
            new_txt = "– / –"
        elif spread is not None and len(spread) == 2:
            new_txt = "%d-%d / %d" % (spread[0] + 1, spread[1] + 1, total)
        else:
            new_txt = "%d / %d" % (page + 1, total)
        old_txt = self.page_btn.text()
        if new_txt != old_txt:
            self.page_btn.setText(new_txt)
        has = total > 0
        if has != self._last_has_doc:
            self._last_has_doc = has
            for w in (self._prev, self._next, self.page_btn, self._fit, self.zoom_stack,
                      self.zoom_in_btn, self.zoom_out_btn, self._pages,
                      self._blank, self.focus_btn):
                w.setEnabled(has)
            self._undo.setEnabled(has and self._can_undo)
            self._redo.setEnabled(has and self._can_redo)
        if len(new_txt) != len(old_txt) and self.width() > 0:
            self._apply_responsive_layout()

    def set_undo_redo(self, can_undo: bool, can_redo: bool, has_doc: bool = True) -> None:
        self._can_undo = bool(can_undo)
        self._can_redo = bool(can_redo)
        u_en = bool(has_doc) and self._can_undo
        r_en = bool(has_doc) and self._can_redo
        if self._undo.isEnabled() != u_en:
            self._undo.setEnabled(u_en)
        if self._redo.isEnabled() != r_en:
            self._redo.setEnabled(r_en)

    def set_whiteboard(self, on: bool) -> None:
        self.board_btn.setChecked(bool(on))

    def set_two_page(self, on: bool) -> None:
        self.two_page_btn.setChecked(bool(on))

    def set_curtain(self, on: bool) -> None:
        self.curtain_btn.setChecked(bool(on))

    def set_spotlight(self, on: bool) -> None:
        self.spotlight_btn.setChecked(bool(on))

    def set_hl_color(self, hexc: str) -> None:
        """Fosforlu ikonunun alt çizgisi seçili fosforlu rengini gösterir."""
        self._hl_hex = hexc
        self._tools["hl"].setIcon(get_hl_icon(hexc, "#F8FAFC", "#FFFFFF", self._icon_px, dpr_of(self)))

    def set_extra_color(self, hexc: str, tip: str = "Aktif Ekstra / Özel Kalem Rengi") -> None:
        """4. hızlı renk noktasını kalem kutusundan seçilen ekstra/özel renge günceller."""
        if "black" in self._dots:
            self._dots["black"].set_color(hexc, tip)

    def set_fit_icon(self, width_mode: bool) -> None:
        self._fit_width_mode = bool(width_mode)
        self._fit.setIcon(get_toggle_icon("fit_page" if width_mode else "fit_width",
                                          "#F8FAFC", "#FFFFFF", self._icon_px, dpr_of(self)))

    def set_update_badge(self, available: bool, version: str = "") -> None:
        """Yeni sürüm bulunduğunda Bilgi düğmesinde dikkat çekici ama dersi bölmeyen rozet gösterir."""
        self._update_badge_ver = (version or "").strip() if available else ""
        if available and self._update_badge_ver:
            self._about.setText("Bilgi ●")
            self._about.setToolTip("Yeni sürüm hazır: v%s — İncelemek için dokunun" % self._update_badge_ver)
            self._about.setStyleSheet(
                "QToolButton#AboutBtn { background-color: #0369A1; color: #FFFFFF; "
                "border: 2px solid #38BDF8; border-radius: 8px; font-weight: 800; }"
                "QToolButton#AboutBtn:hover { background-color: #0284C7; }"
            )
        else:
            self._about.setText("Bilgi")
            self._about.setToolTip("Hakkında")
            self._about.setStyleSheet("")
