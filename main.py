# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF başlatıcı — Linux xcb + High-DPI + küresel çökme kalkanı + vendor yolu + görev çubuğu kimliği."""
from __future__ import annotations

import datetime
import os
import sys
import tempfile
import threading
import time
import traceback
from typing import Callable, Optional

_STARTUP_T0 = time.perf_counter()

# Pardus (Wayland/X11): yalnızca Linux'ta xcb zorla. Windows'ta dokunulmaz.
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def resolve_error_log_path() -> str:
    """Yazılabilir UTF-8 hata günlük yolunu döndürür (öncelik: <proje>/logs/tahtapdf_error.log)."""
    candidates = [
        os.path.join(APP_DIR, "logs"),
        os.path.join(os.path.expanduser("~"), ".local", "share", "tahtapdf", "logs"),
        os.path.join(tempfile.gettempdir(), "tahtapdf_logs"),
    ]
    for d in candidates:
        try:
            os.makedirs(d, exist_ok=True)
            test_file = os.path.join(d, "tahtapdf_error.log")
            with open(test_file, "a", encoding="utf-8"):
                pass
            return test_file
        except OSError:
            continue
    return os.path.join(tempfile.gettempdir(), "tahtapdf_error.log")


ERROR_LOG_PATH = resolve_error_log_path()

# pythonw.exe (konsolsuz) altında stdout/stderr None olduğunda güvenli UTF-8 akışı bağla.
if sys.stderr is None or sys.stdout is None:
    try:
        _stream_log = open(ERROR_LOG_PATH, "a", encoding="utf-8", errors="replace", buffering=1)
        if sys.stdout is None:
            sys.stdout = _stream_log
        if sys.stderr is None:
            sys.stderr = _stream_log
    except OSError:
        pass

# vendor/ ve vendor_qt/ yalnızca Linux içindir; sistemde PyQt5 yoksa gömülü vendor_qt devreye girer.
if sys.platform.startswith("linux"):
    for _p in (os.path.join(APP_DIR, "vendor"), "/opt/tahtapdf/vendor"):
        if os.path.isdir(_p) and _p not in sys.path:
            sys.path.insert(0, _p)
    try:
        import importlib.util as _ilu
        _has_sys_pyqt = _ilu.find_spec("PyQt5.QtWidgets") is not None
    except Exception:
        _has_sys_pyqt = False
    if not _has_sys_pyqt:
        for _vq in (
            os.path.join(APP_DIR, "vendor_qt"),
            "/opt/tahtapdf/vendor_qt",
            os.path.join(APP_DIR, "vendor_pyqt5_linux"),
        ):
            if os.path.isdir(os.path.join(_vq, "PyQt5")):
                _qt_lib = os.path.join(_vq, "PyQt5", "Qt5", "lib")
                _xcb_lib = os.path.join(_vq, "xcb_libs")
                _cur_ld = os.environ.get("LD_LIBRARY_PATH", "")
                if _xcb_lib not in _cur_ld and os.environ.get("_TAHTAPDF_LD_SET") != "1":
                    _parts = [p for p in (_cur_ld, _qt_lib, _xcb_lib) if p]
                    os.environ["LD_LIBRARY_PATH"] = ":".join(_parts)
                    os.environ["_TAHTAPDF_LD_SET"] = "1"
                    try:
                        os.execv(sys.executable, [sys.executable] + sys.argv)
                    except OSError:
                        pass
                if _vq not in sys.path:
                    sys.path.insert(0, _vq)
                _plat_dir = os.path.join(_vq, "PyQt5", "Qt5", "plugins", "platforms")
                _plug_dir = os.path.join(_vq, "PyQt5", "Qt5", "plugins")
                if os.path.isdir(_plat_dir):
                    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", _plat_dir)
                if os.path.isdir(_plug_dir):
                    os.environ.setdefault("QT_PLUGIN_PATH", _plug_dir)
                break
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)


