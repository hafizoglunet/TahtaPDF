# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF v1.3 - Çoklu Belge, Görsel ve Çizgi Roman Yükleyici (Multi-Format Loader).

Ek sistem bağımlılığı eklemeden (`Depends: python3 (>= 3.10)` korunarak):
- Belgeler: `.pdf`, `.epub`, `.xps`, `.fb2`, `.djvu` (varsa `ddjvu`, yoksa çökmeden Türkçe uyarı)
- Görseller: `.jpg`, `.jpeg`, `.png`, `.gif` (animasyon/çok kareli dahil), `.tif`, `.tiff` (çok sayfalı dahil), `.webp`
  (Birden fazla görsel seçildiğinde en-boy oranlarını koruyarak tek sanal PDF belgesinde birleştirir.)
- Çizgi Roman / Dergi Arşivleri: `.cbz` (`zipfile` sıralı akış + doğal sıralama) ve `.cbr`
  (önce gömülü/sistem `libarchive.so.13` `ctypes`, yoksa `bsdtar`/`unar`/`7z`/`unrar`, yoksa Türkçe uyarı)

Tüm dönüştürülen biçimler disk üzerindeki geçici bir çalışma PDF'ine akıtılır ve `fitz.open()` ile açılır;
böylece 4 sayfalık `SlidingWindowCache` RAM tavanı, kalem/fosforlu/silgi, perde, odakla, karekod ve OCR araçları
tüm biçimlerde birebir aynı hızda çalışır.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from typing import List, Optional, Sequence, Tuple

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
from PyQt5.QtGui import QImage, QImageReader


class _LazyFitz:
    _mod = None

    def __getattr__(self, name: str):
        mod = _LazyFitz._mod
        if mod is None:
            import fitz as mod
            _LazyFitz._mod = mod
        return getattr(mod, name)


fitz = _LazyFitz()

DOC_EXTS = (".pdf", ".epub", ".xps", ".fb2", ".djvu")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".webp")
COMIC_EXTS = (".cbz", ".cbr")
ALL_SUPPORTED_EXTS = DOC_EXTS + IMAGE_EXTS + COMIC_EXTS

_ARCHIVE_IMAGE_EXTS = IMAGE_EXTS + (".bmp",)
_DIRECT_STREAM_EXTS = (".jpg", ".jpeg", ".png")
_MAX_PAGE_PT = 842.0  # A4 uzun kenar ölçeği (en-boy oranı %100 korunur)


def is_supported_path(path: str) -> bool:
    if not path:
        return False
    return os.path.splitext(path)[1].lower() in ALL_SUPPORTED_EXTS


def is_image_path(path: str) -> bool:
    if not path:
        return False
    return os.path.splitext(path)[1].lower() in IMAGE_EXTS


def format_badge_for_path(path: str) -> str:
    """Karşılama ekranı ve USB listesi için kısa Türkçe biçim rozeti döndürür."""
    ext = os.path.splitext(path or "")[1].lower()
    if ext == ".pdf":
        return "PDF"
    if ext == ".epub":
        return "EPUB"
    if ext == ".djvu":
        return "DJVU"
    if ext == ".xps":
        return "XPS"
    if ext == ".fb2":
        return "FB2"
    if ext in IMAGE_EXTS:
        return "GÖRSEL"
    if ext in COMIC_EXTS:
        return "ÇİZGİ ROMAN"
    return "BELGE"


def build_open_file_filter() -> str:
    """`Aç` penceresi için birleşik ve kategorili Türkçe dosya filtresi."""
    all_pat = " ".join("*" + e for e in ALL_SUPPORTED_EXTS)
    doc_pat = " ".join("*" + e for e in DOC_EXTS)
    img_pat = " ".join("*" + e for e in IMAGE_EXTS)
    com_pat = " ".join("*" + e for e in COMIC_EXTS)
    return (
        "Tüm Desteklenenler ({all_p});;"
        "PDF ve Belgeler ({doc_p});;"
        "Görseller ({img_p});;"
        "Çizgi Roman / Dergi ({com_p});;"
        "Tüm Dosyalar (*)"
    ).format(all_p=all_pat, doc_p=doc_pat, img_p=img_pat, com_p=com_pat)


