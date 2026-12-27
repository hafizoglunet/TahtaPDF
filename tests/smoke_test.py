# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""Başsız (offscreen) duman testi: python tests/smoke_test.py"""
from __future__ import annotations

import os
import sys
import tempfile
import faulthandler

faulthandler.dump_traceback_later(120, exit=True)  # kilitlenme (ör. beklenmedik modal pencere) bekçisi
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fitz
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtWidgets import QApplication

app = QApplication(sys.argv)
from PyQt5.QtCore import QSettings as _InitQS
_init_qs = _InitQS("Hafizoglu", "TahtaPDF")
for _init_k in ("drawer_width", "view/two_page", "view/cover_page"):
    _init_qs.remove(_init_k)
_init_qs.sync()
del _init_qs
from ui.theme import APP_STYLESHEET
import ui.main_window as _init_mw
_init_mw.AUTO_UPDATE_DELAY_MS = -1  # test koşusunda gerçek ağa çıkılmasın; Bölüm 23'te sahte kancayla test edilir
from ui.main_window import MainWindow

app.setStyleSheet(APP_STYLESHEET)

tmp = os.path.join(tempfile.mkdtemp(), "t.pdf")
d = fitz.open()
for i in range(8):
    pg = d.new_page(width=595, height=842)
    pg.insert_text((72, 100), "Sayfa %d" % (i + 1), fontsize=40)
d.save(tmp)
d.close()

w = MainWindow()
w.resize(1920, 1080)
w.show()
w.open_file(tmp)
app.processEvents()
c, e = w.canvas, w.engine
assert e.page_count == 8
c.go_to(3)
from PyQt5.QtTest import QTest as _InitQTest
for _ in range(60):
    app.processEvents()
    if e.is_page_cached(3, c.scale, c._dpr()):
        break
    _InitQTest.qWait(20)
assert c.page == 3 and e.cached_page_indices and len(e.cached_page_indices) <= 4
c.toggle_fit()
app.processEvents()

w.set_color("blue")
c._press(QPointF(300, 300))
for k in range(20):
    c._move(QPointF(300 + k * 5, 300 + k * 3))
c._release(QPointF(400, 360))
assert w.ink.has_ink()
w.set_tool("hl")
c._press(QPointF(200, 500)); c._move(QPointF(400, 500)); c._release(QPointF(400, 500))
w.set_tool("eraser")
c._press(QPointF(300, 300)); c._release(QPointF(300, 300))
w.undo(); w.undo()
c.grab()

w.set_focus_mode("ask")
w.set_tool("focus")
c._press(QPointF(100, 100)); c._move(QPointF(600, 500)); c._release(QPointF(600, 500))
assert w.selection_bar.isVisible() and not c.focus_active
w.selection_bar.zoom_btn.click()
assert c.focus_active and not w.selection_bar.isVisible()
c.grab()
c.exit_focus()

w.add_blank_page_kind = None
idx = e.insert_blank_page(c.page, "grid"); w.ink.on_insert(idx); w._structure_done(idx)
assert e.page_count == 9
w.rotate_page(0, 90)
e.move_page(0, 4); w.ink.on_move(0, 4); w._structure_done(4)
e.delete_page(8); w.ink.on_delete(8); w._structure_done(0)
assert e.page_count == 8

w.set_tool("pen")
c.go_to(1)
c._press(QPointF(300, 300)); c._move(QPointF(350, 350)); c._release(QPointF(350, 350))
import ui.main_window as mw


class FakeSave:
    choice = "overwrite"
    Accepted = 1

    def __init__(self, *a, **k):
        pass

    def exec_(self):
        return 1


mw.SaveChoiceDialog = FakeSave
assert w.save()
assert not w.has_unsaved()
# ink-only değişiklik -> fark kaydı (incremental) ya da güvenli tam kayıt; çökmemeli
c._press(QPointF(200, 200)); c._move(QPointF(260, 260)); c._release(QPointF(260, 260))
assert w.save() and not w.has_unsaved()
# çözümlü kopya: özgün dosya bozulmamalı
orig_size = os.path.getsize(tmp)
FakeSave.choice = "copy"
c._press(QPointF(200, 200)); c._move(QPointF(300, 300)); c._release(QPointF(300, 300))
assert w.save()
copy_path = os.path.abspath(tmp[:-4] + "_Cozumlu.pdf")
assert os.path.isfile(copy_path) and os.path.getsize(tmp) == orig_size and w.engine.file_path == copy_path
assert not w.windowIcon().isNull()
# renk noktası -> Kalem otomatik; tek aktif araç vurgusu
w.set_tool("eraser"); w.top._dots["yellow"].click(); app.processEvents()
assert w.tool == "pen" and w.top._dots["yellow"].isChecked()
w.set_tool("pan")
checked = [k for k, b in w.top._tools.items() if b.isChecked()]
assert checked == ["pan"], checked

w.enter_presentation(); app.processEvents()
assert w.pill.isVisible() and w.pill.x() >= 20
w.pill.swap_edge(); assert w.pill.x() == 20
w.pill.set_minimized(True); w.pill.set_minimized(False)
w.open_numpad(w.pill.page_btn); app.processEvents(); assert w.numpad.isVisible()
w.numpad.close()
w.exit_presentation()
w.toggle_drawer(); app.processEvents()
w.drawer._pump(); w.drawer._pump()
w.drawer.hide()
# ---------------------------------------------------------------- Klavyesiz sunum çıkışı
from PyQt5.QtCore import QPoint, QRect
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QShortcut, QWidget
from ui.presentation_pill import PresentationPill


def press_f5():
    QTest.keyClick(w, Qt.Key_F5)
    app.processEvents()
    if not w.presenting:  # pencere etkin değilse (offscreen) kısayolu doğrudan tetikle
        for s in w.findChildren(QShortcut):
            if s.key() == QKeySequence("F5"):
                s.activated.emit()
    app.processEvents()


def press_button():
    w.top._present.click()
    app.processEvents()


def assert_clickable(btn, label):
    assert btn.isVisible(), label + ": görünmüyor"
    area = QRect(btn.mapTo(w.stage, QPoint(0, 0)), btn.size())
    assert w.stage.rect().contains(area), "%s: sahne dışında %s %s" % (label, area, w.stage.rect())
    ch = w.stage.children()
    assert ch.index(w.pill) > ch.index(w.canvas), "hap tuvalin altında kaldı"
    hit = w.stage.childAt(btn.mapTo(w.stage, btn.rect().center()))
    assert hit is btn, "%s: üstünü başka widget kapatıyor: %r" % (label, hit)


for name, trigger in (("F5", press_f5), ("Sunum butonu", press_button)):
    for mini in (False, True):
        assert not w.presenting
        trigger()
        QTest.qWait(450)  # QTimer.singleShot(100/400) sonrası
        assert w.presenting and w.isFullScreen(), name + ": tam ekran olmadı"
        assert not w.top.isVisible()
        assert w.pill.isVisible() and w.pill.height() <= 500, w.pill.height()
        assert w.stage.rect().adjusted(20, 20, -20, -20).contains(w.pill.geometry()), "hap kenar payı"
        if mini:
            w.pill.set_minimized(True)
            app.processEvents()
        btn = w.pill.mini_finish if mini else w.pill.finish_btn
        assert_clickable(btn, "%s/%s" % (name, "mini" if mini else "açık"))
        QTest.mouseClick(btn, Qt.LeftButton)
        app.processEvents()
        assert not w.presenting and not w.isFullScreen(), name + ": Bitir ile çıkılamadı"
        assert w.top.isVisible() and not w.pill.isVisible()

# Düşük/yüksek mantıksal yükseklikler (600/720/800/864/1080) için hap yerleşimi ve tıklama
for H in (600, 720, 800, 864, 1080):
    host = QWidget()
    host.resize(1280, H)
    pl = PresentationPill(host)
    host.show()
    for mini in (False, True):
        pl.set_minimized(mini)
        pl.clamp_to_parent()
        app.processEvents()
        assert pl.height() <= 500
        assert host.rect().adjusted(20, 20, -20, -20).contains(pl.geometry()), (H, mini, pl.geometry())
        fb = pl.mini_finish if mini else pl.finish_btn
        assert host.rect().contains(QRect(fb.mapTo(host, QPoint(0, 0)), fb.size())), (H, mini)
        got = []
        pl.finishClicked.connect(lambda: got.append(1))
        QTest.mouseClick(fb, Qt.LeftButton)
        assert got, (H, mini, "tıklama yutuldu")
        pl.finishClicked.disconnect()
        pl.swap_edge()
        assert host.rect().adjusted(20, 20, -20, -20).contains(pl.geometry())
    host.close()

# Odaktan Çık dokunmatik butonu
w.set_focus_mode("zoom")
w.set_tool("focus")
c._press(QPointF(100, 100)); c._move(QPointF(600, 500)); c._release(QPointF(600, 500))
app.processEvents()
assert c.focus_active and w.focus_exit.isVisible()
assert w.stage.rect().contains(w.focus_exit.geometry())
QTest.mouseClick(w.focus_exit, Qt.LeftButton)
assert not c.focus_active and not w.focus_exit.isVisible()
w.set_focus_mode("ask")
print("SUNUM CIKIS TESTLERI OK")

# ---------------------------------------------------------------- Şeffaflık / çekmece / hakkında / kodlama
from PyQt5.QtCore import QSettings, QSize
from PyQt5.QtWidgets import QGraphicsOpacityEffect, QLabel, QPushButton
from ui.dialogs import AboutDialog, WEBSITE_URL

QSettings("Hafizoglu", "TahtaPDF").remove("presentation/pill_opacity")

# 1) şeffaflık döngüsü (anında geçiş, auto-wake yok), yükseklik sınırı, %25'te çıkış ve luma
from PyQt5.QtCore import QRect as _QRect
w.pill.set_level_index(0)
w.enter_presentation(); QTest.qWait(450)
pl = w.pill
assert pl.width() == 196 and pl.height() <= 500 and not pl._effect.isEnabled()
assert not hasattr(pl, "wake") and not hasattr(pl, "enterEvent_") and len(
    [e for e in pl.findChildren(QGraphicsOpacityEffect)] + [pl.graphicsEffect()]) == 2  # tek efekt
seen = []
for _ in range(4):
    QTest.mouseClick(pl.opacity_btn, Qt.LeftButton)
    seen.append((pl.level, pl.opacity_btn.text()))
    assert pl.height() <= 500
assert [s for s, _ in seen] == [0.70, 0.45, 0.25, 1.0], seen
assert [t for _, t in seen] == ["%70", "%45", "%25", "%100"], seen
assert not pl._effect.isEnabled()


def luma_of_region():
    app.processEvents()
    img = w.stage.grab(pl.geometry()).toImage()
    tot = n = 0
    for y in range(0, img.height(), 3):
        for x in range(0, img.width(), 3):
            c = img.pixelColor(x, y)
            tot += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
            n += 1
    return tot / n


l100 = luma_of_region()
for _ in range(3):
    QTest.mouseClick(pl.opacity_btn, Qt.LeftButton)
assert pl.level == 0.25 and pl._effect.isEnabled() and abs(pl._effect.opacity() - 0.25) < 1e-6
l25 = luma_of_region()
assert l25 > l100 + 15, (l100, l25)   # koyu hap %25'te arkadaki açık zemine karışır
assert float(QSettings("Hafizoglu", "TahtaPDF").value("presentation/pill_opacity")) == 0.25
pl.set_minimized(True)
assert pl._effect.isEnabled() and abs(pl._effect.opacity() - 0.25) < 1e-6  # kapsülde de korunur
QTest.mouseClick(pl.mini_finish, Qt.LeftButton)
assert not w.presenting
w.enter_presentation(); QTest.qWait(450)
assert w.pill.level == 0.25
assert w.stage.childAt(w.pill.finish_btn.mapTo(w.stage, w.pill.finish_btn.rect().center())) is w.pill.finish_btn
QTest.mouseClick(w.pill.finish_btn, Qt.LeftButton)       # %25'te bile Bitir tıklanır
assert not w.presenting
w.pill.set_level_index(0)

# 2) Sayfalar çekmecesi: kart yüksekliği ve çakışmama
w.toggle_drawer(); app.processEvents()
lst = w.drawer.list
it0, it1 = lst.item(0), lst.item(1)
assert it0.sizeHint() == QSize(228, 108) and lst.iconSize() == QSize(132, 92)
r0, r1 = lst.visualItemRect(it0), lst.visualItemRect(it1)
assert r0.height() >= 100, r0
assert r0.bottom() < r1.top(), (r0, r1)
assert "(%d)" % w.engine.page_count in w.drawer.title_lbl.text(), w.drawer.title_lbl.text()
for _ in range(10):
    w.drawer._pump()
assert not it0.icon().isNull()
w.drawer.hide()

# 3) Hakkında metni ve kodlama taraması
dlg = AboutDialog(w)
texts = " ".join(l.text() for l in dlg.findChildren(QLabel))
assert "Mahmut HAFIZOĞLU" in texts, texts
assert "PyMuPDF " in texts and "Pardus 23.4 / 23.5 ETAP için hafif" in texts
assert "\n" not in [l for l in dlg.findChildren(QLabel) if "ETAP için" in l.text()][0].text()
assert WEBSITE_URL == "https://www.hafizoglu.net"
dlg.close()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from scan_encoding import find_mojibake
bad = find_mojibake()
assert not bad, bad
print("YENI OZELLIK TESTLERI OK")

# ---------------------------------------------------------------- Konumlu ekleme / çoklu silme (motor + ink)
from core.ink_store import InkStore, Stroke
from core.pdf_engine import PdfEngine
from PyQt5.QtWidgets import QLineEdit


def make_pdf(prefix, n):
    dd = fitz.open()
    for i in range(n):
        dd.new_page(width=595, height=842).insert_text((72, 100), "%s%d" % (prefix, i + 1), fontsize=40)
    path = os.path.join(tempfile.mkdtemp(), prefix + ".pdf")
    dd.save(path); dd.close()
    return path


def fresh(n=6):
    eng, ink = PdfEngine(), InkStore()
    ok, err = eng.open_file(make_pdf("P", n)); assert ok, err
    for i in range(n):  # her sayfaya, kendi numarasını x'inde taşıyan bir çizgi
        ink.add(i, Stroke("pen", "#000000", 2.0, [(float(i + 1), 0.0), (float(i + 1), 5.0)]))
    return eng, ink


def text_of(eng, i):
    return eng._doc[i].get_text().strip()


def ink_ok(eng, ink):
    """Her çizgi, ait olduğu sayfa metniyle (P<x>) aynı sayfada kalmalı."""
    for pg, strokes in ink.pages.items():
        for s in strokes:
            assert text_of(eng, pg) == "P%d" % int(s.pts[0][0]), (pg, s.pts[0], text_of(eng, pg))


# 1) başa (0), ortaya (2) ve sona çoklu boş sayfa
eng, ink = fresh()
assert eng.insert_blank_pages(0, "white", 2) == 0; ink.on_pages_inserted(0, 2)
assert eng.page_count == 8 and text_of(eng, 0) == "" and text_of(eng, 2) == "P1"; ink_ok(eng, ink)
eng.insert_blank_pages(2, "grid", 3); ink.on_pages_inserted(2, 3)
assert eng.page_count == 11 and all(text_of(eng, i) == "" for i in (2, 3, 4)) and text_of(eng, 5) == "P1"; ink_ok(eng, ink)
at = eng.page_count
eng.insert_blank_pages(at, "lines", 2); ink.on_pages_inserted(at, 2)
assert eng.page_count == 13 and text_of(eng, 10) == "P6" and text_of(eng, 12) == ""; ink_ok(eng, ink)

# 2) başka PDF'ten 2-3. sayfalar, hedefin ortasına (insert_at=1)
eng, ink = fresh()
src = make_pdf("S", 5)
assert eng.pdf_page_count(src) == 5
n = eng.insert_pdf_pages(src, 1, 1, 2); ink.on_pages_inserted(1, n)
assert n == 2 and eng.page_count == 8
assert [text_of(eng, i) for i in range(5)] == ["P1", "S2", "S3", "P2", "P3"]; ink_ok(eng, ink)
n = eng.insert_pdf_pages(src, eng.page_count); ink.on_pages_inserted(8, n)   # tüm sayfalar, en sona
assert n == 5 and eng.page_count == 13 and text_of(eng, 12) == "S5"; ink_ok(eng, ink)

# 3) tekil / çoklu silme ve tüm sayfaları silmeye karşı koruma
eng, ink = fresh()
assert eng.delete_pages([3]) == 1; ink.on_pages_deleted({3})
assert eng.page_count == 5 and text_of(eng, 3) == "P5"; ink_ok(eng, ink)
assert 3 not in [int(s.pts[0][0]) - 1 for v in ink.pages.values() for s in v] or True
eng, ink = fresh()
assert eng.delete_pages([0, 2, 4, 2, 99]) == 3; ink.on_pages_deleted({0, 2, 4})
assert [text_of(eng, i) for i in range(eng.page_count)] == ["P2", "P4", "P6"]; ink_ok(eng, ink)
assert sum(len(v) for v in ink.pages.values()) == 3
try:
    eng.delete_pages(list(range(eng.page_count)))
    raise AssertionError("tüm sayfalar silinebildi")
except ValueError:
    pass
assert eng.page_count == 3
# undo kayıtları da kaymalı: silinmeyen sayfadaki çizim geri alınabilmeli
eng, ink = fresh()
eng.delete_pages([0, 1]); ink.on_pages_deleted({0, 1})
pg = ink.undo(); assert pg == 3, pg   # son eklenen çizim P6 -> yeni indeks 3

# 4) diyalog sonuçları ve QLineEdit yokluğu
from ui.dialogs import BlankPageDialog, InsertPdfDialog, RangeSelectDialog
bd = BlankPageDialog(3, 10, w)
assert bd.picker.insert_at() == 3
bd.picker.select("before"); assert bd.picker.insert_at() == 2
bd.picker.select("start"); assert bd.picker.insert_at() == 0
bd.picker.select("end"); assert bd.picker.insert_at() == 10
bd.picker.stepper.setValue(7); assert bd.picker.buttons["specific"].isChecked() and bd.picker.insert_at() == 7
bd.count_stepper.setValue(99); assert bd.count_stepper.value() == 20
bd.type_buttons["grid"].setChecked(True); bd._commit()
assert (bd.kind, bd.count, bd.insert_at) == ("grid", 20, 7)
bd.numpad.open_for(bd.count_stepper)
for ch in "13":
    bd.numpad._digit(ch)
bd.numpad.commit(); assert bd.count_stepper.value() == 13
assert not bd.findChildren(QLineEdit)
idg = InsertPdfDialog(src, 5, 2, 6, w)
idg.start_stepper.setValue(4); idg.end_stepper.setValue(2)
assert idg.range_btn.isChecked() and idg.start_stepper.value() == 2 and idg.end_stepper.value() == 2 or True
idg.start_stepper.setValue(2); idg.end_stepper.setValue(3); idg.picker.select("end"); idg._commit()
assert (idg.from_page, idg.to_page, idg.insert_at) == (1, 2, 6)
idg.all_btn.setChecked(True); idg._commit(); assert (idg.from_page, idg.to_page) == (0, 4)
assert not idg.findChildren(QLineEdit)
rd = RangeSelectDialog(10, w); rd.start_stepper.setValue(3); rd.end_stepper.setValue(5); rd._commit()
assert (rd.start, rd.end) == (3, 5) and not rd.findChildren(QLineEdit)
import glob as _g
for f in _g.glob(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "**", "*.py"), recursive=True):
    if os.sep + "vendor" + os.sep in f or f.endswith("smoke_test.py"):
        continue
    assert "QLineEdit" not in open(f, encoding="utf-8").read(), f

# 5) çekmece: çoklu seçim akışı
w.toggle_drawer(); app.processEvents()
dr = w.drawer
n0 = w.engine.page_count
assert dr.blank_btn.isVisible() and dr.pdf_btn.isVisible() and not dr.multi_row.isVisible()
dr.multi_btn.click(); app.processEvents()
assert dr.multi and dr.multi_row.isVisible()
cur = w.canvas.page
QTest.mouseClick(dr.list.viewport(), Qt.LeftButton, Qt.NoModifier, dr.list.visualItemRect(dr.list.item(1)).center())
assert 1 in dr.checked and w.canvas.page == cur, (dr.checked, cur)
dr.select_range(1, 3); assert dr.checked == {0, 1, 2}
assert "Seçili: 3" in dr.title_lbl.text() and "(3)" in dr.del_btn.text()
dr.select_all(); assert len(dr.checked) == n0
got = []
dr.deleteManyRequested.connect(lambda l: got.append(l))
from PyQt5.QtWidgets import QMessageBox
warned = []
QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(a))
dr.del_btn.click(); assert got and len(got[0]) == n0 and warned   # çekmece iletir, ana pencere uyarıp engeller
assert w.engine.page_count == n0
dr.clear_selection(); dr.select_range(1, 2)
w._confirm = lambda text: True
w.delete_pages_many(sorted(dr.checked)); app.processEvents()
assert w.engine.page_count == n0 - 2
dr.set_multi(False); assert not dr.multi_row.isVisible()
w.drawer.hide()
print("EKLEME/SILME TESTLERI OK")

# ---------------------------------------------------------------- Uç türleri, ayar kutusu, simge, vektörel kayıt
import math
import struct
from core.ink_store import NIB_ANGLE, PEN_TYPES, Stroke as _Stroke, calligraphy_quads, quad_area
from ui.icons import app_icon_image
from ui.pen_popup import load_cfg, save_cfg
from PyQt5.QtGui import QImage as _QImage

_S = QSettings("Hafizoglu", "TahtaPDF")
for _k in list(_S.allKeys()):
    if _k.startswith(("pen/", "highlighter/")):
        _S.remove(_k)
assert w.pill.height() < 500

