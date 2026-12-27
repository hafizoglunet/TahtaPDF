# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Sınıf Işığına Uygun Yüksek Kontrastlı QSS Tema Tanımları.

Güneşli/aydınlık sınıf ortamlarında uzaktan okunabilirlik ve dokunmatik
geri bildirim için optimize edilmiştir.
"""


import os
from PyQt5.QtGui import QFontDatabase


def ensure_app_fonts() -> None:
    """Başsız (offscreen / minimal X11) ortamda sistem fontu kayıtlı değilse TrueType font yükler."""
    try:
        db = QFontDatabase()
        if db.families():
            return
        for cand in (
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ):
            if os.path.isfile(cand):
                QFontDatabase.addApplicationFont(cand)
    except Exception:
        pass


# Hızlı kalem renk paleti (Kırmızı, Mavi, Siyah)
PEN_COLORS = {
    "red": ("#EF4444", "Kırmızı Kalem"),
    "blue": ("#38BDF8", "Açık Mavi Kalem"),
    "yellow": ("#FACC15", "Sarı Kalem (koyu zemin için)"),
    "black": ("#0F172A", "Siyah Kalem"),
}


APP_STYLESHEET = """
QMainWindow {
    background-color: #CBD5E1;
}

/* ==================== ÜST ÖĞRETMEN ŞERİDİ ==================== */
QFrame#TopBar {
    background-color: #0F172A;
    border-bottom: 2px solid #1E293B;
}

QFrame#TopBarDivider {
    background-color: #334155;
    min-width: 2px;
    max-width: 2px;
    margin-top: 9px;
    margin-bottom: 9px;
}

QPushButton[barRole="action"],
QPushButton[barRole="tool"],
QToolButton[barRole="action"],
QToolButton[barRole="tool"] {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton[barRole="action"]:hover,
QPushButton[barRole="tool"]:hover,
QToolButton[barRole="action"]:hover,
QToolButton[barRole="tool"]:hover {
    background-color: #334155;
    border-color: #475569;
}

QPushButton[barRole="action"]:pressed,
QPushButton[barRole="tool"]:pressed,
QToolButton[barRole="action"]:pressed,
QToolButton[barRole="tool"]:pressed {
    background-color: #0B1120;
}

QPushButton[barRole="action"]:disabled,
QPushButton[barRole="tool"]:disabled,
QToolButton[barRole="action"]:disabled,
QToolButton[barRole="tool"]:disabled {
    background-color: #151F32;
    color: #64748B;
    border-color: #1E293B;
}

QPushButton[barRole="tool"]:checked,
QToolButton[barRole="tool"]:checked {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 2px solid #93C5FD;
}

/* Altlı Üstlü Kompakt +/- Yakınlaştırma Bloğu */
QFrame#ZoomStack {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
}

QFrame#ZoomStack:disabled {
    background-color: #151F32;
    border-color: #1E293B;
}

QFrame#ZoomStackDivider {
    background-color: #334155;
    min-height: 1px;
    max-height: 1px;
    border: none;
}

QToolButton#ZoomInBtn {
    background-color: transparent;
    border: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 0px;
}

QToolButton#ZoomOutBtn {
    background-color: transparent;
    border: none;
    border-bottom-left-radius: 7px;
    border-bottom-right-radius: 7px;
    padding: 0px;
}

QToolButton#ZoomInBtn:hover,
QToolButton#ZoomOutBtn:hover {
    background-color: #334155;
}

QToolButton#ZoomInBtn:pressed,
QToolButton#ZoomOutBtn:pressed {
    background-color: #2563EB;
}

/* Sayfa Göstergesi [14 / 240] */
QPushButton#PageIndicatorBtn {
    background-color: #020617;
    color: #F8FAFC;
    border: 2px solid #475569;
    border-radius: 8px;
    min-width: 64px;
    padding: 0 8px;
    font-size: 14px;
    font-weight: 700;
}

QPushButton#PageIndicatorBtn:hover {
    border-color: #60A5FA;
    background-color: #0F172A;
}

QPushButton#PageIndicatorBtn:disabled {
    color: #64748B;
    border-color: #1E293B;
}

/* Hızlı Renk Noktası Butonları */
QPushButton[barRole="colorDot"] {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 2px;
}
QToolButton#MiniToolsBtn { padding-left: 11px; padding-right: 2px; }

QPushButton[barRole="colorDot"]:hover {
    background-color: #334155;
}

QPushButton[barRole="colorDot"]:checked {
    background-color: #1E3A8A;
    border: 2px solid #93C5FD;
}

/* Sunum (F5) Belirgin Yeşil Vurgu Butonu */
QPushButton#PresentBtn,
QToolButton#PresentBtn {
    background-color: #16A34A;
    color: #FFFFFF;
    border: 2px solid #4ADE80;
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#PresentBtn:hover,
QToolButton#PresentBtn:hover {
    background-color: #15803D;
}

