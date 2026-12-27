# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF Faz 3 - Esnek Genişlikli, Duyarlı Sol Sayfa Çekmecesi, Bağımsız LRU Küçük Resim Önbelleği ve QSplitter."""
from __future__ import annotations

from collections import OrderedDict
from typing import Callable, Optional, Sequence

from PyQt5.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QScroller,
    QSizePolicy,
    QSplitter,
    QSplitterHandle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from core.pdf_engine import PdfEngine
from ui.icons import get_icon
from ui.top_bar import dpr_of

DRAWER_MIN_W = 185            # kompakt minimum genişlik (px)
DRAWER_MAX_W = 440            # maksimum genişlik üst sınırı (px)
DRAWER_DEFAULT_W = 260        # varsayılan başlangıç genişliği (px)
DRAWER_W = DRAWER_DEFAULT_W   # geriye dönük uyumluluk takma adı
SPLITTER_HANDLE_W = 10        # Faz 1 IR tahta için parmakla kolay tutulabilir ayırıcı genişliği
DRAWER_WIDTH_KEY = "drawer_width"

MAX_THUMB_LRU = 80            # En fazla 80 küçük resim (~3-4 MB RAM), ana 4 sayfalık tuval önbelleğinden tamamen bağımsız
VIEWPORT_BUFFER_PX = 300      # Üstten ve alttan 3-4 kart tampon payı
PUMP_BATCH_SIZE = 8           # Her adımda en fazla 8 görünür küçük resmi arka plan işçisine kuyrukla (UI blokajı = 0 ms)
THUMB_DEBOUNCE_MS = 55        # Çekmece açma/kaydırmada 55 ms hareketsizlik sonrası arka plan taraması
THUMB_PAGE_TURN_DEBOUNCE_MS = 160  # Hızlı sayfa geçişinde küçük resim isteğini 160 ms ertele (sıfır takılma)

CARD_W, CARD_H = 132, 92      # standart önizleme yuvası (260 px çekmece için)
ITEM_SIZE = QSize(228, 108)   # standart sayfa kartı satır boyutu


class _DrawerSplitterHandle(QSplitterHandle):
    """IR dokunmatik tahta dostu 10 px ayırıcı: ortasında #64748B / hover'da parlak #38BDF8 dikey hap çizgi."""

    def __init__(self, orientation: Qt.Orientation, parent: QSplitter) -> None:
        super().__init__(orientation, parent)
        self.setCursor(Qt.SplitHCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover, True)
        self._hovered = False
        self._pressed = False

    def enterEvent(self, e) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(e)

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#0F172A"))
        p.setPen(QPen(QColor("#1E293B"), 1))
        p.drawLine(0, 0, 0, h)
        p.setPen(QPen(QColor("#334155"), 1))
        p.drawLine(w - 1, 0, w - 1, h)

        active = self._hovered or self._pressed
        pill_h = min(56.0, max(28.0, h * 0.09))
        pill_w = 4.0
        px = (w - pill_w) / 2.0
        py = (h - pill_h) / 2.0
        if active:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(56, 189, 248, 65))
            p.drawRoundedRect(QRectF(px - 2.0, py - 4.0, pill_w + 4.0, pill_h + 8.0), 4.0, 4.0)
            p.setBrush(QColor("#38BDF8"))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#64748B"))
        p.drawRoundedRect(QRectF(px, py, pill_w, pill_h), 2.0, 2.0)


class DrawerSplitter(QSplitter):
    """[PageDrawer | Stage(CanvasView)] yan yana esnek yerleşim ayırıcısı."""

    def __init__(self, orientation: Qt.Orientation = Qt.Horizontal, parent: Optional[QWidget] = None) -> None:
        super().__init__(orientation, parent)
        self.setObjectName("WorkspaceSplitter")
        self.setChildrenCollapsible(False)
        self.setHandleWidth(SPLITTER_HANDLE_W)
        self.setOpaqueResize(True)

    def createHandle(self) -> QSplitterHandle:  # noqa: N802
        return _DrawerSplitterHandle(self.orientation(), self)


