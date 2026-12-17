# hafizoglu.net Proje Sayfası İçeriği

Sayfa adresi: <https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/>

Aşağıdaki metin WordPress (veya benzeri) sayfa düzenleyicisine doğrudan yapıştırılabilir. `dist/yayin/` klasöründeki dosyaları sitenize yükledikten sonra bağlantı adreslerini kendi dosya yollarınızla güncelleyin.

---

## TahtaPDF — Etkileşimli Tahtalar İçin Çevrimdışı PDF Ders Aracı

TahtaPDF; MEB etkileşimli tahtaları ve Pardus ETAP 23 için geliştirilmiş, dokunmatik kullanıma göre tasarlanmış, **internetsiz kurulabilen** özgür bir PDF ders ve sunum uygulamasıdır. PDF ders kitabı ve soru bankalarını hızlıca açar; kalem, fosforlu kalem, silgi, sınıf perdesi, soru odaklama, çevrimdışı Türkçe OCR ve karekod okuma araçları sunar.

### İndir — Sürüm 1.3.2

| Dosya | Açıklama |
| :--- | :--- |
| `tahtapdf_1.3.2_amd64.deb` | Pardus ETAP 23 / Debian 12 kurulum paketi (çevrimdışı, ~70 MB) |
| `tahtapdf-1.3.2-kaynak.tar.gz` | Uygulamanın kaynak kodu |
| `SHA256SUMS.txt` | Dosya bütünlük özetleri |
| `THIRD_PARTY_NOTICES.md` | Pakete gömülü üçüncü taraf bileşenler ve lisansları |

Kaynak kodu GitHub'da: <https://github.com/hafizoglunet/TahtaPDF>  
İletişim ve geri bildirim: `hafizoglumhmt@gmail.com`

### Kurulum

1. `.deb` dosyasını indirin.
2. Çift tıklayıp **Pardus Paket Kurucu** ile kurun ya da uçbirimde: `sudo dpkg -i tahtapdf_1.3.2_amd64.deb`
3. Masaüstündeki **TahtaPDF** kısayolundan açın.

Paket yalnızca Pardus'ta yerleşik gelen `python3` paketine ihtiyaç duyar; ek paket veya internet bağlantısı gerekmez.

### Lisans

TahtaPDF özgür yazılımdır ve **GNU AGPL-3.0-or-later** lisansıyla dağıtılır. Programı kullanabilir, inceleyebilir, değiştirebilir ve lisans koşulları altında paylaşabilirsiniz. Program **hiçbir garanti olmaksızın** sunulur. Pakette PyMuPDF (AGPL-3.0), PyQt5 (GPL-3.0), Qt 5 (LGPL-3.0), Tesseract OCR (Apache-2.0) ve Debian 12 kütüphaneleri değiştirilmeden yer alır; ayrıntılar `THIRD_PARTY_NOTICES.md` dosyasındadır.

> TahtaPDF bağımsız bir gönüllü projesidir; Pardus depolarına veya MEB imajlarına kabul edilmiş resmî bir uygulama değildir.

### Güncelleme Dosyası

Uygulamanın **Bilgi → Güncelleme Kontrol Et** düğmesi yalnızca şu dosyayı okur:
`https://www.hafizoglu.net/versiyon/tahtapdf.json`

Her yeni sürümde `dist/yayin/tahtapdf.json` dosyasını bu adrese yükleyin (eski `tahtapdf.txt` artık kullanılmaz ve silinebilir).