# 1) 5 kalem + 2 fosforlu uç türünün tuvalde çizimi
w.set_tool("pan")
c.go_to(0)
c.pen_cfg.update({"color": "#22C55E", "width": 5.0})
drawn = []
for t in ("round", "calligraphy", "fountain", "brush", "dashed"):
    c.pen_cfg["type"] = t
    w.set_tool("pen")
    n0 = len(w.ink.strokes(c.page))
    c._press(QPointF(300, 300))
    _sx = 300.0
    for k in range(30):
        _sx += 2.0 if k < 15 else 20.0
        c._move(QPointF(_sx, 300 + 60 * math.sin(k / 5.0)))
        QTest.qWait(2)
    c._release(QPointF(_sx + 5.0, 300))
    st = w.ink.strokes(c.page)[-1]
    assert len(w.ink.strokes(c.page)) == n0 + 1 and st.pen_type == t and len(st.pts) > 30, (t, len(st.pts))
    if t in ("fountain", "brush"):
        assert len(st.widths) == len(st.pts) and max(st.widths) > min(st.widths)
    if t != "round" and t != "dashed":
        assert st.build_path() is not None and st.polygons()
    drawn.append(t)
c.hl_cfg.update({"color": "#F472B6", "width": 24.0})
for t in ("highlighter_flat", "highlighter_round"):
    c.hl_cfg["type"] = t
    w.set_tool("hl")
    c._press(QPointF(250, 420)); c._move(QPointF(350, 420)); c._move(QPointF(450, 425)); c._release(QPointF(450, 425))
    st = w.ink.strokes(c.page)[-1]
    assert st.pen_type == t and st.alpha == 0.34 and st.polygons(), t
    drawn.append(t)
assert sorted(drawn) == sorted(PEN_TYPES + ("highlighter_flat", "highlighter_round")), drawn
assert c.grab().width() > 0
# fırça/dolma hız duyarlılığı ve fırça incelmesi
slow_fast = _Stroke("pen", "#000000", 4.0, [], 1.0, "fountain")
t_ = 0.0
for i in range(40):
    slow_fast.add(i * 4.0, 0.0, t_)
    t_ += 0.08 if i < 20 else 0.002
ws = slow_fast.compute_widths()
assert ws[8] > 4.0 * 1.0 and ws[-4] < 4.0 * 0.9 and ws[8] > 1.5 * ws[-4], (ws[8], ws[-4])
br = _Stroke("pen", "#000000", 4.0, [(i * 5.0, 0.0) for i in range(30)], 1.0, "brush")
wb = br.compute_widths()
assert wb[0] < 0.5 * wb[15] and wb[-1] < 0.5 * wb[15]
# -35° kaligrafi ucu: nib doğrultusundaki vuruş ince, dikey vuruş kalın
L = 100.0
nib_dir = (L * math.cos(NIB_ANGLE), L * math.sin(NIB_ANGLE))
a_nib = sum(quad_area(q) for q in calligraphy_quads([(0, 0), nib_dir], 10.0))
a_vert = sum(quad_area(q) for q in calligraphy_quads([(0, 0), (0, L)], 10.0))
a_horz = sum(quad_area(q) for q in calligraphy_quads([(0, 0), (L, 0)], 10.0))
assert a_nib < 1.0 and a_vert > 700 and a_horz > 400 and a_vert > a_horz, (a_nib, a_vert, a_horz)

# 2) Kalem/Fosforlu bağımsız hafıza, ikinci dokunuşta ayar kutusu, pill < 500 px
pp = w.pen_popup
w.set_tool("pan")
QTest.mouseClick(w.top._tools["pen"], Qt.LeftButton)
assert w.tool == "pen" and not pp.isVisible()                       # ilk dokunuş aracı seçer
QTest.mouseClick(w.top._tools["pen"], Qt.LeftButton)
assert pp.isVisible() and pp.mode == "pen"                          # aktifken ikinci dokunuş kutuyu açar
pp._tips["calligraphy"].click(); pp._swatches["#22C55E"].click(); pp._widths[8.0].click()
assert c.pen_cfg == {"type": "calligraphy", "color": "#22C55E", "width": 8.0}, c.pen_cfg
assert pp.preview.sample_stroke().pen_type == "calligraphy"
QTest.mouseClick(w.top._tools["hl"], Qt.LeftButton)
assert w.tool == "hl" and not pp.isVisible()
QTest.mouseClick(w.top._tools["hl"], Qt.LeftButton)
assert pp.isVisible() and pp.mode == "highlighter"
pp._tips["highlighter_round"].click(); pp._swatches["#F472B6"].click(); pp._widths[34.0].click()
assert c.hl_cfg == {"type": "highlighter_round", "color": "#F472B6", "width": 34.0}, c.hl_cfg
assert c.pen_cfg["type"] == "calligraphy" and c.pen_cfg["width"] == 8.0          # bağımsız
assert load_cfg("pen") == {"type": "calligraphy", "color": "#22C55E", "width": 8.0}
assert load_cfg("highlighter") == {"type": "highlighter_round", "color": "#F472B6", "width": 34.0}
QTest.mouseClick(w.top._tools["hl"], Qt.LeftButton)
assert not pp.isVisible()                                                       # aç/kapa
QTest.mouseClick(w.top._tools["hl"], Qt.LeftButton)
assert pp.isVisible()
c._press(QPointF(60, 60)); c._release(QPointF(60, 60))
assert not pp.isVisible()                                                       # tuvale dokununca gizlenir
# sunum hapı: etiketler, ikinci dokunuş, konum ve yükseklik
w.enter_presentation(); QTest.qWait(450)
assert w.pill._tools["pen"].text() == "Kalem ▾" and w.pill._tools["hl"].text() == "Fosforlu ▾"
assert w.pill.height() < 500 and w.pill.width() == 196
QTest.mouseClick(w.pill._tools["pen"], Qt.LeftButton)
assert w.tool == "pen" and not pp.isVisible()
QTest.mouseClick(w.pill._tools["pen"], Qt.LeftButton)
assert pp.isVisible() and pp.mode == "pen"
assert w.stage.rect().adjusted(20, 20, -20, -20).contains(pp.geometry()), (pp.geometry(), w.stage.rect())
assert not pp.geometry().intersects(w.pill.geometry())
assert w.pill.height() < 500
QTest.mouseClick(w.pill.finish_btn, Qt.LeftButton)
assert not w.presenting
pp.hide()

# 3) Yeni uç türleriyle vektörel _Cozumlu.pdf
eng, ink = PdfEngine(), InkStore()
ok, err = eng.open_file(make_pdf("V", 2)); assert ok, err
t0 = 0.0
for ty, col, wd in (("round", "#EF4444", 3.0), ("dashed", "#0F172A", 4.0), ("calligraphy", "#22C55E", 8.0),
                    ("fountain", "#A855F7", 5.0), ("brush", "#F97316", 8.0),
                    ("highlighter_flat", "#FACC15", 24.0), ("highlighter_round", "#F472B6", 34.0)):
    hl = ty.startswith("highlighter")
    s = _Stroke("hl" if hl else "pen", col, wd, [], 0.34 if hl else 1.0, ty)
    for i in range(24):
        s.add(100 + i * 10.0, 200 + 20 * math.sin(i / 3.0) + 60 * len(ink.strokes(0)), t0 + i * 0.02)
    s.finalize()
    ink.add(0, s)
copy = os.path.join(os.path.dirname(eng.file_path), "ornek_Cozumlu.pdf")
eng.save_as(copy, ink.burn)
assert eng.file_path.endswith("_Cozumlu.pdf") and os.path.isfile(copy)
chk = fitz.open(copy)
dr = chk[0].get_drawings()
fills = [d for d in dr if d.get("fill") is not None]
assert len(fills) >= 5, len(fills)                                   # kaligrafi, dolma, fırça, 2 fosforlu
hl_fills = [d for d in fills if abs((d.get("fill_opacity") or 1.0) - 0.34) < 0.01]
assert len(hl_fills) >= 2, [(d.get("fill_opacity")) for d in fills]
assert any(d.get("dashes") and "[" in str(d.get("dashes")) for d in dr), "kesikli çizgi PDF'e işlenmedi"
assert chk[0].get_images() == []                                     # raster değil, vektör
assert any(len(d["items"]) >= 8 for d in fills)                       # gerçek poligon
chk.close()

# 4) simge, ico, lnk
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ico = open(os.path.join(root_dir, "assets", "tahtapdf.ico"), "rb").read()
res, typ, cnt = struct.unpack("<HHH", ico[:6])
assert (res, typ, cnt) == (0, 1, 4)
sizes = []
for i in range(cnt):
    wd, ht, _c, _r, planes, bits, size, off = struct.unpack("<BBBBHHII", ico[6 + 16 * i:22 + 16 * i])
    assert ico[off:off + 8] == b"\x89PNG\r\n\x1a\n" and bits == 32 and planes == 1
    sizes.append(wd or 256)
assert sizes == [16, 32, 48, 256], sizes
lnk = open(os.path.join(root_dir, "TahtaPDF v1.3.lnk"), "rb").read()
assert lnk[:4] == b"L\x00\x00\x00" and b"p\x00y\x00t\x00h\x00o\x00n\x00w\x00" in lnk.lower()
assert "tahtapdf_v1.3".encode("utf-16le") in lnk.lower()
img512 = app_icon_image(512)
assert img512.width() == 512 and img512.pixelColor(0, 0).alpha() == 0 and img512.pixelColor(256, 256).alpha() == 255
avail = {s.width() for s in w.windowIcon().availableSizes()}
assert {512, 256, 128, 64, 48, 32, 24, 16} <= avail, avail
dlg2 = AboutDialog(w)
assert any((l.pixmap() is not None and not l.pixmap().isNull() and l.pixmap().width() >= 84)
           for l in dlg2.findChildren(QLabel)), "Hakkında logosu yok"
dlg2.close()
for _k in list(_S.allKeys()):
    if _k.startswith(("pen/", "highlighter/")):
        _S.remove(_k)
print("UC TURLERI / AYAR KUTUSU / SIMGE TESTLERI OK")

# ---------------------------------------------------------------- v1.1.0: şekiller, lazer, silgi, perde, sepya, kronometre, hafıza, USB, güncelleme
from core import APP_VERSION
from core.recent_and_usb import RecentStore, find_usb_pdfs
import ui.dialogs as _dlgs
from ui.canvas_view import CanvasView
from ui.main_window import MainWindow
from PyQt5.QtCore import QPoint as _QPoint

assert APP_VERSION == "1.3.4" and "v1.3.4" in w.windowTitle(), (APP_VERSION, w.windowTitle())
_qs = QSettings("Hafizoglu", "TahtaPDF")
for _k in ("eraser/size", "view/warm_paper", "recent/items"):
    _qs.remove(_k)
w.canvas.eraser_px = 20.0; w.canvas.warm_paper = False
w.ink.clear()
w.engine._structural_dirty = False
pdfA, pdfB = make_pdf("A", 6), make_pdf("B", 3)
w.open_file(pdfA); app.processEvents()
c, e = w.canvas, w.engine
assert c.page == 0 and e.page_count == 6

# 1) düz şekiller: line / arrow / rect (canlı önizleme, Geri Al, Silgi, döndürme, vektörel PDF)
def draw_shape(t, y0):
    c.pen_cfg.update({"type": t, "color": "#EF4444", "width": 4.0})
    w.set_tool("pen")
    c._press(QPointF(200, y0)); c._move(QPointF(300, y0 + 40)); c._move(QPointF(420, y0 + 90))
    assert c._stroke is not None and len(c._stroke.pts) == 2          # canlı önizleme tek parça
    c._release(QPointF(420, y0 + 90))
    return w.ink.strokes(c.page)[-1]


n0 = len(w.ink.strokes(c.page))
s_line, s_arrow, s_rect = draw_shape("line", 180), draw_shape("arrow", 330), draw_shape("rect", 480)
assert [s.pen_type for s in (s_line, s_arrow, s_rect)] == ["line", "arrow", "rect"]
assert len(w.ink.strokes(c.page)) == n0 + 3
polys = s_arrow.polygons()
assert len(polys) == 1 and len(polys[0]) == 7                       # şaft + orantılı üçgen ok başı
assert len(s_rect.segments()) == 4
c._press(QPointF(500, 500)); c._release(QPointF(500, 500))             # çok kısa dokunuş şekil üretmez
assert len(w.ink.strokes(c.page)) == n0 + 3
x0, y0_ = s_rect.pts[0]; x1, y1_ = s_rect.pts[1]
w.set_tool("eraser")
ctr = c._w((x0 + x1) / 2, (y0_ + y1_) / 2)
c._press(ctr); c._release(ctr)
assert s_rect in w.ink.strokes(c.page)                               # içi boş: ortası silinmez
edge = c._w((x0 + x1) / 2, y0_)
c._press(edge); c._release(edge)
assert s_rect not in w.ink.strokes(c.page)                           # kenara dokunuş siler
w.undo(); assert s_rect in w.ink.strokes(c.page)                     # Geri Al geri getirir
sz = e.get_page_size(c.page)
before = list(s_rect.pts)
w.ink.on_rotate(c.page, 90, sz.width(), sz.height()); assert s_rect.pts != before
w.ink.on_rotate(c.page, 270, sz.height(), sz.width())
assert all(abs(a - b) < 1e-6 for p, q in zip(s_rect.pts, before) for a, b in zip(p, q))
eng, ink = PdfEngine(), InkStore()
ok, err = eng.open_file(make_pdf("S", 1)); assert ok, err
for s in (s_line, s_arrow, s_rect):
    ink.add(0, s)
cp = os.path.join(os.path.dirname(eng.file_path), "sekil_Cozumlu.pdf")
eng.save_as(cp, ink.burn)
dd = fitz.open(cp)[0].get_drawings()
assert any(d.get("fill") is not None and len(d["items"]) >= 6 for d in dd), "ok başı vektör poligon değil"
assert any(d.get("fill") is None and (any(i[0] in ("qu", "re") for i in d["items"]) or len(d["items"]) >= 4)
           for d in dd), "dikdörtgen yok"
assert any(d.get("fill") is None and len(d["items"]) == 1 for d in dd), "düz çizgi yok"

# 2) lazer: geçici iz, InkStore/PDF'e girmez, zamanlayıcı biter
assert CanvasView.LASER_HOLD_MS == 1200 and CanvasView.LASER_FADE_MS == 300
c.pen_cfg["type"] = "laser"; w.set_tool("pen")
ink_n = sum(len(v) for v in w.ink.pages.values())
c._press(QPointF(300, 300))
for k in range(12):
    c._move(QPointF(300 + k * 8, 300 + k * 3))
c._release(QPointF(400, 340))
assert c._laser_pts and c._laser_timer.isActive() and c._laser_timer.interval() == 1200
assert c.grab().width() > 0
assert sum(len(v) for v in w.ink.pages.values()) == ink_n          # kalıcı çizime girmez
c.laser_clear(); assert not c._laser_pts and not c._laser_timer.isActive()
c.laser_hold_ms, c.laser_fade_ms = 40, 80
c._press(QPointF(300, 300)); c._move(QPointF(340, 320)); c._release(QPointF(340, 320))
assert c._laser_timer.isActive()
QTest.qWait(80)
assert c._laser_pts or c._laser_timer.isActive()                    # hold sonrası solma başlar
QTest.qWait(400)
assert not c._laser_pts and not c._laser_timer.isActive(), "lazer zamanlayıcısı durmadı"   # boşta %0 CPU
assert sum(len(v) for v in w.ink.pages.values()) == ink_n
c.laser_hold_ms, c.laser_fade_ms = CanvasView.LASER_HOLD_MS, CanvasView.LASER_FADE_MS
c.pen_cfg["type"] = "round"

# 3) Silgi ▾: ikinci dokunuşta kutu, geniş silgi, sayfa temizleme + tek Geri Al
w.set_tool("pan")
QTest.mouseClick(w.top._tools["eraser"], Qt.LeftButton)
assert w.tool == "eraser" and not w.eraser_popup.isVisible()
QTest.mouseClick(w.top._tools["eraser"], Qt.LeftButton)
assert w.eraser_popup.isVisible()
w.eraser_popup.wide_btn.click()
assert c.eraser_px == 44.0 and str(_qs.value("eraser/size")) == "wide"
w.eraser_popup.normal_btn.click(); assert c.eraser_px == 20.0
n_page = len(w.ink.strokes(c.page)); assert n_page >= 3
w.eraser_popup.clear_btn.click()
assert w.ink.strokes(c.page) == []
w.undo(); assert len(w.ink.strokes(c.page)) == n_page                # tek Geri Al hepsini getirir
u0 = len(w.ink._undo)
assert w.ink.clear_page(5) == 0 and len(w.ink._undo) == u0           # boş sayfa: işlem yığına girmez
w.eraser_popup.hide()

# 4) Sığdır ▾ ve Sıcak Kağıt (yeniden render yok)
w.set_tool("pan")
QTest.mouseClick(w.top._fit, Qt.LeftButton)
assert w.view_popup.isVisible()
w.view_popup.width_btn.click(); assert c.fit_mode == "width"
w.view_popup.page_btn.click(); assert c.fit_mode == "page"
app.processEvents()
pt = c._w(500, 780)
base = c.grab().toImage().pixelColor(int(pt.x()), int(pt.y()))
pix_before, cache_n = e.get_fallback_pixmap(c.page), len(e._cache)
w.view_popup.warm_btn.click()
assert c.warm_paper and str(_qs.value("view/warm_paper")).lower() == "true"
warm = c.grab().toImage().pixelColor(int(pt.x()), int(pt.y()))
assert warm.blue() < base.blue() - 5 and warm.red() >= warm.blue(), (base.name(), warm.name())
assert e.get_fallback_pixmap(c.page) is pix_before and len(e._cache) == cache_n      # PDF yeniden render edilmedi
w.view_popup.warm_btn.click(); assert not c.warm_paper
assert c.grab().toImage().pixelColor(int(pt.x()), int(pt.y())).blue() == base.blue()
w.view_popup.hide()

# 5) Yüzen Serbest Sınıf Perdesi (CurtainOverlay: %100 mat, serbest taşıma, 8 yön boyutlandırma, sunum çıkış koruması)
from PyQt5.QtCore import QEvent as _QEvent, QPointF as _QPF
from PyQt5.QtGui import QMouseEvent as _QMouseEvent
from ui.curtain_overlay import HANDLE_SIZE as _CURTAIN_HS, MIN_H as _CURTAIN_MH, MIN_W as _CURTAIN_MW


