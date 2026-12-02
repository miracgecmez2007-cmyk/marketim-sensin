# Sentinel-1 / Sentinel-2 uydu modülü – çalışma raporu

Tarih: 2 Aralık 2026 · Dal: `sentinel-modulu` (ana dala dokunulmadı, push yapılmadı)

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

1. **Gerçek Planetary Computer'a canlı deneme yapılmadı.** Plan, örnek bir tarla için tek bir okuma isteği öngörüyordu;
   "dışarıya proje verisi gönderme" kuralı nedeniyle atlandı. Kod gerçek kütüphanelerle yazıldı ve sahte yanıtlarla test
   edildi, ama gerçek servisle uçtan uca doğrulanmadı. **Sizin yapmanız önerilir:** README > "Uydu verisi > Kullanım"
   adımlarıyla bir deneme tarlası ekleyip `python -m uydu.gunluk --tarla 1` çalıştırın ve `logs/uydu.log`'a bakın.
   Özellikle `sentinel-1-rtc` koleksiyonunun anahtarsız erişilebilir olduğu bu denemede kesinleşir.
2. **Windows Görev Zamanlayıcı görevi oluşturulmadı.** Betik hazır (`araclar/uydu_gorevi_olustur.ps1`) ama bilgisayarın
   ayarını değiştirdiği için çalıştırılmadı; isterseniz siz çalıştırın.
3. **PostgreSQL kurulmadı.** Kod PostgreSQL ile uyumlu (SQLAlchemy); geliştirmede önceki kararınızla SQLite kullanılıyor.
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

## Sonraki adımlar (öneri)

1. Bir deneme tarlasıyla canlı doğrulama (yukarıda 1. madde). **Hazır:** ÖRNEK Çukurova pamuk tarlası (60,05 dönüm,
   `ornekler/ornek_tarla_cukurova.geojson`) `python -m araclar.tarla_ekle` ile geliştirme veritabanına **1 numaralı
   tarla** olarak eklendi (önce yedek: `veri/kbtoprak_yedek_ornek_tarla_oncesi_20261202_125041.db`). Deneme için tek
   komut: `.venv\Scripts\python -m uydu.gunluk --tarla 1`. Bu komut Planetary Computer'a yalnızca bu ÖRNEK sınırı ve
   tarih aralığını gönderir; toprak analizi, model veya müşteri verisi gönderilmez.
2. Doğrulama başarılıysa Görev Zamanlayıcı görevini oluşturmak.
3. Dalı inceleyip ana dala almak (birleştirme sizin onayınızla).
