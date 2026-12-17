# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""dist/*.deb doğrulayıcı: ar yapısı, LF satır sonları, root sahipliği, izinler, mimari, vendor içeriği."""
from __future__ import annotations

import glob
import gzip
import io
import os
import sys
import tarfile

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
debs = glob.glob(os.path.join(root, "dist", "*.deb"))
assert debs, "dist/ içinde .deb yok"
data = open(debs[0], "rb").read()
assert data.startswith(b"!<arch>\n")
pos, members = 8, {}
while pos < len(data):
    hdr = data[pos:pos + 60]
    name = hdr[:16].decode().strip().rstrip("/")
    size = int(hdr[48:58])
    members[name] = data[pos + 60:pos + 60 + size]
    pos += 60 + size + (size % 2)
assert list(members)[:3] == ["debian-binary", "control.tar.gz", "data.tar.gz"], list(members)
assert members["debian-binary"] == b"2.0\n"


def tar(name):
    return tarfile.open(fileobj=io.BytesIO(gzip.decompress(members[name])), mode="r:")


ctl = tar("control.tar.gz")
control = ctl.extractfile("./control").read().decode()
_forbidden_mod = "qt" + "svg"
assert "Architecture: amd64" in control, control
assert "Depends: python3 (>= 3.10)\n" in control, control
assert "python3-pyqt5" not in control.lower(), control
assert "Recommends:" not in control and "Suggests:" not in control, control
_depends_lines = [ln for ln in control.splitlines() if ln.startswith("Depends:")]
assert len(_depends_lines) == 1 and _forbidden_mod not in _depends_lines[0].lower(), _depends_lines
assert _forbidden_mod not in control.lower(), control
for m in ctl.getmembers():
    assert (m.uid, m.gid, m.uname, m.gname) == (0, 0, "root", "root"), m.name
    assert b"\r" not in ctl.extractfile(m).read(), "CR bulundu: " + m.name
assert ctl.getmember("./postinst").mode == 0o755 and ctl.getmember("./postrm").mode == 0o755
postinst_txt = ctl.extractfile("./postinst").read().decode("utf-8")
postrm_txt = ctl.extractfile("./postrm").read().decode("utf-8")
assert "Masaüstü" in postinst_txt and "/etc/skel/Masaüstü" in postinst_txt, postinst_txt
assert "metadata::trusted" in postinst_txt and "chmod 0755" in postinst_txt, postinst_txt
assert "Masaüstü" in postrm_txt, postrm_txt

d = tar("data.tar.gz")
names = d.getnames()
for m in d.getmembers():
    assert (m.uid, m.gid, m.uname, m.gname) == (0, 0, "root", "root"), m.name
    if m.isdir():
        assert m.mode == 0o755, m.name
for n in ("./usr/bin/tahtapdf", "./usr/share/applications/tahtapdf.desktop", "./opt/tahtapdf/main.py"):
    m = d.getmember(n)
    assert b"\r" not in d.extractfile(m).read(), "CR: " + n
for n in names:
    if n.endswith(".py") and "/vendor/" not in n and "/vendor_qt/" not in n:
        _py_txt = d.extractfile(n).read().decode("utf-8")
        assert _forbidden_mod not in _py_txt.lower(), "Pakette yasaklı modül referansı: " + n
assert not any(_forbidden_mod in n.lower() for n in names), "Pakette yasaklı svg dosyası var"
# Gömülü PyQt5 + ETAP 23 GNOME XCB köprü kütüphaneleri doğrulaması
for req_vqt in (
    "./opt/tahtapdf/vendor_qt/PyQt5/QtCore.abi3.so",
    "./opt/tahtapdf/vendor_qt/PyQt5/QtGui.abi3.so",
    "./opt/tahtapdf/vendor_qt/PyQt5/QtWidgets.abi3.so",
    "./opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/libQt5Core.so.5",
    "./opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/libQt5Gui.so.5",
    "./opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/libQt5Widgets.so.5",
    "./opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/libQt5XcbQpa.so.5",
    "./opt/tahtapdf/vendor_qt/PyQt5/Qt5/plugins/platforms/libqxcb.so",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-icccm.so.4",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-image.so.0",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-keysyms.so.1",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-render-util.so.0",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-xinerama.so.0",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-xkb.so.1",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxkbcommon-x11.so.0",
    "./opt/tahtapdf/vendor_qt/xcb_libs/libxcb-cursor.so.0",
):
    assert req_vqt in names, f"Eksik vendor_qt bileşeni: {req_vqt}"
