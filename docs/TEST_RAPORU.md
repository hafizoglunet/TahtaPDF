# TahtaPDF v1.3.1 — Test, Kalite ve Güvenlik Kontrol Raporu

Bu belge, *Yazılım Lisanslama Rehberi* kapsamındaki geliştirici kontrollerini (otomatik test sonuçları, hedef Pardus ortamı test kaydı, bağımlılık güncelliği/güvenlik değerlendirmesi ve bilinen sınırlamalar) kayıt altına alır.

---

## 1. Otomatik Test ve Paket Doğrulama Sonuçları

- **Tarih:** 2026-12-07
- **Geliştirme / Doğrulama Ortamı:** Windows 10/11 (`amd64`), CPython `3.11.9`, `PyQt5 5.15.11` (`Qt 5.15.2`), `PyMuPDF 2.2`
- **Üretilen Hedef Paket:** `tahtapdf_1.3.1_amd64.deb` (Hedef: Pardus ETAP 23 / Pardus 23.x / Debian 12 `bookworm` `amd64`)

| Test Betiği | Kapsam | Sonuç |
| :--- | :--- | :---: |
| `python tests/scan_encoding.py` | Tüm kaynak ve metin dosyalarının BOM'suz saf UTF-8 kodlaması | **GEÇTİ** (`bozuk: 0`) |
| `python tests/smoke_test.py` | 4 sayfalık `SlidingWindowCache` sınırı, kesintisiz dikey akış, 24 kalem + 12 fosforlu rengi, hız duyarlı uçlar, 8 yönlü sınıf perdesi, soru odakla + kronometre, 30 sayfalık `QSplitter` yan menü kaydırma küçük resimleri, 4K / `%125-%200` 3 kademeli `TopBar`, gömülü Türkçe OCR + doku/stil koruyan metin yamama (15x stres testi), saf Python çevrimdışı QR/link çözücü, `.epub`/`.png`/`.webp`/çok sayfalı `.tiff`/`.cbz` açma ve `_Cozumlu.pdf` kaydı, `tahtapdf.json` güncelleme kontrolü, `LicenseDialog` ve tüm `.py` dosyalarında `SPDX-License-Identifier` kontrolü, sıfır metin giriş kutusu (sanal klavye tetiklememe) | **GEÇTİ** |
| `python tests/gui_real_test.py` | Gerçek pencere oluşturma, ekran boyutlandırma ve tuval çizim döngüsü | **GEÇTİ** |
| `python tests/verify_deb.py` | `ar` / `control.tar.gz` / `data.tar.gz` yapısı, LF satır sonları, `root:root` sahiplik ve `0755`/`0644` izinler, yalnızca `Depends: python3 (>= 3.10)` koşulu (`Recommends`/`Suggests` yok), gömülü `vendor/` (`PyMuPDF 1.26.7`), `vendor_qt/` (`PyQt5 5.15.11` + `xcb_libs`), `ocr/` (`tesseract` ELF64 + `tur.traineddata`), `/usr/share/doc/tahtapdf/copyright` (DEP-5) ve 50 Debian paketinin özgün `copyright` dosyası | **GEÇTİ** (456 girdi, 70.2 MB) |

---

## 2. Pardus ETAP 23 Hedef Ortam Saha Testi Kaydı

Önceki sürümler (`v1.1` – `v1.2` – `v1.3` ön sürümleri) Pardus ETAP 23 (`etapadmin@etap`, Debian 12 Bookworm GNOME `amd64`) etkileşimli tahta üzerinde test edilmiş; bu saha geri bildirimleri doğrultusunda `python3-pyqt5` dış bağımlılığı kaldırılarak gömülü `vendor_qt` + `xcb_libs` yapısına geçilmiş, `QSplitter` yan menü ve çevrimdışı Tesseract OCR eklenmiştir.

`tahtapdf_1.3.1_amd64.deb` nihai yayın paketinin hedef Pardus ETAP 23 tahtası üzerindeki kurulum ve işlev kontrol tablosu:

| Kontrol Adımı | Komut / İşlem | Beklenen Sonuç | Saha Kaydı |
| :--- | :--- | :--- | :--- |
| 1. Çevrimdışı Kurulum | İnternet kapalıyken `sudo dpkg -i tahtapdf_1.3.1_amd64.deb` veya Pardus Paket Kurucu ile çift tıklama | Ek paket aramadan tek seferde kurulum (`0` hata) | `[ ] Doğrulandı` |
| 2. Masaüstü Kısayolu | `~/Masaüstü/tahtapdf.desktop` çift tıklama | Güvenilmeyen başlatıcı uyarısı vermeden açılış | `[ ] Doğrulandı` |
| 3. PDF ve Çoklu Biçim Açma | Çok sayfalı PDF, `.epub`, `.webp` ve `.cbz` açma; yan menüyü son sayfaya kaydırma | Tüm küçük resimlerin yüklenmesi, RAM tavanının korunması | `[ ] Doğrulandı` |
| 4. Çizim, Perde ve Kayıt | Kalem, fosforlu, silgi, sınıf perdesi ve `<Dosya>_Cozumlu.pdf` kaydetme | Özgün dosyaya dokunmadan çözümlü PDF kaydı | `[ ] Doğrulandı` |
| 5. Çevrimdışı Türkçe OCR | `Odakla` ile resim tabanlı soru seçip `Metni Al` ve `Metni Düzenle` | Türkçe karakterlerin çevrimdışı okunması ve yamalanması | `[ ] Doğrulandı` |
| 6. Karekod (QR) ve Bağlantı | `Kaydır (El)` modunda karekoda dokunma → `Tarayıcıda Aç` | Sistem tarayıcısının Qt kütüphane çakışması olmadan açılması | `[ ] Doğrulandı` |
| 7. Temiz Kaldırma | `sudo apt remove tahtapdf` | Uygulamanın ve masaüstü kısayolunun temiz kaldırılması | `[ ] Doğrulandı` |