def natural_sort_key(name: str) -> List[object]:
    """`sayfa2.jpg < sayfa10.jpg` doğal sıralama anahtarı."""
    norm = name.replace("\\", "/").lower()
    return [int(tok) if tok.isdigit() else tok for tok in re.split(r"(\d+)", norm)]


def _scaled_page_dims(w_px: int, h_px: int) -> Tuple[float, float]:
    w = float(max(1, w_px))
    h = float(max(1, h_px))
    mx = max(w, h)
    if mx <= 0.0:
        return (595.0, 842.0)
    scale = _MAX_PAGE_PT / mx
    return (max(36.0, w * scale), max(36.0, h * scale))


def _qimage_to_png_bytes(qimg: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    qimg.save(buf, "PNG")
    buf.close()
    raw = bytes(ba)
    del ba, buf
    return raw


def _append_image_bytes_to_doc(out_doc, raw_bytes: bytes, ext: str) -> int:
    """
    Tek bir görsel dosyasının (veya arşiv girdisinin) baytlarını en-boy oranını koruyarak
    `out_doc` içine 1 veya daha fazla sayfa (animasyonlu GIF / çok sayfalı TIFF) olarak ekler.
    Eklenen sayfa sayısını döndürür.
    """
    if not raw_bytes:
        return 0
    ext = (ext or "").lower()

    # Tek kareli JPEG/PNG için yeniden sıkıştırma yapmadan doğrudan göm (hızlı + sıfır kalite kaybı)
    if ext in _DIRECT_STREAM_EXTS:
        qba = QByteArray(raw_bytes)
        qbuf = QBuffer(qba)
        qbuf.open(QIODevice.ReadOnly)
        rdr = QImageReader(qbuf)
        sz = rdr.size()
        w_px, h_px = sz.width(), sz.height()
        if w_px <= 0 or h_px <= 0:
            im = rdr.read()
            w_px, h_px = im.width(), im.height()
            del im
        qbuf.close()
        del rdr, qbuf, qba
        if w_px > 0 and h_px > 0:
            pw, ph = _scaled_page_dims(w_px, h_px)
            page = out_doc.new_page(width=pw, height=ph)
            page.insert_image(fitz.Rect(0.0, 0.0, pw, ph), stream=raw_bytes)
            return 1

    # WEBP, çok kareli GIF, çok sayfalı TIFF veya diğer görseller: QImageReader üzerinden kare kare akıt
    added = 0
    qba = QByteArray(raw_bytes)
    qbuf = QBuffer(qba)
    qbuf.open(QIODevice.ReadOnly)
    fmt_hint = ext.lstrip(".").encode("ascii", errors="ignore")
    rdr = QImageReader(qbuf, fmt_hint) if fmt_hint else QImageReader(qbuf)
    img_count = rdr.imageCount()
    total_frames = img_count if img_count > 0 else 1

    for idx in range(total_frames):
        if idx > 0 and img_count > 1:
            rdr.jumpToImage(idx)
        qimg = rdr.read()
        if qimg.isNull():
            break
        pw, ph = _scaled_page_dims(qimg.width(), qimg.height())
        png_bytes = _qimage_to_png_bytes(qimg)
        del qimg
        if png_bytes:
            page = out_doc.new_page(width=pw, height=ph)
            page.insert_image(fitz.Rect(0.0, 0.0, pw, ph), stream=png_bytes)
            added += 1
        del png_bytes
        # Animasyonlu GIF'lerde aşırı kare (örn. 300 kare) varsa Faz 1 RAM koruması için üst sınır:
        if ext == ".gif" and added >= 60:
            break

    qbuf.close()
    del rdr, qbuf, qba
    if added > 0:
        return added

    # Yedek yol: MuPDF doğrudan görüntü açıcı (CMYK / 16-bit TIFF vb.)
    try:
        ft = ext.lstrip(".") or "png"
        if ft == "jpg":
            ft = "jpeg"
        if ft == "tif":
            ft = "tiff"
        sub = fitz.open(stream=raw_bytes, filetype=ft)
        try:
            if sub.page_count > 0:
                pdf_b = sub.convert_to_pdf()
                pdoc = fitz.open(stream=pdf_b, filetype="pdf")
                try:
                    out_doc.insert_pdf(pdoc)
                    added = pdoc.page_count
                finally:
                    pdoc.close()
                del pdf_b
        finally:
            sub.close()
    except Exception:
        pass
    return added


def _find_libarchive_path() -> Optional[str]:
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        "/opt/tahtapdf/ocr/lib/libarchive.so.13",
        os.path.join(root_dir, "vendor_ocr_linux", "lib", "libarchive.so.13"),
        "/usr/lib/x86_64-linux-gnu/libarchive.so.13",
        "/usr/lib/aarch64-linux-gnu/libarchive.so.13",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    found = ctypes.util.find_library("archive")
    return found


def _extract_cbr_via_libarchive(cbr_path: str, out_dir: str) -> bool:
    """`libarchive.so.13` (`ctypes`) ile CBR arşivindeki görselleri `out_dir` içine çıkarır."""
    lib_path = _find_libarchive_path()
    if not lib_path:
        return False
    try:
        la = ctypes.CDLL(lib_path)
    except Exception:
        return False

    c_void_p = ctypes.c_void_p
    c_int = ctypes.c_int
    c_size_t = ctypes.c_size_t
    c_ssize_t = ctypes.c_ssize_t

    try:
        la.archive_read_new.restype = c_void_p
        la.archive_read_new.argtypes = []
        la.archive_read_support_filter_all.restype = c_int
        la.archive_read_support_filter_all.argtypes = [c_void_p]
        la.archive_read_support_format_all.restype = c_int
        la.archive_read_support_format_all.argtypes = [c_void_p]
        la.archive_read_open_filename.restype = c_int
        la.archive_read_open_filename.argtypes = [c_void_p, ctypes.c_char_p, c_size_t]
        la.archive_read_next_header.restype = c_int
        la.archive_read_next_header.argtypes = [c_void_p, ctypes.POINTER(c_void_p)]
        la.archive_entry_pathname.restype = ctypes.c_char_p
        la.archive_entry_pathname.argtypes = [c_void_p]
        la.archive_read_data.restype = c_ssize_t
        la.archive_read_data.argtypes = [c_void_p, c_void_p, c_size_t]
        la.archive_read_free.restype = c_int
        la.archive_read_free.argtypes = [c_void_p]
    except AttributeError:
        return False

    ARCHIVE_OK = 0
    ARCHIVE_WARN = -20
    arch = la.archive_read_new()
    if not arch:
        return False

    extracted_count = 0
    try:
        la.archive_read_support_filter_all(arch)
        la.archive_read_support_format_all(arch)
        rc = la.archive_read_open_filename(arch, os.fsencode(cbr_path), 65536)
        if rc not in (ARCHIVE_OK, ARCHIVE_WARN):
            return False

        entry = c_void_p()
        buf_len = 65536
        buf = ctypes.create_string_buffer(buf_len)
        idx = 0
        while la.archive_read_next_header(arch, ctypes.byref(entry)) in (ARCHIVE_OK, ARCHIVE_WARN):
            raw_name = la.archive_entry_pathname(entry)
            if not raw_name:
                continue
            name = raw_name.decode("utf-8", errors="replace").replace("\\", "/")
            base = os.path.basename(name)
            ext = os.path.splitext(base)[1].lower()
            if not base or base.startswith(".") or "__macosx" in name.lower() or ext not in _ARCHIVE_IMAGE_EXTS:
                continue

            safe_rel = re.sub(r"[^A-Za-z0-9._/-]", "_", name).lstrip("/")
            dst_path = os.path.join(out_dir, "{:05d}__{}".format(idx, safe_rel.replace("/", "__")))
            idx += 1
            ok_entry = True
            with open(dst_path, "wb") as wf:
                while True:
                    n_read = la.archive_read_data(arch, buf, buf_len)
                    if n_read > 0:
                        wf.write(buf.raw[:n_read])
                    elif n_read == 0:
                        break
                    else:
                        ok_entry = False
                        break
            if ok_entry and os.path.isfile(dst_path) and os.path.getsize(dst_path) > 0:
                extracted_count += 1
            elif os.path.isfile(dst_path):
                try:
                    os.remove(dst_path)
                except OSError:
                    pass
    finally:
        try:
            la.archive_read_free(arch)
        except Exception:
            pass
    return extracted_count > 0


def _extract_cbr_via_cli(cbr_path: str, out_dir: str) -> bool:
    """Sistemde kuruluysa `bsdtar`, `unar`, `7z`, `7zz` veya `unrar` ile CBR içeriğini çıkarır."""
    commands: List[List[str]] = []
    for tool_name, args_fn in (
        ("bsdtar", lambda exe: [exe, "-xf", cbr_path, "-C", out_dir]),
        ("unar", lambda exe: [exe, "-quiet", "-force-overwrite", "-output-directory", out_dir, cbr_path]),
        ("7z", lambda exe: [exe, "x", "-y", "-o" + out_dir, cbr_path]),
        ("7zz", lambda exe: [exe, "x", "-y", "-o" + out_dir, cbr_path]),
        ("unrar", lambda exe: [exe, "x", "-y", "-idq", cbr_path, out_dir + os.sep]),
    ):
        exe = shutil.which(tool_name)
        if exe:
            commands.append(args_fn(exe))

    for cmd in commands:
        try:
            subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=90,
                check=False,
            )
        except Exception:
            continue
        for root, _dirs, files in os.walk(out_dir):
            if any(os.path.splitext(fn)[1].lower() in _ARCHIVE_IMAGE_EXTS for fn in files):
                return True
    return False


