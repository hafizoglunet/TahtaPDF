# Yazılım Lisanslama Rehberi — Paylaşım Öncesi Hazırlık Özeti

Bu özet, *Yazılım Lisanslama Rehberi* (sürüm 2 taslağı) karar akışındaki soruların TahtaPDF 1.3.0 için yanıtlarını ve her yanıtın **kanıtını** listeler. Rehberin belirttiği gibi bu özet **beyana dayalıdır**; Pardus depolarına veya MEB LAB imajına kabul onayı değildir.

- **Uygulama:** TahtaPDF 1.3.0
- **Geliştirici / hak sahibi:** Mahmut HAFIZOĞLU
- **Tarih:** 2026-12-07

## Yanıtlar ve Kanıtlar

| # | Rehber adımı | Yanıt | Kanıt / Dosya |
| :-: | :--- | :--- | :--- |
| 0 | Kullandıklarınızın kaynağı (kod, görsel, ses) | **Biliniyor.** Uygulama kodu ve simgeler geliştiriciye aittir; simgeler `QPainter` ile kod içinde çizilir; harici yazı tipi, ses veya görsel yoktur. Hazır kütüphaneler envanterde listelidir. | `THIRD_PARTY_NOTICES.md` §1–§3 |
| 1 | Katkıcı izinleri | **Kontrol edildi; başka katkıcı yok.** | Geliştirici beyanı |
| 2 | Kurum ve işveren hakları | **Kontrol edildi; ilgili kurum/işveren hakkı yok.** Program geliştiricinin kendi imkânlarıyla, kişisel olarak geliştirilmiştir. | Geliştirici beyanı |
| 3 | Dağıtım modeli | **Özgür / açık kaynak.** | `LICENSE` |
| 4 | Açık depo | **Herkese açık GitHub deposu:** `https://github.com/hafizoglunet/TahtaPDF`. Kaynak kodu ayrıca `.deb` içinde okunabilir hâlde ve proje sayfasında `tahtapdf-1.3.0-kaynak.tar.gz` olarak sunulur. | `core/__init__.py`, `docs/GITHUB_YAYIN.md`, `dist/yayin/` |
| 5 | Net açık kaynak lisansı | **Var — mevcut lisans: GNU AGPLv3.** Gömülü PyMuPDF (AGPL-3.0) ve PyQt5 (GPL-3.0) ile uyumlu olduğu için korunmuştur. | `LICENSE` |
| 6 | GNU lisansı sürüm izni | **Sürüm 3 veya sonrası (`or-later`).** | `AGPL-3.0-or-later` |
| 7 | Lisans projeye işlendi mi? | **Evet.** `LICENSE` tam metni, tüm `.py` dosyalarında `SPDX-License-Identifier: AGPL-3.0-or-later` ve telif satırı, `core/__init__.py` içinde `APP_LICENSE`, uygulamanın **Bilgi** penceresinde lisans özeti ve garanti reddi. | `tests/smoke_test.py` (SPDX ve lisans penceresi testleri) |
| 8 | Kaynak sağlama yönteminin lisansa uygunluğu | **Kontrol edildi.** Kendi kaynak kodumuz paketle birlikte ve ayrı arşivle sunulur. Gömülü üçüncü taraf ikililer için kalıcı kaynak bağlantıları (PyPI, Qt arşivi, snapshot.debian.org) ve 3 yıllık kaynak talep taahhüdü verilmiştir. LGPL kütüphaneleri dinamik bağlanır ve kullanıcı tarafından değiştirilebilir. | `docs/KAYNAK_KODU.md` |
| 9 | Lisans metinleri ve bildirimler | **Eklendi.** AGPL-3.0, GPL-3.0, LGPL-3.0, GPL-2.0, LGPL-2.1, Apache-2.0 metinleri; PyMuPDF `COPYING`; tessdata_fast `LICENSE`; 50 Debian paketinin özgün `copyright` dosyası; `.deb` içinde DEP-5 biçimli `/usr/share/doc/tahtapdf/copyright`. Arayüzde **Lisans ve Bildirimler** penceresi. | `licenses/`, `tests/verify_deb.py` |
| 10 | Tanıtım kontrolü | **Kontrol edildi.** Uygulama, README ve proje sayfası metni "özgür yazılım / AGPL-3.0-or-later" ifadesini kullanır; resmî Pardus/MEB uygulaması olmadığı belirtilir. | `README.md`, `docs/HAFIZOGLU_NET_SAYFA.md` |
| 11 | Üçüncü taraf bileşen envanteri | **Hazır.** 6 Python/Qt/veri bileşeni + 50 Debian 12 paketi; sürüm, kaynak paket ve lisanslarıyla. Gömülü her Debian ikilisinin resmî paketle **bayt bayt aynı** olduğu SHA-256 ile doğrulandı. | `THIRD_PARTY_NOTICES.md`, `licenses/third_party_manifest.json` |
| 12 | Bileşen lisans uyumu | **Kontrol edildi.** Bkz. aşağıdaki uyumluluk notları. | Bu belge |
| 13 | Hedef Pardus ortamında test | **Kısmen.** Otomatik testler Windows'ta geçti; ETAP 23 tahtalarında önceki sürümlerle saha testleri yapıldı. **1.3.0 paketinin ETAP 23 saha testi kaydı geliştirici tarafından doldurulmalıdır.** | `docs/TEST_RAPORU.md` §2 |
| 14 | Amaç ve fayda açıklaması | **Hazır.** | `README.md` → *Ne İşe Yarar?* |
| 15 | Kurulum ve çalıştırma belgesi | **Hazır.** | `README.md` → *Kurulum*, *Kaynaktan Çalıştırma*, *Kaynaktan `.deb` Paketi Derleme* |

