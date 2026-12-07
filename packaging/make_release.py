#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Yayın Paketleyici (GitHub Releases ve hafizoglu.net için).

`dist/yayin/` altına şunları üretir:
  - tahtapdf_<sürüm>_amd64.deb            (packaging/build_deb.py çıktısının kopyası)
  - tahtapdf-<sürüm>-kaynak.tar.gz / .zip (Git deposuna girecek dosyaların birebir kaynak arşivi;
                                           .gitignore kurallarıyla gömülü ikililer ve kişisel dosyalar hariç)
  - tahtapdf.json                         (https://www.hafizoglu.net/versiyon/ için güncelleme dosyası)
  - THIRD_PARTY_NOTICES.md                (üçüncü taraf lisans envanteri)
  - SHA256SUMS.txt                        (tüm yayın dosyalarının SHA-256 özetleri)

Kullanım:
    python packaging/build_deb.py
    python packaging/make_release.py
"""
from __future__ import annotations

import fnmatch
import gzip
import hashlib
import io
import os
import shutil
import sys
import tarfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core import APP_VERSION  # noqa: E402

PKG = "tahtapdf"
TEXT_EXT = (".py", ".md", ".txt", ".json", ".desktop", ".sh", ".cfg", ".svg", ".gitignore", ".gitattributes")


def load_ignore_rules() -> tuple[set[str], list[str]]:
    dirs: set[str] = set()
    globs: list[str] = []
    gi = os.path.join(ROOT, ".gitignore")
    with open(gi, "r", encoding="utf-8") as fh:
        for raw in fh:
            ln = raw.strip()
            if not ln or ln.startswith("#"):
                continue
            if ln.endswith("/"):
                dirs.add(ln.rstrip("/"))
            else:
                globs.append(ln)
    return dirs, globs


def source_files() -> list[tuple[str, str]]:
    """(disk_yolu, arşiv_içi_göreli_yol) listesi; .gitignore kurallarına uyar."""
    ign_dirs, ign_globs = load_ignore_rules()
    out: list[tuple[str, str]] = []
    for dp, dn, fn in os.walk(ROOT):
        rel_dir = os.path.relpath(dp, ROOT).replace("\\", "/")
        keep = []
        for d in sorted(dn):
            if d in ign_dirs or d == ".git" or any(fnmatch.fnmatch(d, g) for g in ign_globs):
                continue
            keep.append(d)
        dn[:] = keep
        for f in sorted(fn):
            if any(fnmatch.fnmatch(f, g) for g in ign_globs):
                continue
            rel = f if rel_dir == "." else f"{rel_dir}/{f}"
            out.append((os.path.join(dp, f), rel))
    return out


def _payload(path: str, rel: str) -> bytes:
    with open(path, "rb") as fh:
        data = fh.read()
    low = rel.lower()
    if low.endswith(TEXT_EXT) or os.path.basename(low) in ("license",):
        if not low.endswith((".bat", ".ps1")):
            data = data.replace(b"\r\n", b"\n")
    return data


def build_source_archives(out_dir: str) -> list[str]:
    files = source_files()
    prefix = f"{PKG}-{APP_VERSION}"
    tgz = os.path.join(out_dir, f"{prefix}-kaynak.tar.gz")
    zpath = os.path.join(out_dir, f"{prefix}-kaynak.zip")
    mtime = int(time.time())

    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf:
            for disk, rel in files:
                data = _payload(disk, rel)
                ti = tarfile.TarInfo(f"{prefix}/{rel}")
                ti.size = len(data)
                ti.mtime = mtime
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = "root"
                ti.mode = 0o755 if rel.endswith(".py") and rel.startswith(("packaging/", "main.py")) else 0o644
                tf.addfile(ti, io.BytesIO(data))
    with open(tgz, "wb") as fh:
        fh.write(buf.getvalue())

    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for disk, rel in files:
            zf.writestr(f"{prefix}/{rel}", _payload(disk, rel))

    return [tgz, zpath]


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    dist = os.path.join(ROOT, "dist")
    deb = os.path.join(dist, f"{PKG}_{APP_VERSION}_amd64.deb")
    if not os.path.isfile(deb):
        raise SystemExit(f"Önce paketi derleyin: python packaging/build_deb.py  (bulunamadı: {deb})")
    out_dir = os.path.join(dist, "yayin")
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)

    produced = [shutil.copy2(deb, out_dir)]
    produced += build_source_archives(out_dir)
    ver_json = os.path.join(dist, "versiyon", "tahtapdf.json")
    if os.path.isfile(ver_json):
        produced.append(shutil.copy2(ver_json, out_dir))
    produced.append(shutil.copy2(os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), out_dir))

    sums_path = os.path.join(out_dir, "SHA256SUMS.txt")
    with open(sums_path, "w", encoding="utf-8", newline="\n") as fh:
        for p in sorted(produced):
            fh.write(f"{sha256_of(p)}  {os.path.basename(p)}\n")

    print(f"Yayın klasörü: {out_dir}")
    for p in sorted(produced + [sums_path]):
        print(f"  {os.path.basename(p):<40} {os.path.getsize(p) / 1e6:8.2f} MB")
    print(f"  Kaynak arşivindeki dosya sayısı: {len(source_files())}")


if __name__ == "__main__":
    main()
