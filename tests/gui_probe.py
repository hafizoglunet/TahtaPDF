# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
import os, sys, faulthandler
faulthandler.enable()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication
QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
app = QApplication(sys.argv)
print("platform:", app.platformName(), flush=True)
from ui.theme import APP_STYLESHEET
from ui.main_window import MainWindow
app.setStyleSheet(APP_STYLESHEET)
win = MainWindow()
print("constructed", flush=True)
win.showMaximized()
print("shown", flush=True)
def rep():
    print("visible", win.isVisible(), "geom", win.geometry(), "winId", int(win.winId()), "screens", [s.geometry() for s in app.screens()], flush=True)
QTimer.singleShot(1500, rep)
QTimer.singleShot(3000, app.quit)
app.exec_()
print("exited", flush=True)
