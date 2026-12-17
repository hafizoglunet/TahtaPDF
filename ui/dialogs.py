# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Hakkında Penceresi (www.hafizoglu.net Künyesi) ve Yardımcı Diyaloglar.
"""

import os
import sys
import threading
from typing import Optional

from PyQt5.QtCore import QT_VERSION_STR, QSettings, QUrl, Qt
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QDesktopServices, QGuiApplication
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QGridLayout,
    QScrollArea,
    QScroller,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from core import (
    APP_AUTHOR,
    APP_COPYRIGHT,
    APP_EMAIL,
    APP_LICENSE,
    APP_LICENSE_NAME,
    APP_NAME,
    APP_SOURCE_URL,
    APP_VERSION,
    APP_WEBSITE,
)
from core.system_integration import (
    create_desktop_shortcut,
    has_desktop_shortcut,
    is_default_pdf_reader,
    is_linux_platform,
    set_as_default_pdf_reader,
)
from ui.icons import make_app_logo_pixmap


def _open_url(url: str) -> bool:
    from core.qr_link_helper import open_external_url
    return bool(open_external_url(url))


WEBSITE_URL = "https://" + APP_WEBSITE  # https://www.hafizoglu.net
UPDATE_FETCH = None  # testlerde sahte getirici atanır (None = gerçek ağ isteği, timeout=4 sn)
_APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_text_file(*names: str) -> str:
    for name in names:
        p = os.path.join(_APP_ROOT, name)
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    return fh.read()
            except OSError:
                continue
    return ""


class LicenseDialog(QDialog):
    """Sanal klavyeyi tetiklemeyen salt okunur lisans, garanti reddi ve üçüncü taraf bildirimleri penceresi."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super(LicenseDialog, self).__init__(parent)
        self.setWindowTitle("{} — Lisans ve Bildirimler".format(APP_NAME))
        self.setModal(True)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.resize(760, 600)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        head = QLabel(
            "<b>{} v{}</b> — {}<br>"
            "Bu program özgür yazılımdır: {} (<code>{}</code>) koşulları altında yeniden dağıtabilir "
            "ve/veya değiştirebilirsiniz. Program <b>HİÇBİR GARANTİ OLMAKSIZIN</b> sunulur.".format(
                APP_NAME, APP_VERSION, APP_COPYRIGHT, APP_LICENSE_NAME, APP_LICENSE
            ),
            self,
        )
        head.setWordWrap(True)
        head.setStyleSheet("color:#0F172A; font-size:13px;")
        root.addWidget(head)

        notices = _read_text_file("THIRD_PARTY_NOTICES.md")
        license_txt = _read_text_file("LICENSE", os.path.join("licenses", "AGPL-3.0.txt"))
        body = []
        if notices:
            body.append(notices)
        else:
            body.append("Üçüncü taraf bildirimleri dosyası (THIRD_PARTY_NOTICES.md) bulunamadı.")
        body.append("\n\n---\n\n# Lisans Metni (LICENSE)\n\n")
        body.append(license_txt or "Lisans dosyası bulunamadı: " + APP_SOURCE_URL)
        self.text_view = QTextBrowser(self)
        self.text_view.setReadOnly(True)
        self.text_view.setFocusPolicy(Qt.NoFocus)
        self.text_view.setOpenExternalLinks(False)
        self.text_view.setPlainText("".join(body))
        self.text_view.setStyleSheet("font-size:12px;")
        QScroller.grabGesture(self.text_view.viewport(), QScroller.LeftMouseButtonGesture)
        root.addWidget(self.text_view, 1)

        row = QHBoxLayout()
        src_btn = QPushButton("💻 Kaynak Kodu Sayfasını Aç", self)
        src_btn.setMinimumHeight(46)
        src_btn.setFocusPolicy(Qt.NoFocus)
        src_btn.clicked.connect(lambda: _open_url(APP_SOURCE_URL))
        row.addWidget(src_btn)
        row.addStretch(1)
        close_btn = QPushButton("Kapat", self)
        close_btn.setMinimumSize(130, 46)
        close_btn.setFocusPolicy(Qt.NoFocus)
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        root.addLayout(row)