QPushButton#PresentBtn:pressed,
QToolButton#PresentBtn:pressed {
    background-color: #166534;
}

/* ==================== KAYDIRMA ÇUBUKLARI ==================== */
QScrollBar:vertical {
    background: #CBD5E1;
    width: 16px;
    margin: 2px;
    border-radius: 7px;
}

QScrollBar::handle:vertical {
    background: #64748B;
    min-height: 44px;
    border-radius: 7px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #CBD5E1;
    height: 16px;
    margin: 2px;
    border-radius: 7px;
}

QScrollBar::handle:horizontal {
    background: #64748B;
    min-width: 44px;
    border-radius: 7px;
}

QScrollBar::handle:horizontal:hover {
    background: #475569;
}

QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ==================== NUMPAD POPUP ==================== */
QFrame#NumpadContainer {
    background-color: #0F172A;
    border: 2px solid #475569;
    border-radius: 14px;
}

QLabel#NumpadTitle {
    color: #CBD5E1;
    font-size: 13px;
    font-weight: 600;
}

QLabel#NumpadDisplay {
    background-color: #020617;
    color: #F8FAFC;
    border: 2px solid #3B82F6;
    border-radius: 9px;
    padding: 8px 12px;
    font-size: 22px;
    font-weight: 700;
}

QPushButton[numpadRole="digit"],
QPushButton[numpadRole="util"] {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 9px;
    font-size: 19px;
    font-weight: 700;
}

QPushButton[numpadRole="util"] {
    background-color: #334155;
    font-size: 16px;
}

QPushButton[numpadRole="digit"]:hover,
QPushButton[numpadRole="util"]:hover {
    background-color: #475569;
}

QPushButton[numpadRole="digit"]:pressed,
QPushButton[numpadRole="util"]:pressed {
    background-color: #2563EB;
}

QPushButton#NumpadGoBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 2px solid #60A5FA;
    border-radius: 9px;
    font-size: 16px;
    font-weight: 700;
}

QPushButton#NumpadGoBtn:hover {
    background-color: #1D4ED8;
}

/* ==================== DİYALOGLAR ==================== */
QDialog {
    background-color: #F8FAFC;
    color: #0F172A;
}

QToolTip {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #475569;
    padding: 6px 10px;
    font-size: 13px;
}
"""


# ==================== Faz 2/3 EK STİLLER ====================
APP_STYLESHEET += """
/* Yüzen Sunum Hapı */
QFrame#PillFrame {
    background-color: rgba(15, 23, 42, 240);
    border: 2px solid #475569;
    border-radius: 18px;
}
QToolButton[pillRole="tool"], QToolButton[pillRole="nav"], QToolButton[pillRole="util"] {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 10px;
    font-size: 11px;
    font-weight: 700;
    padding: 2px;
}
QToolButton#MiniToolsBtn { padding-left: 11px; padding-right: 2px; }
QToolButton[pillRole="nav"] { background-color: #1D4ED8; border: 2px solid #60A5FA; font-size: 12px; }
QToolButton[pillRole="tool"]:hover, QToolButton[pillRole="util"]:hover { background-color: #334155; }
QToolButton[pillRole="tool"]:pressed, QToolButton[pillRole="util"]:pressed, QToolButton[pillRole="nav"]:pressed { background-color: #0B1120; }
QToolButton[pillRole="tool"]:checked { background-color: #2563EB; border: 2px solid #93C5FD; color: #FFFFFF; }
QToolButton#PillFinish {
    background-color: #DC2626; color: #FFFFFF; border: 2px solid #FCA5A5;
    border-radius: 10px; font-size: 14px; font-weight: 800;
}
QToolButton#PillFinish:pressed { background-color: #991B1B; }
QToolButton#PillBadge {
    background-color: #16A34A; border: 3px solid #4ADE80; border-radius: 32px;
}
QPushButton[pillRole="dot"] { background: transparent; border: none; }
QPushButton[pillRole="page"] {
    background-color: #020617; color: #F8FAFC; border: 2px solid #475569;
    border-radius: 10px; font-size: 16px; font-weight: 800;
}
QPushButton[pillRole="page"]:pressed { border-color: #60A5FA; }

/* Sol Sayfa Çekmecesi */
QFrame#DrawerFrame { background-color: #0F172A; border: none; }
QLabel#DrawerTitle { color: #F8FAFC; font-size: 17px; font-weight: 800; }
QListWidget#DrawerList { background-color: #0F172A; border: none; color: #E2E8F0; font-size: 14px; outline: none; }
QListWidget#DrawerList::item { background: #1E293B; border: 1px solid #334155; border-radius: 8px; padding: 6px; }
QListWidget#DrawerList::item:selected { background: #1D4ED8; border: 2px solid #60A5FA; color: #FFFFFF; }
QListWidget#DrawerList QScrollBar:vertical { background: #0F172A; width: 16px; margin: 2px; border-radius: 8px; }
QListWidget#DrawerList QScrollBar::handle:vertical { background: #475569; min-height: 44px; border-radius: 6px; }
QListWidget#DrawerList QScrollBar::handle:vertical:hover { background: #64748B; }
QListWidget#DrawerList QScrollBar::add-line:vertical, QListWidget#DrawerList QScrollBar::sub-line:vertical { height: 0px; }
QListWidget#DrawerList QScrollBar::add-page:vertical, QListWidget#DrawerList QScrollBar::sub-page:vertical { background: none; }
QPushButton[drawerRole="act"] {
    background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155;
    border-radius: 8px; font-size: 13px; font-weight: 700; padding: 4px 8px;
}
QPushButton[drawerRole="act"]:pressed { background-color: #2563EB; }
QPushButton[drawerRole="rotate"] {
    background-color: #0E7490; color: #FFFFFF; border: 2px solid #38BDF8;
    border-radius: 8px; font-size: 13px; font-weight: 800; padding: 4px 10px;
}
QPushButton[drawerRole="rotate"]:hover { background-color: #0891B2; border-color: #7DD3FC; }
QPushButton[drawerRole="rotate"]:pressed { background-color: #155E75; }
QPushButton[drawerRole="danger"] {
    background-color: #7F1D1D; color: #FFFFFF; border: 1px solid #DC2626;
    border-radius: 8px; font-size: 13px; font-weight: 700; padding: 4px 8px;
}
QMenu#DrawerRotateMenu {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 2px solid #38BDF8;
    border-radius: 12px;
    padding: 8px 6px;
    font-size: 15px;
    font-weight: 700;
}
QMenu#DrawerRotateMenu::item {
    padding: 12px 22px;
    margin: 2px 4px;
    border-radius: 8px;
    min-height: 26px;
}
QMenu#DrawerRotateMenu::item:selected {
    background-color: #0284C7;
    color: #FFFFFF;
}
QMenu#DrawerRotateMenu::separator {
    height: 1px;
    background: #334155;
    margin: 6px 10px;
}
QFrame#UpdateBanner {
    background-color: #0C4A6E;
    border-bottom: 2px solid #38BDF8;
}
QLabel#UpdateBannerText {
    color: #F0F9FF;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#UpdateBannerAction {
    background-color: #0284C7;
    color: #FFFFFF;
    border: 1px solid #7DD3FC;
    border-radius: 7px;
    padding: 5px 14px;
    font-size: 13px;
    font-weight: 800;
}
QPushButton#UpdateBannerAction:hover { background-color: #0369A1; }
QPushButton#UpdateBannerClose {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #475569;
    border-radius: 7px;
    padding: 5px 12px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#UpdateBannerClose:hover { background-color: #334155; }