class _CardDelegate(QStyledItemDelegate):
    """Normal boyama + çoklu seçimde turkuaz çerçeve ve ✓ rozeti."""

    def __init__(self, drawer: "PageDrawer") -> None:
        super().__init__(drawer)
        self._d = drawer

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        if not self._d.multi or index.row() not in self._d.checked:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(option.rect).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor("#22D3EE"), 3))
        painter.setBrush(QColor(34, 211, 238, 40))
        painter.drawRoundedRect(r, 8, 8)
        cx = min(option.rect.right() - 16, option.rect.left() + 6 + self._d.card_w - 12)
        cy = option.rect.top() + 20
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.setBrush(QColor("#0891B2"))
        painter.drawEllipse(QPoint(cx, cy), 11, 11)
        painter.setPen(QPen(QColor("#FFFFFF"), 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolyline(QPoint(cx - 5, cy), QPoint(cx - 1, cy + 4), QPoint(cx + 5, cy - 4))
        painter.restore()


class PageDrawer(QFrame):
    pageSelected = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)
    deleteManyRequested = pyqtSignal(list)
    rotateRequested = pyqtSignal(int, int)
    rotatePagesRequested = pyqtSignal(list, int)
    rotateAllRequested = pyqtSignal(int)
    blankRequested = pyqtSignal()
    pdfRequested = pyqtSignal()
    rangeRequested = pyqtSignal()
    bookmarkToggled = pyqtSignal(int)
    closeRequested = pyqtSignal()
    widthChanged = pyqtSignal(int)
    shown = pyqtSignal()
    hidden = pyqtSignal()

    def __init__(self, parent: QWidget, engine: PdfEngine) -> None:
        super().__init__(parent)
        self.setObjectName("DrawerFrame")
        self.setMinimumWidth(DRAWER_MIN_W)
        self.setMaximumWidth(DRAWER_MAX_W)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

        self.engine = engine
        self.ink_painter: Optional[Callable[[QPainter, int, QRectF, float], None]] = None
        self.multi = False
        self.checked: set[int] = set()
        self.bookmarks: set[int] = set()
        self._loaded: set[int] = set()
        self._pending_thumbs: set[int] = set()
        # Ana 4 sayfalık tuval önbelleğinden tamamen bağımsız hafif LRU (en fazla 80 küçük resim)
        self._thumb_cache: "OrderedDict[int, QPixmap]" = OrderedDict()
        self.card_w = CARD_W
        self.card_h = CARD_H
        self.item_size = QSize(ITEM_SIZE)
        self._compact_mode: Optional[str] = None
        self._last_qss = ""
        self._pending_card: tuple[int, int, QSize] = (CARD_W, CARD_H, QSize(ITEM_SIZE))
        self._placeholder = QIcon()
        self._needs_items_layout = True
        self._doc_sig: Optional[tuple] = None

        v = QVBoxLayout(self)
        self._root_lay = v
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(7)

        head = QHBoxLayout()
        head.setSpacing(6)
        self.title_lbl = QLabel("Sayfalar", self)
        self.title_lbl.setObjectName("DrawerTitle")
        self.title_lbl.setMinimumWidth(0)
        head.addWidget(self.title_lbl, 1)
        self.close_btn = QPushButton("", self)
        self.close_btn.setProperty("drawerRole", "act")
        self.close_btn.setIcon(get_icon("close", "#F8FAFC", 20, dpr_of(self)))
        self.close_btn.setIconSize(QSize(20, 20))
        self.close_btn.setFixedSize(44, 44)
        self.close_btn.setToolTip("Sayfalar panelini kapat")
        self.close_btn.setFocusPolicy(Qt.NoFocus)
        self.close_btn.clicked.connect(self.closeRequested)
        head.addWidget(self.close_btn)
        v.addLayout(head)

        # satır 1: tam genişlikte belirgin döndür menüsü
        bar = QHBoxLayout()
        self._rot_bar = bar
        bar.setSpacing(0)
        self.rotate_btn = QPushButton("↻ Döndür ▾", self)
        self.rotate_btn.setObjectName("DrawerRotateBtn")
        self.rotate_btn.setProperty("drawerRole", "rotate")
        self.rotate_btn.setToolTip("Sayfayı, seçili sayfaları veya tüm sayfaları döndür")
        self.rotate_btn.setMinimumSize(96, 42)
        self.rotate_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.rotate_btn.setFocusPolicy(Qt.NoFocus)
        self.rotate_btn.clicked.connect(self._open_rotate_menu)
        bar.addWidget(self.rotate_btn, 1)
        v.addLayout(bar)

        # satır 2: çoklu seç + sil
        row2 = QHBoxLayout()
        self._row2 = row2
        row2.setSpacing(5)
        self.multi_btn = self._btn("☑️ Çoklu Seç", "act", checkable=True, tip="Çoklu sayfa seçimi")
        self.multi_btn.clicked.connect(self.set_multi)
        row2.addWidget(self.multi_btn, 1)
        self.del_btn = self._btn("🗑️ Sil", "danger", tip="Seçili sayfayı / sayfaları sil")
        self.del_btn.clicked.connect(self._delete_clicked)
        row2.addWidget(self.del_btn, 1)
        v.addLayout(row2)

        # satır 3 (yalnızca çoklu seçimde): aralık / tümü / temizle
        self.multi_row = QWidget(self)
        mr = QHBoxLayout(self.multi_row)
        self._mr_lay = mr
        mr.setContentsMargins(0, 0, 0, 0)
        mr.setSpacing(4)
        self.range_btn = self._btn("🔢 Aralık Seç", "act", tip="Sayfa aralığı seç")
        self.range_btn.clicked.connect(self.rangeRequested)
        self.all_btn = self._btn("Tümünü Seç", "act", tip="Tüm sayfaları seç")
        self.all_btn.clicked.connect(self.select_all)
        self.clear_btn = self._btn("Temizle", "act", tip="Seçimi temizle")
        self.clear_btn.clicked.connect(self.clear_selection)
        for b in (self.range_btn, self.all_btn, self.clear_btn):
            mr.addWidget(b, 1)
        v.addWidget(self.multi_row)
        self.multi_row.hide()

        # satır 4: konumlu ekleme
        row4 = QHBoxLayout()
        self._row4 = row4
        row4.setSpacing(5)
        self.blank_btn = self._btn("📄+ Boş Sayfa", "act", tip="Konumlu boş sayfa ekle")
        self.blank_btn.clicked.connect(self.blankRequested)
        self.pdf_btn = self._btn("📑+ PDF Ekle", "act", tip="Başka bir PDF'ten sayfa ekle")
        self.pdf_btn.clicked.connect(self.pdfRequested)
        row4.addWidget(self.blank_btn, 1)
        row4.addWidget(self.pdf_btn, 1)
        v.addLayout(row4)

        # satır 5: hızlı sayfa yer imi (yıldızla + yıldızlı sayfaya atla)
        row5 = QHBoxLayout()
        self._row5 = row5
        row5.setSpacing(5)
        self.star_btn = self._btn("⭐ Yıldızla", "act", tip="Aktif sayfayı yer imlerine ekle / kaldır")
        self.star_btn.clicked.connect(lambda: self._act(lambda i: self.bookmarkToggled.emit(i)))
        self.next_star_btn = self._btn("★ Git (0)", "act", tip="Sonraki yıldızlı sayfaya atla")
        self.next_star_btn.setEnabled(False)
        self.next_star_btn.clicked.connect(self._jump_next_bookmark)
        row5.addWidget(self.star_btn, 1)
        row5.addWidget(self.next_star_btn, 1)
        v.addLayout(row5)

        self.list = QListWidget(self)
        self.list.setObjectName("DrawerList")
        self.list.setIconSize(QSize(self.card_w, self.card_h))
        self.list.setSpacing(6)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setUniformItemSizes(True)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setItemDelegate(_CardDelegate(self))
        QScroller.grabGesture(self.list.viewport(), QScroller.LeftMouseButtonGesture)
        self.list.currentRowChanged.connect(self._row_changed)
        self.list.itemClicked.connect(self._item_clicked)
        v.addWidget(self.list, 1)

        self._placeholder = QIcon(self._card(None))

        # 160 ms tek atımlık görünür bölge tarama tetikleyicisi (hızlı sayfa geçişinde sıfır takılma)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(THUMB_DEBOUNCE_MS)
        self._timer.timeout.connect(self._pump)

        # Çok sayıda kart varsa arayüzü dondurmadan 18 ms aralıklarla 2'şerli paket yükleme zamanlayıcısı
        self._continue_timer = QTimer(self)
        self._continue_timer.setSingleShot(True)
        self._continue_timer.setInterval(18)
        self._continue_timer.timeout.connect(self._pump)

        # Kaydırma çubuğu, aralık değişimi ve dokunmatik kinetik kaydırma sinyalleri
        vbar = self.list.verticalScrollBar()
        vbar.valueChanged.connect(self._on_scroll_value_changed)
        vbar.rangeChanged.connect(lambda _mn, _mx: self._schedule_thumbnail_load())
        scroller = QScroller.scroller(self.list.viewport())
        scroller.stateChanged.connect(lambda _st: self._schedule_thumbnail_load())
        if hasattr(self.engine, "thumbnail_rendered"):
            self.engine.thumbnail_rendered.connect(self._on_engine_thumbnail_rendered)

        # Sürükleme sırasında küçük resim boyutu değişimini 75 ms geciktiren Faz 1 koruma zamanlayıcısı
        self._thumb_settle = QTimer(self)
        self._thumb_settle.setSingleShot(True)
        self._thumb_settle.setInterval(75)
        self._thumb_settle.timeout.connect(self._commit_card_resize)

        self._apply_responsive_drawer(DRAWER_DEFAULT_W, immediate=True)
        self._update_header()
        self.hide()

    def _btn(self, text: str, role: str, checkable: bool = False, tip: str = "") -> QPushButton:
        b = QPushButton(text, self)
        b.setProperty("drawerRole", role)
        b.setCheckable(checkable)
        b.setMinimumWidth(0)
        b.setMinimumHeight(40)
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        b.setFocusPolicy(Qt.NoFocus)
        if tip:
            b.setToolTip(tip)
        return b

    def _on_scroll_value_changed(self, _v: int) -> None:
        if not self.isVisible() or not self.engine.is_open or self.list.count() == 0:
            return
        if self._pending_thumbs:
            self._pending_thumbs.clear()
            if hasattr(self.engine, "cancel_thumbnail_requests"):
                self.engine.cancel_thumbnail_requests()
        self._schedule_thumbnail_load(THUMB_DEBOUNCE_MS)

    def _schedule_thumbnail_load(self, delay_ms: int = THUMB_DEBOUNCE_MS) -> None:
        """Görünür ve tampon bölgedeki küçük resimleri tek atımlık zamanlayıcıyla planlar."""
        if not self.isVisible() or not self.engine.is_open or self.list.count() == 0:
            return
        self._continue_timer.stop()
        self._timer.start(int(delay_ms))

    def get_thumbnail_pixmap(self, row: int) -> Optional[QPixmap]:
        """İlgili sayfanın gerçek küçük resmi yüklendiyse QPixmap döndürür; henüz placeholder ise None döndürür."""
        pm = self._thumb_cache.get(row)
        if pm is not None and not pm.isNull():
            return pm
        return None

    def _put_thumb_cache(self, row: int, pixmap: QPixmap) -> None:
        if row in self._thumb_cache:
            self._thumb_cache.move_to_end(row)
        self._thumb_cache[row] = pixmap
        self._loaded.add(row)
        while len(self._thumb_cache) > MAX_THUMB_LRU:
            evicted_row, _ = self._thumb_cache.popitem(last=False)
            self._loaded.discard(evicted_row)
            it = self.list.item(evicted_row)
            if it is not None:
                it.setIcon(self._placeholder)

    def _clear_thumb_cache(self) -> None:
        self._thumb_cache.clear()
        self._loaded.clear()
        self._pending_thumbs.clear()
        if hasattr(self.engine, "cancel_thumbnail_requests"):
            self.engine.cancel_thumbnail_requests()

    # ---------------------------------------------------------------- dar / standart / geniş duyarlı düzen
    @staticmethod
    def _compute_card_geometry(w: int) -> tuple[str, int, int, QSize]:
        if w <= 230:
            cw = max(84, min(116, w - 96))
            ch = max(60, int(round(cw * 92.0 / 132.0)))
            return ("narrow", cw, ch, QSize(max(148, w - 24), ch + 16))
        if w < 300:
            return ("standard", CARD_W, CARD_H, QSize(ITEM_SIZE))
        cw = min(248, max(164, w - 128))
        ch = int(round(cw * 92.0 / 132.0))
        return ("wide", cw, ch, QSize(max(256, w - 32), ch + 16))

    def _apply_responsive_drawer(self, w: int, immediate: bool = False) -> None:
        w = max(DRAWER_MIN_W, min(DRAWER_MAX_W, int(w)))
        band, cw, ch, isz = self._compute_card_geometry(w)
        if band == self._compact_mode and cw == self.card_w and ch == self.card_h and isz == self.item_size:
            return

        if band != self._compact_mode:
            self._compact_mode = band
            d = dpr_of(self)
            if band == "narrow":
                self._root_lay.setContentsMargins(6, 8, 6, 8)
                self._root_lay.setSpacing(5)
                self.close_btn.setFixedSize(36, 36)
                self._rot_bar.setSpacing(0)
                self.rotate_btn.setMinimumSize(0, 38)
                self.rotate_btn.setFixedHeight(38)
                self.rotate_btn.setText("↻ Döndür ▾")
                for b in (self.multi_btn, self.del_btn, self.blank_btn, self.pdf_btn):
                    b.setFixedHeight(40)
                for b in (self.range_btn, self.all_btn, self.clear_btn):
                    b.setFixedHeight(36)
                self.multi_btn.setText("☑ Seç")
                self.blank_btn.setText("+ Boş")
                self.pdf_btn.setText("+ PDF")
                self.range_btn.setText("Aralık")
                self.all_btn.setText("Tümü")
                self.clear_btn.setText("Temiz")
                qss = (
                    "QFrame#DrawerFrame QLabel#DrawerTitle { font-size: 13px; }"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"act\"],"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"rotate\"],"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"danger\"] {"
                    "  font-size: 11px; padding: 2px 4px;"
                    "}"
                    "QFrame#DrawerFrame QListWidget#DrawerList { font-size: 12px; }"
                )
                if qss != self._last_qss:
                    self._last_qss = qss
                    self.setStyleSheet(qss)
            elif band == "standard":
                self._root_lay.setContentsMargins(10, 10, 10, 10)
                self._root_lay.setSpacing(7)
                self.close_btn.setFixedSize(44, 44)
                self._rot_bar.setSpacing(0)
                self.rotate_btn.setMinimumSize(0, 44)
                self.rotate_btn.setFixedHeight(44)
                self.rotate_btn.setText("↻ Döndür ▾")
                for b in (self.multi_btn, self.del_btn, self.blank_btn, self.pdf_btn):
                    b.setFixedHeight(44)
                for b in (self.range_btn, self.all_btn, self.clear_btn):
                    b.setFixedHeight(42)
                self.multi_btn.setText("☑️ Çoklu Seç")
                self.blank_btn.setText("📄+ Boş Sayfa")
                self.pdf_btn.setText("📑+ PDF Ekle")
                self.range_btn.setText("🔢 Aralık Seç")
                self.all_btn.setText("Tümünü Seç")
                self.clear_btn.setText("Temizle")
                qss = (
                    "QFrame#DrawerFrame QLabel#DrawerTitle { font-size: 16px; }"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"act\"],"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"rotate\"],"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"danger\"] {"
                    "  font-size: 12px; padding: 4px 6px;"
                    "}"
                    "QFrame#DrawerFrame QListWidget#DrawerList { font-size: 13px; }"
                )
                if qss != self._last_qss:
                    self._last_qss = qss
                    self.setStyleSheet(qss)
            else:
                self._root_lay.setContentsMargins(12, 12, 12, 12)
                self._root_lay.setSpacing(8)
                self.close_btn.setFixedSize(46, 46)
                self._rot_bar.setSpacing(0)
                self.rotate_btn.setMinimumSize(0, 46)
                self.rotate_btn.setFixedHeight(46)
                self.rotate_btn.setText("↻ Döndür ▾")
                for b in (self.multi_btn, self.del_btn, self.blank_btn, self.pdf_btn):
                    b.setFixedHeight(46)
                for b in (self.range_btn, self.all_btn, self.clear_btn):
                    b.setFixedHeight(44)
                self.multi_btn.setText("☑️ Çoklu Seç")
                self.blank_btn.setText("📄+ Boş Sayfa")
                self.pdf_btn.setText("📑+ PDF Ekle")
                self.range_btn.setText("🔢 Aralık Seç")
                self.all_btn.setText("Tümünü Seç")
                self.clear_btn.setText("Temizle")
                qss = (
                    "QFrame#DrawerFrame QLabel#DrawerTitle { font-size: 17px; }"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"act\"],"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"rotate\"],"
                    "QFrame#DrawerFrame QPushButton[drawerRole=\"danger\"] {"
                    "  font-size: 13px; padding: 4px 8px;"
                    "}"
                    "QFrame#DrawerFrame QListWidget#DrawerList { font-size: 14px; }"
                )
                if qss != self._last_qss:
                    self._last_qss = qss
                    self.setStyleSheet(qss)
            self._update_header()

        self._pending_card = (cw, ch, isz)
        if immediate or (cw == CARD_W and ch == CARD_H and self.card_w != CARD_W):
            self._thumb_settle.stop()
            self._commit_card_resize()
        elif abs(cw - self.card_w) >= 4 or isz != self.item_size:
            self._thumb_settle.start()

    def _commit_card_resize(self) -> None:
        cw, ch, isz = self._pending_card
        size_changed = (cw != self.card_w) or (ch != self.card_h)
        hint_changed = (isz != self.item_size)
        if not size_changed and not hint_changed:
            return
        self.card_w, self.card_h = cw, ch
        self.item_size = QSize(isz)
        self.list.setIconSize(QSize(self.card_w, self.card_h))
        if size_changed:
            self._placeholder = QIcon(self._card(None))
            self._clear_thumb_cache()
        for idx in range(self.list.count()):
            it = self.list.item(idx)
            if it is not None:
                if size_changed:
                    it.setIcon(self._placeholder)
                it.setSizeHint(self.item_size)
        self.list.doItemsLayout()
        self._needs_items_layout = False
        if self.isVisible() and self.engine.is_open:
            self._schedule_thumbnail_load()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if self.width() > 0:
            self._apply_responsive_drawer(self.width(), immediate=not self.isVisible())
            if self.isVisible():
                self.widthChanged.emit(self.width())
                self._schedule_thumbnail_load()

    # ---------------------------------------------------------------- çoklu seçim
    def set_multi(self, on: bool) -> None:
        self.multi = bool(on)
        self.multi_btn.setChecked(self.multi)
        self.multi_row.setVisible(self.multi)
        self.checked.clear()
        self.list.setSelectionMode(
            QAbstractItemView.NoSelection if self.multi else QAbstractItemView.SingleSelection
        )
        if not self.multi:
            self.set_current(self.list.currentRow())
        self._update_header()
        self.list.viewport().update()
        self._schedule_thumbnail_load()

    def select_range(self, first_1: int, last_1: int) -> None:
        for r in range(max(1, first_1) - 1, min(self.list.count(), last_1)):
            self.checked.add(r)
        self._update_header()
        self.list.viewport().update()

    def select_all(self) -> None:
        self.checked = set(range(self.list.count()))
        self._update_header()
        self.list.viewport().update()

    def clear_selection(self) -> None:
        self.checked.clear()
        self._update_header()
        self.list.viewport().update()

    def _item_clicked(self, item: QListWidgetItem) -> None:
        if not self.multi:
            return
        r = self.list.row(item)
        if r in self.checked:
            self.checked.discard(r)
        else:
            self.checked.add(r)
        self._update_header()
        self.list.viewport().update()

    def _update_header(self) -> None:
        n = self.list.count() if hasattr(self, "list") else 0
        txt = "Sayfalar (%d)" % n
        if self.multi:
            txt += " Seçili: %d" % len(self.checked)
        self.title_lbl.setText(txt)
        narrow = (self._compact_mode == "narrow")
        if self.multi:
            self.del_btn.setText(("🗑 (%d)" if narrow else "🗑️ (%d)") % len(self.checked))
        else:
            self.del_btn.setText("🗑 Sil" if narrow else "🗑️ Sil")

    def _delete_clicked(self) -> None:
        if self.multi:
            if self.checked:
                self.deleteManyRequested.emit(sorted(self.checked))
        else:
            i = self.list.currentRow()
            if i >= 0:
                self.deleteRequested.emit(i)

    # ---------------------------------------------------------------- liste
    def _current_doc_sig(self) -> tuple:
        return (
            self.engine.file_path,
            self.engine.page_count,
            getattr(self.engine, "rects_version", 0),
        )

    def sync_or_refresh(self, current: int = 0) -> None:
        """Belge değişmediyse 80'lik küçük resim önbelleğini ve listeyi silmeden O(1) senkronlar."""
        if (
            self._doc_sig == self._current_doc_sig()
            and self.list.count() == self.engine.page_count
            and self.engine.page_count > 0
        ):
            target = max(0, min(current, self.engine.page_count - 1))
            vbar = self.list.verticalScrollBar()
            self.list.blockSignals(True)
            vbar.blockSignals(True)
            try:
                if self.list.currentRow() != target:
                    self.list.setCurrentRow(target)
                it = self.list.item(target)
                if it is not None:
                    ir = self.list.visualItemRect(it)
                    if ir.isEmpty() or not self.list.viewport().rect().contains(ir):
                        self.list.scrollToItem(it, QAbstractItemView.EnsureVisible)
            finally:
                vbar.blockSignals(False)
                self.list.blockSignals(False)
            self._update_bookmark_ui()
            self._update_header()
            if target not in self._loaded:
                self._schedule_thumbnail_load()
            return
        self.refresh(current)

    def refresh(self, current: int = 0) -> None:
        if self.width() >= DRAWER_MIN_W:
            self._apply_responsive_drawer(self.width(), immediate=True)
        self._clear_thumb_cache()
        self.checked.clear()
        self.list.setUpdatesEnabled(False)
        self.list.blockSignals(True)
        try:
            self.list.clear()
            ph = self._placeholder
            isz = self.item_size
            for i in range(self.engine.page_count):
                lbl = "★ Sayfa %d" % (i + 1) if i in self.bookmarks else "Sayfa %d" % (i + 1)
                it = QListWidgetItem(ph, lbl)
                it.setSizeHint(isz)
                self.list.addItem(it)
            if self.engine.page_count:
                self.list.setCurrentRow(max(0, min(current, self.engine.page_count - 1)))
                self.list.scrollToItem(self.list.currentItem())
        finally:
            self.list.blockSignals(False)
            self.list.setUpdatesEnabled(True)
        self._doc_sig = self._current_doc_sig()
        self._needs_items_layout = True
        self._update_bookmark_ui()
        self._update_header()
        self._schedule_thumbnail_load()

    def set_bookmarks(self, pages: list[int]) -> None:
        new_bm = {int(p) for p in pages if int(p) >= 0}
        changed = self.bookmarks ^ new_bm
        self.bookmarks = new_bm
        if self.isVisible():
            cnt = self.list.count()
            for i in changed:
                if 0 <= i < cnt:
                    it = self.list.item(i)
                    if it is not None:
                        it.setText("★ Sayfa %d" % (i + 1) if i in self.bookmarks else "Sayfa %d" % (i + 1))
            self._update_bookmark_ui()

    def _update_bookmark_ui(self) -> None:
        if not self.isVisible():
            return
        cur = self.list.currentRow()
        star_txt = "★ Kaldır" if (cur in self.bookmarks) else "⭐ Yıldızla"
        if self.star_btn.text() != star_txt:
            self.star_btn.setText(star_txt)
        cnt = len(self.bookmarks)
        nxt_txt = "★ Git (%d)" % cnt
        if self.next_star_btn.text() != nxt_txt:
            self.next_star_btn.setText(nxt_txt)
        en = cnt > 0
        if self.next_star_btn.isEnabled() != en:
            self.next_star_btn.setEnabled(en)

    def _jump_next_bookmark(self) -> None:
        if not self.bookmarks:
            return
        ordered = sorted(p for p in self.bookmarks if 0 <= p < self.engine.page_count)
        if not ordered:
            return
        cur = self.list.currentRow()
        nxt = next((p for p in ordered if p > cur), ordered[0])
        self.set_current(nxt)
        self.pageSelected.emit(nxt)

    def set_current(self, i: int) -> None:
        if not self.isVisible():
            return
        if 0 <= i < self.list.count() and self.list.currentRow() != i:
            self._continue_timer.stop()
            vbar = self.list.verticalScrollBar()
            scrolled = False
            self.list.blockSignals(True)
            vbar.blockSignals(True)
            try:
                self.list.setCurrentRow(i)
                it = self.list.item(i)
                if it is not None:
                    vp_rect = self.list.viewport().rect()
                    ir = self.list.visualItemRect(it)
                    if ir.isEmpty() or not vp_rect.contains(ir):
                        self.list.scrollToItem(it, QAbstractItemView.EnsureVisible)
                        scrolled = True
            finally:
                vbar.blockSignals(False)
                self.list.blockSignals(False)
            self._update_bookmark_ui()
            if scrolled or (i not in self._loaded):
                self._schedule_thumbnail_load(THUMB_PAGE_TURN_DEBOUNCE_MS)

    def _emit_rotate_selection(self, deg: int) -> None:
        if self.multi and len(self.checked) > 1:
            self.rotatePagesRequested.emit(sorted(self.checked), deg)
            return
        if self.multi and len(self.checked) == 1:
            self.rotateRequested.emit(next(iter(self.checked)), deg)
            return
        i = self.list.currentRow()
        if i >= 0:
            self.rotateRequested.emit(i, deg)

    @staticmethod
    def _add_menu_header(menu: QMenu, title: str) -> None:
        wa = QWidgetAction(menu)
        lbl = QLabel(title, menu)
        lbl.setStyleSheet(
            "color: #38BDF8; font-size: 12px; font-weight: 800; "
            "padding: 6px 14px 4px 14px; background: transparent;"
        )
        wa.setDefaultWidget(lbl)
        menu.addAction(wa)

    def build_rotate_menu(self) -> QMenu:
        """Dokunmatik dostu döndürme açılır menüsünü oluşturur (Bu Sayfa / Seçili Sayfalar + Tüm Sayfalar)."""
        menu = QMenu(self)
        menu.setObjectName("DrawerRotateMenu")
        menu.setMinimumWidth(250)

        sec1 = (
            "Seçili Sayfalar (%d)" % len(self.checked)
            if (self.multi and len(self.checked) > 1)
            else "Bu Sayfa"
        )
        self._add_menu_header(menu, sec1)
        for label, deg in (
            ("↻ 90° Sağa Döndür", 90),
            ("↺ 90° Sola Döndür", 270),
            ("⇅ 180° Döndür", 180),
        ):
            act = menu.addAction(label)
            act.triggered.connect(lambda _c=False, d=deg: self._emit_rotate_selection(d))

        menu.addSeparator()
        self._add_menu_header(menu, "Tüm Sayfalar")
        for label, deg in (
            ("↻ Tümünü 90° Sağa Döndür", 90),
            ("↺ Tümünü 90° Sola Döndür", 270),
            ("⇅ Tümünü 180° Döndür", 180),
        ):
            act = menu.addAction(label)
            act.triggered.connect(lambda _c=False, d=deg: self.rotateAllRequested.emit(d))
        return menu

    def _open_rotate_menu(self) -> None:
        if not self.engine.is_open or self.engine.page_count <= 0:
            return
        menu = self.build_rotate_menu()
        pos = self.rotate_btn.mapToGlobal(QPoint(0, self.rotate_btn.height() + 4))
        menu.exec_(pos)

    def invalidate_thumb(self, i: int) -> None:
        it = self.list.item(i)
        if it is not None:
            it.setIcon(self._placeholder)
        self._loaded.discard(i)
        self._pending_thumbs.discard(i)
        self._thumb_cache.pop(i, None)
        if self.isVisible():
            self._schedule_thumbnail_load()

    def invalidate_thumbs(self, indices: Optional[Sequence[int]] = None) -> None:
        """Tekil, çoklu veya tüm sayfaların küçük resim önbelleğini arayüzü dondurmadan yeniler."""
        if indices is None:
            affected = set(self._loaded) | set(self._thumb_cache.keys())
            self._clear_thumb_cache()
            for idx in affected:
                it = self.list.item(idx)
                if it is not None:
                    it.setIcon(self._placeholder)
        else:
            for idx in indices:
                it = self.list.item(idx)
                if it is not None:
                    it.setIcon(self._placeholder)
                self._loaded.discard(idx)
                self._pending_thumbs.discard(idx)
                self._thumb_cache.pop(idx, None)
        if self.isVisible() and self.engine.is_open:
            self._timer.stop()
            self._continue_timer.stop()
            self._pump()

    def _row_changed(self, row: int) -> None:
        if row >= 0 and not self.multi:
            self.pageSelected.emit(row)

    def _act(self, fn) -> None:
        i = self.list.currentRow()
        if i >= 0:
            fn(i)

    def _card(self, page_pix: Optional[QPixmap], page_idx: Optional[int] = None) -> QPixmap:
        """Dinamik card_w x card_h koyu (#0F172A) yuva; sayfa KeepAspectRatio ile ortalanır."""
        dpr = dpr_of(self)
        cw, ch = max(48, self.card_w), max(36, self.card_h)
        card = QPixmap(max(1, int(round(cw * dpr))), max(1, int(round(ch * dpr))))
        card.setDevicePixelRatio(dpr)
        card.fill(QColor("#0F172A"))
        p = QPainter(card)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor("#475569"), 1))
        if page_pix is None:
            pw = max(28, int(round(cw * 0.42)))
            ph = max(36, int(round(ch * 0.82)))
            p.drawRect((cw - pw) // 2, (ch - ph) // 2, pw, ph)
        else:
            pix_dpr = max(1.0, float(page_pix.devicePixelRatio()))
            lw, lh = page_pix.width() / pix_dpr, page_pix.height() / pix_dpr
            sc = min((cw - 4) / max(1.0, lw), (ch - 4) / max(1.0, lh))
            tw, th = lw * sc, lh * sc
            x, y = (cw - tw) / 2.0, (ch - th) / 2.0
            target_r = QRectF(x, y, max(1.0, tw), max(1.0, th))
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.drawPixmap(target_r, page_pix, QRectF(0, 0, page_pix.width(), page_pix.height()))
            if self.ink_painter is not None and page_idx is not None and self.engine.is_open:
                sz = self.engine.get_page_size(page_idx)
                pt_scale = tw / max(1.0, sz.width())
                self.ink_painter(p, page_idx, target_r, pt_scale)
            p.setPen(QPen(QColor("#475569"), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(int(x) - 1, int(y) - 1, max(1, int(tw)) + 1, max(1, int(th)) + 1)
        p.end()
        return card

    # ---------------------------------------------------------------- görünür alan (viewport) tabanlı küçük resim motoru
    def _visible_and_buffered_rows(self) -> list[int]:
        """Viewport dikdörtgenini (-300..+300 px tamponla) tarayarak önce tam görünür, sonra tampon satırları döndürür."""
        n = self.list.count()
        if n == 0:
            return []
        if self._needs_items_layout:
            self.list.doItemsLayout()
            self._needs_items_layout = False
        vp = self.list.viewport()
        vw, vh = max(1, vp.width()), max(1, vp.height())
        vis_rect = QRect(0, 0, vw, vh)
        buf_rect = QRect(0, -VIEWPORT_BUFFER_PX, vw, vh + 2 * VIEWPORT_BUFFER_PX)

        # Çok sayfalı belgelerde O(1) aday daraltma
        stride = max(48, self.item_size.height() + self.list.spacing())
        sy = max(0, self.list.verticalScrollBar().value())
        start_idx = 0 if n <= 120 else max(0, (sy - VIEWPORT_BUFFER_PX - stride * 2) // stride)
        end_idx = (n - 1) if n <= 120 else min(n - 1, (sy + vh + VIEWPORT_BUFFER_PX + stride * 3) // stride)

        vis_rows: list[int] = []
        buf_rows: list[int] = []
        for r in range(start_idx, end_idx + 1):
            it = self.list.item(r)
            if it is None:
                continue
            ir = self.list.visualItemRect(it)
            if ir.isEmpty():
                continue
            if ir.intersects(vis_rect):
                vis_rows.append(r)
            elif ir.intersects(buf_rect):
                buf_rows.append(r)

        if not vis_rows and not buf_rows:
            approx = max(0, min(n - 1, sy // stride))
            return list(range(max(0, approx - 2), min(n, approx + 6)))
        return vis_rows + buf_rows

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self.width() >= DRAWER_MIN_W:
            self._apply_responsive_drawer(self.width(), immediate=True)
        if self.list.count() > 0:
            self._schedule_thumbnail_load(THUMB_DEBOUNCE_MS)
        self.shown.emit()

    def hideEvent(self, e) -> None:  # noqa: N802
        super().hideEvent(e)
        self._timer.stop()
        self._continue_timer.stop()
        self._thumb_settle.stop()
        self._pending_thumbs.clear()
        if hasattr(self.engine, "cancel_thumbnail_requests"):
            self.engine.cancel_thumbnail_requests()
        self.hidden.emit()

    def _on_engine_thumbnail_rendered(self, row: int, pix: QPixmap) -> None:
        self._pending_thumbs.discard(row)
        if not self.isVisible() or not self.engine.is_open or not (0 <= row < self.list.count()):
            return
        it = self.list.item(row)
        if it is not None and pix is not None and not pix.isNull():
            card_pm = self._card(pix, page_idx=row)
            it.setIcon(QIcon(card_pm))
            self._put_thumb_cache(row, card_pm)
        if self.isVisible() and not self._timer.isActive() and not self._continue_timer.isActive():
            candidates = self._visible_and_buffered_rows()
            if any((r not in self._loaded and r not in self._pending_thumbs) for r in candidates):
                self._continue_timer.start(15)

    def _pump(self) -> None:
        if not self.isVisible():
            return
        n = self.list.count()
        if n == 0 or not self.engine.is_open:
            return
        candidates = self._visible_and_buffered_rows()
        pending = [r for r in candidates if r not in self._loaded and r not in self._pending_thumbs]
        if not pending:
            return

        cw, ch = max(48, self.card_w), max(36, self.card_h)
        dpr = dpr_of(self)
        has_async = hasattr(self.engine, "request_thumbnail_async")
        for r in pending[:PUMP_BATCH_SIZE]:
            sz = self.engine.get_page_size(r)
            s = min((cw - 4) / max(1.0, sz.width()), (ch - 4) / max(1.0, sz.height()))
            req_w = max(64, min(260, int(round(max(180.0, sz.width() * s)))))
            if has_async:
                if self.engine.request_thumbnail_async(r, req_w, dpr=dpr):
                    self._pending_thumbs.add(r)
            else:
                pix = self.engine.render_thumbnail(r, req_w, dpr=dpr)
                it = self.list.item(r)
                if it is not None and pix is not None and not pix.isNull():
                    card_pm = self._card(pix, page_idx=r)
                    it.setIcon(QIcon(card_pm))
                    self._put_thumb_cache(r, card_pm)
                else:
                    self._loaded.add(r)

        if not has_async and len(pending) > PUMP_BATCH_SIZE and self.isVisible():
            self._continue_timer.start(15)
