#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""TahtaPDF Faz 4 - Çevrimdışı /opt/tahtapdf .deb paketleyici (Pardus 23.4/23.5 - Debian 12, Python 3.11, amd64).

dpkg-deb GEREKTİRMEZ; Windows'ta da çalışır:

    python packaging/build_deb.py --fetch-vendor   # Linux x86_64 / cp311 PyMuPDF tekerleğini indirip vendor/ içine açar
    python packaging/build_deb.py                  # dist/tahtapdf_<sürüm>_amd64.deb

Hedef makinede internet/pip gerekmez: PyMuPDF /opt/tahtapdf/vendor içinden yüklenir (PEP 668 uyumlu),
PyQt5 ise Pardus kurulumunda yerleşik olarak gelir.
"""
from __future__ import annotations

import argparse
import glob
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import APP_AUTHOR, APP_EMAIL, APP_REPO_URL, APP_VERSION, APP_WEBSITE  # noqa: E402

PKG = "tahtapdf"
INSTALL = "/opt/tahtapdf"
DEFAULT_VERSION = "1.3.4"
VERSION = (APP_VERSION or DEFAULT_VERSION).split("-")[0]
TEXT_SUFFIXES = (".py", ".md", ".txt", ".desktop", ".svg", ".sh", ".cfg", ".json")


def lf(s: str) -> str:
    """Unix satır sonu: \\r\\n ve \\r asla paketlenmez."""
    return s.replace("\r\n", "\n").replace("\r", "\n")


DESKTOP = lf("""[Desktop Entry]
Type=Application
Name=TahtaPDF
GenericName=Etkileşimli Tahta PDF Okuyucu
Comment=MEB etkileşimli tahtaları için dokunmatik PDF sunum ve ders aracı
Exec=tahtapdf %f
Icon=tahtapdf
Terminal=false
Categories=Office;Viewer;Education;
MimeType=application/pdf;application/epub+zip;application/vnd.ms-xpsdocument;application/x-fictionbook+xml;image/vnd.djvu;application/vnd.comicbook+zip;application/vnd.comicbook-rar;image/jpeg;image/png;image/gif;image/tiff;image/webp;
StartupWMClass=tahtapdf
Keywords=pdf;tahta;sunum;etap;
""")

LAUNCHER = lf(f"""#!/bin/sh
# TahtaPDF akıllı başlatıcı - Pardus ETAP 23 (GNOME / Mutter / Wayland / Xorg) tam bağımsız ve hızlı açılış
VENDOR_QT="{INSTALL}/vendor_qt"

if [ ! -d /usr/lib/python3/dist-packages/PyQt5 ]; then
    export LD_LIBRARY_PATH="${{LD_LIBRARY_PATH:+$LD_LIBRARY_PATH:}}$VENDOR_QT/PyQt5/Qt5/lib:$VENDOR_QT/xcb_libs"
    export PYTHONPATH="$VENDOR_QT${{PYTHONPATH:+:$PYTHONPATH}}"
    export QT_PLUGIN_PATH="$VENDOR_QT/PyQt5/Qt5/plugins"
    export QT_QPA_PLATFORM_PLUGIN_PATH="$VENDOR_QT/PyQt5/Qt5/plugins/platforms"
fi

export _TAHTAPDF_LD_SET="1"
export QT_AUTO_SCREEN_SCALE_FACTOR="${{QT_AUTO_SCREEN_SCALE_FACTOR:-1}}"
export QT_ENABLE_HIGHDPI_SCALING="${{QT_ENABLE_HIGHDPI_SCALING:-1}}"
export QT_SCALE_FACTOR_ROUNDING_POLICY="${{QT_SCALE_FACTOR_ROUNDING_POLICY:-PassThrough}}"
export QT_QPA_PLATFORM="${{QT_QPA_PLATFORM:-xcb}}"
exec python3 {INSTALL}/main.py "$@"
""")

ICON = lf("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="4" y="6" width="56" height="44" rx="8" fill="#0F172A" stroke="#2563EB" stroke-width="3.2"/>
<rect x="16" y="13" width="24" height="30" rx="3" fill="#F8FAFC"/>
<path d="M21 21h14M21 27h14M21 33h9" stroke="#334155" stroke-width="2.6" stroke-linecap="round"/>
<path d="M35 39l12.5-12.5a3.2 3.2 0 0 1 4.5 4.5L39.5 43.5 33.5 45l1.5-6z" fill="#EF4444" stroke="#F8FAFC" stroke-width="1.8"/>
<path d="M22 55h20M32 50v5" stroke="#2563EB" stroke-width="3.4" stroke-linecap="round"/></svg>
""")

