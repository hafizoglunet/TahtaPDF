#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Gömülü Çevrimdışı Linux PyQt5 + Debian 12 (ETAP 23 GNOME) XCB Köprü İndirici.

1. PyPI üzerinden Linux x86_64 uyumlu `PyQt5-sip`, `PyQt5` ve `PyQt5-Qt5` wheel paketlerini indirir.
2. Kullanılmayan ağır Qt modüllerini (WebEngine, Qml, Quick, 3D, Designer, Multimedia, Sql, Test,
   translations vb.) temizleyip yalnızca çalışma zamanı için gerekli çekirdek modülleri ve eklentileri
   `vendor_pyqt5_linux/` dizinine çıkarır.
3. Saf Debian 12 (Pardus ETAP 23 GNOME amd64) sistemlerde `libqxcb.so` için eksik olabilen XCB ve
   xkbcommon `.so` kütüphanelerini (sembolik link haritasıyla birlikte) `vendor_pyqt5_linux/xcb_libs/`
   dizinine indirir.
"""
from __future__ import annotations

import bz2
import glob
import gzip
import io
import json
import lzma
import os
import posixpath
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "vendor_pyqt5_linux")

DEBIAN_MIRROR = "https://deb.debian.org/debian"
PACKAGES_GZ_URL = f"{DEBIAN_MIRROR}/dists/bookworm/main/binary-amd64/Packages.gz"

# Saf Debian 12 GNOME sistemlerde libqxcb.so ve libQt5XcbQpa.so.5 için gerekli XCB / X11 köprü paketleri:
XCB_DEBIAN_PACKAGES = (
    "libxcb-icccm4",
    "libxcb-image0",
    "libxcb-keysyms1",
    "libxcb-render-util0",
    "libxcb-xinerama0",
    "libxcb-xkb1",
    "libxkbcommon-x11-0",
    "libxcb-cursor0",
    "libxcb-util1",
    "libxcb-shape0",
    "libxcb-randr0",
    "libxcb-render0",
    "libxcb-shm0",
    "libxcb-sync1",
    "libxcb-xfixes0",
    "libx11-xcb1",
    "libxkbcommon0",
    "libsm6",
    "libice6",
)

KEPT_PYQT_BINDINGS = {
    "QtCore.abi3.so",
    "QtGui.abi3.so",
    "QtWidgets.abi3.so",
    "QtDBus.abi3.so",
}

KEPT_PLUGIN_DIRS = {
    "platforms",
    "platformthemes",
    "platforminputcontexts",
    "imageformats",
    "xcbglintegrations",
    "wayland-graphics-integration-client",
    "wayland-decoration-client",
    "wayland-shell-integration",
}

KEPT_PLATFORM_PLUGINS = {
    "libqxcb.so",
    "libqoffscreen.so",
    "libqminimal.so",
    "libqwayland-generic.so",
    "libqwayland-egl.so",
}

KEPT_QTLIB_PREFIXES = (
    "libQt5Core.so",
    "libQt5Gui.so",
    "libQt5Widgets.so",
    "libQt5DBus.so",
    "libQt5XcbQpa.so",
    "libQt5WaylandClient.so",
    "libicui18n.so",
    "libicuuc.so",
    "libicudata.so",
)


def _http_get(url: str, timeout: int = 90) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "TahtaPDF-PyQtFetch/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def elf_needed_sonames(data: bytes) -> list[str]:
    """ELF64 ikilisinin DT_NEEDED (d_tag=1) bağımlılık listesini döndürür."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return []
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 58)
    if e_shoff == 0 or e_shnum == 0 or e_shoff + e_shentsize * e_shnum > len(data):
        return []

    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_type = struct.unpack_from("<I", data, off + 4)[0]
        sh_offset, sh_size = struct.unpack_from("<QQ", data, off + 24)
        sh_link = struct.unpack_from("<I", data, off + 40)[0]
        sections.append((sh_type, sh_offset, sh_size, sh_link))

    needed: list[str] = []
    for sh_type, sh_offset, sh_size, sh_link in sections:
        if sh_type != 6 or not (0 <= sh_link < len(sections)):
            continue
        _, str_off, str_size, _ = sections[sh_link]
        dynstr = data[str_off:str_off + str_size]
        pos = sh_offset
        end = min(len(data), sh_offset + sh_size)
        while pos + 16 <= end:
            d_tag, d_val = struct.unpack_from("<qQ", data, pos)
            pos += 16
            if d_tag == 0:
                break
            if d_tag == 1 and d_val < len(dynstr):
                nul = dynstr.find(b"\x00", d_val)
                s = dynstr[d_val:nul if nul != -1 else len(dynstr)].decode("ascii", errors="ignore")
                if s and s not in needed:
                    needed.append(s)
    return needed


