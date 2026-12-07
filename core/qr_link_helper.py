# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - %100 Çevrimdışı Gömülü QR Kod Çözücü, PDF Bağlantı Yakalayıcı ve Temiz Tarayıcı Başlatıcı.

Harici hiçbir sistem kütüphanesine (`libzbar0`, `opencv` vb.) ihtiyaç duymaz:
1. Gömülü PDF linklerini (`LINK_URI`, `LINK_GOTO`, `LINK_NAMED`) yakalar.
2. Sayfaya düz piksel resmi olarak basılmış karekodları (ISO/IEC 18004 Version 1-15,
   L/M/Q/H hata düzeltme, Finder 1:1:3:1:1 tespiti, adaptif eşikleme, perspektif homografi,
   8 maske ve GF(256) Reed-Solomon hata düzeltmesi ile) saf Python'da çözer.
3. Dijital satır metni içindeki açık `https://`, `http://` ve `www.` adreslerini yakalar.
4. Pardus ETAP 23 GNOME üzerinde sistem tarayıcısını `vendor_qt` / `LD_LIBRARY_PATH` kirliliğinden
   arındırılmış `clean_env` ile güvenle açar.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
from typing import Callable, List, Optional, Sequence, Tuple

import fitz
from PyQt5.QtCore import QPointF, QRectF, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QImage

from core.pdf_engine import FitzCompat

# Testlerde dış tarayıcı çağrısını yakalamak için kanca
BROWSER_OPEN_HOOK: Optional[Callable[[str, dict], bool]] = None

_URL_RE = re.compile(
    r"(?:https?://[^\s<>()\"']+|www\.[A-Za-z0-9][A-Za-z0-9.-]+\.[A-Za-z]{2,}[^\s<>()\"']*)",
    re.IGNORECASE,
)

# ==============================================================================
# GF(256) (0x11D) Aritmetiği ve Reed-Solomon Hata Düzeltme / Üretme
# ==============================================================================
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256


