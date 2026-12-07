#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF v1.3 - Çevrimdışı Gömülü Tesseract OCR ve Türkçe Dil Paketi İndirici.

1. Resmî Debian 12 (bookworm, amd64 — Pardus 23.4 / 23.5 tabanı) depolarından
   `tesseract-ocr`, `libtesseract5`, `liblept5`, `libarchive13` ve ELF `DT_NEEDED`
   taramasıyla tespit edilen tüm yardımcı `.so` kütüphanelerini indirip
   `vendor_ocr_linux/bin/tesseract` ve `vendor_ocr_linux/lib/` altına çıkarır.
2. Resmî `tesseract-ocr/tessdata_fast` deposundan `tur.traineddata`,
   `eng.traineddata` ve `osd.traineddata` modellerini `tessdata/` altına indirir.
"""
from __future__ import annotations

import argparse
import bz2
import gzip
import io
import lzma
import os
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEBIAN_MIRROR = "https://deb.debian.org/debian"
PACKAGES_GZ_URL = f"{DEBIAN_MIRROR}/dists/bookworm/main/binary-amd64/Packages.gz"
TESSDATA_BASE_URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main"
TESSDATA_FILES = ("tur.traineddata", "eng.traineddata", "osd.traineddata")
UB_MANNHEIM_WIN64_URL = (
    "https://github.com/UB-Mannheim/tesseract/releases/download/"
    "v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
)
SEVENZIP_7ZR_URL = "https://www.7-zip.org/a/7zr.exe"
SEVENZIP_X64_URL = "https://www.7-zip.org/a/7z2409-x64.exe"

# Her Pardus 23.4 / 23.5 (Debian 12) + python3-pyqt5 kurulumunda %100 yerleşik bulunan temel sistem kütüphaneleri:
BASE_OS_SONAMES = {
    "linux-vdso.so.1",
    "ld-linux-x86-64.so.2",
    "libc.so.6",
    "libm.so.6",
    "libpthread.so.0",
    "libdl.so.2",
    "librt.so.1",
    "libresolv.so.2",
    "libgcc_s.so.1",
    "libstdc++.so.6",
    "libz.so.1",
    "libbz2.so.1.0",
    "liblzma.so.5",
    "libzstd.so.1",
    "liblz4.so.1",
    "libacl.so.1",
    "libexpat.so.1",
    "libselinux.so.1",
    "libpcre2-8.so.0",
    # python3-pyqt5 -> libqt5gui5 / libqt5core5a bağımlılıklarıyla her zaman kurulu olanlar:
    "libpng16.so.16",
    "libjpeg.so.62",
    "libfreetype.so.6",
    "libfontconfig.so.1",
    "libglib-2.0.so.0",
    "libharfbuzz.so.0",
    "libicuuc.so.72",
    "libicui18n.so.72",
    "libicudata.so.72",
    # Sistem TLS/kimlik katmanı (OS sertifika deposuyla uyum için sistemden alınır):
    "libssl.so.3",
    "libcrypto.so.3",
    "libgssapi_krb5.so.2",
    "libkrb5.so.3",
    "libk5crypto.so.3",
    "libcom_err.so.2",
    "libkrb5support.so.0",
    "libkeyutils.so.1",
}


def _http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "TahtaPDF-OCRFetch/1.3"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def elf_needed_sonames(data: bytes) -> list[str]:
    """ELF64 ikilisinin SHT_DYNAMIC (.dynamic) tablosundaki DT_NEEDED (d_tag=1) girdilerini döndürür."""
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
        if sh_type != 6:  # SHT_DYNAMIC
            continue
        if not (0 <= sh_link < len(sections)):
            continue
        _, str_off, str_size, _ = sections[sh_link]
        dynstr = data[str_off:str_off + str_size]
        pos = sh_offset
        end = min(len(data), sh_offset + sh_size)
        while pos + 16 <= end:
            d_tag, d_val = struct.unpack_from("<qQ", data, pos)
            pos += 16
            if d_tag == 0:  # DT_NULL
                break
            if d_tag == 1 and d_val < len(dynstr):  # DT_NEEDED
                nul = dynstr.find(b"\x00", d_val)
                s = dynstr[d_val:nul if nul != -1 else len(dynstr)].decode("ascii", errors="ignore")
                if s and s not in needed:
                    needed.append(s)
    return needed


def extract_deb_tar(deb_bytes: bytes) -> tarfile.TarFile:
    """Saf Python ile .deb (ar) içindeki data.tar.(xz|gz|bz2) arşivini açar."""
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


def _resolve_tar_member_bytes(tf: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    """Sembolik bağları (symlink) takip ederek gerçek dosya baytlarını döndürür."""
    by_norm = {}
    for m in tf.getmembers():
        by_norm[posixpath.normpath("/" + m.name.lstrip("./"))] = m

    cur = member
    for _ in range(12):
        if cur.issym() or cur.islnk():
            cur_dir = posixpath.dirname(posixpath.normpath("/" + cur.name.lstrip("./")))
            target = cur.linkname
            if not target.startswith("/"):
                target = posixpath.normpath(posixpath.join(cur_dir, target))
            else:
                target = posixpath.normpath(target)
            if target not in by_norm:
                raise KeyError(f"Symlink hedefi bulunamadı: {cur.name} -> {target}")
            cur = by_norm[target]
        else:
            fh = tf.extractfile(cur)
            if fh is None:
                raise RuntimeError(f"Tar üyesi okunamadı: {cur.name}")
            return fh.read()
    raise RuntimeError(f"Çok derin symlink zinciri: {member.name}")


def _parse_depends(dep_str: str) -> list[str]:
    out: list[str] = []
    if not dep_str:
        return out
    for part in dep_str.split(","):
        first_alt = part.split("|")[0].strip()
        pkg = re.split(r"[\s(:]", first_alt)[0].strip()
        if pkg and pkg not in out:
            out.append(pkg)
    return out


def load_bookworm_index() -> dict[str, dict]:
    print("Debian 12 (bookworm amd64) paket dizini indiriliyor...")
    raw = gzip.decompress(_http_get(PACKAGES_GZ_URL, timeout=90)).decode("utf-8", errors="replace")
    pkgs: dict[str, dict] = {}
    for block in raw.split("\n\n"):
        if not block.strip():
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
        if "Package" in info:
            pkgs[info["Package"]] = info
    print(f"  {len(pkgs)} paket kaydı yüklendi.")
    return pkgs


SONAME_PACKAGE_HINTS = {
    "libbrotlidec.so.1": "libbrotli1",
    "libbrotlicommon.so.1": "libbrotli1",
    "liblber-2.5.so.0": "libldap-2.5-0",
    "libldap-2.5.so.0": "libldap-2.5-0",
    "libsasl2.so.2": "libsasl2-2",
    "libp11-kit.so.0": "libp11-kit0",
    "libLerc.so.4": "liblerc4",
    "libhogweed.so.6": "libhogweed6",
    "libgnutls.so.30": "libgnutls30",
    "libgmp.so.10": "libgmp10",
    "libtasn1.so.6": "libtasn1-6",
    "libunistring.so.2": "libunistring2",
    "libffi.so.8": "libffi8",
}


def _guess_pkg_for_soname(soname: str, candidate_pkgs: list[str], all_pkgs: dict[str, dict]) -> str | None:
    """SONAME için önce ipucu tablosunda, sonra bağımlılık adaylarında, sonra Debian kurallarında eşleşme arar."""
    if soname in SONAME_PACKAGE_HINTS and SONAME_PACKAGE_HINTS[soname] in all_pkgs:
        return SONAME_PACKAGE_HINTS[soname]

    m = re.match(r"^([A-Za-z0-9_+.-]+?)\.so(?:\.(.+))?$", soname)
    if not m:
        return None
    stem = m.group(1).lower().replace("_", "-")
    ver = (m.group(2) or "").split(".")[0]

    # 1) Aday paket listesinde eşleşme (çift yönlü kök kontrolü: libbrotlidec <-> libbrotli1)
    for p in candidate_pkgs:
        pl = p.lower()
        p_root = re.sub(r"[-0-9.]+$", "", pl)
        if pl in (f"{stem}{ver}", f"{stem}-{ver}") or pl.startswith(stem) or (len(p_root) >= 6 and stem.startswith(p_root)):
            if p in all_pkgs:
                return p

    # 2) Doğrudan Debian adlandırma kuralları
    direct = [
        f"{stem}{ver}",
        f"{stem}-{ver}",
        stem,
    ]
    for d in direct:
        if d in all_pkgs:
            return d

    # 3) Başlangıç eşleşmesi
    for p in all_pkgs:
        pl = p.lower()
        if pl.startswith(stem) and not pl.endswith(("-dev", "-dbg", "-doc", "-bin", "-tools", "-data")):
            if ver and ver in pl:
                return p
    return None


def fetch_linux_ocr() -> None:
    pkgs = load_bookworm_index()
    out_root = os.path.join(ROOT, "vendor_ocr_linux")
    bin_dir = os.path.join(out_root, "bin")
    lib_dir = os.path.join(out_root, "lib")
    if os.path.isdir(out_root):
        shutil.rmtree(out_root)
    os.makedirs(bin_dir, exist_ok=True)
    os.makedirs(lib_dir, exist_ok=True)

    deb_cache: dict[str, tarfile.TarFile] = {}
    candidate_deps: list[str] = []

    def get_pkg_tar(pkg_name: str) -> tarfile.TarFile:
        if pkg_name not in deb_cache:
            info = pkgs[pkg_name]
            url = f"{DEBIAN_MIRROR}/{info['Filename']}"
            print(f"  indiriliyor: {pkg_name} ({info.get('Version')})...")
            tf = extract_deb_tar(_http_get(url, timeout=90))
            deb_cache[pkg_name] = tf
            for dep in _parse_depends(info.get("Depends", "")):
                if dep not in candidate_deps:
                    candidate_deps.append(dep)
        return deb_cache[pkg_name]

    # 1) Ana tesseract ikilisi
    tess_tf = get_pkg_tar("tesseract-ocr")
    tess_member = None
    for m in tess_tf.getmembers():
        norm = posixpath.normpath("/" + m.name.lstrip("./"))
        if norm == "/usr/bin/tesseract":
            tess_member = m
            break
    if tess_member is None:
        raise RuntimeError("tesseract-ocr paketinde /usr/bin/tesseract bulunamadı!")

    tess_bytes = _resolve_tar_member_bytes(tess_tf, tess_member)
    tess_out = os.path.join(bin_dir, "tesseract")
    with open(tess_out, "wb") as fh:
        fh.write(tess_bytes)

    # 2) Özyinelemeli ELF DT_NEEDED çözümleme (sıfır eksik .so garantisi)
    queue: list[str] = [s for s in elf_needed_sonames(tess_bytes) if s not in BASE_OS_SONAMES]
    resolved_sonames: set[str] = set()

    # Çekirdek kütüphaneleri aday listesinin başına ekle
    for seed in ("libtesseract5", "liblept5", "libarchive13", "libgomp1", "libtiff6", "libcurl4"):
        if seed in pkgs and seed not in candidate_deps:
            candidate_deps.insert(0, seed)

    while queue:
        soname = queue.pop(0)
        if soname in resolved_sonames or soname in BASE_OS_SONAMES:
            continue

        # Halihazırda indirilmiş tar arşivlerinde bu SONAME var mı?
        found_bytes = None
        for cached_pkg, tf in list(deb_cache.items()):
            for m in tf.getmembers():
                if posixpath.basename(m.name) == soname and "/lib/" in ("/" + m.name):
                    found_bytes = _resolve_tar_member_bytes(tf, m)
                    break
            if found_bytes is not None:
                break

        if found_bytes is None:
            pkg_name = _guess_pkg_for_soname(soname, candidate_deps, pkgs)
            if not pkg_name:
                raise RuntimeError(f"Debian 12 deposunda SONAME için paket bulunamadı: {soname}")
            tf = get_pkg_tar(pkg_name)
            for m in tf.getmembers():
                if posixpath.basename(m.name) == soname and "/lib/" in ("/" + m.name):
                    found_bytes = _resolve_tar_member_bytes(tf, m)
                    break
            if found_bytes is None:
                # Aday bağımlılıkları tara
                for dep in list(candidate_deps):
                    if dep not in pkgs or dep in deb_cache:
                        continue
                    if soname.split(".so")[0].replace("_", "-").lstrip("lib") in dep:
                        tf2 = get_pkg_tar(dep)
                        for m in tf2.getmembers():
                            if posixpath.basename(m.name) == soname and "/lib/" in ("/" + m.name):
                                found_bytes = _resolve_tar_member_bytes(tf2, m)
                                break
                    if found_bytes is not None:
                        break

        if found_bytes is None:
            raise RuntimeError(f"İndirilen paketlerin hiçbirinde {soname} bulunamadı!")

        out_so = os.path.join(lib_dir, soname)
        with open(out_so, "wb") as fh:
            fh.write(found_bytes)
        resolved_sonames.add(soname)

        for sub_so in elf_needed_sonames(found_bytes):
            if sub_so not in BASE_OS_SONAMES and sub_so not in resolved_sonames and sub_so not in queue:
                queue.append(sub_so)

    # 3) Son doğrulama: tüm DT_NEEDED girdileri ya BASE_OS_SONAMES ya da lib_dir içinde olmalı
    present = set(os.listdir(lib_dir))
    for check_path in [tess_out] + [os.path.join(lib_dir, f) for f in sorted(present)]:
        data = open(check_path, "rb").read()
        for req_so in elf_needed_sonames(data):
            if req_so not in present and req_so not in BASE_OS_SONAMES:
                raise RuntimeError(f"Eksik bağımlılık: {os.path.basename(check_path)} -> {req_so}")

    total_mb = (
        os.path.getsize(tess_out) + sum(os.path.getsize(os.path.join(lib_dir, f)) for f in present)
    ) / (1024 * 1024)
    print(f"Linux OCR hazır: bin/tesseract + {len(present)} .so ({total_mb:.2f} MB)")
    print("  .so listesi:", ", ".join(sorted(present)))


def fetch_tessdata() -> None:
    td_dir = os.path.join(ROOT, "tessdata")
    os.makedirs(td_dir, exist_ok=True)
    for fname in TESSDATA_FILES:
        dst = os.path.join(td_dir, fname)
        if os.path.isfile(dst) and os.path.getsize(dst) > 500_000:
            print(f"  mevcut tessdata korundu: {fname} ({os.path.getsize(dst) / (1024*1024):.2f} MB)")
            continue
        url = f"{TESSDATA_BASE_URL}/{fname}"
        print(f"  tessdata indiriliyor: {fname}...")
        data = _http_get(url, timeout=120)
        if len(data) < 500_000:
            raise RuntimeError(f"{fname} beklenenden küçük ({len(data)} bayt)")
        with open(dst, "wb") as fh:
            fh.write(data)
        print(f"  kaydedildi: {fname} ({len(data) / (1024*1024):.2f} MB)")


def fetch_windows_ocr() -> None:
    """Resmî UB-Mannheim Windows x64 paketinden tesseract.exe + DLL setini UAC gerektirmeden vendor_ocr_win/ içine çıkarır."""
    win_dir = os.path.join(ROOT, "vendor_ocr_win")
    tess_exe = os.path.join(win_dir, "tesseract.exe")
    if os.path.isfile(tess_exe):
        print(f"  mevcut vendor_ocr_win korundu: {tess_exe}")
        return

    tmp = tempfile.mkdtemp(prefix="tahtapdf_win_ocr_")
    try:
        seven_exe = shutil.which("7z")
        if not seven_exe:
            print("  taşınabilir 7-Zip çıkarıcı hazırlanıyor...")
            p7zr = os.path.join(tmp, "7zr.exe")
            p7z_sfx = os.path.join(tmp, "7z_x64.exe")
            p7z_dir = os.path.join(tmp, "7z_bin")
            os.makedirs(p7z_dir, exist_ok=True)
            with open(p7zr, "wb") as fh:
                fh.write(_http_get(SEVENZIP_7ZR_URL, timeout=60))
            with open(p7z_sfx, "wb") as fh:
                fh.write(_http_get(SEVENZIP_X64_URL, timeout=60))
            subprocess.check_call([p7zr, "x", "-y", f"-o{p7z_dir}", p7z_sfx], stdout=subprocess.DEVNULL)
            seven_exe = os.path.join(p7z_dir, "7z.exe")
            if not os.path.isfile(seven_exe):
                raise RuntimeError("7z.exe çıkarılamadı")

        print("  UB-Mannheim Tesseract Windows x64 paketi indiriliyor...")
        setup_exe = os.path.join(tmp, "tesseract-setup.exe")
        with open(setup_exe, "wb") as fh:
            fh.write(_http_get(UB_MANNHEIM_WIN64_URL, timeout=180))

        ext_dir = os.path.join(tmp, "extracted")
        os.makedirs(ext_dir, exist_ok=True)
        subprocess.check_call([seven_exe, "x", "-y", f"-o{ext_dir}", setup_exe], stdout=subprocess.DEVNULL)

        if os.path.isdir(win_dir):
            shutil.rmtree(win_dir)
        os.makedirs(win_dir, exist_ok=True)

        copied_dlls = 0
        for dp, dn, fn in os.walk(ext_dir):
            dn[:] = [d for d in dn if not d.startswith("$")]
            for f in fn:
                fl = f.lower()
                if fl == "tesseract.exe" or fl.endswith(".dll"):
                    src_f = os.path.join(dp, f)
                    dst_f = os.path.join(win_dir, f)
                    if not os.path.exists(dst_f):
                        shutil.copy2(src_f, dst_f)
                        if fl.endswith(".dll"):
                            copied_dlls += 1

        if not os.path.isfile(tess_exe):
            raise RuntimeError("vendor_ocr_win/tesseract.exe oluşturulamadı!")
        print(f"Windows OCR hazır: vendor_ocr_win/tesseract.exe + {copied_dlls} DLL")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-linux", action="store_true")
    ap.add_argument("--skip-tessdata", action="store_true")
    ap.add_argument("--windows", action="store_true", help="Windows taşınabilir tesseract.exe + DLL indir")
    args = ap.parse_args()
    if not args.skip_linux:
        fetch_linux_ocr()
    if not args.skip_tessdata:
        fetch_tessdata()
    if args.windows:
        fetch_windows_ocr()


if __name__ == "__main__":
    main()