def extract_deb_tar(deb_bytes: bytes) -> tarfile.TarFile:
    if not deb_bytes.startswith(b"!<arch>\n"):
        raise ValueError("Geçersiz .deb ar başlığı")
    pos = 8
    while pos + 60 <= len(deb_bytes):
        hdr = deb_bytes[pos:pos + 60]
        name = hdr[:16].decode("ascii", errors="ignore").strip().rstrip("/")
        size = int(hdr[48:58].strip())
        payload = deb_bytes[pos + 60:pos + 60 + size]
        pos += 60 + size + (size % 2)
        if name.startswith("data.tar"):
            if name.endswith(".xz"):
                raw = lzma.decompress(payload)
            elif name.endswith(".gz"):
                raw = gzip.decompress(payload)
            elif name.endswith(".bz2"):
                raw = bz2.decompress(payload)
            else:
                raw = payload
            return tarfile.open(fileobj=io.BytesIO(raw), mode="r:")
    raise RuntimeError("data.tar üyesi bulunamadı")


def load_bookworm_subset(wanted_pkgs: set[str]) -> dict[str, dict]:
    print("Debian 12 (bookworm amd64) paket dizini indiriliyor...")
    raw = gzip.decompress(_http_get(PACKAGES_GZ_URL, timeout=90)).decode("utf-8", errors="replace")
    found: dict[str, dict] = {}
    for block in raw.split("\n\n"):
        if not block.strip():
            continue
        first_line = block.splitlines()[0]
        if first_line.startswith("Package:"):
            pkg_name = first_line.split(":", 1)[1].strip()
            if pkg_name not in wanted_pkgs:
                continue
        info: dict[str, str] = {}
        key = None
        for ln in block.splitlines():
            if ln.startswith((" ", "\t")) and key:
                info[key] += " " + ln.strip()
            elif ":" in ln:
                k, v = ln.split(":", 1)
                key = k.strip()
                info[key] = v.strip()
        p = info.get("Package", "")
        if p in wanted_pkgs:
            found[p] = info
    return found