POSTINST = lf("""#!/bin/sh
set -e
DESKTOP_SRC="/usr/share/applications/tahtapdf.desktop"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v update-mime-database >/dev/null 2>&1 && update-mime-database /usr/share/mime || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
command -v python3 >/dev/null 2>&1 && python3 -m compileall -q /opt/tahtapdf/main.py /opt/tahtapdf/core /opt/tahtapdf/ui >/dev/null 2>&1 || true

if [ -f "$DESKTOP_SRC" ]; then
    # Yeni açılacak ETAP oturumları için /etc/skel/Masaüstü şablonu
    if [ -d "/etc/skel" ]; then
        mkdir -p "/etc/skel/Masaüstü" 2>/dev/null || true
        if [ -d "/etc/skel/Masaüstü" ]; then
            cp -f "$DESKTOP_SRC" "/etc/skel/Masaüstü/tahtapdf.desktop" 2>/dev/null || true
            chmod 0755 "/etc/skel/Masaüstü/tahtapdf.desktop" 2>/dev/null || true
        fi
    fi

    # Sistemdeki tüm gerçek kullanıcılar (/home/*, uid >= 1000) için masaüstü kısayolu
    for uhome in /home/*; do
        [ -d "$uhome" ] || continue
        uname=$(basename "$uhome")
        uid=$(id -u "$uname" 2>/dev/null || echo 0)
        if [ "$uid" -lt 1000 ] || [ "$uid" -eq 65534 ]; then
            continue
        fi
        ugroup=$(id -gn "$uname" 2>/dev/null || echo "$uname")

        udesk=""
        if command -v xdg-user-dir >/dev/null 2>&1 && command -v su >/dev/null 2>&1; then
            cand=$(su -s /bin/sh "$uname" -c "xdg-user-dir DESKTOP" 2>/dev/null || true)
            if [ -n "$cand" ] && [ "$cand" != "$uhome" ] && [ -d "$cand" ]; then
                udesk="$cand"
            fi
        fi
        if [ -z "$udesk" ] && [ -f "$uhome/.config/user-dirs.dirs" ]; then
            raw_dir=$(sed -n 's/^XDG_DESKTOP_DIR="\\(.*\\)"/\\1/p' "$uhome/.config/user-dirs.dirs" | head -n 1)
            raw_dir=$(printf "%s" "$raw_dir" | sed "s|\\$HOME|$uhome|g; s|\${HOME}|$uhome|g")
            if [ -n "$raw_dir" ] && [ "$raw_dir" != "$uhome" ] && [ -d "$raw_dir" ]; then
                udesk="$raw_dir"
            fi
        fi
        if [ -z "$udesk" ]; then
            if [ -d "$uhome/Masaüstü" ]; then
                udesk="$uhome/Masaüstü"
            elif [ -d "$uhome/Desktop" ]; then
                udesk="$uhome/Desktop"
            fi
        fi

        if [ -n "$udesk" ] && [ -d "$udesk" ]; then
            dst="$udesk/tahtapdf.desktop"
            cp -f "$DESKTOP_SRC" "$dst" 2>/dev/null || true
            chown "$uname:$ugroup" "$dst" 2>/dev/null || true
            chmod 0755 "$dst" 2>/dev/null || true
            if command -v gio >/dev/null 2>&1; then
                if command -v runuser >/dev/null 2>&1; then
                    runuser -u "$uname" -- gio set "$dst" metadata::trusted true >/dev/null 2>&1 || true
                elif command -v su >/dev/null 2>&1; then
                    su -s /bin/sh "$uname" -c "gio set '$dst' metadata::trusted true" >/dev/null 2>&1 || true
                fi
            fi
        fi
    done
fi
exit 0
""")

