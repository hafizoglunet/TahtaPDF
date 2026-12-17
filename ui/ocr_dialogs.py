# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF v1.3 - Seçim Eylem Çubuğu, Klavyesiz Metin Okuma/Aktarma Kartı (TextCaptureDialog)
ve Zengin Stil / Doku Koruyucu Akıllı Metin Yaması Düzenleyicisi (TextPatchDialog).

Sanal Klavye Kuralı:
- Tek satırlık metin kutusu bileşeni hiçbir yerde kullanılmaz.
- TextCaptureDialog içinde düzenlenebilir hiçbir metin bileşeni yoktur (salt-okunur QLabel + QScrollArea).
- Yalnızca kullanıcı bilerek 'Metni Düzenle' penceresini açtığında çok satırlı QPlainTextEdit sunulur.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt5.QtCore import QRect, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QGuiApplication, QPainter, QPen, QTextCursor
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QScroller,
    QVBoxLayout,
    QWidget,
)

from core.ink_store import TextPatch, build_patch_qtextdocument, resolve_patch_font_size
from ui.pen_popup import TouchColorDialog

SAFE_EDGE = 20

# Testlerde modal renk seçiciyi taklit etmek için kanca
PATCH_COLOR_HOOK: Optional[Callable[[str], Optional[str]]] = None

PAPER_TONES = [
    ("#FFFFFF", "Saf Beyaz"),
    ("#F8FAFC", "Açık Kağıt"),
    ("#FEF9C3", "Saman Sarısı"),
    ("#F5EFE0", "Parşömen / Krem"),
    ("#E2E8F0", "Gri Kutu"),
    ("#DBEAFE", "Buz Mavisi"),
    ("#1E293B", "Koyu Arduvaz"),
    ("#0F172A", "Gece Laciverti"),
]

INK_TONES = [
    ("#0F172A", "Mürekkep Siyahı"),
    ("#2B1810", "Tarih Koyu Kahve"),
    ("#1E3A8A", "Koyu Lacivert"),
    ("#DC2626", "Ders Kırmızısı"),
    ("#166534", "Tahta Yeşili"),
    ("#2563EB", "Canlı Mavi"),
    ("#FACC15", "Parlak Sarı"),
    ("#F8FAFC", "Tebeşir Beyazı"),
]


class SelectionActionBar(QFrame):
    """
    Odakla modunda bölge seçildiğinde seçimin hemen altında/üstünde beliren
    kompakt 4 düğmeli dokunmatik eylem çubuğu (child overlay).
    """

    zoomClicked = pyqtSignal()
    captureClicked = pyqtSignal()
    patchClicked = pyqtSignal()
    copyImgClicked = pyqtSignal()
    savePngClicked = pyqtSignal()
    linkClicked = pyqtSignal()
    cancelClicked = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("SelectionActionBar")
        self.setStyleSheet(
            "QFrame#SelectionActionBar{background:#0F172A;border:2px solid #38BDF8;border-radius:14px;}"
            "QPushButton[sab=\"act\"]{background:#1E293B;color:#F8FAFC;border:1px solid #334155;"
            "border-radius:10px;font-size:14px;font-weight:800;min-height:46px;padding:0 14px;}"
            "QPushButton[sab=\"act\"]:pressed{background:#2563EB;border-color:#93C5FD;color:#FFFFFF;}"
            "QPushButton[sab=\"primary\"]{background:#2563EB;color:#FFFFFF;border:1px solid #93C5FD;"
            "border-radius:10px;font-size:14px;font-weight:800;min-height:46px;padding:0 14px;}"
            "QPushButton[sab=\"primary\"]:pressed{background:#1D4ED8;}"
            "QPushButton[sab=\"close\"]{background:#334155;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:10px;font-size:15px;font-weight:800;min-width:46px;min-height:46px;}"
            "QPushButton[sab=\"close\"]:pressed{background:#B91C1C;color:#FFFFFF;}"
        )

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(6)

        self.zoom_btn = self._mk("🔍 Büyüt", "primary", self.zoomClicked)
        self.link_btn = self._mk("🌐 Bağlantıyı Aç", "act", self.linkClicked)
        self.link_btn.hide()
        self.capture_btn = self._mk("📋 Metni Al", "act", self.captureClicked)
        self.patch_btn = self._mk("✏️ Metni Düzenle", "act", self.patchClicked)
        self.copy_img_btn = self._mk("🖼️ Panoya", "act", self.copyImgClicked)
        self.copy_img_btn.setToolTip("Seçili alanı görsel olarak panoya kopyala")
        self.save_png_btn = self._mk("💾 PNG", "act", self.savePngClicked)
        self.save_png_btn.setToolTip("Seçili alanı PNG görseli olarak kaydet")
        self.cancel_btn = self._mk("✖", "close", self.cancelClicked)

        for b in (
            self.zoom_btn,
            self.link_btn,
            self.capture_btn,
            self.patch_btn,
            self.copy_img_btn,
            self.save_png_btn,
            self.cancel_btn,
        ):
            lay.addWidget(b)

        self.adjustSize()
        self.hide()

    def _mk(self, text: str, role: str, sig: pyqtSignal) -> QPushButton:
        b = QPushButton(text, self)
        b.setProperty("sab", role)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(sig)
        return b

    def set_has_link(self, has_link: bool) -> None:
        self.link_btn.setVisible(bool(has_link))
        self.adjustSize()

    def place_near(self, sel_screen_rect: QRectF, stage_rect: QRect) -> None:
        """Çubuğu seçimin hemen altına (sığmazsa üstüne) kenardan >= 20 px içeride konumlar."""
        self.adjustSize()
        w, h = self.width(), self.height()
        cx = int(round(sel_screen_rect.center().x())) - w // 2
        x = max(SAFE_EDGE, min(cx, max(SAFE_EDGE, stage_rect.width() - w - SAFE_EDGE)))

        below_y = int(round(sel_screen_rect.bottom())) + 10
        above_y = int(round(sel_screen_rect.top())) - h - 10
        if below_y + h <= stage_rect.height() - SAFE_EDGE:
            y = below_y
        elif above_y >= SAFE_EDGE:
            y = above_y
        else:
            y = max(SAFE_EDGE, min(int(round(sel_screen_rect.center().y())) - h // 2,
                                   max(SAFE_EDGE, stage_rect.height() - h - SAFE_EDGE)))
        self.move(x, y)
        self.show()
        self.raise_()