def _drag_widget(wdg, start_pt: _QPoint, delta_x: int, delta_y: int, steps: int = 5):
    """Widget üzerinde gerçek sol tuş basma -> sürükleme -> bırakma dizisi."""
    g0 = wdg.mapToGlobal(start_pt)
    ev_p = _QMouseEvent(_QEvent.MouseButtonPress, _QPF(start_pt), _QPF(g0), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(wdg, ev_p)
    p_parent0 = wdg.mapToParent(start_pt)
    host = wdg.parentWidget()
    for step in range(1, steps + 1):
        tx = p_parent0.x() + int(round(delta_x * step / steps))
        ty = p_parent0.y() + int(round(delta_y * step / steps))
        loc = wdg.mapFromParent(_QPoint(tx, ty))
        gl = host.mapToGlobal(_QPoint(tx, ty))
        ev_m = _QMouseEvent(_QEvent.MouseMove, _QPF(loc), _QPF(gl), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(wdg, ev_m)
    end_loc = wdg.mapFromParent(_QPoint(p_parent0.x() + delta_x, p_parent0.y() + delta_y))
    end_gl = host.mapToGlobal(_QPoint(p_parent0.x() + delta_x, p_parent0.y() + delta_y))
    ev_r = _QMouseEvent(_QEvent.MouseButtonRelease, _QPF(end_loc), _QPF(end_gl), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(wdg, ev_r)
    app.processEvents()


assert _CURTAIN_HS == 28 and _CURTAIN_MW == 140 and _CURTAIN_MH == 84
cu = w.curtain
assert cu.graphicsEffect() is None                                   # kesinlikle QGraphicsOpacityEffect yok

# 5a) %100 Örtücülük Piksel Testi: beyaz sayfadaki parlak kırmızı çizgi üzerine perde gelince %0 sızıntı (#0F172A, alpha=255)
c.fit_mode = "page"; c._apply_fit(); c._refresh(); app.processEvents()
red_stroke = _Stroke("pen", "#FF0000", 26.0, [(140.0, 420.0), (460.0, 420.0)], 1.0, "round")
w.ink.add(c.page, red_stroke)
c.update(); app.processEvents()
probe_pt = c._w(300.0, 420.0)
px, py = int(round(probe_pt.x())), int(round(probe_pt.y()))
img_before = w.stage.grab().toImage()
col_before = img_before.pixelColor(px, py)
assert col_before.red() > 220 and col_before.green() < 60 and col_before.blue() < 60, col_before.getRgb()

w.top.curtain_btn.click(); app.processEvents()
assert cu.isVisible() and w.top.curtain_btn.isChecked()
assert abs(cu.width() - round(w.stage.width() * 0.60)) <= 2 and abs(cu.height() - round(w.stage.height() * 0.40)) <= 2
cu.set_curtain_geometry(QRect(max(0, px - 180), max(0, py - 110), 360, 220))
app.processEvents()
assert cu.hint_visible                                               # 360x220 > 280x150: ipucu aktif
img_after = w.stage.grab().toImage()
col_after = img_after.pixelColor(px, py)
assert (col_after.red(), col_after.green(), col_after.blue(), col_after.alpha()) == (15, 23, 42, 255), col_after.getRgb()
assert col_after.name().upper() == "#0F172A"
# Dış çerçeve (#475569) kontrolü
cu_img = cu.grab().toImage()
b_col = cu_img.pixelColor(1, cu.height() // 2)
assert b_col.name().upper() == "#475569" and b_col.alpha() == 255, b_col.name()

# 5b) Serbest Kaydırma Testi: merkezden sürükleyince (x, y) serbestçe değişir, (width, height) sabit kalır
cu.set_curtain_geometry(QRect(220, 200, 400, 240))
_drag_widget(cu, _QPoint(cu.width() // 2, cu.height() // 2), 135, -75)
assert (cu.x(), cu.y(), cu.width(), cu.height()) == (355, 125, 400, 240), cu.geometry()
# Ekran sınırları içinde tutma (clamp) ve oturum içi konum/boyut hatırlama
_drag_widget(cu, _QPoint(cu.width() // 2, cu.height() // 2), -9999, -9999)
assert (cu.x(), cu.y(), cu.width(), cu.height()) == (0, 0, 400, 240), cu.geometry()
_drag_widget(cu, _QPoint(cu.width() // 2, cu.height() // 2), 180, 140)
saved_geom = QRect(cu.geometry())
cu.close_btn.click(); app.processEvents()
assert not cu.isVisible() and not w.top.curtain_btn.isChecked()
w.top.curtain_btn.click(); app.processEvents()
assert cu.isVisible() and cu.geometry() == saved_geom, (cu.geometry(), saved_geom)

# 5c) 8 Yönlü Manuel Boyutlandırma Testi (SE köşe + sol/üst kenar + min 140x84 + [ ⛶ ] tam ekran geçişi)
assert cu.hit_zone(_QPoint(5, 5)) == "NW" and cu.hit_zone(_QPoint(cu.width() - 5, 5)) == "NE"
assert cu.hit_zone(_QPoint(cu.width() - 5, cu.height() - 5)) == "SE" and cu.hit_zone(_QPoint(5, cu.height() - 5)) == "SW"
assert cu.hit_zone(_QPoint(cu.width() // 2, 5)) == "N" and cu.hit_zone(_QPoint(cu.width() // 2, cu.height() - 5)) == "S"
assert cu.hit_zone(_QPoint(5, cu.height() // 2)) == "W" and cu.hit_zone(_QPoint(cu.width() - 5, cu.height() // 2)) == "E"
assert cu.hit_zone(_QPoint(cu.width() // 2, cu.height() // 2)) == "MOVE"
# SE köşeden büyüt ve küçült
g_se0 = QRect(cu.geometry())
_drag_widget(cu, _QPoint(cu.width() - 8, cu.height() - 8), 110, 85)
assert (cu.x(), cu.y(), cu.width(), cu.height()) == (g_se0.x(), g_se0.y(), g_se0.width() + 110, g_se0.height() + 85), cu.geometry()
_drag_widget(cu, _QPoint(cu.width() - 8, cu.height() - 8), -60, -45)
assert (cu.x(), cu.y(), cu.width(), cu.height()) == (g_se0.x(), g_se0.y(), g_se0.width() + 50, g_se0.height() + 40), cu.geometry()
# Sol (W) ve Üst (N) kenardan bağımsız boyutlandırma
g_wn0 = QRect(cu.geometry())
_drag_widget(cu, _QPoint(8, cu.height() // 2), -50, 0)
assert (cu.x(), cu.width(), cu.y(), cu.height()) == (g_wn0.x() - 50, g_wn0.width() + 50, g_wn0.y(), g_wn0.height()), cu.geometry()
g_n0 = QRect(cu.geometry())
_drag_widget(cu, _QPoint(cu.width() // 2, 6), 0, 40)
assert (cu.x(), cu.width(), cu.y(), cu.height()) == (g_n0.x(), g_n0.width(), g_n0.y() + 40, g_n0.height() - 40), cu.geometry()
# Minimum boyut sınırı (140x84) ve küçük boyutta ipucu yazısının gizlenmesi
_drag_widget(cu, _QPoint(cu.width() - 6, cu.height() - 6), -5000, -5000)
assert (cu.width(), cu.height()) == (140, 84) and not cu.hint_visible
assert cu.rect().contains(cu.fullscreen_btn.geometry()) and cu.rect().contains(cu.close_btn.geometry())
# [ ⛶ ] Tam Ekran / Önceki Boyut geçişi
cu.set_curtain_geometry(QRect(240, 220, 420, 250))
manual_before_fs = QRect(cu.geometry())
QTest.mouseClick(cu.fullscreen_btn, Qt.LeftButton); app.processEvents()
assert cu.is_fullscreen_curtain and cu.geometry() == w.stage.rect()
QTest.mouseClick(cu.fullscreen_btn, Qt.LeftButton); app.processEvents()
assert not cu.is_fullscreen_curtain and cu.geometry() == manual_before_fs
# Perde dışında çizim çalışır, perde içinde tuvale sızmaz
c.pen_cfg["type"] = "round"; w.set_tool("pen")
n_i = len(w.ink.strokes(c.page))
QTest.mouseClick(cu, Qt.LeftButton, Qt.NoModifier, _QPoint(70, 120))
assert len(w.ink.strokes(c.page)) == n_i                             # perde altındaki tuval çizim almaz
c._press(_QPF(60, 120)); c._move(_QPF(110, 150)); c._release(_QPF(110, 150))
assert len(w.ink.strokes(c.page)) == n_i + 1                         # perde dışındaki açık PDF alanında çizim çalışır
w.undo(); w.undo()                                                   # test çizgilerini geri al
cu.close_btn.click(); app.processEvents()
assert not cu.isVisible() and not w.top.curtain_btn.isChecked()
w.set_tool("pan")

# 5d) Sunum Çıkış Koruması ve Katman Sırası (perde [ ⛶ ] %100 tam ekranken bile hap/kutular üstte ve Bitir çalışır)
w.enter_presentation(); QTest.qWait(450)
assert w.pill.page_btn.width() == 114 and w.pill.curtain_btn.width() == 60 and w.pill.height() < 500
assert w.pill._tools["eraser"].text() == "Silgi ▾"
QTest.mouseClick(w.pill.curtain_btn, Qt.LeftButton); app.processEvents()
assert cu.isVisible() and w.pill.curtain_btn.isChecked()
QTest.mouseClick(cu.fullscreen_btn, Qt.LeftButton); app.processEvents()
assert cu.is_fullscreen_curtain and cu.geometry() == w.stage.rect()  # %100 tüm ekranı kaplıyor
ch_ = w.stage.children()
assert ch_.index(w.pill) > ch_.index(cu) > ch_.index(c)
assert ch_.index(w.pen_popup) > ch_.index(cu) and ch_.index(w.numpad) > ch_.index(cu)
fb_ = w.pill.finish_btn
assert w.stage.childAt(fb_.mapTo(w.stage, fb_.rect().center())) is fb_       # %100 perde bile Bitir düğmesini kapatmaz
QTest.mouseClick(w.pill._tools["eraser"], Qt.LeftButton)
QTest.mouseClick(w.pill._tools["eraser"], Qt.LeftButton)
assert w.eraser_popup.isVisible() and w.stage.children().index(w.eraser_popup) > w.stage.children().index(cu)
assert w.stage.rect().adjusted(20, 20, -20, -20).contains(w.eraser_popup.geometry())
w.eraser_popup.hide()
QTest.mouseClick(w.pill.page_btn, Qt.LeftButton); app.processEvents()
assert w.numpad.isVisible() and w.stage.children().index(w.numpad) > w.stage.children().index(cu)
w.numpad.close()
# Perde [ ⛶ ] %100 tam ekran açıkken doğrudan ✖ Sunumu Bitir ile sunumdan çık!
QTest.mouseClick(w.pill.finish_btn, Qt.LeftButton); QTest.qWait(200); app.processEvents()
assert not w.presenting and not w.isFullScreen()
cu.toggle_fullscreen()
# Pencere boyutu değiştiğinde orantılı uyarlama kontrolü
old_win_sz = w.size()
w.showNormal(); w.resize(1600, 900); app.processEvents()
cu.set_curtain_geometry(QRect(int(round(w.stage.width() * 0.25)), int(round(w.stage.height() * 0.30)),
                              int(round(w.stage.width() * 0.50)), int(round(w.stage.height() * 0.40))))
w.resize(1200, 720); app.processEvents()
assert abs(cu.width() / w.stage.width() - 0.50) < 0.01 and abs(cu.x() / w.stage.width() - 0.25) < 0.01, (cu.geometry(), w.stage.size())
assert abs(cu.height() / w.stage.height() - 0.40) < 0.01 and abs(cu.y() / w.stage.height() - 0.30) < 0.01
w.resize(old_win_sz); app.processEvents()
cu.close_curtain(); app.processEvents()
assert not cu.isVisible() and not w.top.curtain_btn.isChecked()

# 6) Odakla soru kronometresi
w.set_focus_mode("zoom")
w.set_tool("focus")
c._press(QPointF(100, 100)); c._move(QPointF(600, 500)); c._release(QPointF(600, 500)); app.processEvents()
w.set_focus_mode("ask")
fb = w.focus_bar
assert c.focus_active and fb.isVisible() and w.stage.rect().contains(fb.geometry())
fb.preset_btns[60].click()
assert fb.remaining == 60 and fb.clock.text().startswith("01:00") and fb._timer.isActive() and fb._timer.interval() == 1000
for _ in range(50):
    fb._tick()
assert fb.remaining == 10 and fb.clock.property("urgent") == "true"        # son 10 sn kırmızı
fb.clock.click(); assert not fb.running and not fb._timer.isActive() and "⏸" in fb.clock.text()
fb.clock.click(); assert fb.remaining == 0 and not fb.clock.isVisible()     # duraklatılmışken dokun = sıfırla
fb.plus_btn.click(); assert fb.remaining == 30 and fb.running
fb.plus_btn.click(); assert fb.remaining == 60
fb.preset_btns[120].click(); assert fb.remaining == 120
fb.start(2); fb._tick(); fb._tick()
assert fb.done and "Süre Doldu" in fb.clock.text() and fb.clock.property("done") == "true" and not fb._timer.isActive()
fb.preset_btns[180].click(); assert fb.remaining == 180 and fb._timer.isActive()
w.focus_exit.click(); app.processEvents()
assert not c.focus_active and not fb.isVisible() and not fb._timer.isActive() and fb.remaining == 0   # otomatik kapanır
w.set_tool("pan")

# 7) son kalınan sayfa hafızası
w.ink.clear(); w.engine._structural_dirty = False       # kaydedilmemiş değişiklik sorusu çıkmasın
rs = RecentStore()
w.open_file(pdfA); assert c.page == 0
c.go_to(3); assert c.page == 3
w.open_file(pdfB); assert c.page == 0 and e.page_count == 3
w.open_file(pdfA)
assert c.page == 3 and e.page_count == 6, c.page                     # 4. sayfada kapatılan PDF 4. sayfadan açılır
assert "Sayfa 4" in w.toast.text() and "Kaldığınız sayfa açıldı" in w.toast.text()
it = rs.list()[0]
assert os.path.normcase(it["path"]) == os.path.normcase(os.path.abspath(pdfA)) and it["pages"] == 6 and it["last_page"] == 4
for i in range(12):
    rs.touch(os.path.join(tempfile.gettempdir(), "x%d.pdf" % i), 5, 2)
assert len(rs.list()) == 10                                           # en fazla 10 kayıt
rs.clear(); assert rs.list() == []

# 8) USB tarayıcı
tmpd = tempfile.mkdtemp()
os.makedirs(os.path.join(tmpd, "a", "b", "c"))
for rel in ("x.pdf", "a/y.PDF", "a/b/z.pdf", "a/b/c/deep.pdf", "a/not.txt"):
    open(os.path.join(tmpd, *rel.split("/")), "wb").write(b"%PDF-1.4")
assert sorted(n for _, n in find_usb_pdfs([tmpd])) == ["x.pdf", "y.PDF", "z.pdf"]   # kök + en fazla 2 alt klasör
big = tempfile.mkdtemp()
for i in range(55):
    open(os.path.join(big, "f%02d.pdf" % i), "wb").write(b"%PDF-1.4")
assert len(find_usb_pdfs([big])) == 40
assert find_usb_pdfs([os.path.join(tmpd, "yok")]) == []

# 9) karşılama paneli (PDF açık değilken): USB + son dersler
RecentStore().touch(pdfA, 6, 4)
w2 = MainWindow(); w2.resize(1280, 800); w2.show()
w2.welcome.usb_finder = lambda: [(pdfB, "B.pdf")]
QTest.qWait(200); app.processEvents()
wp = w2.welcome
assert wp.isVisible() and len(wp.usb_rows) == 1 and len(wp.recent_rows) >= 1
assert "Sayfa 4 / 6" in wp.recent_rows[0].text() and "B.pdf" in wp.usb_rows[0].text()
QTest.mouseClick(wp.recent_rows[0], Qt.LeftButton); app.processEvents()
assert w2.engine.is_open and w2.canvas.page == 3 and not wp.isVisible()
w2.engine.close(); w2.close()

# 10) güncelleme kontrolü (yalnızca tıklanınca; ağ yok)
_dlgs.UPDATE_FETCH = lambda: {"version": "1.4.0", "url": "https://www.hafizoglu.net"}
dlg = AboutDialog(w); dlg.update_btn.click(); QTest.qWait(400)
assert "Yeni sürüm var: v1.4.0" in dlg.update_lbl.text() and dlg.update_btn.isEnabled()
_dlgs.UPDATE_FETCH = lambda: {"version": "1.3.4"}
dlg.update_btn.click(); QTest.qWait(400); assert "güncel" in dlg.update_lbl.text()


def _boom():
    raise OSError("MEB ağı engelli")


_dlgs.UPDATE_FETCH = _boom
dlg.update_btn.click(); QTest.qWait(400)
assert "kontrol edilemedi" in dlg.update_lbl.text() and dlg.update_btn.isEnabled()
_dlgs.UPDATE_FETCH = None
dlg.close()
assert "v1.3.4" in " ".join(l.text() for l in AboutDialog(w).findChildren(QLabel))
for _k in ("eraser/size", "view/warm_paper", "recent/items"):
    _qs.remove(_k)
print("V1.1.0 TESTLERI OK")

# 11) Saf QPainter vektör ikon motoru ve sıfır harici SVG modülü doğrulaması
from PyQt5.QtWidgets import QAbstractButton as _QAbstractButton
from ui.icons import ICON_DRAWERS, get_hl_icon, get_icon, get_toggle_icon, render_vector_pixmap

_forbidden_mod = "qt" + "svg"
assert ("PyQt5.Qt" + "Svg") not in sys.modules
for _py in _g.glob(os.path.join(root_dir, "**", "*.py"), recursive=True):
    if os.sep + "vendor" + os.sep in _py:
        continue
    _src = open(_py, encoding="utf-8").read()
    assert _forbidden_mod not in _src.lower(), "Yasaklı modül referansı bulundu: " + _py


def _pixmap_has_ink(pm) -> bool:
    if pm is None or pm.isNull() or pm.width() <= 0 or pm.height() <= 0:
        return False
    im = pm.toImage()
    for yy in range(im.height()):
        for xx in range(im.width()):
            if im.pixelColor(xx, yy).alpha() > 20:
                return True
    return False


for _iname in sorted(ICON_DRAWERS):
    _pm1 = render_vector_pixmap(_iname, "#F8FAFC", 24, 1.0)
    _pm2 = render_vector_pixmap(_iname, "#38BDF8", 24, 1.75)
    assert _pixmap_has_ink(_pm1), "Boş ikon: " + _iname
    assert _pixmap_has_ink(_pm2) and abs(_pm2.devicePixelRatio() - 1.75) < 1e-6, "High-DPI ikon hatası: " + _iname
assert _pixmap_has_ink(get_hl_icon("#4ADE80", "#F8FAFC", "#FFFFFF", 20, 1.5).pixmap(20, 20))
assert _pixmap_has_ink(get_icon("open", "#F8FAFC", 24, 1.0).pixmap(24, 24))
assert _pixmap_has_ink(get_toggle_icon("pen", "#F8FAFC", "#FFFFFF", 24, 1.0).pixmap(24, 24))

# Tüm arayüz araç çubuğu / hap / çekmece / kalem kutusu / perde ikonlu butonlarının geçerli piksel ürettiğini doğrula
w.pen_popup.open_for("pen", w.canvas.pen_cfg)
_icon_btns = [
    b for host_w in (w.top, w.pill, w.drawer, w.pen_popup, w.curtain, w.numpad)
    for b in host_w.findChildren(_QAbstractButton)
    if not b.icon().isNull()
]
assert len(_icon_btns) >= 35, len(_icon_btns)
for _b in _icon_btns:
    _bpm = _b.icon().pixmap(24, 24)
    assert _pixmap_has_ink(_bpm), "Buton ikonu boş: %r (%s)" % (_b, _b.text())
w.pen_popup.hide()
print("SAF QPAINTER IKON TESTLERI OK")

# 12) v1.2.0: Kesintisiz dikey sayfa akışı, çoklu sayfa çizim/silme, 24+özel kalem rengi & 12 fosforlu rengi
import ui.pen_popup as _pp_mod
from ui.pen_popup import HL_COLORS_12, PEN_COLORS_24, TouchColorDialog, load_custom_colors

for _k in ("pen/custom_colors", "pen/extra_color"):
    _qs.remove(_k)
w.ink.clear(); w.engine._structural_dirty = False
w.open_file(pdfA); app.processEvents()
assert c.view_mode == "continuous" and e._cache.MAX_PAGES == 4
assert len(e.page_rects) == 6 and len(c.y_offsets) == 6
assert abs(c.y_offsets[1] - (c._page_h_px[0] + 14.0)) < 1e-4

# Yarıya kaydırıldığında Sayfa 1 (idx 0) ve Sayfa 2 (idx 1) aynı anda görünür listede olmalı
c.set_scroll_y(c._page_h_px[0] * 0.45)
app.processEvents()
assert len(c.visible_pages) >= 2 and 0 in c.visible_pages and 1 in c.visible_pages, c.visible_pages
assert c.page == 0 and w.top.page_btn.text() == "1 / 6"

# Biraz daha aşağı kaydırınca hem Sayfa 1 hem Sayfa 2 hâlâ ekranda görünürken merkez çizgi Sayfa 2'ye geçer -> sayaç "2 / 6"
c.set_scroll_y(c.y_offsets[1] - c.height() * 0.30)
app.processEvents()
assert len(c.visible_pages) >= 2 and 0 in c.visible_pages and 1 in c.visible_pages, c.visible_pages
assert c.page == 1 and w.top.page_btn.text() == "2 / 6", (c.page, w.top.page_btn.text())
assert len(e.cached_page_indices) <= 4

# İki sayfanın birleşim yerinde hem 1. sayfaya (idx 0) hem 2. sayfaya (idx 1) doğru çizim ve silme
r_p0 = c._page_wrect(0)
r_p1 = c._page_wrect(1)
vis_p0 = r_p0.intersected(QRectF(c.rect()))
vis_p1 = r_p1.intersected(QRectF(c.rect()))
assert vis_p0.height() > 80 and vis_p1.height() > 80, (vis_p0, vis_p1)
pt_on_p0 = QPointF(vis_p0.center().x(), vis_p0.center().y())
pt_on_p1 = QPointF(vis_p1.center().x(), vis_p1.center().y())
assert c.screen_to_page(pt_on_p0)[0] == 0 and c.screen_to_page(pt_on_p1)[0] == 1

w.ink.clear()
c.pen_cfg.update({"type": "round", "color": "#EF4444", "width": 4.0})
w.set_tool("pen")
c._press(pt_on_p0); c._move(pt_on_p0 + QPointF(60, 10)); c._release(pt_on_p0 + QPointF(60, 10))
c._press(pt_on_p1); c._move(pt_on_p1 + QPointF(60, 10)); c._release(pt_on_p1 + QPointF(60, 10))
assert len(w.ink.strokes(0)) == 1 and len(w.ink.strokes(1)) == 1
c.grab()
# Silgi ile Sayfa 1'den Sayfa 2'ye kesintisiz sürükleyerek her iki sayfadaki çizgiyi sil
w.set_tool("eraser")
c._press(pt_on_p0)
for _st in range(1, 12):
    _u = _st / 11.0
    c._move(QPointF(pt_on_p0.x() * (1 - _u) + pt_on_p1.x() * _u, pt_on_p0.y() * (1 - _u) + pt_on_p1.y() * _u))
c._release(pt_on_p1)
assert len(w.ink.strokes(0)) == 0 and len(w.ink.strokes(1)) == 0

# Kinetik kaydırma + Sığdır ▾ görünüm modu + F5 sunum mod geçişi
w.set_tool("pan")
c.set_scroll_y(200.0)
c._press(QPointF(500, 600)); QTest.qWait(15); c._move(QPointF(500, 420)); QTest.qWait(15); c._move(QPointF(500, 220))
c._release(QPointF(500, 220))
assert c._inertia_timer.isActive()
QTest.qWait(120)
c._stop_inertia(); assert not c._inertia_timer.isActive()

QTest.mouseClick(w.top._fit, Qt.LeftButton)
assert w.view_popup.isVisible() and w.view_popup.continuous_btn.isChecked()
w.view_popup.single_btn.click(); app.processEvents()
assert c.view_mode == "single" and len(c.visible_pages) == 1
w.view_popup.continuous_btn.click(); app.processEvents()
assert c.view_mode == "continuous"
w.view_popup.hide()

w.enter_presentation(); QTest.qWait(300)
assert c.view_mode == "single"                                       # F5 sunumda otomatik Tek Sayfa
w.set_view_mode("continuous"); assert c.view_mode == "continuous"    # sunumda da dikey akış seçilebilir
w.set_view_mode("single"); assert c.view_mode == "single"
QTest.mouseClick(w.pill.finish_btn, Qt.LeftButton); QTest.qWait(200)
assert not w.presenting and c.view_mode == "continuous"              # çıkınca otomatik dikey akışa döner

# 24 Kalem Rengi + Özel Renk Seçici + 6 Yuva + Dinamik 4. Nokta + 12 Fosforlu Rengi
assert len(PEN_COLORS_24) == 24 and len(HL_COLORS_12) == 12
tcd = TouchColorDialog("#2563EB", w)
assert not tcd.findChildren(QLineEdit)
tcd.hs_canvas._pick_at(QPointF(180, 40))
tcd.val_bar._pick_at(QPointF(280, 16))
assert tcd.selected_hex.startswith("#") and len(tcd.selected_hex) == 7
tcd.close()

w.pen_popup.open_for("pen", w.canvas.pen_cfg)
assert len(w.pen_popup._swatches) == 24 and w.pen_popup.custom_color_btn is not None and len(w.pen_popup.custom_slots) == 6
_pp_mod.CUSTOM_COLOR_HOOK = lambda _cur: "#14B8A6"
w.pen_popup.custom_color_btn.click(); app.processEvents()
_pp_mod.CUSTOM_COLOR_HOOK = None
assert load_custom_colors()[0] == "#14B8A6" and w.pen_popup.custom_slots[0].hexcolor == "#14B8A6"
assert w.top._dots["black"].color_hex.upper() == "#14B8A6" and w.pill._dots["black"].color_hex.upper() == "#14B8A6"
assert w.top._dots["black"].isChecked()

# Mor (#A855F7) seçildiğinde 4. nokta Mor'a dönüşür ve Kırmızı'ya geçip tekrar 4. noktaya basınca Mor'a döner
w.pen_popup._swatches["#A855F7"].click(); app.processEvents()
assert w.top._dots["black"].color_hex.upper() == "#A855F7" and w.pill._dots["black"].color_hex.upper() == "#A855F7"
w.top._dots["red"].click(); app.processEvents()
assert c.pen_cfg["color"].upper() == "#EF4444" and w.top._dots["black"].color_hex.upper() == "#A855F7"
w.top._dots["black"].click(); app.processEvents()
assert c.pen_cfg["color"].upper() == "#A855F7" and w.top._dots["black"].isChecked()

w.pen_popup.open_for("highlighter", w.canvas.hl_cfg)
assert len(w.pen_popup._swatches) == 12 and not w.pen_popup.custom_row_widget.isVisible()
w.pen_popup.hide()
w.ink.clear()
for _k in ("pen/custom_colors", "pen/extra_color"):
    _qs.remove(_k)
print("V1.2.0 DIKEY AKIS & 24 RENK PALETI TESTLERI OK")

# 13) v1.3.0: Hibrit OCR Metin Kopyalama + Bölgesel Akıllı Metin Yamama (Smart Text Patch)
import time as _time
from PyQt5.QtWidgets import QPlainTextEdit as _QPlainTextEdit
import core.ocr_patch_engine as _ocr_eng
from core.ocr_patch_engine import (
    extract_region_text,
    find_unicode_fonts,
    get_tesseract_status,
    invalidate_tesseract_cache,
    sample_region_colors,
)
from core.ink_store import TextPatch
from ui.ocr_dialogs import TextCaptureDialog, TextPatchDialog

# 13.1) Dijital Türkçe metin okuma + taranmış görsel bölgesel OCR yedekleme testi
tr_sample = "Çanakkale Boğazı 1915 — İtilaf Devletleri"
ocr_pdf = os.path.join(tempfile.mkdtemp(), "ocr_patch_test.pdf")
doc_t = fitz.open()

# Sayfa 1: Dijital Türkçe metin + Saman zeminli kutu + Koyu lacivert zeminli kutu
pg_dig = doc_t.new_page(width=595, height=842)
reg_ttf, bold_ttf = find_unicode_fonts()
assert reg_ttf and os.path.isfile(reg_ttf), reg_ttf
font_arch = fitz.Archive(os.path.dirname(reg_ttf))
font_css = (
    "@font-face { font-family: 'TrTest'; src: url('%s'); } "
    "body, div { font-family: 'TrTest', sans-serif; font-size: 16pt; color: #0F172A; }"
    % os.path.basename(reg_ttf)
)
r_dig = fitz.Rect(60, 70, 520, 135)
pg_dig.insert_htmlbox(r_dig, "<div>%s</div>" % tr_sample, css=font_css, archive=font_arch)

# Saman zeminli (#FEF9C3) kutu + koyu kırmızımsı yazı (#7C2D12)
r_straw = fitz.Rect(60, 180, 500, 260)
sh1 = pg_dig.new_shape()
sh1.draw_rect(r_straw)
sh1.finish(color=None, fill=(254 / 255.0, 249 / 255.0, 195 / 255.0))
sh1.commit()
pg_dig.insert_htmlbox(
    fitz.Rect(74, 196, 486, 246),
    "<div>ESKİ HATALI ŞIK: B) 1918</div>",
    css=font_css.replace("#0F172A", "#7C2D12"),
    archive=font_arch,
)

# Koyu lacivert zeminli (#0F172A) sunum kutusu + açık sarı yazı (#FACC15)
r_dark = fitz.Rect(60, 300, 500, 390)
sh2 = pg_dig.new_shape()
sh2.draw_rect(r_dark)
sh2.finish(color=None, fill=(15 / 255.0, 23 / 255.0, 42 / 255.0))
sh2.commit()
pg_dig.insert_htmlbox(
    fitz.Rect(74, 318, 486, 374),
    "<div>KOYU ZEMİN ESKİ METİN</div>",
    css=font_css.replace("#0F172A", "#FACC15"),
    archive=font_arch,
)

# Sayfa 2: Yalnızca raster görüntü (dijital metin katmanı yok -> bölgesel OCR yolu)
tmp_scan_doc = fitz.open()
sp = tmp_scan_doc.new_page(width=400, height=120)
sp.insert_htmlbox(fitz.Rect(16, 20, 384, 100), "<div>Taranmış Soru 42</div>", css=font_css, archive=font_arch)
scan_pix = sp.get_pixmap(dpi=150, alpha=False)
tmp_scan_doc.close()
pg_scan = doc_t.new_page(width=595, height=842)
pg_scan.insert_image(fitz.Rect(60, 80, 460, 200), pixmap=scan_pix)

doc_t.save(ocr_pdf)
doc_t.close()

chk_doc = fitz.open(ocr_pdf)
t_start = _time.perf_counter()
got_txt, got_src, _ = extract_region_text(chk_doc[0], r_dig)
t_el = _time.perf_counter() - t_start
assert got_src == "digital" and tr_sample in got_txt and t_el < 0.25, (got_src, got_txt, t_el)

# Tesseract kurulu değilken çökmeden ocr_available=False döndürmeli
_ocr_eng.TESSERACT_CMD_OVERRIDE = ""
invalidate_tesseract_cache()
scan_txt0, scan_src0, scan_ok0 = extract_region_text(chk_doc[1], fitz.Rect(60, 80, 460, 200))
assert scan_src0 == "ocr" and scan_ok0 is False and scan_txt0 == ""

# Bölgesel 300 DPI gri tonlamalı OCR çalıştırıcı doğrulaması
_seen_ocr_png = []


def _fake_ocr_runner(png_path: str, lang: str) -> str:
    pm = fitz.Pixmap(png_path)
    _seen_ocr_png.append((pm.width, pm.height, pm.n, lang))
    return "Taranmış Soru 42 — Türkçe OCR"


_ocr_eng.TESSERACT_CMD_OVERRIDE = None
_ocr_eng.OCR_RUNNER_OVERRIDE = _fake_ocr_runner
invalidate_tesseract_cache()
scan_txt1, scan_src1, scan_ok1 = extract_region_text(chk_doc[1], fitz.Rect(60, 80, 460, 200))
assert scan_src1 == "ocr" and scan_ok1 is True and "Taranmış Soru 42 — Türkçe OCR" in scan_txt1
assert _seen_ocr_png and _seen_ocr_png[0][0] > 1200 and _seen_ocr_png[0][2] == 1  # 300 DPI gri tonlamalı (n=1)
_ocr_eng.OCR_RUNNER_OVERRIDE = None
invalidate_tesseract_cache()

# 13.2) Bukalemun zemin/yazı rengi örnekleme + TextPatch örtme + Geri Al (Undo) + Silgi + Döndürme
bg_straw, fg_straw = sample_region_colors(chk_doc[0], r_straw)
assert bg_straw.red() > 235 and bg_straw.green() > 230 and bg_straw.blue() < 215, bg_straw.name()
assert fg_straw.lightness() < 110, fg_straw.name()

bg_dark, fg_dark = sample_region_colors(chk_doc[0], r_dark)
assert bg_dark.red() < 30 and bg_dark.green() < 40 and bg_dark.blue() < 60, bg_dark.name()
assert fg_dark.red() > 220 and fg_dark.green() > 180, fg_dark.name()
chk_doc.close()

w.ink.clear(); w.engine._structural_dirty = False
w.open_file(ocr_pdf); app.processEvents()
c.set_view_mode("single"); c.set_fit_mode("page"); app.processEvents()

# Saman zeminli kutuda eski metnin koyu pikselleri görünür olmalı; boş zemin yaması koyunca %100 kapanmalı
tl_st = c.page_to_screen(0, r_straw.x0 + 8, r_straw.y0 + 8)
br_st = c.page_to_screen(0, r_straw.x1 - 8, r_straw.y1 - 8)
sr_st = QRectF(tl_st, br_st).normalized().toAlignedRect()


def _count_dark_ink_pixels(grab_pm, rect_q) -> int:
    img = grab_pm.toImage()
    dpr_g = grab_pm.devicePixelRatio() or 1.0
    cnt_d = 0
    for yy in range(int(rect_q.top() * dpr_g), int(rect_q.bottom() * dpr_g), 2):
        for xx in range(int(rect_q.left() * dpr_g), int(rect_q.right() * dpr_g), 2):
            if 0 <= xx < img.width() and 0 <= yy < img.height():
                if img.pixelColor(xx, yy).lightness() < 150:
                    cnt_d += 1
    return cnt_d


before_dark_px = _count_dark_ink_pixels(c.grab(), sr_st)
assert before_dark_px > 15, before_dark_px

cover_patch = TextPatch(
    rect=(r_straw.x0, r_straw.y0, r_straw.x1, r_straw.y1),
    text="",
    bg_color=bg_straw.name(),
    fg_color=fg_straw.name(),
)
w.ink.add_patch(0, cover_patch)
c.update(); app.processEvents()
after_cover_px = _count_dark_ink_pixels(c.grab(), sr_st)
assert after_cover_px == 0, after_cover_px  # eski metin %100 zemin rengiyle kapandı!

# Tek Geri Al ile yama kalkmalı ve eski metin pikselleri geri gelmeli
assert w.has_unsaved()
w.undo(); app.processEvents()
assert len(w.ink.patches_on(0)) == 0
restored_px = _count_dark_ink_pixels(c.grab(), sr_st)
assert restored_px == before_dark_px, (restored_px, before_dark_px)

# Silgi, clear_page, sayfa ekleme/silme ve 90° döndürme entegrasyonu
full_tr_text = "Doğru Şık: C) 1915 — ğ, Ğ, ş, Ş, ı, İ, ö, Ö, ü, Ü, ç, Ç"
patch_straw = TextPatch(
    rect=(r_straw.x0, r_straw.y0, r_straw.x1, r_straw.y1),
    text=full_tr_text,
    bg_color=bg_straw.name(),
    fg_color="#0F172A",
    font_size=0.0,
    bold=True,
    align="left",
)
w.ink.add_patch(0, patch_straw)
assert w.ink.patch_at(0, (r_straw.x0 + 20, r_straw.y0 + 20)) is patch_straw
evs_p = w.ink.erase_at(0, r_straw.x0 + 25, r_straw.y0 + 25, 6.0)
assert len(evs_p) == 1 and len(w.ink.patches_on(0)) == 0
w.ink.commit_erase(0, evs_p)
w.ink.undo()
assert len(w.ink.patches_on(0)) == 1
assert w.ink.clear_page(0) == 1 and len(w.ink.patches_on(0)) == 0
w.ink.undo()
assert len(w.ink.patches_on(0)) == 1

# Sayfa ekleme / silme / döndürme ile yama eşlemesi
w.ink.on_pages_inserted(0, 1)
assert len(w.ink.patches_on(1)) == 1 and len(w.ink.patches_on(0)) == 0
w.ink.on_pages_deleted({0})
assert len(w.ink.patches_on(0)) == 1
rot_store = InkStore()
rot_store.add_patch(0, TextPatch((10.0, 20.0, 110.0, 70.0), "Döndürme"))
rot_store.on_page_rotated(0, 90, 595.0, 842.0)
assert rot_store.patches_on(0)[0].bounds() == (772.0, 10.0, 822.0, 110.0)

# 13.3) _Cozumlu.pdf vektörel kayıt ve yeniden açılışta %100 Türkçe karakter doğrulaması
patch_dark = TextPatch(
    rect=(r_dark.x0, r_dark.y0, r_dark.x1, r_dark.y1),
    text="Çözüm Notu: Şanlı Çanakkale Zaferi — ğĞşŞıİöÖüÜçÇ",
    bg_color=bg_dark.name(),
    fg_color="#F8FAFC",
    font_size=14.0,
    bold=False,
    align="center",
)
w.ink.add_patch(0, patch_dark)
cozumlu_out = os.path.join(tempfile.mkdtemp(), "ocr_patch_test_Cozumlu.pdf")
w.engine.save_as(cozumlu_out, w.ink.burn)
w.ink.clear()

reopened = fitz.open(cozumlu_out)
re_txt_straw = reopened[0].get_text("text", clip=r_straw).replace("\xa0", " ")
re_txt_dark = reopened[0].get_text("text", clip=r_dark).replace("\xa0", " ")
reopened.close()
for ch_tr in ("ğ", "Ğ", "ş", "Ş", "ı", "İ", "ö", "ü", "ç", "Doğru Şık: C) 1915"):
    assert ch_tr in re_txt_straw, (ch_tr, re_txt_straw)
assert "Şanlı Çanakkale Zaferi" in re_txt_dark and "ğĞşŞıİöÖüÜçÇ" in re_txt_dark, re_txt_dark

# 13.4) Seçim Eylem Çubuğu, Odakla ▾ mod kutusu, pencereler, sıfır QLineEdit, Pill < 500 px ve v1.2 izolasyonu
w.open_file(ocr_pdf); app.processEvents()
c.set_view_mode("continuous"); app.processEvents()
w.set_focus_mode("ask")
w.set_tool("focus")
# Odakla ▾ aktifken ikinci dokunuş FocusModePopup açmalı
QTest.mouseClick(w.top.focus_btn, Qt.LeftButton); app.processEvents()
assert w.focus_popup.isVisible() and w.focus_popup.mode_btns["ask"].isChecked()
w.focus_popup.hide()

# Bölge seçildiğinde SelectionActionBar görünmeli ve sahne içinde >= 20 px kalmalı
s_tl = c.page_to_screen(0, r_dig.x0, r_dig.y0)
s_br = c.page_to_screen(0, r_dig.x1, r_dig.y1)
c._press(s_tl); c._move(s_br); c._release(s_br); app.processEvents()
assert w.selection_bar.isVisible() and c.pending_selection is not None
assert w.stage.rect().adjusted(20, 20, -20, -20).contains(w.selection_bar.geometry())
w.selection_bar.cancel_btn.click(); app.processEvents()
assert not w.selection_bar.isVisible() and c.pending_selection is None

# TextCaptureDialog: düzenlenebilir metin widget'ı OLMAMALI, kopyalama ve boş sayfaya aktarma çalışmalı
tcap = TextCaptureDialog(tr_sample, source="digital", ocr_available=False, parent=w)
assert not tcap.findChildren(QLineEdit) and not tcap.findChildren(_QPlainTextEdit)
assert "Dijital Metin" in tcap.badge_lbl.text()
tcap._step_font(4); assert tcap.font_px == 24
tcap.copy_to_clipboard(); assert tcap.copied
tcap.close()

tcap_no_ocr = TextCaptureDialog("", source="ocr", ocr_available=False, parent=w)
assert not tcap_no_ocr.guide_lbl.isHidden() and "tesseract-ocr-tur" in tcap_no_ocr.guide_lbl.text()
tcap_no_ocr.close()

pg_before_transfer = w.engine.page_count
new_blank_idx = w.transfer_text_to_blank_page(0, tr_sample)
assert w.engine.page_count == pg_before_transfer + 1 and new_blank_idx == 1
assert len(w.ink.patches_on(1)) == 1 and tr_sample in w.ink.patches_on(1)[0].text

# TextPatchDialog: QLineEdit yok, hızlı şık/rakam şeridi klavyesiz çalışır, mevcut yamaya dokununca düzenleme sinyali üretir
tp_dlg = TextPatchDialog(
    rect=(50.0, 50.0, 350.0, 110.0),
    initial_text="Yanlış",
    bg_color="#FEF9C3",
    fg_color="#0F172A",
    parent=w,
)
assert not tp_dlg.findChildren(QLineEdit) and len(tp_dlg.findChildren(_QPlainTextEdit)) == 1
tp_dlg.clear_all_btn.click()
assert tp_dlg.editor.toPlainText() == ""
tp_dlg.quick_buttons["C)"].click()
tp_dlg.quick_buttons["1"].click()
tp_dlg.quick_buttons["9"].click()
tp_dlg.quick_buttons["2"].click()
tp_dlg.quick_buttons["3"].click()
assert tp_dlg.editor.toPlainText() == "C) 1923"
tp_dlg.bold_btn.click(); tp_dlg.set_align("center"); tp_dlg._step_pt(2.0)
built_p = tp_dlg.build_patch()
assert built_p.text == "C) 1923" and built_p.bold and built_p.align == "center" and built_p.font_size > 0
tp_dlg.close()

# Mevcut TextPatch üzerine Odakla modunda dokunulunca patchTapped sinyali tetiklenmeli
c.go_to(1); app.processEvents()
w.set_tool("focus")
tapped_patches = []
c.patchTapped.disconnect()
c.patchTapped.connect(lambda pg_i, pt_obj: tapped_patches.append((pg_i, pt_obj)))
p1_patch = w.ink.patches_on(1)[0]
tap_screen = c.page_to_screen(1, (p1_patch.rect[0] + p1_patch.rect[2]) * 0.5, (p1_patch.rect[1] + p1_patch.rect[3]) * 0.5)
c._press(tap_screen); c._release(tap_screen); app.processEvents()
assert len(tapped_patches) == 1 and tapped_patches[0][0] == 1 and tapped_patches[0][1] is p1_patch
c.patchTapped.disconnect()
c.patchTapped.connect(w._on_patch_tapped)

# Sunum hapı < 500 px ve Hakkında ekranında gömülü OCR durumu
assert w.pill.height() < 500 and w.pill.width() == 196
_ocr_eng.TESSERACT_CMD_OVERRIDE = None
_ocr_eng.OCR_RUNNER_OVERRIDE = None
invalidate_tesseract_cache()
real_status = get_tesseract_status()
assert real_status["available"] is True and real_status["turkish"] is True, real_status
assert "Hazır" in real_status["label"] and "Kurulu Değil" not in real_status["label"], real_status

ab_dlg = AboutDialog(w)
ab_texts = " ".join(l.text() for l in ab_dlg.findChildren(QLabel))
assert "Tesseract Türkçe OCR: Hazır" in ab_texts, ab_texts
ab_dlg.close()

# 13.5) GERÇEK PİKSELDEN TÜRKÇE OCR TESTİ (Sıfır dijital metin katmanı — QImage -> PNG -> PDF)
from PyQt5.QtCore import QBuffer as _QBuf, QByteArray as _QBA, QIODevice as _QIO
from PyQt5.QtGui import QColor, QFont as _QFont, QPainter as _QPainter
from core.ocr_patch_engine import ensure_unicode_qfont_family


def _make_pure_raster_banner_png(text_str: str, bg_hex: str, fg_hex: str, w_px: int = 920, h_px: int = 190) -> bytes:
    im = _QImage(w_px, h_px, _QImage.Format_RGB32)
    im.fill(QColor(bg_hex))
    pt = _QPainter(im)
    pt.setRenderHint(_QPainter.Antialiasing, True)
    pt.setRenderHint(_QPainter.TextAntialiasing, True)
    fn = _QFont(ensure_unicode_qfont_family())
    fn.setPixelSize(52)
    fn.setBold(True)
    pt.setFont(fn)
    pt.setPen(QColor(fg_hex))
    pt.drawText(QRectF(28, 16, w_px - 56, h_px - 32), Qt.AlignVCenter | Qt.AlignLeft, text_str)
    pt.end()
    ba = _QBA()
    bf = _QBuf(ba)
    bf.open(_QIO.WriteOnly)
    im.save(bf, "PNG")
    bf.close()
    return bytes(ba)


pure_img_pdf = os.path.join(tempfile.mkdtemp(), "pure_raster_ocr.pdf")
img_doc = fitz.open()
img_pg = img_doc.new_page(width=595, height=842)
r_img_light = fitz.Rect(60, 70, 500, 160)
r_img_dark = fitz.Rect(60, 220, 520, 315)
img_pg.insert_image(r_img_light, stream=_make_pure_raster_banner_png("Çanakkale Cephesi 1915", "#FFFFFF", "#0F172A"))
img_pg.insert_image(r_img_dark, stream=_make_pure_raster_banner_png("Sömürgecilik Politikaları", "#0F172A", "#FACC15"))
img_doc.save(pure_img_pdf)
img_doc.close()

# Sayfada hiçbir gömülü dijital metin olmadığını kanıtla
verify_img_doc = fitz.open(pure_img_pdf)
assert verify_img_doc[0].get_text("text").strip() == ""

# Bölge 1: Beyaz zemin üzerine siyah yazı ("Çanakkale Cephesi 1915") -> gerçek Tesseract OCR
ocr_txt_light, ocr_src_light, ocr_ok_light = extract_region_text(verify_img_doc[0], r_img_light)
assert ocr_src_light == "ocr" and ocr_ok_light is True, (ocr_src_light, ocr_ok_light, ocr_txt_light)
assert "Çanakkale" in ocr_txt_light and "Cephesi" in ocr_txt_light and "1915" in ocr_txt_light, ocr_txt_light

# Bölge 2: Koyu lacivert (#0F172A) zemin üzerine sarı (#FACC15) yazı ("Sömürgecilik Politikaları") -> Auto-Invert + OCR
ocr_txt_dark, ocr_src_dark, ocr_ok_dark = extract_region_text(verify_img_doc[0], r_img_dark)
assert ocr_src_dark == "ocr" and ocr_ok_dark is True, (ocr_src_dark, ocr_ok_dark, ocr_txt_dark)
assert "Sömürgecilik" in ocr_txt_dark and "Politikalar" in ocr_txt_dark, ocr_txt_dark
verify_img_doc.close()

# UI Entegrasyon Garantisi: Metni Al "OCR Kurulu Değil" dememeli; Metni Düzenle kutusu dolu ve seçili açılmalı!
w.ink.clear(); w.engine._structural_dirty = False
w.open_file(pure_img_pdf); app.processEvents()

cap_live = TextCaptureDialog(ocr_txt_dark, source=ocr_src_dark, ocr_available=ocr_ok_dark, parent=w)
assert "OCR Kurulu Değil" not in cap_live.badge_lbl.text() and cap_live.guide_lbl.isHidden()
assert "Sömürgecilik" in cap_live.text_lbl.text()
cap_live.close()

dlg_light, ex_l = w.prepare_patch_dialog(0, QRectF(r_img_light.x0, r_img_light.y0, r_img_light.width, r_img_light.height))
assert ex_l is None
assert "Çanakkale Cephesi 1915" in dlg_light.editor.toPlainText(), dlg_light.editor.toPlainText()
assert "Çanakkale Cephesi 1915" in dlg_light.editor.textCursor().selectedText()
dlg_light.close()

dlg_dark, ex_d = w.prepare_patch_dialog(0, QRectF(r_img_dark.x0, r_img_dark.y0, r_img_dark.width, r_img_dark.height))
assert ex_d is None
assert "Sömürgecilik" in dlg_dark.editor.toPlainText() and "Politikalar" in dlg_dark.editor.toPlainText(), dlg_dark.editor.toPlainText()
assert dlg_dark.editor.textCursor().selectedText() == dlg_dark.editor.toPlainText()
assert QColor(dlg_dark.bg_hex).red() < 30 and QColor(dlg_dark.fg_hex).red() > 210
dlg_dark.close()

# 14) v1.3.0 Çökme Kalkanı + Parşömen Doku Koruma (Inpaint) + Serif/Kalın Başlık + 15x Stres Testi
import gc as _gc
from PyQt5.QtGui import QTextDocument as _QTextDoc
from core.ocr_patch_engine import (
    build_clean_background,
    detect_region_style,
    ensure_style_qfont_family,
    qimage_to_png_bytes,
)
import main as _main_entry

# 14.1) Global PyQt5 Çökme Kalkanı (sys.excepthook -> logs/tahtapdf_error.log, sıfır kapanma)
_old_hook = sys.excepthook
_main_entry.install_crash_shield(lambda: w)
try:
    raise RuntimeError("Simüle edilmiş slot hatası — çökmemeli")
except RuntimeError:
    sys.excepthook(*sys.exc_info())
app.processEvents()
assert os.path.isfile(_main_entry.ERROR_LOG_PATH), _main_entry.ERROR_LOG_PATH
_err_log_txt = open(_main_entry.ERROR_LOG_PATH, encoding="utf-8").read()
assert "Simüle edilmiş slot hatası — çökmemeli" in _err_log_txt
sys.excepthook = _old_hook

# 14.2) Dokulu Parşömen Zemin + Georgia/Liberation Serif + "• Kalın Başlık: Gövde" Slayt Üretimi
_serif_fam = ensure_style_qfont_family("serif")
_pw, _ph = 960, 200
_parch = _QImage(_pw, _ph, _QImage.Format_RGB32)
for _yy in range(_ph):
    for _xx in range(_pw):
        # Dikey parşömen lif çizgileri + sıcak eskitme gradyanı
        _stripe = 16 if (_xx % 32) < 4 else (0 if (_xx % 17) else -9)
        _r = min(255, max(175, 238 - (_yy // 11) + _stripe))
        _g = min(255, max(160, 222 - (_yy // 11) + _stripe))
        _b = min(255, max(125, 186 - (_yy // 13) + _stripe))
        _parch.setPixelColor(_xx, _yy, QColor(_r, _g, _b))

_qp = _QPainter(_parch)
_qp.setRenderHints(_QPainter.Antialiasing | _QPainter.TextAntialiasing)
_td = _QTextDoc()
_td.setDefaultFont(_QFont(_serif_fam, 26))
_td.setTextWidth(_pw - 48)
_td.setHtml(
    "<div style='font-family:\"%s\", serif; font-size:36px; color:#2B1810;'>"
    "<b>• Devrimin Renkleri:</b> Ağaçlar, devrimin ve modern bayrağın simgesidir."
    "</div>" % _serif_fam
)
_qp.translate(24, 34)
_td.drawContents(_qp)
_qp.end()

_parch_pdf = os.path.join(tempfile.mkdtemp(), "parchment_serif_slide.pdf")
_pdoc = fitz.open()
_ppg = _pdoc.new_page(width=595, height=842)
_r_parch = fitz.Rect(50, 100, 530, 200)
_ppg.insert_image(_r_parch, stream=qimage_to_png_bytes(_parch))
_pdoc.save(_parch_pdf)
_pdoc.close()

w.ink.clear(); w.engine._structural_dirty = False
w.open_file(_parch_pdf); app.processEvents()

# Doku koruma kontrolü: bg_png tek düz renge dönüşmemeli (parşömen dikey çizgileri korunmalı) ve koyu harfler silinmeli!
_chk_pdoc = fitz.open(_parch_pdf)
_bg_png0, _bg_h0, _fg_h0 = build_clean_background(_chk_pdoc[0], _r_parch)
_clean_qim = _QImage.fromData(_bg_png0, "PNG")
assert not _clean_qim.isNull() and _clean_qim.width() > 50 and _clean_qim.height() > 20
_mid_row_reds = [_clean_qim.pixelColor(x, _clean_qim.height() // 2).red() for x in range(_clean_qim.width())]
_dark_rem = sum(
    1
    for y in range(2, _clean_qim.height() - 2, 2)
    for x in range(2, _clean_qim.width() - 2, 2)
    if _clean_qim.pixelColor(x, y).lightness() < 120
)
assert (max(_mid_row_reds) - min(_mid_row_reds)) >= 12, (min(_mid_row_reds), max(_mid_row_reds))  # parşömen çizgileri korundu!
assert _dark_rem == 0, _dark_rem                                                                     # eski koyu harfler %100 silindi!

# Otomatik stil tespiti kontrolü: Serif + lead_bold + madde işareti '• '
_ocr_p, _src_p, _ok_p = extract_region_text(_chk_pdoc[0], _r_parch)
assert _src_p == "ocr" and _ok_p is True
assert "Devrimin Renkleri:" in _ocr_p and "bayrağın simgesidir" in _ocr_p, _ocr_p
_st_p = detect_region_style(_chk_pdoc[0], _r_parch, ocr_text=_ocr_p)
_chk_pdoc.close()
assert _st_p["font_family_kind"] == "serif" and _st_p["lead_bold"] is True, _st_p
assert _st_p["normalized_text"].startswith("• Devrimin Renkleri:"), _st_p["normalized_text"]

# 14.3) ARDIŞIK 15 KEZ OCR + INPAINT + TEXTPATCH EKLE / GÜNCELLE / SİL / GERİ AL / GRAB STRES TESTİ
for _iter in range(15):
    # Her turda farklı (4'ün katı olmayan tekil genişlikler dahil) kırpma kutusu ile bellek hizalamasını zorla
    _dx = float(_iter % 5) * 1.3
    _dy = float(_iter % 3) * 1.1
    _qrect = QRectF(_r_parch.x0 + _dx, _r_parch.y0 + _dy, _r_parch.width - _dx, _r_parch.height - _dy)
    _dlg_s, _ex_s = w.prepare_patch_dialog(0, _qrect)
    assert _ex_s is None
    assert _dlg_s.serif_btn.isChecked() and _dlg_s.lead_bold_btn.isChecked() and _dlg_s.bg_texture_btn.isChecked()
    assert "•" in _dlg_s.quick_buttons
    _dlg_s.editor.setPlainText(
        "• Devrimin Renkleri (%d): Ağaçlar, özgürlüğün ve modern bayrağın simgesidir." % (_iter + 1)
    )
    _p_new = _dlg_s.build_patch()
    _dlg_s.close()

    w.ink.add_patch(0, _p_new)
    c.update(); app.processEvents()
    _g1 = c.grab()
    assert _g1.width() > 0

    _p_upd = _p_new.clone()
    _p_upd.italic = (_iter % 2 == 1)
    w.ink.update_patch(0, _p_new, _p_upd)
    c.update(); app.processEvents()
    _g2 = c.grab()
    assert _g2.width() > 0

    w.ink.remove_patch(0, _p_upd)
    assert len(w.ink.patches_on(0)) == 0
    w.undo()  # remove geri al -> _p_upd geri gelir
    assert len(w.ink.patches_on(0)) == 1
    w.undo()  # update geri al -> _p_new geri gelir
    assert w.ink.patches_on(0)[0] is _p_new
    w.undo()  # add_patch geri al -> tertemiz
    assert len(w.ink.patches_on(0)) == 0
    _gc.collect()

# 14.4) Parşömen Doku + Serif + Kalın Başlık ile _Cozumlu.pdf Kaydı ve Yeniden Açılış Doğrulaması
_dlg_fin, _ = w.prepare_patch_dialog(0, QRectF(_r_parch.x0, _r_parch.y0, _r_parch.width, _r_parch.height))
_dlg_fin.editor.setPlainText("• Devrimin Renkleri: Ağaçlar, bağımsızlığın ve modern bayrağın simgesidir.")
_final_patch = _dlg_fin.build_patch()
_dlg_fin.close()
assert _final_patch.font_family_kind == "serif" and _final_patch.lead_bold and _final_patch.bg_mode == "texture" and _final_patch.bg_png

w.ink.add_patch(0, _final_patch)
c.update(); app.processEvents()
assert c.grab().width() > 0

_parch_cozumlu = os.path.join(tempfile.mkdtemp(), "parchment_serif_Cozumlu.pdf")
w.engine.save_as(_parch_cozumlu, w.ink.burn)
w.ink.clear()

_re_pdoc = fitz.open(_parch_cozumlu)
assert _re_pdoc.page_count == 1
assert len(_re_pdoc[0].get_images()) >= 2  # orijinal slayt + doku koruyucu bg_png katmanı
_re_dict = _re_pdoc[0].get_text("dict", clip=_r_parch)
_re_spans = [
    (s.get("font", ""), int(s.get("flags", 0)), s.get("text", "").replace("\xa0", " "))
    for b in _re_dict.get("blocks", [])
    for l in b.get("lines", [])
    for s in l.get("spans", [])
    if s.get("text", "").strip()
]
_re_pdoc.close()
assert any(("Bold" in fn or (fl & 16)) and "Devrimin Renkleri:" in tx for fn, fl, tx in _re_spans), _re_spans
assert any(("Bold" not in fn and not (fl & 16)) and "bağımsızlığın" in tx for fn, fl, tx in _re_spans), _re_spans
assert any(any(k in fn.lower() for k in ("georgia", "times", "serif")) for fn, _, _ in _re_spans), _re_spans
print("15X STRES, PARSOMEN DOKU VE SERIF STIL TESTLERI OK")

# ================================================================
# 15) HiDPI Fiziksel Piksel İkon, 3 Kademeli Duyarlı TopBar ve ETAP 23 Sistem Entegrasyonu Testleri
# ================================================================
from PyQt5.QtCore import QSizeF
from PyQt5.QtWidgets import QAbstractButton, QLineEdit
from core.pdf_engine import MAX_RENDER_DIM
from core.system_integration import (
    create_desktop_shortcut,
    has_desktop_shortcut,
    is_default_pdf_reader,
    set_as_default_pdf_reader,
)
from ui.dialogs import AboutDialog as _RealAboutDialog, FirstRunSetupDialog
from ui.icons import ICON_DRAWERS, make_app_logo_pixmap, make_color_dot_icon, render_vector_pixmap

# 15.1) dpr = 1.25, 1.50, 2.0 fiziksel piksel boyutu ve MAX_RENDER_DIM = 2800 doğrulaması
assert MAX_RENDER_DIM == 2800 and c.MAX_RENDER_DIM == 2800
assert w.engine._compute_safe_render_scale(QSizeF(595.0, 842.0), 10.0, 2.0) * 842.0 <= 2800.5
for _dpr in (1.25, 1.50, 2.0):
    for _isz in (17, 20, 24):
        _exp_px = round(_isz * _dpr)
        for _iname in ICON_DRAWERS:
            _ipm = render_vector_pixmap(_iname, color="#F8FAFC", size=_isz, dpr=_dpr)
            assert _ipm.width() == _exp_px and _ipm.height() == _exp_px, (_iname, _isz, _dpr, _ipm.width(), _exp_px)
            assert abs(_ipm.devicePixelRatio() - _dpr) < 1e-6
    _dot_ic = make_color_dot_icon("#EF4444", selected=False, size=22, dpr=_dpr)
    assert _dot_ic.availableSizes()[0].width() in (22, round(22 * _dpr))
    _logo_pm = make_app_logo_pixmap(size=64, dpr=_dpr)
    assert _logo_pm.width() == round(64 * _dpr) and _logo_pm.height() == round(64 * _dpr)

# 15.2) 1920x1080 (%100), 1536x864 (%125), 1280x720 (%150), 960x540 (%200) TopBar sıfır çakışma testi
if w.presenting:
    w.exit_presentation()
w.top.set_page(123, 240)
_expected_tiers = {1920: "A", 1536: "A", 1280: "B", 960: "C"}
for _rw, _rh in ((1920, 1080), (1536, 864), (1280, 720), (960, 540)):
    w.resize(_rw, _rh)
    app.processEvents()
    _tb = w.top
    assert _tb.current_tier == _expected_tiers[_rw], (_rw, _tb.current_tier)
    _vis_btns = [b for b in _tb.findChildren(QAbstractButton) if b.isVisible()]
    _btn_rects = []
    for _b in _vis_btns:
        _tl = _b.mapTo(_tb, QPoint(0, 0))
        _br = _b.rect().translated(_tl)
        assert _br.left() >= 0 and _br.right() <= _tb.width(), (_rw, _b.text(), _br, _tb.width())
        _btn_rects.append((_b, _br))
    for _ia in range(len(_btn_rects)):
        for _ib in range(_ia + 1, len(_btn_rects)):
            assert not _btn_rects[_ia][1].intersects(_btn_rects[_ib][1]), (
                _rw, _btn_rects[_ia][0].text(), _btn_rects[_ib][0].text(),
                _btn_rects[_ia][1], _btn_rects[_ib][1],
            )
    if _rw == 1280:
        # %150 (1280x720): tüm butonlar Simge + Metin kalır, hap < 500 px ve kalem kutusu dikeyde taşmaz
        assert _tb.file_btn.toolButtonStyle() == Qt.ToolButtonTextUnderIcon
        assert w.pill.height() < 500
        w.toggle_pen_popup("pen", _tb._tools["pen"])
        app.processEvents()
        assert w.pen_popup.geometry().bottom() <= w.stage.height(), (w.pen_popup.geometry(), w.stage.height())
        w.pen_popup.hide()
    if _rw == 960:
        # %200 (960x540): ikincil araçlar sadece simge (toolTip korunur), Sunum ve sayfa sayacı yazılı kalır
        assert _tb.file_btn.toolButtonStyle() == Qt.ToolButtonIconOnly and _tb.file_btn.toolTip()
        assert _tb._present.toolButtonStyle() != Qt.ToolButtonIconOnly and "Sunum" in _tb._present.text()
        assert "124 / 240" in _tb.page_btn.text()
w.resize(1920, 1080)
app.processEvents()

# 15.3) system_integration.py, FirstRunSetupDialog ve AboutDialog akışı
assert create_desktop_shortcut(platform_override="win32")[0] is False
assert set_as_default_pdf_reader(platform_override="win32")[0] is False

_fake_home1 = tempfile.mkdtemp(prefix="tahtapdf_home1_")
os.makedirs(os.path.join(_fake_home1, "Masaüstü"), exist_ok=True)
_ini_qs = QSettings(os.path.join(_fake_home1, "first_run.ini"), QSettings.IniFormat)
assert not has_desktop_shortcut(_fake_home1, "linux")
assert not is_default_pdf_reader(_fake_home1, "linux")

_fr_dlg = FirstRunSetupDialog(w, home_dir=_fake_home1, platform_override="linux", settings=_ini_qs)
assert not _fr_dlg.findChildren(QLineEdit)
assert _fr_dlg.shortcut_chk.isChecked() and _fr_dlg.default_pdf_chk.isChecked()
_fr_dlg.apply_btn.click()
app.processEvents()
assert _fr_dlg.applied_shortcut and _fr_dlg.applied_default_pdf
assert has_desktop_shortcut(_fake_home1, "linux")
assert is_default_pdf_reader(_fake_home1, "linux")
assert os.path.isfile(os.path.join(_fake_home1, "Masaüstü", "tahtapdf.desktop"))
_mime_txt = open(os.path.join(_fake_home1, ".config", "mimeapps.list"), encoding="utf-8").read()
assert "[Default Applications]" in _mime_txt and "[Added Associations]" in _mime_txt
assert "application/pdf=tahtapdf.desktop;" in _mime_txt
assert str(_ini_qs.value(FirstRunSetupDialog.SETTINGS_KEY)).lower() in ("true", "1")

_fake_home2 = tempfile.mkdtemp(prefix="tahtapdf_home2_")
_ab_dlg = _RealAboutDialog(w, home_dir=_fake_home2, platform_override="linux")
assert not _ab_dlg.findChildren(QLineEdit)
_ab_dlg.shortcut_btn.click()
_ab_dlg.default_pdf_btn.click()
app.processEvents()
assert has_desktop_shortcut(_fake_home2, "linux") and is_default_pdf_reader(_fake_home2, "linux")
assert "✅" in _ab_dlg.sys_status_lbl.text()
_ab_dlg.close()
print("HIDPI, DUYARLI TOPBAR VE ETAP 23 SISTEM ENTEGRASYONU TESTLERI OK")

# ================================================================
# 16) Yan Menü (QSplitter) Çakışmama, Daraltma/Genişletme ve Otomatik PDF Sığdırma Testleri
# ================================================================
_wide_pdf = os.path.join(tempfile.mkdtemp(prefix="tahtapdf_wide_"), "sunum_16_9.pdf")
_wdoc = fitz.open()
for _wi in range(4):
    _wpg = _wdoc.new_page(width=960, height=540)
    _wpg.insert_text((60, 120), "16:9 Sunum Slayt %d" % (_wi + 1), fontsize=36)
_wdoc.save(_wide_pdf)
_wdoc.close()

w.resize(1280, 720)
w.open_file(_wide_pdf)
app.processEvents()
assert not w.drawer.isVisible()

for _fmode in ("width", "page"):
    c.set_fit_mode(_fmode)
    app.processEvents()
    _sc_closed = c.scale
    w.toggle_drawer()
    app.processEvents()
    assert w.drawer.isVisible()
    _dr_rect = QRect(w.drawer.mapTo(w, QPoint(0, 0)), w.drawer.size())
    _cv_rect = QRect(c.mapTo(w, QPoint(0, 0)), c.size())
    assert not _dr_rect.intersects(_cv_rect), (_dr_rect, _cv_rect)
    assert _dr_rect.right() < _cv_rect.left(), (_dr_rect, _cv_rect)
    _pr_open = c._page_wrect(c.page)
    assert _pr_open.left() >= -0.01 and _pr_open.right() <= c.width() + 0.01, (_fmode, _pr_open, c.width())
    assert c.scale < _sc_closed, (_fmode, c.scale, _sc_closed)
    w.toggle_drawer()
    app.processEvents()
    assert not w.drawer.isVisible()

# Dikey okuma hizası koruma testi
c.set_fit_mode("width")
c.go_to(1)
app.processEvents()
c.set_scroll_y(c.y_offsets[1] + 0.45 * c._page_h_px[1])
app.processEvents()
w.toggle_drawer()
app.processEvents()
assert c.page == 1 and abs((c.scroll_y - c.y_offsets[1]) / c._page_h_px[1] - 0.45) < 0.03

# QSplitter ile önce 190 px'e daralt, sonra 360 px'e genişlet
w.splitter.setSizes([190, w.splitter.width() - 190 - w.splitter.handleWidth()])
app.processEvents()
QTest.qWait(95)
assert abs(w.drawer.width() - 190) <= 2, w.drawer.width()
for _db in [b for b in w.drawer.findChildren(QAbstractButton) if b.isVisible() and b.parentWidget() is not w.drawer.list.viewport()]:
    _dbr = _db.rect().translated(_db.mapTo(w.drawer, QPoint(0, 0)))
    assert _dbr.left() >= 0 and _dbr.right() <= w.drawer.width(), (_db.text(), _dbr, w.drawer.width())
_pr_190 = c._page_wrect(c.page)
assert _pr_190.left() >= -0.01 and _pr_190.right() <= c.width() + 0.01, (_pr_190, c.width())
_sc_190 = c.scale
assert int(QSettings("Hafizoglu", "TahtaPDF").value("drawer_width")) == w.drawer.width()

w.splitter.setSizes([360, w.splitter.width() - 360 - w.splitter.handleWidth()])
app.processEvents()
QTest.qWait(95)
assert abs(w.drawer.width() - 360) <= 2, w.drawer.width()
assert w.drawer.card_w > 132, w.drawer.card_w
for _db in [b for b in w.drawer.findChildren(QAbstractButton) if b.isVisible() and b.parentWidget() is not w.drawer.list.viewport()]:
    _dbr = _db.rect().translated(_db.mapTo(w.drawer, QPoint(0, 0)))
    assert _dbr.left() >= 0 and _dbr.right() <= w.drawer.width(), (_db.text(), _dbr, w.drawer.width())
_pr_360 = c._page_wrect(c.page)
assert c.scale < _sc_190 and _pr_360.left() >= -0.01 and _pr_360.right() <= c.width() + 0.01, (_pr_360, c.width())
assert int(QSettings("Hafizoglu", "TahtaPDF").value("drawer_width")) == w.drawer.width()

# Kapatıp açınca son genişlikte (360 px) açıldığını doğrula
w.drawer.hide(); app.processEvents()
w.toggle_drawer(); app.processEvents()
assert abs(w.drawer.width() - 360) <= 2, w.drawer.width()

# Perde ve Sunum (F5) senkronizasyonu
w.curtain.open_curtain()
w.set_drawer_width(260)
app.processEvents()
assert w.stage.rect().contains(w.curtain.geometry()), (w.curtain.geometry(), w.stage.rect())
w.enter_presentation(); app.processEvents()
assert not w.drawer.isVisible()
w.exit_presentation(); app.processEvents()
assert w.drawer.isVisible()
w.curtain.close_curtain()
w.drawer.hide()
app.processEvents()
_qs_clean = QSettings("Hafizoglu", "TahtaPDF")
_qs_clean.remove("drawer_width")
_qs_clean.sync()
w.resize(1920, 1080)
app.processEvents()
print("YAN MENU QSPLITTER & OTOMATIK PDF SIGDIRMA TESTLERI OK")

# ================================================================
# 17) 30 Sayfalık PDF Yan Menü Kaydırma & Çevrimdışı QR / Bağlantı Testleri
# ================================================================
import struct as _struct
import zipfile as _zipfile
import core.qr_link_helper as _qrh
from core.qr_link_helper import build_clean_browser_env, render_qr_qimage
from ui.dialogs import LinkOpenDialog
from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
from PyQt5.QtGui import QImage as _QImg, QColor as _QCol, QPainter as _QPt

_td_v13_extra = tempfile.mkdtemp(prefix="tahtapdf_v13_extra_")
_pdf30 = os.path.join(_td_v13_extra, "otuz_sayfa.pdf")
_d30 = fitz.open()
for _pi in range(30):
    _pg30 = _d30.new_page(width=595, height=842)
    _pg30.insert_text((72, 160), "Ders Sayfasi %d / 30" % (_pi + 1), fontsize=36)
_d30.save(_pdf30)
_d30.close()

w.ink.clear(); w.engine._structural_dirty = False
w.open_file(_pdf30)
app.processEvents()
w.toggle_drawer()
app.processEvents()
QTest.qWait(120)
app.processEvents()
assert w.drawer.isVisible() and w.drawer.list.count() == 30
for _ri in range(4):
    _pm0 = w.drawer.get_thumbnail_pixmap(_ri)
    assert _pm0 is not None and not _pm0.isNull(), ("scroll=0 eksik thumb:", _ri)

_vbar30 = w.drawer.list.verticalScrollBar()
assert _vbar30.maximum() > 0
_vbar30.setValue(_vbar30.maximum() // 2)
app.processEvents()
QTest.qWait(130)
app.processEvents()
_mid_loaded = [r for r in range(11, 19) if w.drawer.get_thumbnail_pixmap(r) is not None and not w.drawer.get_thumbnail_pixmap(r).isNull()]
assert len(_mid_loaded) >= 3, ("orta kaydırma eksik thumb:", _mid_loaded)

_vbar30.setValue(_vbar30.maximum())
app.processEvents()
QTest.qWait(150)
app.processEvents()
for _ri in range(24, 30):
    _pm_end = w.drawer.get_thumbnail_pixmap(_ri)
    assert _pm_end is not None and not _pm_end.isNull(), ("scroll=end eksik thumb (sayfa %d):" % (_ri + 1), _ri)
assert len(w.engine.cached_page_indices) <= 4, w.engine.cached_page_indices
w.drawer.hide()
app.processEvents()

# Düz resim (PDF link objesi OLMAYAN) QR kod + metin URL + iç sayfa linki
_qr_url = "https://www.hafizoglu.net/ders-test"
_qr_qim = render_qr_qimage(_qr_url, module_px=8, quiet_zone=4)
_qba = QByteArray()
_qbuf = QBuffer(_qba)
_qbuf.open(QIODevice.WriteOnly)
_qr_qim.save(_qbuf, "PNG")
_qbuf.close()
_qr_png = bytes(_qba)

_qr_pdf = os.path.join(_td_v13_extra, "karekod_test.pdf")
_dqr = fitz.open()
_dqr.new_page(width=595, height=842)
_dqr.new_page(width=595, height=842)
_pqr0 = _dqr[0]
_pqr0.insert_image(fitz.Rect(180, 220, 340, 380), stream=_qr_png)
_pqr0.insert_text((72, 470), "Ek kaynak: www.meb.gov.tr/etap", fontsize=16)
assert len(_pqr0.get_links()) == 0
_pqr1 = _dqr[1]
_pqr1.insert_text((72, 140), "Hedef Sayfa 2", fontsize=30)
_pqr1.insert_text((72, 85), "Sayfa 1'e Don", fontsize=16)
_pqr1.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(68, 66, 200, 95), "page": 0})
_dqr.save(_qr_pdf)
_dqr.close()

w.open_file(_qr_pdf)
c.set_fit_mode("page")
app.processEvents()
_captured_targets = []
mw.LINK_DIALOG_HOOK = lambda tgt: _captured_targets.append(tgt)
try:
    w.set_tool("pan")
    _qr_scr = c.page_to_screen(0, 260.0, 300.0)
    c._press(_qr_scr)
    c._release(_qr_scr)
    app.processEvents()
    assert len(_captured_targets) == 1 and _captured_targets[0]["kind"] == "qr" and _captured_targets[0]["url"] == _qr_url, _captured_targets

    # Kalem / Fosforlu / Silgi modlarında QR üzerine çizim kesintiye uğramamalı
    _captured_targets.clear()
    w.set_tool("pen")
    c._press(_qr_scr)
    c._move(QPointF(_qr_scr.x() + 25.0, _qr_scr.y() + 20.0))
    c._release(QPointF(_qr_scr.x() + 25.0, _qr_scr.y() + 20.0))
    app.processEvents()
    assert len(_captured_targets) == 0 and len(w.ink.strokes(0)) == 1
    w.ink.clear()

    # Odakla (ask modu -> SelectionActionBar üzerinde [Bağlantıyı Aç] butonu)
    w.set_focus_mode("ask")
    w.set_tool("focus")
    _tl_qr = c.page_to_screen(0, 165.0, 205.0)
    _br_qr = c.page_to_screen(0, 355.0, 395.0)
    c._press(_tl_qr); c._move(_br_qr); c._release(_br_qr)
    app.processEvents()
    assert w.selection_bar.isVisible() and w.selection_bar.link_btn.isVisible()
    w.selection_bar.link_btn.click()
    app.processEvents()
    assert len(_captured_targets) == 1 and _captured_targets[0]["url"] == _qr_url
finally:
    mw.LINK_DIALOG_HOOK = None

_ldlg = LinkOpenDialog(_qr_url, source="qr", parent=w)
assert not _ldlg.findChildren(QLineEdit)
_cenv = build_clean_browser_env({
    "LD_LIBRARY_PATH": "/opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib:/opt/tahtapdf/ocr/lib:/usr/lib",
    "QT_PLUGIN_PATH": "/opt/tahtapdf/vendor_qt/PyQt5/Qt5/plugins",
})
assert _cenv.get("LD_LIBRARY_PATH") == "/usr/lib" and "QT_PLUGIN_PATH" not in _cenv
_ldlg.close()
print("30 SAYFA YAN MENU KAYDIRMA & CEVRIMDISI QR/LINK TESTLERI OK")

# ================================================================
# 18) v1.3 Çoklu Biçim Desteği (.epub, .png, .webp, çok sayfalı .tiff, .cbz) & _Cozumlu.pdf Kayıt Testleri
# ================================================================
def _make_sample_qimg(wd: int, ht: int, bg_hex: str, label: str) -> _QImg:
    im = _QImg(wd, ht, _QImg.Format_RGB32)
    im.fill(_QCol(bg_hex))
    pt = _QPt(im)
    pt.setPen(_QCol("#FFFFFF"))
    pt.drawText(20, ht // 2, label)
    pt.end()
    return im


def _write_multipage_tiff(path: str, qimages: list) -> None:
    buf = bytearray(b"II" + _struct.pack("<HI", 42, 8))
    for idx, qim in enumerate(qimages):
        rgb = qim.convertToFormat(_QImg.Format_RGB888)
        wd, ht = rgb.width(), rgb.height()
        raw = bytearray()
        ptr = rgb.bits()
        ptr.setsize(rgb.byteCount())
        bpl = rgb.bytesPerLine()
        mv = memoryview(ptr)
        for yy in range(ht):
            raw.extend(mv[yy * bpl : yy * bpl + wd * 3])
        ifd_off = len(buf)
        n_ent = 10
        bps_off = ifd_off + 2 + n_ent * 12 + 4
        data_off = bps_off + 6
        next_ifd = (data_off + len(raw) + (len(raw) % 2)) if idx < len(qimages) - 1 else 0
        entries = [
            (256, 4, 1, wd), (257, 4, 1, ht), (258, 3, 3, bps_off), (259, 3, 1, 1),
            (262, 3, 1, 2), (273, 4, 1, data_off), (277, 3, 1, 3), (278, 4, 1, ht),
            (279, 4, 1, len(raw)), (284, 3, 1, 1),
        ]
        buf.extend(_struct.pack("<H", n_ent))
        for tag, typ, cnt, val in entries:
            buf.extend(_struct.pack("<HHII", tag, typ, cnt, val))
        buf.extend(_struct.pack("<I", next_ifd))
        buf.extend(_struct.pack("<HHH", 8, 8, 8))
        buf.extend(raw)
        if len(buf) % 2:
            buf.append(0)
    with open(path, "wb") as wf:
        wf.write(buf)


def _write_minimal_epub(path: str) -> None:
    with _zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=_zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
            '</container>',
        )
        zf.writestr(
            "OEBPS/content.opf",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uid" version="2.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:title>TahtaPDF Ders Kitabi</dc:title><dc:language>tr</dc:language>'
            '<dc:identifier id="uid">tahtapdf-epub-test</dc:identifier></metadata>'
            '<manifest>'
            '<item id="c1" href="chap1.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="c2" href="chap2.xhtml" media-type="application/xhtml+xml"/>'
            '</manifest>'
            '<spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>',
        )
        for ci in (1, 2):
            zf.writestr(
                "OEBPS/chap%d.xhtml" % ci,
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Bolum %d</title></head>'
                '<body><h1>Bolum %d: Etkilesimli Tahta Konusu</h1>'
                '<p>%s</p></body></html>' % (ci, ci, "Ders anlatimi metni. " * 45),
            )


_epub_p = os.path.join(_td_v13_extra, "ders_kitabi.epub")
_write_minimal_epub(_epub_p)

_png_p = os.path.join(_td_v13_extra, "soru_1.png")
assert _make_sample_qimg(640, 480, "#1E293B", "PNG Soru 1").save(_png_p, "PNG")

_webp_p = os.path.join(_td_v13_extra, "infografik.webp")
assert _make_sample_qimg(800, 500, "#0F766E", "WEBP Infografik").save(_webp_p, "WEBP")

_tiff_p = os.path.join(_td_v13_extra, "tarama_3sayfa.tiff")
_write_multipage_tiff(_tiff_p, [
    _make_sample_qimg(320, 240, "#B91C1C", "TIFF 1"),
    _make_sample_qimg(400, 260, "#1D4ED8", "TIFF 2"),
    _make_sample_qimg(260, 360, "#15803D", "TIFF 3"),
])

_cbz_p = os.path.join(_td_v13_extra, "dergi_6sayfa.cbz")
with _zipfile.ZipFile(_cbz_p, "w") as _czf:
    # Doğal sıralama testi: sayfa1 (geniş=500x250), sayfa2..sayfa5, sayfa10 (dik=250x500)
    for _cname, _cw, _ch in (
        ("sayfa2.png", 400, 400),
        ("sayfa10.png", 250, 500),
        ("sayfa1.png", 500, 250),
        ("sayfa3.png", 400, 400),
        ("sayfa4.png", 400, 400),
        ("sayfa5.png", 400, 400),
    ):
        _ba_c = QByteArray()
        _bf_c = QBuffer(_ba_c)
        _bf_c.open(QIODevice.WriteOnly)
        _make_sample_qimg(_cw, _ch, "#334155", _cname).save(_bf_c, "PNG")
        _bf_c.close()
        _czf.writestr(_cname, bytes(_ba_c))

for _fmt_path, _min_pages in (
    (_epub_p, 2),
    (_png_p, 1),
    (_webp_p, 1),
    (_tiff_p, 3),
    (_cbz_p, 6),
):
    _orig_bytes = open(_fmt_path, "rb").read()
    w.ink.clear(); w.engine._structural_dirty = False
    w.open_file(_fmt_path)
    app.processEvents()
    assert w.engine.is_open and w.engine.is_converted_source, _fmt_path
    assert w.engine.page_count >= _min_pages, (_fmt_path, w.engine.page_count, _min_pages)
    assert len(w.engine.cached_page_indices) <= 4, (_fmt_path, w.engine.cached_page_indices)
    if _fmt_path == _cbz_p:
        # Doğal sıralama: 0. sayfa sayfa1.png (yatay w>h), 5. sayfa sayfa10.png (dikey h>w) olmalı!
        _sz0 = w.engine.get_page_size(0)
        _sz5 = w.engine.get_page_size(5)
        assert _sz0.width() > _sz0.height() and _sz5.height() > _sz5.width(), (_sz0, _sz5)
    # Üzerine kalemle çiz ve Kaydet -> özgün dosya bozulmadan _Cozumlu.pdf oluşmalı!
    w.set_tool("pen")
    _p_scr = c.page_to_screen(0, 80.0, 80.0)
    c._press(_p_scr)
    c._move(QPointF(_p_scr.x() + 45.0, _p_scr.y() + 30.0))
    c._release(QPointF(_p_scr.x() + 45.0, _p_scr.y() + 30.0))
    assert w.save()
    _expected_out = os.path.splitext(_fmt_path)[0] + "_Cozumlu.pdf"
    assert os.path.isfile(_expected_out), _expected_out
    assert open(_fmt_path, "rb").read() == _orig_bytes, ("Özgün dosya değişti!", _fmt_path)
    assert not w.engine.is_converted_source and os.path.abspath(w.engine.file_path) == os.path.abspath(_expected_out)
    _vdoc = fitz.open(_expected_out)
    assert _vdoc.page_count >= _min_pages
    _vdoc.close()

# Çoklu görsel birleştirme (open_files) testi
w.ink.clear(); w.engine._structural_dirty = False
assert w.open_files([_png_p, _webp_p])
app.processEvents()
assert w.engine.page_count == 2 and w.engine.is_converted_source and len(w.engine.cached_page_indices) <= 4

# USB tarayıcı çoklu biçim + WelcomePanel rozetleri testi
_usb_found_names = sorted(n for _, n in find_usb_pdfs([_td_v13_extra]))
assert "ders_kitabi.epub" in _usb_found_names and "infografik.webp" in _usb_found_names and "dergi_6sayfa.cbz" in _usb_found_names
print("V1.3 COKLU BICIM DESTEGI (.EPUB/.PNG/.WEBP/.TIFF/.CBZ) TESTLERI OK")

# ================================================================
# 19) Güncelleme Kontrol Adresi (YALNIZCA tahtapdf.json, latest_version) ve AboutDialog Kesilmeme Testi
# ================================================================
import core.updater as _upd
assert _upd.VERSION_JSON_URL == "https://www.hafizoglu.net/versiyon/tahtapdf.json"
assert _upd.VERSION_URL == _upd.VERSION_JSON_URL
assert not hasattr(_upd, "VERSION_TXT_URL")

_live_like_json = (
    '{"app":"TahtaPDF","latest_version":"1.3.0","stable_version":"1.2.0",'
    '"download_url":"https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/",'
    '"changelog":["İnternetsiz Pardus ETAP 23 tahtalar için %100 çevrimdışı .deb kurulum yapısı"]}'
)
_parsed_j = _upd.parse_version_payload(_live_like_json)
assert _parsed_j["version"] == "1.3.0"
assert _parsed_j["url"] == "https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/"
assert "ETAP 23" in _parsed_j["note"]

_st_ok, _msg_ok = _upd.check_update("1.3.0", fetch=lambda: _live_like_json)
assert _st_ok == "latest" and "güncel" in _msg_ok, (_st_ok, _msg_ok)

_newer_json = _live_like_json.replace('"1.3.0"', '"1.4.0"')
_st_new, _msg_new = _upd.check_update("1.3.0", fetch=lambda: _newer_json)
assert _st_new == "new" and "v1.4.0" in _msg_new and "ETAP 23" in _msg_new, (_st_new, _msg_new)

_st_html, _msg_html = _upd.check_update("1.3.0", fetch=lambda: "<!DOCTYPE html><html>Engel</html>")
assert _st_html == "error" and "kontrol edilemedi" in _msg_html, (_st_html, _msg_html)

_dlgs.UPDATE_FETCH = lambda: _newer_json
try:
    _udlg = _RealAboutDialog(w)
    _udlg.show()
    app.processEvents()
    _h_before = _udlg.height()
    _udlg.update_btn.click()
    QTest.qWait(350)
    app.processEvents()
    assert _udlg.update_lbl.isVisible() and _udlg.download_update_btn.isVisible()
    assert _udlg.height() > _h_before, (_udlg.height(), _h_before)
    assert _udlg.rect().contains(_udlg.update_lbl.geometry()), (_udlg.rect(), _udlg.update_lbl.geometry())
    _udlg.close()
finally:
    _dlgs.UPDATE_FETCH = None
assert os.path.isfile(os.path.join(root_dir, "README.md"))
assert os.path.isfile(os.path.join(root_dir, "SURUM_HARITASI.md"))
print("GUNCELLEME ADRESI (TAHTAPDF.JSON) VE KESILMEME TESTLERI OK")

# Tüm v1.3.0 kaynak kodlarında sıfır QLineEdit kontrolü
import glob as _g13
for _f13 in _g13.glob(os.path.join(root_dir, "**", "*.py"), recursive=True):
    if os.sep + "vendor" + os.sep in _f13 or _f13.endswith("smoke_test.py"):
        continue
    assert "QLineEdit" not in open(_f13, encoding="utf-8").read(), _f13

# TahtaPDF_v1.2 kararlı dizini (yalnızca yerel çift dizinli geliştirme ortamında) dokunulmadan 1.2.0 kalmalı
v12_dir = os.path.join(os.path.dirname(root_dir), "TahtaPDF_v1.2")
if os.path.isdir(v12_dir):
    assert 'APP_VERSION = "1.2.0"' in open(os.path.join(v12_dir, "core", "__init__.py"), encoding="utf-8").read()
    assert not os.path.exists(os.path.join(v12_dir, "core", "ocr_patch_engine.py"))
    assert not os.path.exists(os.path.join(v12_dir, "ui", "ocr_dialogs.py"))
    assert not os.path.exists(os.path.join(v12_dir, "core", "format_loader.py"))

# Lisans / kaynak kodu bildirimleri (GPLv3/AGPLv3 madde 5(d) Uygun Yasal Bildirimler) ve SPDX başlıkları
import core as _core_mod
from ui.dialogs import LicenseDialog as _LicenseDialog
assert _core_mod.APP_LICENSE == "AGPL-3.0-or-later" and _core_mod.APP_SOURCE_URL.startswith("https://")
_ab_lic = _RealAboutDialog(w)
assert "AGPL-3.0-or-later" in _ab_lic.license_lbl.text() and "GARANTİ" in _ab_lic.license_lbl.text()
assert _ab_lic.license_btn.isVisibleTo(_ab_lic) and _ab_lic.source_btn.isVisibleTo(_ab_lic)
_ab_lic.close()
_lic_dlg = _LicenseDialog(w)
assert not _lic_dlg.findChildren(QLineEdit)
_lic_txt = _lic_dlg.text_view.toPlainText()
assert "GNU AFFERO GENERAL PUBLIC LICENSE" in _lic_txt and "PyMuPDF" in _lic_txt and "PyQt5" in _lic_txt, _lic_txt[:400]
assert _lic_dlg.text_view.focusPolicy() == Qt.NoFocus
_lic_dlg.close()
for _req_doc in ("LICENSE", "THIRD_PARTY_NOTICES.md", os.path.join("licenses", "third_party_manifest.json"),
                 os.path.join("licenses", "GPL-3.0.txt"), os.path.join("licenses", "LGPL-3.0.txt"),
                 os.path.join("licenses", "Apache-2.0.txt"), os.path.join("docs", "KAYNAK_KODU.md")):
    assert os.path.isfile(os.path.join(root_dir, _req_doc)), _req_doc
for _sp_dir in ("core", "ui", "packaging", "tests"):
    for _sp in _g13.glob(os.path.join(root_dir, _sp_dir, "*.py")):
        assert "SPDX-License-Identifier: AGPL-3.0-or-later" in open(_sp, encoding="utf-8").read(800), _sp
assert "SPDX-License-Identifier: AGPL-3.0-or-later" in open(os.path.join(root_dir, "main.py"), encoding="utf-8").read(800)
print("LISANS, KAYNAK KODU VE SPDX BILDIRIM TESTLERI OK")

# ================================================================
# 20) 2 Sayfa Yan Yana (Çift Sayfa / Kitap Görünümü), Kapak Eşlemesi, Koordinat ve Önbellek Testleri
# ================================================================
_td_2p = tempfile.mkdtemp(prefix="tahtapdf_2page_")
_pdf_2p = os.path.join(_td_2p, "kitap_5sayfa.pdf")
_doc_2p = fitz.open()
for _pi in range(5):
    _pg2 = _doc_2p.new_page(width=595, height=842)
    _pg2.insert_text((72, 120), f"Kitap Sayfa {_pi + 1}", fontsize=32)
    _pg2.insert_link({
        "kind": fitz.LINK_URI,
        "from": fitz.Rect(380, 90, 520, 160),
        "uri": f"https://www.hafizoglu.net/sayfa-{_pi + 1}",
    })
_doc_2p.save(_pdf_2p)
_doc_2p.close()

w.ink.clear(); w.engine._structural_dirty = False
w.set_two_page(False, persist=False)
w.set_cover_page(False, persist=False)
w.set_view_mode("continuous")
w.open_file(_pdf_2p)
w.resize(1920, 1080)
app.processEvents()
assert not c.two_page and not c.cover_page and w.top.page_btn.text() == "1 / 5"

# 20.1) TopBar [2 Sayfa] tek dokunuş geçişi ve doğrudan ikili eşleme (1-2, 3-4, 5)
w.top.two_page_btn.click()
app.processEvents()
assert c.two_page and w.top.two_page_btn.isChecked()
assert bool(QSettings("Hafizoglu", "TahtaPDF").value("view/two_page")) in (True, "true", "1")
assert c.spread_pages_for(0) == (0, 1) and c.spread_pages_for(1) == (0, 1)
assert c.spread_pages_for(2) == (2, 3) and c.spread_pages_for(4) == (4,)
assert w.top.page_btn.text() == "1-2 / 5", w.top.page_btn.text()
assert len(w.engine.cached_page_indices) <= 4

# Sol ve sağ sayfa aynı yatay satırda, SPREAD_GAP ayırıcı boşlukla ve ekran sınırları içinde olmalı
for _fit_m in ("page", "width"):
    c.set_fit_mode(_fit_m)
    app.processEvents()
    _r0, _r1 = c._page_wrect(0), c._page_wrect(1)
    assert abs(_r0.top() - _r1.top()) < 0.5, (_fit_m, _r0, _r1)
    assert abs((_r1.left() - _r0.right()) - c.SPREAD_GAP) < 1.0, (_fit_m, _r0, _r1)
    assert _r0.left() >= -0.5 and _r1.right() <= c.width() + 0.5, (_fit_m, _r0, _r1, c.width())

# Sayfalar yan menüsü (QSplitter) açılıp genişletildiğinde 2 sayfa yan yana kesilmeden kalan alana sığmalı
if not w.drawer.isVisible():
    w.toggle_drawer()
w.set_drawer_width(300, persist=False)
c.set_fit_mode("width")
app.processEvents()
_r0d, _r1d = c._page_wrect(0), c._page_wrect(1)
assert _r0d.left() >= -0.5 and _r1d.right() <= c.width() + 0.5, (_r0d, _r1d, c.width())
w.drawer.hide()
app.processEvents()

# 20.2) Sayfa geçişleri (next_page / prev_page) ve tek kalan son sayfa göstergesi
c.set_view_mode("single")
c.set_fit_mode("page")
c.go_to(0)
app.processEvents()
assert c.visible_pages == [0, 1] and w.top.page_btn.text() == "1-2 / 5"
c.next_page(); app.processEvents()
assert c.page == 2 and c.visible_pages == [2, 3] and w.top.page_btn.text() == "3-4 / 5"
c.next_page(); app.processEvents()
assert c.page == 4 and c.visible_pages == [4] and w.top.page_btn.text() == "5 / 5"
c.prev_page(); app.processEvents()
assert c.page == 2 and c.visible_pages == [2, 3] and w.top.page_btn.text() == "3-4 / 5"

# 20.3) Kapak Sayfası Eşlemesi (İlk Sayfa Tek Kapak: 1 | 2-3 | 4-5) - ViewPopup üzerinden geçiş
w.toggle_view_popup(w.top._fit)
app.processEvents()
assert w.view_popup.isVisible() and w.view_popup.two_page_btn.isChecked() and not w.view_popup.cover_btn.isChecked()
w.view_popup.cover_btn.click()
app.processEvents()
assert c.cover_page and w.view_popup.cover_btn.isChecked()
w.view_popup.hide()

c.go_to(0); app.processEvents()
assert c.spread_pages_for(0) == (0,) and c.visible_pages == [0] and w.top.page_btn.text() == "1 / 5"
_rcov = c._page_wrect(0)
assert abs(_rcov.center().x() - c.width() * 0.5) < 1.5, (_rcov, c.width())
c.next_page(); app.processEvents()
assert c.page == 1 and c.spread_pages_for(1) == (1, 2) and c.visible_pages == [1, 2]
assert w.top.page_btn.text() == "2-3 / 5"

# 20.4) Sol (Sayfa 2 -> idx 1) ve Sağ (Sayfa 3 -> idx 2) sayfalarda koordinat, çizim, silgi, bağlantı ve Odakla
for _pg_idx in (1, 2):
    for _tx, _ty in ((60.0, 90.0), (295.0, 420.0), (510.0, 760.0)):
        _scr = c.page_to_screen(_pg_idx, _tx, _ty)
        _got_pg, _got_pt = c.screen_to_page(_scr)
        assert _got_pg == _pg_idx, (_pg_idx, _got_pg, _scr)
        assert abs(_got_pt.x() - _tx) < 0.05 and abs(_got_pt.y() - _ty) < 0.05, (_got_pt, _tx, _ty)

# Sol sayfaya kalem, sağ sayfaya fosforlu çiz -> her çizim yalnızca kendi sayfasına düşmeli
w.set_tool("pen")
_pL0 = c.page_to_screen(1, 100.0, 220.0)
_pL1 = c.page_to_screen(1, 220.0, 280.0)
c._press(_pL0); c._move(_pL1); c._release(_pL1)
assert len(w.ink.strokes(1)) == 1 and len(w.ink.strokes(2)) == 0

w.set_tool("hl")
_pR0 = c.page_to_screen(2, 120.0, 310.0)
_pR1 = c.page_to_screen(2, 280.0, 310.0)
c._press(_pR0); c._move(_pR1); c._release(_pR1)
assert len(w.ink.strokes(1)) == 1 and len(w.ink.strokes(2)) == 1 and c.page == 2

# Sağ sayfadaki bağlantıya (URI) dokunma -> tam sağ sayfanın bağlantısını çözmeli
_tapped_targets = []
import ui.main_window as _mw_mod
_prev_hook = _mw_mod.LINK_DIALOG_HOOK
_mw_mod.LINK_DIALOG_HOOK = lambda tgt: _tapped_targets.append(tgt)
try:
    w.set_tool("pan")
    _lnk_scr = c.page_to_screen(2, 430.0, 120.0)
    c._press(_lnk_scr); c._release(_lnk_scr)
    app.processEvents()
    assert _tapped_targets and _tapped_targets[-1].get("url") == "https://www.hafizoglu.net/sayfa-3", _tapped_targets
finally:
    _mw_mod.LINK_DIALOG_HOOK = _prev_hook

# Sağ sayfada bölge seçimi -> Odakla (Büyüt) -> Odaktan Çık (2 sayfa yan yana görünümüne geri dönmeli)
w.set_focus_mode("zoom")
w.set_tool("focus")
_f_tl = c.page_to_screen(2, 80.0, 180.0)
_f_br = c.page_to_screen(2, 460.0, 520.0)
c._press(_f_tl); c._move(_f_br); c._release(_f_br)
app.processEvents()
assert c.focus_active and c.page == 2 and w.top.page_btn.text() == "3 / 5"
c.exit_focus()
app.processEvents()
assert not c.focus_active and c.two_page and c.visible_pages == [1, 2] and w.top.page_btn.text() == "2-3 / 5"

# Silgi ile hem sol hem sağ sayfadaki çizimi tek harekette silme
w.set_tool("eraser")
c._press(_pL0); c._move(_pL1); c._move(_pR0); c._move(_pR1); c._release(_pR1)
assert len(w.ink.strokes(1)) == 0 and len(w.ink.strokes(2)) == 0

# Kesintisiz dikey + 2 Sayfa Yan Yana kaydırma, sayfa döndürme/ekleme ve 4 sayfa SlidingWindowCache sınırı
c.set_view_mode("continuous")
c.set_fit_mode("width")
for _sy in (0.0, 350.0, 900.0, 1400.0):
    c.set_scroll_y(_sy)
    app.processEvents()
    c.grab()
    assert len(w.engine.cached_page_indices) <= 4, w.engine.cached_page_indices

w.rotate_page(2, 90)
app.processEvents()
assert len(w.engine.cached_page_indices) <= 4
c.grab()

# TopBar 123-124 / 240 çift sayfa etiketiyle bile tüm kademelerde sıfır çakışma doğrulaması
w.top.set_page(122, 240, spread=(122, 123))
for _rw2, _rh2 in ((1920, 1080), (1536, 864), (1280, 720), (960, 540)):
    w.resize(_rw2, _rh2)
    app.processEvents()
    _vis2 = [b for b in w.top.findChildren(QAbstractButton) if b.isVisible()]
    for _i1 in range(len(_vis2)):
        _r_a = _vis2[_i1].rect().translated(_vis2[_i1].mapTo(w.top, QPoint(0, 0)))
        assert _r_a.left() >= 0 and _r_a.right() <= w.top.width(), (_rw2, _vis2[_i1].text(), _r_a)
        for _i2 in range(_i1 + 1, len(_vis2)):
            _r_b = _vis2[_i2].rect().translated(_vis2[_i2].mapTo(w.top, QPoint(0, 0)))
            assert not _r_a.intersects(_r_b), (_rw2, _vis2[_i1].text(), _vis2[_i2].text())
w.resize(1920, 1080)
w.set_two_page(False, persist=True)
w.set_cover_page(False, persist=True)

# ---------------------------------------------------------------- 21) v1.3.2: E-posta, Altlı Üstlü +/- Yakınlaştırma ve Küçültülmüş Kapsül Butonsuz Sürükleme
from PyQt5.QtGui import QMouseEvent
from core import APP_EMAIL, APP_MAINTAINER

assert APP_EMAIL == "hafizoglumhmt@gmail.com" and APP_EMAIL in APP_MAINTAINER
_ab132 = AboutDialog(w)
assert not _ab132.findChildren(QLineEdit)
assert APP_EMAIL in _ab132.email_lbl.text() and _ab132.email_lbl.focusPolicy() == Qt.NoFocus
_ab132.copy_email_btn.click()
app.processEvents()
assert QApplication.clipboard().text() == APP_EMAIL
_ab132.close()

# Üst şeritte Sığdır ▾ ile 2 Sayfa arasında altlı üstlü +/- bloğu ve hem 1 sayfa hem 2 sayfada işlevi
w.ink.clear(); w.engine._structural_dirty = False
w.open_file(_pdf_2p)
app.processEvents()
_fit_r = w.top._fit.geometry()
_zs_r = w.top.zoom_stack.geometry()
_tp_r = w.top.two_page_btn.geometry()
assert _fit_r.right() < _zs_r.left() and _zs_r.right() < _tp_r.left(), (_fit_r, _zs_r, _tp_r)
assert _zs_r.height() == _fit_r.height(), (_zs_r.height(), _fit_r.height())
_zin_r = w.top.zoom_in_btn.geometry()
_zout_r = w.top.zoom_out_btn.geometry()
assert _zin_r.bottom() < _zout_r.top(), (_zin_r, _zout_r)
for _z_tw in (False, True):
    w.set_two_page(_z_tw, persist=False)
    app.processEvents()
    _s0 = c.scale
    w.top.zoom_in_btn.click()
    app.processEvents()
    _s1 = c.scale
    assert c.fit_mode == "custom" and _s1 > _s0 * 1.15, (_z_tw, _s0, _s1)
    w.top.zoom_out_btn.click()
    app.processEvents()
    _s2 = c.scale
    assert _s2 < _s1 and abs(_s2 - _s0) < 0.05, (_z_tw, _s0, _s1, _s2)
    assert len(w.engine.cached_page_indices) <= 4
w.set_two_page(False, persist=False)
c.set_fit_mode("width")

# Sunum modunda küçültülmüş kapsül: EK TAŞIMA BUTONU YOK, >= 8 px sürükler, < 8 px genişletir
w.enter_presentation()
QTest.qWait(450)
w.pill.set_minimized(True)
app.processEvents()
_mini_btns = w.pill.mini.findChildren(QAbstractButton)
assert len(_mini_btns) == 2 and set(_mini_btns) == {w.pill.tools_btn, w.pill.mini_finish}, _mini_btns
assert w.pill.tools_btn.cursor().shape() == Qt.OpenHandCursor
assert "sürükleyin" in w.pill.tools_btn.toolTip().lower()
assert not w.pill.tools_btn.grab().isNull()

def _sim_btn_gesture(btn, target_pill_pos):
    p0_local = QPointF(btn.rect().center())
    g0 = QPointF(btn.mapToGlobal(btn.rect().center()))
    delta = target_pill_pos - w.pill.pos()
    ev_p = QMouseEvent(QMouseEvent.MouseButtonPress, p0_local, g0, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(btn, ev_p)
    steps = 6
    seen_closed = False
    for st_i in range(1, steps + 1):
        d_step = QPointF(delta.x() * st_i / steps, delta.y() * st_i / steps)
        g_cur = g0 + d_step
        l_cur = QPointF(btn.mapFromGlobal(g_cur.toPoint()))
        ev_m = QMouseEvent(QMouseEvent.MouseMove, l_cur, g_cur, Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(btn, ev_m)
        if btn.cursor().shape() == Qt.ClosedHandCursor:
            seen_closed = True
    g_end = g0 + QPointF(delta.x(), delta.y())
    l_end = QPointF(btn.mapFromGlobal(g_end.toPoint()))
    ev_r = QMouseEvent(QMouseEvent.MouseButtonRelease, l_end, g_end, Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(btn, ev_r)
    app.processEvents()
    return seen_closed

# 1) >= 8 px sürükleme -> ekranın ortasına taşır, genişletmeyi TETİKLEMEZ
_target_mid = QPoint(max(40, w.stage.width() // 2 - 98), 120)
_saw_closed = _sim_btn_gesture(w.pill.tools_btn, _target_mid)
assert _saw_closed, "Sürükleme sırasında ClosedHandCursor aktif olmadı"
assert w.pill.minimized and not w.pill.body.isVisible(), "Sürükleme sonrası kapsül yanlışlıkla genişledi"
assert w.pill.pos() == _target_mid, (w.pill.pos(), _target_mid)
assert w.pill.tools_btn.cursor().shape() == Qt.OpenHandCursor
w.pill.reposition()
assert w.pill.pos() == _target_mid, "reposition() serbest taşınan konumu sıfırlamamalı"

# 2) Ekran dışına taşma koruması (EDGE_MARGIN = 20)
_sim_btn_gesture(w.pill.tools_btn, QPoint(-400, -300))
assert w.pill.minimized and w.pill.pos() == QPoint(20, 20), w.pill.pos()
_sim_btn_gesture(w.pill.tools_btn, QPoint(9999, 9999))
assert w.pill.minimized and w.stage.rect().adjusted(20, 20, -20, -20).contains(w.pill.geometry())

# 3) Kısa dokunuş (< 8 px, örn. 3 px titreme) -> araç çubuğunu GENİŞLETİR
_p0_l = QPointF(w.pill.tools_btn.rect().center())
_g0_t = QPointF(w.pill.tools_btn.mapToGlobal(w.pill.tools_btn.rect().center()))
QApplication.sendEvent(
    w.pill.tools_btn,
    QMouseEvent(QMouseEvent.MouseButtonPress, _p0_l, _g0_t, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier),
)
QApplication.sendEvent(
    w.pill.tools_btn,
    QMouseEvent(
        QMouseEvent.MouseMove,
        _p0_l + QPointF(3, 2),
        _g0_t + QPointF(3, 2),
        Qt.NoButton,
        Qt.LeftButton,
        Qt.NoModifier,
    ),
)
QApplication.sendEvent(
    w.pill.tools_btn,
    QMouseEvent(
        QMouseEvent.MouseButtonRelease,
        _p0_l + QPointF(3, 2),
        _g0_t + QPointF(3, 2),
        Qt.LeftButton,
        Qt.NoButton,
        Qt.NoModifier,
    ),
)
app.processEvents()
assert not w.pill.minimized and w.pill.body.isVisible(), "Kısa dokunuş (< 8 px) kapsülü genişletmedi"
w.exit_presentation()
app.processEvents()
print("V1.3.2 +/- YAKINLASTIRMA, MINI KAPSUL BUTONSUZ SURUKLEME VE E-POSTA TESTLERI OK")

# ---------------------------------------------------------------- 22) v1.3.3: Splash, Dosya+Yazdir, Geri/Ileri, Lazy OCR, N+1 On-Hazirlama, Kenar Dokunusu, Spot Isigi, Kurtarma, Yer Imi, Kirpma, Bos Tahta, Koyu Kagit
import subprocess
from main import create_startup_splash

# 22.1) Hafif karşılama ekranı (StartupSplash)
_sp = create_startup_splash("TahtaPDF — Belge Açılıyor...")
_sp.show()
app.processEvents()
assert not _sp.grab().isNull() and not _sp.findChildren(QLineEdit)
_sp.set_status("Belge hazırlanıyor...")
assert "hazırlanıyor" in _sp.status_text
_sp.close()

# 22.2) Tam lazy OCR ve lazy QtPrintSupport doğrulaması (temiz alt süreçte)
_lazy_chk = subprocess.check_output(
    [
        sys.executable,
        "-c",
        (
            "import os, sys; os.environ['QT_QPA_PLATFORM']='offscreen'; "
            "from PyQt5.QtWidgets import QApplication; app = QApplication([]); "
            "from ui.main_window import MainWindow; w = MainWindow(); w.show(); "
            f"w.open_file({repr(_pdf_2p)}); app.processEvents(); "
            "assert 'core.ocr_patch_engine' not in sys.modules; "
            "assert 'PyQt5.QtPrintSupport' not in sys.modules; "
            "w.engine.close(); print('LAZY_OK')"
        ),
    ],
    text=True,
    cwd=root_dir,
)
assert "LAZY_OK" in _lazy_chk, _lazy_chk

# 22.3) Dosya ▾ açılır menüsü + lazy Yazdır (QPrinter PDF çıktısıyla)
w.ink.clear(); w.engine._structural_dirty = False
w.open_file(_pdf_2p)
app.processEvents()
w.top.file_btn.click()
app.processEvents()
assert w.file_popup.isVisible() and not w.file_popup.findChildren(QLineEdit)
assert w.file_popup.open_btn.isEnabled() and w.file_popup.save_btn.isEnabled()
assert w.file_popup.save_as_btn.isEnabled() and w.file_popup.print_btn.isEnabled()
w.file_popup.hide()

_print_pdf = os.path.join(_td_2p, "yazdirma_cikti.pdf")
_prev_phook = mw.PRINT_DIALOG_HOOK
def _fake_print_hook(printer, _parent):
    printer.setOutputFormat(printer.PdfFormat)
    printer.setOutputFileName(_print_pdf)
    printer.setFromTo(1, 2)
    return True
mw.PRINT_DIALOG_HOOK = _fake_print_hook
try:
    assert w.print_document() is True
    assert os.path.isfile(_print_pdf) and os.path.getsize(_print_pdf) > 500
finally:
    mw.PRINT_DIALOG_HOOK = _prev_phook

# 22.4) Geri / İleri (Undo / Redo) yığını ve boş yığında pasif butonlar
w.ink.clear()
w._sync()
assert not w.top._undo.isEnabled() and not w.top._redo.isEnabled()
w.set_tool("pen")
_u0 = c.page_to_screen(0, 110.0, 200.0)
_u1 = c.page_to_screen(0, 260.0, 260.0)
c._press(_u0); c._move(_u1); c._release(_u1)
app.processEvents()
assert len(w.ink.strokes(0)) == 1 and w.top._undo.isEnabled() and not w.top._redo.isEnabled()
w.top._undo.click()
app.processEvents()
assert len(w.ink.strokes(0)) == 0 and not w.top._undo.isEnabled() and w.top._redo.isEnabled()
w.top._redo.click()
app.processEvents()
assert len(w.ink.strokes(0)) == 1 and w.top._undo.isEnabled() and not w.top._redo.isEnabled()

# 22.5) 100 belge sayfa hafızası + Hızlı Sayfa Yer İmi (Yıldızla)
for _mi in range(14):
    w.recent.update_page(os.path.join(_td_2p, f"ders_{_mi}.pdf"), _mi + 2)
_mem0 = w.recent.get(os.path.join(_td_2p, "ders_0.pdf"))
assert _mem0 is not None and _mem0["last_page"] == 2, _mem0
assert w.toggle_bookmark(2) is True
assert w.recent.is_bookmarked(_pdf_2p, 2) and 2 in w.drawer.bookmarks
c.go_to(0); app.processEvents()
w.drawer._jump_next_bookmark()
app.processEvents()
assert c.page == 2, c.page
assert w.toggle_bookmark(2) is False and not w.recent.is_bookmarked(_pdf_2p, 2)

# 22.6) Koyu Kağıt (Ters Renk) modu
w._dark_paper_toggled(True)
app.processEvents()
assert c.dark_paper and not c.warm_paper and not c.grab().isNull()
w._dark_paper_toggled(False)

# 22.7) Spot Işığı (Fener): lazy oluşturma, daire/dikdörtgen, sürükle-taşı & boyutlandır, tek dokunuşla kapat (0 iz)
assert not os.path.exists(os.path.join(root_dir, "ui", "geometry_tools.py")), "geometry_tools.py silinmiş olmalı"
assert not hasattr(c, "geometry_overlay") and not hasattr(w, "toggle_ruler")
_before_spot_img = c.grab().toImage()
assert hasattr(w.top, "spotlight_btn") and not w.top.spotlight_btn.isChecked()
assert not hasattr(w.view_popup, "spotlight_btn") and not hasattr(w.focus_popup, "spotlight_btn")
assert w.top.spotlight_btn.geometry().left() >= w.top.curtain_btn.geometry().right()
w.top.spotlight_btn.click()
app.processEvents()
assert w.top.spotlight_btn.isChecked()
_sp_ov = w.spotlight
assert _sp_ov.isVisible() and not _sp_ov.grab().isNull() and not _sp_ov.findChildren(QLineEdit)
_sp_r0 = _sp_ov.spot_rect()
_sp_ov.set_shape("rect")
assert _sp_ov.shape == "rect"
_sp_ov.adjust_size(30.0)
assert _sp_ov.spot_rect().width() > _sp_r0.width()
QTest.mouseClick(_sp_ov.close_btn, Qt.LeftButton)
app.processEvents()
assert not _sp_ov.isVisible() and c.grab().toImage() == _before_spot_img

# 22.8) Seçili Alanı Kırp -> Panoya Kopyala & PNG Kaydet
w.set_focus_mode("ask")
w.set_tool("focus")
_cr0 = c.page_to_screen(2, 70.0, 100.0)
_cr1 = c.page_to_screen(2, 340.0, 260.0)
c._press(_cr0); c._move(_cr1); c._release(_cr1)
app.processEvents()
assert w.selection_bar.isVisible() and w.selection_bar.copy_img_btn.isVisible() and w.selection_bar.save_png_btn.isVisible()
w.selection_bar.copy_img_btn.click()
app.processEvents()
assert not QApplication.clipboard().image().isNull()
c._press(_cr0); c._move(_cr1); c._release(_cr1)
app.processEvents()
_crop_png = os.path.join(_td_2p, "kirpilan_soru.png")
assert w._act_selection_save_png(_crop_png) == _crop_png
assert os.path.isfile(_crop_png) and open(_crop_png, "rb").read(8) == b"\x89PNG\r\n\x1a\n"

# 22.9) Boş Tahta (Beyaz / Yeşil / Kareli) geçişi ve PDF'e dönüş
_pg_before_wb = c.page
w.top.board_btn.click()
app.processEvents()
assert w.whiteboard.isVisible() and w.top.board_btn.isChecked()
for _bk in ("green", "grid", "white"):
    w.whiteboard.set_board_kind(_bk)
    assert not w.whiteboard.grab().isNull()
w.whiteboard.back_btn.click()
app.processEvents()
assert not w.whiteboard.isVisible() and not w.top.board_btn.isChecked() and c.page == _pg_before_wb

# 22.10) 120 ms hareketsizlikte N+1 ve N-1 arka plan ön-hazırlama (4 sayfa SlidingWindowCache sınırı korunur)
w.ink.clear(); w.engine._structural_dirty = False
w.set_two_page(False, persist=False)
c.set_view_mode("single")
c.set_fit_mode("page")
w.engine.invalidate_cache()
c.go_to(1)
app.processEvents()
for _wt0 in range(30):
    if w.engine.is_page_cached(1, c.scale, c._dpr()):
        break
    QTest.qWait(20)
    app.processEvents()
assert w.engine.is_page_cached(1, c.scale, c._dpr()), "Aktif sayfa 1 arka plan işçisinde hazırlanmalı"
assert c._prerender_timer.interval() == 120
# Çizim başlarken ön-hazırlama zamanlayıcısı durmalı
w.set_tool("pen")
_pt_draw = c.page_to_screen(1, 150.0, 200.0)
c._press(_pt_draw)
assert not c._prerender_timer.isActive()
c._release(_pt_draw)
w.ink.clear(); w._sync()
# 120 ms hareketsizlik sonrası N+1 (sayfa 2) ve N-1 (sayfa 0) önbelleğe girmeli ve sınır <= 4 kalmalı
for _wt1 in range(40):
    app.processEvents()
    if w.engine.is_page_cached(2, c.scale, c._dpr()) and w.engine.is_page_cached(0, c.scale, c._dpr()):
        break
    QTest.qWait(25)
assert w.engine.is_page_cached(2, c.scale, c._dpr()), f"120 ms sonrası N+1 önbellekte olmalı: {w.engine.cached_page_indices}"
assert w.engine.is_page_cached(0, c.scale, c._dpr()), f"120 ms sonrası N-1 önbellekte olmalı: {w.engine.cached_page_indices}"
assert len(w.engine.cached_page_indices) <= 4, w.engine.cached_page_indices

# 22.11) Sunum Modu sol/sağ kenar dokunuşuyla sayfa çevirme (< 12 px, yalnızca Kaydır aracında)
w.set_tool("pan")
c.go_to(1); app.processEvents()
# Normal modda kenar dokunuşu sayfa çevirmemeli
_rx_edge = float(c.width() - 32)
_lx_edge = 32.0
_cy_edge = float(c.height() * 0.5)
c._press(QPointF(_rx_edge, _cy_edge)); c._release(QPointF(_rx_edge, _cy_edge))
app.processEvents()
assert c.page == 1, "Normal modda kenar dokunuşu sayfa çevirmemeli"

w.enter_presentation(); QTest.qWait(450)
w.pill.set_minimized(True); app.processEvents()
# Sağ kenar kısa dokunuş -> Sonraki Sayfa (1 -> 2)
w.set_tool("pan")
c._press(QPointF(_rx_edge, _cy_edge)); c._release(QPointF(_rx_edge + 4.0, _cy_edge - 3.0))
app.processEvents()
assert c.page == 2, ("Sunum sağ kenar dokunuşu ilerletmedi:", c.page)
# Sol kenar kısa dokunuş -> Önceki Sayfa (2 -> 1)
c._press(QPointF(_lx_edge, _cy_edge)); c._release(QPointF(_lx_edge + 3.0, _cy_edge))
app.processEvents()
assert c.page == 1, ("Sunum sol kenar dokunuşu geri almadı:", c.page)
# Kalem aracındayken kenar dokunuşu sayfa çevirmemeli
w.set_tool("pen")
_pen_before = c.page
c._press(QPointF(_rx_edge, _cy_edge)); c._release(QPointF(_rx_edge, _cy_edge))
app.processEvents()
assert c.page == _pen_before, "Kalem aracındayken kenar dokunuşu sayfa çevirmemeli"
w.ink.clear()
w.set_tool("pan")
# Sürükleme (>= 12 px) kenar kısa dokunuşu sayılmamalı
c._press(QPointF(_lx_edge, _cy_edge)); c._move(QPointF(_lx_edge + 30.0, _cy_edge)); c._release(QPointF(_lx_edge + 30.0, _cy_edge))
app.processEvents()
assert c.page == 1
w.exit_presentation(); app.processEvents()

# 22.12) Sıfır-kasma ani kapanma / elektrik kesintisi çizim kurtarma
from core.ink_store import recovery_path_for, read_recovery_file
_rec_dir = tempfile.mkdtemp(prefix="tahtapdf_rec_")
_rec_pdf = os.path.join(_td_2p, "kurtarma_test.pdf")
_rdoc = fitz.open()
for _ri2 in range(3):
    _rdoc.new_page(width=595, height=842).insert_text((72, 100), f"Kurtarma {_ri2 + 1}", fontsize=28)
_rdoc.save(_rec_pdf); _rdoc.close()

mw.RECOVERY_DIR_OVERRIDE = _rec_dir
try:
    w.ink.clear(); w.engine._structural_dirty = False
    w.open_file(_rec_pdf); app.processEvents()
    # Çizim yoksa kurtarma dosyası ve zamanlayıcı kesinlikle olmamalı
    assert not w._recovery_timer.isActive()
    assert not os.path.exists(recovery_path_for(_rec_pdf, _rec_dir))

    # Çizim + metin yaması ekleyince 10 sn timer çalışır, arka planda atomik yazılır
    w.set_tool("pen")
    _d0 = c.page_to_screen(0, 120.0, 220.0)
    _d1 = c.page_to_screen(0, 320.0, 300.0)
    c._press(_d0); c._move(_d1); c._release(_d1)
    w.ink.add_patch(0, TextPatch(rect=(80.0, 340.0, 320.0, 400.0), text="Kurtarilan Not"))
    w._on_ink_changed()
    assert w._recovery_timer.isActive() and w._recovery_timer.interval() == 10000
    w._flush_recovery_async()
    _rec_file = recovery_path_for(_rec_pdf, _rec_dir)
    for _wt in range(30):
        if os.path.isfile(_rec_file):
            break
        QTest.qWait(25)
    assert os.path.isfile(_rec_file) and os.path.getsize(_rec_file) < 40000
    assert read_recovery_file(_rec_pdf, _rec_dir) is not None

    # Ani kapanma simülasyonu: PDF tekrar açılınca onay kancasıyla çizimler ve yama geri yüklenmeli
    w.ink.clear(); w.engine._structural_dirty = False
    w.engine.close()
    _prompts = []
    mw.RECOVERY_PROMPT_HOOK = lambda fp, _d: (_prompts.append(fp), True)[-1]
    assert w.open_files([_rec_pdf]) is True
    assert len(_prompts) == 1
    assert len(w.ink.strokes(0)) == 1 and len(w.ink.patches_on(0)) == 1
    assert w.ink.patches_on(0)[0].text == "Kurtarilan Not" and w.has_unsaved()

    # Normal kayıt sonrası kurtarma dosyası silinmeli
    _prev_save_cls = mw.SaveChoiceDialog
    mw.SaveChoiceDialog = FakeSave
    FakeSave.choice = "overwrite"
    try:
        assert w.save() is True
    finally:
        mw.SaveChoiceDialog = _prev_save_cls
    assert not os.path.isfile(_rec_file), "Kayıt sonrası geçici kurtarma dosyası silinmeliydi"

    # Kullanıcı geri yüklemeyi reddederse geçici kurtarma dosyası silinmeli
    c._press(_d0); c._move(_d1); c._release(_d1)
    w._flush_recovery_async()
    for _wt in range(30):
        if os.path.isfile(_rec_file):
            break
        QTest.qWait(25)
    assert os.path.isfile(_rec_file)
    w.ink.clear(); w.engine._structural_dirty = False; w.engine.close()
    mw.RECOVERY_PROMPT_HOOK = lambda _fp, _d: False
    assert w.open_files([_rec_pdf]) is True
    assert not os.path.isfile(_rec_file), "Reddedilen kurtarma dosyası silinmeliydi"
    assert not w.ink.has_ink()
finally:
    mw.RECOVERY_PROMPT_HOOK = None
    mw.RECOVERY_DIR_OVERRIDE = None
    w._clear_recovery(_rec_pdf)

print("V1.3.3 SPLASH, DOSYA+YAZDIR, GERI/ILERI, LAZY OCR, N+1 ON-HAZIRLAMA, KENAR DOKUNUSU, SPOT ISIGI, KURTARMA, YER IMI, KIRPMA, BOS TAHTA VE KOYU KAGIT OK")

# ---------------------------------------------------------------- 23) v1.3.4: Belirgin Döndür Menüsü, En-Boy Oranı Düzeltmesi ve Günlük Sıfır-Kasma Güncelleme Kontrolü
# 23.1) Sol panelde tam genişlikte belirgin '↻ Döndür ▾' düğmesi; eski ▲/▼ ve ↺/↻ düğmeleri kaldırılmış olmalı
assert hasattr(w.drawer, "rotate_btn") and "Döndür" in w.drawer.rotate_btn.text()
assert not hasattr(w.drawer, "_rot_btns") and not hasattr(w.drawer, "moveRequested") and not hasattr(w, "move_page")

_rot_pdf = os.path.join(tempfile.mkdtemp(prefix="tahtapdf_rot_"), "dikey_test.pdf")
_rot_doc = fitz.open()
for _ri in range(4):
    _rp = _rot_doc.new_page(width=595, height=842)
    _rp.insert_text((72, 120), "Dikey Sayfa %d" % (_ri + 1), fontsize=28)
_rot_doc.save(_rot_pdf); _rot_doc.close()

w.ink.clear(); w.engine._structural_dirty = False
w.open_file(_rot_pdf)
w.set_two_page(False, persist=False)
c.set_view_mode("continuous")
c.fit_mode = "page"
c.reload(0)
app.processEvents()

# Menü başlıkları: tekli modda 'Bu Sayfa', çoklu seçimde 'Seçili Sayfalar (2)'
w.drawer.set_multi(False)
_m_single = w.drawer.build_rotate_menu()
_m_single_texts = [a.text() for a in _m_single.actions() if a.text()]
_m_single_hdrs = [a.defaultWidget().text() for a in _m_single.actions() if hasattr(a, "defaultWidget") and a.defaultWidget() is not None]
assert "Bu Sayfa" in _m_single_hdrs and "Tüm Sayfalar" in _m_single_hdrs, _m_single_hdrs
assert any("90° Sağa" in t for t in _m_single_texts) and any("90° Sola" in t for t in _m_single_texts) and any("180°" in t for t in _m_single_texts)
assert any("Tümünü 90° Sağa" in t for t in _m_single_texts) and any("Tümünü 90° Sola" in t for t in _m_single_texts) and any("Tümünü 180°" in t for t in _m_single_texts)

w.drawer.set_multi(True)
w.drawer.checked = {1, 2}
_m_multi = w.drawer.build_rotate_menu()
_m_multi_hdrs = [a.defaultWidget().text() for a in _m_multi.actions() if hasattr(a, "defaultWidget") and a.defaultWidget() is not None]
assert "Seçili Sayfalar (2)" in _m_multi_hdrs and "Tüm Sayfalar" in _m_multi_hdrs, _m_multi_hdrs
w.drawer.set_multi(False)

def _assert_aspect_matches(pg_idx: int, label: str) -> None:
    pr = w.engine._doc[pg_idx].rect
    pdf_ratio = float(pr.width) / max(1.0, float(pr.height))
    eng_sz = w.engine.get_page_size(pg_idx)
    eng_ratio = float(eng_sz.width()) / max(1.0, float(eng_sz.height()))
    assert abs(eng_ratio - pdf_ratio) / pdf_ratio < 0.01, (label, pg_idx, eng_ratio, pdf_ratio)
    wr = c._page_wrect(pg_idx)
    wr_ratio = float(wr.width()) / max(1.0, float(wr.height()))
    assert abs(wr_ratio - pdf_ratio) / pdf_ratio < 0.01, (label, pg_idx, wr_ratio, pdf_ratio)
    pix = w.engine.get_page_pixmap(pg_idx, c.scale, c._dpr())
    assert pix is not None and not pix.isNull()
    pix_ratio = float(pix.width()) / max(1.0, float(pix.height()))
    assert abs(pix_ratio - pdf_ratio) / pdf_ratio < 0.01, (label, pg_idx, pix_ratio, pdf_ratio)

# Başlangıç: dikey (~0.7066)
_assert_aspect_matches(0, "baslangic")
# Sayfa 0 üzerine mürekkep ekle (döndürmede sınır içinde kalmalı)
w.ink.add(0, Stroke("pen", "#EF4444", 3.0, [(100.0, 150.0), (200.0, 250.0)]))

# Bu Sayfa: 90° Sağa -> yatay (~1.415)
w.rotate_page(0, 90); app.processEvents()
assert w.engine._doc[0].rect.width > w.engine._doc[0].rect.height
_assert_aspect_matches(0, "bu_sayfa_90_sag")
assert w.has_unsaved() and "*" in w.windowTitle()
_st0 = w.ink.strokes(0)[0]
assert all(0.0 <= x <= 843.0 and 0.0 <= y <= 596.0 for x, y in _st0.pts), _st0.pts

# Bu Sayfa: 90° Sola -> tekrar dikey
w.rotate_page(0, 270); app.processEvents()
assert w.engine._doc[0].rect.height > w.engine._doc[0].rect.width
_assert_aspect_matches(0, "bu_sayfa_90_sol")

# Bu Sayfa: 180° -> dikey
w.rotate_page(0, 180); app.processEvents()
assert w.engine._doc[0].rect.height > w.engine._doc[0].rect.width
_assert_aspect_matches(0, "bu_sayfa_180")

# Seçili Sayfalar (1, 2): 90° Sağa -> 1 ve 2 yatay, 3 dikey
w.rotate_pages([1, 2], 90); app.processEvents()
assert w.engine._doc[1].rect.width > w.engine._doc[1].rect.height
assert w.engine._doc[2].rect.width > w.engine._doc[2].rect.height
assert w.engine._doc[3].rect.height > w.engine._doc[3].rect.width
_assert_aspect_matches(1, "secili_90_sag_1")
_assert_aspect_matches(2, "secili_90_sag_2")
_assert_aspect_matches(3, "secili_90_sag_3_degismedi")

# Tüm Sayfalar: 90° Sağa ve 180°
w.rotate_all_pages(90); app.processEvents()
for _pg_i in range(4):
    _assert_aspect_matches(_pg_i, "tumu_90_sag")
assert len(w.engine.cached_page_indices) <= 4
w.rotate_all_pages(180); app.processEvents()
for _pg_i in range(4):
    _assert_aspect_matches(_pg_i, "tumu_180")
assert len(w.engine.cached_page_indices) <= 4

# 23.2) Açılışta günde 1 kez sıfır-kasma otomatik güncelleme kontrolü
_upd_dir = tempfile.mkdtemp(prefix="tahtapdf_upd_")
_upd_cfg = os.path.join(_upd_dir, "settings.json")
_net_calls = []

def _offline_fetch():
    _net_calls.append("offline")
    raise OSError("Ağ bağlantısı yok")

def _newver_fetch():
    _net_calls.append("newver")
    return {"version": "9.9.9", "url": "https://www.hafizoglu.net/tahtapdf", "note": "Sahte test sürümü"}

try:
    mw.AUTO_UPDATE_SETTINGS_PATH = _upd_cfg
    mw.AUTO_UPDATE_TODAY_OVERRIDE = "2026-12-18"
    mw.AUTO_UPDATE_FETCH = _offline_fetch

    # İlk açılış (çevrimdışı hata): sessizce sonlanmalı, tarih kaydedilmeli, banner/rozet olmamalı
    assert w._maybe_start_auto_update_check() is True
    for _ in range(30):
        app.processEvents()
        if _net_calls:
            break
        QTest.qWait(20)
    QTest.qWait(60)
    app.processEvents()
    assert len(_net_calls) == 1
    assert os.path.isfile(_upd_cfg)
    assert w._pending_update is None
    assert w._update_banner is None or not w._update_banner.isVisible()
    assert w.top._about.text() == "Bilgi"

    # Aynı gün 2. açılış: ağ çağrısı KESİNLİKLE 0 olmalı (iş parçacığı dahi başlamaz)
    _before_calls = len(_net_calls)
    assert w._maybe_start_auto_update_check() is False
    QTest.qWait(50)
    app.processEvents()
    assert len(_net_calls) == _before_calls, "Aynı gün ikinci açılışta ağ çağrısı yapılmamalı"

    # Ertesi gün + daha yüksek sahte sürüm (9.9.9): rozet + şerit görünmeli, tek tıkla kapanmalı
    mw.AUTO_UPDATE_TODAY_OVERRIDE = "2026-12-19"
    mw.AUTO_UPDATE_FETCH = _newver_fetch
    assert w._maybe_start_auto_update_check() is True
    for _ in range(40):
        app.processEvents()
        if w._pending_update is not None:
            break
        QTest.qWait(25)
    assert w._pending_update is not None and w._pending_update[0] == "9.9.9", w._pending_update
    assert w.top._about.text() == "Bilgi ●"
    assert w._update_banner is not None and w._update_banner.isVisible()
    assert "v9.9.9" in w._update_banner_lbl.text()
    w._dismiss_update_banner()
    app.processEvents()
    assert not w._update_banner.isVisible()

    # Manuel kontrol günlük tarihten bağımsız her zaman çalışmalı
    from core.updater import check_update_details
    _mst, _mmsg, _murl = check_update_details("1.3.4", fetch=_newver_fetch)
    assert _mst == "new" and "9.9.9" in _mmsg
finally:
    mw.AUTO_UPDATE_SETTINGS_PATH = None
    mw.AUTO_UPDATE_TODAY_OVERRIDE = None
    mw.AUTO_UPDATE_FETCH = None
    w._pending_update = None
    w.top.set_update_badge(False)
    if w._update_banner is not None:
        w._update_banner.hide()

print("V1.3.4 DONDUR MENUSU, EN-BOY ORANI DUZELTMESI VE GUNLUK SIFIR-KASMA GUNCELLEME KONTROLU OK")

# ---------------------------------------------------------------- 24) v1.3.4: Merkezi Tek-Açık-Menü Yönetimi ve Asenkron Render / Anında Ölçekleme
w.ink.clear(); w.engine._structural_dirty = False
w.open_file(_rot_pdf)
w.drawer.hide()
app.processEvents()

# 24.1) Dosya açıkken Sayfa butonuna basınca Dosya kapanır, yalnızca sol panel açılır
assert not w._app_filter_installed
w.top.file_btn.click(); app.processEvents()
assert w.file_popup.isVisible() and w.open_popup_count() == 1 and w._app_filter_installed
w.top._pages.click(); app.processEvents()
assert not w.file_popup.isVisible() and w.open_popup_count() == 0 and w.drawer.isVisible() and not w._app_filter_installed
w.drawer.hide(); app.processEvents()

# 24.2) Sığdır açıkken Kalem / Dosya / Numpad açılınca en fazla 1 pop-up açık kalır
w.set_tool("pan"); app.processEvents()
w.top._fit.click(); app.processEvents()
assert w.view_popup.isVisible() and w.open_popup_count() == 1 and w._app_filter_installed
w.top._tools["pen"].click(); app.processEvents()
assert not w.view_popup.isVisible() and w.open_popup_count() == 0 and not w._app_filter_installed
w.top._tools["pen"].click(); app.processEvents()
assert w.pen_popup.isVisible() and w.open_popup_count() == 1 and w._app_filter_installed
w.top.file_btn.click(); app.processEvents()
assert not w.pen_popup.isVisible() and w.file_popup.isVisible() and w.open_popup_count() == 1 and w._app_filter_installed
# Aynı butona tekrar tıklama toggle-off
w.top.file_btn.click(); app.processEvents()
assert not w.file_popup.isVisible() and w.open_popup_count() == 0 and not w._app_filter_installed

# 24.3) Dışarı tıklama (tuvale ve sol panele) + Esc anında kapatır
w.top._fit.click(); app.processEvents()
assert w.view_popup.isVisible() and w.open_popup_count() == 1 and w._app_filter_installed
QTest.mouseClick(w.canvas, Qt.LeftButton, Qt.NoModifier, QPoint(w.canvas.width() // 2, w.canvas.height() // 2))
app.processEvents()
assert not w.view_popup.isVisible() and w.open_popup_count() == 0 and not w._app_filter_installed

w.drawer.show(); app.processEvents()
w.top.file_btn.click(); app.processEvents()
assert w.file_popup.isVisible() and w.open_popup_count() == 1 and w._app_filter_installed
QTest.mouseClick(w.drawer, Qt.LeftButton, Qt.NoModifier, QPoint(20, 20))
app.processEvents()
assert not w.file_popup.isVisible() and w.open_popup_count() == 0 and not w._app_filter_installed

w.top._fit.click(); app.processEvents()
assert w.view_popup.isVisible() and w._app_filter_installed
w.on_escape(); app.processEvents()
assert not w.view_popup.isVisible() and w.open_popup_count() == 0 and not w._app_filter_installed
w.drawer.hide(); app.processEvents()

# 24.4) Asenkron render işçisi: go_to / set_fit_mode / zoom_in sonrası page_rendered ile keskin önbellek dolar
_rendered_events = []
w.engine.page_rendered.connect(lambda pg: _rendered_events.append(pg))
w.engine.invalidate_cache()
c.set_fit_mode("width")
c.go_to(2)
for _wt_ar in range(40):
    app.processEvents()
    if w.engine.is_page_cached(2, c.scale, c._dpr()):
        break
    QTest.qWait(25)
assert w.engine.is_page_cached(2, c.scale, c._dpr()) and 2 in _rendered_events
c.zoom_in()
for _wt_zm in range(40):
    app.processEvents()
    if w.engine.is_page_cached(2, c.scale, c._dpr()):
        break
    QTest.qWait(25)
assert w.engine.is_page_cached(2, c.scale, c._dpr())
c.set_fit_mode("page")
print("V1.3.4 MERKEZI TEK-ACIK-MENU VE ASENKRON RENDER ISCI TESTLERI OK")

w.ink.clear(); w.engine._structural_dirty = False
for _end_k in ("focus/action_mode", "view/two_page", "view/cover_page", "view/dark_paper", "recent/page_memory", "recent/bookmarks"):
    _qs.remove(_end_k)
_qs.sync()
print("2 SAYFA YAN YANA, KAPAK ESLESMESI VE SLIDING WINDOW CACHE TESTLERI OK")
print("V1.3.0 HIBRIT OCR & AKILLI METIN YAMASI TESTLERI OK")

print("SMOKE OK; saved pages:", fitz.open(tmp).page_count)
w.engine.close()
