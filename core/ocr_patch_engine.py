# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF v1.3 - Gömülü Hibrit Türkçe Metin Okuma, Doku Koruyan Arka Plan Temizleme (Inpaint)
ve Otomatik Yazı Stili (Serif/Sans, Kalın Başlık, İtalik, Gerçek Punto) Algılama Motoru.

Bellek & Thread Güvenliği Kuralları:
  - fitz.Document / fitz.Page çağrıları YALNIZCA ana GUI iş parçacığında yapılır.
  - Tüm fitz.Pixmap -> QImage dönüşümleri 32-bit (4-bayt) satır hizalı tampon ve .copy() ile yapılır.
  - Tüm subprocess çağrıları pythonw.exe uyumu için stdin=subprocess.DEVNULL ve CREATE_NO_WINDOW kullanır.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Dict, Optional, Tuple

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter


class _LazyFitz:
    _mod = None

    def __getattr__(self, name: str):
        if _LazyFitz._mod is None:
            import fitz as _f
            _LazyFitz._mod = _f
        return getattr(_LazyFitz._mod, name)


fitz = _LazyFitz()


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Testlerde sahte OCR çalıştırıcı veya ikili yolu enjekte etmek için kancalar:
TESSERACT_CMD_OVERRIDE: Optional[str] = None
OCR_RUNNER_OVERRIDE: Optional[Callable[[str, str], str]] = None

_TESS_CACHE: Optional[dict] = None
_LOADED_FONT_FAMILIES: Dict[str, str] = {}

SERIF_KEYWORDS = (
    "serif", "georgia", "times", "garamond", "palatino", "cambria",
    "book", "roman", "minion", "charter", "baskerville", "century",
    "caslon", "didot", "bodoni", "sylfaen",
)


def invalidate_tesseract_cache() -> None:
    """Testlerde veya ortam değiştiğinde önbelleği sıfırlar."""
    global _TESS_CACHE
    _TESS_CACHE = None


def _subprocess_creation_flags() -> int:
    if sys.platform.startswith("win"):
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    return 0


# ==============================================================================
# 32-bit Satır Hizalı Güvenli QImage Yardımcıları (Segfault Önleyici)
# ==============================================================================
def make_aligned_gray_qimage(gray_bytes: bytes, w: int, h: int) -> QImage:
    """Genişliği 4'ün katı olmasa dahi %100 32-bit hizalı ve derin kopyalı Grayscale8 QImage üretir."""
    if w <= 0 or h <= 0 or len(gray_bytes) < w * h:
        img = QImage(max(1, w), max(1, h), QImage.Format_Grayscale8)
        img.fill(255)
        return img
    aligned_stride = (w + 3) & ~3
    if aligned_stride == w:
        owned = bytes(gray_bytes[:w * h])
        qimg = QImage(owned, w, h, w, QImage.Format_Grayscale8).copy()
        del owned
        return qimg
    buf = bytearray(aligned_stride * h)
    for yy in range(h):
        so = yy * w
        do = yy * aligned_stride
        buf[do:do + w] = gray_bytes[so:so + w]
    owned = bytes(buf)
    qimg = QImage(owned, w, h, aligned_stride, QImage.Format_Grayscale8).copy()
    del owned, buf
    return qimg


def make_aligned_rgb_qimage(rgb_bytes: bytes | bytearray, w: int, h: int) -> QImage:
    """Genişliği 4'ün katı olmasa dahi %100 32-bit hizalı ve derin kopyalı RGB888 QImage üretir."""
    row_bytes = w * 3
    if w <= 0 or h <= 0 or len(rgb_bytes) < row_bytes * h:
        img = QImage(max(1, w), max(1, h), QImage.Format_RGB888)
        img.fill(QColor("#FFFFFF"))
        return img
    aligned_stride = (row_bytes + 3) & ~3
    if aligned_stride == row_bytes:
        owned = bytes(rgb_bytes[:row_bytes * h])
        qimg = QImage(owned, w, h, row_bytes, QImage.Format_RGB888).copy()
        del owned
        return qimg
    buf = bytearray(aligned_stride * h)
    for yy in range(h):
        so = yy * row_bytes
        do = yy * aligned_stride
        buf[do:do + row_bytes] = rgb_bytes[so:so + row_bytes]
    owned = bytes(buf)
    qimg = QImage(owned, w, h, aligned_stride, QImage.Format_RGB888).copy()
    del owned, buf
    return qimg


def fitz_pixmap_to_safe_qimage(pix) -> QImage:
    """fitz.Pixmap nesnesini anında bağımsız, hizalı QImage kopyasına çevirir."""
    from core.pdf_engine import FitzCompat
    return FitzCompat.pixmap_to_qimage(pix)


def qimage_to_png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


# ==============================================================================
# Gömülü Tesseract Bulucu
# ==============================================================================
def _find_bundled_tessdata() -> Optional[str]:
    candidates = [
        "/opt/tahtapdf/ocr/tessdata",
        os.path.join(ROOT_DIR, "ocr", "tessdata"),
        os.path.join(ROOT_DIR, "tessdata"),
    ]
    for td in candidates:
        if os.path.isdir(td) and (
            os.path.isfile(os.path.join(td, "tur.traineddata"))
            or os.path.isfile(os.path.join(td, "eng.traineddata"))
        ):
            return td
    return None


def find_tesseract() -> Tuple[Optional[str], Dict[str, str], Optional[str]]:
    """(tesseract_bin_path, subprocess_env, tessdata_dir) üçlüsünü döndürür."""
    env = dict(os.environ)
    bundled_td = _find_bundled_tessdata()

    if TESSERACT_CMD_OVERRIDE is not None:
        if not TESSERACT_CMD_OVERRIDE:
            return (None, env, None)
        if bundled_td:
            env["TESSDATA_PREFIX"] = bundled_td
        return (TESSERACT_CMD_OVERRIDE, env, bundled_td)

    if not sys.platform.startswith("win"):
        linux_bundles = [
            ("/opt/tahtapdf/ocr/bin/tesseract", "/opt/tahtapdf/ocr/lib", "/opt/tahtapdf/ocr/tessdata"),
            (
                os.path.join(ROOT_DIR, "ocr", "bin", "tesseract"),
                os.path.join(ROOT_DIR, "ocr", "lib"),
                os.path.join(ROOT_DIR, "ocr", "tessdata"),
            ),
            (
                os.path.join(ROOT_DIR, "vendor_ocr_linux", "bin", "tesseract"),
                os.path.join(ROOT_DIR, "vendor_ocr_linux", "lib"),
                os.path.join(ROOT_DIR, "tessdata"),
            ),
        ]
        for bin_p, lib_p, td_p in linux_bundles:
            if os.path.isfile(bin_p):
                old_ld = env.get("LD_LIBRARY_PATH", "")
                if os.path.isdir(lib_p):
                    env["LD_LIBRARY_PATH"] = f"{lib_p}:{old_ld}" if old_ld else lib_p
                td_use = td_p if os.path.isdir(td_p) else bundled_td
                if td_use:
                    env["TESSDATA_PREFIX"] = td_use
                return (bin_p, env, td_use)

    if sys.platform.startswith("win"):
        win_bin = os.path.join(ROOT_DIR, "vendor_ocr_win", "tesseract.exe")
        if os.path.isfile(win_bin):
            win_dir = os.path.dirname(win_bin)
            env["PATH"] = win_dir + os.pathsep + env.get("PATH", "")
            if bundled_td:
                env["TESSDATA_PREFIX"] = bundled_td
            return (win_bin, env, bundled_td)

    found = shutil.which("tesseract")
    if found and os.path.isfile(found):
        if bundled_td and "TESSDATA_PREFIX" not in env:
            env["TESSDATA_PREFIX"] = bundled_td
        return (found, env, bundled_td)

    sys_candidates = []
    if sys.platform.startswith("win"):
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local_app = os.environ.get("LOCALAPPDATA", "")
        sys_candidates.extend([
            os.path.join(pf, "Tesseract-OCR", "tesseract.exe"),
            os.path.join(pf86, "Tesseract-OCR", "tesseract.exe"),
        ])
        if local_app:
            sys_candidates.append(os.path.join(local_app, "Programs", "Tesseract-OCR", "tesseract.exe"))
    else:
        sys_candidates.extend(["/usr/bin/tesseract", "/usr/local/bin/tesseract"])

    for path in sys_candidates:
        if path and os.path.isfile(path):
            if bundled_td and "TESSDATA_PREFIX" not in env:
                env["TESSDATA_PREFIX"] = bundled_td
            return (path, env, bundled_td)

    return (None, env, None)