POSTRM = lf("""#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "purge" ] || [ -z "$1" ]; then
    rm -rf /opt/tahtapdf/__pycache__ /opt/tahtapdf/core/__pycache__ /opt/tahtapdf/ui/__pycache__ 2>/dev/null || true
    rm -f "/etc/skel/Masaüstü/tahtapdf.desktop" "/etc/skel/Desktop/tahtapdf.desktop" 2>/dev/null || true
    for uhome in /home/*; do
        [ -d "$uhome" ] || continue
        rm -f "$uhome/Masaüstü/tahtapdf.desktop" "$uhome/Desktop/tahtapdf.desktop" 2>/dev/null || true
        if [ -f "$uhome/.config/user-dirs.dirs" ]; then
            raw_dir=$(sed -n 's/^XDG_DESKTOP_DIR="\\(.*\\)"/\\1/p' "$uhome/.config/user-dirs.dirs" | head -n 1)
            raw_dir=$(printf "%s" "$raw_dir" | sed "s|\\$HOME|$uhome|g; s|\${HOME}|$uhome|g")
            if [ -n "$raw_dir" ] && [ "$raw_dir" != "$uhome" ]; then
                rm -f "$raw_dir/tahtapdf.desktop" 2>/dev/null || true
            fi
        fi
    done
fi
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
exit 0
""")


def control(size_kb: int) -> str:
    return lf(f"""Package: {PKG}
Version: {VERSION}
Section: education
Priority: optional
Architecture: amd64
Depends: python3 (>= 3.10)
Installed-Size: {size_kb}
Maintainer: {APP_AUTHOR} <{APP_EMAIL}>
Homepage: https://{APP_WEBSITE}
Description: TahtaPDF - MEB etkilesimli tahtalar icin dokunmatik PDF araci
 Pardus ETAP 23 uyumlu, hafif (saf 2D raster), 4 sayfalik kayan pencere bellegi,
 klavyesiz sunum modu, kalem/fosforlu/silgi, gomulu cevrimdisi Turkce OCR ve akilli metin yamama.
 PyMuPDF, PyQt5/XCB ve Tesseract Turkce OCR /opt/tahtapdf icinde %100 cevrimdisi gomuludur.
""")


# ---------------------------------------------------------------- copyright
def debian_copyright() -> str:
    """Debian makine okunur (DEP-5) copyright dosyası: proje + gömülü bileşenlerin lisans özeti."""
    lines = [
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/",
        f"Upstream-Name: {PKG}",
        f"Upstream-Contact: {APP_AUTHOR} <{APP_EMAIL}>",
        f"Source: {APP_REPO_URL}",
        "",
        "Files: *",
        f"Copyright: 2026 {APP_AUTHOR}",
        "License: AGPL-3.0-or-later",
        " Tam metin: /opt/tahtapdf/LICENSE ve /usr/share/doc/tahtapdf/licenses/AGPL-3.0.txt",
        "",
        "Files: opt/tahtapdf/vendor/*",
        "Copyright: Artifex Software, Inc.",
        "License: AGPL-3.0",
        " PyMuPDF 1.26.7 - /usr/share/doc/tahtapdf/licenses/pymupdf/COPYING",
        "",
        "Files: opt/tahtapdf/vendor_qt/PyQt5/*.so",
        "Copyright: Riverbank Computing Limited",
        "License: GPL-3.0",
        " PyQt5 5.15.11 ve PyQt5-sip 12.20.1 (BSD-2-Clause) - /usr/share/doc/tahtapdf/licenses/GPL-3.0.txt",
        "",
        "Files: opt/tahtapdf/vendor_qt/PyQt5/Qt5/*",
        "Copyright: The Qt Company Ltd. and other contributors",
        "License: LGPL-3.0",
        " Qt 5.15 çalışma zamanı (PyQt5-Qt5) ve ICU 56 (ICU License) -",
        " /usr/share/doc/tahtapdf/licenses/LGPL-3.0.txt",
        "",
        "Files: opt/tahtapdf/vendor_qt/xcb_libs/* opt/tahtapdf/ocr/bin/* opt/tahtapdf/ocr/lib/*",
        "Copyright: Debian 12 (bookworm) paketlerinin yukarı akış yazarları",
        "License: various",
        " Değiştirilmemiş Debian 12 ikilileri. Her paketin özgün copyright dosyası:",
        " /usr/share/doc/tahtapdf/licenses/debian/<paket>.copyright",
        " Envanter: /usr/share/doc/tahtapdf/THIRD_PARTY_NOTICES.md",
        "",
        "Files: opt/tahtapdf/ocr/tessdata/*",
        "Copyright: Google Inc. and Tesseract contributors",
        "License: Apache-2.0",
        " tessdata_fast - /usr/share/doc/tahtapdf/licenses/tessdata_fast/LICENSE",
        "",
    ]
    return lf("\n".join(lines))


