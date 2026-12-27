# Değişiklik Geçmişi

Biçim: [Keep a Changelog](https://keepachangelog.com/tr-TR/1.1.0/) · Sürümleme: [SemVer](https://semver.org/lang/tr/)

## [1.3.4] — 2026-12-18

### Eklendi
- **Belirgin `↻ Döndür ▾` Düğmesi ve Dokunmatik Döndürme Menüsü:** Sol `Sayfalar` panelindeki küçük etiketsiz döndürme simgeleri kaldırılarak kontrastlı **`↻ Döndür ▾`** düğmesi eklendi. Açılır menüde **Bu Sayfa** *(çoklu seçimde "Seçili Sayfalar (N)")* ve **Tüm Sayfalar** bölümleri altında `90° Sağa`, `90° Sola` ve `180°` döndürme seçenekleri sunulur.
- **Açılışta Günde 1 Kez Sıfır-Kasma Otomatik Güncelleme Kontrolü:** Ana pencere açıldıktan 3500 ms sonra arka plan iş parçacığında (`daemon=True`, `timeout=3 sn`) günde en fazla 1 kez (`~/.config/tahtapdf/settings.json` -> `last_update_check_date`) `tahtapdf.json` kontrolü yapılır. Çevrimdışı tahtalarda tamamen sessizce sonlanır; yalnızca yeni sürüm bulunduğunda **Bilgi** düğmesinde rozet ve dersi bölmeyen tek tıkla kapatılabilir bildirim şeridi gösterilir.

### Düzeltildi
- **Döndürme Sonrası En-Boy Oranı Bozulması:** `FitzCompat.fast_page_size()` ve `PdfEngine` sayfa boyutu önbelleğinin döndürme (`set_rotation`) sonrası eski dikey/yatay ölçüleri koruması giderildi; tek sayfa, çoklu seçim ve tüm sayfaları döndürme işlemlerinde `page.rect` ölçüleri, `SlidingWindowCache` / `N+1` önbelleği ve `Sığdır` ölçeği yeni en-boy oranına göre anında güncellenir.

## [1.3.3] — 2026-12-17

### Eklendi
- **Hafif Karşılama Ekranı (Splash):** Pardus ETAP (GNOME) üzerinde uygulama/PDF açılırken görünen siyah pencereyi ortadan kaldıran koyu arduvaz + zümrüt/teal temalı anında açılan karşılama ekranı eklendi; ana pencere ve ilk sayfa tamamen boyanmadan ekrana basılmaz.
- **Üst Şerit `Dosya ▼` Menüsü (`Yazdır` Dahil) ve `Geri / İleri`:** Ayrı `Aç` ve `Kaydet` düğmeleri tek dokunmatik `Dosya ▼` menüsünde (Aç, Kaydet, Farklı Kaydet, Yazdır, Son Dosyalar) toplandı; `Geri` yanına `İleri` (`Ctrl+Y`, `Ctrl+Shift+Z`) ve boş yığında pasif görünüm eklendi.
- **Sıfır Başlangıç Maliyetli Sınıf Araçları (Tümü Lazy):** Son 100 belge için otomatik kaldığı sayfa hafızası, tek dokunuşla sayfa yer imi (yıldızlama + hızlı atlama), **Spot Işığı (Fener)** dairesel/dikdörtgen aydınlatma, sunum modunda sol/sağ kenar dokunuşuyla sayfa çevirme, 350 ms hareketsizlikte arka plan `N+1` sayfa ön-hazırlama, sıfır-kasma ani kapanma/elektrik kesintisi çizim kurtarma, seçim çubuğunda **Panoya Kopyala (Görsel)** & **PNG Kaydet**, tek dokunuşla **Boş Tahta** (beyaz / yeşil / kareli) geçişi ve **Koyu Kağıt (Ters Renk)** göz koruma modu eklendi.

### İyileştirildi
- **Tam Gecikmeli (Lazy) OCR Yüklemesi:** `tesseract` ikili/dil dosyası taraması ve OCR görüntü işleme modüllerinin uygulama açılışında ve normal PDF okuma/çizim sırasında hiç yüklenmemesi garanti altına alındı.

## [1.3.2] — 2026-12-17

### Eklendi
- **Kompakt Altlı Üstlü `+/-` Yakınlaştırma Bloğu:** Üst şeritte `Sığdır ▾` ile `2 Sayfa` düğmeleri arasına dar, dokunmatik dostu ve tüm duyarlı kademelere (`4K`, `%125`, `%150`, `%200`) uyumlu altlı üstlü `+` (Yakınlaştır) / `-` (Uzaklaştır) kontrolü eklendi.
- **Sunum Modunda Taşınabilir Küçültülmüş Kapsül:** Ek buton eklemeden doğrudan küçültülmüş kapsül üzerinde `< 8 px` kısa dokunuşla genişletme, `>= 8 px` basılı tutup sürüklemeyle ekran sınırları içinde serbest taşıma, `⋮⋮` 6 noktalı tutamaç ipucu ve el imleci geri bildirimi eklendi.
- **İletişim ve Paket Bakım E-postası:** `hafizoglumhmt@gmail.com` adresi **Bilgi / Hakkında** penceresine, `.deb` `Maintainer:` / DEP-5 `Upstream-Contact:` alanlarına ve proje belgelerine işlendi.

### İyileştirildi
- **Açılış ve Büyük PDF Yükleme Performansı:** Ağır modüller (`PyMuPDF/fitz`, OCR, QR, çoklu biçim dönüştürücüler ve diyaloglar) ihtiyaç anına (lazy-import) alındı; büyük PDF'lerde hızlı sayfa boyutu okuma, `QListWidget` tekbiçim satır düzeni ve arka plan USB taramasıyla ilk pencere açılışı ve dosya yükleme tepkisi hızlandırıldı.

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