> **Not (Pardus başvurusu öncesi):** Yukarıdaki tabloyu test yapılan gerçek tahta/sistem bilgisiyle (örn. *Pardus ETAP 23.4 amd64, GNOME, tarih*) işaretleyip kaydedin.

---

## 3. Bağımlılık Güncelliği ve Güvenlik Kontrolleri

1. **Kaynak Doğrulaması ve Bütünlük:**
   - Gömülü 50 Debian ikili kütüphanesinin tamamı resmî `deb.debian.org/debian` (`bookworm`, `amd64`) deposundan indirilmiş ve `packaging/collect_licenses.py` ile her bir `.so` / ikili dosyanın ilgili Debian güvenlik güncellemeli paket sürümüyle (örn. `libcurl4 7.88.1-10+deb12u15`, `libarchive13 3.6.2-1+deb12u4`, `libgnutls30 3.7.9-2+deb12u7`, `libtiff6 4.5.0-6+deb12u4`, `libopenjp2-7 2.5.0-2+deb12u3`, `libxml2 2.9.14+dfsg-1.3~deb12u6`, `libwebp7 1.2.4-0.2+deb12u1`, `libx11-xcb1 2:1.8.4-2+deb12u2`) **SHA-256 bazında bayt bayt aynı** olduğu doğrulanmıştır (`licenses/third_party_manifest.json`).
2. **Ağ ve Süreç Güvenliği:**
   - Uygulama açılışta veya arka planda hiçbir ağ isteği yapmaz, telemetri toplamaz.
   - Yalnızca kullanıcı **Bilgi → Güncelleme Kontrol Et** düğmesine bastığında HTTPS üzerinden `tahtapdf.json` okunur (`timeout=4 sn`, `64 KB` okuma sınırı); HTML/sabit portal yanıtları reddedilir ve hiçbir kod/betik indirip çalıştırmaz.
   - Harici süreç çağrıları (`tesseract`, `xdg-open`, `ddjvu` vb.) `shell=True` kullanmadan argüman listesiyle (`subprocess.run` / `subprocess.Popen`, `stdin=subprocess.DEVNULL`) çalıştırılır.
   - Tarayıcıya geçirilen adresler yalnızca `http://`, `https://` ve `mailto:` şemalarıyla sınırlandırılmıştır (`core/qr_link_helper.py`).

---

## 4. Bilinen Sınırlamalar ve Açıkça Belirtilen Riskler

- **Gömülü Kütüphanelerin Statik Anlık Görüntü Olması:** İnternetsiz tahtalarda `%100` çevrimdışı kurulum sağlamak amacıyla PyMuPDF (`1.26.7`), PyQt5 (`5.15.11` / `Qt 5.15`) ve Debian 12 yardımcı `.so` dosyaları `/opt/tahtapdf/` içine gömülmüştür. Bu dosyalar işletim sisteminin `apt upgrade` güvenlik güncellemeleriyle kendiliğinden güncellenmez; yeni Debian/PyMuPDF güvenlik yamaları yayımlandığında `fetch_pyqt5_linux.py`, `fetch_ocr_vendor.py`, `build_deb.py --fetch-vendor` ve `build_deb.py` çalıştırılarak yeni `.deb` sürümü yayımlanmalıdır. *(Pardus resmî deposuna kabul değerlendirmesinde gömülü kütüphaneler çıkarılarak doğrudan sistem paketlerine bağımlı `debian/` kaynak paketi üretilebilir.)*
- **Mimari Sınırı:** Hazır `.deb` paketi yalnızca `amd64` (`x86_64`) mimarisi içindir; `arm64` sistemlerde kaynaktan çalıştırılmalıdır.
- **İsteğe Bağlı Biçim Araçları:** `.djvu` dosyaları için sistemde `ddjvu` (`djvulibre-bin`), RAR5 sıkıştırmalı bazı `.cbr` arşivleri için ise `unar` / `7z` / `bsdtar` bulunması gerekebilir; bulunmadığında uygulama çökmeden Türkçe uyarı gösterir.
