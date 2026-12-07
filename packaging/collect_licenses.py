#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF v1.3 - Üçüncü Taraf Bileşen Envanteri ve Lisans Metni Toplayıcı.

`.deb` paketine gömülen her ikili bileşen için:
  1. Debian 12 (bookworm) paket dizininden paket adı, sürümü ve kaynak paketini belirler,
  2. Resmî `.deb` içinden `usr/share/doc/<paket>/copyright` dosyasını çıkarır (lisansın birincil kaynağı),
  3. PyPI / GitHub bileşenlerinin (PyMuPDF, PyQt5, PyQt5-Qt5, PyQt5-sip, tessdata_fast) lisans bilgisini ekler,
  4. GPL-3.0, LGPL-3.0, LGPL-2.1, GPL-2.0 ve Apache-2.0 tam lisans metinlerini indirir,
  5. Sonuçları `licenses/third_party_manifest.json` ve `THIRD_PARTY_NOTICES.md` olarak yazar.

Kullanım (internet gerekir, yalnızca sürüm hazırlarken bir kez çalıştırılır):
    python packaging/collect_licenses.py
"""
from __future__ import annotations

import datetime
import gzip
import json
import os
import posixpath
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_ocr_vendor import (  # noqa: E402
    DEBIAN_MIRROR,
    PACKAGES_GZ_URL,
    _http_get,
    _resolve_tar_member_bytes,
    extract_deb_tar,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIC_DIR = os.path.join(ROOT, "licenses")
DEB_LIC_DIR = os.path.join(LIC_DIR, "debian")

# .deb içine gömülen dosya -> Debian 12 ikili paket eşlemesi
OCR_FILE_PACKAGES = {
    "ocr/bin/tesseract": "tesseract-ocr",
    "ocr/lib/libtesseract.so.5": "libtesseract5",
    "ocr/lib/liblept.so.5": "liblept5",
    "ocr/lib/libarchive.so.13": "libarchive13",
    "ocr/lib/libbrotlicommon.so.1": "libbrotli1",
    "ocr/lib/libbrotlidec.so.1": "libbrotli1",
    "ocr/lib/libcurl.so.4": "libcurl4",
    "ocr/lib/libdeflate.so.0": "libdeflate0",
    "ocr/lib/libffi.so.8": "libffi8",
    "ocr/lib/libgif.so.7": "libgif7",
    "ocr/lib/libgmp.so.10": "libgmp10",
    "ocr/lib/libgnutls.so.30": "libgnutls30",
    "ocr/lib/libgomp.so.1": "libgomp1",
    "ocr/lib/libhogweed.so.6": "libhogweed6",
    "ocr/lib/libidn2.so.0": "libidn2-0",
    "ocr/lib/libjbig.so.0": "libjbig0",
    "ocr/lib/liblber-2.5.so.0": "libldap-2.5-0",
    "ocr/lib/libldap-2.5.so.0": "libldap-2.5-0",
    "ocr/lib/libLerc.so.4": "liblerc4",
    "ocr/lib/libnettle.so.8": "libnettle8",
    "ocr/lib/libnghttp2.so.14": "libnghttp2-14",
    "ocr/lib/libopenjp2.so.7": "libopenjp2-7",
    "ocr/lib/libp11-kit.so.0": "libp11-kit0",
    "ocr/lib/libpsl.so.5": "libpsl5",
    "ocr/lib/librtmp.so.1": "librtmp1",
    "ocr/lib/libsasl2.so.2": "libsasl2-2",
    "ocr/lib/libssh2.so.1": "libssh2-1",
    "ocr/lib/libtasn1.so.6": "libtasn1-6",
    "ocr/lib/libtiff.so.6": "libtiff6",
    "ocr/lib/libunistring.so.2": "libunistring2",
    "ocr/lib/libwebp.so.7": "libwebp7",
    "ocr/lib/libwebpmux.so.3": "libwebpmux3",
    "ocr/lib/libxml2.so.2": "libxml2",
}

XCB_FILE_PACKAGES = {
    "vendor_qt/xcb_libs/libICE.so.6.3.0": "libice6",
    "vendor_qt/xcb_libs/libSM.so.6.0.1": "libsm6",
    "vendor_qt/xcb_libs/libX11-xcb.so.1.0.0": "libx11-xcb1",
    "vendor_qt/xcb_libs/libxcb-cursor.so.0.0.0": "libxcb-cursor0",
    "vendor_qt/xcb_libs/libxcb-icccm.so.4.0.0": "libxcb-icccm4",
    "vendor_qt/xcb_libs/libxcb-image.so.0.0.0": "libxcb-image0",
    "vendor_qt/xcb_libs/libxcb-keysyms.so.1.0.0": "libxcb-keysyms1",
    "vendor_qt/xcb_libs/libxcb-randr.so.0.1.0": "libxcb-randr0",
    "vendor_qt/xcb_libs/libxcb-render-util.so.0.0.0": "libxcb-render-util0",
    "vendor_qt/xcb_libs/libxcb-render.so.0.0.0": "libxcb-render0",
    "vendor_qt/xcb_libs/libxcb-shape.so.0.0.0": "libxcb-shape0",
    "vendor_qt/xcb_libs/libxcb-shm.so.0.0.0": "libxcb-shm0",
    "vendor_qt/xcb_libs/libxcb-sync.so.1.0.0": "libxcb-sync1",
    "vendor_qt/xcb_libs/libxcb-util.so.1.0.0": "libxcb-util1",
    "vendor_qt/xcb_libs/libxcb-xfixes.so.0.0.0": "libxcb-xfixes0",
    "vendor_qt/xcb_libs/libxcb-xinerama.so.0.0.0": "libxcb-xinerama0",
    "vendor_qt/xcb_libs/libxcb-xkb.so.1.0.0": "libxcb-xkb1",
    "vendor_qt/xcb_libs/libxkbcommon-x11.so.0.0.0": "libxkbcommon-x11-0",
    "vendor_qt/xcb_libs/libxkbcommon.so.0.0.0": "libxkbcommon0",
}

LICENSE_TEXT_URLS = {
    "GPL-3.0.txt": "https://www.gnu.org/licenses/gpl-3.0.txt",
    "LGPL-3.0.txt": "https://www.gnu.org/licenses/lgpl-3.0.txt",
    "GPL-2.0.txt": "https://www.gnu.org/licenses/old-licenses/gpl-2.0.txt",
    "LGPL-2.1.txt": "https://www.gnu.org/licenses/old-licenses/lgpl-2.1.txt",
    "Apache-2.0.txt": "https://www.apache.org/licenses/LICENSE-2.0.txt",
}

TESSDATA_LICENSE_URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/LICENSE"

# PyPI kaynaklı Python bileşenleri (sürümler gömülü ikililerden doğrulanmıştır)
PYPI_COMPONENTS = [
    {
        "name": "PyMuPDF",
        "version": "1.26.7",
        "license": "AGPL-3.0 (Artifex; ticari lisans seçeneği de vardır)",
        "location": "/opt/tahtapdf/vendor/ (fitz, pymupdf)",
        "upstream": "https://github.com/pymupdf/PyMuPDF",
        "source": "https://pypi.org/project/PyMuPDF/1.26.7/#files",
        "license_files": ["licenses/pymupdf/COPYING"],
        "usage": "PDF açma, çizme, kaydetme (Python içinden doğrudan içe aktarılır)",
    },
    {
        "name": "PyQt5",
        "version": "5.15.11",
        "license": "GPL-3.0 (Riverbank Computing; ticari lisans seçeneği de vardır)",
        "location": "/opt/tahtapdf/vendor_qt/PyQt5/ (QtCore, QtGui, QtWidgets, QtDBus)",
        "upstream": "https://www.riverbankcomputing.com/software/pyqt/",
        "source": "https://pypi.org/project/PyQt5/5.15.11/#files",
        "license_files": ["licenses/GPL-3.0.txt"],
        "usage": "Arayüz (Python içinden doğrudan içe aktarılır)",
    },
    {
        "name": "PyQt5-sip",
        "version": "12.20.1",
        "license": "BSD-2-Clause",
        "location": "/opt/tahtapdf/vendor_qt/PyQt5/sip.cpython-311-x86_64-linux-gnu.so",
        "upstream": "https://www.riverbankcomputing.com/software/sip/",
        "source": "https://pypi.org/project/PyQt5-sip/12.20.1/#files",
        "license_files": [],
        "usage": "PyQt5 C++ bağlama katmanı",
    },
    {
        "name": "Qt 5 (PyQt5-Qt5 tekerleği)",
        "version": "5.15.x (libQt5Core sürüm dizesi: 5.15.19)",
        "license": "LGPL-3.0 (The Qt Company; GPL-2.0/GPL-3.0/ticari seçenekleri de vardır)",
        "location": "/opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib + plugins (paylaşımlı .so, dinamik bağlama)",
        "upstream": "https://www.qt.io/",
        "source": "https://download.qt.io/archive/qt/5.15/ ve https://pypi.org/project/PyQt5-Qt5/#files",
        "license_files": ["licenses/LGPL-3.0.txt", "licenses/GPL-3.0.txt"],
        "usage": "Qt çalışma zamanı kütüphaneleri; kullanıcı LD_LIBRARY_PATH ile kendi Qt kütüphanesini kullanabilir",
    },
    {
        "name": "ICU (PyQt5-Qt5 içinde)",
        "version": "56",
        "license": "ICU License (Unicode, MIT tarzı)",
        "location": "/opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/libicu*.so.56",
        "upstream": "https://icu.unicode.org/",
        "source": "https://github.com/unicode-org/icu/releases/tag/release-56-1",
        "license_files": [],
        "usage": "Qt Unicode desteği",
    },
    {
        "name": "tessdata_fast (tur, eng, osd)",
        "version": "main dalı (4.1.0 modelleri)",
        "license": "Apache-2.0",
        "location": "/opt/tahtapdf/ocr/tessdata/",
        "upstream": "https://github.com/tesseract-ocr/tessdata_fast",
        "source": "https://github.com/tesseract-ocr/tessdata_fast",
        "license_files": ["licenses/tessdata_fast/LICENSE", "licenses/Apache-2.0.txt"],
        "usage": "Türkçe / İngilizce OCR dil modelleri (veri dosyası)",
    },
]


def _log(msg: str) -> None:
    print(msg, flush=True)


def load_index() -> dict[str, dict]:
    _log("Debian 12 (bookworm amd64) paket dizini indiriliyor...")
    raw = gzip.decompress(_get_with_retry(PACKAGES_GZ_URL)).decode("utf-8", errors="replace")
    pkgs: dict[str, dict] = {}
    for block in raw.split("\n\n"):
        info: dict[str, str] = {}
        key = None
        for ln in block.splitlines():
            if ln.startswith((" ", "\t")) and key:
                info[key] += "\n" + ln.strip()
            elif ":" in ln:
                k, v = ln.split(":", 1)
                key = k.strip()
                info[key] = v.strip()
        if "Package" in info:
            pkgs[info["Package"]] = info
    _log(f"  {len(pkgs)} paket kaydı yüklendi.")
    return pkgs


def _source_name_version(info: dict) -> tuple[str, str]:
    src = info.get("Source", "").strip()
    ver = info.get("Version", "").strip()
    if not src:
        return info["Package"], ver
    m = re.match(r"^(\S+)\s*\(([^)]+)\)", src)
    if m:
        return m.group(1), m.group(2)
    return src, ver


def _get_with_retry(url: str, attempts: int = 5) -> bytes:
    last: Exception | None = None
    for i in range(attempts):
        try:
            return _http_get(url, timeout=60)
        except Exception as exc:  # noqa: BLE001
            last = exc
            _log(f"    yeniden deneniyor ({i + 1}/{attempts}): {url.rsplit('/', 1)[-1]} -> {exc}")
    raise RuntimeError(f"İndirilemedi: {url}: {last}")


def _local_path_for(arc: str) -> str:
    if arc.startswith("ocr/"):
        return os.path.join(ROOT, "vendor_ocr_linux", *arc.split("/")[1:])
    if arc.startswith("vendor_qt/"):
        return os.path.join(ROOT, "vendor_pyqt5_linux", *arc.split("/")[1:])
    return os.path.join(ROOT, *arc.split("/"))


def _binary_matches(tf, arcs: list[str]) -> dict[str, bool]:
    """Gömülü ikili dosyaların bu Debian paket sürümündeki dosyalarla bayt bayt aynı olup olmadığını kontrol eder."""
    import hashlib

    members_by_base: dict[str, list] = {}
    for m in tf.getmembers():
        if m.isfile() or m.issym():
            members_by_base.setdefault(posixpath.basename(m.name), []).append(m)
    out: dict[str, bool] = {}
    for arc in arcs:
        lp = _local_path_for(arc)
        base = posixpath.basename(arc)
        ok = False
        if os.path.isfile(lp):
            local_h = hashlib.sha256(open(lp, "rb").read()).hexdigest()
            for m in members_by_base.get(base, []):
                try:
                    if hashlib.sha256(_resolve_tar_member_bytes(tf, m)).hexdigest() == local_h:
                        ok = True
                        break
                except Exception:  # noqa: BLE001
                    continue
        out["/opt/tahtapdf/" + arc] = ok
    return out


def _copyright_from_deb(pkg: str, pkgs: dict[str, dict], depth: int = 0, arcs: list[str] | None = None):
    """Paket .deb dosyasından copyright metnini çıkarır; doc dizini başka pakete symlink ise o paketi izler."""
    info = pkgs[pkg]
    tf = extract_deb_tar(_get_with_retry(f"{DEBIAN_MIRROR}/{info['Filename']}"))
    matches = _binary_matches(tf, arcs) if arcs else {}
    want = f"/usr/share/doc/{pkg}/copyright"
    doc_dir = f"/usr/share/doc/{pkg}"
    for m in tf.getmembers():
        norm = posixpath.normpath("/" + m.name.lstrip("./"))
        if norm == want:
            return _resolve_tar_member_bytes(tf, m), pkg, matches
    for m in tf.getmembers():
        norm = posixpath.normpath("/" + m.name.lstrip("./"))
        if norm == doc_dir and m.issym() and depth < 3:
            target_pkg = posixpath.basename(m.linkname.rstrip("/"))
            if target_pkg in pkgs:
                text_b, from_pkg, _ = _copyright_from_deb(target_pkg, pkgs, depth + 1)
                return text_b, from_pkg, matches
    for m in tf.getmembers():
        norm = posixpath.normpath("/" + m.name.lstrip("./"))
        if norm.startswith("/usr/share/doc/") and norm.endswith("/copyright"):
            return _resolve_tar_member_bytes(tf, m), pkg, matches
    raise RuntimeError(f"{pkg} paketinde copyright dosyası bulunamadı")


def _summarize_licenses(copyright_text: str, pkg: str = "") -> str:
    found: list[str] = []
    for ln in copyright_text.splitlines():
        if ln.startswith("License:"):
            lic = ln.split(":", 1)[1].strip()
            if lic and lic not in found:
                found.append(lic)
    if not found:
        return KNOWN_LICENSE_SUMMARY.get(pkg, "Debian copyright dosyasına bakınız")
    return ", ".join(found[:8]) + (" ..." if len(found) > 8 else "")


# DEP-5 biçiminde olmayan (serbest metin) Debian copyright dosyaları için elle doğrulanmış özetler
KNOWN_LICENSE_SUMMARY = {
    "libgomp1": "GPL-3+ with GCC Runtime Library Exception 3.1",
    "libice6": "MIT/X11",
    "libsm6": "MIT/X11",
    "libx11-xcb1": "MIT/X11",
    "liblept5": "BSD-2-Clause benzeri Leptonica lisansı",
    "librtmp1": "LGPL-2.1+",
    "libtasn1-6": "LGPL-2.1+",
    "libwebp7": "BSD-3-Clause",
    "libwebpmux3": "BSD-3-Clause",
    "libxcb-randr0": "MIT/X11",
    "libxcb-render0": "MIT/X11",
    "libxcb-shape0": "MIT/X11",
    "libxcb-shm0": "MIT/X11",
    "libxcb-sync1": "MIT/X11",
    "libxcb-xfixes0": "MIT/X11",
    "libxcb-xinerama0": "MIT/X11",
    "libxcb-xkb1": "MIT/X11",
    "libxkbcommon-x11-0": "MIT",
    "libxkbcommon0": "MIT",
}


def collect_debian(pkgs: dict[str, dict]) -> list[dict]:
    os.makedirs(DEB_LIC_DIR, exist_ok=True)
    by_pkg: dict[str, list[str]] = {}
    for file_map in (OCR_FILE_PACKAGES, XCB_FILE_PACKAGES):
        for arc, pkg in file_map.items():
            by_pkg.setdefault(pkg, []).append(arc)

    out: list[dict] = []
    for pkg in sorted(by_pkg):
        if pkg not in pkgs:
            raise RuntimeError(f"bookworm dizininde paket yok: {pkg}")
        info = pkgs[pkg]
        src_name, src_ver = _source_name_version(info)
        _log(f"  {pkg} {info.get('Version')} (kaynak: {src_name} {src_ver})")
        text_b, from_pkg, matches = _copyright_from_deb(pkg, pkgs, arcs=by_pkg[pkg])
        if matches and not all(matches.values()):
            _log(f"    UYARI: gömülü ikili bu sürümle bayt bayt eşleşmiyor: {matches}")
        dst = os.path.join(DEB_LIC_DIR, f"{pkg}.copyright")
        with open(dst, "wb") as fh:
            fh.write(text_b.replace(b"\r\n", b"\n"))
        text = text_b.decode("utf-8", errors="replace")
        out.append({
            "debian_package": pkg,
            "version": info.get("Version", ""),
            "source_package": src_name,
            "source_version": src_ver,
            "homepage": info.get("Homepage", ""),
            "files": sorted("/opt/tahtapdf/" + a for a in by_pkg[pkg]),
            "license_summary": _summarize_licenses(text, pkg),
            "copyright_file": f"licenses/debian/{pkg}.copyright",
            "copyright_taken_from": from_pkg,
            "binary_identical_to_debian": bool(matches) and all(matches.values()),
            "binary_deb_url": f"{DEBIAN_MIRROR}/{info['Filename']}",
            "corresponding_source": f"https://snapshot.debian.org/package/{src_name}/{src_ver}/",
        })
    return out


def collect_texts() -> None:
    os.makedirs(LIC_DIR, exist_ok=True)
    for fname, url in LICENSE_TEXT_URLS.items():
        _log(f"  lisans metni: {fname}")
        data = _http_get(url, timeout=90).replace(b"\r\n", b"\n")
        with open(os.path.join(LIC_DIR, fname), "wb") as fh:
            fh.write(data)
    shutil.copyfile(os.path.join(ROOT, "LICENSE"), os.path.join(LIC_DIR, "AGPL-3.0.txt"))

    pm_dir = os.path.join(LIC_DIR, "pymupdf")
    os.makedirs(pm_dir, exist_ok=True)
    pm_src = os.path.join(ROOT, "vendor", "pymupdf-1.26.7.dist-info", "COPYING")
    if os.path.isfile(pm_src):
        shutil.copyfile(pm_src, os.path.join(pm_dir, "COPYING"))

    td_dir = os.path.join(LIC_DIR, "tessdata_fast")
    os.makedirs(td_dir, exist_ok=True)
    _log("  lisans metni: tessdata_fast/LICENSE")
    with open(os.path.join(td_dir, "LICENSE"), "wb") as fh:
        fh.write(_http_get(TESSDATA_LICENSE_URL, timeout=90).replace(b"\r\n", b"\n"))


def write_notices(deb_items: list[dict]) -> None:
    from core import APP_VERSION  # noqa: E402

    manifest = {
        "app": "TahtaPDF",
        "version": APP_VERSION,
        "generated": datetime.date.today().isoformat(),
        "project_license": "AGPL-3.0-or-later",
        "debian_base": "Debian 12 bookworm (Pardus 23 / ETAP 23)",
        "python_components": PYPI_COMPONENTS,
        "debian_components": deb_items,
    }
    with open(os.path.join(LIC_DIR, "third_party_manifest.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    L: list[str] = []
    L.append(f"# TahtaPDF v{APP_VERSION} — Üçüncü Taraf Bileşenler ve Lisans Bildirimleri")
    L.append("")
    L.append("TahtaPDF'in kendi kaynak kodu **GNU Affero Genel Kamu Lisansı sürüm 3 veya (tercihinize göre) "
             "sonraki herhangi bir sürümü (`AGPL-3.0-or-later`)** ile lisanslanmıştır. Tam metin: [`LICENSE`](LICENSE).")
    L.append("")
    L.append("Çevrimdışı `.deb` paketi, internetsiz Pardus ETAP 23 tahtalarında ek paket gerektirmeden çalışabilmek "
             "için aşağıdaki üçüncü taraf bileşenleri **değiştirilmemiş ikili hâlleriyle** içerir. Her bileşen kendi "
             "lisansına tabidir; bu bileşenlerin lisansları TahtaPDF lisansı ile değiştirilmemiştir.")
    L.append("")
    L.append("- Lisans metinleri: [`licenses/`](licenses/) (pakette: `/usr/share/doc/tahtapdf/`)")
    L.append("- Debian paketlerinin özgün `copyright` dosyaları: [`licenses/debian/`](licenses/debian/)")
    L.append("- Makine okunur envanter: [`licenses/third_party_manifest.json`](licenses/third_party_manifest.json)")
    L.append("- Karşılık gelen kaynak kodlarına erişim: [`docs/KAYNAK_KODU.md`](docs/KAYNAK_KODU.md)")
    L.append("")
    L.append("## 1. Python ve Qt Bileşenleri")
    L.append("")
    L.append("| Bileşen | Sürüm | Lisans | Pakette Konum | Kullanım | Kaynak Kod |")
    L.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for c in PYPI_COMPONENTS:
        L.append(f"| [{c['name']}]({c['upstream']}) | {c['version']} | {c['license']} | `{c['location']}` | "
                 f"{c['usage']} | {c['source']} |")
    L.append("")
    L.append("## 2. Debian 12 (bookworm) Kütüphaneleri")
    L.append("")
    L.append("Bu kütüphaneler resmî Debian 12 deposundaki ikili paketlerden **değiştirilmeden** alınmıştır. "
             "`Tesseract OCR` ayrı bir süreç (`/opt/tahtapdf/ocr/bin/tesseract`) olarak çalıştırılır; XCB/X11 "
             "kütüphaneleri Qt'nin `xcb` platform eklentisi tarafından dinamik olarak yüklenir.")
    L.append("")
    L.append("| Debian Paketi | Sürüm | Kaynak Paket | Lisans (Debian copyright özeti) | Pakete Gömülen Dosyalar | Debian İkilisiyle Aynı |")
    L.append("| :--- | :--- | :--- | :--- | :--- | :---: |")
    for d in deb_items:
        files = "<br>".join(f"`{posixpath.basename(f)}`" for f in d["files"])
        same = "Evet (SHA-256)" if d.get("binary_identical_to_debian") else "Kontrol edilmeli"
        L.append(f"| [{d['debian_package']}](licenses/debian/{d['debian_package']}.copyright) | {d['version']} | "
                 f"[{d['source_package']} {d['source_version']}]({d['corresponding_source']}) | "
                 f"{d['license_summary']} | {files} | {same} |")
    L.append("")
    L.append("## 3. Uygulamanın Kendi Varlıkları")
    L.append("")
    L.append("- Tüm arayüz simgeleri `ui/icons.py` içinde `QPainter` ile çizilir; harici simge seti, yazı tipi, ses "
             "veya görsel kullanılmaz.")
    L.append("- Uygulama logosu (`assets/tahtapdf.ico`, `assets/tahtapdf_512.png`) `packaging/make_assets.py` "
             "tarafından proje içinde üretilir.")
    L.append("- QR kod çözücü (`core/qr_link_helper.py`) harici kütüphane kullanmadan saf Python ile yazılmıştır.")
    L.append("")
    L.append("## 4. Yalnızca Geliştirme Ortamında Kullanılanlar (pakete girmez)")
    L.append("")
    L.append("- Windows geliştirme ortamı için `vendor_ocr_win/` (UB-Mannheim Tesseract 5.4.0 Windows derlemesi, "
             "Apache-2.0 ve bağımlılıklarının lisansları). Bu klasör Git deposuna ve `.deb` paketine eklenmez.")
    L.append("- Windows geliştirme ortamında `pip` ile kurulan PyQt5 ve PyMuPDF (sistemdeki Python'a kurulur).")
    L.append("")
    L.append("## 5. Garanti Reddi")
    L.append("")
    L.append("TahtaPDF ve içerdiği bileşenler **\"OLDUĞU GİBİ\"**, hiçbir garanti olmaksızın sunulur. Ayrıntılar "
             "için `LICENSE` dosyasının 15. ve 16. maddelerine bakınız.")
    L.append("")
    with open(os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))


def main() -> None:
    sys.path.insert(0, ROOT)
    if "--notices-only" in sys.argv:
        with open(os.path.join(LIC_DIR, "third_party_manifest.json"), encoding="utf-8") as fh:
            deb_items = json.load(fh)["debian_components"]
        for d in deb_items:
            cp = os.path.join(ROOT, d["copyright_file"])
            with open(cp, encoding="utf-8", errors="replace") as fh:
                d["license_summary"] = _summarize_licenses(fh.read(), d["debian_package"])
        write_notices(deb_items)
        _log("Bildirimler mevcut envanterden yeniden üretildi.")
        return
    pkgs = load_index()
    _log("Lisans metinleri indiriliyor...")
    collect_texts()
    _log("Debian copyright dosyaları toplanıyor...")
    deb_items = collect_debian(pkgs)
    write_notices(deb_items)
    _log(f"Tamamlandı: {len(deb_items)} Debian paketi, {len(PYPI_COMPONENTS)} Python/veri bileşeni.")


if __name__ == "__main__":
    main()