def _cleanup_dir_quiet(path: Optional[str]) -> None:
    if path and os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)


def _convert_cbz_to_pdf(cbz_path: str, temp_pdf: str) -> Tuple[bool, str]:
    try:
        with zipfile.ZipFile(cbz_path, "r") as zf:
            entries = [
                n for n in zf.namelist()
                if not n.endswith("/")
                and not os.path.basename(n).startswith(".")
                and "__macosx" not in n.lower()
                and os.path.splitext(n)[1].lower() in _ARCHIVE_IMAGE_EXTS
            ]
            entries.sort(key=natural_sort_key)
            if not entries:
                return False, "CBZ arşivinde desteklenen görsel sayfası bulunamadı."
            out_doc = fitz.open()
            try:
                for entry_name in entries:
                    raw = zf.read(entry_name)
                    _append_image_bytes_to_doc(out_doc, raw, os.path.splitext(entry_name)[1].lower())
                    del raw
                if out_doc.page_count <= 0:
                    return False, "CBZ arşivindeki görseller okunamadı."
                out_doc.save(temp_pdf, garbage=1, deflate=True)
            finally:
                out_doc.close()
        return True, ""
    except zipfile.BadZipFile:
        return False, "CBZ arşivi bozuk veya geçerli bir ZIP dosyası değil."
    except Exception as exc:
        return False, "CBZ dosyası açılamadı:\n{}".format(exc)


