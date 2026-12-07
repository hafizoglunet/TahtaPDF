# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Pardus / ETAP 23 Masaüstü Kısayolu ve Varsayılan PDF Okuyucu Entegrasyonu.

Linux (Pardus / Debian / ETAP 23 GNOME/XFCE) üzerinde aktif çalışır;
Windows üzerinde güvenli bilgi modunda (sistem ayarlarına dokunmadan) çalışır.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from typing import Optional, Tuple

DESKTOP_ID = "tahtapdf.desktop"
SYSTEM_DESKTOP_PATH = "/usr/share/applications/tahtapdf.desktop"
PDF_MIME = "application/pdf"

DESKTOP_ENTRY_FALLBACK = """[Desktop Entry]
Version=1.0
Type=Application
Name=TahtaPDF
GenericName=Etkileşimli Tahta PDF Sunum Uygulaması
Comment=MEB Etkileşimli Tahtalar ve Pardus ETAP 23 için hızlı PDF okuyucu ve kalem aracı
Exec=/usr/bin/tahtapdf %f
TryExec=/usr/bin/tahtapdf
Icon=tahtapdf
Terminal=false
StartupNotify=true
StartupWMClass=tahtapdf
Categories=Education;Office;Viewer;Presentation;
MimeType=application/pdf;application/epub+zip;application/vnd.ms-xpsdocument;application/x-fictionbook+xml;image/vnd.djvu;application/vnd.comicbook+zip;application/vnd.comicbook-rar;image/jpeg;image/png;image/gif;image/tiff;image/webp;
"""


def is_linux_platform(platform_override: Optional[str] = None) -> bool:
    plat = (platform_override if platform_override is not None else sys.platform).lower()
    return plat.startswith("linux")


def _resolve_home(home_dir: Optional[str] = None) -> str:
    if home_dir:
        return os.path.abspath(home_dir)
    return os.path.expanduser("~")