def find_tesseract_cmd() -> Optional[str]:
    cmd, _, _ = find_tesseract()
    return cmd


def _list_tesseract_langs(cmd: str, env: Dict[str, str], tessdata_dir: Optional[str]) -> set[str]:
    args = [cmd]
    if tessdata_dir and os.path.isdir(tessdata_dir):
        args.extend(["--tessdata-dir", tessdata_dir])
    args.append("--list-langs")
    try:
        proc = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=5,
            creationflags=_subprocess_creation_flags(),
            check=False,
        )
        raw = (proc.stdout or b"").decode("utf-8", errors="replace") + "\n" + (
            (proc.stderr or b"").decode("utf-8", errors="replace")
        )
        langs = set()
        for ln in raw.splitlines():
            s = ln.strip()
            if not s or "list of available languages" in s.lower() or " " in s or ":" in s or "/" in s or "\\" in s:
                continue
            langs.add(s.lower())
        if langs:
            return langs
    except Exception:
        pass

    if tessdata_dir and os.path.isdir(tessdata_dir):
        return {
            f[:-12].lower()
            for f in os.listdir(tessdata_dir)
            if f.lower().endswith(".traineddata")
        }
    return set()


def get_tesseract_status() -> dict:
    global _TESS_CACHE
    if OCR_RUNNER_OVERRIDE is not None:
        return {
            "available": True,
            "turkish": True,
            "lang": "tur+eng",
            "binary": "override",
            "tessdata": _find_bundled_tessdata(),
            "bundled": True,
            "label": "Tesseract Türkçe OCR: Hazır (tur+eng)",
        }

    if _TESS_CACHE is not None and TESSERACT_CMD_OVERRIDE is None:
        return dict(_TESS_CACHE)

    cmd, env, td_dir = find_tesseract()
    if not cmd:
        info = {
            "available": False,
            "turkish": False,
            "lang": "",
            "binary": None,
            "tessdata": None,
            "bundled": False,
            "label": "Tesseract Türkçe OCR: Kurulu Değil",
        }
        if TESSERACT_CMD_OVERRIDE is None:
            _TESS_CACHE = info
        return dict(info)

    langs = _list_tesseract_langs(cmd, env, td_dir)
    has_tur = "tur" in langs
    has_eng = "eng" in langs
    if has_tur and has_eng:
        lang = "tur+eng"
    elif has_tur:
        lang = "tur"
    elif has_eng:
        lang = "eng"
    elif langs:
        lang = sorted(langs)[0]
    else:
        lang = "eng"

    norm_cmd = cmd.replace("\\", "/").lower()
    is_bundled = any(k in norm_cmd for k in ("/opt/tahtapdf/ocr/", "vendor_ocr_win", "vendor_ocr_linux"))
    src_tag = "Gömülü Çevrimdışı Motor" if is_bundled else "Sistem Motoru"

    if has_tur:
        label = f"Tesseract Türkçe OCR: Hazır ({src_tag} • {lang})"
    else:
        label = "Tesseract OCR: Kurulu (Türkçe dil paketi eksik — tesseract-ocr-tur)"

    info = {
        "available": True,
        "turkish": has_tur,
        "lang": lang,
        "binary": cmd,
        "tessdata": td_dir,
        "bundled": is_bundled,
        "label": label,
    }
    if TESSERACT_CMD_OVERRIDE is None:
        _TESS_CACHE = info
    return dict(info)


# ==============================================================================
# Bölge Kırpma & OCR Görüntü Ön-İşleme
# ==============================================================================
def _to_fitz_clip(page, pdf_rect, expand_pt: float = 0.0) -> fitz.Rect:
    pb = page.rect
    if isinstance(pdf_rect, QRectF):
        r = pdf_rect.normalized()
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
    elif isinstance(pdf_rect, fitz.Rect):
        r = fitz.Rect(pdf_rect).normalize()
        x0, y0, x1, y1 = r.x0, r.y0, r.x1, r.y1
    else:
        a, b, c, d = pdf_rect
        x0, x1 = (a, c) if a <= c else (c, a)
        y0, y1 = (b, d) if b <= d else (d, b)

    if expand_pt > 0.0:
        x0 -= expand_pt
        y0 -= expand_pt
        x1 += expand_pt
        y1 += expand_pt

    cx0 = max(float(pb.x0), float(x0))
    cy0 = max(float(pb.y0), float(y0))
    cx1 = min(float(pb.x1), float(x1))
    cy1 = min(float(pb.y1), float(y1))
    if cx1 - cx0 < 4.0:
        cx1 = min(float(pb.x1), cx0 + 8.0)
    if cy1 - cy0 < 4.0:
        cy1 = min(float(pb.y1), cy0 + 8.0)
    return fitz.Rect(cx0, cy0, cx1, cy1)


def normalize_bullets(text: str) -> str:
    """
    OCR veya PDF metninde satır başındaki bozuk madde işaretlerini ('* ', 'e ', 'o ', '© ')
    gerçek '• ' işaretine normalize eder ve cümle ortasında bölünmüş alt satırları birleştirir.
    """
    if not text:
        return ""
    raw_lines = []
    for ln in text.split("\n"):
        s = ln.strip()
        if not s:
            raw_lines.append("")
            continue
        s = re.sub(r"^(?:[\*\•\·\▪\►\●\◦\©\®])\s*", "• ", s)
        s = re.sub(r"^[eEoO0]\s+(?=[A-ZÇĞİÖŞÜ])", "• ", s)
        raw_lines.append(s)

    # Paragraf ortasında satır sonundan bölünüp küçük harfle devam eden satırları doğal akışta birleştir
    merged: list[str] = []
    for s in raw_lines:
        if (
            merged
            and merged[-1]
            and s
            and not s.startswith("• ")
            and s[0].islower()
            and not merged[-1].endswith((".", "!", "?", ":"))
        ):
            merged[-1] = merged[-1] + " " + s
        else:
            merged.append(s)
    return "\n".join(merged)