def _convert_cbr_to_pdf(cbr_path: str, temp_dir: str, temp_pdf: str) -> Tuple[bool, str]:
    # Bazı .cbr dosyaları aslında yeniden adlandırılmış ZIP arşivleridir:
    if zipfile.is_zipfile(cbr_path):
        return _convert_cbz_to_pdf(cbr_path, temp_pdf)

    stage_dir = os.path.join(temp_dir, "cbr_stage")
    os.makedirs(stage_dir, exist_ok=True)
    try:
        ok = _extract_cbr_via_libarchive(cbr_path, stage_dir)
        if not ok:
            ok = _extract_cbr_via_cli(cbr_path, stage_dir)
        if not ok:
            return (
                False,
                "Bu CBR (RAR) arşivi açılamadı.\n"
                "Dosya RAR5 sıkıştırmalı olabilir veya arşiv çözücü bulunamadı; CBZ ya da PDF biçiminde açabilirsiniz.",
            )

        found_files: List[Tuple[str, str]] = []
        for root, _dirs, files in os.walk(stage_dir):
            for fn in files:
                if fn.startswith("."):
                    continue
                ext = os.path.splitext(fn)[1].lower()
                if ext in _ARCHIVE_IMAGE_EXTS:
                    full_p = os.path.join(root, fn)
                    rel_p = os.path.relpath(full_p, stage_dir)
                    # libarchive `00001__...` önekini sıralama anahtarından çıkararak gerçek sayfa sırasını koru:
                    sort_label = re.sub(r"^\d{5}__", "", rel_p).replace("__", "/")
                    found_files.append((sort_label, full_p))

        found_files.sort(key=lambda item: natural_sort_key(item[0]))
        if not found_files:
            return False, "CBR arşivinde desteklenen görsel sayfası bulunamadı."

        out_doc = fitz.open()
        try:
            for _label, img_p in found_files:
                with open(img_p, "rb") as rf:
                    raw = rf.read()
                _append_image_bytes_to_doc(out_doc, raw, os.path.splitext(img_p)[1].lower())
                del raw
            if out_doc.page_count <= 0:
                return False, "CBR arşivindeki görseller okunamadı."
            out_doc.save(temp_pdf, garbage=1, deflate=True)
        finally:
            out_doc.close()
        return True, ""
    finally:
        _cleanup_dir_quiet(stage_dir)


