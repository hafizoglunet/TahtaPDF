# TahtaPDF v1.3.1 — Üçüncü Taraf Bileşenler ve Lisans Bildirimleri

TahtaPDF'in kendi kaynak kodu **GNU Affero Genel Kamu Lisansı sürüm 3 veya (tercihinize göre) sonraki herhangi bir sürümü (`AGPL-3.0-or-later`)** ile lisanslanmıştır. Tam metin: [`LICENSE`](LICENSE).

Çevrimdışı `.deb` paketi, internetsiz Pardus ETAP 23 tahtalarında ek paket gerektirmeden çalışabilmek için aşağıdaki üçüncü taraf bileşenleri **değiştirilmemiş ikili hâlleriyle** içerir. Her bileşen kendi lisansına tabidir; bu bileşenlerin lisansları TahtaPDF lisansı ile değiştirilmemiştir.

- Lisans metinleri: [`licenses/`](licenses/) (pakette: `/usr/share/doc/tahtapdf/`)
- Debian paketlerinin özgün `copyright` dosyaları: [`licenses/debian/`](licenses/debian/)
- Makine okunur envanter: [`licenses/third_party_manifest.json`](licenses/third_party_manifest.json)
- Karşılık gelen kaynak kodlarına erişim: [`docs/KAYNAK_KODU.md`](docs/KAYNAK_KODU.md)

## 1. Python ve Qt Bileşenleri