class AboutDialog(QDialog):
    updateResult = pyqtSignal(str, str, str)
    """Geliştirici künyesini ve teknik mimari bilgilerini gösteren Hakkında penceresi."""

    def __init__(self, parent: Optional[QWidget] = None, home_dir: Optional[str] = None,
                 platform_override: Optional[str] = None) -> None:
        super(AboutDialog, self).__init__(parent)
        self._home_dir = home_dir
        self._platform_override = platform_override
        self._latest_download_url = WEBSITE_URL
        self.setWindowTitle("{} Hakkında".format(APP_NAME))
        self.setModal(True)
        self.setMinimumWidth(540)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._build_ui()
        self._refresh_sys_status()

    def _refresh_sys_status(self, note: str = "") -> None:
        if not is_linux_platform(self._platform_override):
            base_txt = (
                "ℹ️ Masaüstü .desktop kısayolu ve varsayılan PDF okuyucu kaydı "
                "Pardus / Linux ETAP ortamında aktiftir (Windows bilgi modu)."
            )
            self.sys_status_lbl.setText((note + " — " + base_txt) if note else base_txt)
            return
        has_sc = has_desktop_shortcut(self._home_dir, self._platform_override)
        is_def = is_default_pdf_reader(self._home_dir, self._platform_override)
        sc_txt = "✅ Masaüstü kısayolu hazır" if has_sc else "⚪ Masaüstü kısayolu eklenmedi"
        df_txt = "✅ Varsayılan PDF okuyucu aktif" if is_def else "⚪ Varsayılan PDF okuyucu değil"
        summary = "{}   •   {}".format(sc_txt, df_txt)
        if note:
            summary = "{}  ({})".format(summary, note)
        self.sys_status_lbl.setText(summary)

    def _on_create_shortcut(self) -> None:
        ok, msg = create_desktop_shortcut(self._home_dir, self._platform_override)
        self._refresh_sys_status("Kısayol eklendi" if ok else msg)

    def _on_set_default_pdf(self) -> None:
        ok, msg = set_as_default_pdf_reader(self._home_dir, self._platform_override)
        self._refresh_sys_status("Varsayılan yapıldı" if ok else msg)

    def _relayout_dialog(self) -> None:
        self.update_lbl.updateGeometry()
        if self.layout() is not None:
            self.layout().activate()
        self.adjustSize()

    def _check_update(self) -> None:
        self.update_btn.setEnabled(False)
        self.download_update_btn.hide()
        self.update_lbl.setStyleSheet(
            "background-color: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; "
            "border-radius: 8px; padding: 10px 12px; font-size: 13px; font-weight: 600;"
        )
        self.update_lbl.setText("Kontrol ediliyor…")
        self.update_lbl.show()
        self._relayout_dialog()
        fetch = UPDATE_FETCH

        def work() -> None:
            from core.updater import check_update_details
            st, msg, durl = check_update_details(APP_VERSION, fetch)
            try:
                self.updateResult.emit(st, msg, durl)
            except RuntimeError:                           # pencere kapandıysa sessizce çık
                pass
        threading.Thread(target=work, daemon=True).start()

    def _show_update(self, status: str, msg: str, download_url: str = "") -> None:
        self.update_btn.setEnabled(True)
        self._latest_download_url = (download_url or "").strip() or WEBSITE_URL
        if status == "latest":
            css = (
                "background-color: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
                "border-radius: 8px; padding: 10px 12px; font-size: 13px; font-weight: 700;"
            )
        elif status == "new":
            css = (
                "background-color: #DBEAFE; color: #1E3A8A; border: 1px solid #93C5FD; "
                "border-radius: 8px; padding: 10px 12px; font-size: 13px; font-weight: 700;"
            )
        else:
            css = (
                "background-color: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; "
                "border-radius: 8px; padding: 10px 12px; font-size: 13px; font-weight: 600;"
            )
        self.update_lbl.setStyleSheet(css)
        self.update_lbl.setText(msg)
        self.update_lbl.setVisible(bool(msg))
        self.download_update_btn.setVisible(status == "new")
        self._relayout_dialog()

    def _copy_email(self) -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(APP_EMAIL)
        self.copy_email_btn.setText("✓ Kopyalandı")

    def _build_ui(self) -> None:
        dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        # Üst Başlık ve Vektörel Logo
        header_row = QHBoxLayout()
        header_row.setSpacing(16)

        logo_lbl = QLabel(self)
        logo_lbl.setPixmap(make_app_logo_pixmap(size=84, dpr=dpr))
        logo_lbl.setFixedSize(88, 88)
        logo_lbl.setAlignment(Qt.AlignCenter)
        header_row.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)

        app_title = QLabel(
            "<span style='font-size:22px; font-weight:800; color:#0F172A;'>{}</span> "
            "<span style='font-size:13px; font-weight:600; color:#2563EB;'>v{}</span>".format(
                APP_NAME, APP_VERSION
            ),
            self,
        )
        title_col.addWidget(app_title)

        subtitle = QLabel(
            "MEB Etkileşimli Tahtalar (Faz 1 / 2 / 3 / 4) ve Pardus 23.4 / 23.5 ETAP için "
            "hafif, dokunmatik öncelikli PDF sunum ve ders işleme uygulaması.",
            self,
        )
        subtitle.setStyleSheet("color: #334155; font-size: 13px;")
        subtitle.setWordWrap(True)
        title_col.addWidget(subtitle)

        header_row.addLayout(title_col, 1)
        layout.addLayout(header_row)

        # Geliştirici Künyesi Kartı
        credit_card = QFrame(self)
        credit_card.setStyleSheet(
            "QFrame { background-color: #0F172A; border-radius: 10px; border: 1px solid #334155; }"
        )
        credit_layout = QVBoxLayout(credit_card)
        credit_layout.setContentsMargins(16, 14, 16, 14)
        credit_layout.setSpacing(6)

        author_lbl = QLabel(
            "<span style='color:#94A3B8; font-size:12px;'>GELİŞTİRİCİ</span><br>"
            "<span style='color:#F8FAFC; font-size:17px; font-weight:700;'>{}</span>".format(
                APP_AUTHOR
            ),
            credit_card,
        )
        credit_layout.addWidget(author_lbl)

        web_row = QHBoxLayout()
        web_lbl = QLabel(
            "<span style='color:#60A5FA; font-size:15px; font-weight:700;'>{}</span>".format(
                APP_WEBSITE
            ),
            credit_card,
        )
        web_row.addWidget(web_lbl, 1)

        visit_btn = QPushButton("Web Sitesini Aç", credit_card)
        visit_btn.setMinimumHeight(42)
        visit_btn.setCursor(Qt.PointingHandCursor)
        visit_btn.setStyleSheet(
            "QPushButton { background-color: #2563EB; color: #FFFFFF; border-radius: 7px; "
            "padding: 6px 14px; font-size: 13px; font-weight: 700; border: none; }"
            "QPushButton:hover { background-color: #1D4ED8; }"
        )
        visit_btn.clicked.connect(
            lambda: _open_url(WEBSITE_URL)
        )
        web_row.addWidget(visit_btn)
        credit_layout.addLayout(web_row)

        mail_row = QHBoxLayout()
        self.email_lbl = QLabel(
            "<span style='color:#94A3B8; font-size:12px;'>İLETİŞİM:</span> "
            "<span style='color:#E2E8F0; font-size:13px; font-weight:700;'>{}</span>".format(APP_EMAIL),
            credit_card,
        )
        self.email_lbl.setFocusPolicy(Qt.NoFocus)
        self.email_lbl.setTextInteractionFlags(Qt.NoTextInteraction)
        mail_row.addWidget(self.email_lbl, 1)

        self.copy_email_btn = QPushButton("📧 E-posta Kopyala", credit_card)
        self.copy_email_btn.setMinimumHeight(38)
        self.copy_email_btn.setFocusPolicy(Qt.NoFocus)
        self.copy_email_btn.setCursor(Qt.PointingHandCursor)
        self.copy_email_btn.setStyleSheet(
            "QPushButton { background-color: #1E293B; color: #E2E8F0; border-radius: 7px; "
            "padding: 5px 12px; font-size: 12px; font-weight: 700; border: 1px solid #475569; }"
            "QPushButton:hover { background-color: #334155; }"
        )
        self.copy_email_btn.clicked.connect(self._copy_email)
        mail_row.addWidget(self.copy_email_btn)
        credit_layout.addLayout(mail_row)
        layout.addWidget(credit_card)

        # Lisans (GPLv3/AGPLv3 madde 5(d) "Uygun Yasal Bildirimler") ve kaynak kodu erişimi
        lic_box = QFrame(self)
        lic_box.setStyleSheet(
            "QFrame { background-color: #ECFDF5; border: 1px solid #6EE7B7; border-radius: 10px; }"
        )
        lic_lay = QVBoxLayout(lic_box)
        lic_lay.setContentsMargins(12, 10, 12, 10)
        lic_lay.setSpacing(8)
        self.license_lbl = QLabel(
            "<b>Özgür yazılım</b> — {} &bull; Lisans: <b>{}</b><br>"
            "Bu program HİÇBİR GARANTİ OLMAKSIZIN sunulur; lisans koşulları altında kullanabilir, "
            "inceleyebilir, değiştirebilir ve paylaşabilirsiniz.".format(APP_COPYRIGHT, APP_LICENSE),
            lic_box,
        )
        self.license_lbl.setWordWrap(True)
        self.license_lbl.setStyleSheet(
            "color: #065F46; font-size: 12px; border: none; background: transparent;"
        )
        lic_lay.addWidget(self.license_lbl)
        lic_btns = QHBoxLayout()
        lic_btns.setSpacing(8)
        self.license_btn = QPushButton("📜 Lisans ve Bildirimler", lic_box)
        self.source_btn = QPushButton("💻 Kaynak Kodu", lic_box)
        for b in (self.license_btn, self.source_btn):
            b.setMinimumHeight(44)
            b.setFocusPolicy(Qt.NoFocus)
            b.setStyleSheet(
                "QPushButton { background-color: #047857; color: #FFFFFF; border-radius: 8px; "
                "font-size: 13px; font-weight: 700; padding: 6px 12px; border: none; }"
                "QPushButton:hover { background-color: #065F46; }"
            )
            lic_btns.addWidget(b, 1)
        self.license_btn.clicked.connect(lambda: LicenseDialog(self).exec_())
        self.source_btn.clicked.connect(lambda: _open_url(APP_SOURCE_URL))
        lic_lay.addLayout(lic_btns)
        layout.addWidget(lic_box)

        # Sistem ve Performans Özeti
        py_ver = "{}.{}.{}".format(
            sys.version_info[0], sys.version_info[1], sys.version_info[2]
        )
        import fitz
        from core.ocr_patch_engine import get_tesseract_status
        fitz_short = "PyMuPDF %s" % (getattr(fitz, "pymupdf_version", None)
                                     or getattr(fitz, "VersionBind", None)
                                     or getattr(fitz, "__version__", "?"))

        ocr_info = get_tesseract_status()
        ocr_color = "#15803D" if (ocr_info["available"] and ocr_info["turkish"]) else (
            "#B45309" if ocr_info["available"] else "#475569"
        )
        tech_lbl = QLabel(
            "<b>Mimari:</b> Saf 2D CPU Raster &bull; 4 Sayfalık Kayan Pencere Belleği (Sliding Window)<br>"
            "<b>Çalışma Ortamı:</b> Python {} &bull; Qt {} &bull; {}<br>"
            "<b>Akıllı Metin / OCR:</b> <span style='color:{}; font-weight:700;'>{}</span>".format(
                py_ver, QT_VERSION_STR, fitz_short, ocr_color, ocr_info["label"]
            ),
            self,
        )
        tech_lbl.setStyleSheet(
            "background-color: #E2E8F0; color: #1E293B; border-radius: 8px; "
            "padding: 10px 12px; font-size: 12px;"
        )
        tech_lbl.setWordWrap(True)
        layout.addWidget(tech_lbl)

        # Pardus / ETAP Masaüstü Kısayolu ve Varsayılan PDF Okuyucu Kontrolleri
        sys_box = QFrame(self)
        sys_box.setStyleSheet(
            "QFrame { background-color: #F1F5F9; border: 1px solid #CBD5E1; border-radius: 10px; }"
        )
        sys_lay = QVBoxLayout(sys_box)
        sys_lay.setContentsMargins(12, 10, 12, 10)
        sys_lay.setSpacing(8)
        sys_btn_row = QHBoxLayout()
        sys_btn_row.setSpacing(8)

        self.shortcut_btn = QPushButton("📌 Masaüstüne Kısayol Ekle", sys_box)
        self.shortcut_btn.setMinimumHeight(46)
        self.shortcut_btn.setFocusPolicy(Qt.NoFocus)
        self.shortcut_btn.setStyleSheet(
            "QPushButton { background-color: #1E293B; color: #F8FAFC; border-radius: 8px; "
            "font-size: 13px; font-weight: 700; padding: 6px 12px; border: none; }"
            "QPushButton:hover { background-color: #334155; }"
            "QPushButton:pressed { background-color: #2563EB; }"
        )
        self.shortcut_btn.clicked.connect(self._on_create_shortcut)
        sys_btn_row.addWidget(self.shortcut_btn, 1)

        self.default_pdf_btn = QPushButton("📄 Varsayılan PDF Okuyucu Yap", sys_box)
        self.default_pdf_btn.setMinimumHeight(46)
        self.default_pdf_btn.setFocusPolicy(Qt.NoFocus)
        self.default_pdf_btn.setStyleSheet(
            "QPushButton { background-color: #1D4ED8; color: #FFFFFF; border-radius: 8px; "
            "font-size: 13px; font-weight: 700; padding: 6px 12px; border: none; }"
            "QPushButton:hover { background-color: #2563EB; }"
            "QPushButton:pressed { background-color: #1E40AF; }"
        )
        self.default_pdf_btn.clicked.connect(self._on_set_default_pdf)
        sys_btn_row.addWidget(self.default_pdf_btn, 1)
        sys_lay.addLayout(sys_btn_row)

        self.sys_status_lbl = QLabel("", sys_box)
        self.sys_status_lbl.setWordWrap(True)
        self.sys_status_lbl.setStyleSheet(
            "color: #334155; font-size: 12px; font-weight: 600; border: none; background: transparent;"
        )
        sys_lay.addWidget(self.sys_status_lbl)
        layout.addWidget(sys_box)

        # Güncelleme kontrolü: YALNIZCA tıklanınca, ayrı iş parçacığında (arka planda hiçbir şey çalışmaz)
        upd_col = QVBoxLayout()
        upd_col.setSpacing(8)
        upd_btns = QHBoxLayout()
        upd_btns.setSpacing(8)
        self.update_btn = QPushButton("🔄 Güncelleme Kontrol Et", self)
        self.update_btn.setMinimumHeight(46)
        self.update_btn.setFocusPolicy(Qt.NoFocus)
        self.update_btn.setStyleSheet(
            "QPushButton { background-color: #0891B2; color: #FFFFFF; border-radius: 8px; "
            "font-size: 14px; font-weight: 700; padding: 6px 16px; border: none; }"
            "QPushButton:hover { background-color: #0E7490; }"
            "QPushButton:disabled { background-color: #94A3B8; }"
        )
        self.update_btn.clicked.connect(self._check_update)
        upd_btns.addWidget(self.update_btn)

        self.download_update_btn = QPushButton("🌐 İndirme Sayfasını Aç", self)
        self.download_update_btn.setMinimumHeight(46)
        self.download_update_btn.setFocusPolicy(Qt.NoFocus)
        self.download_update_btn.setStyleSheet(
            "QPushButton { background-color: #16A34A; color: #FFFFFF; border-radius: 8px; "
            "font-size: 14px; font-weight: 700; padding: 6px 16px; border: none; }"
            "QPushButton:hover { background-color: #15803D; }"
        )
        self.download_update_btn.clicked.connect(lambda: _open_url(self._latest_download_url))
        self.download_update_btn.hide()
        upd_btns.addWidget(self.download_update_btn)
        upd_btns.addStretch(1)
        upd_col.addLayout(upd_btns)

        self.update_lbl = QLabel("", self)
        self.update_lbl.setWordWrap(True)
        self.update_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.update_lbl.setStyleSheet(
            "background-color: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; "
            "border-radius: 8px; padding: 10px 12px; font-size: 13px; font-weight: 600;"
        )
        self.update_lbl.hide()
        upd_col.addWidget(self.update_lbl)
        layout.addLayout(upd_col)
        self.updateResult.connect(self._show_update)

        # Kapat Butonu (Dokunmatik >= 46px)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        close_btn = QPushButton("Kapat", self)
        close_btn.setMinimumSize(130, 48)
        close_btn.setStyleSheet(
            "QPushButton { background-color: #1E293B; color: #F8FAFC; border-radius: 8px; "
            "font-size: 14px; font-weight: 700; padding: 6px 20px; }"
            "QPushButton:hover { background-color: #334155; }"
        )
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