## Bileşen Lisans Uyumu Notları

- **TahtaPDF (AGPL-3.0-or-later) + PyMuPDF (AGPL-3.0):** Aynı lisans ailesi; birleşik çalışma AGPL-3.0 koşullarıyla dağıtılır.
- **PyQt5 (GPL-3.0):** GPLv3 madde 13 ve AGPLv3 madde 13, GPLv3 ile AGPLv3 kapsamındaki çalışmaların tek bir birleşik çalışmada bir araya getirilmesine açıkça izin verir; her parça kendi lisansını korur.
- **Qt 5 (LGPL-3.0), gnutls/nettle/gmp/libidn2/libunistring (LGPL-3+ veya GPL-2+), libtasn1/librtmp (LGPL-2.1+):** Paylaşımlı kütüphane olarak dinamik bağlanır; kaynak bağlantıları ve değiştirme yolu `docs/KAYNAK_KODU.md` §4'te verilmiştir.
- **jbigkit (GPL-2.0-or-later):** "veya sonrası" izni sayesinde GPLv3 ile, dolayısıyla AGPLv3 birleşik çalışmasıyla uyumludur. Yalnızca Tesseract sürecinin bağımlılığıdır.
- **Tesseract / Leptonica / libarchive / tessdata (Apache-2.0, BSD):** Tesseract ayrı bir süreç olarak çalıştırılır. Apache-2.0, GPLv3 ile uyumludur; Apache-2.0 kodu GPLv3/AGPLv3 birleşik çalışmasına dahil edilebilir.
- **libgomp (GPL-3+ + GCC Çalışma Zamanı İstisnası), XCB/X11/xkbcommon (MIT/X11), curl, OpenLDAP, Cyrus SASL, libxml2, libwebp, libtiff, OpenJPEG vb.:** İzin verici lisanslar; bildirimleri `licenses/debian/` içinde korunmuştur.
- **GPLv2-only bileşen yoktur** (Apache-2.0 ile GPLv2-only uyumsuzluğu bu pakette söz konusu değildir).

> Bu değerlendirme rehberin genel ilkelerine göre geliştirici tarafından yapılmıştır; hukuki danışmanlık değildir.

## Kalan Yapılacaklar (Geliştirici)

1. `https://github.com/hafizoglunet/TahtaPDF` deposunu oluşturup kaynak kodunu ve `dist/yayin/` altındaki Release dosyalarını yüklemek (`docs/GITHUB_YAYIN.md`).
2. `dist/yayin/` dosyalarını GitHub Releases'e ve hafizoglu.net proje sayfasına yüklemek; `tahtapdf.json` dosyasını `https://www.hafizoglu.net/versiyon/` altına koymak (`docs/HAFIZOGLU_NET_SAYFA.md`).
3. 1.3.0 paketini en az bir Pardus ETAP 23 tahtasında kurup `docs/TEST_RAPORU.md` §2 tablosunu doldurmak.
4. İstenirse `docs/PARDUS_BASVURU_EPOSTA.md` taslağıyla bilgi@pardus.org.tr adresine başvurmak.