# ---------------------------------------------------------------- vendor
def fetch_vendor() -> None:
    """Windows dahil her yerde Linux x86_64 / CPython 3.11 PyMuPDF tekerleğini indirip vendor/ içine AÇAR."""
    vendor = os.path.join(ROOT, "vendor")
    dl = tempfile.mkdtemp(prefix="tahtapdf_whl_")
    cmd = [sys.executable, "-m", "pip", "download", "PyMuPDF<1.27", "--only-binary=:all:",
           "--platform", "manylinux2014_x86_64", "--platform", "manylinux_2_17_x86_64",
           "--platform", "manylinux_2_28_x86_64",
           "--python-version", "311", "--implementation", "cp", "--abi", "cp311", "--abi", "abi3",
           "--no-deps", "-d", dl]
    print(" ".join(cmd))
    subprocess.check_call(cmd)
    wheels = glob.glob(os.path.join(dl, "*.whl"))
    if not wheels:
        raise SystemExit("PyMuPDF tekerleği indirilemedi.")
    if os.path.isdir(vendor):
        shutil.rmtree(vendor)
    os.makedirs(vendor)
    for whl in wheels:
        print("açılıyor:", os.path.basename(whl))
        with zipfile.ZipFile(whl) as z:
            z.extractall(vendor)
    shutil.rmtree(dl, ignore_errors=True)
    names = sorted(os.listdir(vendor))
    print("vendor/ içeriği:", ", ".join(names))
    if not (os.path.isdir(os.path.join(vendor, "pymupdf")) or os.path.isdir(os.path.join(vendor, "fitz"))):
        raise SystemExit("vendor/ içinde fitz/pymupdf bulunamadı.")


# ---------------------------------------------------------------- tar / ar
def _add(
    tf: tarfile.TarFile,
    name: str,
    data: bytes | None = None,
    mode: int = 0o644,
    isdir: bool = False,
    symlink_to: str | None = None,
) -> None:
    ti = tarfile.TarInfo(name)
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = "root"
    ti.mtime = int(time.time())
    ti.mode = mode
    if symlink_to is not None:
        ti.type = tarfile.SYMTYPE
        ti.mode = 0o777
        ti.linkname = symlink_to
        tf.addfile(ti)
    elif isdir:
        ti.type = tarfile.DIRTYPE
        ti.mode = 0o755
        tf.addfile(ti)
    else:
        ti.size = len(data or b"")
        tf.addfile(ti, io.BytesIO(data or b""))


def _tar_gz(builder) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tf:
            builder(tf)
    return buf.getvalue()


def _ar(members: list[tuple[str, bytes]]) -> bytes:
    out = b"!<arch>\n"
    for name, data in members:
        hdr = f"{name + '/':<16}{int(time.time()):<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n"
        out += hdr.encode("ascii") + data + (b"\n" if len(data) % 2 else b"")
    return out