def _parse_xdg_user_dirs(home: str) -> Optional[str]:
    cfg_path = os.path.join(home, ".config", "user-dirs.dirs")
    if not os.path.isfile(cfg_path):
        return None
    try:
        with open(cfg_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        m = re.search(r'^\s*XDG_DESKTOP_DIR\s*=\s*"([^"]+)"', content, re.MULTILINE)
        if not m:
            return None
        raw = m.group(1).replace("$HOME", home).replace("${HOME}", home)
        cand = os.path.normpath(raw)
        if os.path.abspath(cand) != os.path.abspath(home):
            return cand
    except Exception:
        pass
    return None


def get_user_desktop_dir(
    home_dir: Optional[str] = None,
    platform_override: Optional[str] = None,
) -> str:
    """Aktif kullanıcının masaüstü dizinini (~/Masaüstü veya ~/Desktop) döndürür."""
    home = _resolve_home(home_dir)
    if not is_linux_platform(platform_override):
        return os.path.join(home, "Desktop")

    # 1) Gerçek kullanıcı oturumunda xdg-user-dir DESKTOP
    if home_dir is None and shutil.which("xdg-user-dir"):
        try:
            proc = subprocess.run(
                ["xdg-user-dir", "DESKTOP"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
            out = proc.stdout.decode("utf-8", errors="ignore").strip()
            if out and os.path.abspath(out) != os.path.abspath(home) and os.path.isdir(out):
                return out
        except Exception:
            pass

    # 2) ~/.config/user-dirs.dirs
    parsed = _parse_xdg_user_dirs(home)
    if parsed and os.path.isdir(parsed):
        return parsed

    # 3) Mevcut klasörler: önce Pardus 'Masaüstü', sonra 'Desktop'
    masaustu = os.path.join(home, "Masaüstü")
    desktop = os.path.join(home, "Desktop")
    if os.path.isdir(masaustu):
        return masaustu
    if os.path.isdir(desktop):
        return desktop
    if parsed:
        return parsed
    return masaustu


def has_desktop_shortcut(
    home_dir: Optional[str] = None,
    platform_override: Optional[str] = None,
) -> bool:
    """Kullanıcının masaüstünde tahtapdf.desktop kısayolu olup olmadığını kontrol eder."""
    if not is_linux_platform(platform_override):
        return False
    home = _resolve_home(home_dir)
    candidates = [
        os.path.join(get_user_desktop_dir(home_dir=home_dir, platform_override=platform_override), DESKTOP_ID),
        os.path.join(home, "Masaüstü", DESKTOP_ID),
        os.path.join(home, "Desktop", DESKTOP_ID),
    ]
    return any(os.path.isfile(p) for p in candidates)


def create_desktop_shortcut(
    home_dir: Optional[str] = None,
    platform_override: Optional[str] = None,
    source_desktop_file: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Aktif kullanıcının ~/Masaüstü (veya ~/Desktop) klasörüne tahtapdf.desktop kopyalar,
    0o755 izin ve ETAP 23 GNOME için 'gio set ... metadata::trusted true' uygular.
    """
    if not is_linux_platform(platform_override):
        return (
            False,
            "Masaüstü .desktop kısayolu Pardus / Linux ETAP ortamında aktiftir (Windows bilgi modu).",
        )

    desk_dir = get_user_desktop_dir(home_dir=home_dir, platform_override=platform_override)
    try:
        os.makedirs(desk_dir, exist_ok=True)
        dst = os.path.join(desk_dir, DESKTOP_ID)
        src = source_desktop_file or SYSTEM_DESKTOP_PATH
        if src and os.path.isfile(src):
            shutil.copyfile(src, dst)
        else:
            with open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write(DESKTOP_ENTRY_FALLBACK)
        os.chmod(dst, 0o755)
    except Exception as exc:
        return False, "Masaüstü kısayolu oluşturulamadı: {}".format(exc)

    # ETAP 23 GNOME 'Güvenilmeyen başlatıcı' kilidini kaldır (hata verirse sessizce geç)
    if home_dir is None and shutil.which("gio"):
        try:
            subprocess.run(
                ["gio", "set", dst, "metadata::trusted", "true"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
        except Exception:
            pass

    return True, dst


def _update_mimeapps_content(existing_text: str) -> str:
    """mimeapps.list metninde [Default Applications] ve [Added Associations] bölümlerini günceller."""
    lines = existing_text.splitlines()
    sections: list[tuple[str, list[str]]] = []
    cur_header = ""
    cur_body: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            sections.append((cur_header, cur_body))
            cur_header = stripped
            cur_body = []
        else:
            cur_body.append(line)
    sections.append((cur_header, cur_body))

    def _upsert_section(target_header: str, replace_whole: bool) -> None:
        key_prefix = PDF_MIME + "="
        for header, body in sections:
            if header == target_header:
                found = False
                new_body: list[str] = []
                for ln in body:
                    if ln.strip().startswith(key_prefix):
                        found = True
                        if replace_whole:
                            new_body.append(f"{PDF_MIME}={DESKTOP_ID};")
                        else:
                            rhs = ln.strip()[len(key_prefix):]
                            parts = [p.strip() for p in rhs.split(";") if p.strip() and p.strip() != DESKTOP_ID]
                            merged = ";".join([DESKTOP_ID] + parts) + ";"
                            new_body.append(f"{PDF_MIME}={merged}")
                    else:
                        new_body.append(ln)
                if not found:
                    # Sondaki boş satırlardan önce ekle
                    while new_body and not new_body[-1].strip():
                        new_body.pop()
                    new_body.append(f"{PDF_MIME}={DESKTOP_ID};")
                    new_body.append("")
                body[:] = new_body
                return
        sections.append((target_header, [f"{PDF_MIME}={DESKTOP_ID};", ""]))

    _upsert_section("[Default Applications]", replace_whole=True)
    _upsert_section("[Added Associations]", replace_whole=False)

    out_lines: list[str] = []
    for header, body in sections:
        if header:
            out_lines.append(header)
        out_lines.extend(body)
    text_out = "\n".join(out_lines).strip() + "\n"
    return text_out


def is_default_pdf_reader(
    home_dir: Optional[str] = None,
    platform_override: Optional[str] = None,
) -> bool:
    """TahtaPDF'in aktif kullanıcı için varsayılan PDF okuyucu olup olmadığını döndürür."""
    if not is_linux_platform(platform_override):
        return False

    home = _resolve_home(home_dir)
    mimeapps = os.path.join(home, ".config", "mimeapps.list")
    if os.path.isfile(mimeapps):
        try:
            with open(mimeapps, "r", encoding="utf-8", errors="ignore") as f:
                in_default = False
                for raw in f:
                    s = raw.strip()
                    if s.startswith("[") and s.endswith("]"):
                        in_default = (s == "[Default Applications]")
                        continue
                    if in_default and s.startswith(PDF_MIME + "="):
                        rhs = s[len(PDF_MIME) + 1:].strip()
                        first = rhs.split(";")[0].strip()
                        return first == DESKTOP_ID
        except Exception:
            pass

    if home_dir is None and shutil.which("xdg-mime"):
        try:
            proc = subprocess.run(
                ["xdg-mime", "query", "default", PDF_MIME],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
            out = proc.stdout.decode("utf-8", errors="ignore").strip()
            if out == DESKTOP_ID:
                return True
        except Exception:
            pass

    return False


def set_as_default_pdf_reader(
    home_dir: Optional[str] = None,
    platform_override: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    xdg-mime default tahtapdf.desktop application/pdf çalıştırır ve
    ~/.config/mimeapps.list ([Default Applications] & [Added Associations]) dosyasını günceller.
    """
    if not is_linux_platform(platform_override):
        return (
            False,
            "Varsayılan PDF okuyucu ayarı Pardus / Linux ETAP ortamında aktiftir (Windows bilgi modu).",
        )

    home = _resolve_home(home_dir)
    cfg_dir = os.path.join(home, ".config")
    mimeapps = os.path.join(cfg_dir, "mimeapps.list")
    try:
        os.makedirs(cfg_dir, exist_ok=True)
        existing = ""
        if os.path.isfile(mimeapps):
            with open(mimeapps, "r", encoding="utf-8", errors="ignore") as f:
                existing = f.read()
        updated = _update_mimeapps_content(existing)
        with open(mimeapps, "w", encoding="utf-8", newline="\n") as f:
            f.write(updated)
    except Exception as exc:
        return False, "mimeapps.list güncellenemedi: {}".format(exc)

    if home_dir is None and shutil.which("xdg-mime"):
        try:
            subprocess.run(
                ["xdg-mime", "default", DESKTOP_ID, PDF_MIME],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=4,
                check=False,
            )
        except Exception:
            pass

    if shutil.which("update-desktop-database") and home_dir is None:
        local_apps = os.path.join(home, ".local", "share", "applications")
        if os.path.isdir(local_apps):
            try:
                subprocess.run(
                    ["update-desktop-database", local_apps],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                    check=False,
                )
            except Exception:
                pass

    return True, "TahtaPDF varsayılan PDF okuyucu olarak ayarlandı."
