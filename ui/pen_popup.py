# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - Pencere içi (child overlay) Kalem & Fosforlu Ayar Kutusu + Özel Renk Seçici.

Faz 1 IR dostu:
- Kalem modu: 24 ders rengi (3x8) + gökkuşağı [🎨 Özel Renk] + 6 kalıcı Son Seçilen Özel Renk yuvası.
- Fosforlu modu: 12 canlı vurgu rengi (2x6).
- Klavye gerektirmeyen dokunmatik HSV renk matrisi (TouchColorDialog — metin giriş kutusu yok).
"""
from __future__ import annotations

import json
import math
from typing import Callable, Optional

from PyQt5.QtCore import QPointF, QRectF, QSettings, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QConicalGradient, QFont, QImage, QLinearGradient, QPainter, QPen
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.ink_store import HL_ALPHA, Stroke
from ui.canvas_view import paint_laser, paint_stroke
from ui.icons import get_toggle_icon
from ui.top_bar import dpr_of

# 3 satır x 8 sütun = 24 ders rengi
PEN_COLORS_24 = [
    # 1. Satır (Temel & Canlı)
    ("#EF4444", "Kırmızı"),
    ("#991B1B", "Bordo"),
    ("#F97316", "Turuncu"),
    ("#F59E0B", "Kehribar / Altın"),
    ("#FACC15", "Sarı"),
    ("#84CC16", "Limon Yeşili"),
    ("#22C55E", "Yeşil"),
    ("#10B981", "Zümrüt Yeşili"),
    # 2. Satır (Koyu Yeşil, Mavi, Mor & Pembe Tonları)
    ("#166534", "Koyu Orman Yeşili"),
    ("#06B6D4", "Turkuaz"),
    ("#38BDF8", "Açık Mavi"),
    ("#2563EB", "Kraliyet Mavisi"),
    ("#1E3A8A", "Gece Laciverti"),
    ("#6366F1", "İndigo"),
    ("#A855F7", "Mor"),
    ("#EC4899", "Fuşya / Macenta"),
    # 3. Satır (Mercan, Toprak, Nötr & Kontrast)
    ("#FB7185", "Mercan Pembe"),
    ("#92400E", "Kahverengi"),
    ("#C2410C", "Kiremit"),
    ("#FDBA74", "Ten / Bej"),
    ("#94A3B8", "Açık Gri"),
    ("#475569", "Antrasit"),
    ("#0F172A", "Siyah"),
    ("#FFFFFF", "Saf Beyaz"),
]
PEN_COLORS_8 = PEN_COLORS_24[:8]

# 2 satır x 6 sütun = 12 fosforlu vurgu rengi
HL_COLORS_12 = [
    ("#FACC15", "Neon Sarı"),
    ("#4ADE80", "Açık Yeşil"),
    ("#2DD4BF", "Nane / Turkuaz"),
    ("#38BDF8", "Buz Mavisi"),
    ("#A78BFA", "Lavanta"),
    ("#F472B6", "Pembe"),
    ("#FB923C", "Şeftali / Turuncu"),
    ("#FB7185", "Mercan"),
    ("#FBBF24", "Altın"),
    ("#C084FC", "Açık Lila"),
    ("#BEF264", "Limon"),
    ("#60A5FA", "Gökyüzü Mavisi"),
]
HL_COLORS_6 = HL_COLORS_12[:6]

CUSTOM_SLOT_COUNT = 6
CUSTOM_COLORS_KEY = "pen/custom_colors"
CUSTOM_COLOR_HOOK: Optional[Callable[[str], Optional[str]]] = None  # test kancası

PEN_WIDTHS = [1.5, 3.0, 5.0, 8.0, 12.0]
HL_WIDTHS = [10.0, 16.0, 24.0, 34.0, 46.0]
PEN_TIPS = [
    ("round", "Klasik", "tip_round"),
    ("calligraphy", "Kaligrafi", "tip_calligraphy"),
    ("fountain", "Dolma", "tip_fountain"),
    ("brush", "Fırça", "tip_brush"),
    ("dashed", "Kesikli", "tip_dashed"),
]
PEN_TOOLS = [
    ("laser", "Lazer", "tip_laser"),
    ("line", "Çizgi", "tip_line"),
    ("arrow", "Ok", "tip_arrow"),
    ("rect", "Kutu", "tip_rect"),
]
HL_TIPS = [
    ("highlighter_flat", "Kesik Uç", "tip_hl_flat"),
    ("highlighter_round", "Yuvarlak Uç", "tip_hl_round"),
]

DEFAULTS = {
    "pen": {"type": "round", "color": "#EF4444", "width": 3.0},
    "highlighter": {"type": "highlighter_flat", "color": "#FACC15", "width": 24.0},
}


def load_cfg(mode: str) -> dict:
    """Kayıtlı ayarı okur (geçersiz değerlerde varsayılana düşer)."""
    s = QSettings("Hafizoglu", "TahtaPDF")
    d = DEFAULTS[mode]
    tips = [t[0] for t in (PEN_TIPS + PEN_TOOLS if mode == "pen" else HL_TIPS)]
    typ = str(s.value("%s/type" % mode, d["type"]))
    col = str(s.value("%s/color" % mode, d["color"]))
    try:
        wd = float(s.value("%s/width" % mode, d["width"]))
    except (TypeError, ValueError):
        wd = d["width"]
    if typ not in tips:
        typ = d["type"]
    if not (col.startswith("#") and len(col) == 7):
        col = d["color"]
    return {"type": typ, "color": col, "width": wd}


def save_cfg(mode: str, cfg: dict) -> None:
    s = QSettings("Hafizoglu", "TahtaPDF")
    for k in ("type", "color", "width"):
        s.setValue("%s/%s" % (mode, k), cfg[k])
    s.sync()


def load_custom_colors() -> list[str]:
    s = QSettings("Hafizoglu", "TahtaPDF")
    raw = s.value(CUSTOM_COLORS_KEY, "[]")
    try:
        arr = json.loads(raw) if isinstance(raw, str) else list(raw or [])
    except Exception:
        arr = []
    out: list[str] = []
    for c in arr:
        if isinstance(c, str) and c.startswith("#") and len(c) == 7 and QColor(c).isValid():
            u = c.upper()
            if u not in out:
                out.append(u)
    return out[:CUSTOM_SLOT_COUNT]


def save_custom_colors(colors: list[str]) -> None:
    s = QSettings("Hafizoglu", "TahtaPDF")
    s.setValue(CUSTOM_COLORS_KEY, json.dumps(colors[:CUSTOM_SLOT_COUNT]))
    s.sync()


def push_custom_color(hexcolor: str) -> list[str]:
    u = QColor(hexcolor).name().upper()
    cur = [c for c in load_custom_colors() if c.upper() != u]
    cur.insert(0, u)
    cur = cur[:CUSTOM_SLOT_COUNT]
    save_custom_colors(cur)
    return cur


# ================================================================
# Klavyesiz Dokunmatik HSV Renk Seçici (TouchColorDialog)
# ================================================================
class _HueSatCanvas(QWidget):
    """2B Ton (Hue) x Doygunluk (Saturation) dokunmatik renk matrisi."""
    hsChanged = pyqtSignal(int, int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(336, 186)
        self._hue = 280
        self._sat = 220
        self._val = 240
        self._img: Optional[QImage] = None
        self._cached_val = -1

    def set_hsv(self, h: int, s: int, v: int) -> None:
        self._hue = max(0, min(359, int(h)))
        self._sat = max(0, min(255, int(s)))
        self._val = max(20, min(255, int(v)))
        self.update()

    def _ensure_image(self) -> QImage:
        w, h = self.width(), self.height()
        if self._img is None or self._img.size() != self.size() or self._cached_val != self._val:
            img = QImage(w, h, QImage.Format_RGB32)
            v = self._val
            for y in range(h):
                sat = int(round(255 * (1.0 - y / max(1, h - 1))))
                for x in range(w):
                    hue = int(round(359 * x / max(1, w - 1)))
                    img.setPixel(x, y, QColor.fromHsv(hue, sat, v).rgb())
            self._img = img
            self._cached_val = v
        return self._img

    def _pick_at(self, pos: QPointF) -> None:
        w, h = max(1, self.width() - 1), max(1, self.height() - 1)
        x = max(0.0, min(float(w), pos.x()))
        y = max(0.0, min(float(h), pos.y()))
        self._hue = int(round(359.0 * x / w))
        self._sat = int(round(255.0 * (1.0 - y / h)))
        self.hsChanged.emit(self._hue, self._sat)
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._pick_at(QPointF(e.pos()))
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons() & Qt.LeftButton:
            self._pick_at(QPointF(e.pos()))
        e.accept()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.drawImage(0, 0, self._ensure_image())
        p.setPen(QPen(QColor("#475569"), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(1, 1, self.width() - 2, self.height() - 2)
        cx = self._hue / 359.0 * (self.width() - 1)
        cy = (1.0 - self._sat / 255.0) * (self.height() - 1)
        p.setPen(QPen(QColor("#0F172A"), 4))
        p.drawEllipse(QPointF(cx, cy), 9, 9)
        p.setPen(QPen(QColor("#FFFFFF"), 2.2))
        p.drawEllipse(QPointF(cx, cy), 9, 9)


class _ValueBar(QWidget):
    """Dokunmatik Parlaklık (Value) sürgüsü."""
    valChanged = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(336, 34)
        self._hue = 280
        self._sat = 220
        self._val = 240

    def set_hsv(self, h: int, s: int, v: int) -> None:
        self._hue, self._sat, self._val = max(0, h), max(0, s), max(0, min(255, v))
        self.update()

    def _pick_at(self, pos: QPointF) -> None:
        w = max(1, self.width() - 1)
        x = max(0.0, min(float(w), pos.x()))
        self._val = max(15, min(255, int(round(255.0 * x / w))))
        self.valChanged.emit(self._val)
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._pick_at(QPointF(e.pos()))
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons() & Qt.LeftButton:
            self._pick_at(QPointF(e.pos()))
        e.accept()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(2, 4, self.width() - 4, self.height() - 8)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0.0, QColor.fromHsv(self._hue, self._sat, 15))
        g.setColorAt(1.0, QColor.fromHsv(self._hue, self._sat, 255))
        p.setPen(QPen(QColor("#475569"), 1.6))
        p.setBrush(g)
        p.drawRoundedRect(r, 8, 8)
        kx = 4 + (self._val / 255.0) * (self.width() - 8)
        p.setPen(QPen(QColor("#0F172A"), 3))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(kx, self.height() / 2.0), 11, 11)


class TouchColorDialog(QDialog):
    """Klavye gerektirmeyen (metin giriş kutusu içermeyen) dokunmatik HSV özel renk seçici."""

    def __init__(self, initial_hex: str = "#2563EB", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Özel Kalem Rengi Seç")
        self.setModal(True)
        self.setStyleSheet(
            "QDialog{background:#0F172A;color:#F8FAFC;}"
            "QLabel{color:#E2E8F0;font-size:14px;font-weight:700;}"
            "QPushButton#ColorOk{background:#16A34A;color:#FFFFFF;border:2px solid #4ADE80;"
            "border-radius:10px;font-size:16px;font-weight:800;min-height:50px;}"
            "QPushButton#ColorCancel{background:#1E293B;color:#F8FAFC;border:1px solid #475569;"
            "border-radius:10px;font-size:15px;font-weight:700;min-height:50px;}"
        )
        c0 = QColor(initial_hex) if QColor(initial_hex).isValid() else QColor("#2563EB")
        h, s, v, _ = c0.getHsv()
        self._h = 0 if h < 0 else h
        self._s = s
        self._v = max(25, v)
        self.selected_hex = c0.name().upper()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(QLabel("Renk ve Ton Seçin (Dokunarak Sürükleyin)", self))

        self.hs_canvas = _HueSatCanvas(self)
        self.val_bar = _ValueBar(self)
        self.hs_canvas.hsChanged.connect(self._on_hs)
        self.val_bar.valChanged.connect(self._on_val)
        lay.addWidget(self.hs_canvas, 0, Qt.AlignHCenter)
        lay.addWidget(QLabel("Parlaklık", self))
        lay.addWidget(self.val_bar, 0, Qt.AlignHCenter)

        prev_row = QHBoxLayout()
        prev_row.addWidget(QLabel("Seçilen Renk:", self))
        self.preview_chip = QFrame(self)
        self.preview_chip.setFixedSize(160, 40)
        prev_row.addWidget(self.preview_chip)
        prev_row.addStretch(1)
        lay.addLayout(prev_row)

        btns = QHBoxLayout()
        cancel = QPushButton("İptal", self)
        cancel.setObjectName("ColorCancel")
        cancel.setFocusPolicy(Qt.NoFocus)
        cancel.clicked.connect(self.reject)
        ok = QPushButton("✓ Bu Rengi Seç", self)
        ok.setObjectName("ColorOk")
        ok.setFocusPolicy(Qt.NoFocus)
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel, 1)
        btns.addWidget(ok, 2)
        lay.addLayout(btns)

        self._refresh_all()

    def _on_hs(self, h: int, s: int) -> None:
        self._h, self._s = h, s
        self._refresh_all()

    def _on_val(self, v: int) -> None:
        self._v = v
        self._refresh_all()

    def _refresh_all(self) -> None:
        self.hs_canvas.set_hsv(self._h, self._s, self._v)
        self.val_bar.set_hsv(self._h, self._s, self._v)
        col = QColor.fromHsv(self._h, self._s, self._v)
        self.selected_hex = col.name().upper()
        self.preview_chip.setStyleSheet(
            "QFrame{background:%s;border:2px solid #F8FAFC;border-radius:10px;}" % self.selected_hex
        )


# ================================================================
# Renk Daireleri, Gökkuşağı Düğmesi ve Kalınlık/Önizleme Bileşenleri
# ================================================================
class _Swatch(QPushButton):
    """32x32 px dairesel renk; seçiliyse beyaz dış halka. Açık/koyu renklere ince çerçeve."""

    def __init__(self, hexcolor: str, tip: str, parent: Optional[QWidget] = None, sz: int = 32) -> None:
        super().__init__(parent)
        self._hex = hexcolor
        self.setCheckable(True)
        self.setFixedSize(sz, sz)
        self.setToolTip(tip)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")

    @property
    def hexcolor(self) -> str:
        return self._hex

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        outer = min(self.width(), self.height()) / 2.0 - 1.5
        r = outer - 3.2
        if self.isChecked():
            p.setPen(QPen(QColor("#FFFFFF"), 2.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, outer, outer)
        col = QColor(self._hex)
        if col.lightness() < 50:
            p.setPen(QPen(QColor("#CBD5E1"), 1.8))
        elif col.lightness() > 235:
            p.setPen(QPen(QColor("#94A3B8"), 1.8))
        else:
            p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawEllipse(c, r, r)


class _RainbowPickerBtn(QPushButton):
    """Gökkuşağı halkalı [🎨 Özel Renk] dokunmatik düğmesi."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(112, 32)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("🎨 Özel Renk Seç")
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pill = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setPen(QPen(QColor("#475569"), 1.5))
        p.setBrush(QColor("#1E293B"))
        p.drawRoundedRect(pill, 15, 15)

        # Gökkuşağı halkası (sol daire)
        cx, cy = 17.0, self.height() / 2.0
        cg = QConicalGradient(QPointF(cx, cy), 0.0)
        for pos, hx in (
            (0.0, "#EF4444"),
            (0.17, "#FACC15"),
            (0.33, "#22C55E"),
            (0.50, "#06B6D4"),
            (0.67, "#3B82F6"),
            (0.83, "#EC4899"),
            (1.0, "#EF4444"),
        ):
            cg.setColorAt(pos, QColor(hx))
        p.setPen(QPen(cg, 3.6))
        p.setBrush(QColor("#0F172A"))
        p.drawEllipse(QPointF(cx, cy), 9.5, 9.5)

        f = QFont(self.font())
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(31, 0, self.width() - 35, self.height()), Qt.AlignVCenter | Qt.AlignLeft, "Özel Renk")