class TextCaptureDialog(QDialog):
    """
    📋 Metni Al — Klavyesiz Okuma & Aktarma Kartı.
    Düzenlenebilir metin bileşeni içermez; Pardus sanal klavyesini tetiklemez.
    """

    def __init__(
        self,
        text: str,
        source: str = "digital",
        ocr_available: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Bölge Metni Okuma ve Aktarma")
        self.setModal(True)
        self.setMinimumSize(620, 440)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.captured_text = text or ""
        self.source = source
        self.ocr_available = ocr_available
        self.font_px = 20
        self.copied = False
        self.action_result: str = ""  # "" | "to_blank_page" | "edit_in_place"

        self.setStyleSheet(
            "QDialog{background:#0F172A;color:#F8FAFC;}"
            "QLabel#TitleLbl{color:#F8FAFC;font-size:18px;font-weight:800;}"
            "QPushButton[tc=\"font\"]{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:8px;font-size:15px;font-weight:800;min-width:54px;min-height:42px;}"
            "QPushButton[tc=\"font\"]:pressed{background:#2563EB;}"
            "QPushButton[tc=\"act\"]{background:#1E293B;color:#F8FAFC;border:2px solid #38BDF8;"
            "border-radius:10px;font-size:15px;font-weight:800;min-height:50px;padding:0 14px;}"
            "QPushButton[tc=\"act\"]:pressed{background:#2563EB;color:#FFFFFF;}"
            "QPushButton[tc=\"act\"]:disabled{background:#1E293B;color:#64748B;border-color:#334155;}"
            "QPushButton[tc=\"primary\"]{background:#16A34A;color:#FFFFFF;border:2px solid #4ADE80;"
            "border-radius:10px;font-size:15px;font-weight:800;min-height:50px;padding:0 14px;}"
            "QPushButton[tc=\"primary\"]:pressed{background:#15803D;}"
            "QPushButton[tc=\"primary\"]:disabled{background:#1E293B;color:#64748B;border-color:#334155;}"
            "QPushButton[tc=\"close\"]{background:#334155;color:#F8FAFC;border-radius:10px;"
            "font-size:15px;font-weight:700;min-height:50px;min-width:100px;padding:0 16px;}"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        title = QLabel("📋 Seçili Bölge Metni", self)
        title.setObjectName("TitleLbl")
        top.addWidget(title)

        self.badge_lbl = QLabel(self)
        if source == "digital":
            self.badge_lbl.setText("⚡ Dijital Metin")
            self.badge_lbl.setStyleSheet(
                "background:#065F46;color:#A7F3D0;border:1px solid #10B981;"
                "border-radius:8px;padding:4px 10px;font-size:13px;font-weight:800;"
            )
        elif ocr_available:
            self.badge_lbl.setText("🔎 OCR (Taranmış Görsel)")
            self.badge_lbl.setStyleSheet(
                "background:#1E3A8A;color:#BFDBFE;border:1px solid #60A5FA;"
                "border-radius:8px;padding:4px 10px;font-size:13px;font-weight:800;"
            )
        else:
            self.badge_lbl.setText("⚠️ OCR Kurulu Değil")
            self.badge_lbl.setStyleSheet(
                "background:#78350F;color:#FDE68A;border:1px solid #F59E0B;"
                "border-radius:8px;padding:4px 10px;font-size:13px;font-weight:800;"
            )
        top.addWidget(self.badge_lbl)
        top.addStretch(1)

        self.font_minus_btn = QPushButton("A-", self)
        self.font_minus_btn.setProperty("tc", "font")
        self.font_minus_btn.setFocusPolicy(Qt.NoFocus)
        self.font_minus_btn.clicked.connect(lambda: self._step_font(-2))

        self.font_plus_btn = QPushButton("A+", self)
        self.font_plus_btn.setProperty("tc", "font")
        self.font_plus_btn.setFocusPolicy(Qt.NoFocus)
        self.font_plus_btn.clicked.connect(lambda: self._step_font(2))

        top.addWidget(self.font_minus_btn)
        top.addWidget(self.font_plus_btn)
        root.addLayout(top)

        from core.ocr_patch_engine import get_tesseract_status
        tess_info = get_tesseract_status()
        self.guide_lbl = QLabel(self)
        self.guide_lbl.setWordWrap(True)
        self.guide_lbl.setStyleSheet(
            "background:#1E293B;color:#FDE68A;border:1px solid #F59E0B;"
            "border-radius:10px;padding:10px 12px;font-size:13px;font-weight:600;"
        )
        if source == "ocr" and not ocr_available:
            self.guide_lbl.setText(
                "Bu bölge taranmış görseldir (gömülü dijital metin katmanı yok) ve sistemde "
                "Tesseract OCR motoru kurulu değil.\n"
                "• Pardus tahtada taranmış görselleri okumak için: sudo apt install tesseract-ocr tesseract-ocr-tur\n"
                "• Kurulum durumunu üst bardaki 'Bilgi' ekranından görebilir veya '✏️ Yerinde Düzenle' ile "
                "bölge üzerine doğrudan yeni metin yaması yazabilirsiniz."
            )
            root.addWidget(self.guide_lbl)
        elif source == "ocr" and not tess_info.get("turkish", False):
            self.guide_lbl.setText(
                "Not: Sistemde Tesseract kurulu ancak Türkçe dil paketi (tesseract-ocr-tur) eksik olabilir. "
                "Tam Türkçe karakter doğruluğu için 'Bilgi' ekranındaki OCR durumunu kontrol edin."
            )
            root.addWidget(self.guide_lbl)
        else:
            self.guide_lbl.hide()

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet(
            "QScrollArea{background:#F8FAFC;border:2px solid #334155;border-radius:12px;}"
        )
        QScroller.grabGesture(self.scroll.viewport(), QScroller.LeftMouseButtonGesture)

        content = QWidget(self.scroll)
        content.setStyleSheet("background:#F8FAFC;")
        cv = QVBoxLayout(content)
        cv.setContentsMargins(18, 16, 18, 16)
        self.text_lbl = QLabel(content)
        self.text_lbl.setWordWrap(True)
        self.text_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.text_lbl.setTextInteractionFlags(Qt.NoTextInteraction)
        cv.addWidget(self.text_lbl, 1)
        self.scroll.setWidget(content)
        root.addWidget(self.scroll, 1)

        bot = QHBoxLayout()
        bot.setSpacing(8)

        has_txt = bool(self.captured_text.strip())
        self.copy_btn = QPushButton("📋 Panoya Kopyala", self)
        self.copy_btn.setProperty("tc", "primary")
        self.copy_btn.setFocusPolicy(Qt.NoFocus)
        self.copy_btn.setEnabled(has_txt)
        self.copy_btn.clicked.connect(self.copy_to_clipboard)

        self.blank_btn = QPushButton("📄+ Boş Sayfaya Aktar", self)
        self.blank_btn.setProperty("tc", "act")
        self.blank_btn.setFocusPolicy(Qt.NoFocus)
        self.blank_btn.setEnabled(has_txt)
        self.blank_btn.clicked.connect(self._on_to_blank)

        self.edit_btn = QPushButton("✏️ Yerinde Düzenle", self)
        self.edit_btn.setProperty("tc", "act")
        self.edit_btn.setFocusPolicy(Qt.NoFocus)
        self.edit_btn.clicked.connect(self._on_edit_in_place)

        self.close_btn = QPushButton("Kapat", self)
        self.close_btn.setProperty("tc", "close")
        self.close_btn.setFocusPolicy(Qt.NoFocus)
        self.close_btn.clicked.connect(self.reject)

        bot.addWidget(self.copy_btn)
        bot.addWidget(self.blank_btn)
        bot.addWidget(self.edit_btn)
        bot.addStretch(1)
        bot.addWidget(self.close_btn)
        root.addLayout(bot)

        self._refresh_text_view()

    def _step_font(self, delta: int) -> None:
        self.font_px = max(14, min(36, self.font_px + delta))
        self._refresh_text_view()

    def _refresh_text_view(self) -> None:
        if self.captured_text.strip():
            self.text_lbl.setText(self.captured_text)
            self.text_lbl.setStyleSheet(
                "color:#0F172A;font-size:%dpx;font-weight:600;background:transparent;" % self.font_px
            )
        else:
            self.text_lbl.setText("(Seçilen bölgede okunabilir metin bulunamadı.)")
            self.text_lbl.setStyleSheet(
                "color:#64748B;font-size:%dpx;font-style:italic;background:transparent;" % max(15, self.font_px - 2)
            )

    def copy_to_clipboard(self) -> None:
        if not self.captured_text.strip():
            return
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(self.captured_text)
        self.copied = True
        self.copy_btn.setText("✓ Panoya Kopyalandı")

    def _on_to_blank(self) -> None:
        self.action_result = "to_blank_page"
        self.accept()

    def _on_edit_in_place(self) -> None:
        self.action_result = "edit_in_place"
        self.accept()


class _ColorChipBtn(QPushButton):
    """Renk tonu seçim yuvası."""

    def __init__(self, hexcolor: str, tip: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.hexcolor = hexcolor.upper()
        self.setCheckable(True)
        self.setFixedSize(30, 30)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("%s (%s)" % (tip, self.hexcolor))
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")

    def set_hex(self, hexcolor: str) -> None:
        self.hexcolor = hexcolor.upper()
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(2.5, 2.5, self.width() - 5, self.height() - 5)
        p.setBrush(QColor(self.hexcolor))
        if self.isChecked():
            p.setPen(QPen(QColor("#38BDF8"), 3.0))
        else:
            border = "#CBD5E1" if QColor(self.hexcolor).lightness() < 55 else "#475569"
            p.setPen(QPen(QColor(border), 1.5))
        p.drawRoundedRect(r, 7, 7)


class _PatchPreview(QWidget):
    """Gerçek parşömen/doku arka planı ve QTextDocument Serif/Kalın Başlık zengin metin önizlemesi."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(92)
        self.patch = TextPatch((0, 0, 320, 74), "", "#FFFFFF", "#0F172A", 0.0, False, "left")

    def set_patch(self, patch: TextPatch) -> None:
        self.patch = patch
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        outer = QRectF(self.rect())
        p.fillRect(outer, QColor("#1E293B"))

        card = outer.adjusted(8, 6, -8, -6)
        bg_img = self.patch.get_bg_qimage() if self.patch.bg_mode == "texture" else None
        if bg_img is not None and not bg_img.isNull():
            p.save()
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.setClipRect(card)
            p.drawImage(card, bg_img, QRectF(0, 0, bg_img.width(), bg_img.height()))
            p.restore()
            p.setPen(QPen(QColor("#38BDF8"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(card, 7, 7)
        else:
            p.setPen(QPen(QColor("#475569"), 1.5))
            p.setBrush(QColor(self.patch.bg_color))
            p.drawRoundedRect(card, 7, 7)

        inner = card.adjusted(8, 5, -8, -5)
        if inner.width() < 10 or inner.height() < 8:
            return

        txt = self.patch.text or ""
        if not txt.strip():
            p.setPen(QColor("#64748B"))
            p.drawText(inner, Qt.AlignCenter, "(Boş yama — yalnızca eski metni doku/zeminle kapatır)")
            return

        x0, y0, x1, y1 = self.patch.bounds()
        bw = max(24.0, x1 - x0)
        bh = max(16.0, y1 - y0)
        fs_pt = max(6.0, resolve_patch_font_size(self.patch, bw, bh))
        scale = min(inner.width() / bw, inner.height() / bh, 1.45)
        scale = max(0.55, scale)
        doc = build_patch_qtextdocument(self.patch, inner.width() / scale, fs_pt)
        doc_h = doc.size().height() * scale
        y_off = max(0.0, (inner.height() - doc_h) * 0.5)

        p.save()
        p.setClipRect(inner)
        p.translate(inner.left(), inner.top() + y_off)
        p.scale(scale, scale)
        doc.drawContents(p)
        p.restore()


class TextPatchDialog(QDialog):
    """
    ✏️ Metni Düzenle — Akıllı Stil & Doku Koruyucu Yama Düzenleyici.
    - [ 🏛️ Tırnaklı (Kitap/Tarih) ] / [ Modern Düz ]
    - [ B Kalın ], [ B: Başlığı Kalın Yap ], [ I İtalik ]
    - [ 📜 Zemin Dokusunu Koru ] / [ ▭ Düz Renk ]
    - Punto: [-] [+] [Otomatik] ve • Madde İşareti hızlı tuşu
    """

    def __init__(
        self,
        rect: tuple[float, float, float, float],
        initial_text: str = "",
        bg_color: str = "#FFFFFF",
        fg_color: str = "#0F172A",
        font_size: float = 0.0,
        bold: bool = False,
        align: str = "left",
        font_family_kind: str = "sans",
        italic: bool = False,
        lead_bold: bool = False,
        bg_mode: Optional[str] = None,
        bg_png: bytes = b"",
        line_spacing: float = 1.20,
        is_existing: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Akıllı Metin Yaması Düzenle")
        self.setModal(True)
        self.setMinimumSize(740, 610)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        self.patch_rect = rect
        self.bg_hex = (bg_color or "#FFFFFF").upper()
        self.fg_hex = (fg_color or "#0F172A").upper()
        self.font_size = max(0.0, float(font_size))
        self.bold = bool(bold)
        self.italic = bool(italic)
        self.lead_bold = bool(lead_bold)
        self.font_family_kind = "serif" if font_family_kind == "serif" else "sans"
        self.bg_png = bytes(bg_png or b"")
        if bg_mode in ("texture", "solid"):
            self.bg_mode = bg_mode
        else:
            self.bg_mode = "texture" if self.bg_png else "solid"
        self.line_spacing = max(1.0, min(2.0, float(line_spacing or 1.20)))
        self.align = align if align in ("left", "center") else "left"
        self.is_existing = is_existing
        self.delete_requested = False

        self.setStyleSheet(
            "QDialog{background:#0F172A;color:#F8FAFC;}"
            "QLabel#SecLbl{color:#94A3B8;font-size:11px;font-weight:800;}"
            "QPushButton[tp=\"qtok\"]{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:8px;font-size:14px;font-weight:800;min-height:38px;min-width:38px;padding:0 7px;}"
            "QPushButton[tp=\"qtok\"]:pressed{background:#2563EB;color:#FFFFFF;}"
            "QPushButton[tp=\"qdanger\"]{background:#7F1D1D;color:#FEE2E2;border:1px solid #F87171;"
            "border-radius:8px;font-size:13px;font-weight:800;min-height:38px;padding:0 10px;}"
            "QPushButton[tp=\"qdanger\"]:pressed{background:#991B1B;}"
            "QPushButton[tp=\"opt\"]{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:8px;font-size:13px;font-weight:800;min-height:38px;padding:0 10px;}"
            "QPushButton[tp=\"opt\"]:checked{background:#2563EB;color:#FFFFFF;border:2px solid #93C5FD;}"
            "QPushButton[tp=\"opt\"]:disabled{color:#64748B;border-color:#334155;}"
            "QPushButton[tp=\"ok\"]{background:#16A34A;color:#FFFFFF;border:2px solid #4ADE80;"
            "border-radius:10px;font-size:15px;font-weight:800;min-height:46px;padding:0 20px;}"
            "QPushButton[tp=\"cancel\"]{background:#334155;color:#F8FAFC;border-radius:10px;"
            "font-size:14px;font-weight:700;min-height:46px;padding:0 16px;}"
            "QPushButton[tp=\"remove\"]{background:#B91C1C;color:#FFFFFF;border:1px solid #FCA5A5;"
            "border-radius:10px;font-size:14px;font-weight:800;min-height:46px;padding:0 14px;}"
            "QPlainTextEdit{background:#F8FAFC;color:#0F172A;border:2px solid #38BDF8;"
            "border-radius:10px;font-size:17px;font-weight:600;padding:8px;}"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(7)

        # 1) Hızlı Madde İşareti / Şık / Rakam Şeridi
        qlbl = QLabel("HIZLI MADDE / ŞIK / RAKAM EKLE (Klavyesiz Düzeltme)", self)
        qlbl.setObjectName("SecLbl")
        root.addWidget(qlbl)

        self.quick_buttons: dict[str, QPushButton] = {}
        row_opts = QHBoxLayout()
        row_opts.setSpacing(4)
        for tok, lbl in (
            ("• ", "•"),
            ("A) ", "A)"),
            ("B) ", "B)"),
            ("C) ", "C)"),
            ("D) ", "D)"),
            ("E) ", "E)"),
            (": ", ":"),
            ("✓", "✓"),
            ("✗", "✗"),
        ):
            b = QPushButton(lbl, self)
            b.setProperty("tp", "qtok")
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _c=False, t=tok: self.insert_token(t))
            self.quick_buttons[lbl] = b
            row_opts.addWidget(b)

        self.backspace_btn = QPushButton("⌫ Sil", self)
        self.backspace_btn.setProperty("tp", "qtok")
        self.backspace_btn.setFocusPolicy(Qt.NoFocus)
        self.backspace_btn.clicked.connect(self.backspace_once)
        row_opts.addWidget(self.backspace_btn)

        self.clear_all_btn = QPushButton("Tümünü Temizle", self)
        self.clear_all_btn.setProperty("tp", "qdanger")
        self.clear_all_btn.setFocusPolicy(Qt.NoFocus)
        self.clear_all_btn.clicked.connect(self.clear_text)
        row_opts.addWidget(self.clear_all_btn)
        row_opts.addStretch(1)
        root.addLayout(row_opts)

        row_digits = QHBoxLayout()
        row_digits.setSpacing(4)
        for d_str in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", ".", ",", " "):
            lbl = "Boşluk" if d_str == " " else d_str
            b = QPushButton(lbl, self)
            b.setProperty("tp", "qtok")
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _c=False, t=d_str: self.insert_token(t))
            self.quick_buttons[lbl] = b
            row_digits.addWidget(b)
        row_digits.addStretch(1)
        root.addLayout(row_digits)

        # 2) Çok satırlı metin düzenleyici (mevcut metin dolu ve seçili olarak gelir)
        self.editor = QPlainTextEdit(self)
        self.editor.setPlainText(initial_text or "")
        self.editor.setMinimumHeight(96)
        if initial_text:
            self.editor.selectAll()
        else:
            cursor = self.editor.textCursor()
            cursor.movePosition(QTextCursor.End)
            self.editor.setTextCursor(cursor)
        self.editor.textChanged.connect(self._sync_ui)
        root.addWidget(self.editor, 1)

        # 3) Yazı Tipi Ailesi (Tırnaklı Kitap/Tarih vs Modern Düz) + Arka Plan Dokusu Koruma
        style_row1 = QHBoxLayout()
        style_row1.setSpacing(6)

        self.serif_btn = QPushButton("🏛️ Tırnaklı (Kitap/Tarih)", self)
        self.serif_btn.setProperty("tp", "opt")
        self.serif_btn.setCheckable(True)
        self.serif_btn.setFocusPolicy(Qt.NoFocus)
        self.serif_btn.clicked.connect(lambda: self.set_font_family_kind("serif"))
        style_row1.addWidget(self.serif_btn)

        self.sans_btn = QPushButton("Modern Düz", self)
        self.sans_btn.setProperty("tp", "opt")
        self.sans_btn.setCheckable(True)
        self.sans_btn.setFocusPolicy(Qt.NoFocus)
        self.sans_btn.clicked.connect(lambda: self.set_font_family_kind("sans"))
        style_row1.addWidget(self.sans_btn)

        style_row1.addSpacing(8)
        self.bg_texture_btn = QPushButton("📜 Zemin Dokusunu Koru", self)
        self.bg_texture_btn.setProperty("tp", "opt")
        self.bg_texture_btn.setCheckable(True)
        self.bg_texture_btn.setFocusPolicy(Qt.NoFocus)
        self.bg_texture_btn.setEnabled(bool(self.bg_png))
        self.bg_texture_btn.clicked.connect(lambda: self.set_bg_mode("texture"))
        style_row1.addWidget(self.bg_texture_btn)

        self.bg_solid_btn = QPushButton("▭ Düz Renk", self)
        self.bg_solid_btn.setProperty("tp", "opt")
        self.bg_solid_btn.setCheckable(True)
        self.bg_solid_btn.setFocusPolicy(Qt.NoFocus)
        self.bg_solid_btn.clicked.connect(lambda: self.set_bg_mode("solid"))
        style_row1.addWidget(self.bg_solid_btn)
        style_row1.addStretch(1)
        root.addLayout(style_row1)

        # 4) Vurgu, Kalın Başlık (:), İtalik, Punto ve Hizalama
        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(5)

        self.bold_btn = QPushButton("B Kalın", self)
        self.bold_btn.setProperty("tp", "opt")
        self.bold_btn.setCheckable(True)
        self.bold_btn.setFocusPolicy(Qt.NoFocus)
        self.bold_btn.clicked.connect(self._toggle_bold)
        fmt_row.addWidget(self.bold_btn)

        self.lead_bold_btn = QPushButton("B: Başlığı Kalın Yap", self)
        self.lead_bold_btn.setProperty("tp", "opt")
        self.lead_bold_btn.setCheckable(True)
        self.lead_bold_btn.setFocusPolicy(Qt.NoFocus)
        self.lead_bold_btn.clicked.connect(self._toggle_lead_bold)
        fmt_row.addWidget(self.lead_bold_btn)

        self.italic_btn = QPushButton("I İtalik", self)
        self.italic_btn.setProperty("tp", "opt")
        self.italic_btn.setCheckable(True)
        self.italic_btn.setFocusPolicy(Qt.NoFocus)
        self.italic_btn.clicked.connect(self._toggle_italic)
        fmt_row.addWidget(self.italic_btn)

        fmt_row.addSpacing(6)
        pt_lbl = QLabel("Punto:", self)
        pt_lbl.setStyleSheet("color:#E2E8F0;font-size:13px;font-weight:700;")
        fmt_row.addWidget(pt_lbl)

        self.pt_minus_btn = QPushButton("−", self)
        self.pt_minus_btn.setProperty("tp", "qtok")
        self.pt_minus_btn.setFocusPolicy(Qt.NoFocus)
        self.pt_minus_btn.clicked.connect(lambda: self._step_pt(-1.5))
        fmt_row.addWidget(self.pt_minus_btn)

        self.pt_val_lbl = QLabel("Oto", self)
        self.pt_val_lbl.setAlignment(Qt.AlignCenter)
        self.pt_val_lbl.setMinimumWidth(58)
        self.pt_val_lbl.setStyleSheet(
            "background:#1E293B;color:#38BDF8;border:1px solid #334155;"
            "border-radius:8px;padding:4px 6px;font-size:13px;font-weight:800;"
        )
        fmt_row.addWidget(self.pt_val_lbl)

        self.pt_plus_btn = QPushButton("+", self)
        self.pt_plus_btn.setProperty("tp", "qtok")
        self.pt_plus_btn.setFocusPolicy(Qt.NoFocus)
        self.pt_plus_btn.clicked.connect(lambda: self._step_pt(1.5))
        fmt_row.addWidget(self.pt_plus_btn)

        self.auto_pt_btn = QPushButton("Otomatik", self)
        self.auto_pt_btn.setProperty("tp", "opt")
        self.auto_pt_btn.setCheckable(True)
        self.auto_pt_btn.setFocusPolicy(Qt.NoFocus)
        self.auto_pt_btn.clicked.connect(self._toggle_auto_pt)
        fmt_row.addWidget(self.auto_pt_btn)

        self.align_left_btn = QPushButton("⬅ Sol", self)
        self.align_left_btn.setProperty("tp", "opt")
        self.align_left_btn.setCheckable(True)
        self.align_left_btn.setFocusPolicy(Qt.NoFocus)
        self.align_left_btn.clicked.connect(lambda: self.set_align("left"))
        fmt_row.addWidget(self.align_left_btn)

        self.align_center_btn = QPushButton("⬌ Orta", self)
        self.align_center_btn.setProperty("tp", "opt")
        self.align_center_btn.setFocusPolicy(Qt.NoFocus)
        self.align_center_btn.clicked.connect(lambda: self.set_align("center"))
        fmt_row.addWidget(self.align_center_btn)
        fmt_row.addStretch(1)
        root.addLayout(fmt_row)

        # 5) Zemin Rengi & Yazı Rengi
        bg_row = QHBoxLayout()
        bg_row.setSpacing(4)
        bg_lbl = QLabel("Zemin Rengi:", self)
        bg_lbl.setStyleSheet("color:#E2E8F0;font-size:12px;font-weight:700;min-width:86px;")
        bg_row.addWidget(bg_lbl)

        self.sampled_bg_chip = _ColorChipBtn(self.bg_hex, "Örneklenen Zemin", self)
        self.sampled_bg_chip.clicked.connect(lambda: self.set_bg_color(self.sampled_bg_chip.hexcolor, switch_solid=True))
        bg_row.addWidget(self.sampled_bg_chip)

        self.bg_chips: dict[str, _ColorChipBtn] = {}
        for hx, name in PAPER_TONES:
            ch = _ColorChipBtn(hx, name, self)
            ch.clicked.connect(lambda _c=False, h=hx: self.set_bg_color(h, switch_solid=True))
            self.bg_chips[hx.upper()] = ch
            bg_row.addWidget(ch)

        self.custom_bg_btn = QPushButton("🎨 Özel", self)
        self.custom_bg_btn.setProperty("tp", "opt")
        self.custom_bg_btn.setFocusPolicy(Qt.NoFocus)
        self.custom_bg_btn.clicked.connect(self._pick_custom_bg)
        bg_row.addWidget(self.custom_bg_btn)
        bg_row.addStretch(1)
        root.addLayout(bg_row)

        fg_row = QHBoxLayout()
        fg_row.setSpacing(4)
        fg_lbl = QLabel("Yazı Rengi:", self)
        fg_lbl.setStyleSheet("color:#E2E8F0;font-size:12px;font-weight:700;min-width:86px;")
        fg_row.addWidget(fg_lbl)

        self.sampled_fg_chip = _ColorChipBtn(self.fg_hex, "Örneklenen Yazı", self)
        self.sampled_fg_chip.clicked.connect(lambda: self.set_fg_color(self.sampled_fg_chip.hexcolor))
        fg_row.addWidget(self.sampled_fg_chip)

        self.fg_chips: dict[str, _ColorChipBtn] = {}
        for hx, name in INK_TONES:
            ch = _ColorChipBtn(hx, name, self)
            ch.clicked.connect(lambda _c=False, h=hx: self.set_fg_color(h))
            self.fg_chips[hx.upper()] = ch
            fg_row.addWidget(ch)

        self.custom_fg_btn = QPushButton("🎨 Özel", self)
        self.custom_fg_btn.setProperty("tp", "opt")
        self.custom_fg_btn.setFocusPolicy(Qt.NoFocus)
        self.custom_fg_btn.clicked.connect(self._pick_custom_fg)
        fg_row.addWidget(self.custom_fg_btn)
        fg_row.addStretch(1)
        root.addLayout(fg_row)

        # 6) Canlı Doku + Zengin Stil Önizlemesi
        prev_lbl = QLabel("CANLI ÖNİZLEME (Gerçek Zemin Dokusu + Seçili Yazı Stili)", self)
        prev_lbl.setObjectName("SecLbl")
        root.addWidget(prev_lbl)
        self.preview = _PatchPreview(self)
        root.addWidget(self.preview)

        # 7) Onay / Kaldır / İptal
        bot = QHBoxLayout()
        bot.setSpacing(10)
        self.remove_btn = QPushButton("🗑️ Yamayı Kaldır", self)
        self.remove_btn.setProperty("tp", "remove")
        self.remove_btn.setFocusPolicy(Qt.NoFocus)
        self.remove_btn.clicked.connect(self._on_remove)
        self.remove_btn.setVisible(bool(is_existing))
        bot.addWidget(self.remove_btn)

        bot.addStretch(1)
        cancel_btn = QPushButton("Vazgeç", self)
        cancel_btn.setProperty("tp", "cancel")
        cancel_btn.setFocusPolicy(Qt.NoFocus)
        cancel_btn.clicked.connect(self.reject)
        bot.addWidget(cancel_btn)

        self.apply_btn = QPushButton("✓ Yamayı Uygula", self)
        self.apply_btn.setProperty("tp", "ok")
        self.apply_btn.setFocusPolicy(Qt.NoFocus)
        self.apply_btn.clicked.connect(self.accept)
        bot.addWidget(self.apply_btn)
        root.addLayout(bot)

        self._sync_ui()

    # ---- hızlı düzenleme ve stil yardımcıları
    def insert_token(self, token: str) -> None:
        cur = self.editor.textCursor()
        cur.insertText(token)
        self.editor.setTextCursor(cur)
        self._sync_ui()

    def backspace_once(self) -> None:
        cur = self.editor.textCursor()
        if cur.hasSelection():
            cur.removeSelectedText()
        else:
            cur.deletePreviousChar()
        self.editor.setTextCursor(cur)
        self._sync_ui()

    def clear_text(self) -> None:
        self.editor.clear()
        self._sync_ui()

    def set_font_family_kind(self, kind: str) -> None:
        self.font_family_kind = "serif" if kind == "serif" else "sans"
        self._sync_ui()

    def set_bg_mode(self, mode: str) -> None:
        if mode == "texture" and self.bg_png:
            self.bg_mode = "texture"
        else:
            self.bg_mode = "solid"
        self._sync_ui()

    def set_bg_color(self, hexc: str, switch_solid: bool = False) -> None:
        self.bg_hex = hexc.upper()
        if switch_solid:
            self.bg_mode = "solid"
        self._sync_ui()

    def set_fg_color(self, hexc: str) -> None:
        self.fg_hex = hexc.upper()
        self._sync_ui()

    def _pick_custom_bg(self) -> None:
        picked = self._choose_color(self.bg_hex)
        if picked:
            self.sampled_bg_chip.set_hex(picked)
            self.set_bg_color(picked, switch_solid=True)

    def _pick_custom_fg(self) -> None:
        picked = self._choose_color(self.fg_hex)
        if picked:
            self.sampled_fg_chip.set_hex(picked)
            self.set_fg_color(picked)

    def _choose_color(self, initial_hex: str) -> Optional[str]:
        if PATCH_COLOR_HOOK is not None:
            return PATCH_COLOR_HOOK(initial_hex)
        dlg = TouchColorDialog(initial_hex, self)
        if dlg.exec_() == QDialog.Accepted:
            return dlg.selected_hex.upper()
        return None

    def _toggle_auto_pt(self) -> None:
        if self.font_size > 0.0:
            self.font_size = 0.0
        else:
            x0, y0, x1, y1 = self.patch_rect
            self.font_size = max(10.0, round(resolve_patch_font_size(self.build_patch(), max(20.0, x1 - x0), max(16.0, y1 - y0)), 1))
        self._sync_ui()

    def _step_pt(self, delta: float) -> None:
        if self.font_size <= 0.0:
            x0, y0, x1, y1 = self.patch_rect
            base = resolve_patch_font_size(self.build_patch(), max(20.0, x1 - x0), max(16.0, y1 - y0))
            self.font_size = round(max(7.0, min(64.0, base + delta)), 1)
        else:
            self.font_size = round(max(7.0, min(64.0, self.font_size + delta)), 1)
        self._sync_ui()

    def _toggle_bold(self) -> None:
        self.bold = self.bold_btn.isChecked()
        if self.bold:
            self.lead_bold = False
        self._sync_ui()

    def _toggle_lead_bold(self) -> None:
        self.lead_bold = self.lead_bold_btn.isChecked()
        if self.lead_bold:
            self.bold = False
        self._sync_ui()

    def _toggle_italic(self) -> None:
        self.italic = self.italic_btn.isChecked()
        self._sync_ui()

    def set_align(self, align: str) -> None:
        self.align = "center" if align == "center" else "left"
        self._sync_ui()

    def _on_remove(self) -> None:
        self.delete_requested = True
        self.accept()

    def build_patch(self) -> TextPatch:
        return TextPatch(
            rect=self.patch_rect,
            text=self.editor.toPlainText(),
            bg_color=self.bg_hex,
            fg_color=self.fg_hex,
            font_size=self.font_size,
            bold=self.bold,
            align=self.align,
            font_family_kind=self.font_family_kind,
            italic=self.italic,
            lead_bold=self.lead_bold,
            bg_mode=self.bg_mode if (self.bg_mode == "texture" and self.bg_png) else "solid",
            bg_png=self.bg_png,
            line_spacing=self.line_spacing,
        )

    def _sync_ui(self) -> None:
        self.serif_btn.setChecked(self.font_family_kind == "serif")
        self.sans_btn.setChecked(self.font_family_kind == "sans")
        self.bg_texture_btn.setEnabled(bool(self.bg_png))
        self.bg_texture_btn.setChecked(self.bg_mode == "texture" and bool(self.bg_png))
        self.bg_solid_btn.setChecked(self.bg_mode != "texture" or not bool(self.bg_png))

        is_solid = self.bg_solid_btn.isChecked()
        self.sampled_bg_chip.setChecked(is_solid and self.bg_hex not in self.bg_chips)
        for hx, ch in self.bg_chips.items():
            ch.setChecked(is_solid and hx == self.bg_hex)
            ch.update()
        self.sampled_bg_chip.update()

        self.sampled_fg_chip.setChecked(self.fg_hex not in self.fg_chips)
        for hx, ch in self.fg_chips.items():
            ch.setChecked(hx == self.fg_hex)
            ch.update()
        self.sampled_fg_chip.update()

        is_auto = self.font_size <= 0.0
        self.auto_pt_btn.setChecked(is_auto)
        self.pt_val_lbl.setText("Oto" if is_auto else ("%.1f pt" % self.font_size).replace(".0 pt", " pt"))
        self.bold_btn.setChecked(self.bold)
        self.lead_bold_btn.setChecked(self.lead_bold and not self.bold)
        self.italic_btn.setChecked(self.italic)
        self.align_left_btn.setChecked(self.align == "left")
        self.align_center_btn.setChecked(self.align == "center")
        self.preview.set_patch(self.build_patch())
