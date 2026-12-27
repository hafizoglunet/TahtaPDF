# TahtaPDF

**MEB etkileşimli tahtaları ve Pardus ETAP 23 için dokunmatik, çevrimdışı çalışan PDF ders ve sunum uygulaması.**

![TahtaPDF v1.3.4 — Pardus & ETAP 23 Çevrimdışı PDF ve Ders Stüdyosu](docs/images/01_tahtapdf_kapak_banner.png)

- **Sürüm:** 1.3.4
- **Lisans:** [GNU AGPL-3.0-or-later](LICENSE) — özgür / açık kaynak yazılım
- **Geliştirici:** Mahmut HAFIZOĞLU — <https://www.hafizoglu.net> · `hafizoglumhmt@gmail.com`
- **Kaynak kodu (GitHub):** <https://github.com/hafizoglunet/TahtaPDF>
- **Proje sayfası ve indirme:** <https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/>

> [!NOTE]
> TahtaPDF bağımsız bir gönüllü projesidir. Pardus depolarına veya MEB imajlarına kabul edilmiş resmî bir uygulama **değildir**.

---

## Ne İşe Yarar? (Amaç ve Fayda)

Etkileşimli tahtalarda PDF ders kitabı, soru bankası ve sunumlarla ders işleyen öğretmenlerin en sık yaşadığı sorunlar; yavaş açılan belgeler, parmakla kullanımı zor küçük düğmeler, ders sırasında kendiliğinden açılan ekran klavyesi ve internetsiz tahtalara program kurulamamasıdır. TahtaPDF bu sorunlara odaklanır:

| Kim? | İhtiyaç | TahtaPDF ne sağlar? |
| :--- | :--- | :--- |
| Matematik / fen öğretmeni | Soru bankasındaki tek bir soruyu tüm sınıfa büyük göstermek ve üzerinde çözüm yapmak | **Odakla** ile soruyu çerçeveleyip ekrana büyütür, kalem/fosforlu ile üzerinde çözer, soru kronometresi tutar |
| Sınıf öğretmeni | Cevapları gizleyip adım adım açmak | Taşınabilir, boyutlandırılabilir **Sınıf Perdesi** |
| Her branş öğretmeni | Çözülmüş sayfayı sonraki derse saklamak | Çizimleri özgün dosyayı bozmadan **`<Dosya>_Cozumlu.pdf`** olarak kaydeder |
| Taranmış/fotoğraf ders materyali kullanan öğretmen | Resim içindeki yazıyı kopyalamak veya düzeltmek | Gömülü **çevrimdışı Türkçe OCR** ile **Metni Al** ve zemin dokusunu koruyan **Metni Düzenle** |
| EPUB, görsel veya dergi arşivleri kullanan öğretmen | Farklı biçimleri tek araçla açmak | `.epub`, `.xps`, `.fb2`, `.djvu`*, `.jpg/.png/.gif/.tif/.webp`, `.cbz/.cbr` açar |
| Okul BT sorumlusu | İnternetsiz tahtalara ek paket aramadan kurulum | Tüm bağımlılıkları içeren **tek `.deb`** paketi (`Depends: python3 (>= 3.10)`) |

\* DjVu için sistemde `ddjvu` aracı bulunmalıdır; yoksa uygulama çökmeden bilgi verir.

## Öne Çıkan Özellikler