class _CustomSlot(QPushButton):
    """Son Seçilen Özel Renk yuvası (6 adet, QSettings'te kalıcı)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._hex: Optional[str] = None
        self.setCheckable(True)
        self.setFixedSize(32, 32)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")

    @property
    def hexcolor(self) -> Optional[str]:
        return self._hex

    def set_slot_color(self, hexcolor: Optional[str]) -> None:
        self._hex = hexcolor.upper() if hexcolor else None
        self.setToolTip(("Özel Renk: " + self._hex) if self._hex else "Boş özel renk yuvası (seçmek için dokunun)")
        self.update()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        if not self._hex:
            pen = QPen(QColor("#475569"), 1.6, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(QColor("#151F32"))
            p.drawEllipse(c, 11.5, 11.5)
            p.setPen(QPen(QColor("#64748B"), 1.8))
            p.drawLine(QPointF(c.x() - 4, c.y()), QPointF(c.x() + 4, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 4), QPointF(c.x(), c.y() + 4))
            return
        if self.isChecked():
            p.setPen(QPen(QColor("#FFFFFF"), 2.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 14.5, 14.5)
        col = QColor(self._hex)
        if col.lightness() < 50:
            p.setPen(QPen(QColor("#CBD5E1"), 1.8))
        elif col.lightness() > 235:
            p.setPen(QPen(QColor("#94A3B8"), 1.8))
        else:
            p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawEllipse(c, 11.3, 11.3)


class _WidthBtn(QPushButton):
    """Kalınlık kademesi: örnek çizgi + değer."""

    def __init__(self, value: float, parent: Optional[QWidget] = None, height: int = 44) -> None:
        super().__init__(parent)
        self.value = value
        self.color = QColor("#F8FAFC")
        self.setCheckable(True)
        self.setFixedSize(66, int(height))
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip("%g pt" % value)

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor("#60A5FA" if self.isChecked() else "#334155"), 2))
        p.setBrush(QColor("#1D4ED8" if self.isChecked() else "#1E293B"))
        p.drawRoundedRect(r, 9, 9)
        th = max(2.0, min(15.0, self.value * 0.85))
        line_cy = max(10.0, (self.height() - 15.0) / 2.0)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(12, line_cy - th / 2.0, self.width() - 24, th), th / 2, th / 2)
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(0, self.height() - 16, self.width(), 15), Qt.AlignCenter, "%g pt" % self.value)


class _Preview(QWidget):
    """Gerçek çizim motoruyla (Stroke + paint_stroke) canlı önizleme."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(86)
        self.mode = "pen"
        self.cfg = dict(DEFAULTS["pen"])

    def set_state(self, mode: str, cfg: dict) -> None:
        self.mode, self.cfg = mode, dict(cfg)
        self.update()

    def sample_stroke(self) -> Stroke:
        w, h = self.width(), self.height()
        hl = self.mode == "highlighter"
        if self.cfg["type"] in ("line", "arrow", "rect"):
            s = Stroke("pen", self.cfg["color"], float(self.cfg["width"]), [(30.0, h - 20.0), (w - 40.0, 20.0)],
                       1.0, self.cfg["type"])
            return s
        s = Stroke("hl" if hl else "pen", self.cfg["color"], float(self.cfg["width"]), [],
                   HL_ALPHA if hl else 1.0, self.cfg["type"])
        t = 0.0
        n = 70
        for i in range(n):
            u = i / (n - 1)
            if hl:
                x, y = 24 + u * (w - 48), h / 2 + 4
            else:
                x = 24 + u * (w - 48)
                y = h / 2 + math.sin(u * math.pi * 2.2) * (h * 0.26)
            s.add(x, y, t)
            t += 0.010 + 0.030 * (0.5 - 0.5 * math.cos(u * math.pi * 2))
        s.finalize()
        return s

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        dark = self.mode == "pen" and QColor(self.cfg["color"]).lightness() > 235
        p.setBrush(QColor("#1E293B" if dark else "#F8FAFC"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, -1, -1), 10, 10)
        if self.mode == "highlighter":
            f = QFont(self.font())
            f.setPixelSize(26)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#0F172A"))
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, "Tarih Ders Notu")
        if self.mode == "pen" and self.cfg["type"] == "laser":
            w, h = self.width(), self.height()
            pts = [QPointF(24 + i * (w - 48) / 40, h / 2 + math.sin(i / 6.0) * h * 0.25) for i in range(41)]
            paint_laser(p, pts, 1.0)
            return
        paint_stroke(p, self.sample_stroke(), 1.0, 0.0, 0.0)


