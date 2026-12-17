# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Saf QPainter Vektörel İkon ve Uygulama Simgesi Üreteci.

Hiçbir harici ikon dosyasına veya ek Qt modülüne ihtiyaç duymadan yalnızca
PyQt5.QtGui (QPainter / QPainterPath) ile 1080p ve 4K (High-DPI) ekranlarda
jilet keskinliğinde çizgisel vektör ikonlar üretir.
"""
from __future__ import annotations

import math
from typing import Callable, Dict, Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

DrawerFn = Callable[[QPainter, QColor, Optional[QColor]], None]


def _pen(col: QColor, width: float = 2.1, cap=Qt.RoundCap, join=Qt.RoundJoin) -> QPen:
    p = QPen(col, width, Qt.SolidLine, cap, join)
    return p


def _poly(pts: list[tuple[float, float]]) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in pts])


# ================================================================
# 24x24 koordinat uzayında saf QPainter vektörel ikon çizicileri
# ================================================================
def _d_open(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(3.0, 7.5)
    path.quadTo(3.0, 5.2, 5.3, 5.2)
    path.lineTo(9.2, 5.2)
    path.lineTo(11.2, 7.4)
    path.lineTo(18.7, 7.4)
    path.quadTo(21.0, 7.4, 21.0, 9.7)
    path.lineTo(21.0, 17.7)
    path.quadTo(21.0, 20.0, 18.7, 20.0)
    path.lineTo(5.3, 20.0)
    path.quadTo(3.0, 20.0, 3.0, 17.7)
    path.closeSubpath()
    p.drawPath(path)
    p.setPen(_pen(col, 1.9))
    p.drawLine(QPointF(3.5, 11.2), QPointF(20.5, 11.2))


def _d_save(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    body = QPainterPath()
    body.moveTo(5.6, 4.0)
    body.lineTo(16.2, 4.0)
    body.lineTo(20.0, 7.8)
    body.lineTo(20.0, 18.6)
    body.quadTo(20.0, 20.2, 18.4, 20.2)
    body.lineTo(5.6, 20.2)
    body.quadTo(4.0, 20.2, 4.0, 18.6)
    body.lineTo(4.0, 5.6)
    body.quadTo(4.0, 4.0, 5.6, 4.0)
    p.drawPath(body)
    p.setPen(_pen(col, 1.9))
    p.drawPolyline(_poly([(8.0, 4.2), (8.0, 9.0), (15.0, 9.0), (15.0, 4.2)]))
    p.drawRoundedRect(QRectF(7.5, 13.0, 9.0, 6.8), 1.0, 1.0)


def _d_pages(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(4.0, 4.0, 6.5, 16.0), 1.3, 1.3)
    p.drawRoundedRect(QRectF(13.0, 4.0, 7.0, 7.0), 1.2, 1.2)
    p.drawRoundedRect(QRectF(13.0, 13.0, 7.0, 7.0), 1.2, 1.2)


def _d_prev(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(15.5, 4.5), (8.0, 12.0), (15.5, 19.5)]))


def _d_next(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(8.5, 4.5), (16.0, 12.0), (8.5, 19.5)]))


def _d_fit_width(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(4.0, 5.0), QPointF(4.0, 19.0))
    p.drawLine(QPointF(20.0, 5.0), QPointF(20.0, 19.0))
    p.drawLine(QPointF(7.2, 12.0), QPointF(16.8, 12.0))
    p.drawPolyline(_poly([(10.0, 9.0), (7.0, 12.0), (10.0, 15.0)]))
    p.drawPolyline(_poly([(14.0, 9.0), (17.0, 12.0), (14.0, 15.0)]))


def _d_fit_page(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(5.0, 3.5, 14.0, 17.0), 1.8, 1.8)
    p.setPen(_pen(col, 1.9))
    p.drawPolyline(_poly([(8.4, 8.8), (8.4, 6.8), (10.4, 6.8)]))
    p.drawPolyline(_poly([(15.6, 8.8), (15.6, 6.8), (13.6, 6.8)]))
    p.drawPolyline(_poly([(8.4, 15.2), (8.4, 17.2), (10.4, 17.2)]))
    p.drawPolyline(_poly([(15.6, 15.2), (15.6, 17.2), (13.6, 17.2)]))


def _d_pan(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(12.0, 3.0), QPointF(12.0, 21.0))
    p.drawLine(QPointF(3.0, 12.0), QPointF(21.0, 12.0))
    p.drawPolyline(_poly([(9.3, 5.8), (12.0, 3.0), (14.7, 5.8)]))
    p.drawPolyline(_poly([(9.3, 18.2), (12.0, 21.0), (14.7, 18.2)]))
    p.drawPolyline(_poly([(5.8, 9.3), (3.0, 12.0), (5.8, 14.7)]))
    p.drawPolyline(_poly([(18.2, 9.3), (21.0, 12.0), (18.2, 14.7)]))


def _d_hand(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(7.5, 14.2)
    path.lineTo(7.5, 6.8)
    path.arcTo(QRectF(7.5, 5.2, 3.0, 3.0), 180, -180)
    path.lineTo(10.5, 10.5)
    path.lineTo(10.5, 4.6)
    path.arcTo(QRectF(10.5, 3.0, 3.0, 3.0), 180, -180)
    path.lineTo(13.5, 10.5)
    path.lineTo(13.5, 5.4)
    path.arcTo(QRectF(13.5, 3.8, 3.0, 3.0), 180, -180)
    path.lineTo(16.5, 11.2)
    path.lineTo(16.5, 7.6)
    path.arcTo(QRectF(16.5, 6.0, 3.0, 3.0), 180, -180)
    path.lineTo(19.5, 14.2)
    path.quadTo(19.5, 20.5, 13.2, 20.5)
    path.lineTo(11.4, 20.5)
    path.quadTo(8.2, 20.5, 6.0, 18.0)
    path.lineTo(3.7, 15.4)
    path.quadTo(2.8, 14.0, 4.2, 12.9)
    path.quadTo(5.5, 12.0, 7.5, 14.2)
    p.drawPath(path)


def _d_pen(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(4.5, 19.5), (5.5, 15.4), (16.0, 4.9), (19.1, 8.0), (8.6, 18.5)]))
    p.drawLine(QPointF(14.0, 6.9), QPointF(17.1, 10.0))


def _d_highlighter(p: QPainter, col: QColor, acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(9.6, 10.4), (15.2, 4.8), (19.4, 9.0), (13.8, 14.6)]))
    p.drawPolyline(_poly([(9.6, 10.4), (5.0, 15.0), (5.0, 17.8), (10.6, 17.8), (13.8, 14.6)]))
    bar_col = acc if acc is not None else QColor("#FACC15")
    p.setPen(_pen(bar_col, 2.8))
    p.drawLine(QPointF(3.5, 21.2), QPointF(20.5, 21.2))


def _d_undo(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(8.5, 6.8), (4.3, 11.0), (8.5, 15.2)]))
    path = QPainterPath(QPointF(4.8, 11.0))
    path.lineTo(14.2, 11.0)
    path.arcTo(QRectF(9.4, 11.0, 9.6, 8.8), 90, -180)
    path.lineTo(10.5, 19.8)
    p.drawPath(path)


def _d_eraser(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(4.4, 14.4), (13.2, 5.6), (18.8, 11.2), (11.4, 18.6), (7.6, 18.6)]))
    p.drawLine(QPointF(10.0, 8.8), QPointF(15.6, 14.4))
    p.drawLine(QPointF(9.2, 19.6), QPointF(19.6, 19.6))


def _d_focus(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(10.8, 10.8), 6.4, 6.4)
    p.setPen(_pen(col, 1.9))
    p.drawLine(QPointF(10.8, 7.8), QPointF(10.8, 13.8))
    p.drawLine(QPointF(7.8, 10.8), QPointF(13.8, 10.8))
    p.setPen(_pen(col, 2.6))
    p.drawLine(QPointF(15.5, 15.5), QPointF(20.0, 20.0))


def _d_blank_page(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(5.0, 3.8), (13.8, 3.8), (18.6, 8.6), (18.6, 20.0), (5.0, 20.0)]))
    p.setPen(_pen(col, 1.8))
    p.drawPolyline(_poly([(13.6, 3.8), (13.6, 8.6), (18.6, 8.6)]))
    p.setPen(_pen(col, 2.2))
    p.drawLine(QPointF(11.8, 11.6), QPointF(11.8, 17.0))
    p.drawLine(QPointF(9.1, 14.3), QPointF(14.5, 14.3))


def _d_curtain(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(3.2, 4.2, 17.6, 15.6), 2.0, 2.0)
    p.drawLine(QPointF(3.2, 12.0), QPointF(20.8, 12.0))
    fill = QColor(col)
    fill.setAlphaF(0.55)
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawRoundedRect(QRectF(4.0, 12.2, 16.0, 6.8), 1.2, 1.2)


def _d_present(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 1.8))
    p.setBrush(col)
    p.drawPolygon(_poly([(7.0, 5.2), (18.5, 12.0), (7.0, 18.8)]))


def _d_info(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(12.0, 12.0), 8.5, 8.5)
    p.setPen(_pen(col, 2.3))
    p.drawLine(QPointF(12.0, 11.0), QPointF(12.0, 16.2))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(12.0, 7.6), 1.35, 1.35)


def _d_backspace(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(9.0, 6.0), (19.6, 6.0), (19.6, 18.0), (9.0, 18.0), (3.8, 12.0)]))
    p.drawLine(QPointF(11.5, 9.5), QPointF(16.5, 14.5))
    p.drawLine(QPointF(16.5, 9.5), QPointF(11.5, 14.5))


def _d_close(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.6))
    p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
    p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))


def _d_minimize(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.drawLine(QPointF(5.0, 12.0), QPointF(19.0, 12.0))


def _d_swap(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(4.0, 8.0), QPointF(19.0, 8.0))
    p.drawPolyline(_poly([(15.0, 4.2), (19.0, 8.0), (15.0, 11.8)]))
    p.drawLine(QPointF(20.0, 16.0), QPointF(5.0, 16.0))
    p.drawPolyline(_poly([(9.0, 12.2), (5.0, 16.0), (9.0, 19.8)]))


def _d_grip(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    for x in (9.0, 15.0):
        for y in (6.0, 12.0, 18.0):
            p.drawEllipse(QPointF(x, y), 1.75, 1.75)


def _d_opacity(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    r = QRectF(3.2, 3.2, 17.6, 17.6)
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(r)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPie(r, -90 * 16, 180 * 16)


def _d_rotl(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(4.5, 4.5, 15.0, 15.0), -35 * 16, -265 * 16)
    p.drawPolyline(_poly([(4.2, 4.5), (4.2, 10.2), (9.9, 10.2)]))


def _d_rotr(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(4.5, 4.5, 15.0, 15.0), 215 * 16, 265 * 16)
    p.drawPolyline(_poly([(19.8, 4.5), (19.8, 10.2), (14.1, 10.2)]))


def _d_trash(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.1))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(4.0, 7.0), QPointF(20.0, 7.0))
    p.drawPolyline(_poly([(9.0, 7.0), (9.0, 4.2), (15.0, 4.2), (15.0, 7.0)]))
    p.drawPolyline(_poly([(6.2, 7.0), (7.2, 19.8), (16.8, 19.8), (17.8, 7.0)]))
    p.drawLine(QPointF(10.2, 11.0), QPointF(10.2, 16.5))
    p.drawLine(QPointF(13.8, 11.0), QPointF(13.8, 16.5))


def _d_up(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(5.0, 15.0), (12.0, 8.0), (19.0, 15.0)]))


def _d_down(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(5.0, 9.0), (12.0, 16.0), (19.0, 9.0)]))


def _d_plus(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.drawLine(QPointF(12.0, 5.0), QPointF(12.0, 19.0))
    p.drawLine(QPointF(5.0, 12.0), QPointF(19.0, 12.0))


def _d_check(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(5.0, 12.2), (9.8, 17.0), (19.2, 7.2)]))


def _d_expand(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.4))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(4.0, 9.0), (4.0, 4.0), (9.0, 4.0)]))
    p.drawPolyline(_poly([(20.0, 9.0), (20.0, 4.0), (15.0, 4.0)]))
    p.drawPolyline(_poly([(4.0, 15.0), (4.0, 20.0), (9.0, 20.0)]))
    p.drawPolyline(_poly([(20.0, 15.0), (20.0, 20.0), (15.0, 20.0)]))


def _d_restore(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.4))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_poly([(9.0, 4.0), (9.0, 9.0), (4.0, 9.0)]))
    p.drawPolyline(_poly([(15.0, 4.0), (15.0, 9.0), (20.0, 9.0)]))
    p.drawPolyline(_poly([(9.0, 20.0), (9.0, 15.0), (4.0, 15.0)]))
    p.drawPolyline(_poly([(15.0, 20.0), (15.0, 15.0), (20.0, 15.0)]))


def _d_broom(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(14.0, 4.0), QPointF(20.0, 10.0))
    p.drawPolygon(_poly([(12.0, 8.0), (16.0, 12.0), (9.0, 19.0), (5.0, 19.0), (5.0, 15.0)]))


def _d_paper(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(6.0, 3.0), (14.5, 3.0), (19.0, 7.5), (19.0, 21.0), (6.0, 21.0)]))
    p.drawPolyline(_poly([(14.2, 3.0), (14.2, 7.8), (19.0, 7.8)]))
    p.drawLine(QPointF(9.0, 12.2), QPointF(16.0, 12.2))
    p.drawLine(QPointF(9.0, 16.2), QPointF(16.0, 16.2))


# ---- Kalem ve Fosforlu uç ikonları
def _d_tip_round(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 3.2))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath(QPointF(4.5, 17.5))
    path.cubicTo(QPointF(9.0, 6.0), QPointF(15.0, 18.0), QPointF(19.5, 6.5))
    p.drawPath(path)


def _d_tip_calligraphy(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPolygon(_poly([(6.0, 19.5), (10.5, 6.8), (15.5, 8.5), (11.0, 21.2)]))
    p.setPen(_pen(col, 2.1))
    p.drawLine(QPointF(12.2, 4.6), QPointF(18.6, 6.8))


def _d_tip_fountain(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(12.0, 3.0), (18.0, 12.5), (12.0, 20.5), (6.0, 12.5)]))
    p.drawLine(QPointF(12.0, 8.8), QPointF(12.0, 15.2))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(12.0, 16.4), 1.6, 1.6)


def _d_tip_brush(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 3.2))
    p.drawLine(QPointF(19.5, 4.5), QPointF(12.5, 11.5))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    path = QPainterPath(QPointF(13.2, 10.8))
    path.quadTo(QPointF(15.0, 14.8), QPointF(10.5, 17.8))
    path.quadTo(QPointF(7.2, 19.8), QPointF(4.2, 19.6))
    path.quadTo(QPointF(6.2, 16.2), QPointF(8.2, 13.4))
    path.quadTo(QPointF(10.2, 10.6), QPointF(13.2, 10.8))
    p.drawPath(path)


def _d_tip_dashed(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 3.2))
    for x0, x1 in ((3.0, 7.0), (10.0, 14.0), (17.0, 21.0)):
        p.drawLine(QPointF(x0, 12.0), QPointF(x1, 12.0))


def _d_tip_laser(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    halo = QColor(col)
    halo.setAlphaF(0.50)
    p.setPen(_pen(halo, 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(12.0, 12.0), 8.0, 8.0)
    p.setPen(_pen(col, 2.0))
    p.drawEllipse(QPointF(12.0, 12.0), 4.6, 4.6)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(12.0, 12.0), 2.0, 2.0)


def _d_tip_line(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.drawLine(QPointF(5.0, 19.0), QPointF(19.0, 5.0))


def _d_tip_arrow(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.8))
    p.drawLine(QPointF(5.0, 19.0), QPointF(16.2, 7.8))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPolygon(_poly([(11.6, 5.0), (19.0, 5.0), (19.0, 12.4)]))


def _d_tip_rect(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.6, Qt.SquareCap, Qt.MiterJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(4.8, 6.8, 14.4, 10.4))


def _d_tip_hl_flat(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPolygon(_poly([(6.0, 15.0), (14.0, 7.0), (18.0, 11.0), (10.0, 19.0)]))
    p.setPen(_pen(col, 2.8, Qt.FlatCap, Qt.MiterJoin))
    p.drawLine(QPointF(4.0, 21.0), QPointF(20.0, 21.0))


def _d_tip_hl_round(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly([(6.0, 15.0), (14.0, 7.0), (18.0, 11.0), (10.0, 19.0)]))
    p.setPen(_pen(col, 3.4))
    p.drawLine(QPointF(4.5, 21.0), QPointF(19.5, 21.0))


def _d_two_page(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    """2 Sayfa Yan Yana (açık kitap / yan yana çift yaprak) vektör simgesi."""
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(2.2, 4.2, 8.6, 15.6), 1.8, 1.8)
    p.drawRoundedRect(QRectF(13.2, 4.2, 8.6, 15.6), 1.8, 1.8)
    p.setPen(_pen(col, 1.5))
    for yy in (8.6, 12.0, 15.4):
        p.drawLine(QPointF(4.4, yy), QPointF(8.6, yy))
        p.drawLine(QPointF(15.4, yy), QPointF(19.6, yy))


ICON_DRAWERS: Dict[str, DrawerFn] = {
    "open": _d_open,
    "save": _d_save,
    "pages": _d_pages,
    "prev": _d_prev,
    "next": _d_next,
    "fit_width": _d_fit_width,
    "fit": _d_fit_width,
    "fit_page": _d_fit_page,
    "two_page": _d_two_page,
    "pan": _d_pan,
    "hand": _d_hand,
    "pen": _d_pen,
    "highlighter": _d_highlighter,
    "undo": _d_undo,
    "eraser": _d_eraser,
    "focus": _d_focus,
    "blank_page": _d_blank_page,
    "curtain": _d_curtain,
    "present": _d_present,
    "info": _d_info,
    "backspace": _d_backspace,
    "close": _d_close,
    "minimize": _d_minimize,
    "minus": _d_minimize,
    "swap": _d_swap,
    "swap_side": _d_swap,
    "grip": _d_grip,
    "drag": _d_grip,
    "opacity": _d_opacity,
    "rotl": _d_rotl,
    "rotate_left": _d_rotl,
    "rotr": _d_rotr,
    "rotate_right": _d_rotr,
    "trash": _d_trash,
    "delete": _d_trash,
    "up": _d_up,
    "down": _d_down,
    "plus": _d_plus,
    "check": _d_check,
    "expand": _d_expand,
    "restore": _d_restore,
    "broom": _d_broom,
    "paper": _d_paper,
    "tip_round": _d_tip_round,
    "classic": _d_tip_round,
    "tip_calligraphy": _d_tip_calligraphy,
    "calligraphy": _d_tip_calligraphy,
    "tip_fountain": _d_tip_fountain,
    "fountain": _d_tip_fountain,
    "tip_brush": _d_tip_brush,
    "brush": _d_tip_brush,
    "tip_dashed": _d_tip_dashed,
    "dashed": _d_tip_dashed,
    "tip_laser": _d_tip_laser,
    "laser": _d_tip_laser,
    "tip_line": _d_tip_line,
    "line": _d_tip_line,
    "tip_arrow": _d_tip_arrow,
    "arrow": _d_tip_arrow,
    "tip_rect": _d_tip_rect,
    "rect": _d_tip_rect,
    "tip_hl_flat": _d_tip_hl_flat,
    "tip_hl_round": _d_tip_hl_round,
}


def _d_redo(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(19.0, 9.0)
    path.lineTo(10.5, 9.0)
    path.cubicTo(5.0, 9.0, 5.0, 18.5, 11.0, 18.5)
    path.lineTo(16.0, 18.5)
    p.drawPath(path)
    p.drawPolyline(_poly([(14.5, 4.8), (19.2, 9.0), (14.5, 13.2)]))


def _d_star(p: QPainter, col: QColor, acc: Optional[QColor]) -> None:
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = 8.8 if i % 2 == 0 else 4.0
        pts.append((12.0 + r * math.cos(ang), 12.2 + r * math.sin(ang)))
    p.setPen(_pen(col, 1.9))
    p.setBrush(acc if acc is not None else Qt.NoBrush)
    p.drawPolygon(_poly(pts))


def _d_star_filled(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    _d_star(p, col, QColor("#FACC15"))


def _d_whiteboard(p: QPainter, col: QColor, _acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(3.0, 4.5, 18.0, 12.5), 2.0, 2.0)
    p.drawLine(QPointF(8.0, 17.0), QPointF(6.0, 20.5))
    p.drawLine(QPointF(16.0, 17.0), QPointF(18.0, 20.5))
    p.drawLine(QPointF(7.0, 12.5), QPointF(12.5, 9.0))
    p.drawLine(QPointF(12.5, 9.0), QPointF(16.5, 12.0))


def _d_spotlight(p: QPainter, col: QColor, acc: Optional[QColor]) -> None:
    p.setPen(_pen(col, 2.0))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(4.0, 4.0, 16.0, 16.0))
    p.setPen(Qt.NoPen)
    p.setBrush(acc if acc is not None else QColor("#38BDF8"))
    p.drawEllipse(QPointF(12.0, 12.0), 4.0, 4.0)


ICON_DRAWERS.update({
    "redo": _d_redo,
    "star": _d_star,
    "star_filled": _d_star_filled,
    "spotlight": _d_spotlight,
    "whiteboard": _d_whiteboard,
})


def _resolve_dpr(dpr: Optional[float] = None) -> float:
    """Testten verilen dpr varsa onu, yoksa aktif QGuiApplication.devicePixelRatio() değerini döndürür."""
    if dpr is not None and dpr > 0:
        return max(1.0, float(dpr))
    try:
        from PyQt5.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app is not None:
            return max(1.0, float(app.devicePixelRatio()))
    except Exception:
        pass
    return 1.0


def render_vector_pixmap(
    name: str,
    color: str = "#F8FAFC",
    size: int = 24,
    dpr: Optional[float] = None,
    accent: Optional[str] = None,
) -> QPixmap:
    """
    Belirtilen ikonu tam fiziksel piksel boyutunda (round(size * dpr) x round(size * dpr))
    QPixmap oluşturup pix.setDevicePixelRatio(dpr) ile mantıksal 0..size koordinatında keskin çizer.
    """
    eff_dpr = _resolve_dpr(dpr)
    px_size = max(1, int(round(size * eff_dpr)))

    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(eff_dpr)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    scale = float(size) / 24.0
    painter.scale(scale, scale)

    drawer = ICON_DRAWERS.get(name, _d_info)
    drawer(painter, QColor(color), QColor(accent) if accent else None)
    painter.end()
    return pixmap


def get_icon(name: str, color: str = "#F8FAFC", size: int = 24, dpr: Optional[float] = None) -> QIcon:
    """QPushButton / QToolButton için vektörel QIcon döndürür."""
    eff_dpr = _resolve_dpr(dpr)
    icon = QIcon()
    normal_pix = render_vector_pixmap(name, color=color, size=size, dpr=eff_dpr)
    disabled_pix = render_vector_pixmap(name, color="#64748B", size=size, dpr=eff_dpr)
    icon.addPixmap(normal_pix, QIcon.Normal, QIcon.Off)
    icon.addPixmap(normal_pix, QIcon.Active, QIcon.Off)
    icon.addPixmap(disabled_pix, QIcon.Disabled, QIcon.Off)
    return icon


def get_toggle_icon(
    name: str,
    off_color: str = "#F8FAFC",
    on_color: str = "#FFFFFF",
    size: int = 24,
    dpr: Optional[float] = None,
) -> QIcon:
    """Seçili (checked) durumda farklı renk kullanan vektörel QIcon."""
    eff_dpr = _resolve_dpr(dpr)
    icon = get_icon(name, off_color, size, eff_dpr)
    on_pix = render_vector_pixmap(name, color=on_color, size=size, dpr=eff_dpr)
    icon.addPixmap(on_pix, QIcon.Normal, QIcon.On)
    icon.addPixmap(on_pix, QIcon.Active, QIcon.On)
    return icon


def get_hl_icon(
    underline_hex: str,
    off_color: str = "#F8FAFC",
    on_color: str = "#FFFFFF",
    size: int = 20,
    dpr: Optional[float] = None,
) -> QIcon:
    """Fosforlu ikonu: alt çizgi seçili fosforlu rengini gösterir."""
    eff_dpr = _resolve_dpr(dpr)
    icon = QIcon()
    for col, mode, state in (
        (off_color, QIcon.Normal, QIcon.Off),
        (on_color, QIcon.Normal, QIcon.On),
        (off_color, QIcon.Active, QIcon.Off),
        (on_color, QIcon.Active, QIcon.On),
    ):
        pm = render_vector_pixmap("highlighter", color=col, size=size, dpr=eff_dpr, accent=underline_hex)
        icon.addPixmap(pm, mode, state)
    disabled_pix = render_vector_pixmap("highlighter", color="#64748B", size=size, dpr=eff_dpr, accent="#64748B")
    icon.addPixmap(disabled_pix, QIcon.Disabled, QIcon.Off)
    return icon


def make_color_dot_icon(
    fill_hex: str,
    selected: bool = False,
    size: int = 26,
    dpr: Optional[float] = None,
) -> QIcon:
    """Kalem hızlı renk seçici için yüksek kontrastlı yuvarlak renk ikonu üretir."""
    eff_dpr = _resolve_dpr(dpr)
    px_size = max(1, int(round(size * eff_dpr)))

    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(eff_dpr)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)

    center = size / 2.0
    if selected:
        outer_pen = QPen(QColor("#F8FAFC"))
        outer_pen.setWidthF(2.4)
        painter.setPen(outer_pen)
        painter.setBrush(Qt.NoBrush)
        outer_r = center - 2.0
        painter.drawEllipse(QRectF(center - outer_r, center - outer_r, outer_r * 2, outer_r * 2))
        dot_r = center - 6.0
        painter.setPen(Qt.NoPen)
    else:
        border_pen = QPen(QColor("#94A3B8"))
        border_pen.setWidthF(1.5)
        painter.setPen(border_pen)
        dot_r = center - 4.5

    painter.setBrush(QColor(fill_hex))
    painter.drawEllipse(QRectF(center - dot_r, center - dot_r, dot_r * 2, dot_r * 2))
    painter.end()
    return QIcon(pixmap)


# ================================================================
# Hafizoglu.NeT uygulama simgesi (512 px, çok katmanlı QPainter)
# ================================================================
_APP_IMG: Optional[QImage] = None


def _grad(p0: QPointF, p1: QPointF, stops: list) -> QLinearGradient:
    g = QLinearGradient(p0, p1)
    for pos, col in stops:
        g.setColorAt(pos, QColor(col) if isinstance(col, str) else col)
    return g


def render_app_icon(size: int = 512) -> QImage:
    """Çok katmanlı rozet: gece laciverti -> safir -> turkuaz zemin, cam yansıma, akıllı tahta,
    -5° kıvrık PDF, altın kaligrafi şeridi + kalem, zümrüt Sunum rozeti."""
    S = 512
    img = QImage(S, S, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.HighQualityAntialiasing)

    badge = QRectF(24, 20, 464, 464)
    for i in range(10):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 14))
        p.drawRoundedRect(badge.adjusted(-i, 4 - i + 8, i, i + 8), 112 + i, 112 + i)
    p.setBrush(_grad(badge.topLeft(), badge.bottomRight(), [(0, "#091526"), (0.55, "#1E40AF"), (1, "#0891B2")]))
    p.drawRoundedRect(badge, 112, 112)

    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(badge, 112, 112)
    p.setClipPath(clip)
    gl = QPainterPath()
    gl.moveTo(badge.left(), badge.top())
    gl.lineTo(badge.right(), badge.top())
    gl.lineTo(badge.right(), 205)
    gl.cubicTo(400, 275, 190, 160, badge.left(), 245)
    gl.closeSubpath()
    p.setBrush(_grad(QPointF(0, badge.top()), QPointF(0, 260),
                     [(0, QColor(255, 255, 255, 105)), (1, QColor(255, 255, 255, 6))]))
    p.drawPath(gl)
    rg = QRadialGradient(QPointF(380, 410), 190)
    rg.setColorAt(0, QColor(34, 211, 238, 90))
    rg.setColorAt(1, QColor(34, 211, 238, 0))
    p.setBrush(rg)
    p.drawRect(badge)
    p.restore()

    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(56, 189, 248, 140), 6))
    p.drawRoundedRect(badge.adjusted(3, 3, -3, -3), 109, 109)

    board = QRectF(78, 118, 356, 262)
    for i in range(8):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 16))
        p.drawRoundedRect(board.adjusted(-i, 10 - i, i, 10 + i), 34 + i, 34 + i)
    p.setBrush(_grad(board.topLeft(), board.bottomRight(), [(0, "#475569"), (0.5, "#1E293B"), (1, "#0F172A")]))
    p.drawRoundedRect(board, 34, 34)
    screen = board.adjusted(14, 14, -14, -14)
    p.setBrush(_grad(screen.topLeft(), screen.bottomRight(), [(0, "#0F172A"), (1, "#0B1220")]))
    p.drawRoundedRect(screen, 22, 22)

    p.save()
    p.translate(236, 250)
    p.rotate(-5)
    sh = QPainterPath()
    pts = [(-84, -104), (38, -104), (84, -58), (84, 104), (-84, 104)]
    sh.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
    for i in range(6):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 22))
        p.save()
        p.translate(4 + i * 0.6, 7 + i * 0.6)
        p.drawPath(sh)
        p.restore()
    p.setBrush(_grad(QPointF(-84, -104), QPointF(84, 104), [(0, "#FFFFFF"), (1, "#E2E8F0")]))
    p.drawPath(sh)
    fold = QPolygonF([QPointF(38, -104), QPointF(38, -58), QPointF(84, -58)])
    p.setBrush(_grad(QPointF(38, -104), QPointF(84, -58), [(0, "#EF4444"), (1, "#DC2626")]))
    p.drawPolygon(fold)
    p.setBrush(QColor("#CBD5E1"))
    for y, wd in ((-52, 100), (-26, 124), (0, 112), (26, 124)):
        p.drawRoundedRect(QRectF(-62, y, wd, 9), 4.5, 4.5)

    left, right = [], []
    n = 40
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 3 * -66 + 3 * (1 - t) ** 2 * t * -30 + 3 * (1 - t) * t ** 2 * 10 + t ** 3 * 62
        y = (1 - t) ** 3 * 84 + 3 * (1 - t) ** 2 * t * 20 + 3 * (1 - t) * t ** 2 * 100 + t ** 3 * 34
        t2 = (1 - t) ** 2 * 3 * (-30 + 66) + 6 * (1 - t) * t * (10 + 30) + 3 * t ** 2 * (62 - 10)
        dy = -3 * (1 - t) ** 2 * 64 + 6 * (1 - t) * t * 80 + 3 * t ** 2 * -66
        ln = math.hypot(t2, dy) or 1.0
        nx, ny = -dy / ln, t2 / ln
        wd = 3 + 15 * math.sin(math.pi * min(1.0, t * 1.15)) ** 1.2
        left.append(QPointF(x + nx * wd / 2, y + ny * wd / 2))
        right.append(QPointF(x - nx * wd / 2, y - ny * wd / 2))
    p.setBrush(_grad(QPointF(-66, 84), QPointF(62, 34), [(0, "#F59E0B"), (1, "#FDE047")]))
    p.drawPolygon(QPolygonF(left + right[::-1]))

    p.translate(62, 34)
    p.rotate(38)
    body = QPainterPath()
    body.addRoundedRect(QRectF(-13, -112, 26, 86), 8, 8)
    p.setBrush(QColor(0, 0, 0, 40))
    p.drawPath(body.translated(4, 4))
    p.setBrush(_grad(QPointF(-13, 0), QPointF(13, 0), [(0, "#B45309"), (0.45, "#FDE047"), (1, "#F59E0B")]))
    p.drawPath(body)
    p.setBrush(QColor("#FDE68A"))
    p.drawRect(QRectF(-13, -48, 26, 7))
    nib = QPolygonF([QPointF(-13, -26), QPointF(13, -26), QPointF(7, -4), QPointF(0, 6), QPointF(-7, -4)])
    p.setBrush(_grad(QPointF(-13, -26), QPointF(13, 0), [(0, "#FEF3C7"), (1, "#D97706")]))
    p.drawPolygon(nib)
    p.setBrush(QColor("#7C2D12"))
    p.drawEllipse(QPointF(0, -14), 3, 3)
    p.restore()

    c = QPointF(398, 396)
    for i in range(7):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 24))
        p.drawEllipse(QPointF(c.x() + 2, c.y() + 8), 70 + i, 70 + i)
    p.setBrush(_grad(QPointF(c.x() - 70, c.y() - 70), QPointF(c.x() + 70, c.y() + 70),
                     [(0, "#10B981"), (1, "#059669")]))
    p.setPen(QPen(QColor(255, 255, 255, 225), 8))
    p.drawEllipse(c, 70, 70)
    p.setPen(QPen(QColor("#FFFFFF"), 10, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor("#FFFFFF"))
    p.drawPolygon(QPolygonF([QPointF(c.x() - 18, c.y() - 34), QPointF(c.x() - 18, c.y() + 34),
                             QPointF(c.x() + 38, c.y())]))
    p.end()
    if size != S:
        return img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def app_icon_image(size: int = 512) -> QImage:
    global _APP_IMG
    if _APP_IMG is None:
        _APP_IMG = render_app_icon(512)
    if size == 512:
        return _APP_IMG
    return _APP_IMG.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


_CACHED_APP_ICON: Optional[QIcon] = None


def app_icon() -> QIcon:
    """512 px ana görselden 256..16 px katmanlı QIcon (tek sefer üretilip önbellekte tutulur)."""
    global _CACHED_APP_ICON
    if _CACHED_APP_ICON is not None:
        return _CACHED_APP_ICON
    icon = QIcon()
    for sz in (512, 256, 128, 64, 48, 32, 24, 16):
        icon.addPixmap(QPixmap.fromImage(app_icon_image(sz)))
    _CACHED_APP_ICON = icon
    return icon


def make_app_logo_pixmap(size: int = 72, dpr: Optional[float] = None) -> QPixmap:
    """Hakkında penceresi için büyük logo (aynı uygulama simgesi)."""
    eff_dpr = _resolve_dpr(dpr)
    pm = QPixmap.fromImage(app_icon_image(max(16, int(round(size * eff_dpr)))))
    pm.setDevicePixelRatio(eff_dpr)
    return pm