assert d.getmember("./usr/bin/tahtapdf").mode == 0o755
assert any(n.startswith("./opt/tahtapdf/vendor/") for n in names), "vendor yok"
assert any(n.startswith(("./opt/tahtapdf/vendor/fitz/", "./opt/tahtapdf/vendor/pymupdf/")) for n in names)
so = [n for n in names if "/vendor/" in n and ".so" in os.path.basename(n)]
assert so, "Linux .so dosyaları yok"
assert not any(n.endswith((".pyd", ".dll", ".exe")) for n in names), "Windows ikilisi pakete girmiş"
# Gömülü Pardus 23 çevrimdışı Tesseract OCR + Türkçe dil modeli doğrulaması
tess_bin_arc = "./opt/tahtapdf/ocr/bin/tesseract"
assert tess_bin_arc in names, "Gömülü tesseract ikilisi pakette yok!"
assert d.getmember(tess_bin_arc).mode == 0o755
tess_hdr = d.extractfile(tess_bin_arc).read(16)
assert tess_hdr[:6] == b"\x7fELF\x02\x01", "tesseract geçerli Linux x86_64 ELF64 ikilisi değil!"
ocr_sos = [n for n in names if n.startswith("./opt/tahtapdf/ocr/lib/") and ".so" in os.path.basename(n)]
assert len(ocr_sos) >= 25, f"OCR .so kütüphaneleri eksik: {len(ocr_sos)}"
for req_ocr_so in ("libtesseract.so.5", "liblept.so.5", "libarchive.so.13"):
    assert f"./opt/tahtapdf/ocr/lib/{req_ocr_so}" in names, req_ocr_so
for req_td in ("tur.traineddata", "eng.traineddata", "osd.traineddata"):
    td_arc = f"./opt/tahtapdf/ocr/tessdata/{req_td}"
    assert td_arc in names, f"Eksik dil modeli: {req_td}"
assert d.getmember("./opt/tahtapdf/ocr/tessdata/tur.traineddata").size > 3_000_000
import struct
PNG = b"\x89PNG\r\n\x1a\n"
for sz in (48, 64, 128, 256, 512):
    data_ = d.extractfile("./usr/share/icons/hicolor/%dx%d/apps/tahtapdf.png" % (sz, sz)).read()
    assert data_[:8] == PNG, sz
    assert struct.unpack(">II", data_[16:24]) == (sz, sz), sz
assert "./usr/share/icons/hicolor/scalable/apps/tahtapdf.svg" in names
desk = d.extractfile("./usr/share/applications/tahtapdf.desktop").read().decode()
assert "StartupWMClass=tahtapdf" in desk and "Icon=tahtapdf" in desk and "MimeType=application/pdf;" in desk, desk
assert "application/epub+zip;" in desk and "application/vnd.comicbook+zip;" in desk and "image/webp;" in desk, desk
assert not any(n.endswith((".lnk", ".bat", ".ps1", ".deb", ".whl")) for n in names), "Windows/arşiv dosyaları pakete girmiş"
assert "./opt/tahtapdf/ui/pen_popup.py" in names and "./opt/tahtapdf/core/ink_store.py" in names
for mod in ("core/recent_and_usb.py", "core/updater.py", "core/ocr_patch_engine.py",
            "core/system_integration.py", "core/qr_link_helper.py", "core/format_loader.py",
            "ui/curtain.py", "ui/curtain_overlay.py",
            "ui/focus_bar.py", "ui/quick_popups.py", "ui/ocr_dialogs.py",
            "ui/spotlight_overlay.py", "ui/whiteboard_overlay.py"):
    assert "./opt/tahtapdf/" + mod in names, mod