class PenSettingsPopup(QFrame):
    """mode='pen' | 'highlighter'. Değişiklikte changed(mode, cfg) yayar."""
    changed = pyqtSignal(str, dict)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("PenPopup")
        self.setStyleSheet(
            "QFrame#PenPopup{background:#0F172A;border:2px solid #475569;border-radius:16px;}"
            "QLabel#PenPopupTitle{color:#F8FAFC;font-size:15px;font-weight:800;}"
            "QLabel#PenPopupSub{color:#94A3B8;font-size:11px;font-weight:700;}"
            "QToolButton[tip=\"1\"]{background:#1E293B;color:#F8FAFC;border:2px solid #334155;border-radius:10px;"
            "font-size:11px;font-weight:700;}"
            "QToolButton[tip=\"1\"]:checked{background:#2563EB;border:2px solid #93C5FD;color:#FFFFFF;}"
            "QPushButton#PenPopupClose{background:#1E293B;color:#F8FAFC;border:1px solid #334155;border-radius:8px;"
            "font-size:16px;font-weight:800;}"
        )
        self.mode = "pen"
        self._compact_v = False
        self.cfg = dict(DEFAULTS["pen"])
        self._tips: dict[str, QToolButton] = {}
        self._tools: dict[str, QToolButton] = {}
        self._swatches: dict[str, _Swatch] = {}
        self._widths: dict[float, _WidthBtn] = {}
        self.custom_slots: list[_CustomSlot] = []
        self.custom_color_btn: Optional[_RainbowPickerBtn] = None

        v = QVBoxLayout(self)
        self._root_lay = v
        v.setContentsMargins(14, 8, 14, 10)
        v.setSpacing(4)
        head = QHBoxLayout()
        self.title = QLabel("Kalem Ayarları", self)
        self.title.setObjectName("PenPopupTitle")
        head.addWidget(self.title, 1)
        x = QPushButton("✕", self)
        x.setObjectName("PenPopupClose")
        x.setFixedSize(34, 34)
        x.setFocusPolicy(Qt.NoFocus)
        x.clicked.connect(self.hide)
        self._close_btn = x
        head.addWidget(x)
        v.addLayout(head)

        v.addWidget(self._sub("Uç Türü"))
        self.tip_row = QHBoxLayout()
        self.tip_row.setSpacing(6)
        v.addLayout(self.tip_row)
        self.tool_row = QHBoxLayout()
        self.tool_row.setSpacing(6)
        v.addLayout(self.tool_row)

        v.addWidget(self._sub("Renk Paleti"))
        self.color_grid = QGridLayout()
        self.color_grid.setHorizontalSpacing(6)
        self.color_grid.setVerticalSpacing(5)
        v.addLayout(self.color_grid)

        self.custom_row_widget = QWidget(self)
        cr = QHBoxLayout(self.custom_row_widget)
        cr.setContentsMargins(0, 2, 0, 0)
        cr.setSpacing(5)
        self.custom_color_btn = _RainbowPickerBtn(self.custom_row_widget)
        self.custom_color_btn.clicked.connect(self.open_custom_color_dialog)
        cr.addWidget(self.custom_color_btn)
        cr.addSpacing(4)
        for idx in range(CUSTOM_SLOT_COUNT):
            slot = _CustomSlot(self.custom_row_widget)
            slot.clicked.connect(lambda _c=False, i=idx: self._on_custom_slot_clicked(i))
            self.custom_slots.append(slot)
            cr.addWidget(slot)
        cr.addStretch(1)
        v.addWidget(self.custom_row_widget)

        v.addWidget(self._sub("Kalınlık"))
        self.width_row = QHBoxLayout()
        self.width_row.setSpacing(6)
        v.addLayout(self.width_row)
        self.preview = _Preview(self)
        v.addWidget(self.preview)
        self.setFixedWidth(432)
        self._build("pen")
        self.hide()

    def _sub(self, text: str) -> QLabel:
        lb = QLabel(text, self)
        lb.setObjectName("PenPopupSub")
        return lb

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            it = layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _build(self, mode: str) -> None:
        self.mode = mode
        compact = self._compact_v
        self.title.setText("Kalem Ayarları" if mode == "pen" else "Fosforlu Ayarları")
        for lay in (self.tip_row, self.tool_row, self.color_grid, self.width_row):
            self._clear_layout(lay)
        self._tips, self._tools, self._swatches, self._widths = {}, {}, {}, {}

        if compact:
            self._root_lay.setContentsMargins(12, 6, 12, 7)
            self._root_lay.setSpacing(3)
            self._close_btn.setFixedSize(30, 30)
            tip_h, tip_isz = 44, 18
            sw_size = 26 if mode == "pen" else 30
            self.color_grid.setVerticalSpacing(3)
            wb_h = 38
            self.preview.setFixedHeight(46)
            if self.custom_color_btn is not None:
                self.custom_color_btn.setFixedSize(106, 28)
            for sl in self.custom_slots:
                sl.setFixedSize(28, 28)
        else:
            self._root_lay.setContentsMargins(14, 8, 14, 10)
            self._root_lay.setSpacing(4)
            self._close_btn.setFixedSize(34, 34)
            tip_h, tip_isz = 50, 20
            sw_size = 30 if mode == "pen" else 34
            self.color_grid.setVerticalSpacing(4)
            wb_h = 44
            self.preview.setFixedHeight(64)
            if self.custom_color_btn is not None:
                self.custom_color_btn.setFixedSize(112, 30)
            for sl in self.custom_slots:
                sl.setFixedSize(30, 30)

        d = dpr_of(self)
        for key, text, icon in (PEN_TIPS if mode == "pen" else HL_TIPS):
            b = QToolButton(self)
            b.setProperty("tip", "1")
            b.setText(text)
            b.setCheckable(True)
            b.setFixedSize(76 if mode == "pen" else 120, tip_h)
            b.setIcon(get_toggle_icon(icon, "#F8FAFC", "#FFFFFF", tip_isz, d))
            b.setIconSize(QSize(tip_isz, tip_isz))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _c=False, k=key: self._pick("type", k))
            self._tips[key] = b
            self.tip_row.addWidget(b)
        self.tip_row.addStretch(1)

        if mode == "pen":
            for key, text, icon in PEN_TOOLS:
                b = QToolButton(self)
                b.setProperty("tip", "1")
                b.setText(text)
                b.setCheckable(True)
                b.setFixedSize(76, tip_h)
                b.setIcon(get_toggle_icon(icon, "#F8FAFC", "#FFFFFF", tip_isz, d))
                b.setIconSize(QSize(tip_isz, tip_isz))
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setFocusPolicy(Qt.NoFocus)
                b.clicked.connect(lambda _c=False, k=key: self._pick("type", k))
                self._tools[key] = b
                self.tool_row.addWidget(b)
            self.tool_row.addStretch(1)

        palette = PEN_COLORS_24 if mode == "pen" else HL_COLORS_12
        cols = 8 if mode == "pen" else 6
        for idx, (hx, name) in enumerate(palette):
            sw = _Swatch(hx, name, self, sz=sw_size)
            sw.clicked.connect(lambda _c=False, h=hx: self._pick("color", h))
            self._swatches[hx.upper()] = sw
            self.color_grid.addWidget(sw, idx // cols, idx % cols, Qt.AlignCenter)

        self.custom_row_widget.setVisible(mode == "pen")
        self._refresh_custom_slots()

        for wv in (PEN_WIDTHS if mode == "pen" else HL_WIDTHS):
            wb = _WidthBtn(wv, self, height=wb_h)
            wb.clicked.connect(lambda _c=False, val=wv: self._pick("width", val))
            self._widths[wv] = wb
            self.width_row.addWidget(wb)
        self.width_row.addStretch(1)

    def _refresh_custom_slots(self) -> None:
        saved = load_custom_colors()
        cur = self.cfg["color"].upper()
        for idx, slot in enumerate(self.custom_slots):
            hx = saved[idx] if idx < len(saved) else None
            slot.set_slot_color(hx)
            slot.setChecked(bool(hx and hx.upper() == cur))

    def _on_custom_slot_clicked(self, idx: int) -> None:
        slot = self.custom_slots[idx]
        if slot.hexcolor:
            self._pick("color", slot.hexcolor)
        else:
            self.open_custom_color_dialog()

    def apply_custom_color(self, hexcolor: str) -> None:
        """Özel rengi 6 favori/son kullanılan yuvasına kaydeder ve aktif kalem rengi yapar."""
        if not QColor(hexcolor).isValid():
            return
        norm = QColor(hexcolor).name().upper()
        push_custom_color(norm)
        self._pick("color", norm)

    def open_custom_color_dialog(self) -> None:
        if CUSTOM_COLOR_HOOK is not None:
            chosen = CUSTOM_COLOR_HOOK(self.cfg["color"])
            if chosen:
                self.apply_custom_color(chosen)
            return
        dlg = TouchColorDialog(self.cfg["color"], self.window())
        if dlg.exec_() == QDialog.Accepted:
            self.apply_custom_color(dlg.selected_hex)

    def _pick(self, key: str, value) -> None:
        self.cfg[key] = value
        self._sync()
        self.changed.emit(self.mode, dict(self.cfg))

    def _sync(self) -> None:
        for k, b in list(self._tips.items()) + list(self._tools.items()):
            b.setChecked(k == self.cfg["type"])
        cur_hex = self.cfg["color"].upper()
        for h, sw in self._swatches.items():
            sw.setChecked(h == cur_hex)
            sw.update()
        if self.mode == "pen":
            self._refresh_custom_slots()
        for v, wb in self._widths.items():
            wb.setChecked(abs(v - float(self.cfg["width"])) < 1e-6)
            wb.color = (
                QColor(self.cfg["color"])
                if QColor(self.cfg["color"]).lightness() > 40 or self.mode == "highlighter"
                else QColor("#CBD5E1")
            )
            wb.update()
        self.preview.set_state(self.mode, self.cfg)

    def open_for(self, mode: str, cfg: dict) -> None:
        pw = self.parentWidget()
        avail_h = pw.height() if (pw is not None and pw.height() > 0) else 900
        want_compact = avail_h < 630
        if mode != self.mode or want_compact != self._compact_v or not self._tips:
            self._compact_v = want_compact
            self._build(mode)
        self.cfg = dict(cfg)
        self._sync()
        self._root_lay.invalidate()
        self._root_lay.activate()
        self.adjustSize()
        self.show()
        self.raise_()

    def is_open_for(self, mode: str) -> bool:
        return self.isVisible() and self.mode == mode