| Bileşen | Sürüm | Lisans | Pakette Konum | Kullanım | Kaynak Kod |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | 1.26.7 | AGPL-3.0 (Artifex; ticari lisans seçeneği de vardır) | `/opt/tahtapdf/vendor/ (fitz, pymupdf)` | PDF açma, çizme, kaydetme (Python içinden doğrudan içe aktarılır) | https://pypi.org/project/PyMuPDF/1.26.7/#files |
| [PyQt5](https://www.riverbankcomputing.com/software/pyqt/) | 5.15.11 | GPL-3.0 (Riverbank Computing; ticari lisans seçeneği de vardır) | `/opt/tahtapdf/vendor_qt/PyQt5/ (QtCore, QtGui, QtWidgets, QtDBus)` | Arayüz (Python içinden doğrudan içe aktarılır) | https://pypi.org/project/PyQt5/5.15.11/#files |
| [PyQt5-sip](https://www.riverbankcomputing.com/software/sip/) | 12.20.1 | BSD-2-Clause | `/opt/tahtapdf/vendor_qt/PyQt5/sip.cpython-311-x86_64-linux-gnu.so` | PyQt5 C++ bağlama katmanı | https://pypi.org/project/PyQt5-sip/12.20.1/#files |
| [Qt 5 (PyQt5-Qt5 tekerleği)](https://www.qt.io/) | 5.15.x (libQt5Core sürüm dizesi: 5.15.19) | LGPL-3.0 (The Qt Company; GPL-2.0/GPL-3.0/ticari seçenekleri de vardır) | `/opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib + plugins (paylaşımlı .so, dinamik bağlama)` | Qt çalışma zamanı kütüphaneleri; kullanıcı LD_LIBRARY_PATH ile kendi Qt kütüphanesini kullanabilir | https://download.qt.io/archive/qt/5.15/ ve https://pypi.org/project/PyQt5-Qt5/#files |
| [ICU (PyQt5-Qt5 içinde)](https://icu.unicode.org/) | 56 | ICU License (Unicode, MIT tarzı) | `/opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/libicu*.so.56` | Qt Unicode desteği | https://github.com/unicode-org/icu/releases/tag/release-56-1 |
| [tessdata_fast (tur, eng, osd)](https://github.com/tesseract-ocr/tessdata_fast) | main dalı (4.1.0 modelleri) | Apache-2.0 | `/opt/tahtapdf/ocr/tessdata/` | Türkçe / İngilizce OCR dil modelleri (veri dosyası) | https://github.com/tesseract-ocr/tessdata_fast |

## 2. Debian 12 (bookworm) Kütüphaneleri

Bu kütüphaneler resmî Debian 12 deposundaki ikili paketlerden **değiştirilmeden** alınmıştır. `Tesseract OCR` ayrı bir süreç (`/opt/tahtapdf/ocr/bin/tesseract`) olarak çalıştırılır; XCB/X11 kütüphaneleri Qt'nin `xcb` platform eklentisi tarafından dinamik olarak yüklenir.

| Debian Paketi | Sürüm | Kaynak Paket | Lisans (Debian copyright özeti) | Pakete Gömülen Dosyalar | Debian İkilisiyle Aynı |
| :--- | :--- | :--- | :--- | :--- | :---: |
| [libarchive13](licenses/debian/libarchive13.copyright) | 3.6.2-1+deb12u4 | [libarchive 3.6.2-1+deb12u4](https://snapshot.debian.org/package/libarchive/3.6.2-1+deb12u4/) | BSD-2-clause, Apache-2.0, BSD-4-clause-UCB, BSD-2-clause and BSD-1-clause-UCB, Expat, Apache-2.0 or CC0-1.0 or OpenSSL+SSLeay, BSD-2-clause and BSD-124-clause-UCB, PD ... | `libarchive.so.13` | Evet (SHA-256) |
| [libbrotli1](licenses/debian/libbrotli1.copyright) | 1.0.9-2+b6 | [brotli 1.0.9-2](https://snapshot.debian.org/package/brotli/1.0.9-2/) | MIT | `libbrotlicommon.so.1`<br>`libbrotlidec.so.1` | Evet (SHA-256) |
| [libcurl4](licenses/debian/libcurl4.copyright) | 7.88.1-10+deb12u15 | [curl 7.88.1-10+deb12u15](https://snapshot.debian.org/package/curl/7.88.1-10+deb12u15/) | curl, OLDAP-2.8, ISC, GPL-2+ with Autoconf-data exception, GPL-3+ with Autoconf-data exception, GPL-2+ with Libtool exception, BSD-3-clause, BSD-4-Clause-UC ... | `libcurl.so.4` | Evet (SHA-256) |
| [libdeflate0](licenses/debian/libdeflate0.copyright) | 1.14-1 | [libdeflate 1.14-1](https://snapshot.debian.org/package/libdeflate/1.14-1/) | Expat | `libdeflate.so.0` | Evet (SHA-256) |
| [libffi8](licenses/debian/libffi8.copyright) | 3.4.4-1 | [libffi 3.4.4-1](https://snapshot.debian.org/package/libffi/3.4.4-1/) | Expat, X11, GPL-2+, GPL-3+, MPL-1.1 or GPL-2+ or LGPL-2.1+, public-domain, GPL | `libffi.so.8` | Evet (SHA-256) |
| [libgif7](licenses/debian/libgif7.copyright) | 5.2.1-2.5+deb12u1 | [giflib 5.2.1-2.5+deb12u1](https://snapshot.debian.org/package/giflib/5.2.1-2.5+deb12u1/) | MIT, ISC | `libgif.so.7` | Evet (SHA-256) |
| [libgmp10](licenses/debian/libgmp10.copyright) | 2:6.2.1+dfsg1-1.1 | [gmp 2:6.2.1+dfsg1-1.1](https://snapshot.debian.org/package/gmp/2:6.2.1+dfsg1-1.1/) | GPL-2+ or LGPL-3+, GPL-3+, GPL-3+ with Bison exception, GPL-2+, LGPL-3+ | `libgmp.so.10` | Evet (SHA-256) |
| [libgnutls30](licenses/debian/libgnutls30.copyright) | 3.7.9-2+deb12u7 | [gnutls28 3.7.9-2+deb12u7](https://snapshot.debian.org/package/gnutls28/3.7.9-2+deb12u7/) | The main library is licensed under GNU Lesser, CC0 license, Expat, Apache-2.0, LGPLv3+_or_GPLv2+, LGPLv2.1+, GPLv3+, BSD-3-Clause | `libgnutls.so.30` | Evet (SHA-256) |
| [libgomp1](licenses/debian/libgomp1.copyright) | 12.2.0-14+deb12u1 | [gcc-12 12.2.0-14+deb12u1](https://snapshot.debian.org/package/gcc-12/12.2.0-14+deb12u1/) | GPL-3+ with GCC Runtime Library Exception 3.1 | `libgomp.so.1` | Evet (SHA-256) |
| [libhogweed6](licenses/debian/libhogweed6.copyright) | 3.8.1-2 | [nettle 3.8.1-2](https://snapshot.debian.org/package/nettle/3.8.1-2/) | LGPL-3+ or GPL-2+, LGPL-2+, Expat, GPL-3+, GPL-2+, GPL-3+ with Autoconf exception, public-domain, GPL-2 ... | `libhogweed.so.6` | Evet (SHA-256) |
| [libice6](licenses/debian/libice6.copyright) | 2:1.0.10-1 | [libice 2:1.0.10-1](https://snapshot.debian.org/package/libice/2:1.0.10-1/) | MIT/X11 | `libICE.so.6.3.0` | Evet (SHA-256) |
| [libidn2-0](licenses/debian/libidn2-0.copyright) | 2.3.3-1+b1 | [libidn2 2.3.3-1](https://snapshot.debian.org/package/libidn2/2.3.3-1/) | GPL-3+, LGPL-3+ or GPL-2+, Unicode, GPL-2+, LGPL-3+ | `libidn2.so.0` | Evet (SHA-256) |
| [libjbig0](licenses/debian/libjbig0.copyright) | 2.1-6.1 | [jbigkit 2.1-6.1](https://snapshot.debian.org/package/jbigkit/2.1-6.1/) | GPL-2+ | `libjbig.so.0` | Evet (SHA-256) |
| [libldap-2.5-0](licenses/debian/libldap-2.5-0.copyright) | 2.5.13+dfsg-5 | [openldap 2.5.13+dfsg-5](https://snapshot.debian.org/package/openldap/2.5.13+dfsg-5/) | OpenLDAP-2.8, FSF-unlimited and GPL-2+ with Autoconf exception, GPL-3+ with Autoconf exception, FSF-unlimited, GPL-2+ with Libtool exception and GPL-3+ with Libtool exception and GPL-3+, GPL-2+ with Autoconf exception, GPL-2+, OpenLDAP-2.8 and UMich and F5 ... | `liblber-2.5.so.0`<br>`libldap-2.5.so.0` | Evet (SHA-256) |
| [liblept5](licenses/debian/liblept5.copyright) | 1.82.0-3+b3 | [leptonlib 1.82.0-3](https://snapshot.debian.org/package/leptonlib/1.82.0-3/) | BSD-2-Clause benzeri Leptonica lisansı | `liblept.so.5` | Evet (SHA-256) |
| [liblerc4](licenses/debian/liblerc4.copyright) | 4.0.0+ds-2 | [lerc 4.0.0+ds-2](https://snapshot.debian.org/package/lerc/4.0.0+ds-2/) | Apache-2.0 | `libLerc.so.4` | Evet (SHA-256) |
| [libnettle8](licenses/debian/libnettle8.copyright) | 3.8.1-2 | [nettle 3.8.1-2](https://snapshot.debian.org/package/nettle/3.8.1-2/) | LGPL-3+ or GPL-2+, LGPL-2+, Expat, GPL-3+, GPL-2+, GPL-3+ with Autoconf exception, public-domain, GPL-2 ... | `libnettle.so.8` | Evet (SHA-256) |
| [libnghttp2-14](licenses/debian/libnghttp2-14.copyright) | 1.52.0-1+deb12u3 | [nghttp2 1.52.0-1+deb12u3](https://snapshot.debian.org/package/nghttp2/1.52.0-1+deb12u3/) | Expat, all-permissive, GPL-3+ with autoconf exception, MIT, BSD-2-clause | `libnghttp2.so.14` | Evet (SHA-256) |
| [libopenjp2-7](licenses/debian/libopenjp2-7.copyright) | 2.5.0-2+deb12u3 | [openjpeg2 2.5.0-2+deb12u3](https://snapshot.debian.org/package/openjpeg2/2.5.0-2+deb12u3/) | BSD-2, MIT, BSD-3, public-domain, LIBPNG, ZLIB, LIBTIFF, LIBTIFF-PIXAR ... | `libopenjp2.so.7` | Evet (SHA-256) |
| [libp11-kit0](licenses/debian/libp11-kit0.copyright) | 0.24.1-2 | [p11-kit 0.24.1-2](https://snapshot.debian.org/package/p11-kit/0.24.1-2/) | BSD-3-Clause, permissive-like-automake-output, ISC, ISC+IBM, LGPL-2.1+, Apache-2.0, same-as-rest-of-p11kit | `libp11-kit.so.0` | Evet (SHA-256) |
| [libpsl5](licenses/debian/libpsl5.copyright) | 0.21.2-1 | [libpsl 0.21.2-1](https://snapshot.debian.org/package/libpsl/0.21.2-1/) | MIT, gnulib, Chromium | `libpsl.so.5` | Evet (SHA-256) |
| [librtmp1](licenses/debian/librtmp1.copyright) | 2.4+20151223.gitfa8646d.1-2+b2 | [rtmpdump 2.4+20151223.gitfa8646d.1-2](https://snapshot.debian.org/package/rtmpdump/2.4+20151223.gitfa8646d.1-2/) | LGPL-2.1+ | `librtmp.so.1` | Evet (SHA-256) |
| [libsasl2-2](licenses/debian/libsasl2-2.copyright) | 2.1.28+dfsg-10 | [cyrus-sasl2 2.1.28+dfsg-10](https://snapshot.debian.org/package/cyrus-sasl2/2.1.28+dfsg-10/) | BSD-4-clause, OpenSSL and SSLeay, BSD-3-clause, BSD-2-clause, GPL-3+, GPL-3, BSD-4-clause-UC, RSA-MD ... | `libsasl2.so.2` | Evet (SHA-256) |
| [libsm6](licenses/debian/libsm6.copyright) | 2:1.2.3-1 | [libsm 2:1.2.3-1](https://snapshot.debian.org/package/libsm/2:1.2.3-1/) | MIT/X11 | `libSM.so.6.0.1` | Evet (SHA-256) |
| [libssh2-1](licenses/debian/libssh2-1.copyright) | 1.10.0-3+b1 | [libssh2 1.10.0-3](https://snapshot.debian.org/package/libssh2/1.10.0-3/) | BSD3 | `libssh2.so.1` | Evet (SHA-256) |
| [libtasn1-6](licenses/debian/libtasn1-6.copyright) | 4.19.0-2+deb12u1 | [libtasn1-6 4.19.0-2+deb12u1](https://snapshot.debian.org/package/libtasn1-6/4.19.0-2+deb12u1/) | LGPL-2.1+ | `libtasn1.so.6` | Evet (SHA-256) |
| [libtesseract5](licenses/debian/libtesseract5.copyright) | 5.3.0-2 | [tesseract 5.3.0-2](https://snapshot.debian.org/package/tesseract/5.3.0-2/) | Apache-2.0 | `libtesseract.so.5` | Evet (SHA-256) |
| [libtiff6](licenses/debian/libtiff6.copyright) | 4.5.0-6+deb12u4 | [tiff 4.5.0-6+deb12u4](https://snapshot.debian.org/package/tiff/4.5.0-6+deb12u4/) | Hylafax | `libtiff.so.6` | Evet (SHA-256) |
| [libunistring2](licenses/debian/libunistring2.copyright) | 1.0-2 | [libunistring 1.0-2](https://snapshot.debian.org/package/libunistring/1.0-2/) | LGPL-3+ or GPL-2+, FreeSoftware, GPL-3+ or GFDL-1.2+, GPL-3+, GPL-2+, GPL-2+ with distribution exception, MIT, LGPL-3+ ... | `libunistring.so.2` | Evet (SHA-256) |
| [libwebp7](licenses/debian/libwebp7.copyright) | 1.2.4-0.2+deb12u1 | [libwebp 1.2.4-0.2+deb12u1](https://snapshot.debian.org/package/libwebp/1.2.4-0.2+deb12u1/) | BSD-3-Clause | `libwebp.so.7` | Evet (SHA-256) |
| [libwebpmux3](licenses/debian/libwebpmux3.copyright) | 1.2.4-0.2+deb12u1 | [libwebp 1.2.4-0.2+deb12u1](https://snapshot.debian.org/package/libwebp/1.2.4-0.2+deb12u1/) | BSD-3-Clause | `libwebpmux.so.3` | Evet (SHA-256) |
| [libx11-xcb1](licenses/debian/libx11-xcb1.copyright) | 2:1.8.4-2+deb12u2 | [libx11 2:1.8.4-2+deb12u2](https://snapshot.debian.org/package/libx11/2:1.8.4-2+deb12u2/) | MIT/X11 | `libX11-xcb.so.1.0.0` | Evet (SHA-256) |
| [libxcb-cursor0](licenses/debian/libxcb-cursor0.copyright) | 0.1.4-1 | [xcb-util-cursor 0.1.4-1](https://snapshot.debian.org/package/xcb-util-cursor/0.1.4-1/) | MIT/X | `libxcb-cursor.so.0.0.0` | Evet (SHA-256) |
| [libxcb-icccm4](licenses/debian/libxcb-icccm4.copyright) | 0.4.1-1.1 | [xcb-util-wm 0.4.1-1.1](https://snapshot.debian.org/package/xcb-util-wm/0.4.1-1.1/) | MIT/X Consortium License, GPL-2+ | `libxcb-icccm.so.4.0.0` | Evet (SHA-256) |
| [libxcb-image0](licenses/debian/libxcb-image0.copyright) | 0.4.0-2 | [xcb-util-image 0.4.0-2](https://snapshot.debian.org/package/xcb-util-image/0.4.0-2/) | MIT/X11, GPL-2+ | `libxcb-image.so.0.0.0` | Evet (SHA-256) |
| [libxcb-keysyms1](licenses/debian/libxcb-keysyms1.copyright) | 0.4.0-1+b2 | [xcb-util-keysyms 0.4.0-1](https://snapshot.debian.org/package/xcb-util-keysyms/0.4.0-1/) | MIT/X11, GPL-2+ | `libxcb-keysyms.so.1.0.0` | Evet (SHA-256) |
| [libxcb-randr0](licenses/debian/libxcb-randr0.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-randr.so.0.1.0` | Evet (SHA-256) |
| [libxcb-render-util0](licenses/debian/libxcb-render-util0.copyright) | 0.3.9-1+b1 | [xcb-util-renderutil 0.3.9-1](https://snapshot.debian.org/package/xcb-util-renderutil/0.3.9-1/) | MIT/X Consortium License, GPL-2+ | `libxcb-render-util.so.0.0.0` | Evet (SHA-256) |
| [libxcb-render0](licenses/debian/libxcb-render0.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-render.so.0.0.0` | Evet (SHA-256) |
| [libxcb-shape0](licenses/debian/libxcb-shape0.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-shape.so.0.0.0` | Evet (SHA-256) |
| [libxcb-shm0](licenses/debian/libxcb-shm0.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-shm.so.0.0.0` | Evet (SHA-256) |
| [libxcb-sync1](licenses/debian/libxcb-sync1.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-sync.so.1.0.0` | Evet (SHA-256) |
| [libxcb-util1](licenses/debian/libxcb-util1.copyright) | 0.4.0-1+b1 | [xcb-util 0.4.0-1](https://snapshot.debian.org/package/xcb-util/0.4.0-1/) | MIT, GPL-2+ | `libxcb-util.so.1.0.0` | Evet (SHA-256) |
| [libxcb-xfixes0](licenses/debian/libxcb-xfixes0.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-xfixes.so.0.0.0` | Evet (SHA-256) |
| [libxcb-xinerama0](licenses/debian/libxcb-xinerama0.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-xinerama.so.0.0.0` | Evet (SHA-256) |
| [libxcb-xkb1](licenses/debian/libxcb-xkb1.copyright) | 1.15-1 | [libxcb 1.15-1](https://snapshot.debian.org/package/libxcb/1.15-1/) | MIT/X11 | `libxcb-xkb.so.1.0.0` | Evet (SHA-256) |
| [libxkbcommon-x11-0](licenses/debian/libxkbcommon-x11-0.copyright) | 1.5.0-1 | [libxkbcommon 1.5.0-1](https://snapshot.debian.org/package/libxkbcommon/1.5.0-1/) | MIT | `libxkbcommon-x11.so.0.0.0` | Evet (SHA-256) |
| [libxkbcommon0](licenses/debian/libxkbcommon0.copyright) | 1.5.0-1 | [libxkbcommon 1.5.0-1](https://snapshot.debian.org/package/libxkbcommon/1.5.0-1/) | MIT | `libxkbcommon.so.0.0.0` | Evet (SHA-256) |
| [libxml2](licenses/debian/libxml2.copyright) | 2.9.14+dfsg-1.3~deb12u6 | [libxml2 2.9.14+dfsg-1.3~deb12u6](https://snapshot.debian.org/package/libxml2/2.9.14+dfsg-1.3~deb12u6/) | MIT-1, ISC | `libxml2.so.2` | Evet (SHA-256) |
| [tesseract-ocr](licenses/debian/tesseract-ocr.copyright) | 5.3.0-2 | [tesseract 5.3.0-2](https://snapshot.debian.org/package/tesseract/5.3.0-2/) | Apache-2.0 | `tesseract` | Evet (SHA-256) |

## 3. Uygulamanın Kendi Varlıkları

- Tüm arayüz simgeleri `ui/icons.py` içinde `QPainter` ile çizilir; harici simge seti, yazı tipi, ses veya görsel kullanılmaz.
- Uygulama logosu (`assets/tahtapdf.ico`, `assets/tahtapdf_512.png`) `packaging/make_assets.py` tarafından proje içinde üretilir.
- QR kod çözücü (`core/qr_link_helper.py`) harici kütüphane kullanmadan saf Python ile yazılmıştır.

## 4. Yalnızca Geliştirme Ortamında Kullanılanlar (pakete girmez)

- Windows geliştirme ortamı için `vendor_ocr_win/` (UB-Mannheim Tesseract 5.4.0 Windows derlemesi, Apache-2.0 ve bağımlılıklarının lisansları). Bu klasör Git deposuna ve `.deb` paketine eklenmez.
- Windows geliştirme ortamında `pip` ile kurulan PyQt5 ve PyMuPDF (sistemdeki Python'a kurulur).

## 5. Garanti Reddi

TahtaPDF ve içerdiği bileşenler **"OLDUĞU GİBİ"**, hiçbir garanti olmaksızın sunulur. Ayrıntılar için `LICENSE` dosyasının 15. ve 16. maddelerine bakınız.
