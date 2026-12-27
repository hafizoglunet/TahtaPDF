# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF v1.3.4 - GIL-Serbest Hafif Alt Süreç PDF Render İşçisi.

Yalnızca PyMuPDF (`fitz`) yükler (PyQt5 YOK). Ana GUI sürecinin Python GIL'ini
hiç tutmadan `stdin`/`stdout` ikili protokolüyle ham RGB sayfa görüntüsü üretir.
"""
from __future__ import annotations

import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
_VENDOR = os.path.join(ROOT, "vendor")
if sys.platform.startswith("linux") and os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

import fitz  # noqa: E402


def _read_exact(stream, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return b""
        buf.extend(chunk)
    return bytes(buf)


def _send_packet(stream, header: dict, payload: bytes = b"") -> None:
    hdr_bytes = json.dumps(header, separators=(",", ":")).encode("utf-8")
    stream.write(struct.pack(">I", len(hdr_bytes)))
    stream.write(hdr_bytes)
    if payload:
        stream.write(payload)
    stream.flush()


def main() -> int:
    if (
        sys.stdin is None
        or sys.stdout is None
        or getattr(sys.stdin, "buffer", None) is None
        or getattr(sys.stdout, "buffer", None) is None
    ):
        return 1
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    doc = None
    doc_path = None

    def close_doc() -> None:
        nonlocal doc, doc_path
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass
        doc = None
        doc_path = None

    try:
        while True:
            len_raw = _read_exact(stdin, 4)
            if not len_raw:
                break
            req_len = struct.unpack(">I", len_raw)[0]
            if req_len <= 0 or req_len > 1048576:
                break
            body = _read_exact(stdin, req_len)
            if not body:
                break
            try:
                req = json.loads(body.decode("utf-8"))
            except Exception:
                _send_packet(stdout, {"ok": False, "error": "bad_json"})
                continue

            cmd = req.get("cmd")
            if cmd == "quit":
                close_doc()
                _send_packet(stdout, {"ok": True, "cmd": "quit"})
                break

            if cmd == "close":
                close_doc()
                _send_packet(stdout, {"ok": True, "cmd": "close"})
                continue

            if cmd == "open":
                path = req.get("path") or ""
                try:
                    if doc is None or doc_path != path:
                        close_doc()
                        if path and os.path.isfile(path):
                            doc = fitz.open(path)
                            doc_path = path
                    _send_packet(stdout, {"ok": doc is not None, "cmd": "open"})
                except Exception as ex:
                    _send_packet(stdout, {"ok": False, "cmd": "open", "error": str(ex)[:160]})
                continue

            if cmd == "render":
                gen = int(req.get("gen", 0))
                path = req.get("path") or ""
                page_idx = int(req.get("page", 0))
                raw_scale = float(req.get("scale", 1.0))
                req_base_scale = max(0.05, float(req.get("base_scale", 1.0)))
                try:
                    if doc is None or doc_path != path:
                        close_doc()
                        if not path or not os.path.isfile(path):
                            _send_packet(stdout, {"ok": False, "gen": gen, "error": "missing"})
                            continue
                        doc = fitz.open(path)
                        doc_path = path
                    if not (0 <= page_idx < doc.page_count):
                        _send_packet(stdout, {"ok": False, "gen": gen, "error": "range"})
                        continue
                    page = doc.load_page(page_idx)
                    matrix = fitz.Matrix(raw_scale, raw_scale)
                    if hasattr(page, "get_pixmap"):
                        pix = page.get_pixmap(matrix=matrix, alpha=False)
                    else:
                        pix = page.getPixmap(matrix=matrix, alpha=False)
                    # Stride 4-bayt hizalı değilse Python döngüsü yerine saf C katmanında 4-kanala hizala (Faz 2 CPU koruması)
                    if int(pix.stride) % 4 != 0 and int(pix.n) == 3:
                        pix4 = fitz.Pixmap(pix, 1)
                        del pix
                        pix = pix4
                    raw = bytes(pix.samples)
                    pw = int(pix.width)
                    ph = int(pix.height)
                    stride = int(pix.stride)
                    n_chan = int(pix.n)
                    del pix
                    if stride % 4 != 0 and pw > 0 and ph > 0 and n_chan > 0:
                        row_bytes = pw * n_chan
                        aligned_stride = (row_bytes + 3) & ~3
                        aligned_buf = bytearray(aligned_stride * ph)
                        mv_src = memoryview(raw)
                        mv_dst = memoryview(aligned_buf)
                        for yy in range(ph):
                            s_off = yy * stride
                            d_off = yy * aligned_stride
                            mv_dst[d_off:d_off + row_bytes] = mv_src[s_off:s_off + row_bytes]
                        raw = bytes(aligned_buf)
                        stride = aligned_stride
                    hdr = {
                        "ok": True,
                        "cmd": "render",
                        "gen": gen,
                        "page": page_idx,
                        "scale_key": int(round(raw_scale * 1000.0)),
                        "eff_dpr": raw_scale / req_base_scale,
                        "w": pw,
                        "h": ph,
                        "stride": stride,
                        "n": n_chan,
                        "data_len": len(raw),
                    }
                    _send_packet(stdout, hdr, raw)
                except Exception as ex:
                    _send_packet(stdout, {"ok": False, "gen": gen, "error": str(ex)[:160]})
                continue

            _send_packet(stdout, {"ok": False, "error": "unknown_cmd"})
    finally:
        close_doc()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
