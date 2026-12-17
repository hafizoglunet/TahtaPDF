# Pardus Depolarına Başvuru E-postası (Taslak)

> Rehberin yönlendirmesine göre başvuru **bilgi@pardus.org.tr** adresine e-posta ile yapılır. E-posta göndermek uygulamanın kabul edildiği anlamına gelmez. Göndermeden önce `docs/TEST_RAPORU.md` içindeki **Pardus saha testi** bölümünü doldurun ve köşeli parantezli alanları güncelleyin.

---

**Kime:** bilgi@pardus.org.tr
**Konu:** Uygulama önerisi — TahtaPDF 1.3.3 (etkileşimli tahta için çevrimdışı PDF ders aracı)

Merhaba,

Etkileşimli tahtalarda PDF ders materyalleriyle ders işleyen öğretmenler için geliştirdiğim **TahtaPDF** uygulamasını Pardus depolarına öneri olarak değerlendirmenize sunmak istiyorum.

**Uygulama adı:** TahtaPDF 1.3.3
**Amacı:** MEB etkileşimli tahtaları ve Pardus ETAP 23 için dokunmatik kullanıma göre tasarlanmış PDF ders ve sunum aracı. Soru odaklama ve kronometre, kalem/fosforlu/silgi, sınıf perdesi, çözümlü kopya kaydetme, çevrimdışı Türkçe OCR ile metin alma/düzenleme, karekod okuma ve EPUB/görsel/çizgi roman biçimlerini açma özellikleri vardır. Ekran klavyesini tetiklemeyen, 4 GB RAM'li Faz 1 tahtalarda akıcı çalışacak şekilde tasarlanmıştır.

**Lisans:** GNU AGPL-3.0-or-later (tüm kaynak dosyalarda SPDX bildirimi mevcut)
**Kaynak kodu:** https://github.com/hafizoglunet/TahtaPDF
**Proje sayfası ve paket:** https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/
**Paket:** `tahtapdf_1.3.3_amd64.deb` — `Depends: python3 (>= 3.10)`; PyMuPDF, PyQt5/Qt5, Debian 12 XCB kütüphaneleri ve Debian 12 Tesseract OCR paket içinde değiştirilmeden yer alır.

**Ekte / bağlantılarda paylaştıklarım:**
1. Lisans hazırlık özeti: `docs/LISANS_HAZIRLIK_OZETI.md`
2. Üçüncü taraf bileşen envanteri (sürüm ve lisanslarıyla): `THIRD_PARTY_NOTICES.md`, `licenses/third_party_manifest.json`
3. Kaynak koduna erişim açıklaması: `docs/KAYNAK_KODU.md`
4. Test sonuçları ve bilinen eksikler: `docs/TEST_RAPORU.md`
5. Kurulum ve çalıştırma belgesi: `README.md`

**Bilinen eksikler:** Paket yalnızca `amd64` içindir. Çevrimdışı kurulum için gömülen Debian 12 kütüphaneleri sistem güncellemeleriyle güncellenmez; depoya alınması değerlendirilirse sistem paketlerine (`python3-pyqt5`, `python3-fitz`, `tesseract-ocr-tur`) bağımlı, gömülü kütüphanesiz bir paket hazırlamaya açığım.

**İletişim:** Mahmut HAFIZOĞLU — hafizoglumhmt@gmail.com — https://www.hafizoglu.net

Değerlendirmeniz için teşekkür ederim.

Saygılarımla,
Mahmut HAFIZOĞLU