/* Bildirim ve diyalog düğmeleri */
QLabel#Toast {
    background-color: rgba(15, 23, 42, 235); color: #F8FAFC; border: 2px solid #60A5FA;
    border-radius: 12px; padding: 12px 22px; font-size: 16px; font-weight: 700;
}
QPushButton[dlgRole="choice"] {
    background-color: #1E293B; color: #F8FAFC; border: 2px solid #334155;
    border-radius: 10px; font-size: 16px; font-weight: 700; padding: 10px 18px;
}
QPushButton[dlgRole="choice"]:pressed { background-color: #2563EB; }
QMessageBox QPushButton, QFileDialog QPushButton { min-height: 40px; min-width: 90px; }
"""


# ==================== Üst bar: ikon altı etiketli QToolButton'lar ====================
APP_STYLESHEET += """
QToolButton[barRole="action"], QToolButton[barRole="tool"] {
    background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155;
    border-radius: 8px; padding: 2px 4px; font-size: 10px; font-weight: 700;
}
QToolButton[barRole="action"]:hover, QToolButton[barRole="tool"]:hover { background-color: #334155; }
QToolButton[barRole="action"]:pressed, QToolButton[barRole="tool"]:pressed { background-color: #0B1120; }
QToolButton[barRole="action"]:disabled, QToolButton[barRole="tool"]:disabled {
    background-color: #151F32; color: #64748B; border-color: #1E293B;
}
QToolButton[barRole="tool"]:checked { background-color: #2563EB; color: #FFFFFF; border: 2px solid #93C5FD; }
QToolButton#PresentBtn {
    background-color: #16A34A; color: #FFFFFF; border: 2px solid #4ADE80;
    border-radius: 8px; padding: 2px 8px; font-size: 10px; font-weight: 800;
}
QToolButton#PresentBtn:pressed { background-color: #166534; }
QFrame#ColorCapsule { background-color: #1E293B; border: 1px solid #334155; border-radius: 22px; }
QPushButton#SaveChoiceMain {
    background-color: #2563EB; color: #FFFFFF; border: 2px solid #93C5FD;
    border-radius: 10px; font-size: 16px; font-weight: 800; padding: 10px 18px;
}
"""