def log_exception_to_disk(exc_type, exc_value, exc_tb, context: str = "uncaught") -> str:
    """Yakalanmayan Python hatasını logs/tahtapdf_error.log dosyasına UTF-8 olarak yazar."""
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    entry = f"\n[{ts}] ({context}) {exc_type.__name__}: {exc_value}\n{formatted}\n"
    try:
        with open(ERROR_LOG_PATH, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(entry)
    except OSError:
        pass
    return ERROR_LOG_PATH


def install_crash_shield(win_getter: Optional[Callable[[], object]] = None) -> None:
    """
    PyQt5 event/slot içindeki yakalanmamış Python istisnalarının C++ qFatal() -> abort()
    çağırarak uygulamayı aniden kapatmasını %100 engeller.
    """
    def _excepthook(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        log_exception_to_disk(exc_type, exc_value, exc_tb, context="qt/main")
        if win_getter is not None:
            try:
                from PyQt5.QtCore import QTimer
                win = win_getter()
                if win is not None and hasattr(win, "toast"):
                    QTimer.singleShot(
                        0,
                        lambda: win.toast.show_text(
                            "İşlem sırasında bir hata önlendi (ayrıntılar günlüğe kaydedildi)", 3000
                        ),
                    )
            except Exception:
                pass

    def _thread_excepthook(args) -> None:
        log_exception_to_disk(args.exc_type, args.exc_value, args.exc_traceback, context="thread")

    sys.excepthook = _excepthook
    if hasattr(threading, "excepthook"):
        threading.excepthook = _thread_excepthook


from PyQt5.QtCore import Qt, QTimer  # noqa: E402
from PyQt5.QtGui import QGuiApplication  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

APP_USER_MODEL_ID = "net.hafizoglu.tahtapdf.1"


def bring_to_front(win) -> None:
    """Windows ön plan kilidi yüzünden pencere terminalin ARKASINDA açılabilir; öne al."""
    win.raise_()
    win.activateWindow()
    if sys.platform == "win32":
        try:
            import ctypes
            hwnd = int(win.winId())
            u = ctypes.windll.user32
            flags = 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
            u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)  # HWND_TOPMOST (geçici)
            u.SetWindowPos(hwnd, -2, 0, 0, 0, 0, flags)  # HWND_NOTOPMOST
            u.SetForegroundWindow(hwnd)
        except Exception:
            pass


def main() -> int:
    win_ref = {"win": None}
    install_crash_shield(lambda: win_ref["win"])

    # Windows görev çubuğu: python.exe logosu yerine TahtaPDF kimliği (QApplication'dan ÖNCE).
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass

    # High-DPI öznitelikleri ve kesirli ölçek (PassThrough: %125->1.25x, %150->1.5x) QApplication'dan ÖNCE ayarlanmalıdır.
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    if hasattr(QGuiApplication, "setHighDpiScaleFactorRoundingPolicy") and hasattr(
        Qt, "HighDpiScaleFactorRoundingPolicy"
    ):
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    app = QApplication(sys.argv)
    # Pardus panel eşleşmesi: WM_CLASS=tahtapdf ve tahtapdf.desktop
    app.setApplicationName("tahtapdf")
    app.setApplicationDisplayName("TahtaPDF")
    app.setOrganizationName("Hafizoglu")
    app.setOrganizationDomain("hafizoglu.net")
    QGuiApplication.setDesktopFileName("tahtapdf")

    from core import APP_VERSION
    from ui.icons import app_icon
    from ui.theme import APP_STYLESHEET
    from ui.main_window import MainWindow

    icon = app_icon()
    app.setWindowIcon(icon)
    app.setStyleSheet(APP_STYLESHEET)
    win = MainWindow()
    win_ref["win"] = win
    win.show()
    win.showMaximized()

    def _report_startup_ms() -> None:
        elapsed_ms = (time.perf_counter() - _STARTUP_T0) * 1000.0
        try:
            if sys.stdout is not None:
                print(f"[TahtaPDF v{APP_VERSION}] Açılış süresi: {elapsed_ms:.1f} ms", flush=True)
        except OSError:
            pass

    QTimer.singleShot(0, _report_startup_ms)
    bring_to_front(win)
    QTimer.singleShot(300, lambda: bring_to_front(win))

    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        path = os.path.abspath(sys.argv[1])
        QTimer.singleShot(0, lambda: win.open_file(path))
    if sys.platform.startswith("linux"):
        QTimer.singleShot(200, win.maybe_show_first_run_setup)

    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