def build() -> str:
    skip_dirs = {
        "__pycache__", "packaging", "tests", ".git", ".agent", ".agents", "dist", "build", "logs",
        "vendor_ocr_linux", "vendor_ocr_win", "tessdata", "vendor_pyqt5_linux", "vendor_qt",
        "docs", "licenses", ".github",
    }
    files: list[tuple[str, str]] = []
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in skip_dirs]
        rel_dir = os.path.relpath(dp, ROOT)
        for f in fn:
            if f.endswith((".pyc", ".pdf", ".tmp", ".lnk", ".bat", ".ps1", ".deb", ".whl", ".exe", ".dll")) or f in (
                "requirements.txt", "README.md", "SURUM_HARITASI.md", "GEMINI.md", "AGENTS.md",
                ".gitignore", ".gitattributes", "CHANGELOG.md",
            ):
                continue
            rel = os.path.normpath(os.path.join(rel_dir, f)).replace("\\", "/")
            files.append((os.path.join(dp, f), rel))

    ocr_files: list[tuple[str, str, int]] = []
    ocr_linux_bin = os.path.join(ROOT, "vendor_ocr_linux", "bin", "tesseract")
    ocr_linux_lib = os.path.join(ROOT, "vendor_ocr_linux", "lib")
    ocr_tessdata = os.path.join(ROOT, "tessdata")
    if os.path.isfile(ocr_linux_bin):
        ocr_files.append((ocr_linux_bin, "ocr/bin/tesseract", 0o755))
    if os.path.isdir(ocr_linux_lib):
        for fn in sorted(os.listdir(ocr_linux_lib)):
            fp = os.path.join(ocr_linux_lib, fn)
            if os.path.isfile(fp):
                ocr_files.append((fp, f"ocr/lib/{fn}", 0o755))
    if os.path.isdir(ocr_tessdata):
        for fn in sorted(os.listdir(ocr_tessdata)):
            fp = os.path.join(ocr_tessdata, fn)
            if os.path.isfile(fp) and fn.lower().endswith(".traineddata"):
                ocr_files.append((fp, f"ocr/tessdata/{fn}", 0o644))

    vqt_root = os.path.join(ROOT, "vendor_pyqt5_linux")
    vqt_files: list[tuple[str, str, int]] = []
    vqt_symlinks: list[tuple[str, str]] = []
    if os.path.isdir(vqt_root):
        sym_json = os.path.join(vqt_root, "xcb_libs", "symlinks.json")
        if os.path.isfile(sym_json):
            with open(sym_json, "r", encoding="utf-8") as fh:
                smap = json.load(fh)
            for link_name, target_name in sorted(smap.items()):
                vqt_symlinks.append((f"vendor_qt/xcb_libs/{link_name}", target_name))
        for dp, dn, fn in os.walk(vqt_root):
            dn[:] = [d for d in dn if d != "__pycache__"]
            rel_d = os.path.relpath(dp, vqt_root)
            for f in sorted(fn):
                if f == "symlinks.json" or f.endswith((".pyc", ".pyi")):
                    continue
                fp = os.path.join(dp, f)
                rel_vqt = os.path.normpath(os.path.join("vendor_qt", rel_d, f)).replace("\\", "/")
                fmode = 0o755 if ".so" in f else 0o644
                vqt_files.append((fp, rel_vqt, fmode))

    total = (
        sum(os.path.getsize(p) for p, _ in files)
        + sum(os.path.getsize(p) for p, _, _ in ocr_files)
        + sum(os.path.getsize(p) for p, _, _ in vqt_files)
    )

    def payload(disk: str, rel: str) -> tuple[bytes, int]:
        with open(disk, "rb") as fh:
            data = fh.read()
        if rel.lower().endswith(TEXT_SUFFIXES) and not rel.startswith("vendor/"):
            data = lf(data.decode("utf-8")).encode("utf-8")
        mode = 0o755 if rel == "main.py" or ".so" in os.path.basename(rel) else 0o644
        return data, mode

    def data_builder(tf: tarfile.TarFile) -> None:
        dirs: set[str] = set()

        def ensure(d: str) -> None:
            parts = [p for p in d.strip("/").split("/") if p]
            for i in range(1, len(parts) + 1):
                p = "./" + "/".join(parts[:i])
                if p not in dirs:
                    dirs.add(p)
                    _add(tf, p, isdir=True)

        for disk, rel in files:
            arc = f"opt/{PKG}/{rel}"
            ensure(os.path.dirname(arc))
            data, mode = payload(disk, rel)
            _add(tf, "./" + arc, data, mode)
        for disk, ocr_rel, ocr_mode in ocr_files:
            arc = f"opt/{PKG}/{ocr_rel}"
            ensure(os.path.dirname(arc))
            with open(disk, "rb") as fh:
                _add(tf, "./" + arc, fh.read(), ocr_mode)
        for disk, vqt_rel, vqt_mode in vqt_files:
            arc = f"opt/{PKG}/{vqt_rel}"
            ensure(os.path.dirname(arc))
            with open(disk, "rb") as fh:
                raw_b = fh.read()
            if vqt_rel.endswith((".py", ".conf")):
                raw_b = lf(raw_b.decode("utf-8")).encode("utf-8")
            _add(tf, "./" + arc, raw_b, vqt_mode)
        for sym_rel, sym_target in vqt_symlinks:
            arc = f"opt/{PKG}/{sym_rel}"
            ensure(os.path.dirname(arc))
            _add(tf, "./" + arc, symlink_to=sym_target)
        import make_assets  # 512 px ana simgeden hicolor PNG boyutları
        for sz in make_assets.DEB_SIZES:
            arc = "usr/share/icons/hicolor/%dx%d/apps/tahtapdf.png" % (sz, sz)
            ensure(os.path.dirname(arc))
            _add(tf, "./" + arc, make_assets.png_bytes(sz), 0o644)
        for arc, text, mode in (
            ("usr/bin/tahtapdf", LAUNCHER, 0o755),
            ("usr/share/applications/tahtapdf.desktop", DESKTOP, 0o644),
            ("usr/share/icons/hicolor/scalable/apps/tahtapdf.svg", ICON, 0o644),
            (f"usr/share/doc/{PKG}/copyright", debian_copyright(), 0o644),
        ):
            ensure(os.path.dirname(arc))
            _add(tf, "./" + arc, text.encode("utf-8"), mode)
        notices_p = os.path.join(ROOT, "THIRD_PARTY_NOTICES.md")
        if os.path.isfile(notices_p):
            with open(notices_p, "rb") as fh:
                _add(tf, f"./usr/share/doc/{PKG}/THIRD_PARTY_NOTICES.md", fh.read().replace(b"\r\n", b"\n"), 0o644)
        lic_root = os.path.join(ROOT, "licenses")
        if os.path.isdir(lic_root):
            for dp, dn, fn in os.walk(lic_root):
                dn.sort()
                for f in sorted(fn):
                    rel_l = os.path.relpath(os.path.join(dp, f), lic_root).replace("\\", "/")
                    arc = f"usr/share/doc/{PKG}/licenses/{rel_l}"
                    ensure(os.path.dirname(arc))
                    with open(os.path.join(dp, f), "rb") as fh:
                        _add(tf, "./" + arc, fh.read().replace(b"\r\n", b"\n"), 0o644)

    def ctrl_builder(tf: tarfile.TarFile) -> None:
        _add(tf, "./control", control(total // 1024 + 1).encode("utf-8"), 0o644)
        _add(tf, "./postinst", POSTINST.encode("utf-8"), 0o755)
        _add(tf, "./postrm", POSTRM.encode("utf-8"), 0o755)

    deb = _ar([("debian-binary", b"2.0\n"),
               ("control.tar.gz", _tar_gz(ctrl_builder)),
               ("data.tar.gz", _tar_gz(data_builder))])
    out_dir = os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    for old in glob.glob(os.path.join(out_dir, f"{PKG}_*.deb")):
        os.remove(old)
    out = os.path.join(out_dir, f"{PKG}_{VERSION}_amd64.deb")
    with open(out, "wb") as fh:
        fh.write(deb)

    ver_dir = os.path.join(out_dir, "versiyon")
    os.makedirs(ver_dir, exist_ok=True)
    old_txt = os.path.join(ver_dir, "tahtapdf.txt")
    if os.path.isfile(old_txt):
        os.remove(old_txt)
    dl_url = f"https://{APP_WEBSITE}/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/"
    deb_url = f"{APP_REPO_URL}/releases/download/v{VERSION}/{PKG}_{VERSION}_amd64.deb"
    ver_json = {
        "app": "TahtaPDF",
        "latest_version": VERSION,
        "version": VERSION,
        "stable_version": "1.2.0",
        "contact_email": APP_EMAIL,
        "download_url": dl_url,
        "direct_deb_url": deb_url,
        "url": dl_url,
        "source_url": APP_REPO_URL,
        "packages": {
            "v1.2.0": {
                "size_mb": 52.8,
                "title": "TahtaPDF v1.2.0 Kararlı Sürüm (Çevrimdışı Kurulum)",
            },
            f"v{VERSION}": {
                "size_mb": round(len(deb) / 1e6, 1),
                "title": f"TahtaPDF v{VERSION} Tam Stüdyo (2 Sayfa + Türkçe OCR + Çoklu Biçim)",
                "deb_url": deb_url,
            },
        },
        "changelog": [
            "v1.3.4: Sol Sayfalar paneline belirgin Döndür menüsü (Bu Sayfa / Seçili Sayfalar / Tüm Sayfalar, 90°/180°), döndürme sonrası en-boy oranı düzeltmesi ve açılışta günde 1 kez sıfır-kasma otomatik güncelleme kontrolü eklendi",
            "v1.3.3: Siyah açılış ekranını kaldıran karşılama ekranı, Dosya menüsü (Yazdır dahil), Geri/İleri, tam lazy OCR, arka plan N+1 ön-hazırlama, sunum kenar dokunuşuyla sayfa çevirme, Spot Işığı, ani kapanma kurtarma, sayfa yer imi, boş tahta, kırpma ve koyu kağıt modu eklendi",
            "v1.3.2: Üst şeride kompakt altlı üstlü +/- yakınlaştırma bloğu, hızlı açılış optimizasyonu ve sunum modunda taşınabilir mini kapsül eklendi",
            "v1.3.1: 2 Sayfa Yan Yana (Çift Sayfa / Kitap Görünümü) ve İlk Sayfa Tek Kapak (1 | 2-3) eşleme desteği eklendi",
            "İnternetsiz Pardus ETAP 23 (GNOME) tahtalar için dış bağımlılık istemeyen %100 çevrimdışı .deb kurulum yapısı",
            "4K ve Full HD %125-%150 ekran ölçeklerinde çakışmayan 3 kademeli duyarlı üst şerit",
            "Açık sayfayı kesmeden yanına otomatik sığdıran, daraltılıp genişletilebilir Sayfalar menüsü ve hızlı önizleme önbelleği",
            "Sayfaya resim olarak basılmış karekodları (QR) ve web bağlantılarını dokunarak tarayıcıda açma",
            "EPUB, DjVu, JPEG, PNG, GIF, TIFF, WebP, CBZ, CBR çoklu biçim desteği ve çevrimdışı Türkçe OCR",
        ],
    }
    with open(os.path.join(ver_dir, "tahtapdf.json"), "w", encoding="utf-8", newline="\n") as jfh:
        json.dump(ver_json, jfh, ensure_ascii=False, indent=2)
        jfh.write("\n")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch-vendor", action="store_true",
                    help="Linux x86_64/cp311 PyMuPDF'i vendor/ içine aç (çevrimdışı paket için)")
    a = ap.parse_args()
    if a.fetch_vendor:
        fetch_vendor()
    if not os.path.isdir(os.path.join(ROOT, "vendor")):
        print("UYARI: vendor/ yok; paket PyMuPDF içermeyecek (--fetch-vendor kullanın).")
    print("Üretildi:", build())
