# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""GERÇEK Windows arayüzü (qwindows) testi: offscreen KULLANMAZ.
python tests/gui_real_test.py   -> pencereyi açar, sunum akışını ve tıklama isabetini doğrular."""
from __future__ import annotations

import faulthandler
import os
import sys
import tempfile

faulthandler.dump_traceback_later(90, exit=True)
os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fitz
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QToolButton, QPushButton

app = QApplication(sys.argv)
assert app.platformName() == "windows", app.platformName()
from ui.main_window import MainWindow
from ui.theme import APP_STYLESHEET

app.setStyleSheet(APP_STYLESHEET)
d = fitz.open()
for i in range(5):
    d.new_page(width=595, height=842).insert_text((72, 100), "Sayfa %d" % (i + 1), fontsize=40)
pdf = os.path.join(tempfile.mkdtemp(), "g.pdf")
d.save(pdf)
d.close()

w = MainWindow()
w.show(); w.showMaximized(); w.raise_(); w.activateWindow()
QTest.qWait(500)
assert w.isVisible()
w.open_file(pdf)
QTest.qWait(300)

QTest.mouseClick(w.top._present, Qt.LeftButton)
QTest.qWait(600)
assert w.presenting and w.isFullScreen() and w.pill.isVisible()
bad = []
for b in w.pill.findChildren((QToolButton, QPushButton)):
    if not b.isVisible():
        continue
    hit = w.stage.childAt(b.mapTo(w.stage, b.rect().center()))
    if hit is not b:
        bad.append((b.text(), hit))
assert not bad, "pill butonlarını örten katman: %r" % bad
assert w.stage.rect().adjusted(20, 20, -20, -20).contains(w.pill.geometry())
p0 = w.canvas.page
QTest.mouseClick(w.pill.page_btn.parent().findChildren(QToolButton)[2], Qt.LeftButton)  # etkileşim denemesi
w.pill.nextClicked.emit(); QTest.qWait(100)
assert w.canvas.page == p0 + 1
QTest.mouseClick(w.pill.finish_btn, Qt.LeftButton)
QTest.qWait(500)
assert not w.presenting and not w.isFullScreen() and w.top.isVisible()
QTest.mouseClick(w.top.page_btn, Qt.LeftButton)
QTest.qWait(100)
assert w.numpad.isVisible()
w.numpad.close()
print("GERCEK GUI TESTI OK; pencere:", w.geometry(), flush=True)
