# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF - Ana pencere: kısayollar, overlay yerleşimi, mod yönetimi, dosya/kayıt akışı."""
from __future__ import annotations

import os
import sys
import threading
from typing import Optional, Sequence, Tuple

from PyQt5.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSettings, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
                             QMessageBox, QPushButton, QShortcut, QVBoxLayout, QWidget)

from core import APP_NAME, APP_VERSION
from core.ink_store import (
    InkStore,
    TextPatch,
    read_recovery_file,
    recovery_path_for,
    remove_recovery_file,
    write_recovery_snapshot_atomic,
)
from core.pdf_engine import PdfEngine
from core.recent_and_usb import RecentStore
from ui.canvas_view import CanvasView, WelcomePanel
from ui.icons import app_icon
from ui.page_drawer import (
    DRAWER_DEFAULT_W,
    DRAWER_MAX_W,
    DRAWER_MIN_W,
    DRAWER_W,
    DRAWER_WIDTH_KEY,
    SPLITTER_HANDLE_W,
    DrawerSplitter,
    PageDrawer,
)
from ui.theme import PEN_COLORS
from ui.top_bar import TopBar


LINK_DIALOG_HOOK = None
SaveChoiceDialog = None  # test kancası; None ise ui.dialogs.SaveChoiceDialog gecikmeli yüklenir
PRINT_DIALOG_HOOK = None  # test kancası; None ise QPrintDialog açılır
RECOVERY_PROMPT_HOOK = None  # test kancası: fn(file_path, rec_data) -> bool
RECOVERY_DIR_OVERRIDE: Optional[str] = None
RECOVERY_DEBOUNCE_MS = 10000
AUTO_UPDATE_DELAY_MS = 3500
AUTO_UPDATE_FETCH = None  # test kancası; None ise core.updater.fetch_json (timeout=3 sn)
AUTO_UPDATE_SETTINGS_PATH: Optional[str] = None
AUTO_UPDATE_TODAY_OVERRIDE: Optional[str] = None

ERASER_SIZES = {"normal": 20.0, "wide": 44.0}
_FIRST_RUN_SETTINGS_KEY = "first_run_setup_done"
_PEN_VALID_TYPES = {
    "pen": ("round", "calligraphy", "fountain", "brush", "dashed", "laser", "line", "arrow", "rect"),
    "highlighter": ("highlighter_flat", "highlighter_round"),
}
_PEN_DEFAULTS = {
    "pen": {"type": "round", "color": "#EF4444", "width": 3.0},
    "highlighter": {"type": "highlighter_flat", "color": "#FACC15", "width": 24.0},
}


def _load_pen_cfg(mode: str) -> dict:
    s = QSettings("Hafizoglu", "TahtaPDF")
    d = _PEN_DEFAULTS[mode]
    typ = str(s.value("%s/type" % mode, d["type"]))
    col = str(s.value("%s/color" % mode, d["color"]))
    try:
        wd = float(s.value("%s/width" % mode, d["width"]))
    except (TypeError, ValueError):
        wd = d["width"]
    if typ not in _PEN_VALID_TYPES[mode]:
        typ = d["type"]
    if not (col.startswith("#") and len(col) == 7):
        col = d["color"]
    return {"type": typ, "color": col, "width": wd}


def _save_pen_cfg(mode: str, cfg: dict) -> None:
    s = QSettings("Hafizoglu", "TahtaPDF")
    for k in ("type", "color", "width"):
        s.setValue("%s/%s" % (mode, k), cfg[k])
    s.sync()


class Stage(QWidget):
    """Tuval + tüm pencere içi üst katmanların (pill, numpad, çekmece, toast) ortak kabı."""
    resized = pyqtSignal()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.resized.emit()


class Toast(QLabel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)  # tıklamaları yutmaz
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(self.hide)
        self.hide()

    def show_text(self, text: str, ms: int = 2400) -> None:
        self.setText(text)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._t.start(ms)

    def reposition(self) -> None:
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 40)