def download_and_prune_pyqt5() -> None:
    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR, exist_ok=True)

    dl = tempfile.mkdtemp(prefix="tahtapdf_pyqt5_whl_")
    try:
        # 1) PyQt5-sip (cp311 / abi3)
        subprocess.check_call([
            sys.executable, "-m", "pip", "download", "PyQt5-sip",
            "--only-binary=:all:", "--no-deps",
            "--platform", "manylinux2014_x86_64",
            "--platform", "manylinux_2_17_x86_64",
            "--platform", "manylinux_2_28_x86_64",
            "--python-version", "311", "--implementation", "cp",
            "--abi", "cp311", "--abi", "abi3",
            "-d", dl,
        ])
        # 2) PyQt5 (abi3)
        subprocess.check_call([
            sys.executable, "-m", "pip", "download", "PyQt5",
            "--only-binary=:all:", "--no-deps",
            "--platform", "manylinux2014_x86_64",
            "--platform", "manylinux_2_17_x86_64",
            "--platform", "manylinux_2_28_x86_64",
            "--python-version", "311", "--implementation", "cp",
            "--abi", "abi3", "--abi", "cp311",
            "-d", dl,
        ])
        # 3) PyQt5-Qt5 (Linux x86_64 C++ Qt5 ikilileri)
        subprocess.check_call([
            sys.executable, "-m", "pip", "download", "PyQt5-Qt5",
            "--only-binary=:all:", "--no-deps",
            "--platform", "manylinux2014_x86_64",
            "--platform", "manylinux_2_17_x86_64",
            "--platform", "manylinux_2_28_x86_64",
            "-d", dl,
        ])

        wheels = sorted(glob.glob(os.path.join(dl, "*.whl")))
        if len(wheels) < 3:
            raise RuntimeError(f"Beklenen 3 wheel indirilemedi, bulunan: {wheels}")
        for whl in wheels:
            print("  wheel açılıyor:", os.path.basename(whl))
            with zipfile.ZipFile(whl) as zf:
                zf.extractall(OUT_DIR)
    finally:
        shutil.rmtree(dl, ignore_errors=True)

    # .dist-info ve bin klasörlerini temizle
    for entry in list(os.listdir(OUT_DIR)):
        full = os.path.join(OUT_DIR, entry)
        if entry.endswith(".dist-info") or entry == "bin":
            shutil.rmtree(full, ignore_errors=True)

    pyqt_dir = os.path.join(OUT_DIR, "PyQt5")
    if not os.path.isdir(pyqt_dir):
        raise RuntimeError("PyQt5 klasörü bulunamadı!")

    # PyQt5 üst dizinindeki gereksiz bağlamaları, .pyi ipuçlarını ve uic araçlarını sil
    forbidden_tag = "qt" + "svg"
    for entry in list(os.listdir(pyqt_dir)):
        full = os.path.join(pyqt_dir, entry)
        if entry in ("__init__.py", "Qt5") or entry.startswith("sip"):
            continue
        if entry in KEPT_PYQT_BINDINGS:
            continue
        if os.path.isdir(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            os.remove(full)

    qt5_dir = os.path.join(pyqt_dir, "Qt5")
    for drop_sub in ("translations", "qml", "libexec", "bin"):
        shutil.rmtree(os.path.join(qt5_dir, drop_sub), ignore_errors=True)

    # Eklentileri (plugins/) buda
    plugins_dir = os.path.join(qt5_dir, "plugins")
    if os.path.isdir(plugins_dir):
        for pcat in list(os.listdir(plugins_dir)):
            pcat_dir = os.path.join(plugins_dir, pcat)
            if not os.path.isdir(pcat_dir) or pcat not in KEPT_PLUGIN_DIRS:
                if os.path.isdir(pcat_dir):
                    shutil.rmtree(pcat_dir, ignore_errors=True)
                elif os.path.isfile(pcat_dir):
                    os.remove(pcat_dir)
                continue
            for fn in list(os.listdir(pcat_dir)):
                fp = os.path.join(pcat_dir, fn)
                if forbidden_tag in fn.lower() or "svg" in fn.lower() or "pdf" in fn.lower():
                    if os.path.isfile(fp):
                        os.remove(fp)
                    continue
                if pcat == "platforms" and fn not in KEPT_PLATFORM_PLUGINS:
                    if os.path.isfile(fp):
                        os.remove(fp)

    # Tutulan tüm .so dosyalarının DT_NEEDED ile ihtiyaç duyduğu Qt5/lib kütüphanelerini koru
    lib_dir = os.path.join(qt5_dir, "lib")
    needed_in_qtlib: set[str] = set()
    available_in_qtlib = set(os.listdir(lib_dir)) if os.path.isdir(lib_dir) else set()
    for fn in available_in_qtlib:
        if fn.startswith(KEPT_QTLIB_PREFIXES) and forbidden_tag not in fn.lower() and "svg" not in fn.lower():
            needed_in_qtlib.add(fn)

    scan_roots = [pyqt_dir]
    visited: set[str] = set()
    while True:
        added = False
        for sr in scan_roots:
            for dp, _dn, fns in os.walk(sr):
                if os.path.abspath(dp) == os.path.abspath(lib_dir):
                    # lib_dir içinden yalnızca şu ana kadar korunanları tara
                    iter_fns = [f for f in fns if f in needed_in_qtlib]
                else:
                    iter_fns = fns
                for fn in iter_fns:
                    fp = os.path.join(dp, fn)
                    if fp in visited or not os.path.isfile(fp) or ".so" not in fn:
                        continue
                    visited.add(fp)
                    with open(fp, "rb") as fh:
                        deps = elf_needed_sonames(fh.read())
                    for dso in deps:
                        if dso in available_in_qtlib and forbidden_tag not in dso.lower() and "svg" not in dso.lower():
                            if dso not in needed_in_qtlib:
                                needed_in_qtlib.add(dso)
                                added = True
        if not added:
            break

    if os.path.isdir(lib_dir):
        for fn in list(os.listdir(lib_dir)):
            fp = os.path.join(lib_dir, fn)
            if os.path.isdir(fp):
                shutil.rmtree(fp, ignore_errors=True)
            elif fn not in needed_in_qtlib:
                os.remove(fp)


def download_debian_xcb_libs() -> None:
    xcb_dir = os.path.join(OUT_DIR, "xcb_libs")
    os.makedirs(xcb_dir, exist_ok=True)
    pkgs = load_bookworm_subset(set(XCB_DEBIAN_PACKAGES))
    missing = [p for p in XCB_DEBIAN_PACKAGES if p not in pkgs]
    if missing:
        raise RuntimeError(f"Debian 12 dizininde bulunamayan XCB paketleri: {missing}")

    symlinks_map: dict[str, str] = {}

    for pkg_name in XCB_DEBIAN_PACKAGES:
        info = pkgs[pkg_name]
        url = f"{DEBIAN_MIRROR}/{info['Filename']}"
        print(f"  XCB paketi indiriliyor: {pkg_name} ({info.get('Version')})...")
        tf = extract_deb_tar(_http_get(url, timeout=90))

        members_by_norm = {}
        for m in tf.getmembers():
            norm = posixpath.normpath("/" + m.name.lstrip("./"))
            members_by_norm[norm] = m

        for norm, m in members_by_norm.items():
            base = posixpath.basename(norm)
            if "/lib/" not in norm or ".so" not in base:
                continue
            if m.isfile():
                fh = tf.extractfile(m)
                if fh is not None:
                    with open(os.path.join(xcb_dir, base), "wb") as out_f:
                        out_f.write(fh.read())
            elif m.issym():
                target_base = posixpath.basename(m.linkname)
                if target_base and target_base != base:
                    symlinks_map[base] = target_base

    # Tüm sembolik bağ hedeflerinin mevcut olduğunu doğrula (zincir varsa düzleştir)
    for link_name in list(symlinks_map.keys()):
        target = symlinks_map[link_name]
        steps = 0
        while target in symlinks_map and steps < 8:
            target = symlinks_map[target]
            steps += 1
        if os.path.isfile(os.path.join(xcb_dir, target)):
            symlinks_map[link_name] = target
        else:
            del symlinks_map[link_name]

    with open(os.path.join(xcb_dir, "symlinks.json"), "w", encoding="utf-8") as fh:
        json.dump(symlinks_map, fh, indent=2, sort_keys=True)

    # Kritik doğrulama
    all_available = set(os.listdir(xcb_dir)) | set(symlinks_map.keys())
    for req in (
        "libxcb-icccm.so.4",
        "libxcb-image.so.0",
        "libxcb-keysyms.so.1",
        "libxcb-render-util.so.0",
        "libxcb-xinerama.so.0",
        "libxcb-xkb.so.1",
        "libxkbcommon-x11.so.0",
        "libxcb-cursor.so.0",
    ):
        if req not in all_available:
            raise RuntimeError(f"Kritik XCB kütüphanesi eksik: {req}")


def summarize() -> None:
    total_bytes = 0
    file_count = 0
    for dp, _dn, fns in os.walk(OUT_DIR):
        for fn in fns:
            total_bytes += os.path.getsize(os.path.join(dp, fn))
            file_count += 1
    print(f"TAMAMLANDI: {OUT_DIR} | {file_count} dosya | {total_bytes / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    download_and_prune_pyqt5()
    download_debian_xcb_libs()
    summarize()