- **Faz 1 (4 GB RAM) dostu:** Bellekte aynı anda en fazla 4 sayfa (`SlidingWindowCache`), kesintisiz dikey akış, tek sayfa slayt ve **2 Sayfa Yan Yana (Çift Sayfa / Kitap Görünümü + İlk Sayfa Tek Kapak eşlemesi)**.
- **Dokunmatik öncelikli arayüz:** 4K ve `%125 / %150 / %200` ölçekte çakışmayan 3 kademeli üst şerit, yüzen sunum hapı, metin giriş kutusu olmayan (sanal klavyeyi tetiklemeyen) pencereler.
- **Kalem araçları:** 24 hazır + özel kalem rengi, 12 fosforlu rengi, hız duyarlı fırça/dolma/kaligrafi/kesik uçlar, ok/çizgi/dikdörtgen, lazer işaretçi, silgi.
- **Sayfalar yan menüsü:** `QSplitter` ile daraltılıp genişletilebilir, PDF'i kesmeden kalan alana sığdırır; 80'lik bağımsız küçük resim önbelleği.
- **Çevrimdışı karekod (QR) ve bağlantı okuyucu:** Sayfaya resim olarak basılmış karekodları, PDF bağlantılarını ve metin içindeki web adreslerini harici kütüphane olmadan çözer.
- **Sayfa düzenleme ve sınıf araçları:** Boş / kareli / çizgili sayfa ekleme, PDF'ten çıkmadan tek dokunuşla **Boş Tahta**, **Spot Işığı (Fener)**, **Koyu Kağıt (Ters Renk)**, **Dosya ▾ (`Yazdır` dahil)**, **Geri / İleri (`Undo/Redo`)**, seçili alanı **Panoya/PNG Kırpma**, **Sayfa Yer İmi (Yıldızla)** ve son 100 belge için kaldığı sayfa hafızası.
- **Akıllı performans ve güvenlik:** Hafif açılış karşılama ekranı, tam gecikmeli (lazy) OCR, 350 ms hareketsizlikte `N+1` ön-hazırlama (0 ms sayfa geçişi), sunum modunda kenar dokunuşuyla sayfa çevirme ve sıfır-kasma ani kapanma çizim kurtarma (`~/.cache/tahtapdf/recovery/`).
- **Pardus entegrasyonu:** Masaüstü kısayolu ve isteğe bağlı varsayılan PDF okuyucu kaydı.
- **Gizlilik ve güncelleme kontrolü:** Açılışta en fazla günde 1 kez (pencere açıldıktan 3,5 saniye sonra, arka planda 3 sn zaman aşımıyla) yalnızca `https://www.hafizoglu.net/versiyon/tahtapdf.json` sürüm dosyası okunur; hiçbir kullanıcı verisi gönderilmez, çevrimdışı tahtalarda tamamen sessizce sonlanır. **Bilgi → Güncelleme Kontrol Et** düğmesi her zaman anlık çalışır.

## Ekran Görüntüleri

| 2 Sayfa Yan Yana (Çift Sayfa / Kitap Görünümü) | Kalem Kutusu (24 Renk) ve Sayfalar Yan Menüsü |
| :---: | :---: |
| ![2 Sayfa Yan Yana ve Kapak Eşlemesi](docs/images/02_tahtapdf_2_sayfa_yan_yana.png) | ![24 Renkli Kalem Kutusu ve Sayfalar Menüsü](docs/images/03_tahtapdf_kalem_ve_sayfa_menusu.png) |
| **Soru Odaklama, Kronometre ve Karekod (QR) Algılama** | **Çevrimdışı Türkçe OCR ve Sınıf Perdesi** |
| ![Soru Odaklama ve Kronometre](docs/images/04_tahtapdf_soru_odaklama_kronometre.png) | ![Çevrimdışı Türkçe OCR ve Sınıf Perdesi](docs/images/05_tahtapdf_turkce_ocr_ve_perde.png) |

![TahtaPDF v1.3.4 Özellik Özeti İnfografiği](docs/images/06_tahtapdf_ozellikler_infografik.png)

## Sistem Gereksinimleri

| Ortam | Gereksinim |
| :--- | :--- |
| Hedef | Pardus ETAP 23 / Pardus 23.x / Debian 12 (bookworm), `amd64` |
| Paket bağımlılığı | Yalnızca sistemde yerleşik `python3 (>= 3.10)` |
| Donanım | MEB etkileşimli tahta Faz 1–4 (en az 4 GB RAM önerilir) |
| Geliştirme | Windows 10/11 veya Linux üzerinde Python 3.11, `PyQt5`, `PyMuPDF` |

## Kurulum (Pardus ETAP 23)

1. `tahtapdf_1.3.4_amd64.deb` dosyasını [proje sayfasından](https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/) veya GitHub **Releases** bölümünden indirin.
2. İsteğe bağlı bütünlük kontrolü (yayın sayfasındaki `SHA256SUMS.txt` ile karşılaştırın):
   ```bash
   sha256sum tahtapdf_1.3.4_amd64.deb
   ```
3. Dosyaya çift tıklayıp **Pardus Paket Kurucu** ile kurun veya uçbirimden:
   ```bash
   sudo dpkg -i tahtapdf_1.3.4_amd64.deb
   ```
4. Masaüstündeki **TahtaPDF** kısayolundan veya uygulama menüsünden açın. Komut satırından: `tahtapdf dosya.pdf`

**Kaldırma:** `sudo apt remove tahtapdf` (veya `sudo dpkg -r tahtapdf`).

## Kaynaktan Çalıştırma

```bash
python3 -m pip install -r requirements.txt   # PyQt5, PyMuPDF
python3 main.py [dosya.pdf]
```

Windows'ta `Baslat.bat` dosyası aynı işi yapar. Windows'ta OCR özelliği için isteğe bağlı olarak `python packaging/fetch_ocr_vendor.py` ile Tesseract indirilebilir.

## Kaynaktan `.deb` Paketi Derleme