def _clean_extracted_text(raw: str) -> str:
    if not raw:
        return ""
    s = (
        raw.replace("\xa0", " ")
        .replace("\ufd3e", "(")
        .replace("\ufd3f", ")")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\x0c", "")
    )
    lines = [ln.strip() for ln in s.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return normalize_bullets("\n".join(lines))


def _has_meaningful_text(txt: str) -> bool:
    alnum = sum(1 for ch in txt if ch.isalnum())
    return alnum >= 2


def _otsu_threshold(hist: list[int], total: int) -> int:
    if total <= 0:
        return 128
    sum_all = sum(i * hist[i] for i in range(256))
    sum_b = 0.0
    w_b = 0
    max_var = -1.0
    thresh = 128
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        var_between = float(w_b) * float(w_f) * (m_b - m_f) * (m_b - m_f)
        if var_between > max_var:
            max_var = var_between
            thresh = t
    return thresh


def _hist_percentile(hist: list[int], total: int, q: float) -> int:
    if total <= 0:
        return 255
    target = max(1, min(total, int(round(total * q))))
    acc = 0
    for v in range(256):
        acc += hist[v]
        if acc >= target:
            return v
    return 255


def _preprocess_region_for_ocr(page, clip: fitz.Rect) -> Tuple[bytes, int, int]:
    """
    Seçilen bölgeyi ana GUI thread'inde 350 DPI gri tonlamalı render eder,
    32-bit hizalı QImage kopyasına alır, küçükse >= 96 px yüksekliğe büyütür,
    koyu zemini negatifine çevirir, Otsu kontrast germe ve 20 px beyaz çerçeve uygular.
    """
    scale = 350.0 / 72.0
    est_px = (clip.width * scale) * (clip.height * scale)
    if est_px > 7_000_000 and est_px > 0:
        scale *= (7_000_000.0 / est_px) ** 0.5

    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, colorspace=fitz.csGRAY, alpha=False)
    qimg = fitz_pixmap_to_safe_qimage(pix).convertToFormat(QImage.Format_Grayscale8)
    del pix

    if qimg.height() < 96 and qimg.height() > 0:
        new_h = 96
        new_w = max(32, int(round(qimg.width() * (float(new_h) / float(qimg.height())))))
        qimg = qimg.scaled(new_w, new_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        qimg = qimg.convertToFormat(QImage.Format_Grayscale8)

    w, h = qimg.width(), qimg.height()
    bpl = qimg.bytesPerLine()
    ptr = qimg.bits()
    ptr.setsize(h * bpl)
    raw_rows = bytes(ptr)

    if bpl == w:
        gray = raw_rows
    else:
        gray = b"".join(raw_rows[row * bpl:row * bpl + w] for row in range(h))

    n = len(gray)
    if n < 16:
        return (qimage_to_png_bytes(qimg), w, h)

    hist = [0] * 256
    for v in gray:
        hist[v] += 1

    edge_hist = [0] * 256
    edge_total = 0
    band = max(1, min(4, min(w, h) // 8))
    for yy in range(h):
        row_off = yy * w
        if yy < band or yy >= h - band:
            for xx in range(w):
                edge_hist[gray[row_off + xx]] += 1
                edge_total += 1
        else:
            for xx in list(range(band)) + list(range(w - band, w)):
                edge_hist[gray[row_off + xx]] += 1
                edge_total += 1

    overall_median = _hist_percentile(hist, n, 0.50)
    edge_median = _hist_percentile(edge_hist, edge_total, 0.50) if edge_total > 0 else overall_median

    is_dark_bg = (edge_median < 128 and overall_median < 145) or (overall_median < 115)
    if is_dark_bg:
        inv_lut = bytes(255 - i for i in range(256))
        gray = gray.translate(inv_lut)
        hist = hist[::-1]

    otsu = _otsu_threshold(hist, n)
    lo = _hist_percentile(hist, n, 0.01)
    p75 = _hist_percentile(hist, n, 0.75)
    bg_floor = max(lo + 28, int(round(otsu + (255 - otsu) * 0.45)))
    hi = max(lo + 28, min(p75 if p75 > otsu else 250, bg_floor))
    if hi <= lo + 12:
        hi = min(255, lo + 40)

    span = float(max(1, hi - lo))
    stretch_lut = bytes(
        0 if i <= lo else (255 if i >= hi else int(round(((i - lo) / span) * 255.0)))
        for i in range(256)
    )
    stretched = gray.translate(stretch_lut)

    pad = 20
    pw, ph = w + 2 * pad, h + 2 * pad
    inner_img = make_aligned_gray_qimage(stretched, w, h)
    padded = QImage(pw, ph, QImage.Format_Grayscale8)
    padded.fill(255)
    painter = QPainter(padded)
    painter.drawImage(pad, pad, inner_img)
    painter.end()

    return (qimage_to_png_bytes(padded), w, h)


def _run_tesseract_once(
    cmd: str,
    env: Dict[str, str],
    tessdata_dir: Optional[str],
    png_path: str,
    lang: str,
    psm: str,
    extra_args: Optional[list[str]] = None,
) -> Tuple[int, str]:
    args = [cmd]
    if tessdata_dir and os.path.isdir(tessdata_dir):
        args.extend(["--tessdata-dir", tessdata_dir])
    args.extend([png_path, "stdout", "-l", lang, "--oem", "1", "--psm", psm])
    if extra_args:
        args.extend(extra_args)
    proc = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        timeout=10,
        creationflags=_subprocess_creation_flags(),
        check=False,
    )
    out = (proc.stdout or b"").decode("utf-8", errors="replace")
    return (proc.returncode, out)


def extract_region_text(page, pdf_rect) -> Tuple[str, str, bool]:
    """Hibrit bölgesel metin çıkarıcı: (text, source, ocr_available)."""
    clip_tight = _to_fitz_clip(page, pdf_rect, expand_pt=0.0)

    try:
        digital_raw = page.get_text("text", clip=clip_tight, sort=True)
    except TypeError:
        digital_raw = page.get_text("text", clip=clip_tight)
    except Exception:
        digital_raw = ""

    digital_txt = _clean_extracted_text(digital_raw)
    if _has_meaningful_text(digital_txt):
        status = get_tesseract_status()
        return (digital_txt, "digital", bool(status["available"]))

    clip_ocr = _to_fitz_clip(page, pdf_rect, expand_pt=2.5)
    png_bytes, inner_w, inner_h = _preprocess_region_for_ocr(page, clip_ocr)

    status = get_tesseract_status()
    if not status["available"]:
        return ("", "ocr", False)

    fd, tmp_png = tempfile.mkstemp(prefix="tahtapdf_ocr_", suffix=".png")
    os.close(fd)
    try:
        with open(tmp_png, "wb") as fh:
            fh.write(png_bytes)

        if OCR_RUNNER_OVERRIDE is not None:
            ocr_raw = OCR_RUNNER_OVERRIDE(tmp_png, status["lang"] or "tur+eng")
            return (_clean_extracted_text(ocr_raw), "ocr", True)

        cmd, env, td_dir = find_tesseract()
        if not cmd:
            return ("", "ocr", False)

        lang = status["lang"] or "tur+eng"
        aspect = float(inner_w) / float(max(1, inner_h))
        primary_psm = "7" if (aspect > 3.5 and inner_h < 140) else "6"
        psm_chain = [primary_psm]
        if primary_psm == "7":
            psm_chain.append("6")
        psm_chain.append("11")

        best_txt = ""
        for psm in psm_chain:
            rc, raw_out = _run_tesseract_once(cmd, env, td_dir, tmp_png, lang, psm)
            txt = _clean_extracted_text(raw_out)
            if rc != 0 and "+" in lang:
                fallback_lang = "tur" if status.get("turkish") else "eng"
                rc, raw_out = _run_tesseract_once(cmd, env, td_dir, tmp_png, fallback_lang, psm)
                txt = _clean_extracted_text(raw_out)
            if _has_meaningful_text(txt):
                return (txt, "ocr", True)
            if len(txt) > len(best_txt):
                best_txt = txt

        return (best_txt, "ocr", True)
    except Exception:
        return ("", "ocr", bool(status["available"]))
    finally:
        try:
            if os.path.exists(tmp_png):
                os.remove(tmp_png)
        except OSError:
            pass


# ==============================================================================
# Bukalemun Renk Örnekleme ve Doku Koruyan Arka Plan Temizleme (Texture Inpaint)
# ==============================================================================
def _median_int(vals: list[int]) -> int:
    if not vals:
        return 255
    s = sorted(vals)
    m = len(s) // 2
    if len(s) % 2 == 1:
        return s[m]
    return (s[m - 1] + s[m]) // 2


def _luma(r: int, g: int, b: int) -> float:
    return 0.299 * r + 0.587 * g + 0.114 * b


def sample_region_colors(page, pdf_rect) -> Tuple[QColor, QColor]:
    """Seçilen bölgenin kenar şeridinden zemin rengini, iç çekirdekten yazı rengini örnekler."""
    clip = _to_fitz_clip(page, pdf_rect, expand_pt=0.0)
    max_dim = max(1.0, float(max(clip.width, clip.height)))
    scale = min(2.5, max(1.25, 360.0 / max_dim))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, colorspace=fitz.csRGB, alpha=False)
    w, h, stride = int(pix.width), int(pix.height), int(pix.stride)
    buf = bytes(pix.samples)
    del pix

    if w < 3 or h < 3:
        return (QColor("#FFFFFF"), QColor("#0F172A"))

    band = 3 if min(w, h) >= 14 else (2 if min(w, h) >= 7 else 1)
    rs, gs, bs = [], [], []

    for y in range(h):
        row_off = y * stride
        edge_y = (y < band) or (y >= h - band)
        if edge_y:
            for x in range(w):
                idx = row_off + x * 3
                rs.append(buf[idx])
                gs.append(buf[idx + 1])
                bs.append(buf[idx + 2])
        else:
            for x in list(range(band)) + list(range(w - band, w)):
                idx = row_off + x * 3
                rs.append(buf[idx])
                gs.append(buf[idx + 1])
                bs.append(buf[idx + 2])

    bg_r = _median_int(rs)
    bg_g = _median_int(gs)
    bg_b = _median_int(bs)
    bg_color = QColor(bg_r, bg_g, bg_b)
    bg_lum = _luma(bg_r, bg_g, bg_b)

    iy0, iy1 = (band, h - band) if h > 2 * band + 2 else (0, h)
    ix0, ix1 = (band, w - band) if w > 2 * band + 2 else (0, w)
    step_y = max(1, (iy1 - iy0) // 64)
    step_x = max(1, (ix1 - ix0) // 64)
    contrasts: list[tuple[int, int, int, int]] = []
    for y in range(iy0, iy1, step_y):
        row_off = y * stride
        for x in range(ix0, ix1, step_x):
            idx = row_off + x * 3
            r, g, b = buf[idx], buf[idx + 1], buf[idx + 2]
            dr, dg, db = r - bg_r, g - bg_g, b - bg_b
            dist2 = 2 * dr * dr + 4 * dg * dg + 3 * db * db
            contrasts.append((dist2, r, g, b))

    default_fg = QColor("#0F172A") if bg_lum >= 135.0 else QColor("#F8FAFC")
    if not contrasts:
        return (bg_color, default_fg)

    strong = [t for t in contrasts if t[0] >= 4800]
    if not strong:
        return (bg_color, default_fg)

    strong.sort(key=lambda t: t[0], reverse=True)
    max_cap = max(1, int(round(len(contrasts) * 0.15)))
    core_k = max(1, min(max_cap, int(round(len(strong) * 0.15))))
    core = strong[:core_k]

    fg_r = _median_int([t[1] for t in core])
    fg_g = _median_int([t[2] for t in core])
    fg_b = _median_int([t[3] for t in core])
    dr, dg, db = fg_r - bg_r, fg_g - bg_g, fg_b - bg_b
    if (2 * dr * dr + 4 * dg * dg + 3 * db * db) < 4800 or abs(_luma(fg_r, fg_g, fg_b) - bg_lum) < 35.0:
        return (bg_color, default_fg)

    return (bg_color, QColor(fg_r, fg_g, fg_b))


def build_clean_background(page, pdf_rect) -> Tuple[bytes, str, str]:
    """
    Parşömen, gravür, renk geçişi veya dokulu sunum zeminini bozmadan yalnızca harf piksellerini
    temizleyerek (bg_png_bytes, bg_hex, fg_hex) döndürür (< 40 ms, saf Python + QImage).
    """
    clip = _to_fitz_clip(page, pdf_rect, expand_pt=0.0)
    bg_qcol, fg_qcol = sample_region_colors(page, clip)
    bg_hex = bg_qcol.name().upper()
    fg_hex = fg_qcol.name().upper()

    scale = 100.0 / 72.0
    est_px = (clip.width * scale) * (clip.height * scale)
    if est_px > 26_000 and est_px > 0:
        scale *= (26_000.0 / est_px) ** 0.5
    scale = max(0.55, scale)

    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, colorspace=fitz.csRGB, alpha=False)
    w, h, stride = int(pix.width), int(pix.height), int(pix.stride)
    raw_samples = bytes(pix.samples)
    del pix

    if w < 6 or h < 6:
        tiny = QImage(max(2, w), max(2, h), QImage.Format_RGB888)
        tiny.fill(bg_qcol)
        return (qimage_to_png_bytes(tiny), bg_hex, fg_hex)

    row_b = w * 3
    if stride == row_b:
        rgb = bytearray(raw_samples[:row_b * h])
    else:
        rgb = bytearray(row_b * h)
        for yy in range(h):
            so = yy * stride
            do = yy * row_b
            rgb[do:do + row_b] = raw_samples[so:so + row_b]
    del raw_samples

    is_light_bg = _luma(bg_qcol.red(), bg_qcol.green(), bg_qcol.blue()) >= 125.0

    # 1) 16x16 bloklarda yerel kağıt/doku medyan rengi (%65 arka plan dilimi)
    B = 16
    gw = max(1, (w + B - 1) // B)
    gh = max(1, (h + B - 1) // B)
    grid_r = [bg_qcol.red()] * (gw * gh)
    grid_g = [bg_qcol.green()] * (gw * gh)
    grid_b = [bg_qcol.blue()] * (gw * gh)

    for gy in range(gh):
        y0 = gy * B
        y1 = min(h, y0 + B)
        for gx in range(gw):
            x0 = gx * B
            x1 = min(w, x0 + B)
            pts = []
            for yy in range(y0, y1, 3):
                ro = yy * row_b
                for xx in range(x0, x1, 3):
                    idx = ro + xx * 3
                    r, g, b = rgb[idx], rgb[idx + 1], rgb[idx + 2]
                    pts.append((r + g + g + b, r, g, b))
            if not pts:
                continue
            pts.sort()
            if is_light_bg:
                bg_slice = pts[max(0, int(len(pts) * 0.35)):]
            else:
                bg_slice = pts[:max(1, int(math.ceil(len(pts) * 0.65)))]
            mid_i = len(bg_slice) // 2
            gi = gy * gw + gx
            grid_r[gi] = bg_slice[mid_i][1]
            grid_g[gi] = bg_slice[mid_i][2]
            grid_b[gi] = bg_slice[mid_i][3]

    if gw * gh >= 4:
        sm_r, sm_g, sm_b = grid_r[:], grid_g[:], grid_b[:]
        for gy in range(gh):
            for gx in range(gw):
                nr, ng, nb = [], [], []
                for ny in range(max(0, gy - 1), min(gh, gy + 2)):
                    for nx in range(max(0, gx - 1), min(gw, gx + 2)):
                        ni = ny * gw + nx
                        nr.append(grid_r[ni])
                        ng.append(grid_g[ni])
                        nb.append(grid_b[ni])
                gi = gy * gw + gx
                mr, mg, mb = _median_int(nr), _median_int(ng), _median_int(nb)
                if abs(grid_r[gi] - mr) + abs(grid_g[gi] - mg) + abs(grid_b[gi] - mb) > 48:
                    sm_r[gi], sm_g[gi], sm_b[gi] = mr, mg, mb
        grid_r, grid_g, grid_b = sm_r, sm_g, sm_b

    # 2) Harf maskesi + C hızında dilim kaydırmalı 2 px genişletme (dilation)
    edge_diffs = []
    for xx in range(0, w, max(1, w // 32)):
        for yy in (0, h - 1):
            idx = yy * row_b + xx * 3
            gi = (yy // B) * gw + (xx // B)
            edge_diffs.append(max(
                abs(rgb[idx] - grid_r[gi]),
                abs(rgb[idx + 1] - grid_g[gi]),
                abs(rgb[idx + 2] - grid_b[gi]),
            ))
    edge_diffs.sort()
    p75_edge = edge_diffs[min(len(edge_diffs) - 1, int(len(edge_diffs) * 0.75))] if edge_diffs else 8
    thresh = max(24, min(48, p75_edge + 20))
    thresh2 = thresh * 2

    # Her satır için blok rengini önden genişlet
    raw_mask = bytearray(w * h)
    r_ch = rgb[0::3]
    g_ch = rgb[1::3]
    b_ch = rgb[2::3]
    x_blk = [min(gw - 1, xx // B) for xx in range(w)]

    for yy in range(h):
        gy_off = min(gh - 1, yy // B) * gw
        mo = yy * w
        for xx in range(w):
            gi = gy_off + x_blk[xx]
            pos = mo + xx
            dr = r_ch[pos] - grid_r[gi]
            if dr < 0:
                dr = -dr
            dg = g_ch[pos] - grid_g[gi]
            if dg < 0:
                dg = -dg
            db = b_ch[pos] - grid_b[gi]
            if db < 0:
                db = -db
            if dr > thresh or dg > thresh or db > thresh or (dr + dg + db) > thresh2:
                raw_mask[pos] = 1

    # Yalnızca raw_mask == 1 olan noktaların 5x5 komşuluğunu C-find ile genişlet (< 2 ms!)
    mask = bytearray(raw_mask)
    total_px = w * h
    pos = raw_mask.find(1, 0)
    while pos != -1:
        yy, xx = divmod(pos, w)
        y_a = 0 if yy < 2 else yy - 2
        y_b = h if yy + 3 > h else yy + 3
        x_a = 0 if xx < 2 else xx - 2
        x_b = w if xx + 3 > w else xx + 3
        span = x_b - x_a
        ones = b"\x01" * span
        for ny in range(y_a, y_b):
            ms = ny * w + x_a
            mask[ms:ms + span] = ones
        pos = raw_mask.find(1, pos + 1)
    del raw_mask

    # 3) Yalnızca mask == 1 olan harf piksellerinde dikey + yatay kağıt komşusu ara ve doldur
    out_rgb = bytearray(rgb)
    pos = mask.find(1, 0)
    while pos != -1:
        yy, xx = divmod(pos, w)
        ro = yy * row_b

        # Üst ve alt en yakın maskesiz kağıt pikseli (aynı x sütunu -> dikey parşömen çizgilerini korur!)
        uy = yy - 1
        while uy >= 0 and mask[uy * w + xx]:
            uy -= 1
        dy = yy + 1
        while dy < h and mask[dy * w + xx]:
            dy += 1

        # Sol ve sağ en yakın maskesiz kağıt pikseli
        mo = yy * w
        lx = xx - 1
        while lx >= 0 and mask[mo + lx]:
            lx -= 1
        rx = xx + 1
        while rx < w and mask[mo + rx]:
            rx += 1

        acc_w = 0.0
        acc_r = 0.0
        acc_g = 0.0
        acc_b = 0.0

        if uy >= 0:
            wt = 2.4 / float(yy - uy)
            ui = uy * row_b + xx * 3
            acc_r += wt * rgb[ui]
            acc_g += wt * rgb[ui + 1]
            acc_b += wt * rgb[ui + 2]
            acc_w += wt
        if dy < h:
            wt = 2.4 / float(dy - yy)
            di = dy * row_b + xx * 3
            acc_r += wt * rgb[di]
            acc_g += wt * rgb[di + 1]
            acc_b += wt * rgb[di + 2]
            acc_w += wt
        if lx >= 0:
            wt = 1.0 / float(xx - lx)
            li = ro + lx * 3
            acc_r += wt * rgb[li]
            acc_g += wt * rgb[li + 1]
            acc_b += wt * rgb[li + 2]
            acc_w += wt
        if rx < w:
            wt = 1.0 / float(rx - xx)
            ri = ro + rx * 3
            acc_r += wt * rgb[ri]
            acc_g += wt * rgb[ri + 1]
            acc_b += wt * rgb[ri + 2]
            acc_w += wt

        if acc_w > 0.0:
            pr = int(acc_r / acc_w + 0.5)
            pg_ = int(acc_g / acc_w + 0.5)
            pb = int(acc_b / acc_w + 0.5)
        else:
            gi = min(gh - 1, yy // B) * gw + x_blk[xx]
            pr, pg_, pb = grid_r[gi], grid_g[gi], grid_b[gi]

        ref_y = uy - ((yy - uy) % 5) - 1 if uy >= 6 else (dy + ((dy - yy) % 5) + 1 if dy < h - 6 else -1)
        if 0 <= ref_y < h and not mask[ref_y * w + xx]:
            ref_i = ref_y * row_b + xx * 3
            rgi = min(gh - 1, ref_y // B) * gw + x_blk[xx]
            pr = max(0, min(255, pr + (rgb[ref_i] - grid_r[rgi]) // 2))
            pg_ = max(0, min(255, pg_ + (rgb[ref_i + 1] - grid_g[rgi]) // 2))
            pb = max(0, min(255, pb + (rgb[ref_i + 2] - grid_b[rgi]) // 2))

        oi = ro + xx * 3
        out_rgb[oi] = pr
        out_rgb[oi + 1] = pg_
        out_rgb[oi + 2] = pb

        pos = mask.find(1, pos + 1)

    clean_img = make_aligned_rgb_qimage(out_rgb, w, h)
    png_data = qimage_to_png_bytes(clean_img)
    del out_rgb, rgb, mask, r_ch, g_ch, b_ch
    return (png_data, bg_hex, fg_hex)


# ==============================================================================
# Yazı Stili Algılama (Serif / Sans, • Kalın Başlık:, İtalik, Gerçek Punto)
# ==============================================================================
def _detect_style_from_digital_dict(d: dict) -> Optional[dict]:
    """Dijital PDF katmanındaki span'lardan gerçek font ailesi, punto, italik ve kalın başlık yapısını okur."""
    spans_all = []
    line_records = []
    for blk in d.get("blocks", []):
        if blk.get("type", 0) != 0:
            continue
        for ln in blk.get("lines", []):
            ln_spans = [s for s in ln.get("spans", []) if (s.get("text") or "").strip()]
            if not ln_spans:
                continue
            line_records.append((ln.get("bbox"), ln_spans))
            spans_all.extend(ln_spans)

    total_chars = sum(len((s.get("text") or "").strip()) for s in spans_all)
    if total_chars < 2:
        return None

    serif_chars = 0
    bold_chars = 0
    italic_chars = 0
    sizes = []
    color_votes: dict[str, int] = {}

    def _is_span_bold(sp: dict) -> bool:
        fl = int(sp.get("flags", 0))
        fn = (sp.get("font") or "").lower()
        return bool(fl & 16) or any(k in fn for k in ("bold", "black", "heavy", "demi", "semibold"))

    def _is_span_italic(sp: dict) -> bool:
        fl = int(sp.get("flags", 0))
        fn = (sp.get("font") or "").lower()
        return bool(fl & 2) or any(k in fn for k in ("italic", "oblique", "ital"))

    for sp in spans_all:
        txt = (sp.get("text") or "").strip()
        clen = len(txt)
        fn = (sp.get("font") or "").lower()
        if any(k in fn for k in SERIF_KEYWORDS) and "sans" not in fn:
            serif_chars += clen
        if _is_span_bold(sp):
            bold_chars += clen
        if _is_span_italic(sp):
            italic_chars += clen
        sz = float(sp.get("size", 14.0))
        sizes.extend([sz] * max(1, min(20, clen)))
        col_int = int(sp.get("color", 0))
        hx = "#%06X" % (col_int & 0xFFFFFF)
        color_votes[hx] = color_votes.get(hx, 0) + clen

    sizes.sort()
    med_size = round(max(7.0, min(64.0, sizes[len(sizes) // 2])), 1)
    fg_hex = max(color_votes.items(), key=lambda kv: kv[1])[0] if color_votes else "#0F172A"
    kind = "serif" if serif_chars * 2 >= total_chars else "sans"
    is_italic = italic_chars * 2 >= total_chars

    # Satır başında kalın başlık + ':' + normal gövde yapısı var mı?
    lead_bold_hits = 0
    colon_lines = 0
    for _bbox, l_spans in line_records:
        joined = "".join(s.get("text", "") for s in l_spans).strip()
        cpos = joined.find(":")
        if 1 <= cpos <= 48 and len(joined) > cpos + 3:
            colon_lines += 1
            if _is_span_bold(l_spans[0]) and not _is_span_bold(l_spans[-1]):
                lead_bold_hits += 1

    if lead_bold_hits > 0:
        is_lead_bold = True
        is_all_bold = False
    else:
        is_all_bold = (bold_chars / float(max(1, total_chars))) >= 0.72
        is_lead_bold = False

    # Çok satırlıysa satır aralığı çarpanını bbox'lardan hesapla
    line_spacing = 1.20
    if len(line_records) >= 2:
        tops = [float(b[1]) for b, _ in line_records if b]
        diffs = [tops[i + 1] - tops[i] for i in range(len(tops) - 1) if 4.0 < (tops[i + 1] - tops[i]) < med_size * 2.5]
        if diffs:
            diffs.sort()
            line_spacing = round(max(1.08, min(1.55, diffs[len(diffs) // 2] / max(6.0, med_size))), 2)

    return {
        "font_family_kind": kind,
        "font_size": med_size,
        "bold": is_all_bold,
        "italic": is_italic,
        "lead_bold": is_lead_bold,
        "line_spacing": line_spacing,
        "fg_color": fg_hex,
    }


def _analyze_raster_typography(page, clip: fitz.Rect, text_hint: str) -> dict:
    """
    Taranmış resim / sunum bölgesinde piksel maskesi üzerinden:
      1. Satır yüksekliği -> gerçek punto (detected_pt) ve satır aralığı (line_spacing),
      2. Harf tabanlarındaki yatay tırnak (serif) çıkıntısı -> 'serif' | 'sans',
      3. ':' öncesi başlık vuruş kalınlığı -> lead_bold
    analizini yapar.
    """
    dpi = 216.0
    scale = dpi / 72.0  # 3.0 px / pt
    est_px = (clip.width * scale) * (clip.height * scale)
    if est_px > 480_000 and est_px > 0:
        scale *= (480_000.0 / est_px) ** 0.5
    scale = max(1.5, scale)

    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, colorspace=fitz.csGRAY, alpha=False)
    w, h, stride = int(pix.width), int(pix.height), int(pix.stride)
    raw = bytes(pix.samples)
    del pix

    if w < 12 or h < 10:
        return {
            "font_family_kind": "sans",
            "font_size": 14.0,
            "bold": False,
            "italic": False,
            "lead_bold": False,
            "line_spacing": 1.20,
        }

    gray = raw if stride == w else b"".join(raw[y * stride:y * stride + w] for y in range(h))
    hist = [0] * 256
    for v in gray:
        hist[v] += 1
    n = w * h
    med = _hist_percentile(hist, n, 0.50)
    if med < 125:
        inv = bytes(255 - i for i in range(256))
        gray = gray.translate(inv)
        hist = hist[::-1]

    otsu = _otsu_threshold(hist, n)
    ink_thr = min(225, max(40, int(round((otsu + _hist_percentile(hist, n, 0.80)) * 0.5))))
    ink = bytearray(1 if v <= ink_thr else 0 for v in gray)

    # Yatay projeksiyon ile metin satır bantlarını [y0, y1] bul
    row_counts = [sum(ink[y * w:(y + 1) * w]) for y in range(h)]
    min_row_ink = max(2, w // 90)
    lines: list[tuple[int, int]] = []
    in_line = False
    ly0 = 0
    gap = 0
    for y, rc in enumerate(row_counts):
        if rc >= min_row_ink:
            if not in_line:
                ly0 = y
                in_line = True
            gap = 0
        elif in_line:
            gap += 1
            if gap >= 3:
                y_end = y - gap
                if y_end - ly0 + 1 >= 7:
                    lines.append((ly0, y_end))
                in_line = False
                gap = 0
    if in_line and (h - 1 - ly0 + 1) >= 7:
        lines.append((ly0, h - 1))

    if not lines:
        return {
            "font_family_kind": "sans",
            "font_size": 14.0,
            "bold": False,
            "italic": False,
            "lead_bold": False,
            "line_spacing": 1.20,
        }

    line_heights = sorted(y1 - y0 + 1 for y0, y1 in lines)
    med_lh_px = float(line_heights[len(line_heights) // 2])
    # Türkçe büyük harf + uzantılı harf (ğ, ş, ç, p, y) kutu yüksekliği ~ 0.88 * em; yalnızca büyük+küçük ~ 0.76 * em
    has_descender = any(ch in (text_hint or "") for ch in "ğşçpyqj()")
    em_ratio = 0.88 if has_descender else 0.75
    detected_pt = round(max(8.5, min(48.0, (med_lh_px / em_ratio) / scale)), 1)

    line_spacing = 1.20
    if len(lines) >= 2:
        pitches = [lines[i + 1][0] - lines[i][0] for i in range(len(lines) - 1)]
        pitches = [p for p in pitches if p > med_lh_px * 0.8]
        if pitches:
            pitches.sort()
            line_spacing = round(max(1.08, min(1.55, pitches[len(pitches) // 2] / max(6.0, detected_pt * scale))), 2)

    # Serif (Tırnaklı) vs Sans-Serif (Düz) Analizi:
    # Gövde ortasındaki dikey bacakların (stem) harf tabanında (baseline) yatay tırnak çıkıntısıyla genişleme oranı
    total_stems = 0
    serif_flared_stems = 0

    for y0, y1 in lines:
        lh = y1 - y0 + 1
        if lh < 11:
            continue
        # Harf tabanını (baseline) bul: alt %42 dilimde mürekkepten boşluğa geçişin en yoğun olduğu satır
        b_start = y0 + int(lh * 0.58)
        b_end = min(h - 2, y0 + int(lh * 0.94))
        best_base_y = y0 + int(lh * 0.76)
        best_trans = -1
        for by in range(b_start, max(b_start + 1, b_end + 1)):
            ro_cur = by * w
            ro_nxt = (by + 1) * w
            tr = sum(1 for xx in range(w) if ink[ro_cur + xx] and not ink[ro_nxt + xx])
            if tr > best_trans:
                best_trans = tr
                best_base_y = by

        y_mid = y0 + int(lh * 0.48)
        if not (0 <= y_mid < best_base_y < h):
            continue

        # y_mid satırındaki dikey harf bacaklarını (run) bul
        mid_ro = y_mid * w
        xx = 1
        max_stem_w = max(4, int(lh * 0.30))
        while xx < w - 1:
            if ink[mid_ro + xx]:
                xa = xx
                while xx < w and ink[mid_ro + xx]:
                    xx += 1
                xb = xx - 1
                stem_w = xb - xa + 1
                if 2 <= stem_w <= max_stem_w:
                    cx = (xa + xb) // 2
                    # Aynı bacağın best_base_y (veya best_base_y - 1) satırındaki yatay genişliğini ölç
                    best_foot_w = stem_w
                    for fy in (best_base_y, max(y_mid + 1, best_base_y - 1)):
                        fro = fy * w
                        if not ink[fro + cx]:
                            continue
                        fa, fb = cx, cx
                        while fa > 0 and ink[fro + fa - 1]:
                            fa -= 1
                        while fb < w - 1 and ink[fro + fb + 1]:
                            fb += 1
                        fw = fb - fa + 1
                        if fw > best_foot_w:
                            best_foot_w = fw
                    # Birleşik kelimeleri dışla, gerçek tırnak genişlemesini (1.35x..3.4x) say
                    if best_foot_w <= stem_w * 3.6:
                        total_stems += 1
                        if best_foot_w >= stem_w + 2 and (best_foot_w / float(stem_w)) >= 1.34:
                            serif_flared_stems += 1
            else:
                xx += 1

    is_serif = (total_stems >= 4 and (serif_flared_stems / float(total_stems)) >= 0.22)

    # '• Kalın Başlık: Açıklama' (lead_bold) Analizi
    lead_bold = False
    norm_txt = normalize_bullets(text_hint or "")
    first_nonempty = next((ln.strip() for ln in norm_txt.splitlines() if ln.strip()), "")
    colon_idx = first_nonempty.find(":")
    if 2 <= colon_idx <= 48 and len(first_nonempty) > colon_idx + 4 and lines:
        # İlk satırda ':' öncesi (sol %35) ile ':' sonrası (sağ %55) ortalama dikey vuruş kalınlığını karşılaştır
        y0, y1 = lines[0]
        ym = (y0 + y1) // 2
        # Metnin yatay sınırlarını bul
        xs_ink = [x for x in range(w) if any(ink[yy * w + x] for yy in range(y0, y1 + 1))]
        if len(xs_ink) >= 20:
            lx0, lx1 = xs_ink[0], xs_ink[-1]
            span_x = max(10, lx1 - lx0)
            ratio_colon = min(0.65, max(0.18, colon_idx / float(max(10, len(first_nonempty)))))
            split_x = lx0 + int(span_x * ratio_colon)

            def _avg_stroke_w(xa_lim: int, xb_lim: int) -> float:
                widths = []
                for sy in (max(y0, ym - 1), ym, min(y1, ym + 1)):
                    ro = sy * w
                    cx = xa_lim
                    while cx < xb_lim:
                        if ink[ro + cx]:
                            s0 = cx
                            while cx < xb_lim and ink[ro + cx]:
                                cx += 1
                            rw = cx - s0
                            if 1 <= rw <= max(12, (y1 - y0) // 2):
                                widths.append(rw)
                        else:
                            cx += 1
                return (sum(widths) / float(len(widths))) if widths else 0.0

            w_left = _avg_stroke_w(lx0, split_x)
            w_right = _avg_stroke_w(split_x + 4, lx1)
            if w_right > 0 and w_left >= w_right * 1.08:
                lead_bold = True
            elif first_nonempty.startswith("• ") and colon_idx <= 36:
                lead_bold = True

    return {
        "font_family_kind": "serif" if is_serif else "sans",
        "font_size": detected_pt,
        "bold": False,
        "italic": False,
        "lead_bold": lead_bold,
        "line_spacing": line_spacing,
    }


def detect_region_style(page, pdf_rect, ocr_text: str = "") -> dict:
    """
    Seçilen bölgenin yazı stilini (Serif/Sans, gerçek punto, kalın başlık ':', italik, satır aralığı,
    zemin/yazı rengi ve madde işareti normalize metin) otomatik algılar.
    """
    clip = _to_fitz_clip(page, pdf_rect, expand_pt=0.0)
    bg_qcol, fg_qcol = sample_region_colors(page, clip)
    bg_hex = bg_qcol.name().upper()
    fg_hex = fg_qcol.name().upper()

    norm_text = normalize_bullets(ocr_text or "")

    # 1) Dijital PDF katmanı varsa doğrudan gerçek font ve span bilgilerini al
    try:
        d = page.get_text("dict", clip=clip)
        dig_style = _detect_style_from_digital_dict(d)
    except Exception:
        dig_style = None

    if dig_style is not None:
        dig_style["bg_color"] = bg_hex
        # Dijital katmandaki renk zemine çok yakınsa örneklenen kontrast rengini koru
        dig_fg = QColor(dig_style["fg_color"])
        if abs(_luma(dig_fg.red(), dig_fg.green(), dig_fg.blue()) - _luma(bg_qcol.red(), bg_qcol.green(), bg_qcol.blue())) < 30:
            dig_style["fg_color"] = fg_hex
        dig_style["normalized_text"] = norm_text
        return dig_style

    # 2) Taranmış görsel / sunum katmanı: piksel kontur + tırnak + satır yüksekliği analizi
    rast = _analyze_raster_typography(page, _to_fitz_clip(page, pdf_rect, expand_pt=2.0), norm_text)
    rast["bg_color"] = bg_hex
    rast["fg_color"] = fg_hex
    rast["normalized_text"] = norm_text
    return rast


# ==============================================================================
# Serif & Sans-Serif Sistem Unicode TTF Font Bulucu ve Qt Kayıtçısı
# ==============================================================================
def find_style_font_files(kind: str = "sans") -> dict:
    """
    'serif' veya 'sans' için sistemdeki Türkçe destekli TTF dosya yollarını döndürür:
      {"regular": path, "bold": path, "italic": path, "bold_italic": path}
    """
    if kind == "serif":
        candidates = [
            # Pardus / Debian / Ubuntu
            (
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf",
            ),
            (
                "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
                "/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf",
                "/usr/share/fonts/truetype/liberation2/LiberationSerif-Italic.ttf",
                "/usr/share/fonts/truetype/liberation2/LiberationSerif-BoldItalic.ttf",
            ),
            (
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
            ),
            (
                "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSerifItalic.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSerifBoldItalic.ttf",
            ),
        ]
        if sys.platform.startswith("win"):
            fdir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            candidates = [
                (
                    os.path.join(fdir, "georgia.ttf"),
                    os.path.join(fdir, "georgiab.ttf"),
                    os.path.join(fdir, "georgiai.ttf"),
                    os.path.join(fdir, "georgiaz.ttf"),
                ),
                (
                    os.path.join(fdir, "times.ttf"),
                    os.path.join(fdir, "timesbd.ttf"),
                    os.path.join(fdir, "timesi.ttf"),
                    os.path.join(fdir, "timesbi.ttf"),
                ),
            ] + candidates
    else:
        candidates = [
            (
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
            ),
            (
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
            ),
            (
                "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation2/LiberationSans-Italic.ttf",
                "/usr/share/fonts/truetype/liberation2/LiberationSans-BoldItalic.ttf",
            ),
            (
                "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSansOblique.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSansBoldOblique.ttf",
            ),
        ]
        if sys.platform.startswith("win"):
            fdir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            candidates = [
                (
                    os.path.join(fdir, "arial.ttf"),
                    os.path.join(fdir, "arialbd.ttf"),
                    os.path.join(fdir, "ariali.ttf"),
                    os.path.join(fdir, "arialbi.ttf"),
                ),
                (
                    os.path.join(fdir, "segoeui.ttf"),
                    os.path.join(fdir, "segoeuib.ttf"),
                    os.path.join(fdir, "segoeuii.ttf"),
                    os.path.join(fdir, "segoeuiz.ttf"),
                ),
            ] + candidates

    for reg, bld, ita, bi in candidates:
        if os.path.isfile(reg):
            return {
                "regular": reg,
                "bold": bld if os.path.isfile(bld) else reg,
                "italic": ita if os.path.isfile(ita) else reg,
                "bold_italic": bi if os.path.isfile(bi) else (bld if os.path.isfile(bld) else reg),
            }
    return {"regular": None, "bold": None, "italic": None, "bold_italic": None}


def find_unicode_fonts() -> Tuple[Optional[str], Optional[str]]:
    f = find_style_font_files("sans")
    return (f["regular"], f["bold"])


def ensure_style_qfont_family(kind: str = "sans") -> str:
    """'serif' veya 'sans' font ailesini QFontDatabase'e kaydedip gerçek Qt aile adını döndürür."""
    k = "serif" if kind == "serif" else "sans"
    if k in _LOADED_FONT_FAMILIES:
        return _LOADED_FONT_FAMILIES[k]
    try:
        from PyQt5.QtGui import QFontDatabase, QGuiApplication
        if QGuiApplication.instance() is not None:
            files = find_style_font_files(k)
            fams = []
            for key in ("regular", "bold", "italic", "bold_italic"):
                fp = files.get(key)
                if fp and os.path.isfile(fp):
                    fid = QFontDatabase.addApplicationFont(fp)
                    if fid >= 0:
                        fams.extend(QFontDatabase.applicationFontFamilies(fid))
            if fams:
                _LOADED_FONT_FAMILIES[k] = fams[0]
                return _LOADED_FONT_FAMILIES[k]
    except Exception:
        pass
    if k == "serif":
        return "Georgia" if os.name == "nt" else "Liberation Serif"
    return "Arial" if os.name == "nt" else "DejaVu Sans"


def ensure_unicode_qfont_family() -> str:
    return ensure_style_qfont_family("sans")
