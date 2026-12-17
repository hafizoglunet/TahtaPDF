# GitHub'da Yayımlama Adımları

Bu belge TahtaPDF v1.3.2'ı GitHub'da herkese açık bir depo olarak yayımlamak için gereken adımları sıralar. Gömülü ikili bileşenler (`vendor*/`, `tessdata/`) ve `dist/` klasörü `.gitignore` ile depo dışında tutulur; `.deb` paketi **Releases** bölümüne ek dosya olarak yüklenir.

## 1. Depoyu Oluşturun

1. <https://github.com/new> adresinde yeni bir depo açın:
   - **Repository name:** `tahtapdf`
   - **Description:** `MEB etkileşimli tahtaları ve Pardus ETAP 23 için dokunmatik, çevrimdışı PDF ders ve sunum uygulaması`
   - **Public** seçin.
   - *Add a README / .gitignore / license* seçeneklerini **işaretlemeyin** (bu dosyalar projede hazır).
2. Depo adresi: `https://github.com/hafizoglunet/TahtaPDF` (bu adres uygulamaya ve belgelere şimdiden işlenmiştir).

## 2. Kaynak Kodunu Yükleyin

### Seçenek A — Git ile (önerilen)

Windows'ta Git kurulu değilse: `winget install --id Git.Git -e`

```powershell
cd <TahtaPDF_proje_dizini>
git config user.name "Mahmut HAFIZOĞLU"
git config user.email "hafizoglumhmt@gmail.com"
git init -b main
git add .
git status                      # vendor*, tessdata, dist, logs, .lnk, SURUM_HARITASI.md listede OLMAMALI
git commit -m "TahtaPDF v1.3.2"
git remote add origin https://github.com/hafizoglunet/TahtaPDF.git
git push -u origin main
git tag -a v1.3.2 -m "TahtaPDF v1.3.2"
git push origin v1.3.2
```

### Seçenek B — Tarayıcıdan yükleme

1. `dist/yayin/tahtapdf-1.3.2-kaynak.zip` dosyasını açın.
2. İçindeki `tahtapdf-1.3.2/` klasörünün **içeriğini** GitHub'da **Add file → Upload files** ile sürükleyip bırakın ve kaydedin. (Bu arşiv `.gitignore` kurallarına göre hazırlanmıştır.)

## 3. Depo Adresi Durumu

`https://github.com/hafizoglunet/TahtaPDF` adresi `core/__init__.py` (`APP_REPO_URL`), `/usr/share/doc/tahtapdf/copyright`, `tahtapdf.json` ve tüm belgelere işlenmiştir; yeniden derleme yapmanıza gerek yoktur.

## 4. Sürüm (Release) Oluşturun

1. Depoda **Releases → Draft a new release** seçin, etiket olarak `v1.3.2` seçin.
2. Başlık: `TahtaPDF v1.3.2`
3. Açıklamaya `CHANGELOG.md` içindeki 1.3.2 bölümünü yapıştırın.
4. `dist/yayin/` klasöründeki şu dosyaları ekleyin:
   - `tahtapdf_1.3.2_amd64.deb`
   - `tahtapdf-1.3.2-kaynak.tar.gz`
   - `SHA256SUMS.txt`
   - `THIRD_PARTY_NOTICES.md`
5. **Publish release** ile yayımlayın.

## 5. Önerilen Depo Ayarları

- **About → Topics:** `pardus`, `etap`, `pdf`, `etkilesimli-tahta`, `pyqt5`, `egitim`, `ocr`, `turkce`
- **About → Website:** `https://www.hafizoglu.net/tahtapdf-pardus-etap-akilli-tahta-pdf-uygulamasi/`
- GitHub lisansı `LICENSE` dosyasından otomatik olarak **AGPL-3.0** olarak algılar.