Gömülü ikili bileşenler (toplam ~150 MB) Git deposunda tutulmaz; aşağıdaki betikler bunları resmî kaynaklardan indirir:

```bash
python packaging/build_deb.py --fetch-vendor      # PyMuPDF (Linux x86_64 / cp311) -> vendor/
python packaging/fetch_pyqt5_linux.py             # PyQt5 + Qt5 + Debian 12 XCB kütüphaneleri -> vendor_pyqt5_linux/
python packaging/fetch_ocr_vendor.py              # Debian 12 Tesseract + tessdata_fast -> vendor_ocr_linux/, tessdata/
python packaging/collect_licenses.py              # Üçüncü taraf lisans dosyaları ve envanter -> licenses/
python packaging/build_deb.py                     # dist/tahtapdf_1.3.4_amd64.deb
python tests/verify_deb.py                        # paket yapısı, lisans dosyaları ve bağımlılık doğrulaması
python packaging/make_release.py                  # dist/yayin/: .deb + kaynak arşivi + SHA256SUMS + tahtapdf.json
```

`build_deb.py` `dpkg-deb` gerektirmez; Windows'ta da çalışır.

## Testler

```bash
python tests/scan_encoding.py   # tüm kaynakların BOM'suz UTF-8 olduğunu doğrular
python tests/smoke_test.py      # başsız (offscreen) kapsamlı işlev testi
python tests/gui_real_test.py   # gerçek pencere ile açılış testi
python tests/verify_deb.py      # üretilen .deb paketinin doğrulaması
```

Son test sonuçları ve Pardus saha testi kayıtları: [`docs/TEST_RAPORU.md`](docs/TEST_RAPORU.md)

## Proje Yapısı

```text
main.py                  Başlatıcı (High-DPI, çökme kalkanı, gömülü bileşen yolları)
core/                    PDF motoru, çizim deposu, OCR/metin yaması, QR/bağlantı çözücü, biçim yükleyici, güncelleme
ui/                      Tuval, üst şerit, sunum hapı, yan menü, perde, kalem kutuları, diyaloglar
packaging/               .deb derleyici, gömülü bileşen indiricileri, lisans toplayıcı, yayın paketleyici
tests/                   Duman, GUI, kodlama ve paket doğrulama testleri
licenses/                Üçüncü taraf lisans metinleri ve Debian copyright dosyaları
docs/                    Kaynak kodu erişimi, test raporu, yayın ve başvuru belgeleri
```

## Lisans

TahtaPDF özgür yazılımdır. **GNU Affero Genel Kamu Lisansı sürüm 3 veya (tercihinize göre) sonraki herhangi bir sürümü** koşulları altında kullanabilir, inceleyebilir, değiştirebilir ve yeniden dağıtabilirsiniz. Program **hiçbir garanti olmaksızın** sunulur. Tam metin: [`LICENSE`](LICENSE). Her kaynak dosyada `SPDX-License-Identifier: AGPL-3.0-or-later` bildirimi bulunur.

Çevrimdışı `.deb` paketi; PyMuPDF (AGPL-3.0), PyQt5 (GPL-3.0), Qt 5 (LGPL-3.0), Tesseract OCR (Apache-2.0) ve Debian 12 kütüphanelerini **değiştirilmeden** içerir. Her bileşen kendi lisansına tabidir:

- Üçüncü taraf envanteri ve lisansları: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
- Karşılık gelen kaynak kodlarına erişim: [`docs/KAYNAK_KODU.md`](docs/KAYNAK_KODU.md)
- Uygulama içinden: **Bilgi → 📜 Lisans ve Bildirimler**

## Bilinen Sınırlamalar

- Paket yalnızca `amd64` mimarisi için derlenir.
- Gömülü Debian 12 kütüphaneleri paket hazırlandığı tarihteki sürümlerdir; sistem güncellemeleriyle otomatik güncellenmez. Yeni güvenlik güncellemeleri için paketin yeniden derlenmesi gerekir (bkz. [`docs/TEST_RAPORU.md`](docs/TEST_RAPORU.md)).
- DjVu desteği sistemde `ddjvu` (djvulibre-bin) bulunmasına bağlıdır.
- OCR doğruluğu taramanın kalitesine bağlıdır; düşük çözünürlüklü görsellerde hatalar olabilir.

## Katkı ve İletişim

Hata bildirimleri ve öneriler için GitHub **Issues** bölümünü, `hafizoglumhmt@gmail.com` e-posta adresini veya <https://www.hafizoglu.net> iletişim sayfasını kullanabilirsiniz. Katkılar aynı `AGPL-3.0-or-later` lisansı altında kabul edilir. Değişiklik geçmişi: [`CHANGELOG.md`](CHANGELOG.md)