class _PopupHideWatcher(QObject):
    """Pop-up gizlendiğinde global event filter durumunu senkronize eden hafif izleyici."""

    def __init__(self, on_hide, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._on_hide = on_hide

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Hide:
            self._on_hide()
        return False


class MainWindow(QMainWindow):
    autoUpdateFound = pyqtSignal(str, str, str)

    def __init__(self, skip_welcome_refresh: bool = False) -> None:
        super().__init__()
        self._ready = False      # __init__ bitmeden resizeEvent/_ensure_pill çalışmasın
        self._ensuring = False   # _ensure_pill yeniden girişi (sonsuz resize döngüsü) koruması
        self.engine = PdfEngine(self)
        self.ink = InkStore()
        self.tool = "pan"
        self.color = "red"
        self.presenting = False
        self._was_maximized = True
        self.setAcceptDrops(True)
        self.setWindowIcon(app_icon())
        self.resize(1280, 800)
        self._update_title()

        central = QWidget(self)
        v = QVBoxLayout(central)
        self._central_layout = v
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.top = TopBar(central)
        self.splitter = DrawerSplitter(Qt.Horizontal, central)
        self.drawer = PageDrawer(self.splitter, self.engine)
        self.stage = Stage(self.splitter)
        self.stage.setMinimumWidth(320)
        self.splitter.addWidget(self.drawer)
        self.splitter.addWidget(self.stage)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        v.addWidget(self.top)
        v.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        self.canvas = CanvasView(self.engine, self.ink, self.stage)
        self.canvas.pen_cfg = _load_pen_cfg("pen")
        self.canvas.hl_cfg = _load_pen_cfg("highlighter")
        self.toast = Toast(self.stage)
        # Görünmez ikincil katmanlar (sunum hapı, ayar kutuları, perde, odak çubuğu, numpad)
        # ilk açılışta ana pencerenin anında gelmesi için yalnızca ihtiyaç anında oluşturulur.
        self._pill = None
        self._pen_popup = None
        self._numpad = None
        self._focus_bar = None
        self._curtain = None
        self._eraser_popup = None
        self._view_popup = None
        self._focus_popup = None
        self._selection_bar = None
        self._file_popup = None
        self._spotlight = None
        self._whiteboard = None
        self._update_banner: Optional[QFrame] = None
        self._update_banner_lbl: Optional[QLabel] = None
        self._pending_update: Optional[Tuple[str, str, str]] = None
        self._update_banner_dismissed = False
        self._auto_update_scheduled = False
        self._auto_update_timer = QTimer(self)
        self._auto_update_timer.setSingleShot(True)
        self._auto_update_timer.timeout.connect(self._maybe_start_auto_update_check)
        self.autoUpdateFound.connect(self._on_auto_update_found)
        self._detected_focus_target: Optional[dict] = None
        self.drawer.ink_painter = self._paint_thumb_ink
        self.recent = RecentStore()
        self._page_mem_timer = QTimer(self)
        self._page_mem_timer.setSingleShot(True)
        self._page_mem_timer.setInterval(2000)
        self._page_mem_timer.timeout.connect(self.recent.flush)
        self._recovery_timer = QTimer(self)
        self._recovery_timer.setSingleShot(True)
        self._recovery_timer.setInterval(RECOVERY_DEBOUNCE_MS)
        self._recovery_timer.timeout.connect(self._flush_recovery_async)
        self.welcome = WelcomePanel(self.stage, self.recent)
        self.welcome.openFile.connect(self.open_file)
        self.welcome.openDialog.connect(self.open_dialog)
        self.welcome.browseRequested.connect(self.open_dialog)
        _qs = QSettings("Hafizoglu", "TahtaPDF")
        try:
            raw_dw = int(_qs.value(DRAWER_WIDTH_KEY, DRAWER_DEFAULT_W))
        except (TypeError, ValueError):
            raw_dw = DRAWER_DEFAULT_W
        self._drawer_width = max(DRAWER_MIN_W, min(DRAWER_MAX_W, raw_dw))
        self._restoring_drawer = False
        self._in_win_resize = False
        self._drawer_open_before_present = False
        self.splitter.splitterMoved.connect(self._on_splitter_moved)
        self.drawer.widthChanged.connect(self._on_drawer_width_changed)
        self.drawer.shown.connect(self._on_drawer_shown)
        self.drawer.hidden.connect(self._on_drawer_hidden)
        self.focus_action_mode = str(_qs.value("focus/action_mode", "ask"))
        if self.focus_action_mode not in ("ask", "zoom", "capture", "patch"):
            self.focus_action_mode = "ask"
        self.canvas.eraser_px = ERASER_SIZES.get(str(_qs.value("eraser/size", "normal")), 20.0)
        self.canvas.warm_paper = str(_qs.value("view/warm_paper", "false")).lower() in ("true", "1")
        self.canvas.dark_paper = str(_qs.value("view/dark_paper", "false")).lower() in ("true", "1")
        self.canvas.two_page = str(_qs.value("view/two_page", "false")).lower() in ("true", "1")
        self.canvas.cover_page = str(_qs.value("view/cover_page", "false")).lower() in ("true", "1")
        saved_extra = str(_qs.value("pen/extra_color", "#0F172A"))
        self.extra_pen_color = saved_extra if (saved_extra.startswith("#") and len(saved_extra) == 7) else "#0F172A"
        if self.canvas.pen_cfg["color"].upper() not in ("#EF4444", "#38BDF8", "#FACC15"):
            self.extra_pen_color = self.canvas.pen_cfg["color"]
        self.stage.resized.connect(self._layout_overlays)

        t = self.top
        t.fileMenuClicked.connect(lambda: self.toggle_file_popup(self.top.file_btn))
        t.openClicked.connect(self.open_dialog)
        t.saveClicked.connect(self.save)
        t.pagesClicked.connect(self.toggle_drawer)
        t.prevClicked.connect(lambda: (self.close_all_popups(), self.canvas.prev_page()))
        t.nextClicked.connect(lambda: (self.close_all_popups(), self.canvas.next_page()))
        t.pageNumClicked.connect(lambda: self.open_numpad(self.top.page_btn))
        t.fitClicked.connect(lambda: self.toggle_view_popup(self.top._fit))
        t.zoomInClicked.connect(lambda: (self.close_all_popups(), self.canvas.zoom_in()))
        t.zoomOutClicked.connect(lambda: (self.close_all_popups(), self.canvas.zoom_out()))
        t.twoPageClicked.connect(lambda: (self.close_all_popups(), self.toggle_two_page()))
        t.curtainClicked.connect(self.toggle_curtain)
        t.spotlightClicked.connect(self.toggle_spotlight)
        t.toolSelected.connect(lambda k: self.on_tool_tap(k, self.top._tools.get(k)))
        t.colorSelected.connect(self.set_color)
        t.undoClicked.connect(lambda: (self.close_all_popups(), self.undo()))
        t.redoClicked.connect(lambda: (self.close_all_popups(), self.redo()))
        t.focusClicked.connect(lambda: self.on_focus(self.top.focus_btn))
        t.blankClicked.connect(lambda: (self.close_all_popups(), self.add_blank_page()))
        t.whiteboardClicked.connect(self.toggle_whiteboard)
        t.presentClicked.connect(self.toggle_presentation)
        t.aboutClicked.connect(self._open_about_dialog)

        c = self.canvas
        c.pageChanged.connect(self._on_page_changed)
        c.touched.connect(self._hide_popups)   # tuvale dokunulunca ayar kutuları kapanır
        c.openRequested.connect(self.open_dialog)
        c.focusChanged.connect(self._on_focus_changed)
        c.fitChanged.connect(lambda m: self.top.set_fit_icon(m == "width"))
        c.twoPageChanged.connect(lambda _on: self._sync())
        c.coverPageChanged.connect(lambda _on: self._sync())
        c.inkChanged.connect(self._on_ink_changed)
        c.regionSelected.connect(self._on_region_selected)
        c.patchTapped.connect(self._on_patch_tapped)
        c.tapAtPagePoint.connect(self._on_canvas_tap)

        d = self.drawer
        d.pageSelected.connect(self.canvas.go_to)
        d.closeRequested.connect(self.drawer.hide)
        d.deleteRequested.connect(self.delete_page)
        d.rotateRequested.connect(self.rotate_page)
        d.rotatePagesRequested.connect(self.rotate_pages)
        d.rotateAllRequested.connect(self.rotate_all_pages)
        d.deleteManyRequested.connect(self.delete_pages_many)
        d.blankRequested.connect(self.add_blank_page)
        d.pdfRequested.connect(self.add_pdf)
        d.rangeRequested.connect(self.select_range)
        d.bookmarkToggled.connect(self.toggle_bookmark)

        def sc(keys, fn):
            for k in keys:
                s = QShortcut(QKeySequence(k), self)
                s.setContext(Qt.WindowShortcut)
                s.activated.connect(fn)

        sc(["F5"], self.toggle_presentation)
        sc(["Esc"], self.on_escape)
        sc(["Right", "Down", "PgDown", "Space"], lambda: self._nav(1))
        sc(["Left", "Up", "PgUp"], lambda: self._nav(-1))
        sc(["Ctrl+O"], self.open_dialog)
        sc(["Ctrl+S"], self.save)
        sc(["Ctrl+P"], self.print_document)
        sc(["Ctrl+Z"], self.undo)
        sc(["Ctrl+Y", "Ctrl+Shift+Z"], self.redo)
        sc(["Ctrl++", "Ctrl+="], self.canvas.zoom_in)
        sc(["Ctrl+-"], self.canvas.zoom_out)

        self._layout_overlays()
        self._sync()
        self._sync_cfg_ui()
        if not skip_welcome_refresh:
            self._update_welcome()
        self._ready = True
        self._app_filter_installed = False
        self._popup_hide_watcher = _PopupHideWatcher(self._sync_popup_app_filter, self)

    # ------------------------------------------------------------ gecikmeli (lazy) üst katmanlar & güncelleme
    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if not self._auto_update_scheduled and AUTO_UPDATE_DELAY_MS >= 0:
            self._auto_update_scheduled = True
            self._auto_update_timer.start(int(AUTO_UPDATE_DELAY_MS))

    def _maybe_start_auto_update_check(self) -> bool:
        """Açılıştan 3500 ms sonra günde en fazla 1 kez arka planda sessiz güncelleme kontrolü başlatır."""
        from core.updater import AUTO_UPDATE_TIMEOUT_S, check_update_silent, claim_daily_update_check
        if not claim_daily_update_check(
            settings_path=AUTO_UPDATE_SETTINGS_PATH,
            today=AUTO_UPDATE_TODAY_OVERRIDE,
        ):
            return False
        fetch_fn = AUTO_UPDATE_FETCH

        def _work() -> None:
            info = check_update_silent(APP_VERSION, fetch=fetch_fn, timeout=AUTO_UPDATE_TIMEOUT_S)
            if not info:
                return
            try:
                self.autoUpdateFound.emit(
                    str(info.get("version") or ""),
                    str(info.get("url") or ""),
                    str(info.get("note") or ""),
                )
            except RuntimeError:
                pass

        threading.Thread(target=_work, daemon=True).start()
        return True

    def _ensure_update_banner(self) -> QFrame:
        if self._update_banner is None:
            bar = QFrame(self.centralWidget())
            bar.setObjectName("UpdateBanner")
            bar.setFocusPolicy(Qt.NoFocus)
            bar.setFixedHeight(40)
            hl = QHBoxLayout(bar)
            hl.setContentsMargins(14, 4, 10, 4)
            hl.setSpacing(10)
            lbl = QLabel("", bar)
            lbl.setObjectName("UpdateBannerText")
            lbl.setFocusPolicy(Qt.NoFocus)
            hl.addWidget(lbl, 1)
            act_btn = QPushButton("İncele", bar)
            act_btn.setObjectName("UpdateBannerAction")
            act_btn.setFocusPolicy(Qt.NoFocus)
            act_btn.clicked.connect(self._open_about_dialog)
            close_btn = QPushButton("Kapat", bar)
            close_btn.setObjectName("UpdateBannerClose")
            close_btn.setFocusPolicy(Qt.NoFocus)
            close_btn.clicked.connect(self._dismiss_update_banner)
            hl.addWidget(act_btn)
            hl.addWidget(close_btn)
            self._central_layout.insertWidget(1, bar)
            self._update_banner = bar
            self._update_banner_lbl = lbl
        return self._update_banner

    def _on_auto_update_found(self, version: str, url: str, note: str) -> None:
        ver = (version or "").strip()
        if not ver:
            return
        self._pending_update = (ver, (url or "").strip(), (note or "").strip())
        self.top.set_update_badge(True, ver)
        bar = self._ensure_update_banner()
        if self._update_banner_lbl is not None:
            self._update_banner_lbl.setText("Yeni sürüm hazır: v%s" % ver)
        if not self.presenting and not self._update_banner_dismissed:
            bar.show()

    def _dismiss_update_banner(self) -> None:
        self._update_banner_dismissed = True
        if self._update_banner is not None:
            self._update_banner.hide()

    def _open_about_dialog(self) -> None:
        self.close_all_popups()
        from ui.dialogs import AboutDialog
        dlg = AboutDialog(self)
        if self._pending_update is not None:
            ver, url, note = self._pending_update
            msg = "Yeni sürüm var: v%s  —  %s" % (ver, url)
            if note:
                msg = "%s\n%s" % (msg, note)
            dlg._show_update("new", msg, url)
        dlg.exec_()

    @property
    def pill(self):
        if self._pill is None:
            from ui.presentation_pill import PresentationPill
            p = PresentationPill(self.stage)
            p.hide()
            p.prevClicked.connect(self.canvas.prev_page)
            p.nextClicked.connect(self.canvas.next_page)
            p.pageNumClicked.connect(lambda: self.open_numpad(p.page_btn))
            p.toolSelected.connect(lambda k: self.on_tool_tap(k, p._tools.get(k)))
            p.colorSelected.connect(self.set_color)
            p.undoClicked.connect(self.undo)
            p.focusClicked.connect(lambda: self.on_focus(p.focus_btn))
            p.blankClicked.connect(self.add_blank_page)
            p.finishClicked.connect(self.exit_presentation)
            p.curtainClicked.connect(self.toggle_curtain)
            p.opacityChanged.connect(lambda v: self.toast.show_text("Şeffaflık: %%%d" % round(v * 100), 1500))
            p.set_hl_color(self.canvas.hl_cfg["color"])
            p.set_extra_color(self.extra_pen_color)
            if self._curtain is not None:
                p.set_curtain(self._curtain.isVisible())
            total = self._total()
            page = self.canvas.page
            sp = (
                self.canvas.spread_pages_for(page)
                if (self.canvas.two_page and not self.canvas.focus_active and total > 0)
                else None
            )
            p.sync(self.tool, self._color_key(), self._focus_armed(), page, total, spread=sp)
            self._pill = p
        return self._pill

    @property
    def pen_popup(self):
        if self._pen_popup is None:
            from ui.pen_popup import PenSettingsPopup
            pp = PenSettingsPopup(self.stage)
            pp.changed.connect(self._pen_cfg_changed)
            pp.installEventFilter(self._popup_hide_watcher)
            self._pen_popup = pp
        return self._pen_popup

    @property
    def numpad(self):
        if self._numpad is None:
            from ui.numpad_popup import NumpadPopup
            np = NumpadPopup(self.stage)
            np.page_selected.connect(self.canvas.go_to)
            np.view_mode_selected.connect(self._view_mode_requested)
            np.two_page_toggled.connect(self.set_two_page)
            np.installEventFilter(self._popup_hide_watcher)
            self._numpad = np
        return self._numpad

    @property
    def focus_bar(self):
        if self._focus_bar is None:
            from ui.focus_bar import FocusBar
            fb = FocusBar(self.stage)
            fb.exit_btn.clicked.connect(lambda: self.canvas.exit_focus())
            fb.linkClicked.connect(self._open_detected_focus_link)
            fb.adjustSize()
            fb.move((self.stage.width() - fb.width()) // 2, 20)
            self._focus_bar = fb
        return self._focus_bar

    @property
    def focus_exit(self):
        return self.focus_bar.exit_btn

    @property
    def curtain(self):
        if self._curtain is None:
            from ui.curtain_overlay import CurtainOverlay
            ct = CurtainOverlay(self.stage)
            ct.closed.connect(self._sync_curtain)
            ct.geometryUpdated.connect(self._on_curtain_geometry_updated)
            ct.relayout()
            self._curtain = ct
        return self._curtain

    @property
    def eraser_popup(self):
        if self._eraser_popup is None:
            from ui.quick_popups import EraserPopup
            ep = EraserPopup(self.stage)
            ep.sizeChanged.connect(self._eraser_size_changed)
            ep.clearPageRequested.connect(self.clear_page)
            ep.installEventFilter(self._popup_hide_watcher)
            self._eraser_popup = ep
        return self._eraser_popup

    @property
    def file_popup(self):
        if self._file_popup is None:
            from ui.quick_popups import FileMenuPopup
            fp = FileMenuPopup(self.stage)
            fp.openRequested.connect(self.open_dialog)
            fp.saveRequested.connect(self.save)
            fp.saveAsRequested.connect(self.save_as_dialog)
            fp.printRequested.connect(self.print_document)
            fp.recentSelected.connect(self.open_file)
            fp.installEventFilter(self._popup_hide_watcher)
            self._file_popup = fp
        return self._file_popup

    @property
    def spotlight(self):
        if self._spotlight is None:
            from ui.spotlight_overlay import SpotlightOverlay
            sp = SpotlightOverlay(self.stage, snapshot_provider=self.canvas.grab)
            sp.closed.connect(self._on_spotlight_closed)
            sp.relayout()
            self._spotlight = sp
        return self._spotlight

    @property
    def whiteboard(self):
        if self._whiteboard is None:
            from ui.whiteboard_overlay import WhiteboardOverlay
            wb = WhiteboardOverlay(self.stage)
            wb.closed.connect(self._on_whiteboard_closed)
            wb.relayout()
            self._whiteboard = wb
        return self._whiteboard

    @property
    def view_popup(self):
        if self._view_popup is None:
            from ui.quick_popups import ViewPopup
            vp = ViewPopup(self.stage)
            vp.viewModeRequested.connect(self._view_mode_requested)
            vp.twoPageToggled.connect(self.set_two_page)
            vp.coverModeToggled.connect(self.set_cover_page)
            vp.fitRequested.connect(self._fit_requested)
            vp.warmToggled.connect(self._warm_toggled)
            vp.darkPaperToggled.connect(self._dark_paper_toggled)
            vp.bookmarkToggled.connect(self.toggle_bookmark)
            vp.installEventFilter(self._popup_hide_watcher)
            self._view_popup = vp
        return self._view_popup

    @property
    def focus_popup(self):
        if self._focus_popup is None:
            from ui.quick_popups import FocusModePopup
            fp = FocusModePopup(self.stage)
            fp.modeSelected.connect(self._focus_mode_selected)
            fp.installEventFilter(self._popup_hide_watcher)
            self._focus_popup = fp
        return self._focus_popup

    @property
    def selection_bar(self):
        if self._selection_bar is None:
            from ui.ocr_dialogs import SelectionActionBar
            sb = SelectionActionBar(self.stage)
            sb.zoomClicked.connect(self._act_selection_zoom)
            sb.captureClicked.connect(self._act_selection_capture)
            sb.patchClicked.connect(self._act_selection_patch)
            sb.copyImgClicked.connect(self._act_selection_copy_image)
            sb.savePngClicked.connect(self._act_selection_save_png)
            sb.linkClicked.connect(self._act_selection_link)
            sb.cancelClicked.connect(self._cancel_selection)
            self._selection_bar = sb
        return self._selection_bar

    # ------------------------------------------------------------ yerleşim
    def _layout_overlays(self) -> None:
        s = self.stage
        self.canvas.setGeometry(0, 0, s.width(), s.height())
        self.canvas.lower()
        if self._pill is not None and self._pill.isVisible():
            self._pill.reposition()
        if self._numpad is not None and self._numpad.isVisible():
            self._numpad.setGeometry(QRect(
                max(20, (s.width() - self._numpad.width()) // 2), 20, self._numpad.width(), self._numpad.height()))
        self.toast.reposition()
        if self._curtain is not None:
            self._curtain.relayout()
        if self._spotlight is not None:
            self._spotlight.relayout()
        if self._whiteboard is not None:
            self._whiteboard.relayout()
        if self._focus_bar is not None:
            self._focus_bar.adjustSize()
            self._focus_bar.move((s.width() - self._focus_bar.width()) // 2, 20)
        if self._selection_bar is not None and self._selection_bar.isVisible() and self.canvas.pending_selection is not None:
            self._selection_bar.place_near(self.canvas.pending_selection_screen_rect(), s.rect())
        if not self.engine.is_open:
            self.welcome.setGeometry(0, 0, s.width(), s.height())
        self._raise_overlays()

    # ------------------------------------------------------------ durum
    def _total(self) -> int:
        return self.engine.page_count

    def _sync(self) -> None:
        total = self._total()
        page = self.canvas.page
        self.color = self._color_key()
        sp = (
            self.canvas.spread_pages_for(page)
            if (self.canvas.two_page and not self.canvas.focus_active and total > 0)
            else None
        )
        self.top.sync(self.tool, self.color, self._focus_armed(), page, total, spread=sp, two_page=self.canvas.two_page)
        self.top.set_undo_redo(self.ink.can_undo(), self.ink.can_redo(), has_doc=total > 0)
        if self._pill is not None:
            self._pill.sync(self.tool, self.color, self._focus_armed(), page, total, spread=sp)

    def _focus_armed(self) -> bool:
        return self.canvas.focus_active or self.tool == "focus"

    def _update_title(self) -> None:
        app_label = "%s v%s" % (APP_NAME, APP_VERSION)
        name = os.path.basename(self.engine.file_path) if getattr(self, "engine", None) and self.engine.file_path else ""
        mark = "*" if self.has_unsaved() else ""
        self.setWindowTitle("%s%s — %s" % (mark, name, app_label) if name else app_label)

    def has_unsaved(self) -> bool:
        return self.engine.is_open and (self.ink.has_ink() or self.engine.structural_dirty)

    def _color_key(self) -> str:
        hx = self.canvas.pen_cfg["color"].upper()
        for k in ("red", "blue", "yellow"):
            if PEN_COLORS[k][0].upper() == hx:
                return k
        if hx == self.extra_pen_color.upper():
            return "black"
        return ""

    def _sync_cfg_ui(self) -> None:
        bars = [self.top] + ([self._pill] if self._pill is not None else [])
        for bar in bars:
            bar.set_hl_color(self.canvas.hl_cfg["color"])
            bar.set_extra_color(self.extra_pen_color)

    def on_tool_tap(self, tool: str, anchor) -> None:
        """Başka araçtayken ilk dokunuş aracı seçer; zaten aktif Kalem/Fosforlu'ya tekrar dokunmak ayar kutusunu açar/kapatır."""
        mode = {"pen": "pen", "hl": "highlighter"}.get(tool)
        if self.tool == tool and anchor is not None:
            if mode:
                self.toggle_pen_popup(mode, anchor)
                self._sync()
                return
            if tool == "eraser":
                self.toggle_eraser_popup(anchor)
                self._sync()
                return
        self.set_tool(tool)

    def _all_popups(self) -> tuple:
        return (
            self._pen_popup,
            self._eraser_popup,
            self._view_popup,
            self._focus_popup,
            self._file_popup,
            self._numpad,
        )

    def open_popup_count(self) -> int:
        return sum(1 for pp in self._all_popups() if pp is not None and pp.isVisible())

    def _sync_popup_app_filter(self) -> None:
        want = self.open_popup_count() > 0
        if want == self._app_filter_installed:
            return
        _app = QApplication.instance()
        if _app is None:
            return
        if want:
            _app.installEventFilter(self)
            self._app_filter_installed = True
        else:
            _app.removeEventFilter(self)
            self._app_filter_installed = False

    def close_all_popups(self, except_widget: Optional[QWidget] = None, cancel_selection: bool = False) -> int:
        """Tek-açık-menü yöneticisi: except_widget dışındaki tüm açık pop-up panelleri anında kapatır."""
        closed = 0
        for pp in self._all_popups():
            if pp is not None and pp is not except_widget and pp.isVisible():
                pp.hide()
                closed += 1
        if cancel_selection:
            self._cancel_selection()
        self._sync_popup_app_filter()
        return closed

    def _hide_popups(self) -> None:
        self.close_all_popups(cancel_selection=True)

    def _is_popup_toggle_widget(self, w: Optional[QWidget]) -> bool:
        if w is None:
            return False
        toggles = [
            self.top.file_btn,
            self.top._fit,
            self.top.page_btn,
            self.top.focus_btn,
            self.top._tools.get("pen"),
            self.top._tools.get("hl"),
            self.top._tools.get("eraser"),
        ]
        if self._pill is not None:
            toggles.extend([
                getattr(self._pill, "page_btn", None),
                getattr(self._pill, "focus_btn", None),
                getattr(self._pill, "_tools", {}).get("pen"),
                getattr(self._pill, "_tools", {}).get("hl"),
                getattr(self._pill, "_tools", {}).get("eraser"),
            ])
        for btn in toggles:
            if btn is not None and (w is btn or btn.isAncestorOf(w)):
                return True
        return False

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        etype = event.type()
        if etype != QEvent.MouseButtonPress and etype != QEvent.TouchBegin:
            return False
        if self.open_popup_count() <= 0:
            self._sync_popup_app_filter()
            return False
        if self.isVisible() and isinstance(obj, QWidget):
            if obj is self or self.isAncestorOf(obj):
                for pp in self._all_popups():
                    if pp is not None and pp.isVisible() and (obj is pp or pp.isAncestorOf(obj)):
                        return False
                if not self._is_popup_toggle_widget(obj):
                    self.close_all_popups()
        return False

    def _cancel_selection(self) -> None:
        if self._selection_bar is not None:
            self._selection_bar.hide()
        self.canvas.clear_pending_selection()

    def _place_popup(self, pp, anchor) -> None:
        """Kutuyu düğmenin yanına (sunumda hapın yanına) ve pencere kenarından >= 20 px içeride konumlar."""
        st = self.stage
        pp.adjustSize()
        a_tl = st.mapFromGlobal(anchor.mapToGlobal(QPoint(0, 0)))
        w, h = pp.width(), pp.height()
        if self.presenting and self._pill is not None and self._pill.isVisible() and self._pill.isAncestorOf(anchor):
            x = self._pill.x() - w - 8 if self._pill.edge == "right" else self._pill.x() + self._pill.width() + 8
            y = a_tl.y() + anchor.height() // 2 - h // 2
        else:
            x, y = a_tl.x(), 20
        mx = 20 if st.width() >= w + 40 else max(4, (st.width() - w) // 2)
        my = 20 if st.height() >= h + 40 else max(4, (st.height() - h) // 2)
        x = max(mx, min(x, max(mx, st.width() - w - mx)))
        y = max(my, min(y, max(my, st.height() - h - my)))
        pp.move(x, y)
        pp.raise_()
        self._sync_popup_app_filter()

    def toggle_pen_popup(self, mode: str, anchor) -> None:
        pp = self.pen_popup
        if pp.is_open_for(mode):
            pp.hide()
            return
        self.close_all_popups(except_widget=pp)
        cfg = self.canvas.pen_cfg if mode == "pen" else self.canvas.hl_cfg
        pp.open_for(mode, cfg)
        self._place_popup(pp, anchor)

    def toggle_eraser_popup(self, anchor) -> None:
        pp = self.eraser_popup
        if pp.isVisible():
            pp.hide()
            return
        self.close_all_popups(except_widget=pp)
        pp.open_for(self._eraser_key())
        self._place_popup(pp, anchor)

    def toggle_file_popup(self, anchor) -> None:
        pp = self.file_popup
        if pp.isVisible():
            pp.hide()
            return
        self.close_all_popups(except_widget=pp)
        pp.open_for(self.engine.is_open, self.recent.list())
        self._place_popup(pp, anchor)

    def _view_popup_state_kwargs(self) -> dict:
        spot_on = bool(self._spotlight is not None and self._spotlight.isVisible())
        bm_on = bool(
            self.engine.is_open
            and self.engine.file_path
            and self.recent.is_bookmarked(self.engine.file_path, self.canvas.page)
        )
        return {
            "dark_paper": self.canvas.dark_paper,
            "spotlight_on": spot_on,
            "bookmarked": bm_on,
        }

    def _reopen_view_popup_if_visible(self) -> None:
        if self._view_popup is not None and self._view_popup.isVisible():
            self._view_popup.open_for(
                self.canvas.fit_mode,
                self.canvas.warm_paper,
                self.canvas.view_mode,
                self.canvas.two_page,
                self.canvas.cover_page,
                **self._view_popup_state_kwargs(),
            )

    def toggle_view_popup(self, anchor) -> None:
        pp = self.view_popup
        if pp.isVisible():
            pp.hide()
            return
        self.close_all_popups(except_widget=pp)
        pp.open_for(
            self.canvas.fit_mode,
            self.canvas.warm_paper,
            self.canvas.view_mode,
            self.canvas.two_page,
            self.canvas.cover_page,
            **self._view_popup_state_kwargs(),
        )
        self._place_popup(pp, anchor)

    def toggle_focus_popup(self, anchor) -> None:
        pp = self.focus_popup
        if pp.isVisible():
            pp.hide()
            return
        self.close_all_popups(except_widget=pp)
        spot_on = bool(self._spotlight is not None and self._spotlight.isVisible())
        pp.open_for(self.focus_action_mode, spotlight_on=spot_on)
        self._place_popup(pp, anchor)

    def set_focus_mode(self, key: str) -> None:
        if key not in ("ask", "zoom", "capture", "patch"):
            key = "ask"
        self.focus_action_mode = key
        QSettings("Hafizoglu", "TahtaPDF").setValue("focus/action_mode", key)
        if self._focus_popup is not None and self._focus_popup.isVisible():
            self._focus_popup.set_mode(key, False)

    def _focus_mode_selected(self, key: str) -> None:
        self.set_focus_mode(key)
        self.focus_popup.hide()
        names = {
            "ask": "Bölge Seçince Sor",
            "zoom": "Doğrudan Büyüt",
            "capture": "Doğrudan Metni Al",
            "patch": "Doğrudan Metni Düzenle",
        }
        self.toast.show_text("Odakla modu: %s" % names.get(key, key), 1800)

    def _eraser_key(self) -> str:
        return "wide" if self.canvas.eraser_px > 30 else "normal"

    def _eraser_size_changed(self, key: str) -> None:
        self.canvas.eraser_px = ERASER_SIZES.get(key, 20.0)
        QSettings("Hafizoglu", "TahtaPDF").setValue("eraser/size", key)

    def clear_page(self) -> None:
        n = self.ink.clear_page(self.canvas.page)
        self.canvas.update()
        self._invalidate_visible_thumbs()
        self.top.set_undo_redo(self.ink.can_undo(), self.ink.can_redo(), has_doc=self.engine.is_open)
        self._schedule_recovery()
        self._update_title()
        self.toast.show_text("%d çizim temizlendi (Geri Al ile geri gelir)" % n if n else "Bu sayfada çizim yok", 2200)

    def _view_mode_requested(self, mode: str) -> None:
        self.set_view_mode(mode)

    def set_view_mode(self, mode: str) -> None:
        self.canvas.set_view_mode(mode)
        self._reopen_view_popup_if_visible()

    def set_two_page(self, on: bool, persist: bool = True) -> None:
        flag = bool(on)
        self.canvas.set_two_page(flag)
        self.top.set_two_page(flag)
        if persist:
            qs = QSettings("Hafizoglu", "TahtaPDF")
            qs.setValue("view/two_page", flag)
            qs.sync()
        self._reopen_view_popup_if_visible()
        self._sync()
        self.toast.show_text("Görünüm: 2 Sayfa Yan Yana" if flag else "Görünüm: Tek Sayfa", 1800)

    def toggle_two_page(self) -> bool:
        self.set_two_page(not self.canvas.two_page)
        return self.canvas.two_page

    def set_cover_page(self, on: bool, persist: bool = True) -> None:
        flag = bool(on)
        self.canvas.set_cover_page(flag)
        if persist:
            qs = QSettings("Hafizoglu", "TahtaPDF")
            qs.setValue("view/cover_page", flag)
            qs.sync()
        self._reopen_view_popup_if_visible()
        self._sync()
        self.toast.show_text(
            "Kapak eşlemesi: 1. sayfa tek kapak (1 | 2-3)" if flag else "Kapak eşlemesi: doğrudan ikili (1-2 | 3-4)",
            1800,
        )

    def toggle_cover_page(self) -> bool:
        self.set_cover_page(not self.canvas.cover_page)
        return self.canvas.cover_page

    def _fit_requested(self, mode: str) -> None:
        self.canvas.set_fit_mode(mode)
        self.top.set_fit_icon(mode == "width")
        self._reopen_view_popup_if_visible()

    def _warm_toggled(self, on: bool) -> None:
        self.canvas.warm_paper = bool(on)
        if on:
            self.canvas.dark_paper = False
            QSettings("Hafizoglu", "TahtaPDF").setValue("view/dark_paper", False)
        self.canvas.update()
        QSettings("Hafizoglu", "TahtaPDF").setValue("view/warm_paper", bool(on))
        self._reopen_view_popup_if_visible()

    def _dark_paper_toggled(self, on: bool) -> None:
        self.canvas.dark_paper = bool(on)
        if on:
            self.canvas.warm_paper = False
            QSettings("Hafizoglu", "TahtaPDF").setValue("view/warm_paper", False)
        self.canvas.update()
        QSettings("Hafizoglu", "TahtaPDF").setValue("view/dark_paper", bool(on))
        self._reopen_view_popup_if_visible()
        self.toast.show_text("Koyu Kağıt (Ters Renk) açıldı" if on else "Koyu Kağıt kapatıldı", 1600)

    def toggle_spotlight(self, on: Optional[bool] = None) -> bool:
        self.close_all_popups()
        if on is False and self._spotlight is None:
            self.top.set_spotlight(False)
            return False
        sp = self.spotlight
        flag = (not sp.isVisible()) if on is None else bool(on)
        if flag:
            self._hide_popups()
            sp.open_spotlight()
            self._raise_overlays()
        else:
            sp.close_spotlight()
        self.top.set_spotlight(flag)
        return flag

    def _on_spotlight_closed(self) -> None:
        self.top.set_spotlight(False)

    def toggle_bookmark(self, page_idx: Optional[int] = None) -> bool:
        if not self.engine.is_open or not self.engine.file_path:
            return False
        pg = self.canvas.page if page_idx is None else int(page_idx)
        added = self.recent.toggle_bookmark(self.engine.file_path, pg)
        self.drawer.set_bookmarks(self.recent.get_bookmarks(self.engine.file_path))
        self._reopen_view_popup_if_visible()
        self.toast.show_text(
            "Sayfa %d yıldızlandı (yer imi eklendi)" % (pg + 1) if added else "Sayfa %d yıldızı kaldırıldı" % (pg + 1),
            1600,
        )
        return added

    def toggle_whiteboard(self) -> bool:
        self.close_all_popups()
        wb = self.whiteboard
        if wb.isVisible():
            wb.close_board()
            return False
        self._hide_popups()
        wb.open_board()
        self.top.set_whiteboard(True)
        self._raise_overlays()
        return True

    def _on_whiteboard_closed(self) -> None:
        self.top.set_whiteboard(False)

    def toggle_curtain(self) -> None:
        self.close_all_popups()
        self.curtain.toggle()
        self._on_curtain_geometry_updated()
        self._sync_curtain()

    def _on_curtain_geometry_updated(self) -> None:
        if not getattr(self, "_ready", False):
            return
        self.canvas.lower()
        self._raise_overlays()        # perde tuvalin üstünde ama hap/çekmece/kutuların ALTINDA kalır

    def _sync_curtain(self) -> None:
        on = self._curtain.isVisible() if self._curtain is not None else False
        self.top.set_curtain(on)
        if self._pill is not None:
            self._pill.set_curtain(on)

    def _update_welcome(self) -> None:
        """Karşılama paneli yalnızca PDF açık değilken görünür (USB taraması panel görününce yapılır)."""
        if self.engine.is_open:
            self.welcome.hide()
            return
        self.welcome.setGeometry(0, 0, self.stage.width(), self.stage.height())
        self.welcome.show()
        self.welcome.raise_()

    def _pen_cfg_changed(self, mode: str, cfg: dict) -> None:
        if mode == "pen":
            self.canvas.pen_cfg = dict(cfg)
            if cfg["color"].upper() not in ("#EF4444", "#38BDF8", "#FACC15"):
                self.extra_pen_color = cfg["color"]
                QSettings("Hafizoglu", "TahtaPDF").setValue("pen/extra_color", self.extra_pen_color)
        else:
            self.canvas.hl_cfg = dict(cfg)
        _save_pen_cfg(mode, cfg)
        self._sync_cfg_ui()
        self._sync()

    def set_tool(self, tool: str) -> None:
        if tool == "focus" and self.canvas.focus_active:
            return
        keep_pp = None
        if (
            self._pen_popup is not None
            and self._pen_popup.isVisible()
            and {"pen": "pen", "hl": "highlighter"}.get(tool) == self._pen_popup.mode
        ):
            keep_pp = self._pen_popup
        elif tool == "eraser" and self._eraser_popup is not None and self._eraser_popup.isVisible():
            keep_pp = self._eraser_popup
        elif tool == "focus" and self._focus_popup is not None and self._focus_popup.isVisible():
            keep_pp = self._focus_popup
        self.close_all_popups(except_widget=keep_pp, cancel_selection=(tool != "focus"))
        self.tool = tool
        self.canvas.tool = tool
        self.canvas.update()
        self._sync()

    def set_color(self, key: str) -> None:
        self.canvas.pen_cfg["color"] = self.extra_pen_color if key == "black" else PEN_COLORS[key][0]
        _save_pen_cfg("pen", self.canvas.pen_cfg)
        keep_pen = self._pen_popup if (self._pen_popup is not None and self._pen_popup.is_open_for("pen")) else None
        self.close_all_popups(except_widget=keep_pen)
        if keep_pen is not None:
            keep_pen.open_for("pen", self.canvas.pen_cfg)
        self.set_tool("pen")

    def on_focus(self, anchor: Optional[QWidget] = None) -> None:
        if not self.engine.is_open:
            return
        if self.canvas.focus_active:
            self.canvas.exit_focus()
        elif self.tool == "focus":
            if anchor is not None:
                self.toggle_focus_popup(anchor)
                self._sync()
            else:
                self.set_tool("pan")
        else:
            self.set_tool("focus")
            self.toast.show_text("Bölgeyi çerçeveleyin: Büyüt • Metni Al • Metni Düzenle")

    # ------------------------------------------------------------ Akıllı Bölge Seçimi & OCR / Metin Yaması
    def _on_region_selected(self, page_idx: int, pdf_rect, screen_rect) -> None:
        r_copy = QRectF(pdf_rect)
        mode = self.focus_action_mode
        if mode == "zoom":
            self._cancel_selection()
            self.canvas.enter_focus_pdf(page_idx, r_copy)
        elif mode == "capture":
            self._cancel_selection()
            QTimer.singleShot(0, lambda pg=page_idx, rc=r_copy: self.open_capture_for_region(pg, rc))
        elif mode == "patch":
            self._cancel_selection()
            QTimer.singleShot(0, lambda pg=page_idx, rc=r_copy: self.open_patch_for_region(pg, rc))
        else:
            self._detected_focus_target = self.engine.resolve_target_in_rect(page_idx, r_copy)
            self.selection_bar.set_has_link(self._detected_focus_target is not None)
            self.selection_bar.place_near(screen_rect, self.stage.rect())
            self._raise_overlays()

    def _act_selection_link(self) -> None:
        tgt = self._detected_focus_target
        self._cancel_selection()
        if tgt is not None:
            self._present_resolved_target(tgt)

    def _act_selection_zoom(self) -> None:
        sel = self.canvas.pending_selection
        self._cancel_selection()
        if sel is not None:
            pg, pr = sel
            self.canvas.enter_focus_pdf(pg, QRectF(pr))

    def _act_selection_capture(self) -> None:
        sel = self.canvas.pending_selection
        self._cancel_selection()
        if sel is not None:
            pg, pr = sel
            r_copy = QRectF(pr)
            QTimer.singleShot(0, lambda: self.open_capture_for_region(pg, r_copy))

    def _act_selection_patch(self) -> None:
        sel = self.canvas.pending_selection
        self._cancel_selection()
        if sel is not None:
            pg, pr = sel
            r_copy = QRectF(pr)
            QTimer.singleShot(0, lambda: self.open_patch_for_region(pg, r_copy))

    def _act_selection_copy_image(self) -> bool:
        sel = self.canvas.pending_selection
        self._cancel_selection()
        if sel is None:
            return False
        pg, pr = sel
        img = self.canvas.render_region_image(pg, QRectF(pr), dpi=200)
        if img.isNull():
            self.toast.show_text("Seçili alan görsele dönüştürülemedi", 1800)
            return False
        from PyQt5.QtWidgets import QApplication
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setImage(img)
        self.toast.show_text("Seçili alan görsel olarak panoya kopyalandı", 1800)
        return True

    def _act_selection_save_png(self, save_path: str = "") -> str:
        sel = self.canvas.pending_selection
        self._cancel_selection()
        if sel is None:
            return ""
        pg, pr = sel
        img = self.canvas.render_region_image(pg, QRectF(pr), dpi=200)
        if img.isNull():
            self.toast.show_text("Seçili alan görsele dönüştürülemedi", 1800)
            return ""
        target = save_path if isinstance(save_path, str) else ""
        if not target:
            base = os.path.splitext(self.engine.file_path or "secim")[0]
            default_name = f"{base}_Sayfa{pg + 1}.png"
            target, _ = QFileDialog.getSaveFileName(self, "Seçili Alanı PNG Olarak Kaydet", default_name, "PNG Görseli (*.png)")
        if not target:
            return ""
        if not target.lower().endswith(".png"):
            target += ".png"
        if img.save(target, "PNG"):
            self.toast.show_text("PNG kaydedildi: %s" % os.path.basename(target), 2200)
            return target
        self.toast.show_text("PNG kaydedilemedi", 1800)
        return ""

    def _on_patch_tapped(self, page_idx: int, patch: TextPatch) -> None:
        QTimer.singleShot(0, lambda pg=page_idx, pt=patch: self.open_patch_for_region(pg, None, existing_patch=pt))

    def _find_overlapping_patch(self, page_idx: int, pdf_rect) -> Optional[TextPatch]:
        """Seçilen dikdörtgenin merkezinde veya önemli oranda kesiştiği mevcut yamayı bulur."""
        r = pdf_rect.normalized()
        hit = self.ink.patch_at(page_idx, r.center())
        if hit is not None:
            return hit
        for ptch in reversed(self.ink.patches_on(page_idx)):
            px0, py0, px1, py1 = ptch.bounds()
            pr = QRectF(px0, py0, px1 - px0, py1 - py0)
            inter = r.intersected(pr)
            if not inter.isEmpty():
                area_inter = inter.width() * inter.height()
                area_min = max(1.0, min(r.width() * r.height(), pr.width() * pr.height()))
                if area_inter / area_min >= 0.45:
                    return ptch
        return None

    def open_capture_for_region(self, page_idx: int, pdf_rect) -> None:
        if "core.ocr_patch_engine" not in sys.modules:
            self.toast.show_text("Türkçe OCR motoru hazırlanıyor...", 1200)
        from ui.ocr_dialogs import TextCaptureDialog
        existing = self._find_overlapping_patch(page_idx, pdf_rect)
        if existing is not None and existing.text.strip():
            txt, source, ocr_ok = existing.text, "digital", True
        else:
            txt, source, ocr_ok = self.engine.extract_region_text(page_idx, pdf_rect)

        dlg = TextCaptureDialog(txt, source=source, ocr_available=ocr_ok, parent=self)
        res = dlg.exec_()
        if dlg.copied and res != dlg.Accepted:
            self.toast.show_text("Metin panoya kopyalandı", 1800)
        if res == dlg.Accepted:
            if dlg.action_result == "to_blank_page" and txt.strip():
                self.transfer_text_to_blank_page(page_idx, txt)
            elif dlg.action_result == "edit_in_place":
                self.open_patch_for_region(page_idx, pdf_rect, existing_patch=existing, preloaded_text=txt)

    def transfer_text_to_blank_page(self, after_page_idx: int, text: str) -> int:
        new_idx = self.engine.insert_blank_pages(after_page_idx + 1, "white", 1)
        self.ink.on_pages_inserted(new_idx, 1)
        sz = self.engine.get_page_size(new_idx)
        pw, ph = max(200.0, sz.width()), max(200.0, sz.height())
        lines = max(1, len(text.splitlines()), (len(text) // 58) + 1)
        box_h = min(ph * 0.42, max(64.0, lines * 24.0 + 22.0))
        patch = TextPatch(
            rect=(36.0, 32.0, pw - 36.0, 32.0 + box_h),
            text=text.strip(),
            bg_color="#F8FAFC",
            fg_color="#0F172A",
            font_size=0.0,
            bold=False,
            align="left",
        )
        self.ink.add_patch(new_idx, patch)
        self._structure_done(new_idx)
        self.set_tool("pen")
        self.toast.show_text("Metin yeni boş çalışma sayfasına aktarıldı (Sayfa %d)" % (new_idx + 1), 2400)
        return new_idx

    def prepare_patch_dialog(
        self,
        page_idx: int,
        pdf_rect,
        existing_patch: Optional[TextPatch] = None,
        preloaded_text: Optional[str] = None,
    ) -> Tuple[TextPatchDialog, Optional[TextPatch]]:
        """
        Ana GUI thread'inde bölgedeki mevcut yamayı veya hibrit/OCR metni + parşömen/zemin dokusunu
        ve yazı stilini (Serif/Sans, '• Kalın Başlık:', gerçek punto) algılayıp dolu TextPatchDialog hazırlar.
        """
        if existing_patch is None and pdf_rect is not None:
            existing_patch = self._find_overlapping_patch(page_idx, pdf_rect)
        if "core.ocr_patch_engine" not in sys.modules:
            self.toast.show_text("Türkçe OCR motoru hazırlanıyor...", 1200)

        if existing_patch is not None:
            rect_tup = existing_patch.bounds()
            init_txt = existing_patch.text
            bg_hex = existing_patch.bg_color
            fg_hex = existing_patch.fg_color
            fsize = existing_patch.font_size
            bold = existing_patch.bold
            italic = existing_patch.italic
            lead_bold = existing_patch.lead_bold
            fam_kind = existing_patch.font_family_kind
            bg_png = existing_patch.bg_png
            if not bg_png:
                x0, y0, x1, y1 = rect_tup
                bg_png, _, _ = self.engine.build_clean_background(page_idx, QRectF(x0, y0, x1 - x0, y1 - y0))
            bg_mode = existing_patch.bg_mode
            line_spacing = existing_patch.line_spacing
            align = existing_patch.align
            is_existing = True
        else:
            r = pdf_rect.normalized()
            rect_tup = (r.left(), r.top(), r.right(), r.bottom())
            if preloaded_text is not None and preloaded_text.strip():
                raw_txt = preloaded_text
            else:
                raw_txt, _, _ = self.engine.extract_region_text(page_idx, r)
            bg_png, bg_hex, fg_hex = self.engine.build_clean_background(page_idx, r)
            st = self.engine.detect_region_style(page_idx, r, ocr_text=raw_txt)
            init_txt = st.get("normalized_text", raw_txt)
            bg_hex = st.get("bg_color", bg_hex).upper()
            fg_hex = st.get("fg_color", fg_hex).upper()
            fsize = float(st.get("font_size", 0.0))
            bold = bool(st.get("bold", False))
            italic = bool(st.get("italic", False))
            lead_bold = bool(st.get("lead_bold", False))
            fam_kind = str(st.get("font_family_kind", "sans"))
            bg_mode = "texture" if bg_png else "solid"
            line_spacing = float(st.get("line_spacing", 1.20))
            align = "left"
            is_existing = False

        from ui.ocr_dialogs import TextPatchDialog
        dlg = TextPatchDialog(
            rect=rect_tup,
            initial_text=init_txt,
            bg_color=bg_hex,
            fg_color=fg_hex,
            font_size=fsize,
            bold=bold,
            align=align,
            font_family_kind=fam_kind,
            italic=italic,
            lead_bold=lead_bold,
            bg_mode=bg_mode,
            bg_png=bg_png,
            line_spacing=line_spacing,
            is_existing=is_existing,
            parent=self,
        )
        return (dlg, existing_patch)

    def open_patch_for_region(
        self,
        page_idx: int,
        pdf_rect,
        existing_patch: Optional[TextPatch] = None,
        preloaded_text: Optional[str] = None,
    ) -> bool:
        dlg, resolved_existing = self.prepare_patch_dialog(
            page_idx, pdf_rect, existing_patch=existing_patch, preloaded_text=preloaded_text
        )
        is_existing = resolved_existing is not None
        if dlg.exec_() != dlg.Accepted:
            return False

        if is_existing and dlg.delete_requested and resolved_existing is not None:
            self.ink.remove_patch(page_idx, resolved_existing)
            self.canvas.update()
            self.drawer.invalidate_thumb(page_idx)
            self._update_title()
            self.toast.show_text("Metin yaması kaldırıldı (Geri Al ile geri gelir)", 2000)
            return True

        new_patch = dlg.build_patch()
        if is_existing and resolved_existing is not None:
            self.ink.update_patch(page_idx, resolved_existing, new_patch)
            self.toast.show_text("Metin yaması güncellendi", 1800)
        else:
            self.ink.add_patch(page_idx, new_patch)
            self.toast.show_text("Metin yaması uygulandı (Geri Al ile geri alınabilir)", 2000)
        self.canvas.update()
        self.drawer.invalidate_thumb(page_idx)
        self._update_title()
        return True

    def _paint_thumb_ink(self, p, page_idx: int, target_r, pt_scale: float) -> None:
        patches = self.ink.patches_on(page_idx)
        strokes = self.ink.strokes(page_idx)
        if not patches and not strokes:
            return
        from ui.canvas_view import paint_stroke, paint_text_patch
        p.save()
        p.setClipRect(target_r)
        ox, oy = target_r.left(), target_r.top()
        for ptch in patches:
            x0, y0, x1, y1 = ptch.bounds()
            sr = QRectF(ox + x0 * pt_scale, oy + y0 * pt_scale, (x1 - x0) * pt_scale, (y1 - y0) * pt_scale)
            paint_text_patch(p, ptch, sr, pt_scale, show_hint=False)
        for s in strokes:
            paint_stroke(p, s, pt_scale, ox, oy)
        p.restore()

    def _invalidate_visible_thumbs(self) -> None:
        pages = {self.canvas.page} | set(self.canvas.visible_pages)
        for pg in pages:
            self.drawer.invalidate_thumb(pg)

    def _on_ink_changed(self) -> None:
        self._invalidate_visible_thumbs()
        self.top.set_undo_redo(self.ink.can_undo(), self.ink.can_redo(), has_doc=self.engine.is_open)
        self._schedule_recovery()
        self._update_title()

    # ------------------------------------------------------------ sıfır-kasma ani kapanma kurtarma
    def _schedule_recovery(self) -> None:
        if not self.engine.is_open or not self.engine.file_path:
            self._recovery_timer.stop()
            return
        if not self.ink.has_ink():
            self._recovery_timer.stop()
            remove_recovery_file(self.engine.file_path, RECOVERY_DIR_OVERRIDE)
            return
        self._recovery_timer.start(RECOVERY_DEBOUNCE_MS)

    def _flush_recovery_async(self) -> None:
        if not self.engine.is_open or not self.engine.file_path or not self.ink.has_ink():
            return
        if self.canvas._g is not None:
            # Kullanıcı tam çizim yaparken diske yazma; 2 sn ertele
            self._recovery_timer.start(2000)
            return
        snap = self.ink.export_recovery_snapshot(self.engine.file_path)
        if not snap:
            return
        target = recovery_path_for(self.engine.file_path, RECOVERY_DIR_OVERRIDE)
        t = threading.Thread(target=write_recovery_snapshot_atomic, args=(snap, target), daemon=True)
        t.start()

    def _clear_recovery(self, path: Optional[str]) -> None:
        self._recovery_timer.stop()
        remove_recovery_file(path, RECOVERY_DIR_OVERRIDE)

    def _check_crash_recovery(self, path: Optional[str]) -> bool:
        if not path:
            return False
        rec_data = read_recovery_file(path, RECOVERY_DIR_OVERRIDE)
        if rec_data is None:
            return False
        if RECOVERY_PROMPT_HOOK is not None:
            restore = bool(RECOVERY_PROMPT_HOOK(path, rec_data))
        else:
            mb = QMessageBox(
                QMessageBox.Question,
                APP_NAME,
                "Önceki oturumdan kaydedilmemiş çizimler bulundu. Geri yüklensin mi?",
                parent=self,
            )
            yes_b = mb.addButton("✓ Geri Yükle", QMessageBox.AcceptRole)
            no_b = mb.addButton("🗑️ Sil (Yükleme)", QMessageBox.RejectRole)
            yes_b.setFocusPolicy(Qt.NoFocus)
            no_b.setFocusPolicy(Qt.NoFocus)
            mb.exec_()
            restore = (mb.clickedButton() is yes_b)
        if restore:
            cnt = self.ink.load_recovery_dict(rec_data)
            self.canvas.update()
            self._invalidate_visible_thumbs()
            self.top.set_undo_redo(self.ink.can_undo(), self.ink.can_redo(), has_doc=self.engine.is_open)
            self._update_title()
            self.toast.show_text("Önceki oturumdan %d çizim/yama geri yüklendi" % cnt, 2600)
            return True
        remove_recovery_file(path, RECOVERY_DIR_OVERRIDE)
        return False

    def _present_resolved_target(self, target: Optional[dict]) -> None:
        if not target:
            return
        kind = str(target.get("kind") or "")
        if kind == "goto":
            dst = int(target.get("page", -1))
            if 0 <= dst < self.engine.page_count:
                if self.canvas.focus_active:
                    self.canvas.exit_focus()
                self.canvas.go_to(dst)
                self.toast.show_text("İç bağlantıya gidildi: Sayfa %d" % (dst + 1), 1800)
            return
        if LINK_DIALOG_HOOK is not None:
            LINK_DIALOG_HOOK(target)
            return
        val = str(target.get("url") or target.get("raw_text") or "").strip()
        if not val:
            return
        from ui.dialogs import LinkOpenDialog
        dlg = LinkOpenDialog(val, source=kind or "qr", parent=self)
        dlg.exec_()
        if dlg.copied:
            self.toast.show_text("Adres panoya kopyalandı", 1800)
        elif dlg.opened:
            self.toast.show_text("Tarayıcıda açılıyor...", 1800)

    def _on_canvas_tap(self, page_idx: int, pdf_pt) -> None:
        if self.tool != "pan" or not self.engine.is_open:
            return
        target = self.engine.resolve_target_at_point(page_idx, pdf_pt)
        if target is not None:
            self._present_resolved_target(target)

    def _open_detected_focus_link(self) -> None:
        if self._detected_focus_target is not None:
            self._present_resolved_target(self._detected_focus_target)

    def _on_focus_changed(self, active: bool) -> None:
        if active and self.canvas.focus_rect is not None:
            self._detected_focus_target = self.engine.resolve_target_in_rect(
                self.canvas.page, self.canvas.focus_rect
            )
        else:
            self._detected_focus_target = None
        if active or self._focus_bar is not None:
            self.focus_bar.set_has_link(self._detected_focus_target is not None)
            self.focus_bar.setVisible(active)
            self.focus_bar.adjustSize()
            self.focus_bar.move((self.stage.width() - self.focus_bar.width()) // 2, 20)
            self._raise_overlays()
        self.set_tool("pen" if active else "pan")

    def _on_page_changed(self, i: int) -> None:
        if self.engine.file_path:
            self.recent.update_page(self.engine.file_path, i + 1, flush=False)
            self._page_mem_timer.start()
        if self.drawer.isVisible():
            self.drawer.set_current(i)
        self._sync()

    def undo(self) -> None:
        if self._whiteboard is not None and self._whiteboard.isVisible():
            if not self._whiteboard.undo():
                self.toast.show_text("Tahtada geri alınacak işlem yok", 1200)
            return
        if not self.canvas.undo():
            self.toast.show_text("Geri alınacak işlem yok", 1200)
        self._invalidate_visible_thumbs()
        self.top.set_undo_redo(self.ink.can_undo(), self.ink.can_redo(), has_doc=self.engine.is_open)
        self._schedule_recovery()
        self._update_title()

    def redo(self) -> None:
        if self._whiteboard is not None and self._whiteboard.isVisible():
            if not self._whiteboard.redo():
                self.toast.show_text("Tahtada ileri alınacak işlem yok", 1200)
            return
        if not self.canvas.redo():
            self.toast.show_text("İleri alınacak işlem yok", 1200)
        self._invalidate_visible_thumbs()
        self.top.set_undo_redo(self.ink.can_undo(), self.ink.can_redo(), has_doc=self.engine.is_open)
        self._schedule_recovery()
        self._update_title()

    def _nav(self, d: int) -> None:
        if self._numpad is not None and self._numpad.isVisible():
            return
        if d > 0:
            self.canvas.next_page()
        else:
            self.canvas.prev_page()

    def on_escape(self) -> None:
        if self.open_popup_count() > 0 or (self._selection_bar is not None and self._selection_bar.isVisible()):
            self.close_all_popups(cancel_selection=True)
        elif self._whiteboard is not None and self._whiteboard.isVisible():
            self._whiteboard.close_board()
        elif self._spotlight is not None and self._spotlight.isVisible():
            self._spotlight.close_spotlight()
        elif self.drawer.isVisible():
            self.drawer.hide()
        elif self.canvas.focus_active:
            self.canvas.exit_focus()
        elif self.tool == "focus":
            self.set_tool("pan")
        elif self.presenting:
            self.exit_presentation()

    # ------------------------------------------------------------ numpad / çekmece
    def open_numpad(self, anchor: QWidget) -> None:
        if not self.engine.is_open:
            return
        if self._numpad is not None and self._numpad.isVisible():
            self._numpad.hide()
            return
        self.close_all_popups(except_widget=self._numpad)
        self.numpad.open_for_widget(
            anchor,
            self.canvas.page + 1,
            self._total(),
            self.canvas.view_mode,
            self.canvas.two_page,
        )
        self.numpad.raise_()
        self._sync_popup_app_filter()

    def _max_drawer_width(self) -> int:
        total_w = self.splitter.width() if self.splitter.width() > 200 else self.width()
        pct_cap = int(total_w * 0.38) if total_w > 0 else DRAWER_MAX_W
        return max(DRAWER_MIN_W, min(DRAWER_MAX_W, pct_cap))

    def _update_drawer_constraints(self) -> int:
        max_dw = self._max_drawer_width()
        self.drawer.setMinimumWidth(DRAWER_MIN_W)
        self.drawer.setMaximumWidth(max_dw)
        return max_dw

    def set_drawer_width(self, width_px: int, persist: bool = True) -> int:
        max_dw = self._update_drawer_constraints()
        clamped = max(DRAWER_MIN_W, min(max_dw, int(width_px)))
        self._drawer_width = clamped
        if persist:
            qs = QSettings("Hafizoglu", "TahtaPDF")
            qs.setValue(DRAWER_WIDTH_KEY, clamped)
            qs.sync()
        if self.drawer.isVisible():
            total_w = self.splitter.width() if self.splitter.width() > 200 else self.width()
            rem = max(320, total_w - clamped - SPLITTER_HANDLE_W)
            self._restoring_drawer = True
            try:
                self.splitter.setSizes([clamped, rem])
            finally:
                self._restoring_drawer = False
        return clamped

    def _persist_drawer_width(self, width_px: int) -> None:
        clamped = max(DRAWER_MIN_W, min(DRAWER_MAX_W, int(width_px)))
        self._drawer_width = clamped
        qs = QSettings("Hafizoglu", "TahtaPDF")
        qs.setValue(DRAWER_WIDTH_KEY, clamped)
        qs.sync()

    def _on_splitter_moved(self, pos: int, _index: int) -> None:
        if not getattr(self, "_ready", False) or self._restoring_drawer or not self.drawer.isVisible():
            return
        max_dw = self._update_drawer_constraints()
        clamped = max(DRAWER_MIN_W, min(max_dw, int(pos)))
        self._persist_drawer_width(clamped)

    def _on_drawer_width_changed(self, new_w: int) -> None:
        if not getattr(self, "_ready", False) or self._restoring_drawer or self._in_win_resize:
            return
        if self.drawer.isVisible() and new_w >= DRAWER_MIN_W:
            self._persist_drawer_width(new_w)

    def _on_drawer_shown(self) -> None:
        max_dw = self._update_drawer_constraints()
        target = max(DRAWER_MIN_W, min(max_dw, self._drawer_width))
        old_cw = self.canvas.width()
        if abs(self.drawer.width() - target) > 2:
            total_w = self.splitter.width() if self.splitter.width() > 200 else self.width()
            rem = max(320, total_w - target - SPLITTER_HANDLE_W)
            self._restoring_drawer = True
            try:
                self.splitter.setSizes([target, rem])
            finally:
                self._restoring_drawer = False
        if self.engine.is_open and self.canvas.width() == old_cw:
            self.canvas.schedule_fit_refresh(preserve_scroll=True)

    def _on_drawer_hidden(self) -> None:
        if getattr(self, "_ready", False) and self.engine.is_open:
            self._canvas_w_at_drawer_hide = self.canvas.width()
            QTimer.singleShot(0, self._refit_after_drawer_hide)

    def _refit_after_drawer_hide(self) -> None:
        if self.engine.is_open and self.canvas.width() == getattr(self, "_canvas_w_at_drawer_hide", -1):
            self.canvas.schedule_fit_refresh(preserve_scroll=True)

    def toggle_drawer(self) -> None:
        self.close_all_popups()
        if not self.engine.is_open:
            return
        if self.drawer.isVisible():
            self.drawer.hide()
        else:
            self.drawer.sync_or_refresh(self.canvas.page)
            self.drawer.show()

    # ------------------------------------------------------------ sunum modu (Faz 2)
    def toggle_presentation(self) -> None:
        self.close_all_popups()
        if self.presenting:
            self.exit_presentation()
        else:
            self.enter_presentation()

    def enter_presentation(self) -> None:
        """F5 ve [Sunum] butonu AYNI yolu kullanır. Hap katmanı garanti altındadır."""
        if self.presenting:
            return
        self.presenting = True
        self._drawer_open_before_present = self.drawer.isVisible()
        if self._drawer_open_before_present:
            self.drawer.hide()
        self._was_maximized = self.isMaximized() or not self.isFullScreen()
        self.top.hide()
        if self._update_banner is not None:
            self._update_banner.hide()
        self.showFullScreen()
        self.canvas.edge_tap_nav = True
        self.canvas.set_view_mode("single")    # F5 sunumda yatay slaytlar için otomatik Tek Sayfa görünümü
        self.pill.set_minimized(False)
        self._ensure_pill()
        self._sync()
        # pencere yöneticisi geçişi bitirince tekrar (resizeEvent de çağırır)
        QTimer.singleShot(100, self._ensure_pill)
        QTimer.singleShot(400, self._ensure_pill)

    def _ensure_pill(self) -> None:
        """Hap görünür, tuvalin ÜSTÜNDE ve pencere sınırları içinde olmalı."""
        if not getattr(self, '_ready', False) or not self.presenting or self._ensuring:
            return
        self._ensuring = True
        try:
            self.canvas.lower()
            self.pill.show()
            self.pill.clamp_to_parent()
            self.pill.raise_()
            self._raise_overlays()
        finally:
            self._ensuring = False

    def _raise_overlays(self) -> None:
        for w in (
            self.welcome,
            self._curtain,
            self._spotlight,
            self._whiteboard,
            self._focus_bar,
            self._selection_bar,
            self._pill,
            self._pen_popup,
            self._eraser_popup,
            self._view_popup,
            self._focus_popup,
            self._file_popup,
            self._numpad,
            self.toast,
        ):
            if w is not None:
                w.raise_()

    def resizeEvent(self, e) -> None:  # noqa: N802
        self._in_win_resize = True
        try:
            super().resizeEvent(e)
            if getattr(self, "_ready", False):
                max_dw = self._update_drawer_constraints()
                if self.drawer.isVisible():
                    target = max(DRAWER_MIN_W, min(max_dw, self._drawer_width))
                    total_w = max(target + 320, self.splitter.width() or self.width())
                    self._restoring_drawer = True
                    try:
                        self.splitter.setSizes([target, max(320, total_w - target - SPLITTER_HANDLE_W)])
                    finally:
                        self._restoring_drawer = False
            self._ensure_pill()
        finally:
            self._in_win_resize = False

    def exit_presentation(self) -> None:
        if not self.presenting:
            return
        self.presenting = False
        self.canvas.edge_tap_nav = False
        self.pill.hide()
        self.top.show()
        if self._update_banner is not None and self._pending_update is not None and not self._update_banner_dismissed:
            self._update_banner.show()
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.canvas.set_view_mode("continuous")   # Sunumdan çıkınca normal kesintisiz dikey akışa dön
        if self._drawer_open_before_present and self.engine.is_open:
            self._drawer_open_before_present = False
            self._restoring_drawer = True
            try:
                self.drawer.refresh(self.canvas.page)
                self.drawer.show()
            finally:
                self._restoring_drawer = False
        else:
            self._drawer_open_before_present = False
        QTimer.singleShot(100, self._layout_overlays)

    # ------------------------------------------------------------ dosya
    def open_dialog(self, start_dir: str = "") -> None:
        from core.format_loader import build_open_file_filter
        if not isinstance(start_dir, str):
            start_dir = ""
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Belge veya Görsel Aç",
            start_dir,
            build_open_file_filter(),
        )
        if not paths:
            return
        if len(paths) > 1:
            self.open_files(paths)
        else:
            self.open_file(paths[0])

    def _confirm_unsaved(self) -> bool:
        """True → devam edilebilir."""
        if not self.has_unsaved():
            return True
        mb = QMessageBox(QMessageBox.Question, APP_NAME, "Kaydedilmemiş değişiklikler var.", parent=self)
        save = mb.addButton("Kaydet", QMessageBox.AcceptRole)
        drop = mb.addButton("Kaydetme", QMessageBox.DestructiveRole)
        mb.addButton("Vazgeç", QMessageBox.RejectRole)
        mb.exec_()
        if mb.clickedButton() is save:
            return self.save()
        return mb.clickedButton() is drop

    def open_files(self, paths: Sequence[str]) -> bool:
        """Bir veya birden fazla görseli / belgeyi açar (çoklu görselleri tek sanal PDF'te birleştirir)."""
        if not paths:
            return False
        if not self._confirm_unsaved():
            return False
        prev_path = self.engine.file_path
        self._page_mem_timer.stop()
        self.recent.flush()
        self._clear_recovery(prev_path)
        ok, err = self.engine.open_files(paths)
        if not ok:
            QMessageBox.warning(self, APP_NAME, err)
            return False
        self.ink.clear()
        self._cancel_selection()
        self.drawer.hide()
        rec = self.recent.get(self.engine.file_path) if len(paths) == 1 else None
        start = 0
        if rec and int(rec.get("last_page", 1)) > 1:           # kalınan sayfadan aç
            start = max(0, min(int(rec["last_page"]) - 1, self.engine.page_count - 1))
        self.canvas.reload(start)
        restored = False
        if len(paths) == 1:
            self.recent.touch(self.engine.file_path, self.engine.page_count, start + 1)
            self.drawer.set_bookmarks(self.recent.get_bookmarks(self.engine.file_path))
            restored = self._check_crash_recovery(self.engine.file_path)
        else:
            self.drawer.set_bookmarks([])
        if len(paths) > 1:
            self.toast.show_text("%d görsel birleştirildi (%d sayfa)" % (len(paths), self.engine.page_count), 2400)
        elif start > 0 and not restored:
            self.toast.show_text("Kaldığınız sayfa açıldı: Sayfa %d" % (start + 1), 2600)
        self._update_welcome()
        self._sync()
        self._update_title()
        return True

    def open_file(self, path: str) -> None:
        self.open_files([path])

    def save(self) -> bool:
        if not self.engine.is_open:
            return False
        if not self.has_unsaved() and not self.engine.is_converted_source:
            self.toast.show_text("Kaydedilecek değişiklik yok", 1500)
            return True
        src = self.engine.file_path
        stem, ext = os.path.splitext(src)
        try:
            if self.engine.is_converted_source:
                # Özgün .epub / görsel / .cbz / .cbr dosyasına ASLA dokunma; doğrudan _Cozumlu.pdf üret:
                target_pdf = stem + (".pdf" if stem.endswith("_Cozumlu") else "_Cozumlu.pdf")
                mode = self.engine.save_as(target_pdf, self.ink.burn)
            elif stem.endswith("_Cozumlu"):
                mode = self.engine.save(self.ink.burn)  # zaten çözümlü kopya
            else:
                dlg_cls = SaveChoiceDialog
                if dlg_cls is None:
                    from ui.dialogs import SaveChoiceDialog as dlg_cls
                dlg = dlg_cls(os.path.basename(stem) + "_Cozumlu.pdf", self)
                if dlg.exec_() != dlg.Accepted or not dlg.choice:
                    return False
                if dlg.choice == "copy":
                    mode = self.engine.save_as(stem + "_Cozumlu.pdf", self.ink.burn)
                else:
                    mode = self.engine.save(self.ink.burn)
        except Exception as ex:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, "Kaydedilemedi:\n%s" % ex)
            return False
        self.ink.clear()
        self._clear_recovery(src)
        self._clear_recovery(self.engine.file_path)
        self.canvas.reload(min(self.canvas.page, self.engine.page_count - 1))
        if self.drawer.isVisible():
            self.drawer.refresh(self.canvas.page)
        self.recent.touch(self.engine.file_path, self.engine.page_count, self.canvas.page + 1)
        self.toast.show_text("Kaydedildi: %s" % {"incremental": "fark kaydı", "copy": os.path.basename(self.engine.file_path)}.get(mode, "tam kayıt"))
        self._update_title()
        return True

    def save_as_dialog(self, target_path: str = "") -> bool:
        if not self.engine.is_open:
            return False
        dst = target_path if isinstance(target_path, str) else ""
        if not dst:
            stem = os.path.splitext(self.engine.file_path or "belge")[0]
            default_dst = stem + (".pdf" if stem.endswith("_Cozumlu") else "_Cozumlu.pdf")
            dst, _ = QFileDialog.getSaveFileName(self, "Farklı Kaydet", default_dst, "PDF Dosyaları (*.pdf)")
        if not dst:
            return False
        if not dst.lower().endswith(".pdf"):
            dst += ".pdf"
        src_before = self.engine.file_path
        try:
            self.engine.save_as(dst, self.ink.burn)
        except Exception as ex:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, "Kaydedilemedi:\n%s" % ex)
            return False
        self.ink.clear()
        self._clear_recovery(src_before)
        self._clear_recovery(self.engine.file_path)
        self.canvas.reload(min(self.canvas.page, self.engine.page_count - 1))
        if self.drawer.isVisible():
            self.drawer.refresh(self.canvas.page)
        self.recent.touch(self.engine.file_path, self.engine.page_count, self.canvas.page + 1)
        self.toast.show_text("Farklı kaydedildi: %s" % os.path.basename(self.engine.file_path), 2200)
        self._update_title()
        return True

    def print_document(self) -> bool:
        """Aktif belgeyi üzerindeki çizimler ve metin yamalarıyla birlikte yazdırır (tamamen lazy QtPrintSupport)."""
        if not self.engine.is_open or self.engine.page_count <= 0:
            return False
        try:
            from PyQt5.QtPrintSupport import QPrintDialog, QPrinter
        except Exception:
            # Gömülü vendor_qt ortamında QtPrintSupport yoksa çizimleri işleyip CUPS (lp) ile yazdır
            import shutil
            import subprocess
            import tempfile
            tmp_pdf = os.path.join(tempfile.gettempdir(), "tahtapdf_print_tmp.pdf")
            try:
                self.engine.save_as(tmp_pdf, self.ink.burn)
                if shutil.which("lp"):
                    subprocess.Popen(["lp", tmp_pdf], stdin=subprocess.DEVNULL)
                    self.toast.show_text("Belge sistem yazıcısına (CUPS) gönderildi", 2400)
                    return True
            except Exception as ex:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, "Yazdırma başlatılamadı:\n%s" % ex)
                return False
            self.toast.show_text("Sistemde yazıcı modülü (QtPrintSupport/CUPS) bulunamadı", 2600)
            return False

        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(os.path.basename(self.engine.file_path or "TahtaPDF"))
        if PRINT_DIALOG_HOOK is not None:
            if not PRINT_DIALOG_HOOK(printer, self):
                return False
        else:
            dlg = QPrintDialog(printer, self)
            dlg.setWindowTitle("Belgeyi Yazdır — %s" % APP_NAME)
            if dlg.exec_() != dlg.Accepted:
                return False

        from PyQt5.QtGui import QPainter
        from ui.canvas_view import paint_stroke, paint_text_patch

        from_pg = max(1, printer.fromPage()) if printer.fromPage() > 0 else 1
        to_pg = min(self.engine.page_count, printer.toPage()) if printer.toPage() > 0 else self.engine.page_count
        if to_pg < from_pg:
            from_pg, to_pg = 1, self.engine.page_count

        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.warning(self, APP_NAME, "Yazıcıya çizim başlatılamadı.")
            return False
        try:
            pr_rect = painter.viewport()
            for idx, pg in enumerate(range(from_pg - 1, to_pg)):
                if idx > 0:
                    printer.newPage()
                sz = self.engine.get_page_size(pg)
                pw, ph = max(1.0, sz.width()), max(1.0, sz.height())
                scale_fit = min(pr_rect.width() / pw, pr_rect.height() / ph)
                draw_w, draw_h = pw * scale_fit, ph * scale_fit
                ox = (pr_rect.width() - draw_w) / 2.0
                oy = (pr_rect.height() - draw_h) / 2.0
                render_scale = max(1.5, min(3.0, draw_w / pw))
                pix = self.engine.get_page_pixmap(pg, render_scale, 1.0)
                if pix is not None:
                    painter.drawPixmap(QRectF(ox, oy, draw_w, draw_h), pix, QRectF(0, 0, pix.width(), pix.height()))
                for ptch in self.ink.patches_on(pg):
                    x0, y0, x1, y1 = ptch.bounds()
                    sr = QRectF(ox + x0 * scale_fit, oy + y0 * scale_fit, (x1 - x0) * scale_fit, (y1 - y0) * scale_fit)
                    paint_text_patch(painter, ptch, sr, scale_fit, show_hint=False)
                for s in self.ink.strokes(pg):
                    paint_stroke(painter, s, scale_fit, ox, oy)
        finally:
            painter.end()
        self.toast.show_text("Yazdırma tamamlandı (%d sayfa)" % (to_pg - from_pg + 1), 2200)
        return True

    # ------------------------------------------------------------ sayfa düzenleme (Faz 3)
    def _structure_done(self, page: int) -> None:
        self.canvas.reload(page)
        if self.drawer.isVisible():
            self.drawer.refresh(self.canvas.page)
        self._sync()
        self._update_title()

    def add_blank_page(self) -> None:
        if not self.engine.is_open:
            return
        from ui.dialogs import BlankPageDialog
        dlg = BlankPageDialog(self.canvas.page + 1, self._total(), self)
        if dlg.exec_() != dlg.Accepted:
            return
        at = self.engine.insert_blank_pages(dlg.insert_at, dlg.kind, dlg.count)
        self.ink.on_pages_inserted(at, dlg.count)
        self._structure_done(at)
        self.set_tool("pen")
        self.toast.show_text("%d boş sayfa eklendi (Sayfa %d)" % (dlg.count, at + 1))

    def add_pdf(self) -> None:
        if not self.engine.is_open:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Eklenecek PDF", "", "PDF Dosyaları (*.pdf)")
        if not path:
            return
        try:
            m = self.engine.pdf_page_count(path)
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, "PDF okunamadı:\n%s" % ex)
            return
        from ui.dialogs import InsertPdfDialog
        dlg = InsertPdfDialog(path, m, self.canvas.page + 1, self._total(), self)
        if dlg.exec_() != dlg.Accepted:
            return
        try:
            n = self.engine.insert_pdf_pages(path, dlg.insert_at, dlg.from_page, dlg.to_page)
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, "Eklenemedi:\n%s" % ex)
            return
        self.ink.on_pages_inserted(dlg.insert_at, n)
        self._structure_done(dlg.insert_at)
        self.toast.show_text("%d sayfa eklendi (Sayfa %d)" % (n, dlg.insert_at + 1))

    def select_range(self) -> None:
        from ui.dialogs import RangeSelectDialog
        dlg = RangeSelectDialog(self._total(), self)
        if dlg.exec_() == dlg.Accepted:
            self.drawer.select_range(dlg.start, dlg.end)

    def _confirm(self, text: str) -> bool:
        mb = QMessageBox(QMessageBox.Question, APP_NAME, text, parent=self)
        yes = mb.addButton("Evet, Sil", QMessageBox.DestructiveRole)
        mb.addButton("Vazgeç", QMessageBox.RejectRole)
        mb.exec_()
        return mb.clickedButton() is yes

    def delete_page(self, i: int) -> None:
        if self.engine.page_count <= 1:
            QMessageBox.warning(self, APP_NAME, "Belgede en az 1 sayfa kalmalıdır.")
            return
        if self._confirm("Sayfa %d silinsin mi?" % (i + 1)):
            self._do_delete([i])

    def delete_pages_many(self, indices: list) -> None:
        if len(set(indices)) >= self.engine.page_count:
            QMessageBox.warning(self, APP_NAME, "Tüm sayfalar silinemez: belgede en az 1 sayfa kalmalıdır.")
            return
        if self._confirm("Seçilen %d sayfa silinsin mi?" % len(indices)):
            self._do_delete(indices)

    def _do_delete(self, indices) -> None:
        idx = sorted(set(indices))
        try:
            self.engine.delete_pages(idx)
        except ValueError as ex:
            QMessageBox.warning(self, APP_NAME, str(ex))
            return
        self.ink.on_pages_deleted(set(idx))
        self._structure_done(min(idx[0], self.engine.page_count - 1))
        self.toast.show_text("%d sayfa silindi" % len(idx))

    def _finish_rotate(self, indices: Sequence[int], deg: int, stay_page: int, all_pages: bool = False) -> None:
        if not self.engine.is_open:
            return
        valid = sorted({int(i) for i in indices if 0 <= int(i) < self.engine.page_count})
        if not valid:
            return
        old_sizes = {}
        for pg in valid:
            if self.ink.strokes(pg) or self.ink.patches_on(pg):
                sz = self.engine.get_page_size(pg)
                old_sizes[pg] = (sz.width(), sz.height())
        if all_pages:
            self.engine.rotate_all_pages(deg)
        else:
            self.engine.rotate_pages(valid, deg)
        for pg, (w, h) in old_sizes.items():
            self.ink.on_rotate(pg, deg, w, h)
        self.canvas.reload(stay_page)
        self.drawer.invalidate_thumbs(None if all_pages else valid)
        self._sync()
        self._update_title()
        if all_pages:
            self.toast.show_text("Tüm sayfalar (%d) döndürüldü" % len(valid), 2000)
        elif len(valid) > 1:
            self.toast.show_text("%d sayfa döndürüldü" % len(valid), 2000)
        else:
            self.toast.show_text("Sayfa %d döndürüldü" % (valid[0] + 1), 1800)

    def rotate_page(self, i: int, deg: int) -> None:
        self._finish_rotate([i], deg, stay_page=i, all_pages=False)

    def rotate_pages(self, indices: list, deg: int) -> None:
        self._finish_rotate(indices, deg, stay_page=self.canvas.page, all_pages=False)

    def rotate_all_pages(self, deg: int) -> None:
        if not self.engine.is_open or self.engine.page_count <= 0:
            return
        self._finish_rotate(range(self.engine.page_count), deg, stay_page=self.canvas.page, all_pages=True)

    # ------------------------------------------------------------ sürükle-bırak / kapanış
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls():
            from core.format_loader import is_supported_path
            if any(is_supported_path(u.toLocalFile()) for u in e.mimeData().urls()):
                e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        from core.format_loader import is_image_path, is_supported_path
        files = [u.toLocalFile() for u in e.mimeData().urls() if is_supported_path(u.toLocalFile())]
        if not files:
            return
        if len(files) > 1 and all(is_image_path(f) for f in files):
            self.open_files(files)
        else:
            self.open_file(files[0])

    def maybe_show_first_run_setup(self, force: bool = False) -> bool:
        """Linux ilk çalıştırmada masaüstü kısayolu ve varsayılan PDF okuyucu onay penceresini açar."""
        if not force and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return False
        qs = QSettings("Hafizoglu", "TahtaPDF")
        done = str(qs.value(_FIRST_RUN_SETTINGS_KEY, "false")).lower() in ("true", "1")
        if done and not force:
            return False
        from ui.dialogs import FirstRunSetupDialog
        dlg = FirstRunSetupDialog(self, settings=qs)
        if dlg.exec_() == dlg.Accepted:
            self.toast.show_text("TahtaPDF masaüstü ve PDF tercihleri uygulandı", 2600)
            return True
        return False

    def closeEvent(self, e) -> None:  # noqa: N802
        if self._confirm_unsaved():
            if getattr(self, "_app_filter_installed", False):
                _app = QApplication.instance()
                if _app is not None:
                    _app.removeEventFilter(self)
                self._app_filter_installed = False
            self._auto_update_timer.stop()
            self._page_mem_timer.stop()
            self.recent.flush()
            self._clear_recovery(self.engine.file_path)
            self.engine.close()
            e.accept()
        else:
            e.ignore()
