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
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

# Alt süreç PDF render işçisi (--render-worker): PyQt5 yüklemeden ve stdout'a dokunmadan doğrudan çalışır.
if len(sys.argv) >= 2 and sys.argv[1] == "--render-worker":
    if sys.platform.startswith("linux"):
        for _vp in (os.path.join(APP_DIR, "vendor"), "/opt/tahtapdf/vendor"):
            if os.path.isdir(_vp) and _vp not in sys.path:
                sys.path.insert(0, _vp)
    from core.render_worker import main as _render_worker_main
    raise SystemExit(_render_worker_main())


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


from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer  # noqa: E402
from PyQt5.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen  # noqa: E402
from PyQt5.QtWidgets import QApplication, QWidget  # noqa: E402

APP_USER_MODEL_ID = "net.hafizoglu.tahtapdf.1"


class StartupSplash(QWidget):
    """Pardus ETAP / GNOME açılışındaki siyah pencereyi önleyen hafif, çerçevesiz karşılama ekranı."""

    def __init__(self, status_text: str = "TahtaPDF — Belge Açılıyor...", version: str = "") -> None:
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setFixedSize(440, 210)
        self._status = status_text
        if not version:
            try:
                from core import APP_VERSION
                version = APP_VERSION
            except Exception:
                version = ""
        self._version = version
        self._center_on_screen()

    def _center_on_screen(self) -> None:
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            ag = scr.availableGeometry()
            self.move(ag.x() + (ag.width() - self.width()) // 2, ag.y() + (ag.height() - self.height()) // 2)

    def set_status(self, text: str) -> None:
        self._status = text
        self.repaint()

    @property
    def status_text(self) -> str:
        return self._status

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())

        # Koyu arduvaz zemin + zümrüt/teal vurgu geçişi
        bg = QLinearGradient(0.0, 0.0, w, h)
        bg.setColorAt(0.0, QColor("#0F172A"))
        bg.setColorAt(1.0, QColor("#0B2532"))
        p.fillRect(self.rect(), bg)

        # Dış çerçeve
        p.setPen(QPen(QColor("#14B8A6"), 2.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(2.0, 2.0, w - 4.0, h - 4.0), 14.0, 14.0)

        # Sol zümrüt/teal vektör rozeti
        badge_r = QRectF(30.0, 52.0, 74.0, 74.0)
        grad = QLinearGradient(badge_r.topLeft(), badge_r.bottomRight())
        grad.setColorAt(0.0, QColor("#10B981"))
        grad.setColorAt(1.0, QColor("#0D9488"))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(badge_r, 18.0, 18.0)

        # Rozet içi stilize sayfa + kalem çizgisi
        p.setPen(QPen(QColor("#FFFFFF"), 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(47.0, 66.0, 32.0, 44.0), 4.0, 4.0)
        p.drawLine(QPointF(54.0, 79.0), QPointF(71.0, 79.0))
        p.drawLine(QPointF(54.0, 89.0), QPointF(68.0, 89.0))
        path = QPainterPath()
        path.moveTo(64.0, 102.0)
        path.lineTo(86.0, 80.0)
        p.setPen(QPen(QColor("#A7F3D0"), 3.6, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)

        # Başlık + sürüm rozeti + durum satırı
        f_title = QFont("DejaVu Sans", 22)
        f_title.setBold(True)
        p.setFont(f_title)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(122.0, 48.0, w - 140.0, 40.0), Qt.AlignLeft | Qt.AlignVCenter, "TahtaPDF")

        if self._version:
            f_ver = QFont("DejaVu Sans", 10)
            f_ver.setBold(True)
            p.setFont(f_ver)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 184, 166, 48))
            ver_r = QRectF(122.0, 92.0, 68.0, 24.0)
            p.drawRoundedRect(ver_r, 8.0, 8.0)
            p.setPen(QColor("#5EEAD4"))
            p.drawText(ver_r, Qt.AlignCenter, f"v{self._version}")

        f_sub = QFont("DejaVu Sans", 11)
        p.setFont(f_sub)
        p.setPen(QColor("#CBD5E1"))
        p.drawText(QRectF(30.0, 146.0, w - 60.0, 28.0), Qt.AlignLeft | Qt.AlignVCenter, self._status)

        # Alt ince zümrüt ilerleme şeridi
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1E293B"))
        p.drawRoundedRect(QRectF(30.0, 180.0, w - 60.0, 6.0), 3.0, 3.0)
        bar_g = QLinearGradient(30.0, 0.0, w - 30.0, 0.0)
        bar_g.setColorAt(0.0, QColor("#10B981"))
        bar_g.setColorAt(1.0, QColor("#14B8A6"))
        p.setBrush(bar_g)
        p.drawRoundedRect(QRectF(30.0, 180.0, (w - 60.0) * 0.68, 6.0), 3.0, 3.0)
        p.end()


def create_startup_splash(status_text: str = "TahtaPDF — Belge Açılıyor...") -> StartupSplash:
    """Testler ve başlatıcı için hafif karşılama ekranı oluşturur."""
    return StartupSplash(status_text=status_text)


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
    # Yerel sistem yazı tipini QSS universal selector yerine tek seferde ata (Linux fontconfig yükünü keser)
    _default_font = QFont("Noto Sans" if sys.platform.startswith("linux") else "Segoe UI", 10)
    app.setFont(_default_font)
    # Pardus panel eşleşmesi: WM_CLASS=tahtapdf ve tahtapdf.desktop
    app.setApplicationName("tahtapdf")
    app.setApplicationDisplayName("TahtaPDF")
    app.setOrganizationName("Hafizoglu")
    app.setOrganizationDomain("hafizoglu.net")
    QGuiApplication.setDesktopFileName("tahtapdf")

    cli_file = os.path.abspath(sys.argv[1]) if (len(sys.argv) > 1 and os.path.isfile(sys.argv[1])) else ""
    splash_msg = (
        f"TahtaPDF — Belge Açılıyor: {os.path.basename(cli_file)}"
        if cli_file
        else "TahtaPDF — Belge Açılıyor..."
    )
    splash = create_startup_splash(splash_msg)
    splash.show()
    splash.repaint()
    app.processEvents()

    from core import APP_VERSION
    from ui.icons import app_icon
    from ui.theme import APP_STYLESHEET
    from ui.main_window import MainWindow

    icon = app_icon()
    app.setWindowIcon(icon)
    app.setStyleSheet(APP_STYLESHEET)
    win = MainWindow(skip_welcome_refresh=bool(cli_file))
    win_ref["win"] = win

    # Pencereyi açılış öncesi gerçek ekran boyutuna ayarla (1280x800 -> 1920x1080 çift render'ı %100 önle)
    _scr = QGuiApplication.primaryScreen()
    if _scr is not None:
        _ag = _scr.availableGeometry()
        if _ag.width() >= 640 and _ag.height() >= 480:
            win.setGeometry(_ag)

    # Komut satırından belge geldiyse ana pencereyi göstermeden önce gerçek ekran ölçüsünde hazırla
    if cli_file:
        splash.set_status(f"Belge hazırlanıyor: {os.path.basename(cli_file)}")
        app.processEvents()
        win.open_file(cli_file)
        app.processEvents()

    win.showMaximized()
    app.processEvents()
    splash.close()
    splash.deleteLater()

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

    if sys.platform.startswith("linux"):
        QTimer.singleShot(200, win.maybe_show_first_run_setup)

    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