def load_paths_as_fitz_doc(
    paths: Sequence[str],
) -> Tuple[Optional[object], str, bool, Optional[str], str]:
    """
    Bir veya daha fazla dosya yolunu açıp `(fitz_doc, kaynak_dosya_yolu, donusturuldu_mu, temp_dir, hata_mesaji)` döndürür.
    - Tekil `.pdf` ise `donusturuldu_mu = False`, `temp_dir = None` döner (doğrudan özgün PDF açılır).
    - `.epub`, `.xps`, `.fb2`, `.djvu`, görsel(ler) veya `.cbz`/`.cbr` ise `donusturuldu_mu = True` döner;
      kaydetme sırasında özgün dosyaya dokunulmaz, `<DosyaAdi>_Cozumlu.pdf` olarak kaydedilir.
    """
    clean_paths = [os.path.abspath(p) for p in (paths or []) if p and os.path.isfile(p)]
    if not clean_paths:
        first_raw = paths[0] if paths else ""
        return None, first_raw, False, None, "Dosya bulunamadı: {}".format(first_raw)

    # Çoklu seçim: tamamı görsel ise tek sanal PDF belgesinde birleştir
    if len(clean_paths) > 1 and all(is_image_path(p) for p in clean_paths):
        temp_dir = tempfile.mkdtemp(prefix="tahtapdf_multi_")
        temp_pdf = os.path.join(temp_dir, "combined_images.pdf")
        out_doc = fitz.open()
        try:
            for img_p in clean_paths:
                with open(img_p, "rb") as rf:
                    raw = rf.read()
                _append_image_bytes_to_doc(out_doc, raw, os.path.splitext(img_p)[1].lower())
                del raw
            if out_doc.page_count <= 0:
                out_doc.close()
                _cleanup_dir_quiet(temp_dir)
                return None, clean_paths[0], False, None, "Seçilen görseller açılamadı."
            out_doc.save(temp_pdf, garbage=1, deflate=True)
            out_doc.close()
            doc = fitz.open(temp_pdf)
            return doc, clean_paths[0], True, temp_dir, ""
        except Exception as exc:
            try:
                out_doc.close()
            except Exception:
                pass
            _cleanup_dir_quiet(temp_dir)
            return None, clean_paths[0], False, None, "Görseller birleştirilemedi:\n{}".format(exc)

    src_path = clean_paths[0]
    ext = os.path.splitext(src_path)[1].lower()

    # 1) Doğrudan PDF
    if ext == ".pdf":
        try:
            doc = fitz.open(src_path)
            return doc, src_path, False, None, ""
        except Exception as exc:
            return None, src_path, False, None, "PDF dosyası açılamadı:\n{}".format(exc)

    temp_dir = tempfile.mkdtemp(prefix="tahtapdf_fmt_")
    temp_pdf = os.path.join(temp_dir, "working.pdf")

    try:
        # 2) Akışkan / Sabit E-Kitap ve Belge Biçimleri (.epub, .fb2, .xps)
        if ext in (".epub", ".fb2", ".xps"):
            src_doc = fitz.open(src_path)
            early_err = ""
            try:
                if getattr(src_doc, "needs_pass", False):
                    early_err = "Bu belge parola korumalıdır."
                else:
                    if ext in (".epub", ".fb2") or getattr(src_doc, "is_reflowable", False):
                        src_doc.layout(rect=fitz.Rect(0.0, 0.0, 595.0, 842.0), fontsize=13.0)
                    if len(src_doc) <= 0:
                        early_err = "Belgede geçerli sayfa bulunamadı."
                    else:
                        pdf_bytes = src_doc.convert_to_pdf()
                        with open(temp_pdf, "wb") as wf:
                            wf.write(pdf_bytes)
                        del pdf_bytes
            finally:
                src_doc.close()
            if early_err:
                _cleanup_dir_quiet(temp_dir)
                return None, src_path, False, None, early_err
            doc = fitz.open(temp_pdf)
            return doc, src_path, True, temp_dir, ""

        # 3) DjVu (.djvu)
        if ext == ".djvu":
            ddjvu_bin = shutil.which("ddjvu")
            if not ddjvu_bin:
                _cleanup_dir_quiet(temp_dir)
                return (
                    None,
                    src_path,
                    False,
                    None,
                    "Bu sistemde DjVu dönüştürücüsü (ddjvu) kurulu olmadığı için DjVu belgesi açılamadı.\n"
                    "Belgeyi PDF veya EPUB biçiminde açabilirsiniz.",
                )
            subprocess.run(
                [ddjvu_bin, "-format=pdf", src_path, temp_pdf],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=90,
                check=False,
            )
            if not os.path.isfile(temp_pdf) or os.path.getsize(temp_pdf) <= 0:
                _cleanup_dir_quiet(temp_dir)
                return None, src_path, False, None, "DjVu belgesi PDF akışına dönüştürülemedi."
            doc = fitz.open(temp_pdf)
            return doc, src_path, True, temp_dir, ""

        # 4) Tekil Görsel (.jpg, .jpeg, .png, .gif, .tif, .tiff, .webp)
        if ext in IMAGE_EXTS:
            out_doc = fitz.open()
            try:
                with open(src_path, "rb") as rf:
                    raw = rf.read()
                added = _append_image_bytes_to_doc(out_doc, raw, ext)
                del raw
                if added <= 0 or out_doc.page_count <= 0:
                    out_doc.close()
                    _cleanup_dir_quiet(temp_dir)
                    return None, src_path, False, None, "Görsel dosyası okunamadı."
                out_doc.save(temp_pdf, garbage=1, deflate=True)
            finally:
                out_doc.close()
            doc = fitz.open(temp_pdf)
            return doc, src_path, True, temp_dir, ""

        # 5) Çizgi Roman / Dergi Arşivleri (.cbz, .cbr)
        if ext == ".cbz":
            ok, err = _convert_cbz_to_pdf(src_path, temp_pdf)
            if not ok:
                _cleanup_dir_quiet(temp_dir)
                return None, src_path, False, None, err
            doc = fitz.open(temp_pdf)
            return doc, src_path, True, temp_dir, ""

        if ext == ".cbr":
            ok, err = _convert_cbr_to_pdf(src_path, temp_dir, temp_pdf)
            if not ok:
                _cleanup_dir_quiet(temp_dir)
                return None, src_path, False, None, err
            doc = fitz.open(temp_pdf)
            return doc, src_path, True, temp_dir, ""

        # Yedek: MuPDF'in desteklediği diğer biçimler
        src_doc = fitz.open(src_path)
        try:
            pdf_bytes = src_doc.convert_to_pdf()
            with open(temp_pdf, "wb") as wf:
                wf.write(pdf_bytes)
            del pdf_bytes
        finally:
            src_doc.close()
        doc = fitz.open(temp_pdf)
        return doc, src_path, True, temp_dir, ""
    except Exception as exc:
        _cleanup_dir_quiet(temp_dir)
        return None, src_path, False, None, "Dosya açılamadı:\n{}".format(exc)
