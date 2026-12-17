# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Çekirdek PDF Motoru ve 3 Sayfalık Kayan Pencere Önbelleği (Sliding Window Cache).

Pardus ETAP 19/21/23/25 (Python 3.7+, eski ve yeni PyMuPDF sürümleri) ve
Faz 1 Etkileşimli Tahta (Intel i3 2. Nesil, 4 GB RAM) kısıtlarına tam uyumludur.
"""

import math
import os
import shutil
from typing import Dict, List, Optional, Sequence, Set, Tuple

from PyQt5.QtCore import QObject, QRectF, QSizeF, QTimer, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap


_FITZ_MOD = None


def _get_fitz():
    """PyMuPDF (fitz) C++ kütüphanesini ilk belge işlemine kadar gecikmeli (lazy) yükler."""
    global _FITZ_MOD
    if _FITZ_MOD is None:
        import fitz as _f
        _FITZ_MOD = _f
    return _FITZ_MOD


# 4 GB RAM'li Faz 1 tahtaları korurken 4K / kesirli HiDPI netliği sunan tek sayfa üst piksel kenar sınırı:
MAX_RENDER_DIM = 3840

# Tam sayfa önbelleğinde tek bir sayfanın maksimum piksel alanı (~8.3 MP -> 3840x2160 tavan).
MAX_CACHED_PAGE_PIXELS = 8300000

# Yakınlaştırma (clip render) için maksimum görünüm piksel alanı
MAX_CLIP_PIXELS = 8300000


class FitzCompat(object):
    """Eski (1.14-1.18) ve yeni (1.19+) PyMuPDF (fitz) sürümleri arası uyumluluk köprüsü."""

    @staticmethod
    def open_document(file_path: str):
        return _get_fitz().open(file_path)

    @staticmethod
    def get_page_count(doc) -> int:
        count = getattr(doc, "page_count", None)
        if isinstance(count, int):
            return count
        return len(doc)

    @staticmethod
    def is_encrypted(doc) -> bool:
        needs_pass = getattr(doc, "needs_pass", False)
        if isinstance(needs_pass, int):
            return bool(needs_pass)
        return bool(needs_pass) or bool(getattr(doc, "is_encrypted", False))

    @staticmethod
    def load_page(doc, page_index: int):
        if hasattr(doc, "load_page"):
            return doc.load_page(page_index)
        if hasattr(doc, "loadPage"):
            return doc.loadPage(page_index)
        return doc[page_index]

    @staticmethod
    def get_page_rect(page) -> QRectF:
        rect = page.rect
        return QRectF(float(rect.x0), float(rect.y0), float(rect.width), float(rect.height))

    @staticmethod
    def fast_page_size(doc, page_index: int) -> QSizeF:
        """Sayfa içerik ağacını yüklemeden (load_page olmadan) PDF sayfa boyutunu çok hızlı okur."""
        try:
            if hasattr(doc, "page_cropbox"):
                cb = doc.page_cropbox(page_index)
                w, h = float(cb.width), float(cb.height)
                rot = int(doc.page_rotation(page_index)) % 360 if hasattr(doc, "page_rotation") else 0
                if rot in (90, 270):
                    w, h = h, w
                if w > 0.5 and h > 0.5:
                    return QSizeF(max(1.0, w), max(1.0, h))
        except Exception:
            pass
        page = FitzCompat.load_page(doc, page_index)
        rect = FitzCompat.get_page_rect(page)
        return QSizeF(max(1.0, rect.width()), max(1.0, rect.height()))

    @staticmethod
    def render_pixmap(
        page,
        scale_x: float,
        scale_y: float,
        clip_rect: Optional[QRectF] = None,
        alpha: bool = False,
    ):
        _f = _get_fitz()
        matrix = _f.Matrix(scale_x, scale_y)
        fitz_clip = None
        if clip_rect is not None and not clip_rect.isEmpty():
            page_bounds = page.rect
            x0 = max(float(page_bounds.x0), float(clip_rect.left()))
            y0 = max(float(page_bounds.y0), float(clip_rect.top()))
            x1 = min(float(page_bounds.x1), float(clip_rect.right()))
            y1 = min(float(page_bounds.y1), float(clip_rect.bottom()))
            if x1 > x0 and y1 > y0:
                fitz_clip = _f.Rect(x0, y0, x1, y1)

        if hasattr(page, "get_pixmap"):
            return page.get_pixmap(matrix=matrix, clip=fitz_clip, alpha=alpha)
        return page.getPixmap(matrix=matrix, clip=fitz_clip, alpha=alpha)

    @staticmethod
    def pixmap_to_qimage(fitz_pix) -> QImage:
        """
        fitz.Pixmap belleğinden %100 bağımsız ve 32-bit satır hizalı (scanline-aligned) derin QImage kopyası üretir.
        fitz_pix GC tarafından silinse dahi QImage asla serbest kalmış C belleğine erişmez.
        """
        w = int(getattr(fitz_pix, "width", 0))
        h = int(getattr(fitz_pix, "height", 0))
        stride = int(getattr(fitz_pix, "stride", 0))
        if w <= 0 or h <= 0 or stride <= 0:
            img = QImage(1, 1, QImage.Format_RGB32)
            img.fill(0xFFFFFFFF)
            return img

        has_alpha = bool(getattr(fitz_pix, "alpha", 0))
        n_chan = int(getattr(fitz_pix, "n", 4 if has_alpha else 3))
        raw_bytes = bytes(fitz_pix.samples)

        if n_chan == 1:
            fmt = QImage.Format_Grayscale8
        elif has_alpha:
            fmt = QImage.Format_RGBA8888
        else:
            fmt = QImage.Format_RGB888

        # Qt5 QImage dış tampon kurucusu her satırın (stride) 4-bayt hizalı olmasını şart koşar!
        if stride % 4 == 0 and len(raw_bytes) >= stride * h:
            qimage = QImage(raw_bytes, w, h, stride, fmt).copy()
            del raw_bytes
            return qimage

        # Stride 4'ün katı değilse (örn. tekil genişlikli RGB888 / Grayscale8), 4-bayt hizalı tampona satır satır kopyala:
        row_bytes = w * n_chan
        aligned_stride = (row_bytes + 3) & ~3
        aligned_buf = bytearray(aligned_stride * h)
        for yy in range(h):
            src_off = yy * stride
            dst_off = yy * aligned_stride
            aligned_buf[dst_off:dst_off + row_bytes] = raw_bytes[src_off:src_off + row_bytes]
        owned = bytes(aligned_buf)
        qimage = QImage(owned, w, h, aligned_stride, fmt).copy()
        del owned, aligned_buf, raw_bytes
        return qimage

    @staticmethod
    def pixmap_to_qpixmap(fitz_pix, device_pixel_ratio: float = 1.0) -> QPixmap:
        qimage = FitzCompat.pixmap_to_qimage(fitz_pix)
        qpixmap = QPixmap.fromImage(qimage)
        if device_pixel_ratio > 1.0:
            qpixmap.setDevicePixelRatio(device_pixel_ratio)
        del qimage
        return qpixmap


class SlidingWindowCache(object):
    """
    Bellekte görünür sayfaları ve hemen alt/üst komşularını tutan
    en fazla 4 sayfalık kayan pencere önbelleği.
    """

    MAX_PAGES = 4

    def __init__(self) -> None:
        # page_index -> (scale_key_milli, QPixmap)
        self._entries = {}  # type: Dict[int, Tuple[int, QPixmap]]
        self._window_override = None  # type: Optional[Set[int]]

    def set_window_override(self, indices: Optional[Set[int]]) -> None:
        self._window_override = set(indices) if indices is not None else None

    def allowed_indices(self, active_page: int, total_pages: int) -> Set[int]:
        allowed = set()  # type: Set[int]
        if total_pages <= 0:
            return allowed
        if self._window_override is not None:
            for idx in self._window_override:
                if 0 <= idx < total_pages:
                    allowed.add(idx)
            if allowed:
                return allowed
        for candidate in (active_page - 1, active_page, active_page + 1, active_page + 2):
            if 0 <= candidate < total_pages:
                allowed.add(candidate)
        return allowed

    def enforce_window(self, active_page: int, total_pages: int) -> None:
        """Pencere dışına çıkan tüm sayfaları anında bellekten siler."""
        allowed = self.allowed_indices(active_page, total_pages)
        stale_keys = [idx for idx in self._entries.keys() if idx not in allowed]
        for idx in stale_keys:
            self._entries.pop(idx, None)
        while len(self._entries) > self.MAX_PAGES:
            farthest = max(self._entries.keys(), key=lambda k: abs(k - active_page))
            self._entries.pop(farthest, None)

    def get(self, page_index: int, scale_key: Optional[int] = None) -> Optional[QPixmap]:
        item = self._entries.get(page_index)
        if item is None:
            return None
        cached_scale_key, pixmap = item
        if scale_key is not None and abs(cached_scale_key - scale_key) > 25:
            return None
        return pixmap

    def get_any_scale(self, page_index: int) -> Optional[QPixmap]:
        """Ölçek değişimi sırasında anlık ön-çizim için mevcut önbellek görselini döndürür."""
        item = self._entries.get(page_index)
        if item is None:
            return None
        return item[1]

    def put(
        self,
        page_index: int,
        scale_key: int,
        pixmap: QPixmap,
        active_page: int,
        total_pages: int,
    ) -> None:
        allowed = self.allowed_indices(active_page, total_pages)
        if page_index not in allowed:
            return
        self.enforce_window(active_page, total_pages)
        self._entries[page_index] = (scale_key, pixmap)
        # Güvenlik sınırı: hiçbir koşulda 3 sayfayı aşma
        while len(self._entries) > self.MAX_PAGES:
            farthest = max(self._entries.keys(), key=lambda k: abs(k - active_page))
            self._entries.pop(farthest, None)

    def invalidate_page(self, page_index: int) -> None:
        self._entries.pop(page_index, None)

    def clear(self) -> None:
        self._entries.clear()
        self._window_override = None

    @property
    def cached_pages(self) -> List[int]:
        return sorted(self._entries.keys())

    def __len__(self) -> int:
        return len(self._entries)


class PdfEngine(QObject):
    """
    Ana PDF belge yöneticisi, 3 sayfa Sliding Window önbellekleme ve
    QTimer.singleShot(25, ...) tabanlı komşu sayfa ön-hazırlama motoru.
    """

    document_loaded = pyqtSignal(str, int)          # (dosya_yolu, toplam_sayfa)
    document_closed = pyqtSignal()
    neighbor_cached = pyqtSignal(int)               # ön-hazırlanan sayfa indeksi
    page_rects_refined = pyqtSignal()               # büyük PDF'lerde arka plan sayfa boyutu güncellemesi

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super(PdfEngine, self).__init__(parent)
        self._doc = None
        self._file_path = None  # type: Optional[str]
        self._is_converted_source = False
        self._temp_dir = None  # type: Optional[str]
        self._page_count = 0
        self._active_page = 0
        self._last_step_dir = 1
        self._base_scale = 1.0
        self._dpr = 1.0
        self._cache = SlidingWindowCache()
        self._page_size_cache = {}  # type: Dict[int, QSizeF]
        self._page_rects = []  # type: List[QSizeF]
        self._rects_generation = 0
        self._prefetch_generation = 0
        self._prefetch_queue = []  # type: List[int]

    @property
    def is_open(self) -> bool:
        return self._doc is not None and self._page_count > 0

    @property
    def file_path(self) -> Optional[str]:
        return self._file_path

    @property
    def file_name(self) -> str:
        if not self._file_path:
            return ""
        return os.path.basename(self._file_path)

    @property
    def is_converted_source(self) -> bool:
        """Kaynak belge PDF dışındaki bir biçimden (.epub, görsel, .cbz vb.) dönüştürüldüyse True döner."""
        return bool(self._is_converted_source)

    @property
    def page_count(self) -> int:
        return self._page_count

    @property
    def active_page(self) -> int:
        return self._active_page

    @property
    def cached_page_indices(self) -> List[int]:
        return self._cache.cached_pages

    @property
    def page_rects(self) -> List[QSizeF]:
        """Belgedeki tüm sayfaların punto (pt) cinsinden hızlı sanal boyut tablosu (render etmez)."""
        return list(self._page_rects)

    def _rebuild_page_rects(self) -> None:
        self._rects_generation += 1
        gen = self._rects_generation
        self._page_size_cache.clear()
        self._page_rects = []
        if not self.is_open:
            return
        sync_limit = self._page_count if self._page_count <= 96 else 64
        for idx in range(sync_limit):
            sz = FitzCompat.fast_page_size(self._doc, idx)
            self._page_rects.append(sz)
            self._page_size_cache[idx] = sz
        if sync_limit < self._page_count:
            ref_sz = self._page_rects[0] if self._page_rects else QSizeF(595.0, 842.0)
            self._page_rects.extend([QSizeF(ref_sz)] * (self._page_count - sync_limit))
            QTimer.singleShot(0, lambda g=gen, st=sync_limit: self._refine_page_rects_chunk(g, st))

    def _refine_page_rects_chunk(self, gen: int, start_idx: int) -> None:
        if gen != self._rects_generation or not self.is_open:
            return
        end_idx = min(self._page_count, start_idx + 128)
        changed = False
        for idx in range(start_idx, end_idx):
            sz = self._page_size_cache.get(idx)
            if sz is None:
                sz = FitzCompat.fast_page_size(self._doc, idx)
                self._page_size_cache[idx] = sz
            old = self._page_rects[idx]
            if abs(old.width() - sz.width()) > 0.25 or abs(old.height() - sz.height()) > 0.25:
                self._page_rects[idx] = sz
                changed = True
        if changed:
            self.page_rects_refined.emit()
        if end_idx < self._page_count and gen == self._rects_generation:
            QTimer.singleShot(0, lambda g=gen, st=end_idx: self._refine_page_rects_chunk(g, st))

    def open_files(self, file_paths: Sequence[str]) -> Tuple[bool, str]:
        """Bir veya birden fazla desteklenen dosyayı (PDF, EPUB, görseller, CBZ/CBR vb.) açar."""
        if not file_paths:
            return False, "Açılacak dosya seçilmedi."
        from core.format_loader import load_paths_as_fitz_doc

        new_doc, src_path, is_conv, temp_dir, err_msg = load_paths_as_fitz_doc(file_paths)
        if new_doc is None:
            return False, err_msg or "Dosya açılamadı."

        if FitzCompat.is_encrypted(new_doc):
            try:
                new_doc.close()
            except Exception:
                pass
            if temp_dir and os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            return False, "Bu PDF dosyası parola korumalıdır."

        count = FitzCompat.get_page_count(new_doc)
        if count <= 0:
            try:
                new_doc.close()
            except Exception:
                pass
            if temp_dir and os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            return False, "PDF belgesinde geçerli sayfa bulunamadı."

        self.close()
        self._doc = new_doc
        self._file_path = os.path.abspath(src_path)
        self._is_converted_source = bool(is_conv)
        self._temp_dir = temp_dir
        self._page_count = count
        self._active_page = 0
        self._last_step_dir = 1
        self._structural_dirty = False
        self._rebuild_page_rects()
        self.document_loaded.emit(self._file_path, self._page_count)
        return True, ""

    def open_file(self, file_path: str) -> Tuple[bool, str]:
        """Belge/görsel dosyasını açar. (başarılı_mı, hata_mesajı) döndürür."""
        if not file_path or not os.path.isfile(file_path):
            return False, "Dosya bulunamadı: {}".format(file_path)
        return self.open_files([file_path])

    def close(self) -> None:
        """Açık belgeyi kapatır, geçici dönüştürme dosyalarını ve önbelleği tamamen boşaltır."""
        self._rects_generation += 1
        self._prefetch_generation += 1
        self._prefetch_queue = []
        self._cache.clear()
        self._page_size_cache.clear()
        self._page_rects = []
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
        if self._temp_dir and os.path.isdir(self._temp_dir):
            shutil.rmtree(self._temp_dir, ignore_errors=True)
        was_open = self._doc is not None
        self._doc = None
        self._file_path = None
        self._is_converted_source = False
        self._temp_dir = None
        self._page_count = 0
        self._active_page = 0
        if was_open:
            self.document_closed.emit()

    def get_page_size(self, page_index: Optional[int] = None) -> QSizeF:
        """Sayfanın PDF punto (pt) cinsinden boyutunu döndürür."""
        if not self.is_open:
            return QSizeF(595.0, 842.0)
        idx = self._active_page if page_index is None else page_index
        idx = max(0, min(self._page_count - 1, idx))
        cached = self._page_size_cache.get(idx)
        if cached is not None:
            return cached
        size = FitzCompat.fast_page_size(self._doc, idx)
        self._page_size_cache[idx] = size
        if idx < len(self._page_rects):
            self._page_rects[idx] = size
        return size

    def set_active_page(self, page_index: int) -> int:
        """Aktif sayfayı günceller ve 4 sayfalık kayan pencere dışını temizler."""
        if not self.is_open:
            return 0
        clamped = max(0, min(self._page_count - 1, int(page_index)))
        if clamped != self._active_page:
            self._last_step_dir = 1 if clamped > self._active_page else -1
            self._active_page = clamped
        self.cancel_prefetch()
        self._cache.set_window_override(None)
        self._cache.enforce_window(self._active_page, self._page_count)
        return self._active_page

    def set_viewport_pages(self, visible_pages: List[int], active_page: int) -> int:
        """Kesintisiz dikey akışta görünür sayfaları ve N+1 / komşu sayfaları 4 sayfalık pencerede tutar."""
        if not self.is_open:
            return 0
        clamped = max(0, min(self._page_count - 1, int(active_page)))
        if clamped != self._active_page:
            self._last_step_dir = 1 if clamped > self._active_page else -1
            self._active_page = clamped
        vis = [p for p in visible_pages if 0 <= p < self._page_count]
        if not vis:
            vis = [clamped]
        dedup_vis = list(dict.fromkeys(vis))
        if len(dedup_vis) > SlidingWindowCache.MAX_PAGES:
            ordered = sorted(dedup_vis, key=lambda p: (abs(p - clamped), p))[:SlidingWindowCache.MAX_PAGES]
        else:
            ordered = list(dedup_vis)
        below = max(dedup_vis) + 1
        above = min(dedup_vis) - 1
        if self._last_step_dir >= 0:
            neighbors = [below, below + 1, above, above - 1]
        else:
            # Geri giderken de ileri sayfa (N+1) ön-hazırlamasına yer bırak
            neighbors = [below, above, below + 1, above - 1] if len(ordered) <= 2 else [above, below]
        for nb in neighbors:
            if 0 <= nb < self._page_count and nb not in ordered and len(ordered) < SlidingWindowCache.MAX_PAGES:
                ordered.append(nb)
        window_set = set(ordered[:SlidingWindowCache.MAX_PAGES])
        self.cancel_prefetch()
        self._cache.set_window_override(window_set)
        self._cache.enforce_window(self._active_page, self._page_count)
        return self._active_page

    def _schedule_explicit_prefetch(self, candidates: List[int]) -> None:
        if not self.is_open:
            return
        self._prefetch_generation += 1
        current_gen = self._prefetch_generation
        self._prefetch_queue = [p for p in candidates if 0 <= p < self._page_count]
        if self._prefetch_queue:
            QTimer.singleShot(25, lambda gen=current_gen: self._run_prefetch_step(gen))

    def _compute_safe_render_scale(self, page_size: QSizeF, requested_scale: float, dpr: float) -> float:
        """Tam sayfa önbellek görselinin MAX_RENDER_DIM (3840 px) ve RAM bütçesini aşmamasını sağlar."""
        raw_scale = max(0.15, requested_scale * max(1.0, float(dpr)))
        max_dim_pt = max(1.0, float(page_size.width()), float(page_size.height()))
        if max_dim_pt * raw_scale > float(MAX_RENDER_DIM):
            raw_scale = float(MAX_RENDER_DIM) / max_dim_pt
        est_pixels = (page_size.width() * raw_scale) * (page_size.height() * raw_scale)
        if est_pixels > MAX_CACHED_PAGE_PIXELS and est_pixels > 0:
            cap_factor = math.sqrt(float(MAX_CACHED_PAGE_PIXELS) / float(est_pixels))
            raw_scale *= cap_factor
        return raw_scale

    @staticmethod
    def _scale_to_key(raw_pixel_scale: float) -> int:
        return int(round(raw_pixel_scale * 1000.0))

    def get_page_pixmap(
        self,
        page_index: int,
        base_scale: float,
        dpr: float = 1.0,
    ) -> Optional[QPixmap]:
        """
        İstenen sayfanın QPixmap görüntüsünü döndürür.
        Önbellekte varsa anında verir; yoksa üretip 3 sayfalık pencereye yazar.
        """
        if not self.is_open or not (0 <= page_index < self._page_count):
            return None

        dpr = max(1.0, float(dpr))
        base_scale = max(0.15, float(base_scale))
        scale_changed = (
            abs(base_scale - self._base_scale) > 0.02
            or abs(dpr - self._dpr) > 0.02
        )
        self._base_scale = base_scale
        self._dpr = dpr

        page_size = self.get_page_size(page_index)
        raw_scale = self._compute_safe_render_scale(page_size, base_scale, dpr)
        scale_key = self._scale_to_key(raw_scale)

        self._cache.enforce_window(self._active_page, self._page_count)
        cached = self._cache.get(page_index, scale_key)
        if cached is not None:
            return cached

        pixmap = self._render_page_internal(page_index, raw_scale, dpr)
        if pixmap is not None:
            self._cache.put(page_index, scale_key, pixmap, self._active_page, self._page_count)
        return pixmap

    def get_fallback_pixmap(self, page_index: int) -> Optional[QPixmap]:
        """Yakınlaştırma geçişi sırasında önbellekteki mevcut ölçekli görseli döndürür."""
        return self._cache.get_any_scale(page_index)

    def render_clip_pixmap(
        self,
        page_index: int,
        pdf_clip_rect: QRectF,
        zoom_scale: float,
        dpr: float = 1.0,
    ) -> Optional[QPixmap]:
        """
        Yüksek yakınlaştırmada veya Faz 3 'Odakla' aracında sayfanın yalnızca görünür/seçili
        bölgesini (clip) yüksek keskinlikte render eder.
        """
        if not self.is_open or not (0 <= page_index < self._page_count):
            return None
        if pdf_clip_rect.isEmpty():
            return None

        dpr = max(1.0, float(dpr))
        raw_scale = max(0.2, float(zoom_scale) * dpr)
        max_clip_dim = max(1.0, float(pdf_clip_rect.width()), float(pdf_clip_rect.height()))
        if max_clip_dim * raw_scale > float(MAX_RENDER_DIM):
            raw_scale = float(MAX_RENDER_DIM) / max_clip_dim
        est_pixels = (pdf_clip_rect.width() * raw_scale) * (pdf_clip_rect.height() * raw_scale)
        if est_pixels > MAX_CLIP_PIXELS and est_pixels > 0:
            raw_scale *= math.sqrt(float(MAX_CLIP_PIXELS) / float(est_pixels))

        try:
            page = FitzCompat.load_page(self._doc, page_index)
            fitz_pix = FitzCompat.render_pixmap(
                page,
                raw_scale,
                raw_scale,
                clip_rect=pdf_clip_rect,
                alpha=False,
            )
            effective_dpr = raw_scale / max(0.05, float(zoom_scale))
            qpix = FitzCompat.pixmap_to_qpixmap(fitz_pix, effective_dpr)
            del fitz_pix
            return qpix
        except Exception:
            return None

    def _render_page_internal(
        self,
        page_index: int,
        raw_pixel_scale: float,
        dpr: float,
    ) -> Optional[QPixmap]:
        if not self.is_open:
            return None
        try:
            page = FitzCompat.load_page(self._doc, page_index)
            fitz_pix = FitzCompat.render_pixmap(
                page,
                raw_pixel_scale,
                raw_pixel_scale,
                clip_rect=None,
                alpha=False,
            )
            effective_dpr = raw_pixel_scale / max(0.05, float(self._base_scale))
            qpix = FitzCompat.pixmap_to_qpixmap(fitz_pix, effective_dpr)
            del fitz_pix
            return qpix
        except Exception:
            return None

    def schedule_neighbor_prefetch(self, delay_ms: int = 350) -> None:
        """
        Komşu sayfaları ([aktif + 1, aktif - 1]) kullanıcı hareketsiz kalınca
        QTimer.singleShot(delay_ms, ...) ile sırayla önbelleğe hazırlar.
        """
        if not self.is_open:
            return

        self._prefetch_generation += 1
        current_gen = self._prefetch_generation

        nxt = self._active_page + 1
        prv = self._active_page - 1
        candidates = []  # type: List[int]
        for idx in (nxt, prv) if self._last_step_dir >= 0 else (prv, nxt):
            if 0 <= idx < self._page_count and idx != self._active_page:
                if idx not in candidates:
                    candidates.append(idx)

        self._prefetch_queue = candidates
        if self._prefetch_queue:
            QTimer.singleShot(max(0, int(delay_ms)), lambda gen=current_gen: self._run_prefetch_step(gen))

    def cancel_prefetch(self) -> None:
        """Bekleyen ön-hazırlama kuyruğunu sıfırlar (hızlı sayfa çevirme veya çizimde)."""
        self._prefetch_generation += 1
        self._prefetch_queue = []

    def is_page_cached(self, page_index: int, base_scale: float, dpr: float = 1.0) -> bool:
        """Verilen sayfanın istenen yakınlaştırma oranıyla önbellekte hazır olup olmadığını döndürür."""
        if not self.is_open or not (0 <= page_index < self._page_count):
            return False
        page_size = self.get_page_size(page_index)
        raw_scale = self._compute_safe_render_scale(page_size, max(0.15, float(base_scale)), max(1.0, float(dpr)))
        scale_key = self._scale_to_key(raw_scale)
        return self._cache.get(page_index, scale_key) is not None

    def prerender_page(self, page_index: int, base_scale: float, dpr: float = 1.0) -> bool:
        """
        Belirtilen komşu sayfayı 4 sayfalık SlidingWindowCache sınırını aşmadan
        istenen yakınlaştırma oranıyla sessizce ön-hazırlar.
        """
        if not self.is_open or not (0 <= page_index < self._page_count):
            return False
        dpr = max(1.0, float(dpr))
        base_scale = max(0.15, float(base_scale))
        allowed = self._cache.allowed_indices(self._active_page, self._page_count)
        if page_index not in allowed:
            return False
        page_size = self.get_page_size(page_index)
        raw_scale = self._compute_safe_render_scale(page_size, base_scale, dpr)
        scale_key = self._scale_to_key(raw_scale)
        if self._cache.get(page_index, scale_key) is not None:
            return False
        pix = self._render_page_internal(page_index, raw_scale, dpr)
        if pix is None:
            return False
        self._cache.put(page_index, scale_key, pix, self._active_page, self._page_count)
        self.neighbor_cached.emit(page_index)
        return True

    def _run_prefetch_step(self, generation: int) -> None:
        if generation != self._prefetch_generation or not self.is_open:
            return
        if not self._prefetch_queue:
            return

        neighbor_idx = self._prefetch_queue.pop(0)
        allowed = self._cache.allowed_indices(self._active_page, self._page_count)
        if neighbor_idx in allowed:
            page_size = self.get_page_size(neighbor_idx)
            raw_scale = self._compute_safe_render_scale(page_size, self._base_scale, self._dpr)
            scale_key = self._scale_to_key(raw_scale)
            if self._cache.get(neighbor_idx, scale_key) is None:
                pix = self._render_page_internal(neighbor_idx, raw_scale, self._dpr)
                if pix is not None:
                    self._cache.put(
                        neighbor_idx,
                        scale_key,
                        pix,
                        self._active_page,
                        self._page_count,
                    )
                    self.neighbor_cached.emit(neighbor_idx)

        # Kalan komşu sayfa varsa bir sonraki 25 ms dilimine bırak
        if self._prefetch_queue and generation == self._prefetch_generation:
            QTimer.singleShot(25, lambda gen=generation: self._run_prefetch_step(gen))


    # ==================================================================
    # Faz 3: Sayfa düzenleme (sil, döndür, sırala, boş sayfa, birleştir)
    # ==================================================================
    _structural_dirty = False

    @property
    def structural_dirty(self) -> bool:
        return self._structural_dirty

    def _after_structure_change(self) -> None:
        self._structural_dirty = True
        self._prefetch_generation += 1
        self._prefetch_queue = []
        self._cache.clear()
        self._page_count = int(self._doc.page_count)
        self._active_page = max(0, min(self._page_count - 1, self._active_page))
        self._rebuild_page_rects()

    def invalidate_cache(self) -> None:
        self._prefetch_generation += 1
        self._cache.clear()

    def delete_pages(self, indices) -> int:
        """Tekil/çoğul silme. Geçersizler elenir, en az 1 sayfa kalmalıdır (aksi halde ValueError)."""
        if not self.is_open:
            raise RuntimeError("Açık belge yok.")
        valid = sorted({int(i) for i in indices if 0 <= int(i) < self._page_count}, reverse=True)
        if not valid:
            return 0
        if len(valid) >= self._page_count:
            raise ValueError("Belgede en az 1 sayfa kalmalıdır.")
        for idx in valid:  # büyükten küçüğe: indeksler kaymaz
            self._doc.delete_page(idx)
        self._after_structure_change()
        return len(valid)

    def delete_page(self, index: int) -> bool:
        try:
            return self.delete_pages([index]) == 1
        except ValueError:
            return False

    def rotate_page(self, index: int, delta: int) -> None:
        page = FitzCompat.load_page(self._doc, index)
        page.set_rotation((page.rotation + delta) % 360)
        self._after_structure_change()

    def move_page(self, src: int, dst: int) -> bool:
        n = self._page_count
        if src == dst or not (0 <= src < n and 0 <= dst < n):
            return False
        to = -1 if dst >= n - 1 else (dst if dst < src else dst + 1)
        self._doc.move_page(src, to)
        self._after_structure_change()
        return True

    @staticmethod
    def _draw_pattern(page, kind: str, w: float, h: float) -> None:
        if kind not in ("grid", "lines"):
            return
        sh = page.new_shape()
        if kind == "grid":
            step = 28.35  # 1 cm
            x = step
            while x < w:
                sh.draw_line((x, 0), (x, h))
                x += step
            y = step
            while y < h:
                sh.draw_line((0, y), (w, y))
                y += step
        else:
            y = 60.0
            while y < h - 20:
                sh.draw_line((30, y), (w - 30, y))
                y += 28.0
        sh.finish(color=(0.72, 0.80, 0.90), width=0.6)
        sh.commit()

    def insert_blank_pages(self, insert_at: int, style: str = "white", count: int = 1) -> int:
        """insert_at: 0..page_count (0=en başa, k=k indeksli sayfanın önüne, page_count=en sona).
        Eklenen ilk sayfanın indeksini döndürür."""
        if not self.is_open:
            raise RuntimeError("Açık belge yok.")
        n = self._page_count
        insert_at = max(0, min(int(insert_at), n))
        count = max(1, int(count))
        ref = min(max(insert_at - 1, 0), n - 1)  # ölçü için komşu sayfa
        size = self.get_page_size(ref)
        w, h = size.width(), size.height()
        for i in range(count):
            pos = insert_at + i
            pno = -1 if pos >= len(self._doc) else pos
            page = self._doc.new_page(pno=pno, width=w, height=h)
            self._draw_pattern(page, style, w, h)
        self._after_structure_change()
        return insert_at

    def insert_blank_page(self, after_index: int, kind: str) -> int:
        return self.insert_blank_pages(after_index + 1, kind, 1)

    def insert_pdf_pages(self, src_path: str, insert_at: int, from_page: int = 0, to_page: int = -1) -> int:
        """Kaynak PDF'in from_page..to_page (0-tabanlı, dahil) aralığını insert_at konumuna ekler.
        Eklenen sayfa sayısını döndürür."""
        if not self.is_open:
            raise RuntimeError("Açık belge yok.")
        other = _get_fitz().open(src_path)
        try:
            if FitzCompat.is_encrypted(other):
                raise RuntimeError("Eklenecek dosya parola korumalıdır.")
            m = other.page_count
            if m == 0:
                return 0
            f = max(0, min(int(from_page), m - 1))
            t = m - 1 if to_page < 0 else max(0, min(int(to_page), m - 1))
            if f > t:
                f, t = t, f
            start_at = -1 if insert_at >= len(self._doc) else max(0, int(insert_at))
            self._doc.insert_pdf(other, from_page=f, to_page=t, start_at=start_at)
        finally:
            other.close()
        self._after_structure_change()
        return t - f + 1

    def merge_pdf(self, path: str) -> int:
        first = self._page_count
        self.insert_pdf_pages(path, first)
        return first

    @staticmethod
    def pdf_page_count(path: str) -> int:
        doc = _get_fitz().open(path)
        try:
            if FitzCompat.is_encrypted(doc):
                raise RuntimeError("Dosya parola korumalıdır.")
            return int(doc.page_count)
        finally:
            doc.close()

    def render_thumbnail(self, index: int, width_px: int = 180, dpr: float = 1.0) -> Optional[QPixmap]:
        """Çekmece önizlemesi; ana 4 sayfalık SlidingWindowCache ile hiç çakışmadan doğrudan hafif QPixmap üretir."""
        if not self.is_open or not (0 <= index < self._page_count):
            return None
        try:
            page = FitzCompat.load_page(self._doc, index)
            w = max(1.0, float(page.rect.width))
            eff_dpr = max(1.0, float(dpr))
            target_px = max(48.0, min(480.0, float(width_px) * eff_dpr))
            s = target_px / w
            pix = FitzCompat.render_pixmap(page, s, s, None, False)
            qpix = FitzCompat.pixmap_to_qpixmap(pix, eff_dpr)
            del pix
            return qpix
        except Exception:
            return None

    def extract_region_text(self, page_index: int, pdf_rect) -> Tuple[str, str, bool]:
        """Seçilen sayfa dikdörtgeninden hibrit (dijital + bölgesel OCR) metin çıkarır."""
        if not self.is_open or not (0 <= page_index < self._page_count):
            return ("", "digital", False)
        from core.ocr_patch_engine import extract_region_text as _extract
        page = FitzCompat.load_page(self._doc, page_index)
        return _extract(page, pdf_rect)

    def sample_region_colors(self, page_index: int, pdf_rect):
        """Seçilen sayfa dikdörtgeninden (bg_color, fg_color) QColor çiftini örnekler."""
        from PyQt5.QtGui import QColor
        if not self.is_open or not (0 <= page_index < self._page_count):
            return (QColor("#FFFFFF"), QColor("#0F172A"))
        from core.ocr_patch_engine import sample_region_colors as _sample
        page = FitzCompat.load_page(self._doc, page_index)
        return _sample(page, pdf_rect)

    def build_clean_background(self, page_index: int, pdf_rect) -> Tuple[bytes, str, str]:
        """Ana GUI thread'inde doku koruyan temiz arka plan PNG baytları + (bg_hex, fg_hex) üretir."""
        if not self.is_open or not (0 <= page_index < self._page_count):
            return (b"", "#FFFFFF", "#0F172A")
        from core.ocr_patch_engine import build_clean_background as _build_bg
        page = FitzCompat.load_page(self._doc, page_index)
        return _build_bg(page, pdf_rect)

    def detect_region_style(self, page_index: int, pdf_rect, ocr_text: str = "") -> dict:
        """Ana GUI thread'inde bölgenin yazı stilini (serif/sans, punto, lead_bold, italik) algılar."""
        if not self.is_open or not (0 <= page_index < self._page_count):
            return {
                "font_family_kind": "sans",
                "font_size": 0.0,
                "bold": False,
                "italic": False,
                "lead_bold": False,
                "line_spacing": 1.20,
                "bg_color": "#FFFFFF",
                "fg_color": "#0F172A",
                "normalized_text": ocr_text or "",
            }
        from core.ocr_patch_engine import detect_region_style as _detect
        page = FitzCompat.load_page(self._doc, page_index)
        return _detect(page, pdf_rect, ocr_text=ocr_text)

    def resolve_target_at_point(self, page_index: int, pdf_pt) -> Optional[dict]:
        """Sayfa üzerindeki noktada gömülü PDF linki, karekod (QR) veya web adresi arar."""
        if not self.is_open or not (0 <= page_index < self._page_count):
            return None
        from core.qr_link_helper import resolve_target_at_point as _resolve_pt
        page = FitzCompat.load_page(self._doc, page_index)
        return _resolve_pt(page, pdf_pt)

    def resolve_target_in_rect(self, page_index: int, pdf_rect) -> Optional[dict]:
        """Odakla çerçevesi içindeki gömülü PDF linkini, karekodu (QR) veya web adresini arar."""
        if not self.is_open or not (0 <= page_index < self._page_count):
            return None
        from core.qr_link_helper import resolve_target_in_rect as _resolve_rc
        page = FitzCompat.load_page(self._doc, page_index)
        return _resolve_rc(page, pdf_rect)

    # ==================================================================
    # Kayıt: çizimleri sayfalara işle, mümkünse incremental (fark) kaydı
    # ==================================================================
    def save(self, burn=None) -> str:
        """'incremental', 'full' veya dönüştürülmüş kaynaklarda 'copy' döndürür."""
        if not self.is_open:
            raise RuntimeError("Açık belge yok.")
        if self._is_converted_source:
            stem = os.path.splitext(self._file_path or "Belge")[0]
            target_pdf = stem + (".pdf" if stem.endswith("_Cozumlu") else "_Cozumlu.pdf")
            return self.save_as(target_pdf, burn=burn)
        if burn is not None:
            burn(self._doc)
        path = self._file_path
        if not self._structural_dirty:
            try:
                if self._doc.can_save_incrementally():
                    self._doc.saveIncr()
                    self._cache.clear()
                    return "incremental"
            except Exception:
                pass
        tmp = path + ".tahtapdf.tmp"
        self._doc.save(tmp, garbage=2, deflate=True)
        self._doc.close()
        self._doc = None
        os.replace(tmp, path)
        self._doc = _get_fitz().open(path)
        self._structural_dirty = False
        self._page_count = int(self._doc.page_count)
        self._cache.clear()
        self._rebuild_page_rects()
        return "full"


    def save_as(self, new_path: str, burn=None) -> str:
        """Çözümlü kopya: özgün dosyaya DOKUNMAZ; kopyayı güvenli tam kayıtla yazar ve ona geçer."""
        if not self.is_open:
            raise RuntimeError("Açık belge yok.")
        if burn is not None:
            burn(self._doc)
        tmp = new_path + ".tahtapdf.tmp"
        self._doc.save(tmp, garbage=2, deflate=True)
        self._doc.close()
        self._doc = None
        old_temp = self._temp_dir
        self._temp_dir = None
        self._is_converted_source = False
        if old_temp and os.path.isdir(old_temp):
            shutil.rmtree(old_temp, ignore_errors=True)
        os.replace(tmp, new_path)
        self._doc = _get_fitz().open(new_path)
        self._file_path = os.path.abspath(new_path)
        self._structural_dirty = False
        self._page_count = int(self._doc.page_count)
        self._cache.clear()
        self._rebuild_page_rects()
        return "copy"