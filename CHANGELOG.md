# Değişiklik Geçmişi

Biçim: [Keep a Changelog](https://keepachangelog.com/tr-TR/1.1.0/) · Sürümleme: [SemVer](https://semver.org/lang/tr/)

## [1.3.1] — 2026-12-07

### Eklendi
- **2 Sayfa Yan Yana (Çift Sayfa / Kitap Görünümü):** Üst şeritte tek dokunuşlu **2 Sayfa** geçiş düğmesi, **Görünüm** menüsünde **İlk Sayfa Tek Kapak (`1 | 2-3`)** veya doğrudan ikili (`1-2 | 3-4`) eşleme seçeneği, `QSettings` kalıcılığı, 4 sayfalık `SlidingWindowCache` bellek koruması ve çift sayfada tam koordinatlı çizim/silgi/Odakla/OCR/QR desteği.

## [1.3.0] — 2026-12-07

### Eklendi
- Gömülü, çevrimdışı Türkçe Tesseract OCR (Debian 12 `tesseract-ocr` 5.3.0 + `tessdata_fast`) ile **Metni Al** ve zemin dokusu / yazı stilini koruyan **Metni Düzenle** (akıllı metin yaması).
- Çoklu biçim desteği: `.epub`, `.xps`, `.fb2`, `.djvu` (ddjvu varsa), `.jpg/.jpeg/.png/.gif/.tif/.tiff/.webp` (çoklu seçimde birleştirme) ve `.cbz/.cbr`; PDF dışı kaynaklar `<Dosya>_Cozumlu.pdf` olarak kaydedilir.
- Harici kütüphanesiz çevrimdışı karekod (QR), PDF bağlantısı ve metin içi web adresi okuyucu; tarayıcıyı gömülü Qt ortam değişkenlerinden arındırarak açar.
- `QSplitter` ile daraltılabilir **Sayfalar** yan menüsü ve 80'lik bağımsız küçük resim önbelleği.
- 4K ve `%125 / %150 / %200` ölçekte çakışmayan 3 kademeli duyarlı üst şerit (`PassThrough` ölçekleme).
- Pardus ETAP 23 masaüstü kısayolu ve varsayılan PDF okuyucu entegrasyonu.
- **Bilgi** penceresinde lisans özeti, **Lisans ve Bildirimler** ve **Kaynak Kodu** düğmeleri.
- `THIRD_PARTY_NOTICES.md`, `licenses/` (50 Debian paketi copyright dosyası + lisans metinleri), `docs/KAYNAK_KODU.md`; `.deb` içinde `/usr/share/doc/tahtapdf/copyright`.
- Tüm kaynak dosyalarda `SPDX-License-Identifier: AGPL-3.0-or-later` bildirimi.

### Değişti
- Paket tamamen bağımsız: PyQt5 + XCB kütüphaneleri gömülü, `Depends: python3 (>= 3.10)` dışında bağımlılık yok.
- Güncelleme kontrolü yalnızca `https://www.hafizoglu.net/versiyon/tahtapdf.json` adresini okur (`latest_version` / `version`); sonuç kesilmeden gösterilir ve **İndirme Sayfasını Aç** düğmesi eklenir.

### Düzeltildi
- 1–2 düzenlemeden sonra oluşan sessiz kapanma (çökme) sorunu.
- Yan menüde aşağı kaydırınca küçük resimlerin yüklenmemesi.
- Yan menünün PDF'in solunu kapatması.

## [1.2.0] — 2026-12-04

- Kesintisiz dikey sayfa akışı, kinetik kaydırma, 24 renkli kalem paleti ve saf `QPainter` vektör simgeleri. (Kararlı hat; ayrı dizinde sürdürülür.)