class FirstRunSetupDialog(QDialog):
    """
    Pardus / Linux ilk çalıştırmada sanal klavyeyi tetiklemeden açılan
    dokunmatik masaüstü kısayolu ve varsayılan PDF okuyucu onay penceresi.
    """

    SETTINGS_KEY = "first_run_setup_done"

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        home_dir: Optional[str] = None,
        platform_override: Optional[str] = None,
        settings: Optional[QSettings] = None,
    ) -> None:
        super(FirstRunSetupDialog, self).__init__(parent)
        self._home_dir = home_dir
        self._platform_override = platform_override
        self._settings = settings
        self.applied_shortcut = False
        self.applied_default_pdf = False

        self.setWindowTitle("{} — İlk Kurulum Tercihleri".format(APP_NAME))
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet(
            "QDialog { background-color: #0F172A; color: #F8FAFC; }"
            "QLabel#FirstTitle { color: #F8FAFC; font-size: 20px; font-weight: 800; }"
            "QLabel#FirstSub { color: #CBD5E1; font-size: 14px; }"
            "QCheckBox { background-color: #1E293B; color: #F8FAFC; border: 2px solid #334155; "
            "border-radius: 12px; padding: 14px 16px; font-size: 16px; font-weight: 700; spacing: 12px; }"
            "QCheckBox:checked { background-color: #1E3A8A; border: 2px solid #60A5FA; color: #FFFFFF; }"
            "QCheckBox::indicator { width: 24px; height: 24px; }"
            "QPushButton#FirstApply { background-color: #16A34A; color: #FFFFFF; border: 2px solid #4ADE80; "
            "border-radius: 10px; font-size: 16px; font-weight: 800; min-height: 52px; padding: 0 22px; }"
            "QPushButton#FirstApply:pressed { background-color: #15803D; }"
            "QPushButton#FirstSkip { background-color: #1E293B; color: #CBD5E1; border: 1px solid #475569; "
            "border-radius: 10px; font-size: 15px; font-weight: 700; min-height: 52px; padding: 0 18px; }"
            "QPushButton#FirstSkip:pressed { background-color: #334155; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(14)
        dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
        logo = QLabel(self)
        logo.setPixmap(make_app_logo_pixmap(size=64, dpr=dpr))
        logo.setFixedSize(68, 68)
        logo.setAlignment(Qt.AlignCenter)
        head.addWidget(logo)

        hcol = QVBoxLayout()
        hcol.setSpacing(4)
        t_lbl = QLabel("{} Hızlı Tahta Kurulumu".format(APP_NAME), self)
        t_lbl.setObjectName("FirstTitle")
        s_lbl = QLabel(
            "Etkileşimli tahtada PDF ders notlarını tek dokunuşla açmak için aşağıdaki "
            "seçenekleri onaylayabilirsiniz (istediğiniz zaman Bilgi penceresinden değiştirebilirsiniz).",
            self,
        )
        s_lbl.setObjectName("FirstSub")
        s_lbl.setWordWrap(True)
        hcol.addWidget(t_lbl)
        hcol.addWidget(s_lbl)
        head.addLayout(hcol, 1)
        root.addLayout(head)

        self.shortcut_chk = QCheckBox("Masaüstüne TahtaPDF kısayolu ekle", self)
        self.shortcut_chk.setChecked(True)
        self.shortcut_chk.setFocusPolicy(Qt.NoFocus)
        root.addWidget(self.shortcut_chk)

        self.default_pdf_chk = QCheckBox("PDF dosyalarını varsayılan olarak TahtaPDF ile aç", self)
        self.default_pdf_chk.setChecked(True)
        self.default_pdf_chk.setFocusPolicy(Qt.NoFocus)
        root.addWidget(self.default_pdf_chk)

        brow = QHBoxLayout()
        brow.setSpacing(10)
        self.skip_btn = QPushButton("Şimdi Değil", self)
        self.skip_btn.setObjectName("FirstSkip")
        self.skip_btn.setFocusPolicy(Qt.NoFocus)
        self.skip_btn.clicked.connect(self._on_skip)
        brow.addWidget(self.skip_btn)
        brow.addStretch(1)

        self.apply_btn = QPushButton("Uygula ve Başla", self)
        self.apply_btn.setObjectName("FirstApply")
        self.apply_btn.setFocusPolicy(Qt.NoFocus)
        self.apply_btn.clicked.connect(self._on_apply)
        brow.addWidget(self.apply_btn)
        root.addLayout(brow)

    def _mark_done(self) -> None:
        qs = self._settings if self._settings is not None else QSettings("Hafizoglu", "TahtaPDF")
        qs.setValue(self.SETTINGS_KEY, True)
        qs.sync()

    def _on_apply(self) -> None:
        if self.shortcut_chk.isChecked():
            ok_sc, _ = create_desktop_shortcut(self._home_dir, self._platform_override)
            self.applied_shortcut = ok_sc
        if self.default_pdf_chk.isChecked():
            ok_df, _ = set_as_default_pdf_reader(self._home_dir, self._platform_override)
            self.applied_default_pdf = ok_df
        self._mark_done()
        self.accept()

    def _on_skip(self) -> None:
        self._mark_done()
        self.reject()



_DLG_CSS = """
QPushButton[tp="card"] { background:#E2E8F0; color:#0F172A; border:2px solid #CBD5E1; border-radius:10px;
    font-size:15px; font-weight:700; padding:6px 12px; text-align:left; min-height:44px; }
QPushButton[tp="card"]:checked { background:#2563EB; color:#FFFFFF; border:2px solid #1E40AF; }
QPushButton[tp="card"]:disabled { color:#94A3B8; }
QPushButton[tp="step"] { background:#1E293B; color:#FFFFFF; border:none; border-radius:10px; font-size:24px; font-weight:800; }
QPushButton[tp="step"]:pressed { background:#2563EB; }
QPushButton[tp="step"]:disabled { background:#CBD5E1; color:#94A3B8; }
QPushButton[tp="stepval"] { background:#FFFFFF; color:#0F172A; border:2px solid #2563EB; border-radius:10px;
    font-size:19px; font-weight:800; min-width:92px; }
QPushButton[tp="stepval"]:disabled { border-color:#CBD5E1; color:#94A3B8; }
QPushButton[tp="quick"] { background:#E2E8F0; color:#0F172A; border:1px solid #94A3B8; border-radius:8px;
    font-size:15px; font-weight:700; min-width:46px; min-height:44px; }
QPushButton[tp="quick"]:pressed { background:#2563EB; color:#FFFFFF; }
QPushButton[tp="ok"] { background:#16A34A; color:#FFFFFF; border:2px solid #4ADE80; border-radius:10px;
    font-size:16px; font-weight:800; min-height:50px; }
QPushButton[tp="cancel"] { background:#1E293B; color:#F8FAFC; border-radius:10px; font-size:15px; font-weight:700; min-height:50px; }
QFrame#MiniNumpad { background:#0F172A; border-radius:12px; }
QLabel#MiniNumpadDisplay { background:#020617; color:#F8FAFC; border:2px solid #3B82F6; border-radius:8px;
    font-size:18px; font-weight:800; padding:4px 10px; }
QPushButton[tp="np"] { background:#1E293B; color:#F8FAFC; border:1px solid #334155; border-radius:8px;
    font-size:18px; font-weight:800; min-height:46px; min-width:54px; }
QPushButton[tp="np"]:pressed { background:#2563EB; }
QPushButton[tp="npok"] { background:#2563EB; color:#FFFFFF; border:2px solid #60A5FA; border-radius:8px;
    font-size:15px; font-weight:800; min-height:46px; }
"""


class Stepper(QWidget):
    """[-] [değer] [+]  — değere dokununca mini numpad açılır (metin kutusu yok)."""
    changed = pyqtSignal(int)
    numpadRequested = pyqtSignal(object)

    def __init__(self, lo: int, hi: int, value: int, caption: str = "", parent: Optional[QWidget] = None) -> None:
        super(Stepper, self).__init__(parent)
        self.lo, self.hi, self.caption = lo, max(lo, hi), caption
        self._v = max(self.lo, min(self.hi, value))
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.minus = QPushButton("−", self)
        self.plus = QPushButton("+", self)
        self.val = QPushButton(str(self._v), self)
        for b, tp in ((self.minus, "step"), (self.plus, "step"), (self.val, "stepval")):
            b.setProperty("tp", tp)
            b.setFocusPolicy(Qt.NoFocus)
        self.minus.setFixedSize(52, 48)
        self.plus.setFixedSize(52, 48)
        self.val.setMinimumHeight(48)
        self.minus.clicked.connect(lambda: self.setValue(self._v - 1))
        self.plus.clicked.connect(lambda: self.setValue(self._v + 1))
        self.val.clicked.connect(lambda: self.numpadRequested.emit(self))
        h.addWidget(self.minus)
        h.addWidget(self.val)
        h.addWidget(self.plus)

    def value(self) -> int:
        return self._v

    def setValue(self, v: int) -> None:
        v = max(self.lo, min(self.hi, int(v)))
        self.val.setText(str(v))
        if v != self._v:
            self._v = v
            self.changed.emit(v)


class NumpadPanel(QFrame):
    """Pencere içi mini dokunmatik 0-9 tuş takımı (sistem klavyesini tetiklemez)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super(NumpadPanel, self).__init__(parent)
        self.setObjectName("MiniNumpad")
        self._stepper: Optional[Stepper] = None
        self._buf = ""
        g = QGridLayout(self)
        g.setContentsMargins(10, 10, 10, 10)
        g.setSpacing(6)
        self.display = QLabel("", self)
        self.display.setObjectName("MiniNumpadDisplay")
        g.addWidget(self.display, 0, 0, 1, 7)
        for i, d in enumerate("1234567890"):
            b = QPushButton(d, self)
            b.setProperty("tp", "np")
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _c=False, ch=d: self._digit(ch))
            g.addWidget(b, 1 + i // 5, i % 5)
        back = QPushButton("Sil", self)
        back.setProperty("tp", "np")
        back.setFocusPolicy(Qt.NoFocus)
        back.clicked.connect(self._back)
        g.addWidget(back, 1, 5, 1, 2)
        self.ok_btn = QPushButton("Tamam", self)
        self.ok_btn.setProperty("tp", "npok")
        self.ok_btn.setFocusPolicy(Qt.NoFocus)
        self.ok_btn.clicked.connect(self.commit)
        g.addWidget(self.ok_btn, 2, 5, 1, 2)
        self.hide()

    def open_for(self, stepper: Stepper) -> None:
        self._stepper, self._buf = stepper, ""
        self._refresh()
        self.show()

    def _refresh(self) -> None:
        s = self._stepper
        cap = s.caption if s else ""
        self.display.setText("%s: %s   (%d - %d)" % (cap, self._buf or "–", s.lo, s.hi) if s else "")

    def _digit(self, ch: str) -> None:
        if self._stepper and len(self._buf) < len(str(self._stepper.hi)):
            if not self._buf and ch == "0":
                return
            self._buf += ch
            self._refresh()

    def _back(self) -> None:
        self._buf = self._buf[:-1]
        self._refresh()

    def commit(self) -> None:
        if self._stepper and self._buf:
            self._stepper.setValue(int(self._buf))
        self._buf = ""
        self.hide()


class _TouchDialog(QDialog):
    """Kaydırılabilir içerik + satır içi mini numpad + Tamam/İptal. Hiçbir metin giriş kutusu içermez."""

    def __init__(self, title: str, ok_text: str, parent: Optional[QWidget] = None) -> None:
        super(_TouchDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setStyleSheet(_DLG_CSS)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(8)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.cv = QVBoxLayout(self.content)
        self.cv.setContentsMargins(0, 0, 8, 0)
        self.cv.setSpacing(10)
        self._scroll.setWidget(self.content)
        QScroller.grabGesture(self._scroll.viewport(), QScroller.LeftMouseButtonGesture)
        root.addWidget(self._scroll, 1)
        self.numpad = NumpadPanel(self)
        root.addWidget(self.numpad)
        row = QHBoxLayout()
        cancel = QPushButton("İptal", self)
        cancel.setProperty("tp", "cancel")
        cancel.clicked.connect(self.reject)
        ok = QPushButton(ok_text, self)
        ok.setProperty("tp", "ok")
        ok.clicked.connect(self._commit_clicked)
        row.addWidget(cancel, 1)
        row.addWidget(ok, 2)
        root.addLayout(row)

    def bind(self, stepper: Stepper) -> Stepper:
        stepper.numpadRequested.connect(self.numpad.open_for)
        return stepper

    def label(self, text: str, size: int = 14) -> QLabel:
        lb = QLabel(text, self.content)
        lb.setStyleSheet("font-size:%dpx; font-weight:800; color:#0F172A;" % size)
        lb.setWordWrap(True)
        return lb

    def card(self, text: str, checked: bool = False) -> QPushButton:
        b = QPushButton(text, self.content)
        b.setProperty("tp", "card")
        b.setCheckable(True)
        b.setChecked(checked)
        b.setFocusPolicy(Qt.NoFocus)
        return b

    def size_to_content(self, width: int = 600) -> None:
        self.content.adjustSize()
        screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry().height() if screen else 800
        h = min(self.content.sizeHint().height() + 150, avail - 60)
        self.resize(width, max(360, h))

    def _commit_clicked(self) -> None:
        self.numpad.commit()  # açık numpad'deki değer kaybolmasın
        self._commit()

    def _commit(self) -> None:  # alt sınıflar
        self.accept()


class PositionPicker(QWidget):
    """Ekleme konumu: sonrasına / öncesine / en başa / en sona / belirli sayfanın arkasına."""

    def __init__(self, dlg: _TouchDialog, current: int, total: int, blank: bool) -> None:
        super(PositionPicker, self).__init__(dlg.content)
        self.current, self.total = current, total
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        end_txt = "Sayfa %d sonrası" % total if blank else "Sayfa %d arkasına" % total
        start_txt = "1. sayfa olarak" if blank else "1. sayfanın önüne"
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for key, text in (
            ("after", "Bu sayfanın arkasına (Sayfa %d sonrası)" % current),
            ("before", "Bu sayfanın önüne (Sayfa %d öncesi)" % current),
            ("start", "En başa (%s)" % start_txt),
            ("end", "En sona (%s)" % end_txt),
        ):
            b = dlg.card(text, key == "after")
            self.group.addButton(b)
            self.buttons[key] = b
            v.addWidget(b)
        row = QHBoxLayout()
        sp = dlg.card("Belirli sayfanın arkasına:")
        self.group.addButton(sp)
        self.buttons["specific"] = sp
        row.addWidget(sp, 1)
        self.stepper = dlg.bind(Stepper(1, total, current, "Sayfa No", self))
        self.stepper.changed.connect(lambda _v: sp.setChecked(True))
        row.addWidget(self.stepper)
        v.addLayout(row)

    def select(self, key: str) -> None:
        self.buttons[key].setChecked(True)

    def insert_at(self) -> int:
        """0-tabanlı ekleme indeksi: 0 = en başa, total = en sona."""
        if self.buttons["before"].isChecked():
            return self.current - 1
        if self.buttons["start"].isChecked():
            return 0
        if self.buttons["end"].isChecked():
            return self.total
        if self.buttons["specific"].isChecked():
            return self.stepper.value()
        return self.current


class BlankPageDialog(_TouchDialog):
    """Çoklu boş sayfa: tür + adet + ekleme konumu."""

    def __init__(self, current_page_1based: int, total_pages: int, parent: Optional[QWidget] = None) -> None:
        super(BlankPageDialog, self).__init__("Boş Sayfa Ekle", "Ekle", parent)
        self.kind, self.count, self.insert_at = "white", 1, current_page_1based
        self.cv.addWidget(self.label("Sayfa Türü"))
        row = QHBoxLayout()
        self.type_group = QButtonGroup(self)
        self.type_buttons: dict[str, QPushButton] = {}
        for k, t in (("white", "Beyaz"), ("grid", "Kareli"), ("lines", "Çizgili")):
            b = self.card(t, k == "white")
            b.setMinimumHeight(64)
            self.type_group.addButton(b)
            self.type_buttons[k] = b
            row.addWidget(b)
        self.cv.addLayout(row)
        self.cv.addWidget(self.label("Adet (1 - 20)"))
        row = QHBoxLayout()
        self.count_stepper = self.bind(Stepper(1, 20, 1, "Adet", self.content))
        row.addWidget(self.count_stepper)
        row.addSpacing(10)
        for n in (1, 2, 3, 5):
            q = QPushButton(str(n), self.content)
            q.setProperty("tp", "quick")
            q.setFocusPolicy(Qt.NoFocus)
            q.clicked.connect(lambda _c=False, n=n: self.count_stepper.setValue(n))
            row.addWidget(q)
        row.addStretch(1)
        self.cv.addLayout(row)
        self.cv.addWidget(self.label("Ekleme Konumu"))
        self.picker = PositionPicker(self, current_page_1based, total_pages, True)
        self.cv.addWidget(self.picker)
        self.size_to_content()

    def _commit(self) -> None:
        for k, b in self.type_buttons.items():
            if b.isChecked():
                self.kind = k
        self.count = self.count_stepper.value()
        self.insert_at = self.picker.insert_at()
        self.accept()


class InsertPdfDialog(_TouchDialog):
    """Başka bir PDF'ten tüm sayfaları ya da seçilen aralığı istenen konuma ekler."""

    def __init__(self, src_path: str, src_page_count: int, current_page_1based: int, dst_total_pages: int,
                 parent: Optional[QWidget] = None) -> None:
        super(InsertPdfDialog, self).__init__("PDF Ekle", "Ekle", parent)
        m = src_page_count
        self.from_page, self.to_page, self.insert_at = 0, m - 1, current_page_1based
        self.cv.addWidget(self.label("%s  (%d sayfa)" % (os.path.basename(src_path), m), 15))
        self.cv.addWidget(self.label("Alınacak Sayfalar"))
        self.range_group = QButtonGroup(self)
        self.all_btn = self.card("Tüm Sayfalar (1 - %d)" % m, True)
        self.range_btn = self.card("Belirli Aralık: Başlangıç - Bitiş")
        self.range_group.addButton(self.all_btn)
        self.range_group.addButton(self.range_btn)
        self.cv.addWidget(self.all_btn)
        self.cv.addWidget(self.range_btn)
        row = QHBoxLayout()
        self.start_stepper = self.bind(Stepper(1, m, 1, "Başlangıç", self.content))
        self.end_stepper = self.bind(Stepper(1, m, m, "Bitiş", self.content))
        row.addWidget(self.start_stepper)
        dash = QLabel("–", self.content)
        dash.setStyleSheet("font-size:22px; font-weight:800;")
        row.addWidget(dash)
        row.addWidget(self.end_stepper)
        row.addStretch(1)
        self.cv.addLayout(row)
        self.start_stepper.changed.connect(self._start_changed)
        self.end_stepper.changed.connect(self._end_changed)
        self.cv.addWidget(self.label("Eklenecek Konum"))
        self.picker = PositionPicker(self, current_page_1based, dst_total_pages, False)
        self.cv.addWidget(self.picker)
        self.size_to_content()

    def _start_changed(self, v: int) -> None:
        self.range_btn.setChecked(True)
        if v > self.end_stepper.value():
            self.end_stepper.setValue(v)

    def _end_changed(self, v: int) -> None:
        self.range_btn.setChecked(True)
        if v < self.start_stepper.value():
            self.start_stepper.setValue(v)

    def _commit(self) -> None:
        if self.range_btn.isChecked():
            self.from_page = self.start_stepper.value() - 1
            self.to_page = self.end_stepper.value() - 1
        else:
            self.from_page, self.to_page = 0, self.start_stepper.hi - 1
        self.insert_at = self.picker.insert_at()
        self.accept()


class RangeSelectDialog(_TouchDialog):
    """Çekmecede Aralık Seç: Başlangıç - Bitiş (1-tabanlı)."""

    def __init__(self, total_pages: int, parent: Optional[QWidget] = None) -> None:
        super(RangeSelectDialog, self).__init__("Aralık Seç", "Seç", parent)
        self.start, self.end = 1, total_pages
        self.cv.addWidget(self.label("İşaretlenecek sayfa aralığı (1 - %d)" % total_pages))
        row = QHBoxLayout()
        self.start_stepper = self.bind(Stepper(1, total_pages, 1, "Başlangıç", self.content))
        self.end_stepper = self.bind(Stepper(1, total_pages, total_pages, "Bitiş", self.content))
        row.addWidget(self.start_stepper)
        row.addWidget(QLabel("–", self.content))
        row.addWidget(self.end_stepper)
        row.addStretch(1)
        self.cv.addLayout(row)
        self.cv.addStretch(1)
        self.resize(560, 330)

    def _commit(self) -> None:
        a, b = self.start_stepper.value(), self.end_stepper.value()
        self.start, self.end = min(a, b), max(a, b)
        self.accept()


class SaveChoiceDialog(QDialog):
    """Kaydet: orijinal (temiz) PDF'i korumak için varsayılan olarak çözümlü kopya önerir."""

    def __init__(self, copy_name: str, parent: Optional[QWidget] = None) -> None:
        super(SaveChoiceDialog, self).__init__(parent)
        self.setWindowTitle("Kaydet")
        self.setModal(True)
        self.choice = ""  # "copy" | "overwrite" | ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        t = QLabel("Çizimleriniz nasıl kaydedilsin?", self)
        t.setStyleSheet("font-size:17px; font-weight:800; color:#0F172A;")
        lay.addWidget(t)
        hint = QLabel("Özgün PDF bozulmasın diye çözümlü kopya önerilir.", self)
        hint.setStyleSheet("color:#334155; font-size:13px;")
        lay.addWidget(hint)

        main = QPushButton("📄 Çözümlü Kopya Kaydet (%s)" % copy_name, self)
        main.setObjectName("SaveChoiceMain")
        main.setMinimumSize(420, 60)
        main.setDefault(True)
        main.clicked.connect(lambda: self._pick("copy"))
        lay.addWidget(main)

        over = QPushButton("💾 Üzerine Yaz", self)
        over.setProperty("dlgRole", "choice")
        over.setMinimumHeight(56)
        over.clicked.connect(lambda: self._pick("overwrite"))
        lay.addWidget(over)

        cancel = QPushButton("İptal", self)
        cancel.setMinimumHeight(50)
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)

    def _pick(self, choice: str) -> None:
        self.choice = choice
        self.accept()


