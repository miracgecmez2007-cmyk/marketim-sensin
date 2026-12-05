# Sentinel-1 / Sentinel-2 uydu modülü – çalışma raporu

Tarih: 2 Aralık 2026 · Dal: `sentinel-modulu`; sizin onayınızla aynı gün ana dala (`main`) alındı. Push yapılmadı.

## Özet

Microsoft Planetary Computer'dan (hesap ve anahtar gerektirmeden) Sentinel-2 ve Sentinel-1 verisi alıp tarla bazında
NDVI, NDRE, NDMI, VV, VH ve VH/VV değerlerini zaman serisi olarak kaydeden modül eklendi. **141 otomatik testin hepsi
geçiyor**; hepsi internetsiz (sahte veri kaynağı, sahte STAC yanıtları ve yerel GeoTIFF dosyasıyla).

## Yapılanlar

| # | İstek | Durum | Nerede |
|---|---|---|---|
| – | Ayrı Git dalı | Yapıldı: `sentinel-modulu` | |
| – | Başlamadan veritabanı yedeği | Yapıldı (iki yedek, aşağıda) | `veri/` |
| – | Ayarlar `.env`'de, Git dışında | Yapıldı; `.env.ornek` yalnızca açıklama içerir, `.gitignore` `.env*` ve `logs/` dışlar | |
| – | Değiştirilebilir kaynak katmanı | Yapıldı: arayüz + Planetary Computer; Copernicus için yalnızca yeni bir sınıf gerekir | `uydu/kaynaklar/` |
| 1 | Tarla sınırı (GeoJSON) + tarih aralığı | Yapıldı: `tarlalar` tablosu, `POST /tarlalar`, gerçek alan hesabı (dekar), geçersiz sınır reddi | `app/semalar.py` |
| 2 | Bulut > %20 ele, SCL ile maskele | Yapıldı: STAC sorgusunda + ikinci kontrol; SCL'de yalnızca bitki (4) ve çıplak toprak (5); tarla içinde temiz piksel < %50 ise görüntü atlanır | `uydu/islem.py` |
| 3 | NDVI, NDRE, NDMI | Yapıldı (NDVI 10 m; NDRE, NDMI 20 m; işleme sürümü ≥ 04.00 için −1000 kayması) | `uydu/islem.py` |
| 4 | Sentinel-1 VV, VH, VH/VV | Yapıldı (doğrusal değerler, piksel bazında oran) | `uydu/islem.py` |
| 5 | Ortalama, min, maks, tarih; kaynak = sentinel-1 / sentinel-2 | Yapıldı: `uydu_olcumleri` (+ sağlayıcı, görüntü kimliği, geçerli piksel oranı, bulut oranı); aynı kayıt iki kez yazılmaz | `app/tablolar.py`, `uydu/kayit.py` |
| 6 | Zaman serisi sorgusu | Yapıldı: `zaman_serisi()` ve `GET /tarlalar/{id}/zaman-serisi` | |
| 7 | Günlük zamanlayıcı | Yapıldı: `python -m uydu.gunluk` (son kayıttan sonrasını arar) + Görev Zamanlayıcı betiği | `uydu/gunluk.py`, `araclar/uydu_gorevi_olustur.ps1` |
| 8 | Türkçe log, çökmeme | Yapıldı: `logs/uydu.log`; bağlantı/429 için artan beklemeli yeniden deneme (Retry-After'a uyar); görüntü yoksa bilgi iletisi; bir tarlanın hatası diğerlerini durdurmaz | `uydu/gunluk.py` |
| – | Uydu yalnızca ek özellik | Yapıldı: `ml/uydu_ozellikleri.py` (son 30 gündeki değerler); eğitime henüz bağlanmadı (aşağıda) | |
| – | Testler internetsiz | Yapıldı: 22 yeni uydu testi (toplam 141) | `tests/test_uydu.py` |
| – | README Türkçe kurulum ve kullanım | Yapıldı: "Uydu verisi" bölümü, ayarlar, API, klasör yapısı | `README.md` |

Ayrıca önceki oturumdan kalan README eksikleri tamamlandı (birim kuralı, doz şablonu, `doz_aktar` komutları).

## Bilerek atlananlar / yapılmayanlar

1. ~~Gerçek Planetary Computer'a canlı deneme yapılmadı.~~ **Sonradan yapıldı (2 Aralık 2026, sizin onayınızla)**:
   aşağıdaki "Canlı deneme" bölümüne bakın.
2. ~~Windows Görev Zamanlayıcı görevi oluşturulmadı.~~ **3 Aralık 2026'da sizin onayınızla kuruldu:** "KB TOPRAK uydu
   guncellemesi", her gün 20:30 (5 Aralık'ta 06:30'dan akşama alındı; bilgisayar o saatte kapalıysa açılınca çalışır; internet yoksa bekler). Elle bir kez
   başlatılıp denendi: sonuç kodu 0, hata yok. Kaldırmak için:
   `Unregister-ScheduledTask -TaskName "KB TOPRAK uydu guncellemesi" -Confirm:$false`
3. **PostgreSQL kurulmadı.** Kod PostgreSQL ile uyumlu (SQLAlchemy); geliştirmede önceki kararınızla SQLite kullanılıyor.
   **5 Aralık 2026 güncellemesi:** taşınabilir PostgreSQL 16.2 ile (kurulumsuz, geçici klasörde) 199 testin hepsi geçti;
   Alembic geçişleri ve `pg_dump` yedeği çalıştı. Kalıcı kurulum sunucu kararını bekliyor.
   Tarla sınırı GeoJSON metni olarak saklanıyor; PostGIS gerekmiyor (ileride eklenebilir). PostgreSQL'de henüz denenmedi.
4. **Uydu özellikleri model eğitimine bağlanmadı.** İşlev hazır ve test edildi; ama sentetik etiketlerin uyduyla ilişkisi
   olmadığı için şimdi eğitime eklemek anlamsız olurdu. Gerçek uydu + uzman etiketli veri biriktiğinde açılmalı.
5. **Copernicus Data Space kaynağı yazılmadı** (istenmedi; yalnızca geçişe hazır yapı istendi).
6. **Toprak analizi girişine `tarla_id` alanı eklenmedi.** Veritabanında alan var (`toprak_ornekleri.tarla_id`), ancak
   API'den analiz girerken tarla seçimi henüz yok.

## Karşılaşılan sorunlar ve çözümler

- **Kayan nokta yuvarlaması kaydı engelliyordu:** Tüm pikseller aynıyken ortalama, en düşük değerin milyarda biri
  kadar altında çıktı ve veritabanının "en düşük ≤ ortalama ≤ en yüksek" kısıtı kaydı reddetti. Testler yakaladı;
  sistem çökmedi, hatayı Türkçe logladı. Ortalama artık [en düşük, en yüksek] aralığına sabitleniyor.
- **pystac-client hata sınıfı:** `APIError` anahtar sözcüklü argüman almıyor; durum kodu nesneye sonradan ekleniyor.
  Hata dönüştürücü bunu doğru okuyor; test buna göre düzeltildi.
- **Veritabanı şeması:** Yeni tablolar ve `toprak_ornekleri.tarla_id` sütunu için geliştirme veritabanı taşındı.
  **Hiçbir kayıt silinmedi**; bütün tablolardaki satır sayıları aynı (5.001 örnek, 5.000 etiket, 3.036 öneri,
  2.117 geri bildirim, 1.535 hasat, v1 aktif ve "Miraç" onaylı). Yedekler:
  - `veri/kbtoprak_yedek_sentinel_oncesi_20261202_124304.db` (başlamadan önce, elle)
  - `veri/kbtoprak_yedek_20261202_124305.db` (taşıma aracının kendi yedeği)
- **Günlük iş denemesi** geliştirme veritabanında çalıştırıldı: kayıtlı tarla olmadığı için internete istek gitmedi;
  log doğru yazıldı ("0 tarla … 0 hata").

## Canlı deneme (2 Aralık 2026)

ÖRNEK Çukurova pamuk tarlası (1 numaralı tarla, 60,05 dönüm) için `python -m uydu.gunluk --tarla 1` çalıştırıldı.
Planetary Computer'a yalnızca bu ÖRNEK sınır ve tarih aralığı gitti; hesap / anahtar gerekmedi
(`sentinel-1-rtc` dahil).

**1. deneme – bulunan hata:** Görüntüler bulundu ama 39 görüntünün hiçbiri okunamadı. Neden: proje klasörünün adındaki
"Ş" (`HERŞEY`). Windows'ta GDAL'ın internet bileşeni (curl), yolu Türkçe karakterli sertifika dosyasını açamıyor;
üstelik bir kütüphane GDAL'ı bu dosyaya kendisi yönlendiriyordu. Sistem çökmedi, her görüntüyü Türkçe logladı.
Bu hata sahte verili testlerde görülemezdi; canlı deneme olmasa ilk gerçek tarlada ortaya çıkacaktı.

**Düzeltme:** Sertifika dosyası yolunda Türkçe karakter varsa dosya Türkçe karaktersiz bir klasöre
(`%LOCALAPPDATA%\kbtoprak\cacert.pem`) kopyalanıyor ve GDAL süreç genelinde ona yönlendiriliyor (GDAL görüntüyü
yardımcı iş parçacıklarıyla da okuduğu için yalnızca o anki işleme ayar vermek yetmedi). Bu hata yine olursa log artık
anlaşılır bir Türkçe ileti veriyor. 4 yeni test eklendi.

**2. deneme – başarılı:** 39 görüntü işlendi (13 Sentinel-2, 26 Sentinel-1), **117 ölçüm** kaydedildi, 0 hata,
yaklaşık 1,5 dakika. Aynı komut tekrar çalıştırılınca yeni görüntü olmadığı için 0 ölçüm yazdı (çoğaltma yok).

| Gösterge | Görüntü | Ortalama aralığı (tarih bazında) | Piksel |
|---|---|---|---|
| NDVI | 13 | 0,38 – 0,49 | 601 (10 m) |
| NDRE | 13 | 0,26 – 0,35 | 150 (20 m) |
| NDMI | 13 | 0,03 – 0,11 | 150 (20 m) |
| VV | 26 | 0,10 – 0,31 (doğrusal) | 601 |
| VH | 26 | 0,02 – 0,05 (doğrusal) | 601 |
| VH/VV | 26 | 0,16 – 0,28 | 601 |

Piksel sayıları 60 dönümle tutarlı (60.000 m² ≈ 600 adet 10 m piksel, 150 adet 20 m piksel). Ekim–Kasım aralığında
bütün Sentinel-2 görüntüleri tarla üzerinde bulutsuzdu. Tarla içinde NDVI 0,1 ile 0,9 arasında değişiyor: ÖRNEK sınır
gerçek bir parsele oturmadığı için birden fazla tarlayı / yolu kapsıyor olabilir. Bunlar **ÖRNEK konum** değerleridir;
gübre kararı için kullanılmaz.

## Varsayımlar (uzman / sizin onayınızı bekler)

- Tarla içinde temiz piksel oranı eşiği %50; ilk taramada geriye 60 gün.
- NDRE için B8A/B05, NDMI için B8A/B11 (ikisi de 20 m), NDVI için B08/B04 (10 m).
- SCL'de su (6) ve yetersiz sınıflandırılmış (7) pikseller de atılıyor.
- Sentinel-1'de değerler doğrusal saklanıyor (dB değil); VH/VV piksel bazında oran.

## Doğrulama

```bash
cd kb-toprak-model
.venv\Scripts\python -m pytest            # 141 test, internetsiz
.venv\Scripts\python -m uydu.gunluk       # günlük iş (tarla yoksa internete çıkmaz)
```

## Radar gecikmesi: ham görüntüyle geçici doldurma (5 Aralık 2026)

**Bulgu:** Test sırasında Sentinel-1 radarından 22 Kasım'dan beri yeni ölçüm gelmediği görüldü. Kod doğruydu: Planetary
Computer'daki arazi düzeltmeli koleksiyon (RTC) bu tarla için 21 Kasım'da kalmıştı; ham koleksiyonda (GRD) 3 Aralık'a
kadar görüntü vardı.

**Yapılan (sizin onayınızla):**
- `uydu/kaynaklar/grd.py`: ham görüntü yer kontrol noktalarıyla tarlaya yerleştirilir (ince plaka eğrisi, TPS),
  kalibrasyon ve termal gürültü tablolarıyla gamma0 hesaplanır.
- Günlük iş önce RTC'yi, sonra RTC'nin bittiği günden bugüne kadar olan çekimleri GRD'den **geçici** olarak işler.
  Aynı çekimin RTC'si gelince geçici ölçüm kullanımdan kaldırılır; **hiçbir kayıt silinmez**.
- Veritabanı: `on_isleme` (rtc / grd) ve `kullanimda` alanları; Alembic geçişi `0002`. Geliştirme veritabanı önce
  yedeklendi (`yedekler/20261205_201752`), sonra taşındı; 117 ölçümün hepsi korunup "rtc" olarak işaretlendi.
- Yönetim panelinde geçici ölçümler içi boş nokta, ipucunda ve tabloda "Geçici (ham radar)" notuyla gösteriliyor.

**Doğrulama:**
- Yerleştirme yöntemi seçimi (21 Kasım çekimi, RTC ile aynı çekim, 2,5 km alan): polinom ~200 m kayma verdi
  (piksel uyumu r = 0,13); TPS ile kayma ~20 m, piksel uyumu r = 0,93, değer oranı 0,994.
- Canlı çalıştırma: 26 Kasım – 3 Aralık arasındaki 6 GRD çekimi işlendi, 18 geçici ölçüm, 0 hata (~3 dakika).
  VH/VV ortalaması RTC'de 0,2224, GRD'de 0,2226; VV 0,11–0,20 (RTC son 2 hafta 0,10–0,20).
- 9 yeni test (toplam 197).

**Sınırlar:** GRD değerleri elipsoide göre gamma0'dır; Çukurova gibi düz arazide RTC'ye yakındır, eğimli arazide
sapabilir. Bu yüzden "geçici" sayılır ve RTC gelince değiştirilir.

## Sonraki adımlar (öneri)

1. ~~Bir deneme tarlasıyla canlı doğrulama.~~ **Yapıldı ve başarılı** (yukarıda "Canlı deneme"). Sıradaki: kendi
   gerçek tarlanızın sınırını `python -m araclar.tarla_ekle --dosya ... --ad ...` ile eklemek. Önceki not: ÖRNEK Çukurova pamuk tarlası (60,05 dönüm,
   `ornekler/ornek_tarla_cukurova.geojson`) `python -m araclar.tarla_ekle` ile geliştirme veritabanına **1 numaralı
   tarla** olarak eklendi (önce yedek: `veri/kbtoprak_yedek_ornek_tarla_oncesi_20261202_125041.db`). Deneme için tek
   komut: `.venv\Scripts\python -m uydu.gunluk --tarla 1`. Bu komut Planetary Computer'a yalnızca bu ÖRNEK sınırı ve
   tarih aralığını gönderir; toprak analizi, model veya müşteri verisi gönderilmez.
2. ~~Doğrulama başarılıysa Görev Zamanlayıcı görevini oluşturmak.~~ **Yapıldı** (3 Aralık 2026; 5 Aralık'tan beri her gün 20:30).
3. ~~Dalı inceleyip ana dala almak.~~ **Yapıldı** (2 Aralık 2026, sizin onayınızla; push yok).