assert "./opt/tahtapdf/ui/geometry_tools.py" not in names, "Kaldirilan modul pakette kalmamali!"
# Lisans ve üçüncü taraf bildirimleri (AGPL-3.0-or-later + gömülü bileşenler)
for req_lic in ("./opt/tahtapdf/LICENSE", "./opt/tahtapdf/THIRD_PARTY_NOTICES.md",
                "./usr/share/doc/tahtapdf/copyright", "./usr/share/doc/tahtapdf/THIRD_PARTY_NOTICES.md",
                "./usr/share/doc/tahtapdf/licenses/AGPL-3.0.txt", "./usr/share/doc/tahtapdf/licenses/GPL-3.0.txt",
                "./usr/share/doc/tahtapdf/licenses/LGPL-3.0.txt", "./usr/share/doc/tahtapdf/licenses/Apache-2.0.txt",
                "./usr/share/doc/tahtapdf/licenses/pymupdf/COPYING",
                "./usr/share/doc/tahtapdf/licenses/tessdata_fast/LICENSE",
                "./usr/share/doc/tahtapdf/licenses/third_party_manifest.json"):
    assert req_lic in names, "Eksik lisans dosyası: " + req_lic
deb_cr = [n for n in names if n.startswith("./usr/share/doc/tahtapdf/licenses/debian/") and n.endswith(".copyright")]
assert len(deb_cr) >= 50, len(deb_cr)
copyright_txt = d.extractfile("./usr/share/doc/tahtapdf/copyright").read().decode("utf-8")
assert copyright_txt.startswith("Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/")
assert "License: AGPL-3.0-or-later" in copyright_txt and b"\r" not in copyright_txt.encode("utf-8")
assert not any(n.startswith(("./opt/tahtapdf/docs/", "./opt/tahtapdf/licenses/")) for n in names)
assert "./opt/tahtapdf/README.md" not in names and "./opt/tahtapdf/.gitignore" not in names
main_py_txt = d.extractfile("./opt/tahtapdf/main.py").read().decode("utf-8")
assert "SPDX-License-Identifier: AGPL-3.0-or-later" in main_py_txt[:800]
launcher_txt = d.extractfile("./usr/bin/tahtapdf").read().decode("utf-8")
assert "PassThrough" in launcher_txt, launcher_txt
assert "/opt/tahtapdf/vendor_qt" in launcher_txt and "xcb_libs" in launcher_txt, launcher_txt
assert "QT_QPA_PLATFORM_PLUGIN_PATH" in launcher_txt, launcher_txt
sys.path.insert(0, root)
from core import APP_EMAIL, APP_VERSION  # noqa: E402
assert f"Version: {APP_VERSION}" in control and debs[0].endswith(f"tahtapdf_{APP_VERSION}_amd64.deb"), (control[:120], debs[0])
assert f"<{APP_EMAIL}>" in control, control
assert f"<{APP_EMAIL}>" in copyright_txt, copyright_txt
assert len(debs) == 1, debs                      # eski sürüm paketi dist/'te kalmamalı
# depo düzeyi: ico ve lnk
ico = open(os.path.join(root, "assets", "tahtapdf.ico"), "rb").read()
assert struct.unpack("<HHH", ico[:6]) == (0, 1, 4)
ico_sizes = []
for i in range(4):
    wd, ht, _c, _r, pl, bt, sz_, off = struct.unpack("<BBBBHHII", ico[6 + 16 * i:22 + 16 * i])
    assert ico[off:off + 8] == PNG
    ico_sizes.append(wd or 256)
assert ico_sizes == [16, 32, 48, 256], ico_sizes
lnk = open(os.path.join(root, "TahtaPDF v1.3.lnk"), "rb").read()
assert lnk[:4] == b"L\x00\x00\x00"
from core.updater import parse_version_payload  # noqa: E402
v_json_p = os.path.join(root, "dist", "versiyon", "tahtapdf.json")
v_txt_p = os.path.join(root, "dist", "versiyon", "tahtapdf.txt")
assert os.path.isfile(v_json_p) and not os.path.exists(v_txt_p), "dist/versiyon yalnizca tahtapdf.json icermeli"
pj = parse_version_payload(open(v_json_p, encoding="utf-8").read())
assert pj["version"] == APP_VERSION and pj["url"].startswith("https://") and pj["note"], pj
print("DEB OK:", os.path.basename(debs[0]), "|", len(names), "dosya |", len(so), ".so |",
      round(len(data) / 1e6, 1), "MB")
print([os.path.basename(n) for n in so][:5])