def _init_gf() -> None:
    x = 1
    for i in range(255):
        _GF_EXP[i] = x
        _GF_LOG[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _GF_EXP[i] = _GF_EXP[i - 255]


_init_gf()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _gf_div(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("GF(256) sıfıra bölme")
    if a == 0:
        return 0
    return _GF_EXP[(_GF_LOG[a] + 255 - _GF_LOG[b]) % 255]


def _gf_pow(a: int, power: int) -> int:
    return _GF_EXP[(_GF_LOG[a] * power) % 255]


def _gf_poly_mul(p: List[int], q: List[int]) -> List[int]:
    r = [0] * (len(p) + len(q) - 1)
    for j, qv in enumerate(q):
        if qv:
            for i, pv in enumerate(p):
                if pv:
                    r[i + j] ^= _gf_mul(pv, qv)
    return r


def _gf_poly_eval(poly: Sequence[int], x: int) -> int:
    y = poly[0]
    for c in poly[1:]:
        y = _gf_mul(y, x) ^ c
    return y


def rs_encode_msg(msg_in: Sequence[int], nsym: int) -> List[int]:
    """Mesaj baytlarına `nsym` adet Reed-Solomon hata düzeltme baytı ekler."""
    gen = [1]
    for i in range(nsym):
        gen = _gf_poly_mul(gen, [1, _GF_EXP[i]])
    res = list(msg_in) + [0] * nsym
    for i in range(len(msg_in)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return list(msg_in) + res[len(msg_in):]


def rs_correct_msg(msg_in: Sequence[int], nsym: int) -> Optional[List[int]]:
    """
    Bozulmuş olabilen `msg_in` (veri + nsym EC baytı) kod sözcüğünü düzeltir.
    Başarılıysa yalnızca düzeltilmiş veri baytlarını döndürür; düzeltilemezse None döndürür.
    """
    msg = list(msg_in)
    n = len(msg)
    if n <= nsym or n > 255:
        return None

    synd = [_gf_poly_eval(msg, _GF_EXP[i]) for i in range(nsym)]
    if max(synd) == 0:
        return msg[:-nsym]

    # Berlekamp-Massey hata konumlandırıcı polinom (düşük dereceden yükseğe: err_loc[0] = 1)
    err_loc = [1]
    old_loc = [1]
    lfsr_len = 0
    for i in range(nsym):
        delta = synd[i]
        for j in range(1, lfsr_len + 1):
            delta ^= _gf_mul(err_loc[j], synd[i - j])
        old_loc = [0] + old_loc
        if delta != 0:
            new_loc = [
                (err_loc[k] if k < len(err_loc) else 0)
                ^ _gf_mul(delta, old_loc[k] if k < len(old_loc) else 0)
                for k in range(max(len(err_loc), len(old_loc)))
            ]
            if 2 * lfsr_len <= i:
                lfsr_len = i + 1 - lfsr_len
                old_loc = [_gf_mul(c, _gf_div(1, delta)) for c in err_loc]
            err_loc = new_loc

    while len(err_loc) > 1 and err_loc[-1] == 0:
        err_loc.pop()
    errs = len(err_loc) - 1
    if errs <= 0 or errs * 2 > nsym:
        return None

    # Chien araması: err_loc(X_l^-1) == 0 olan konumları bul (msg indeksi: pos, X_l = alpha^(n - 1 - pos))
    err_pos: List[int] = []
    err_loc_high_first = list(reversed(err_loc))
    for i in range(n):
        x_inv = _GF_EXP[(255 - (n - 1 - i)) % 255]
        if _gf_poly_eval(err_loc_high_first, x_inv) == 0:
            err_pos.append(i)
    if len(err_pos) != errs:
        return None

    # Forney algoritması: Omega(x) = S(x) * Lambda(x) mod x^nsym (düşük dereceden yükseğe)
    omega_low = [0] * nsym
    for i in range(nsym):
        val = 0
        for j in range(min(i + 1, len(err_loc))):
            val ^= _gf_mul(err_loc[j], synd[i - j])
        omega_low[i] = val

    # Türev Lambda'(x) (yalnızca tek üslü terimler GF(2^m)'de kalır)
    for pos in err_pos:
        p_exp = n - 1 - pos
        x_inv = _GF_EXP[(255 - p_exp) % 255]
        # Omega(x_inv)
        num_val = 0
        x_pow = 1
        for coef in omega_low:
            num_val ^= _gf_mul(coef, x_pow)
            x_pow = _gf_mul(x_pow, x_inv)
        num_val = _gf_mul(num_val, _GF_EXP[p_exp])

        # Lambda'(x_inv)
        den_val = 0
        x_pow2 = 1
        for j in range(1, len(err_loc), 2):
            den_val ^= _gf_mul(err_loc[j], x_pow2)
            x_pow2 = _gf_mul(x_pow2, _gf_mul(x_inv, x_inv))
        if den_val == 0:
            return None
        mag = _gf_div(num_val, den_val)
        msg[pos] ^= mag

    # Düzeltme sonrası sendrom kontrolü
    if max(_gf_poly_eval(msg, _GF_EXP[i]) for i in range(nsym)) != 0:
        return None
    return msg[:-nsym]


# ==============================================================================
# ISO/IEC 18004 QR Kod Tabloları (Version 1 - 15)
# ==============================================================================
_ALIGNMENT_COORDS = {
    1: (),
    2: (6, 18),
    3: (6, 22),
    4: (6, 26),
    5: (6, 30),
    6: (6, 34),
    7: (6, 22, 38),
    8: (6, 24, 42),
    9: (6, 26, 46),
    10: (6, 28, 50),
    11: (6, 30, 54),
    12: (6, 32, 58),
    13: (6, 34, 62),
    14: (6, 26, 46, 66),
    15: (6, 26, 48, 70),
}

# EC seviye indeksi: 0=L, 1=M, 2=Q, 3=H
# Her girdi: (ec_codewords_per_block, group1_blocks, group2_blocks)
_EC_BLOCKS_TABLE = {
    1: ((7, 1, 0), (10, 1, 0), (13, 1, 0), (17, 1, 0)),
    2: ((10, 1, 0), (16, 1, 0), (22, 1, 0), (28, 1, 0)),
    3: ((15, 1, 0), (26, 1, 0), (18, 2, 0), (22, 2, 0)),
    4: ((20, 1, 0), (18, 2, 0), (26, 2, 0), (16, 4, 0)),
    5: ((26, 1, 0), (24, 2, 0), (18, 2, 2), (22, 2, 2)),
    6: ((18, 2, 0), (16, 4, 0), (24, 4, 0), (28, 4, 0)),
    7: ((20, 2, 0), (18, 4, 0), (18, 2, 4), (26, 4, 1)),
    8: ((24, 2, 0), (22, 2, 2), (22, 4, 2), (26, 4, 2)),
    9: ((30, 2, 0), (22, 3, 2), (20, 4, 4), (24, 4, 4)),
    10: ((18, 2, 2), (26, 4, 1), (24, 6, 2), (28, 6, 2)),
    11: ((20, 4, 0), (30, 1, 4), (28, 4, 4), (24, 3, 8)),
    12: ((24, 2, 2), (22, 6, 2), (26, 4, 6), (28, 7, 4)),
    13: ((26, 4, 0), (22, 8, 1), (24, 8, 4), (22, 12, 4)),
    14: ((30, 3, 1), (24, 4, 5), (20, 11, 5), (24, 11, 5)),
    15: ((22, 5, 1), (24, 5, 5), (30, 5, 7), (24, 11, 7)),
}

# Format bilgisi: data_5bit = (ec_format_bits << 3) | mask_id
# ec_format_bits: 0b01 -> L(0), 0b00 -> M(1), 0b11 -> Q(2), 0b10 -> H(3)
_FMT_BITS_TO_EC_IDX = {0b01: 0, 0b00: 1, 0b11: 2, 0b10: 3}
_EC_IDX_TO_FMT_BITS = {0: 0b01, 1: 0b00, 2: 0b11, 3: 0b10}
_ALPHANUM_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"


def _encode_format_bits(ec_idx: int, mask_id: int) -> int:
    data = (_EC_IDX_TO_FMT_BITS[ec_idx] << 3) | (mask_id & 7)
    rem = data << 10
    for b in range(14, 9, -1):
        if rem & (1 << b):
            rem ^= 0x537 << (b - 10)
    return ((data << 10) | rem) ^ 0x5412


_VALID_FORMAT_WORDS = [
    (_encode_format_bits(_FMT_BITS_TO_EC_IDX[fb], m), _FMT_BITS_TO_EC_IDX[fb], m)
    for fb in (0b01, 0b00, 0b11, 0b10)
    for m in range(8)
]


def _decode_format_word(raw15: int) -> Optional[Tuple[int, int, int]]:
    """15-bit ham format kelimesinden (ec_idx, mask_id, hamming_dist) döndürür (dist <= 3)."""
    best = None
    best_dist = 4
    for cw, ec_idx, mask_id in _VALID_FORMAT_WORDS:
        dist = bin((raw15 ^ cw) & 0x7FFF).count("1")
        if dist < best_dist:
            best_dist = dist
            best = (ec_idx, mask_id, dist)
            if dist == 0:
                break
    return best


def _mask_bit(mask_id: int, r: int, c: int) -> int:
    if mask_id == 0:
        return 1 if (r + c) % 2 == 0 else 0
    if mask_id == 1:
        return 1 if r % 2 == 0 else 0
    if mask_id == 2:
        return 1 if c % 3 == 0 else 0
    if mask_id == 3:
        return 1 if (r + c) % 3 == 0 else 0
    if mask_id == 4:
        return 1 if (r // 2 + c // 3) % 2 == 0 else 0
    if mask_id == 5:
        return 1 if ((r * c) % 2 + (r * c) % 3) == 0 else 0
    if mask_id == 6:
        return 1 if (((r * c) % 2 + (r * c) % 3) % 2) == 0 else 0
    return 1 if (((r + c) % 2 + (r * c) % 3) % 2) == 0 else 0


def _build_function_mask(version: int) -> List[List[bool]]:
    n = 4 * version + 17
    fn = [[False] * n for _ in range(n)]
    # 3 köşe finder + ayırıcı + format bilgi alanları
    for r in range(9):
        for c in range(9):
            fn[r][c] = True
    for r in range(9):
        for c in range(n - 8, n):
            fn[r][c] = True
    for r in range(n - 8, n):
        for c in range(9):
            fn[r][c] = True
    # Zamanlama (timing) çizgileri
    for i in range(n):
        fn[6][i] = True
        fn[i][6] = True
    # Hizalama (alignment) desenleri
    acoords = _ALIGNMENT_COORDS.get(version, ())
    if acoords:
        last_c = acoords[-1]
        for ar in acoords:
            for ac in acoords:
                if (ar == 6 and ac == 6) or (ar == 6 and ac == last_c) or (ar == last_c and ac == 6):
                    continue
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        fn[ar + dr][ac + dc] = True
    # Sürüm bilgisi (Version >= 7)
    if version >= 7:
        for r in range(6):
            for c in range(n - 11, n - 8):
                fn[r][c] = True
        for r in range(n - 11, n - 8):
            for c in range(6):
                fn[r][c] = True
    return fn


def _extract_codewords(grid: List[List[int]], version: int, mask_id: int) -> List[int]:
    n = 4 * version + 17
    fn = _build_function_mask(version)
    bits: List[int] = []
    going_up = True
    col = n - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if going_up else range(n)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not fn[r][c]:
                    bits.append(grid[r][c] ^ _mask_bit(mask_id, r, c))
        going_up = not going_up
        col -= 2

    out: List[int] = []
    for i in range(0, len(bits) - 7, 8):
        b = 0
        for k in range(8):
            b = (b << 1) | bits[i + k]
        out.append(b)
    return out


def _decode_data_bitstream(data_bytes: Sequence[int], version: int) -> Optional[str]:
    bits: List[int] = []
    for b in data_bytes:
        for shift in range(7, -1, -1):
            bits.append((b >> shift) & 1)

    pos = 0
    total = len(bits)

    def read_bits(cnt: int) -> Optional[int]:
        nonlocal pos
        if pos + cnt > total:
            return None
        v = 0
        for _ in range(cnt):
            v = (v << 1) | bits[pos]
            pos += 1
        return v

    tier = 0 if version <= 9 else 1
    num_cc = (10, 12)[tier]
    alnum_cc = (9, 11)[tier]
    byte_cc = (8, 16)[tier]

    chunks: List[str] = []
    raw_byte_accum = bytearray()

    def flush_bytes() -> None:
        if not raw_byte_accum:
            return
        try:
            chunks.append(raw_byte_accum.decode("utf-8"))
        except UnicodeDecodeError:
            chunks.append(raw_byte_accum.decode("latin-1", errors="replace"))
        raw_byte_accum.clear()

    while pos + 4 <= total:
        mode = read_bits(4)
        if mode is None or mode == 0x0:  # Terminator
            break
        if mode == 0x7:  # ECI atama baytı
            b0 = read_bits(8)
            if b0 is None:
                break
            if (b0 & 0x80) == 0:
                pass
            elif (b0 & 0xC0) == 0x80:
                read_bits(8)
            else:
                read_bits(16)
            continue
        if mode == 0x3:  # Structured Append başlığı
            read_bits(16)
            continue
        if mode in (0x5, 0x9):  # FNC1
            continue

        if mode == 0x1:  # Numeric
            flush_bytes()
            cnt = read_bits(num_cc)
            if cnt is None:
                return None
            while cnt >= 3:
                v = read_bits(10)
                if v is None or v >= 1000:
                    return None
                chunks.append(f"{v:03d}")
                cnt -= 3
            if cnt == 2:
                v = read_bits(7)
                if v is None or v >= 100:
                    return None
                chunks.append(f"{v:02d}")
            elif cnt == 1:
                v = read_bits(4)
                if v is None or v >= 10:
                    return None
                chunks.append(f"{v:d}")
        elif mode == 0x2:  # Alphanumeric
            flush_bytes()
            cnt = read_bits(alnum_cc)
            if cnt is None:
                return None
            while cnt >= 2:
                v = read_bits(11)
                if v is None or v >= 45 * 45:
                    return None
                chunks.append(_ALPHANUM_CHARS[v // 45] + _ALPHANUM_CHARS[v % 45])
                cnt -= 2
            if cnt == 1:
                v = read_bits(6)
                if v is None or v >= 45:
                    return None
                chunks.append(_ALPHANUM_CHARS[v])
        elif mode == 0x4:  # Byte (UTF-8 / ISO-8859-1)
            cnt = read_bits(byte_cc)
            if cnt is None:
                return None
            for _ in range(cnt):
                bv = read_bits(8)
                if bv is None:
                    return None
                raw_byte_accum.append(bv)
        else:
            break

    flush_bytes()
    res = "".join(chunks).strip("\x00")
    return res if res else None


def decode_qr_grid(grid: List[List[int]]) -> Optional[str]:
    """`N x N` ikili (1=koyu, 0=açık) QR matrisini çözer; başarısızsa None döndürür."""
    n = len(grid)
    if n < 21 or (n - 17) % 4 != 0:
        return None
    version = (n - 17) // 4
    if version not in _EC_BLOCKS_TABLE:
        return None

    for candidate_grid in (grid, [list(col) for col in zip(*grid)]):
        # Format kopyası 1 (TL etrafı: bit 14 -> bit 0)
        tl_coords = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        # Format kopyası 2 (BL + TR: bit 14 -> bit 0)
        sp_coords = [
            (n - 1, 8), (n - 2, 8), (n - 3, 8), (n - 4, 8), (n - 5, 8), (n - 6, 8), (n - 7, 8),
            (8, n - 8), (8, n - 7), (8, n - 6), (8, n - 5), (8, n - 4), (8, n - 3), (8, n - 2), (8, n - 1),
        ]
        raw1 = 0
        for r, c in tl_coords:
            raw1 = (raw1 << 1) | candidate_grid[r][c]
        raw2 = 0
        for r, c in sp_coords:
            raw2 = (raw2 << 1) | candidate_grid[r][c]

        fmt_candidates = []
        d1 = _decode_format_word(raw1)
        d2 = _decode_format_word(raw2)
        if d1 is not None:
            fmt_candidates.append(d1)
        if d2 is not None and (d1 is None or d2[:2] != d1[:2]):
            fmt_candidates.append(d2)
        fmt_candidates.sort(key=lambda t: t[2])

        for ec_idx, mask_id, _dist in fmt_candidates:
            codewords = _extract_codewords(candidate_grid, version, mask_id)
            ec_per_blk, g1, g2 = _EC_BLOCKS_TABLE[version][ec_idx]
            total_blks = g1 + g2
            total_cw = len(codewords)
            total_data_cw = total_cw - ec_per_blk * total_blks
            if total_data_cw <= 0:
                continue
            g1_len = total_data_cw // total_blks
            g2_len = g1_len + 1
            block_data_lens = [g1_len] * g1 + [g2_len] * g2

            data_blocks: List[List[int]] = [[] for _ in range(total_blks)]
            idx = 0
            max_dlen = g2_len if g2 > 0 else g1_len
            for col_i in range(max_dlen):
                for b_i in range(total_blks):
                    if col_i < block_data_lens[b_i] and idx < total_cw:
                        data_blocks[b_i].append(codewords[idx])
                        idx += 1

            ec_blocks: List[List[int]] = [[] for _ in range(total_blks)]
            for _col_i in range(ec_per_blk):
                for b_i in range(total_blks):
                    if idx < total_cw:
                        ec_blocks[b_i].append(codewords[idx])
                        idx += 1

            corrected_all: List[int] = []
            ok = True
            for b_i in range(total_blks):
                corr = rs_correct_msg(data_blocks[b_i] + ec_blocks[b_i], ec_per_blk)
                if corr is None:
                    ok = False
                    break
                corrected_all.extend(corr)
            if not ok:
                continue

            decoded = _decode_data_bitstream(corrected_all, version)
            if decoded:
                return decoded
    return None


# ==============================================================================
# Görüntüden Finder Pattern (1:1:3:1:1) Tespiti, Homografi ve Izgara Örnekleme
# ==============================================================================
def _qimage_to_gray_matrix(qimg: QImage, max_side: int = 440) -> Tuple[List[List[int]], int, int]:
    img = qimg
    if max(img.width(), img.height()) > max_side:
        img = img.scaled(max_side, max_side, 1, 1)  # Qt.KeepAspectRatio=1, Qt.SmoothTransformation=1
    gray = img.convertToFormat(QImage.Format_Grayscale8)
    w, h = gray.width(), gray.height()
    bpl = gray.bytesPerLine()
    ptr = gray.bits()
    ptr.setsize(bpl * h)
    raw = bytes(ptr)
    rows = [list(raw[y * bpl:y * bpl + w]) for y in range(h)]
    return rows, w, h


def _binarize_adaptive(rows: List[List[int]], w: int, h: int) -> List[List[int]]:
    """İntegral görüntü ile yerel ortalamaya göre adaptif ikilileştirme (1=koyu, 0=açık)."""
    integ = [[0] * (w + 1) for _ in range(h + 1)]
    for y in range(h):
        r_sum = 0
        src_r = rows[y]
        prev_i = integ[y]
        cur_i = integ[y + 1]
        for x in range(w):
            r_sum += src_r[x]
            cur_i[x + 1] = prev_i[x + 1] + r_sum

    half = max(7, min(w, h) // 14)
    out = [[0] * w for _ in range(h)]
    for y in range(h):
        y0 = max(0, y - half)
        y1 = min(h, y + half + 1)
        src_r = rows[y]
        dst_r = out[y]
        iy0 = integ[y0]
        iy1 = integ[y1]
        h_span = y1 - y0
        for x in range(w):
            x0 = max(0, x - half)
            x1 = min(w, x + half + 1)
            area = h_span * (x1 - x0)
            s = iy1[x1] - iy0[x1] - iy1[x0] + iy0[x0]
            # Koyu piksel: yerel ortalamanın %93'ünün altı
            dst_r[x] = 1 if (src_r[x] * area * 100 < s * 93) else 0
    return out


def _binarize_otsu(rows: List[List[int]], w: int, h: int) -> List[List[int]]:
    hist = [0] * 256
    for r in rows:
        for v in r:
            hist[v] += 1
    total = w * h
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
        var_between = w_b * w_f * (m_b - m_f) ** 2
        if var_between > max_var:
            max_var = var_between
            thresh = t
    return [[1 if v <= thresh else 0 for v in r] for r in rows]


def _check_ratio_11311(counts: Sequence[int]) -> bool:
    total = sum(counts)
    if total < 7:
        return False
    u = total / 7.0
    tol = u * 0.72
    return (
        abs(counts[0] - u) <= tol
        and abs(counts[1] - u) <= tol
        and abs(counts[2] - 3.0 * u) <= 3.0 * tol
        and abs(counts[3] - u) <= tol
        and abs(counts[4] - u) <= tol
    )


def _vertical_cross_check(bw: List[List[int]], w: int, h: int, start_y: int, center_x: int, max_cnt: int) -> Optional[Tuple[float, float]]:
    if not (0 <= center_x < w and 0 <= start_y < h) or bw[start_y][center_x] == 0:
        return None
    counts = [0, 0, 0, 0, 0]
    y = start_y
    while y >= 0 and bw[y][center_x] == 1:
        counts[2] += 1
        y -= 1
    if y < 0:
        return None
    while y >= 0 and bw[y][center_x] == 0 and counts[1] <= max_cnt:
        counts[1] += 1
        y -= 1
    if y < 0 or counts[1] > max_cnt:
        return None
    while y >= 0 and bw[y][center_x] == 1 and counts[0] <= max_cnt:
        counts[0] += 1
        y -= 1
    if counts[0] > max_cnt:
        return None

    y = start_y + 1
    while y < h and bw[y][center_x] == 1:
        counts[2] += 1
        y += 1
    if y >= h:
        return None
    while y < h and bw[y][center_x] == 0 and counts[3] <= max_cnt:
        counts[3] += 1
        y += 1
    if y >= h or counts[3] > max_cnt:
        return None
    while y < h and bw[y][center_x] == 1 and counts[4] <= max_cnt:
        counts[4] += 1
        y += 1
    if counts[4] > max_cnt:
        return None

    total = sum(counts)
    if not _check_ratio_11311(counts):
        return None
    cy = y - counts[4] - counts[3] - counts[2] / 2.0
    return (cy, total / 7.0)


def _horizontal_recenter(bw: List[List[int]], w: int, h: int, center_y: int, start_x: int, max_cnt: int) -> Optional[float]:
    if not (0 <= start_x < w and 0 <= center_y < h) or bw[center_y][start_x] == 0:
        return None
    row = bw[center_y]
    counts = [0, 0, 0, 0, 0]
    x = start_x
    while x >= 0 and row[x] == 1:
        counts[2] += 1
        x -= 1
    if x < 0:
        return None
    while x >= 0 and row[x] == 0 and counts[1] <= max_cnt:
        counts[1] += 1
        x -= 1
    if x < 0 or counts[1] > max_cnt:
        return None
    while x >= 0 and row[x] == 1 and counts[0] <= max_cnt:
        counts[0] += 1
        x -= 1
    if counts[0] > max_cnt:
        return None

    x = start_x + 1
    while x < w and row[x] == 1:
        counts[2] += 1
        x += 1
    if x >= w:
        return None
    while x < w and row[x] == 0 and counts[3] <= max_cnt:
        counts[3] += 1
        x += 1
    if x >= w or counts[3] > max_cnt:
        return None
    while x < w and row[x] == 1 and counts[4] <= max_cnt:
        counts[4] += 1
        x += 1
    if counts[4] > max_cnt or not _check_ratio_11311(counts):
        return None
    return x - counts[4] - counts[3] - counts[2] / 2.0


def _find_finder_patterns(bw: List[List[int]], w: int, h: int) -> List[Tuple[float, float, float, int]]:
    """[(cx, cy, module_size, count)] küme merkezlerini döndürür."""
    clusters: List[List[float]] = []  # [cx, cy, mod, hits]

    def register(cx: float, cy: float, mod: float) -> None:
        for cl in clusters:
            if math.hypot(cl[0] - cx, cl[1] - cy) <= max(6.0, max(cl[2], mod) * 2.5):
                n_hits = cl[3] + 1
                cl[0] = (cl[0] * cl[3] + cx) / n_hits
                cl[1] = (cl[1] * cl[3] + cy) / n_hits
                cl[2] = (cl[2] * cl[3] + mod) / n_hits
                cl[3] = n_hits
                return
        clusters.append([cx, cy, mod, 1])

    step_y = 2 if h > 260 else 1
    for y in range(0, h, step_y):
        row = bw[y]
        counts = [0, 0, 0, 0, 0]
        state = 0
        for x in range(w):
            px = row[x]
            if px == 1:
                if state in (1, 3):
                    state += 1
                counts[state] += 1
            else:
                if state in (0, 2):
                    state += 1
                    counts[state] += 1
                elif state == 4:
                    if _check_ratio_11311(counts):
                        est_cx = x - counts[4] - counts[3] - counts[2] / 2.0
                        vres = _vertical_cross_check(bw, w, h, y, int(round(est_cx)), counts[2] * 2 + 4)
                        if vres is not None:
                            cy, vmod = vres
                            hcx = _horizontal_recenter(bw, w, h, int(round(cy)), int(round(est_cx)), counts[2] * 2 + 4)
                            if hcx is not None:
                                hmod = sum(counts) / 7.0
                                if 0.55 <= (vmod / max(0.2, hmod)) <= 1.80:
                                    register(hcx, cy, (hmod + vmod) * 0.5)
                    counts = [counts[2], counts[3], counts[4], 1, 0]
                    state = 3
                else:
                    counts[state] += 1
        if state == 4 and _check_ratio_11311(counts):
            est_cx = w - counts[4] - counts[3] - counts[2] / 2.0
            vres = _vertical_cross_check(bw, w, h, y, int(round(est_cx)), counts[2] * 2 + 4)
            if vres is not None:
                cy, vmod = vres
                hcx = _horizontal_recenter(bw, w, h, int(round(cy)), int(round(est_cx)), counts[2] * 2 + 4)
                if hcx is not None:
                    register(hcx, cy, (sum(counts) / 7.0 + vmod) * 0.5)

    clusters.sort(key=lambda c: c[3], reverse=True)
    return [(c[0], c[1], c[2], int(c[3])) for c in clusters[:10]]


def _order_three_finders(
    triple: Tuple[Tuple[float, float, float, int], Tuple[float, float, float, int], Tuple[float, float, float, int]]
) -> Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]]:
    """3 finder noktasını (TL, TR, BL) olarak sıralar; dik üçgen değilse None döndürür."""
    pts = [(p[0], p[1], p[2]) for p in triple]
    d01 = math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])
    d12 = math.hypot(pts[1][0] - pts[2][0], pts[1][1] - pts[2][1])
    d02 = math.hypot(pts[0][0] - pts[2][0], pts[0][1] - pts[2][1])
    if min(d01, d12, d02) < 12.0:
        return None
    if d01 >= d12 and d01 >= d02:
        tl = pts[2]
        pa, pb = pts[0], pts[1]
    elif d12 >= d01 and d12 >= d02:
        tl = pts[0]
        pa, pb = pts[1], pts[2]
    else:
        tl = pts[1]
        pa, pb = pts[0], pts[2]

    vx1, vy1 = pa[0] - tl[0], pa[1] - tl[1]
    vx2, vy2 = pb[0] - tl[0], pb[1] - tl[1]
    len1 = math.hypot(vx1, vy1)
    len2 = math.hypot(vx2, vy2)
    if len1 < 10.0 or len2 < 10.0 or not (0.72 <= len1 / len2 <= 1.38):
        return None
    cos_ang = (vx1 * vx2 + vy1 * vy2) / (len1 * len2)
    if abs(cos_ang) > 0.32:
        return None

    # Ekran koordinatında (y aşağı doğru): (TR - TL) x (BL - TL) > 0 ise pa=TR, pb=BL
    cross = vx1 * vy2 - vy1 * vx2
    if cross > 0:
        tr, bl = pa, pb
    else:
        tr, bl = pb, pa
    return (tl, tr, bl)


def _find_alignment_near(
    bw: List[List[int]], w: int, h: int, est_x: float, est_y: float, mod: float
) -> Optional[Tuple[float, float]]:
    """Sağ alt hizalama deseninin (1:1:1 L:D:L) merkezini tahmin etrafında arar."""
    rad = max(6, int(round(mod * 4.0)))
    x0 = max(2, int(round(est_x)) - rad)
    x1 = min(w - 2, int(round(est_x)) + rad)
    y0 = max(2, int(round(est_y)) - rad)
    y1 = min(h - 2, int(round(est_y)) + rad)
    max_u = max(3, int(round(mod * 2.2)))

    best = None
    best_dist = 1e9
    for y in range(y0, y1 + 1):
        row = bw[y]
        for x in range(x0, x1 + 1):
            if row[x] != 1:
                continue
            # Yatay 1:1:1 (açık - koyu - açık)
            lx = x
            while lx >= 0 and row[lx] == 1:
                lx -= 1
            rx = x
            while rx < w and row[rx] == 1:
                rx += 1
            dw = rx - lx - 1
            if dw < 1 or dw > max_u:
                continue
            ll = lx
            while ll >= 0 and row[ll] == 0 and (lx - ll) <= max_u:
                ll -= 1
            rr = rx
            while rr < w and row[rr] == 0 and (rr - rx) <= max_u:
                rr += 1
            lw1, lw2 = lx - ll, rr - rx
            if lw1 < 1 or lw2 < 1 or abs(lw1 - dw) > mod * 1.1 or abs(lw2 - dw) > mod * 1.1:
                continue

            # Dikey doğrulama
            cx_i = int(round((lx + 1 + rx - 1) * 0.5))
            ty = y
            while ty >= 0 and bw[ty][cx_i] == 1:
                ty -= 1
            by = y
            while by < h and bw[by][cx_i] == 1:
                by += 1
            dh = by - ty - 1
            if dh < 1 or dh > max_u or abs(dh - dw) > mod * 1.0:
                continue
            fx = (lx + rx) * 0.5
            fy = (ty + by) * 0.5
            d = math.hypot(fx - est_x, fy - est_y)
            if d < best_dist:
                best_dist = d
                best = (fx, fy)
    return best


def _solve_homography_4pt(
    src: Sequence[Tuple[float, float]], dst: Sequence[Tuple[float, float]]
) -> Optional[List[float]]:
    """4 nokta çiftinden (u, v) -> (x, y) 3x3 perspektif homografi matrisini (8 serbestlik) Gauss elemesiyle çözer."""
    mat: List[List[float]] = []
    for (u, v), (x, y) in zip(src, dst):
        mat.append([u, v, 1.0, 0.0, 0.0, 0.0, -u * x, -v * x, x])
        mat.append([0.0, 0.0, 0.0, u, v, 1.0, -u * y, -v * y, y])

    n = 8
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(mat[r][col]))
        if abs(mat[piv][col]) < 1e-11:
            return None
        mat[col], mat[piv] = mat[piv], mat[col]
        div = mat[col][col]
        for j in range(col, n + 1):
            mat[col][j] /= div
        for r in range(n):
            if r != col and abs(mat[r][col]) > 1e-12:
                f = mat[r][col]
                for j in range(col, n + 1):
                    mat[r][j] -= f * mat[col][j]
    return [mat[i][n] for i in range(n)] + [1.0]


def _sample_grid_homography(bw: List[List[int]], w: int, h: int, n_dim: int, hom: Sequence[float]) -> List[List[int]]:
    h0, h1, h2, h3, h4, h5, h6, h7, h8 = hom
    grid = [[0] * n_dim for _ in range(n_dim)]
    offsets = ((-0.18, -0.18), (0.0, 0.0), (0.18, 0.18), (-0.18, 0.18), (0.18, -0.18))
    for r in range(n_dim):
        v_base = r + 0.5
        row_out = grid[r]
        for c in range(n_dim):
            u_base = c + 0.5
            votes = 0
            for du, dv in offsets:
                u, v = u_base + du, v_base + dv
                denom = h6 * u + h7 * v + h8
                if abs(denom) < 1e-9:
                    continue
                px = int(round((h0 * u + h1 * v + h2) / denom))
                py = int(round((h3 * u + h4 * v + h5) / denom))
                if 0 <= px < w and 0 <= py < h and bw[py][px]:
                    votes += 1
            row_out[c] = 1 if votes >= 3 else 0
    return grid


def decode_qr_from_qimage(qimg: QImage) -> Optional[str]:
    """Verilen QImage içindeki QR kodu çözer; bulunamazsa None döndürür."""
    if qimg is None or qimg.isNull() or qimg.width() < 21 or qimg.height() < 21:
        return None
    rows, w, h = _qimage_to_gray_matrix(qimg, max_side=440)

    for bin_fn in (_binarize_adaptive, _binarize_otsu):
        bw = bin_fn(rows, w, h)
        finders = _find_finder_patterns(bw, w, h)
        if len(finders) < 3:
            continue
        nf = min(len(finders), 6)
        for i in range(nf):
            for j in range(i + 1, nf):
                for k in range(j + 1, nf):
                    ordered = _order_three_finders((finders[i], finders[j], finders[k]))
                    if ordered is None:
                        continue
                    tl, tr, bl = ordered
                    avg_mod = (tl[2] + tr[2] + bl[2]) / 3.0
                    dist_top = math.hypot(tr[0] - tl[0], tr[1] - tl[1])
                    dist_left = math.hypot(bl[0] - tl[0], bl[1] - tl[1])
                    est_dim = int(round(((dist_top + dist_left) * 0.5) / max(0.5, avg_mod))) + 7
                    est_ver = max(1, min(15, int(round((est_dim - 17) / 4.0))))

                    for ver in dict.fromkeys((est_ver, max(1, est_ver - 1), min(15, est_ver + 1))):
                        n_dim = 4 * ver + 17
                        # Affine 4. köşe (n_dim - 3.5, n_dim - 3.5) tahmini
                        br_finder_x = tr[0] + bl[0] - tl[0]
                        br_finder_y = tr[1] + bl[1] - tl[1]

                        hom_list: List[Optional[List[float]]] = []
                        if ver >= 2:
                            ratio = (n_dim - 10.0) / (n_dim - 7.0)
                            est_ax = tl[0] + (br_finder_x - tl[0]) * ratio
                            est_ay = tl[1] + (br_finder_y - tl[1]) * ratio
                            align_pt = _find_alignment_near(bw, w, h, est_ax, est_ay, avg_mod)
                            if align_pt is not None:
                                hom_list.append(
                                    _solve_homography_4pt(
                                        [(3.5, 3.5), (n_dim - 3.5, 3.5), (3.5, n_dim - 3.5), (n_dim - 6.5, n_dim - 6.5)],
                                        [(tl[0], tl[1]), (tr[0], tr[1]), (bl[0], bl[1]), align_pt],
                                    )
                                )
                        hom_list.append(
                            _solve_homography_4pt(
                                [(3.5, 3.5), (n_dim - 3.5, 3.5), (3.5, n_dim - 3.5), (n_dim - 3.5, n_dim - 3.5)],
                                [(tl[0], tl[1]), (tr[0], tr[1]), (bl[0], bl[1]), (br_finder_x, br_finder_y)],
                            )
                        )
                        for hom in hom_list:
                            if hom is None:
                                continue
                            grid = _sample_grid_homography(bw, w, h, n_dim, hom)
                            decoded = decode_qr_grid(grid)
                            if decoded:
                                return decoded
    return None


# ==============================================================================
# Standart Uyumlu QR Kod Üretici (Testler ve Gömülü Doğrulama İçin, Version 1-15 Byte Modu)
# ==============================================================================
def encode_qr_matrix(text: str, ec_idx: int = 1) -> List[List[int]]:
    """UTF-8 metni standart ISO/IEC 18004 QR matrisine (1=koyu, 0=açık) kodlar."""
    payload = text.encode("utf-8")
    chosen_ver = None
    total_cw = 0
    total_data_cw = 0
    for ver in range(1, 16):
        fn = _build_function_mask(ver)
        n_dim = 4 * ver + 17
        free_bits = sum(1 for r in range(n_dim) for c in range(n_dim) if not fn[r][c])
        cw_cap = free_bits // 8
        ec_per_blk, g1, g2 = _EC_BLOCKS_TABLE[ver][ec_idx]
        d_cap = cw_cap - ec_per_blk * (g1 + g2)
        hdr_bytes = 2 if ver <= 9 else 3
        if len(payload) + hdr_bytes <= d_cap:
            chosen_ver = ver
            total_cw = cw_cap
            total_data_cw = d_cap
            break
    if chosen_ver is None:
        raise ValueError("Metin QR Sürüm 1-15 kapasitesini aşıyor")

    ver = chosen_ver
    n_dim = 4 * ver + 17
    bits: List[int] = [0, 1, 0, 0]  # Byte mode (0100)
    cc_bits = 8 if ver <= 9 else 16
    for s in range(cc_bits - 1, -1, -1):
        bits.append((len(payload) >> s) & 1)
    for b in payload:
        for s in range(7, -1, -1):
            bits.append((b >> s) & 1)
    max_data_bits = total_data_cw * 8
    term = min(4, max_data_bits - len(bits))
    bits.extend([0] * term)
    while len(bits) % 8 != 0:
        bits.append(0)
    data_cw: List[int] = []
    for i in range(0, len(bits), 8):
        val = 0
        for k in range(8):
            val = (val << 1) | bits[i + k]
        data_cw.append(val)
    pads = (0xEC, 0x11)
    pi = 0
    while len(data_cw) < total_data_cw:
        data_cw.append(pads[pi % 2])
        pi += 1

    ec_per_blk, g1, g2 = _EC_BLOCKS_TABLE[ver][ec_idx]
    total_blks = g1 + g2
    g1_len = total_data_cw // total_blks
    lens = [g1_len] * g1 + [g1_len + 1] * g2
    d_blocks: List[List[int]] = []
    e_blocks: List[List[int]] = []
    off = 0
    for ln in lens:
        chunk = data_cw[off:off + ln]
        off += ln
        full = rs_encode_msg(chunk, ec_per_blk)
        d_blocks.append(chunk)
        e_blocks.append(full[ln:])

    interleaved: List[int] = []
    for c_i in range(max(lens)):
        for b_i in range(total_blks):
            if c_i < len(d_blocks[b_i]):
                interleaved.append(d_blocks[b_i][c_i])
    for c_i in range(ec_per_blk):
        for b_i in range(total_blks):
            interleaved.append(e_blocks[b_i][c_i])

    all_bits: List[int] = []
    for b in interleaved[:total_cw]:
        for s in range(7, -1, -1):
            all_bits.append((b >> s) & 1)

    grid = [[0] * n_dim for _ in range(n_dim)]
    fn = _build_function_mask(ver)

    def draw_finder(r0: int, c0: int) -> None:
        for dr in range(7):
            for dc in range(7):
                on_border = dr in (0, 6) or dc in (0, 6)
                in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                grid[r0 + dr][c0 + dc] = 1 if (on_border or in_core) else 0

    draw_finder(0, 0)
    draw_finder(0, n_dim - 7)
    draw_finder(n_dim - 7, 0)

    for i in range(8, n_dim - 8):
        grid[6][i] = 1 if i % 2 == 0 else 0
        grid[i][6] = 1 if i % 2 == 0 else 0

    acoords = _ALIGNMENT_COORDS.get(ver, ())
    if acoords:
        last_c = acoords[-1]
        for ar in acoords:
            for ac in acoords:
                if (ar == 6 and ac == 6) or (ar == 6 and ac == last_c) or (ar == last_c and ac == 6):
                    continue
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        grid[ar + dr][ac + dc] = 1 if (max(abs(dr), abs(dc)) in (0, 2)) else 0

    # Daima koyu modül
    grid[4 * ver + 9][8] = 1

    mask_id = 0
    fmt_word = _encode_format_bits(ec_idx, mask_id)
    tl_coords = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    sp_coords = [
        (n_dim - 1, 8), (n_dim - 2, 8), (n_dim - 3, 8), (n_dim - 4, 8),
        (n_dim - 5, 8), (n_dim - 6, 8), (n_dim - 7, 8),
        (8, n_dim - 8), (8, n_dim - 7), (8, n_dim - 6), (8, n_dim - 5),
        (8, n_dim - 4), (8, n_dim - 3), (8, n_dim - 2), (8, n_dim - 1),
    ]
    for idx_b in range(15):
        bit = (fmt_word >> (14 - idx_b)) & 1
        r1, c1 = tl_coords[idx_b]
        r2, c2 = sp_coords[idx_b]
        grid[r1][c1] = bit
        grid[r2][c2] = bit

    if ver >= 7:
        rem = ver << 12
        for b in range(17, 11, -1):
            if rem & (1 << b):
                rem ^= 0x1F25 << (b - 12)
        ver_word = (ver << 12) | rem
        for i in range(18):
            vb = (ver_word >> i) & 1
            r_v, c_v = i // 3, n_dim - 11 + (i % 3)
            grid[r_v][c_v] = vb
            grid[c_v][r_v] = vb

    going_up = True
    col = n_dim - 1
    bi = 0
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n_dim - 1, -1, -1) if going_up else range(n_dim)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not fn[r][c]:
                    dbit = all_bits[bi] if bi < len(all_bits) else 0
                    bi += 1
                    grid[r][c] = dbit ^ _mask_bit(mask_id, r, c)
        going_up = not going_up
        col -= 2
    return grid


def render_qr_qimage(text: str, module_px: int = 8, quiet_zone: int = 4) -> QImage:
    """Standart QR matrisini sessiz bölge (quiet zone) ile birlikte QImage olarak üretir."""
    mat = encode_qr_matrix(text)
    n = len(mat)
    total_px = (n + 2 * quiet_zone) * module_px
    img = QImage(total_px, total_px, QImage.Format_RGB32)
    img.fill(QColor("#FFFFFF"))
    black = QColor("#000000").rgb()
    for r in range(n):
        for c in range(n):
            if mat[r][c]:
                y0 = (r + quiet_zone) * module_px
                x0 = (c + quiet_zone) * module_px
                for dy in range(module_px):
                    for dx in range(module_px):
                        img.setPixel(x0 + dx, y0 + dy, black)
    return img


# ==============================================================================
# URL Normalleştirme, PDF Link / QR / Metin Çözümleme ve Temiz Tarayıcı Başlatma
# ==============================================================================
def normalize_web_url(raw_text: str) -> str:
    """Metin geçerli bir web adresi ise `https://` / `http://` ile başlayan temiz URL döndürür; değilse ''."""
    s = (raw_text or "").strip()
    if not s:
        return ""
    m = _URL_RE.search(s)
    cand = m.group(0) if m else s
    cand = cand.rstrip(".,;:)!?]>\"'")
    low = cand.lower()
    if low.startswith(("http://", "https://")):
        return cand
    if low.startswith("www.") and "." in cand[4:]:
        return "https://" + cand
    return ""


def build_clean_browser_env(base_env: Optional[dict] = None) -> dict:
    """
    Pardus ETAP 23 GNOME üzerinde sistem tarayıcısını (Firefox/Chromium) başlatırken
    gömülü `vendor_qt` / `LD_LIBRARY_PATH` ve `QT_*` değişkenlerinin çakışma yaratmasını önler.
    """
    env = dict(os.environ if base_env is None else base_env)

    for qt_var in (
        "QT_PLUGIN_PATH",
        "QT_QPA_PLATFORM_PLUGIN_PATH",
        "QT_QPA_PLATFORM",
        "QT_SCALE_FACTOR_ROUNDING_POLICY",
        "QT_AUTO_SCREEN_SCALE_FACTOR",
        "QT_ENABLE_HIGHDPI_SCALING",
        "_TAHTAPDF_LD_SET",
    ):
        env.pop(qt_var, None)

    for path_var, blocked_tokens in (
        ("LD_LIBRARY_PATH", ("vendor_qt", "vendor_pyqt5_linux", "/opt/tahtapdf")),
        ("PYTHONPATH", ("vendor_qt", "vendor_pyqt5_linux", "/opt/tahtapdf")),
    ):
        val = env.get(path_var, "")
        if val:
            sep = ":" if (":" in val and ";" not in val) else os.pathsep
            kept = [
                seg for seg in val.split(sep)
                if seg and not any(tok in seg for tok in blocked_tokens)
            ]
            if kept:
                env[path_var] = sep.join(kept)
            else:
                env.pop(path_var, None)
    return env


def open_external_url(url: str) -> bool:
    """Yalnızca güvenli `http://` ve `https://` adreslerini temiz ortam değişkenleriyle tarayıcıda açar."""
    clean_url = normalize_web_url(url)
    if not clean_url:
        return False
    clean_env = build_clean_browser_env()
    if BROWSER_OPEN_HOOK is not None:
        return bool(BROWSER_OPEN_HOOK(clean_url, clean_env))

    if sys.platform.startswith("linux"):
        for cmd in ("xdg-open", "gio", "x-www-browser"):
            exe = shutil.which(cmd)
            if not exe:
                continue
            args = [exe, "open", clean_url] if cmd == "gio" else [exe, clean_url]
            try:
                subprocess.Popen(
                    args,
                    env=clean_env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return True
            except Exception:
                continue
    return bool(QDesktopServices.openUrl(QUrl(clean_url)))


def _render_crop_qimage(page, clip_rect: fitz.Rect, dpi: float = 260.0) -> Optional[QImage]:
    if clip_rect.is_empty or clip_rect.width < 4 or clip_rect.height < 4:
        return None
    scale = dpi / 72.0
    max_side_pt = max(clip_rect.width, clip_rect.height)
    if max_side_pt * scale > 640.0:
        scale = 640.0 / max_side_pt
    try:
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, clip=clip_rect, colorspace=fitz.csGRAY, alpha=False)
        qimg = FitzCompat.pixmap_to_qimage(pix)
        del pix
        return qimg
    except Exception:
        return None


def resolve_target_at_point(page, pdf_pt: QPointF) -> Optional[dict]:
    """
    Sayfa üzerindeki `pdf_pt` noktasında:
      1) Gömülü PDF linki (`uri` veya `goto`),
      2) Resim olarak basılmış karekod (`qr` / `qr_text`),
      3) Tıklanan satırdaki açık web adresi (`text_url`)
    arar. Bulunursa sözlük, bulunamazsa `None` döndürür.
    """
    px, py = float(pdf_pt.x()), float(pdf_pt.y())
    pbounds = page.rect
    if not (pbounds.x0 - 2 <= px <= pbounds.x1 + 2 and pbounds.y0 - 2 <= py <= pbounds.y1 + 2):
        return None

    # 1. Öncelik: Gömülü PDF Bağlantıları (±4 pt tolerans)
    try:
        for lnk in page.get_links() or []:
            lr = lnk.get("from")
            if lr is None:
                continue
            r = fitz.Rect(lr)
            if (r.x0 - 4.0) <= px <= (r.x1 + 4.0) and (r.y0 - 4.0) <= py <= (r.y1 + 4.0):
                uri = str(lnk.get("uri") or "").strip()
                if uri:
                    norm = normalize_web_url(uri) or (uri if uri.lower().startswith("mailto:") else "")
                    if norm:
                        return {"kind": "uri", "url": norm, "raw_text": norm, "page": -1}
                dst_pg = lnk.get("page", -1)
                if isinstance(dst_pg, int) and dst_pg >= 0:
                    return {"kind": "goto", "url": "", "raw_text": "", "page": dst_pg}
    except Exception:
        pass

    # 2. Öncelik: Resim Karekod (120x120 pt -> 200x200 pt -> 300x300 pt kırpım, dpi=260)
    for box_pt in (120.0, 200.0, 300.0):
        half = box_pt * 0.5
        clip = fitz.Rect(px - half, py - half, px + half, py + half) & pbounds
        qimg = _render_crop_qimage(page, clip, dpi=260.0)
        if qimg is not None:
            decoded = decode_qr_from_qimage(qimg)
            del qimg
            if decoded:
                web_url = normalize_web_url(decoded)
                if web_url:
                    return {"kind": "qr", "url": web_url, "raw_text": decoded, "page": -1}
                return {"kind": "qr_text", "url": "", "raw_text": decoded, "page": -1}

    # 3. Öncelik: Tıklanan satırdaki dijital metin içi web adresi
    try:
        line_clip = fitz.Rect(pbounds.x0, py - 10.0, pbounds.x1, py + 10.0) & pbounds
        words = page.get_text("words", clip=line_clip) or []
        if words:
            words_sorted = sorted(words, key=lambda w: (round(w[1] / 6.0), w[0]))
            for wx0, wy0, wx1, wy1, wtxt, *_rest in words_sorted:
                if (wx0 - 12.0) <= px <= (wx1 + 12.0) and (wy0 - 8.0) <= py <= (wy1 + 8.0):
                    u = normalize_web_url(wtxt)
                    if u:
                        return {"kind": "text_url", "url": u, "raw_text": wtxt, "page": -1}
            joined = " ".join(str(w[4]) for w in words_sorted)
            u2 = normalize_web_url(joined)
            if u2:
                return {"kind": "text_url", "url": u2, "raw_text": u2, "page": -1}
    except Exception:
        pass

    return None


def resolve_target_in_rect(page, pdf_rect: QRectF) -> Optional[dict]:
    """Odakla çerçevesi (`pdf_rect`) içindeki gömülü linki, karekodu veya web adresini algılar."""
    if pdf_rect is None or pdf_rect.isEmpty():
        return None
    pbounds = page.rect
    clip = fitz.Rect(
        float(pdf_rect.left()),
        float(pdf_rect.top()),
        float(pdf_rect.right()),
        float(pdf_rect.bottom()),
    ) & pbounds
    if clip.is_empty or clip.width < 6 or clip.height < 6:
        return None

    # 1) Seçim içindeki gömülü PDF linki
    try:
        for lnk in page.get_links() or []:
            lr = lnk.get("from")
            if lr is not None and not (fitz.Rect(lr) & clip).is_empty:
                uri = normalize_web_url(str(lnk.get("uri") or ""))
                if uri:
                    return {"kind": "uri", "url": uri, "raw_text": uri, "page": -1}
                dst_pg = lnk.get("page", -1)
                if isinstance(dst_pg, int) and dst_pg >= 0:
                    return {"kind": "goto", "url": "", "raw_text": "", "page": dst_pg}
    except Exception:
        pass

    # 2) Seçim içindeki karekod
    qimg = _render_crop_qimage(page, clip, dpi=260.0)
    if qimg is not None:
        decoded = decode_qr_from_qimage(qimg)
        del qimg
        if decoded:
            web_url = normalize_web_url(decoded)
            if web_url:
                return {"kind": "qr", "url": web_url, "raw_text": decoded, "page": -1}
            return {"kind": "qr_text", "url": "", "raw_text": decoded, "page": -1}

    # 3) Seçim içindeki açık metin web adresi
    try:
        txt = page.get_text("text", clip=clip) or ""
        u = normalize_web_url(txt)
        if u:
            return {"kind": "text_url", "url": u, "raw_text": u, "page": -1}
    except Exception:
        pass
    return None
