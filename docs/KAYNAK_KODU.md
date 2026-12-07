# Karşılık Gelen Kaynak Kodlarına Erişim

Bu belge, TahtaPDF `.deb` paketinde **ikili (derlenmiş) biçimde** dağıtılan tüm bileşenlerin karşılık gelen kaynak kodlarına nasıl ulaşılacağını açıklar. GNU GPL-3.0 / AGPL-3.0 madde 6 ve GNU LGPL koşulları kapsamında hazırlanmıştır.

## 1. TahtaPDF'in Kendi Kaynak Kodu (`AGPL-3.0-or-later`)

TahtaPDF'in tüm kaynak kodu (Python dosyaları, derleme betikleri, testler) `.deb` paketinin içinde de **okunabilir hâlde** bulunur (`/opt/tahtapdf/`). Ayrıca her sürüm için ayrı bir kaynak arşivi yayımlanır:

| Yer | Adres |
| :--- | :--- |
| GitHub kaynak deposu ve sürümler (Releases) | <https://github.com/hafizoglunet/TahtaPDF> |
| Proje sayfası (`tahtapdf-<sürüm>-kaynak.tar.gz`) | <https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/> |

`.deb` paketinin birebir yeniden üretilmesi için gereken betikler `packaging/` klasöründedir (bkz. `README.md` → *Kaynaktan `.deb` Paketi Derleme*).

## 2. Python ve Qt Bileşenleri

| Bileşen | Sürüm | Lisans | Kaynak kodu |
| :--- | :--- | :--- | :--- |
| PyMuPDF | 1.26.7 | AGPL-3.0 | <https://pypi.org/project/PyMuPDF/1.26.7/#files> (sdist) · <https://github.com/pymupdf/PyMuPDF/tree/1.26.7> |
| MuPDF (PyMuPDF içinde) | PyMuPDF 1.26.7 ile gelen | AGPL-3.0 | <https://mupdf.com/releases> · <https://github.com/ArtifexSoftware/mupdf> |
| PyQt5 | 5.15.11 | GPL-3.0 | <https://pypi.org/project/PyQt5/5.15.11/#files> (sdist `PyQt5-5.15.11.tar.gz`) |
| PyQt5-sip | 12.20.1 | BSD-2-Clause | <https://pypi.org/project/PyQt5-sip/12.20.1/#files> |
| Qt 5 (PyQt5-Qt5) | 5.15.x | LGPL-3.0 | <https://download.qt.io/archive/qt/5.15/> · <https://code.qt.io/cgit/qt/qt5.git/> |
| ICU (Qt içinde) | 56 | ICU License | <https://github.com/unicode-org/icu/releases/tag/release-56-1> |
| tessdata_fast | main (4.1.0 modelleri) | Apache-2.0 | <https://github.com/tesseract-ocr/tessdata_fast> |

## 3. Debian 12 (bookworm) Kütüphaneleri

Tesseract OCR ve XCB/X11 kütüphaneleri resmî Debian 12 ikili paketlerinden **değiştirilmeden** alınmıştır. Gömülü her dosyanın ilgili Debian paket sürümündeki dosyayla **bayt bayt aynı** olduğu `packaging/collect_licenses.py` tarafından SHA-256 ile doğrulanmıştır.

Her paketin tam sürümü, kaynak paket adı ve **Debian kalıcı arşivindeki (snapshot.debian.org) kaynak kodu bağlantısı** [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) dosyasının 2. bölümündeki tabloda ve [`licenses/third_party_manifest.json`](../licenses/third_party_manifest.json) dosyasındaki `corresponding_source` alanında yer alır. Örnek:

- Tesseract 5.3.0-2: <https://snapshot.debian.org/package/tesseract/5.3.0-2/>
- libxcb 1.15-1: <https://snapshot.debian.org/package/libxcb/1.15-1/>

Debian kaynak paketleri ayrıca şu komutla da indirilebilir: `apt-get source <kaynak-paket>=<sürüm>`

## 4. LGPL Kütüphanelerini Değiştirme / Yeniden Bağlama Hakkı

Qt 5 ve diğer LGPL kütüphaneleri paylaşımlı (`.so`) dosyalar olarak **dinamik bağlanır**. Kullanıcı bu kütüphanelerin kendi derlediği uyumlu sürümlerini kullanabilir:

1. `/opt/tahtapdf/vendor_qt/PyQt5/Qt5/lib/` veya `/opt/tahtapdf/ocr/lib/` altındaki ilgili `.so` dosyasını kendi derlediği uyumlu sürümle değiştirebilir, ya da
2. `/usr/bin/tahtapdf` başlatıcısındaki `LD_LIBRARY_PATH` sırasını değiştirerek sistem kütüphanelerini önceliklendirebilir. Sistemde `python3-pyqt5` kuruluysa başlatıcı gömülü PyQt5 yerine onu kullanır.

Bunun için ek bir kurulum anahtarı, imza veya parola gerekmez.

## 5. Kaynak Kodu Talebi

Yukarıdaki bağlantılardan birine ulaşılamazsa, ikili paketi dağıttığımız sürüm için karşılık gelen kaynak kodunu en az **3 yıl** süreyle, yalnızca aktarım maliyeti karşılığında sağlamayı taahhüt ederiz. Talepler için: <https://www.hafizoglu.net> iletişim sayfası.