class LinkOpenDialog(QDialog):
    """
    Karekod (QR) veya bağlantı algılandığında sanal klavyeyi tetiklemeden açılan
    dokunmatik onay penceresi: [ 🌐 Tarayıcıda Aç ], [ 📋 Adresi Kopyala ], [ İptal ].
    """

    def __init__(self, target_url_or_text: str, source: str = "qr", parent: Optional[QWidget] = None) -> None:
        super(LinkOpenDialog, self).__init__(parent)
        self.raw_value = (target_url_or_text or "").strip()
        self.source = source
        self.opened = False
        self.copied = False

        is_url = self.raw_value.lower().startswith(("http://", "https://", "mailto:"))
        badge_map = {
            "qr": "📷 Karekod (QR) Bağlantısı Algılandı",
            "qr_text": "📷 Karekod (QR) İçeriği Okundu",
            "uri": "🔗 PDF Bağlantısı Algılandı",
            "text_url": "🌐 Sayfa İçi Web Adresi Algılandı",
        }
        title_txt = badge_map.get(source, "🌐 Bağlantı Algılandı")

        self.setWindowTitle(APP_NAME)
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet(
            "QDialog { background-color: #0F172A; color: #F8FAFC; }"
            "QLabel#LinkBadge { color: #38BDF8; font-size: 16px; font-weight: 800; }"
            "QFrame#LinkBox { background-color: #020617; border: 2px solid #334155; border-radius: 12px; }"
            "QLabel#LinkUrl { color: #F8FAFC; font-size: 15px; font-weight: 700; padding: 12px 14px; }"
            "QPushButton#LinkOpenBtn { background-color: #16A34A; color: #FFFFFF; border: 2px solid #4ADE80; "
            "border-radius: 10px; font-size: 15px; font-weight: 800; min-height: 50px; padding: 0 18px; }"
            "QPushButton#LinkOpenBtn:pressed { background-color: #15803D; }"
            "QPushButton#LinkCopyBtn { background-color: #1D4ED8; color: #FFFFFF; border: 2px solid #60A5FA; "
            "border-radius: 10px; font-size: 15px; font-weight: 800; min-height: 50px; padding: 0 16px; }"
            "QPushButton#LinkCopyBtn:pressed { background-color: #1E40AF; }"
            "QPushButton#LinkCancelBtn { background-color: #1E293B; color: #CBD5E1; border: 1px solid #475569; "
            "border-radius: 10px; font-size: 15px; font-weight: 700; min-height: 50px; padding: 0 16px; }"
            "QPushButton#LinkCancelBtn:pressed { background-color: #334155; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        badge_lbl = QLabel(title_txt, self)
        badge_lbl.setObjectName("LinkBadge")
        root.addWidget(badge_lbl)

        box = QFrame(self)
        box.setObjectName("LinkBox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        self.url_lbl = QLabel(self.raw_value, box)
        self.url_lbl.setObjectName("LinkUrl")
        self.url_lbl.setWordWrap(True)
        self.url_lbl.setFocusPolicy(Qt.NoFocus)
        bl.addWidget(self.url_lbl)
        root.addWidget(box)

        brow = QHBoxLayout()
        brow.setSpacing(8)
        self.cancel_btn = QPushButton("İptal", self)
        self.cancel_btn.setObjectName("LinkCancelBtn")
        self.cancel_btn.setFocusPolicy(Qt.NoFocus)
        self.cancel_btn.clicked.connect(self.reject)
        brow.addWidget(self.cancel_btn)
        brow.addStretch(1)

        self.copy_btn = QPushButton("📋 Adresi Kopyala", self)
        self.copy_btn.setObjectName("LinkCopyBtn")
        self.copy_btn.setFocusPolicy(Qt.NoFocus)
        self.copy_btn.clicked.connect(self._on_copy)
        brow.addWidget(self.copy_btn)

        self.open_btn = QPushButton("🌐 Tarayıcıda Aç", self)
        self.open_btn.setObjectName("LinkOpenBtn")
        self.open_btn.setFocusPolicy(Qt.NoFocus)
        self.open_btn.setVisible(is_url)
        self.open_btn.clicked.connect(self._on_open)
        brow.addWidget(self.open_btn)
        root.addLayout(brow)

    def _on_copy(self) -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(self.raw_value)
        self.copied = True
        self.accept()

    def _on_open(self) -> None:
        self.opened = _open_url(self.raw_value)
        self.accept()
