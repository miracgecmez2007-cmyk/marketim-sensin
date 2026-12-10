# KB TOPRAK model servisi

Toprak analizine (pH, organik madde, azot, fosfor, potasyum, nem, bölge, ürün) bakarak
gübre ve toprak iyileştirme önerisi veren, kullanıcı geri bildirimi ve hasat sonuçlarıyla
düzenli olarak yeniden eğitilen bir modelin arka uç (backend) servisi.

> **Geliştirme aşamasındadır.** Bu sürüm çiftçiye öneri vermek için kullanılmaz.
> Gerçek toprak analizi ve hasat verisi birikip model uzmanlarca doğrulanmadan
> hiçbir çıktısı karar için kullanılmamalıdır.

## Durum

| Adım | Konu | Durum |
|---|---|---|
| 1 | Proje yapısı (Python, FastAPI, veritabanı, ML paketleri) | Tamam |
| 2 | Veri şeması (toprak örneği, öneri, geri bildirim, hasat) | Tamam |
| 3 | Sentetik başlangıç verisi (açıkça "SENTETİK" etiketli) | Tamam |
| 4 | Başlangıç modeli: eğitim ve değerlendirme | Tamam |
| 5 | Kendini geliştirme döngüsü (eşik, karşılaştırma, onaylı devreye alma, sürüm kaydı, geri dönüş) | Tamam |
| 6 | Güvenlik katmanı (güvenli sınırlar, "uzmana danışın") | Tamam |
| 7 | API, testler, README | Tamam |

Otomatik testler: **212 test**, hepsi geçiyor ve internet gerektirmiyor (`.venv\Scripts\python -m pytest`).

### Haritadan tarla ekleme (10 Aralık 2026)

Yönetim panelinde **"Tarla haritası"**: kayıtlı tarlalar uydu görüntüsü üzerinde görünür (tıklayınca grafikleri açılır).

- **Yeni tarla çiz:** haritada tarlanın köşelerine sırayla tıklayın (canlı alan hesabı; "Son noktayı geri al"),
  "Çizimi bitir" → ad ve il yazıp "Tarlayı kaydet". Ya da **GeoJSON dosyası yükleyin** (tek tarla).
- Sunucu sınırı API ile aynı kurallarla denetler (kendini kesen çizim, 0,1–100.000 dönüm dışı alan ve aynı ad reddedilir)
  ve gerçek alanı hesaplar. Kayıttan sonra **"Uydu verisini şimdi getir"** son 60 günü arka planda işler; günlük iş de
  her akşam yeni tarlayı günceller.
- Güvenlik: kayıt yalnızca bu bilgisayardan (ya da yönetici anahtarıyla) ve panelin gönderdiği özel başlıkla
  (`X-KBT-Panel: 1`) yapılır; başka bir sitenin tarayıcı üzerinden istek göndermesi reddedilir.
- Harita: Leaflet 1.9.4 (BSD-2; `app/static/leaflet`, projede); altlık **Esri World Imagery** (uydu görüntüsü) ve
  **OpenStreetMap**, kaynak gösterimiyle. Altlık görüntüleri için internet gerekir. Panel yalnızca bu bilgisayarda
  kullanılan bir yönetim aracıdır; altlık hizmetlerinin ticari kullanım koşulları hukuk kontrol listesine eklendi (H10).

### Uydu geçiş takvimi (10 Aralık 2026)

Yönetim panelinde seçilen tarla için **"Yaklaşan uydu geçişleri"** kartı: önümüzdeki 14 günde Sentinel-2 (optik) ve
Sentinel-1 (radar) uydularının tarlayı görebileceği geçişler, Türkiye saatiyle. API: `GET /tarlalar/{id}/gecisler`.

- **Hesap:** Celestrak yörünge verisi (TLE) ile SGP4 yörünge hesabı (`skyfield`). Yörünge verisi `veri/tle/` klasörüne
  kaydedilir, günde en fazla bir kez yenilenir (günlük uydu işi de yeniler); internet yoksa son kayıt kullanılır.
- **Görüntü alabilir sayılan geçiş:** Sentinel-2 için tarla yer izinin iki yanındaki ~145 km'lik şeritte ve geçiş gündüz,
  kuzeyden güneye; Sentinel-1 için tarla uçuş yönünün sağında 345–620 km (IW tarama şeridi). Gündüz/gece güneşin gerçek
  yüksekliğiyle belirlenir.
- **Doğrulama (ÖRNEK Çukurova tarlası, 10 Kasım – 9 Aralık 2026):** optik 18 gerçek çekimin 18'i doğru gün ve uyduyla,
  radar 15 gerçek çekimin 15'i tahmin edildi. Sentinel-1A bu dönemde bölgede hiç görüntü almadığı (7 olası geçişin
  hiçbiri çekilmedi) için takvime alınmaz.
- Takvimdeki tarihler **olası geçiştir**: radar görüntüsü uydunun çekim planına, optik görüntü buluta bağlıdır.

### Model kritik testleri (5 Aralık 2026)

`python -m araclar.model_kritik_test --adet 3000 --rapor raporlar/model_kritik_test.md` aktif modeli veritabanının
**geçici kopyasında** dener (asıl veritabanı değişmez, internet gerekmez):

- **Güvenlik kuralları (A1–A10):** şemanın izin verdiği bütün aralıktan rastgele ve gerçekçi binlerce analizle; çökme,
  "uzmana danışın", sentetik uyarısı, alışılmadık girdide tahmin yürütmeme, "belirsiz" besine miktar vermeme, tuzluluk /
  pH gerekçeleri, güven eşiği, **miktarın güvenli üst sınırı asla aşmaması** (sınırı aşan bozuk doz tabloları bilerek
  eklenir), aynı girdi → aynı sonuç, üretimde sentetik modelin reddi.
- **Model davranışı (B1–B4):** sabit test setinde doğruluk, fazla / eksik tahmin yönü, güven kalibrasyonu ve eşik–kapsama;
  besin azalınca ihtiyacın azalmaması (tarımsal tutarlılık); ±%3 ölçüm farkına dayanıklılık; gürültüsüz kurala uyum.

İlk çalıştırma (v1, 4000 analiz): 10 güvenlik kuralının hepsi geçti, ihlal 0. Rapor: `raporlar/model_kritik_test_2026-12-05.md`.
Kuralların küçük sürümü her test çalıştırmasında da denenir (`tests/test_model_kritik.py`).

### Yerel yönetim paneli (4 Aralık 2026)

`kb-toprak-model\Paneli-Ac.bat` dosyasına çift tıklayın: servis başlar ve tarayıcıda **http://127.0.0.1:8077/panel**
açılır (pencereyi kapatınca servis kapanır). Panel:

- **Sistem durumu:** son uydu güncellemesi, son yedek, aktif model, veritabanı şema sürümü. Her biri "Tamam / Dikkat /
  Hata / Yok" etiketiyle; 36 saatten eski uydu çalışması ya da yedek "Dikkat" olur.
- **Tarlalar:** alan, ölçüm sayısı, son görüntü tarihi, son NDVI / NDMI / VH-VV.
- **Grafikler:** seçilen tarlanın NDVI, NDRE, NDMI, VV, VH, VH/VV değerleri tarihe göre; üzerine gelince (ya da ok
  tuşlarıyla) değer, en düşük / en yüksek ve bulut oranı; değerler tablo olarak da açılır. Radar göstergelerinde
  piksel uç değerleri (benekli gürültü) grafiğe çizilmez, tabloda durur.

Panel **yalnızca okur**, hiçbir kaydı değiştirmez; yalnızca bu bilgisayardan (`KBT_PANEL_IZINLI_ADRESLER`) ya da yönetici
anahtarıyla açılır. İnternetsiz çalışır (dış kütüphane yok).

### Eksik giderme (3 Aralık 2026)

| İş | Ne yapıldı | Nasıl kullanılır |
|---|---|---|
| Toprak analizine tarla seçimi | `POST /oneriler` isteğe bağlı `tarla_id` alır; tarla yoksa Türkçe **422** ve kayıt açılmaz. Yanıttaki `uydu` alanı tarlanın son 30 gündeki en yeni uydu değerlerini **yalnızca bilgi olarak** gösterir; ihtiyaç sınıfını ve miktarı değiştirmez (testle güvence altında). | `GET /tarlalar` ile listeden seçin; eski analizler için `PUT /toprak-ornekleri/{id}/tarla` (yönetici) |
| Günlük yedek | Veritabanının tutarlı kopyası (çalışan servisi durdurmadan) + model dosyaları zip + `bilgi.json`; yedek açılıp denetlenir. 14 günden eskiler silinir, en yeni 3 yedek her durumda kalır; yeni yedek alınamazsa eskilere dokunulmaz. | `python -m araclar.yedekle`; Görev Zamanlayıcı "KB TOPRAK gunluk yedek" her gün 20:00 (kuruldu; 5 Aralık'ta sabah internet olmadığı için akşama alındı) |
| Şema geçişleri (Alembic) | `migrations/` klasörü ve başlangıç sürümü `0001`. Boş veritabanı otomatik kurulur ve işaretlenir; eski sürümdeki veritabanına uygulama **dokunmaz**, günlüğe uyarı yazar. Geliştirme veritabanı yedek alınarak `0001` olarak işaretlendi. | `python -m araclar.sema_guncelle --kuru` (durum), `python -m araclar.sema_guncelle` (önce yedek, sonra güncelleme) |
| Çiftçi uçlarına anahtar ve istek sınırı | `KBT_ISTEMCI_ANAHTARLARI` ayarlıysa çiftçi uçları `X-Istemci-Anahtari` ister; **üretimde anahtarsız kapalı**. İstemci başına dakikada 60 istek (aşılırsa **429** + `Retry-After`); uydurma anahtarlarla sınır aşılamaz. | `.env`: `KBT_ISTEMCI_ANAHTARLARI=anahtar1,anahtar2` (her kooperatife ayrı, en az 16 karakter) |

### Birim netliği ve doz şablonu (2 Aralık 2026)

- Güvenli sınır ve doz tablolarında birim **yalnızca "kg/dönüm saf besin"** (veritabanı kısıtıyla korunur).
  Besinler **N, P2O5, K2O**; aktarma araçları "P", "K", "fosfor", "potasyum" yazımını reddeder
  ("fosforu P2O5 olarak yazın"). Şablonların ilk satırı uzman için `#` ile başlayan açıklamadır (aktarımda atlanır).
- **Doz şablonu:** `sablonlar/uzman_doz_tablosu.csv` (ürün, bölge, besin, ihtiyaç sınıfı, önerilen miktar, birim,
  uygulama zamanı, kaynak / not, onaylayan uzman). Önce güvenli sınır şablonu, sonra doz şablonu aktarılır:

  ```bash
  .venv\Scripts\python -m araclar.doz_aktar --dosya doz.csv --onay-tarihi 2026-12-10 --kuru
  .venv\Scripts\python -m araclar.doz_aktar --dosya doz.csv --onay-tarihi 2026-12-10 [--guncelle]
  ```

  Her miktar güvenli sınır tablosundaki üst sınırla kontrol edilir (bölgeye özel doz → o bölgenin, yoksa "Tümü"
  sınırı; "Tümü" dozu → o ürün + besindeki **en düşük** üst sınır). Aşan ya da sınırı tanımsız tek bir satır varsa
  **hiçbir satır yazılmaz**. Alt sınırın altı yalnızca uyarıdır. API'de `POST /doz-onerileri` aynı kontrolü yapar.
- **Gerçek test seti kuralı** (en az 50 örnek) API yeniden eğitimi ve döngü dışı onay yolları için de test edildi.

### v1 düzeltmeleri (1 Aralık 2026)

- **Kaynak alanı üç değerli:** `gercek` / `sentetik` / `test`. **Test** kayıtları (elle deneme, gösterim) eğitime
  hiç girmez. **Yeniden eğitim sayacı (200) yalnızca gerçek geri bildirimleri sayar**; sentetik ve test sayılmaz.
  Bugünkü Adana pamuk deneme kaydı (toprak örneği 5001, öneri 3036) `test` olarak işaretlendi.
- **İki test seti:**
  - **Sentetik test seti:** sabit dosyadaki sentetik kayıtlar (`model_kayitlari/test_seti.json`).
  - **Gerçek test seti:** yalnızca **gerçek, uzman etiketli ve hasat sonucu bilinen** kayıtlar. Gerçek kayıtların
    ~%25'i kimliğe göre sabit bir kuralla bu sete ayrılır ve (hasadı henüz bilinmese de) eğitime hiç girmez.
    Şu an **boş**.
  - **Gerçek test setinde en az 50 örnek olana kadar hiçbir yeni sürüm "daha iyi" sayılmaz** (`KBT_GERCEK_TEST_MIN`,
    varsayılan 50). Rapor ve karar gerekçesi bunu açıkça yazar. 50'ye ulaşınca aday ve aktif sürüm **aynı gerçek
    test setinde** karşılaştırılır.
- **Uzman şablonu:** `sablonlar/uzman_doz_ve_guvenli_sinir_tablosu.csv` ve `sablonlar/OKUBENI.txt`.
- **Güvenli sınır tablosunda bölge ve alt sınır:** her satır ürün + **bölge** (7 bölge veya "Tümü") + besin için
  **alt** (isteğe bağlı) ve **üst** sınır tutar. Öneride önce ilgili bölgenin satırı, yoksa "Tümü" satırı kullanılır.
  Üst sınır güvenlik sınırıdır (miktar asla aşmaz); alt sınır yalnızca kontroldür (doz tablosundaki miktar altındaysa
  "uzman tablosunu kontrol edin" notu düşülür, miktar yükseltilmez). Sınıfa göre miktar yine `doz_onerileri`'nden gelir.
- **Şablon aktarma:** doldurulmuş şablon önce denetlenir, tek satırda hata varsa hiçbir şey yazılmaz:

  ```bash
  .venv\Scripts\python -m araclar.sablon_aktar --dosya doldurulmus.csv --onaylayan "Ad Soyad" --onay-tarihi 2026-12-10 --kuru
  .venv\Scripts\python -m araclar.sablon_aktar --dosya doldurulmus.csv --onaylayan "Ad Soyad" --onay-tarihi 2026-12-10
  ```

  Üst sınırı boş satırlar atlanır; ondalık için virgül veya nokta; birim "kg/dönüm" olmalı; "kaynak / not" zorunlu;
  var olan ürün + bölge + besin satırı yalnızca `--guncelle` ile değiştirilir.
- **Geçiş aracı:** `python -m araclar.sqlite_sema_yenile [--test-ornek N …]` geliştirme SQLite veritabanını yedek alıp
  yeni şemaya taşır (kimlikler korunur) ve istenen kayıtları `test` yapar.

## Nasıl kullanılır? (adım adım)

Teknik olmayan okur için özet akış. Komutlar `kb-toprak-model` klasöründe çalıştırılır.

1. **Kurulum** (bir kez): aşağıdaki "Kurulum" bölümü.
2. **Başlangıç verisi** (geliştirme için, SENTETİK): `.venv\Scripts\python -m ml.sentetik_veri --adet 5000 --temizle`
3. **İlk model:** `.venv\Scripts\python -m ml.egitim` → `model_kayitlari/v1/rapor.md` raporunu okuyun.
4. **Onay:** rapor uygunsa `.venv\Scripts\python -m ml.dongu onayla v1 --kisi "Adınız Soyadınız"`.
   Onay olmadan sistem öneri vermez.
5. **Servisi başlatın:** `.venv\Scripts\python -m uvicorn app.main:app --port 8077`
   ve tarayıcıda `http://127.0.0.1:8077/docs` adresini açın: her ucu buradan deneyebilirsiniz.
6. **Günlük kullanım:** uygulama toprak analizini `POST /oneriler` ile gönderir; çiftçinin "işe yaradı / yaramadı"
   cevabı `POST /geri-bildirimler`, hasat verimi `POST /hasat-sonuclari` ile kaydedilir.
7. **Kendini geliştirme:** geri bildirimler eşiği (200) geçince yeni sürüm **kendiliğinden** eğitilir ve
   karşılaştırılır. Daha iyi değilse kendiliğinden reddedilir; daha iyiyse `ml.dongu durum` ile görür,
   isterseniz `onayla` ile devreye alırsınız. Sorun çıkarsa `geri-don` ile eski sürüme dönersiniz.
8. **Uzman tabloları:** ziraat mühendisi güvenli sınırları ve sınıf → miktar tablosunu yönetici uçlarıyla
   girene kadar sistem **miktar vermez**.

## Varsayımlar ve kararlar

- **Veritabanı:** Geliştirmede **SQLite** kullanılır (onay: 1 Aralık 2026). Kod SQLAlchemy ile
  yazıldığı için sunucuda **PostgreSQL**'e geçmek yalnızca `KBT_DATABASE_URL` ayarını değiştirmektir.
- **Veri:** Gerçek toprak verisi yok; başlangıçta yalnızca **sentetik** veri kullanılacak. Sentetik veriyi
  yazılan kurallar üretir; onunla eğitilen model ancak o kuralları öğrenir, gerçek tarlayı değil.
  Bu yüzden sentetik modelin her çıktısı "SENTETİK – karar için kullanmayın" olarak işaretlenecek.
- **Gübre miktarı:** Güvenli üst sınırlar bir ziraat mühendisi tarafından onaylı bir tablodan gelmelidir.
  Tablo onaylanana kadar sistem **kg cinsinden miktar vermez**; yalnızca ihtiyaç sınıfı
  (ör. "azot ihtiyacı: düşük / orta / yüksek") ve "uzmana danışın" uyarısı verir.
  Doz için her zaman ürün etiketi esastır.
- **Gizlilik (KVKK):** Bu servis veriyi sunucuda toplar (KB TOPRAK uygulaması bugün yalnızca cihazda tutar).
  Gerçek kullanıcı verisi alınmadan önce gizlilik metni güncellenmeli ve hukukçu onayı alınmalıdır.
- **Model devreye alma:** Yeni model, eskisinden aynı test setinde daha iyi olsa bile **yalnızca
  insan onayıyla** devreye alınır. Her sürüm saklanır; geri dönülebilir.

## Veri şeması

```
toprak_ornekleri ──< oneriler ──< geri_bildirimler
        │  │            │
        │  └──< hasat_sonuclari (oneri_id isteğe bağlı)
        └─── etiketler (örnek başına bir: "doğru" ihtiyaç sınıfları = eğitim hedefi)
model_surumleri ──< oneriler (hangi sürüm verdi)
model_olaylari   (eğitim, karşılaştırma, onay, red, geri dönüş kaydı)
guvenli_sinirlar (bağımsız; uzman onaylı üst sınırlar)
doz_onerileri    (bağımsız; uzman onaylı sınıf → miktar tablosu)
```

- Her tabloda **kaynak** alanı vardır: `gercek` veya `sentetik`. Sentetik veri gerçekle karıştırılmaz.
- Toprak örneği silinirse ona bağlı öneriler, geri bildirimler ve hasat kayıtları da silinir.
- Aynı anda yalnızca **bir** model sürümü `aktif` olabilir (veritabanı kısıtıyla korunur).
- `guvenli_sinirlar` tablosunda kaynak belge, onaylayan uzman ve onay tarihi zorunludur;
  aynı ürün ve besin için tek sınır olur. Tablo boşken öneriler miktar içermez.
- Değer aralıkları **ölçüm hatası** yakalamak içindir (ör. pH 70), tarımsal eşik değildir.
- Varsayım: geliştirmede şema değişiklikleri için geçiş (migration) aracı yoktur; gerçek veriyle
  sunucuya çıkmadan önce **Alembic** eklenecek.

### Veri sözlüğü (varsayılan birimler)

**toprak_ornekleri**

| Alan | Birim / değerler | Kabul aralığı |
|---|---|---|
| `kaynak` | `gercek` / `sentetik` | |
| `bolge` | 7 coğrafi bölge (Akdeniz, Ege, Marmara, İç Anadolu, Karadeniz, Doğu Anadolu, Güneydoğu Anadolu) | |
| `il`, `urun` | metin | |
| `numune_tarihi` | tarih | gelecekte olamaz |
| `ph` | pH (1:2,5 su) | 3–10 |
| `organik_madde_yuzde` | % | 0–30 |
| `toplam_azot_yuzde` | % | 0–2 |
| `fosfor_mg_kg` | yarayışlı fosfor (P), mg/kg | 0–500 |
| `potasyum_mg_kg` | değişebilir potasyum (K), mg/kg | 0–3000 |
| `nem_yuzde` | % | 0–100 |
| `ec_ds_m` | tuzluluk (EC), dS/m; isteğe bağlı | 0–50 |
| `kirec_yuzde` | kireç (CaCO₃), %; isteğe bağlı | 0–90 |

Varsayım: laboratuvar fosfor ve potasyumu kg/dönüm (P₂O₅, K₂O) olarak veriyorsa giriş sırasında
mg/kg'a çevrilmesi gerekir; dönüşüm aracı öneri adımında eklenecek.

**oneriler:** `azot_ihtiyaci`, `fosfor_ihtiyaci`, `potasyum_ihtiyaci` (`dusuk` / `orta` / `yuksek` / `belirsiz`),
`iyilestirmeler` (kod listesi: `toprak_analizini_yenile`, `organik_madde_artir`, `kirec_ve_mikro_besin_bak`,
`kireclemeyi_degerlendir`, `tuzluluk_yonetimi`, `sulama_duzenini_gozden_gecir`), `miktarlar_kg_da`
(sınırlar onaylanana kadar boş), `guven` (0–1), `uzmana_danis` (evet/hayır), `model_surum_id`.

**etiketler** (3. adımda eklendi): `ornek_id` (örnek başına bir), `azot_ihtiyaci`, `fosfor_ihtiyaci`,
`potasyum_ihtiyaci` (`dusuk` / `orta` / `yuksek`), `etiketleyen` (`sentetik_kural` veya uzmanın adı).
Neden ayrı tablo: öneriler modelin **çıktısıdır**; eğitim hedefi olarak kullanılırsa model kendi
hatalarını öğrenir. Gerçek veride etiketi ziraat mühendisi verir.

**geri_bildirimler:** `oneri_id`, `sonuc` (`ise_yaradi` / `yaramadi` / `emin_degilim`), `notlar`.

**hasat_sonuclari:** `ornek_id`, `oneri_id` (isteğe bağlı), `urun`, `sezon`, `verim_kg_da` (0–100.000),
`oneri_uygulandi`, `kontrol_verim_kg_da` (yan yana kontrol parseli, isteğe bağlı).

**model_surumleri:** `surum`, `durum` (`aday` / `aktif` / `arsiv` / `reddedildi`), `sentetik_veriyle`,
`egitim_veri_sayisi`, `metrikler`, `dosya_yolu`, `onaylayan`, `onay_tarihi`.

**guvenli_sinirlar:** `urun`, `bolge` (7 bölge veya `Tümü`), `besin` (`N` / `P2O5` / `K2O`), `alt_sinir_kg_da`
(isteğe bağlı, üst sınırdan büyük olamaz), `ust_sinir_kg_da` (saf besin, kg/dönüm), `kaynak_belge`, `onaylayan`,
`onay_tarihi`. Ürün + bölge + besin tekildir.

## Sentetik veri

> **Bu veri gerçek tarlaları temsil etmez.** Bölge dağılımları, etiket eşikleri, verim düzeyleri ve
> "önerinin işe yarama" olasılıkları sistemi sınamak için yazılmış **varsayımlardır**. Sentetik veriyle
> eğitilen model ancak bu kuralları öğrenir; çiftçiye öneri vermek için kullanılmaz.
> Her kayıt `kaynak = "sentetik"` ve "SENTETİK – gerçek ölçüm değildir" notu taşır.

Üretmek (önce eski sentetik kayıtları siler, gerçek kayıtlara dokunmaz):

```bash
.venv\Scripts\python -m ml.sentetik_veri --adet 5000 --tohum 42 --temizle
```

Aynı `--tohum` ile her zaman aynı veri üretilir.

### Nasıl üretiliyor?

1. **Bölge profili** (`ml/sentetik_veri.py`): 7 bölgenin her biri için pH, organik madde, fosfor, potasyum,
   tuzluluk ve nem dağılımı ile bölgedeki ürünler ve oranları. Değerler birbiriyle ilişkilidir:
   toplam azot ≈ organik madde / 17, yüksek pH'lı topraklarda kireç çok daha olası.
2. **Etiket kuralı** (`ml/etiket_kurali.py`): ihtiyaç sınıfları aşağıdaki **varsayımsal** eşiklerle verilir.
3. **Gürültü:** her besinde etiketlerin yaklaşık **%10**'u bir basamak kaydırılır. Gerçek hayattaki
   belirsizliği taklit eder; model yapay olarak %100 başarılı görünmez.
4. **Geçmiş öneriler ve geri bildirimler** (5. adımdaki döngüyü sınamak için): örneklerin %60'ına
   varsayımsal eski bir önericinin önerisi eklenir (her besinde %20 yanılır). Doğru öneri %75, yanlış öneri
   %35 olasılıkla "işe yaradı" alır; geri bildirimlerin %10'u "emin değilim".
5. **Hasat:** ürünün sentetik ortalama verimi (ör. buğday 320, pamuk 480 kg/dönüm) × rastgele değişim.
   Uygulanan doğru öneri sentetik verimi ~%3 artırır, yanlışı ~%2 düşürür. **Bu oranlar uydurmadır**;
   yalnızca döngünün "iyi öneriyi" ayırt edip edemediğini sınamak içindir.

### Sentetik etiket eşikleri (tarımsal tavsiye değildir)

| Besin | Ölçüm | İhtiyaç **yüksek** | **orta** | **düşük** |
|---|---|---|---|---|
| Azot | organik madde % | < 2,0 | 2,0 – 3,5 | > 3,5 |
| Fosfor | yarayışlı P, mg/kg | < 8 | 8 – 20 | > 20 |
| Potasyum | değişebilir K, mg/kg | < 150 | 150 – 300 | > 300 |

- Azot isteği yüksek ürünlerde (mısır, pamuk, domates, patates, şeker pancarı) organik madde eşikleri 0,5 puan yukarı kayar.
- pH > 8 **ve** kireç > %15 ise fosfor ihtiyacı bir basamak artar (fosfor alımı zorlaşır varsayımı).
- Toprak iyileştirme kodları: organik madde < %2 → `organik_madde_artir`; pH > 8 veya kireç > %15 →
  `kirec_ve_mikro_besin_bak`; pH < 5,5 → `kireclemeyi_degerlendir`; EC > 4 dS/m → `tuzluluk_yonetimi`;
  nem < %8 veya > %40 → `sulama_duzenini_gozden_gecir`.

### Üretilen veri (tohum 42, 5.000 örnek)

| | Sayı |
|---|---|
| Toprak örneği / etiket | 5.000 / 5.000 |
| Öneri / geri bildirim / hasat | 3.035 / 2.117 / 1.535 |

| Bölge | pH | Organik madde % | P mg/kg | K mg/kg | EC dS/m |
|---|---|---|---|---|---|
| Akdeniz | 7,68 | 1,73 | 14,3 | 350 | 0,77 |
| Ege | 7,39 | 1,95 | 17,0 | 331 | 0,59 |
| Marmara | 7,01 | 2,41 | 18,4 | 307 | 0,44 |
| İç Anadolu | 7,89 | 1,63 | 10,9 | 418 | 1,12 |
| Karadeniz | 5,89 | 3,52 | 11,7 | 238 | 0,32 |
| Doğu Anadolu | 7,31 | 2,65 | 9,4 | 332 | 0,48 |
| Güneydoğu Anadolu | 7,80 | 1,42 | 9,5 | 455 | 1,16 |

Sınıf dağılımı: azot ihtiyacı yüksek %57 / orta %33 / düşük %11; fosfor yüksek %36 / orta %48 / düşük %16;
potasyum yüksek %8 / orta %43 / düşük %49. Gerçekleşen gürültü: %9,2 – %9,8.

## Model: eğitim ve değerlendirme

```bash
.venv\Scripts\python -m ml.egitim            # yeni sürüm (v1, v2, …) eğitir, "aday" olarak kaydeder
.venv\Scripts\python -m ml.egitim --esik 0.7 # "belirsiz" güven eşiğini değiştirir
```

- **Model:** azot, fosfor ve potasyum için ayrı birer LightGBM sınıflandırıcı. Girdiler: bölge, ürün, pH,
  organik madde, toplam azot, fosfor, potasyum, nem, tuzluluk, kireç. Eğitimde görülmeyen ürün hata
  vermez, "bilinmiyor" sayılır.
- **Sabit test seti:** ilk eğitimde verinin %20'si bölgelere göre dengeli seçilir ve
  `model_kayitlari/test_seti.json` dosyasına yazılır. Sonraki bütün sürümler **aynı** örneklerle
  değerlendirilir; yeni gelen veri yalnızca eğitime girer.
- **Ölçüler:** doğruluk, hata oranı, makro F1, karışıklık tablosu, **bölge bazında doğruluk**, kapsama
  (modelin "belirsiz" demeden cevap verdiği oran) ve kapsananlarda doğruluk.
- **Karşılaştırma:** "her zaman en sık sınıf" (hiçbir şey öğrenmeyen yöntem) ve sentetik veriyi üreten
  etiket kuralının kendisi.
- **Kayıt:** her sürüm `model_kayitlari/vN/` altına `model.joblib`, `metrikler.json` ve Türkçe `rapor.md`
  olarak, ayrıca `model_surumleri` tablosuna **aday** olarak yazılır. Aynı sürüm adı ezilmez.
  Devreye alma 5. adımdaki onay akışıyla yapılır. (Bu klasör yerel veritabanına bağlı olduğu için Git'e girmez.)

### v1 sonuçları (sentetik veri, 4.000 eğitim / 1.000 test örneği)

| Besin | Doğruluk | Makro F1 | Kapsama | En sık sınıf | Etiket kuralı (tavan) |
|---|---|---|---|---|---|
| Azot | %91,3 | 0,895 | %98,9 | %58,1 | %91,8 |
| Fosfor | %89,6 | 0,889 | %98,9 | %47,1 | %90,0 |
| Potasyum | %91,7 | 0,900 | %99,5 | %47,2 | %91,8 |

Bölge bazında doğruluk %89,3 (Doğu Anadolu) ile %92,9 (Güneydoğu Anadolu) arasında. Model hiçbir örnekte
"düşük" ile "yüksek"i karıştırmadı; hatalar komşu sınıflar arasında.

**Nasıl okunmalı:** model sentetik kuralı neredeyse tamamen öğrenmiştir (tavan ~%91). Bu, sistemin doğru
çalıştığını gösterir; **gerçek tarlada işe yaradığını göstermez**.

**"Belirsiz" eşiği hakkında not:** sentetik veride hatalar rastgele etiket gürültüsünden gelir; hiçbir güven
ölçüsü bunları önceden ayıramaz. Bu yüzden eşik bu veride doğruluğu belirgin artırmaz (kapsama ~%99).
Daha büyük model ve olasılık kalibrasyonu (sigmoid, isotonic) denendi, fark yaratmadı; sade ayarlar seçildi.
Asıl "emin değilim" koruması 6. adımda eklenecek: alışılmadık girdiler (bilinmeyen ürün, eğitimde
görülmemiş uç değerler, eksik ölçüm) ve güvenli sınır kontrolü.

## Kendini geliştirme döngüsü

```
geri bildirim ──► eşik doldu mu? ──hayır──► bekle
                      │ evet
                      ▼
            yeni sürüm eğit (uzman etiketleri + "işe yaradı" zayıf etiketleri)
                      ▼
       aktif sürümle AYNI sabit test setinde karşılaştır
              │                          │
        daha iyi değil              daha iyi
              ▼                          ▼
   kendiliğinden "reddedildi"     "aday" – insan onayı bekler
                                         ▼ onay (kişi adı kaydedilir)
                               aktif ◄── eski aktif "arşiv"e gider
                                         ▲
                     geri dönüş: arşivdeki herhangi bir sürüm yeniden aktif yapılabilir
```

### Komutlar

```bash
.venv\Scripts\python -m ml.dongu durum                         # sürümler, aktif sürüm, eşik, son olaylar
.venv\Scripts\python -m ml.dongu kontrol                       # eşik dolduysa yeniden eğit
.venv\Scripts\python -m ml.dongu kontrol --zorla               # eşik dolmasa da yeniden eğit
.venv\Scripts\python -m ml.dongu onayla v2 --kisi "Ad Soyad"   # daha iyi bulunmuş adayı devreye al
.venv\Scripts\python -m ml.dongu geri-don v1 --kisi "Ad Soyad" # arşivdeki sürüme geri dön
.venv\Scripts\python -m ml.dongu reddet v3 --kisi "Ad Soyad" --neden "..."
```

API'de `POST /geri-bildirimler` her kayıttan sonra eşiği **arka planda** kontrol eder; `GET /model/durum`
döngünün durumunu gösterir. Yeni sürüm hiçbir zaman kendiliğinden devreye girmez.

### Kurallar ve varsayımlar

- **Eşik:** son eğitimden bu yana gelen geri bildirim sayısı `KBT_YENIDEN_EGITIM_ESIGI` (varsayılan 200) olunca.
- **Eğitim verisi:**
  - Uzman etiketleri (ağırlık 1).
  - "İşe yaradı" geri bildirimi alan öneriler **zayıf etiket** olur (ağırlık `KBT_ZAYIF_ETIKET_AGIRLIGI`, varsayılan 0,5):
    yalnızca örneğin uzman etiketi yoksa, öneride "belirsiz" yoksa ve aynı öneriye hiç "yaramadı" gelmemişse.
  - "Yaramadı" alan öneriler eğitime **girmez**; uzman incelemesi listesine düşer (`ml.veri.inceleme_listesi`).
  - Zayıf etiketler test setine asla girmez.
- **"Daha iyi" kuralı** (hepsi sağlanmalı): ortalama doğruluk en az **+0,5 puan**; hiçbir besinde
  **1 puandan**, hiçbir bölgede **2 puandan** fazla gerileme yok; test seti aynı. Aktif model yoksa
  ilk model "hep en sık sınıf" yönteminden her besinde en az **10 puan** iyi olmalıdır.
  Eşikler `KBT_KARSILASTIRMA_*` ayarlarıyla değiştirilebilir.
- **Onay:** yalnızca "aday" durumundaki ve "daha iyi" kararı almış sürüm onaylanır. Aday, onaylandığı
  anda aktif olan sürüme göre karşılaştırılmış olmalıdır; arada aktif sürüm değiştiyse yeniden eğitim gerekir.
- **Ortam:** `KBT_ORTAM=uretim` iken eğitim yalnızca **gerçek** veriyle yapılır ve **sentetik** veriyle
  eğitilmiş bir sürüm devreye alınamaz. Geliştirmede (`gelistirme`) sınama amacıyla izin verilir.
- **Olay kaydı:** eşik, eğitim, karşılaştırma, onay, red ve geri dönüş `model_olaylari` tablosuna kişi ve
  tarihle yazılır.
- **Sınır:** sabit test seti değişmezse sonradan eklenen yeni ürün/bölgedeki gelişme ölçülemez. Test seti
  yalnızca bilinçli bir kararla, yeni bir test seti sürümü olarak genişletilmelidir (henüz yapılmadı).
- **Eşzamanlılık:** aynı anda tek eğitim (işlem içi kilit). Birden çok sunucuda çalıştırılırsa veritabanı
  kilidi gerekecek.

### Gösterim (geliştirme veritabanının kopyasında, 1 Aralık 2026)

1. v1 onaylandı ve aktif oldu (kopyada; asıl veritabanında v1 **onayınızı bekliyor**).
2. 1.000 yeni sentetik örnek ve 424 geri bildirim eklendi → eşik (200) doldu → v2 kendiliğinden eğitildi.
3. v2 ortalama doğruluk %90,97, v1 %90,87: fark **+0,1 puan**, gereken +0,5 puan →
   v2 **kendiliğinden reddedildi**, v1 aktif kaldı.

Bu beklenen sonuçtur: model sentetik kuralın tavanına zaten ulaştığı için daha çok sentetik veri onu
belirgin iyileştiremez. Testlerde ayrıca eğitim etiketlerinin %60'ı bozulunca yeni sürümün daha kötü
çıkıp kendiliğinden reddedildiği doğrulanır.

## Güvenlik katmanı

Her öneri (`POST /oneriler`) modelden sonra `app/guvenlik.py` katmanından geçer:

1. **Aktif model yoksa öneri verilmez** (yanıt 503: "Henüz onaylanmış bir model yok … uzmana danışın").
2. **Alışılmadık girdi → bütün sınıflar "belirsiz":**
   - Ürün eğitim verisinde yok (ör. "Kivi").
   - Bölge–ürün eşleşmesi eğitimde en az 10 örnekle görülmemiş (ör. Karadeniz'de pamuk).
   - Sayısal bir değer eğitimde görülen aralığın (%0,5–%99,5 dilimi) dışında. Bu aralıklar eğitim sırasında
     modelle birlikte kaydedilir; aralık bilgisi olmayan eski bir modelde de bütün sınıflar "belirsiz" sayılır.
3. **Düşük güven → o besin "belirsiz"** (model güveni eşiğin altında).
4. **Miktar yalnızca iki uzman tablosuyla:** `doz_onerileri` (ürün + besin + sınıf → kg/dönüm) **ve**
   `guvenli_sinirlar` (ürün + besin → üst sınır). İkisi birden yoksa veya sınıf "belirsiz" ise miktar
   **verilmez** ve nedeni yazılır. Tablodaki miktar sınırı aşarsa **sınıra indirilir** ve bu açıkça belirtilir.
   Son kapı `guvenli_miktar()`: sınır yoksa ya da değerler geçersizse (eksi, sonsuz, tanımsız) miktar vermez;
   5.000 rastgele denemeyle hiçbir miktarın sınırı aşmadığı test edilir.
5. **"Uzmana danışın" her öneride vardır** (geliştirme aşaması varsayımı) ve gerekçeleri listelenir:
   alışılmadık girdi, düşük güven, tuzlu toprak (EC > 4 dS/m), pH < 5,0 veya > 8,5, eksik tuzluluk/kireç ölçümü,
   sentetik model.
6. **Sentetik model** önerileri "SENTETİK … karar için kullanmayın" uyarısı taşır; üretimde böyle bir model
   devreye alınamaz.
7. Her öneri, hangi model sürümünün verdiğiyle birlikte `oneriler` tablosuna yazılır.

Varsayımlar (uzman onayı bekler): EC 4 dS/m, pH 5,0 / 8,5 sınırları, %0,5–%99,5 aralık dilimi, bölge–ürün için
en az 10 örnek, toprak iyileştirme tetikleyicileri (organik madde < %2, pH > 8 veya kireç > %15, pH < 5,5,
EC > 4, nem < %8 veya > %40). İyileştirme metinleri talimat değil, "uzmanınızla değerlendirin" önerisidir.

### Örnek yanıt (sentetik v1, Adana pamuk, olağan analiz)

```json
{
  "model_surumu": "v1",
  "ihtiyac": {"azot_ihtiyaci": "yuksek", "fosfor_ihtiyaci": "orta", "potasyum_ihtiyaci": "dusuk"},
  "guven": {"azot_ihtiyaci": 0.934, "fosfor_ihtiyaci": 0.892, "potasyum_ihtiyaci": 0.774},
  "iyilestirmeler": [{"kod": "organik_madde_artir", "metin": "Organik madde düşük görünüyor: …"}],
  "miktarlar_kg_da": null,
  "miktar_aciklamalari": ["azot (N): Pamuk için uzman onaylı doz tablosu ve güvenli sınır yok; miktar verilmedi.", "…"],
  "uzmana_danisin": true,
  "uzmana_danisma_nedenleri": ["Model sentetik veriyle eğitildi."],
  "uyarilar": ["SENTETİK veriyle eğitilmiş model: bu öneri yalnızca sistemi sınamak içindir, karar için kullanmayın."],
  "not": "Doz ve uygulama için her zaman ürün etiketi ve ziraat mühendisi görüşü esastır."
}
```

Aynı analizde ürün "Kivi" yapılınca veya EC 6 dS/m girilince bütün sınıflar "belirsiz" olur ve gerekçe yazılır.

## Uydu verisi: Sentinel-1 ve Sentinel-2

Tarla bazında uydu göstergelerini zaman serisi olarak toplar. **Uydu verisi tek başına gübre miktarı
belirlemez**; yalnızca izleme ve modele ileride ek özellik içindir. Güvenli sınırlar ve uzman onayı aynen geçerlidir.

### Kaynak ve kurulum

- **Kaynak:** Microsoft Planetary Computer STAC API (`planetarycomputer.microsoft.com/api/stac/v1`).
  **Hesap ve API anahtarı gerekmez**; dosya adresleri `planetary-computer` kütüphanesiyle kısa süreli imzalanır.
- **Kütüphaneler:** `pystac-client`, `planetary-computer`, `rasterio` (tarlayı görüntüden kesme), `shapely`, `pyproj`
  — `requirements.txt` içinde; kurulum bölümündeki tek komut hepsini kurar.
- **Değiştirilebilir kaynak:** `uydu/kaynaklar/temel.py` arayüzü (`ara`, `bant_oku`). Copernicus Data Space'e geçmek için
  `uydu/kaynaklar/copernicus.py` yazılıp `kaynak_olustur()`'a eklenir ve `KBT_UYDU_SAGLAYICI` değiştirilir.
- **Ayarlar** `.env` dosyasında (Git'e girmez); örnek: `.env.ornek`. İsteğe bağlı `KBT_PC_ABONELIK_ANAHTARI`
  yalnızca daha yüksek istek limiti içindir.

### Ne hesaplanır?

| Uydu | Koleksiyon | Gösterge | Formül / not | Çözünürlük |
|---|---|---|---|---|
| Sentinel-2 | `sentinel-2-l2a` | NDVI (bitki sağlığı) | (B08 − B04) / (B08 + B04) | 10 m |
| Sentinel-2 | | NDRE (azot durumu göstergesi) | (B8A − B05) / (B8A + B05) | 20 m |
| Sentinel-2 | | NDMI (bitki su durumu) | (B8A − B11) / (B8A + B11) | 20 m |
| Sentinel-1 | `sentinel-1-rtc` | VV, VH, VH/VV | doğrusal geri saçılım (gamma0, arazi düzeltmeli); VH/VV piksel bazında | 10 m |
| Sentinel-1 | `sentinel-1-grd` (geçici) | VV, VH, VH/VV | RTC gelmeyen günler için ham görüntüden gamma0 (aşağıda) | 10 m |

- **Sentinel-2 bulut:** görüntü genelinde bulut oranı `KBT_UYDU_BULUT_MAX` (%20) ve üstü elenir. **SCL** ile yalnızca
  bitki (4) ve çıplak toprak (5) pikselleri tutulur; bulut (8, 9, 10), gölge (3), kar (11), su (6) ve geçersizler atılır.
  Tarla içinde temiz piksel oranı `KBT_UYDU_MIN_GECERLI_ORAN` (%50) altındaysa görüntü atlanır.
  İşleme sürümü 04.00 ve sonrası görüntülerde yansımaya −1000 kayması uygulanır.
- **Sentinel-1** bulut görmez: bulutlu günlerde toprak nemi ve bitki gelişimi takibi için VV, VH ve VH/VV kaydedilir.
- **Radar gecikmesi ve geçici doldurma (5 Aralık 2026):** Planetary Computer'da arazi düzeltmeli koleksiyon (RTC) yaklaşık
  iki hafta gecikiyor; ham koleksiyon (GRD) birkaç gün içinde geliyor. Günlük iş önce RTC'yi işler, sonra RTC'nin
  bittiği günden bugüne kadar olan çekimleri GRD'den **geçici** olarak doldurur (`on_isleme = grd`). Aynı çekimin RTC'si
  sonradan gelince geçici ölçüm **kullanımdan kaldırılır, silinmez** (`kullanimda = false`). Zaman serisi, panel ve model
  özellikleri yalnızca kullanımdaki ölçümleri kullanır; geçici ölçümler panelde içi boş nokta ve "Geçici" notuyla görünür.
  Kapatmak için `KBT_UYDU_S1_GRD_TAMAMLA=false`.
  - **Yöntem:** görüntü, yer kontrol noktalarıyla ince plaka eğrisi (TPS) kullanılarak tarla ızgarasına yerleştirilir;
    gamma0 = (DN² − termal gürültü) / A_gamma² (kalibrasyon ve gürültü tabloları ürünün XML dosyalarından).
  - **Doğrulama (21 Kasım 2026 çekimi, Çukurova, 2,5 km alan):** aynı çekimin RTC değeriyle oran 0,994; piksel uyumu
    r = 0,93 (3×3 ortalamayla); kalan konum farkı ~20 m. Polinom yerleştirme ~200 m kayma verdiği için kullanılmaz.
    Düz arazide RTC'ye yakındır; eğimli arazide sapabilir.
- Her görüntü ve gösterge için **ortalama, en düşük, en yüksek, tarih**, geçerli piksel oranı ve (S2) bulut oranı
  `uydu_olcumleri` tablosuna yazılır; `kaynak` = `sentinel-1` / `sentinel-2`. Aynı tarla + görüntü + gösterge ikinci kez yazılmaz.

### Kullanım

1. **Tarla ekleyin.** En kolayı GeoJSON dosyasından (internete çıkmaz; aynı adda tarla varsa yenisini eklemez):

   ```bash
   .venv\Scripts\python -m araclar.tarla_ekle                    # ÖRNEK Çukurova pamuk tarlası, 60 dönüm
   .venv\Scripts\python -m araclar.tarla_ekle --dosya tarlam.geojson --ad "Kuzey parsel" --il Adana
   .venv\Scripts\python -m araclar.tarla_ekle --kuru             # yalnızca denetle
   ```

   `ornekler/ornek_tarla_cukurova.geojson` **ÖRNEK** bir sınırdır (Yüreğir ovasında yaklaşık konum, 300 m x 200 m);
   gerçek bir tarla değildir. Kendi tarlanızın sınırını Google Earth'te çizip KML'i GeoJSON'a çevirerek ya da
   geojson.io'da çizerek aynı biçimde kaydedebilirsiniz. Komut eklenen tarlanın numarasını yazar.

   API ile (yönetici anahtarıyla; GeoJSON Polygon, WGS84 [boylam, enlem]):

   ```powershell
   $tarla = '{"ad":"Örnek tarla","il":"Adana","sinir_geojson":{"type":"Polygon","coordinates":[[[35.300,37.000],[35.301,37.000],[35.301,37.001],[35.300,37.001],[35.300,37.000]]]}}'
   Invoke-RestMethod http://127.0.0.1:8077/tarlalar -Method Post -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($tarla)) -Headers @{ "X-Yonetici-Anahtari" = $env:KBT_YONETICI_ANAHTARI }
   ```

2. **Görüntüleri işleyin:** ilk çalıştırmada son `KBT_UYDU_ILK_GUN` (60) gün, sonrakilerde yalnızca son kayıttan sonrası aranır.

   ```bash
   .venv\Scripts\python -m uydu.gunluk            # bütün aktif tarlalar
   .venv\Scripts\python -m uydu.gunluk --tarla 1  # tek tarla
   ```

   API'den: `POST /tarlalar/{id}/uydu-guncelle` (yönetici).
3. **Zaman serisi:** `GET /tarlalar/{id}/zaman-serisi?gosterge=ndvi&baslangic=2026-09-01&bitis=2026-12-01`
   (`ndvi`, `ndre`, `ndmi`, `vv`, `vh`, `vh_vv`).
4. **Her gün otomatik:** Windows Görev Zamanlayıcı görevi (siz çalıştırdığınızda oluşturulur):

   ```bash
   powershell -ExecutionPolicy Bypass -File araclar\uydu_gorevi_olustur.ps1 -Saat 20:30
   ```

### Hatalar ve günlük (log)

Bütün iletiler Türkçe ve `logs/uydu.log` dosyasında (1 MB'ta yeni dosya, 5 eski dosya saklanır; Git'e girmez):

- **Bağlantı kesintisi / zaman aşımı / sunucu hatası:** artan beklemeyle (30, 60, 120 sn) en çok `KBT_UYDU_DENEME_SAYISI` (4) deneme.
- **İstek limiti (429):** sunucunun bildirdiği süre (Retry-After) kadar beklenip yeniden denenir.
- **Uygun (bulutsuz) görüntü yok:** hata değildir; "… uygun yeni görüntü (bulut oranı %20'nin altında) bulunamadı" diye yazılır.
- Bir görüntüdeki, bir tarladaki ya da veritabanındaki hata **işi çökertmez**; sonunda özet yazılır.
- **Klasör adında Türkçe karakter (ör. `HERŞEY`):** Windows'ta GDAL, yolu Türkçe karakterli sertifika dosyasını
  açamaz. Kod bunu kendisi çözer: dosyayı `%LOCALAPPDATA%\kbtoprak\cacert.pem` konumuna kopyalayıp onu kullanır.
  Logda yine "Türkçe karakter olabilir" iletisi görürseniz projeyi adında Türkçe karakter olmayan bir klasöre taşıyın.

Canlı deneme (2 Aralık 2026, ÖRNEK Çukurova tarlası, son 60 gün): 39 görüntü, 117 ölçüm, 0 hata (ayrıntı `RAPOR.md`).

### Model ile ilişkisi

`ml/uydu_ozellikleri.py`, tarlaya bağlı bir toprak analizi için analiz tarihinden önceki 30 gündeki en yeni
NDVI/NDRE/NDMI/VV/VH/VH-VV değerlerini verir (`toprak_ornekleri.tarla_id`). **Şimdilik eğitimde kullanılmıyor:**
sentetik etiketlerin uyduyla ilişkisi yok; model ancak gerçek uydu verisi ve uzman etiketi birlikte biriktiğinde bu
özelliklerden anlamlı bir şey öğrenebilir. Eklendiğinde de uydu verisi miktarı tek başına belirlemez.

## Kurulum (Windows)

Python 3.12 gerekir.

```bash
cd kb-toprak-model
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Çalıştırma

```bash
.venv\Scripts\python -m uvicorn app.main:app --port 8077
```

Tarayıcıda: `http://127.0.0.1:8077/panel` (yönetim paneli), `http://127.0.0.1:8077/saglik` (servis durumu) ve
`http://127.0.0.1:8077/docs` (API belgesi). Kısayol: `Paneli-Ac.bat`.

## Testler

```bash
.venv\Scripts\python -m pytest
```

Testler her seferinde geçici bir veritabanı kullanır; gerçek verilere dokunmaz.

**PostgreSQL'de çalıştırmak:** `KBT_TEST_PG` ayarlanırsa her test kendi geçici PostgreSQL veritabanını alır ve sonunda
siler (yönetici bağlantı adresi; ör. `postgresql+psycopg://kullanici@127.0.0.1:5432/postgres`):

```powershell
$env:KBT_TEST_PG = "postgresql+psycopg://kullanici@127.0.0.1:5432/postgres"
.venv\Scripts\python -m pytest
```

5 Aralık 2026'da PostgreSQL 16.2 ile denendi: **199 testin hepsi geçti**; Alembic geçişleri (0001 → 0002, geri alma,
yeniden kurma) tablo tanımlarıyla birebir uyuştu; `pg_dump` ile günlük yedek alındı. Deneme taşınabilir bir PostgreSQL
ile geçici klasörde yapıldı; bilgisayara kurulum yapılmadı.

## Ayarlar

Ayarlar ortam değişkenlerinden veya `kb-toprak-model/.env` dosyasından okunur (`.env` Git'e girmez):

| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `KBT_DATABASE_URL` | `sqlite:///.../veri/kbtoprak.db` | PostgreSQL örneği: `postgresql+psycopg://kullanici:sifre@sunucu:5432/kbtoprak` |
| `KBT_MODEL_KLASORU` | `model_kayitlari/` | Model sürümlerinin saklandığı klasör |
| `KBT_ORTAM` | `gelistirme` | `uretim`: yalnızca gerçek veriyle eğitim, sentetik model devreye alınamaz |
| `KBT_YENIDEN_EGITIM_ESIGI` | `200` | Son eğitimden bu yana kaç geri bildirimde yeniden eğitim başlar |
| `KBT_KARSILASTIRMA_MIN_ARTIS` | `0.005` | Yeni sürümün ortalama doğrulukta en az bu kadar önde olması (0,5 puan) |
| `KBT_KARSILASTIRMA_MAX_BESIN_GERILEME` | `0.01` | Bir besinde izin verilen en fazla gerileme (1 puan) |
| `KBT_KARSILASTIRMA_MAX_BOLGE_GERILEME` | `0.02` | Bir bölgede izin verilen en fazla gerileme (2 puan) |
| `KBT_GERCEK_TEST_MIN` | `50` | Gerçek test setinde bu kadar örnek olana kadar hiçbir sürüm "daha iyi" sayılmaz (0 yalnızca geliştirme/test için) |
| `KBT_ILK_MODEL_MIN_USTUNLUK` | `0.10` | İlk model, "en sık sınıf" yönteminden her besinde en az bu kadar iyi olmalı |
| `KBT_ZAYIF_ETIKET_AGIRLIGI` | `0.5` | "İşe yaradı" geri bildiriminden türetilen etiketlerin eğitim ağırlığı |
| `KBT_UYDU_SAGLAYICI` | `planetary-computer` | Uydu veri sağlayıcısı (ileride `copernicus`) |
| `KBT_UYDU_BULUT_MAX` | `20` | Sentinel-2 görüntü geneli bulut oranı üst sınırı (%) |
| `KBT_UYDU_MIN_GECERLI_ORAN` | `0.5` | Tarla içinde temiz piksel oranı bunun altındaysa görüntü atlanır |
| `KBT_UYDU_ILK_GUN` | `60` | Tarlanın ilk taramasında geriye kaç gün bakılır |
| `KBT_UYDU_DENEME_SAYISI` / `KBT_UYDU_ILK_BEKLEME_SN` | `4` / `30` | Bağlantı ve istek limiti hatalarında yeniden deneme |
| `KBT_UYDU_TLE_KLASORU` / `KBT_UYDU_TLE_INTERNET` / `KBT_UYDU_GECIS_GUN` | `veri/tle` / `true` / `14` | Geçiş takvimi: yörünge verisi klasörü, indirme izni, kaç gün ileri |
| `KBT_UYDU_S1_GRD_TAMAMLA` | `true` | RTC gecikirken radar ölçümlerini ham görüntüden (GRD) geçici olarak doldur |
| `KBT_PC_ABONELIK_ANAHTARI` | (yok) | İsteğe bağlı; gerekmez |
| `KBT_YONETICI_ANAHTARI` | (yok) | Yönetici uçlarının anahtarı (en az 16 karakter); yoksa yönetici uçları kapalı |
| `KBT_ISTEMCI_ANAHTARLARI` | (yok) | Çiftçi uçları anahtarları, virgülle (her biri en az 16 karakter); yoksa geliştirmede açık, üretimde kapalı |
| `KBT_ISTEK_SINIRI_DAKIKA` | `60` | İstemci başına dakikalık istek sınırı (0: sınır yok; yalnızca geliştirme) |
| `KBT_YEDEK_KLASORU` / `KBT_YEDEK_SAKLAMA_GUN` | `yedekler/` / `14` | Günlük yedek klasörü ve saklama süresi |
| `KBT_PANEL_IZINLI_ADRESLER` | `127.0.0.1,::1,localhost` | Yönetim paneline anahtarsız girebilen adresler |

## Klasör yapısı

```
kb-toprak-model/
  app/
    __init__.py      sürüm bilgisi
    config.py        ayarlar
    db.py            veritabanı bağlantısı ve tablo oluşturma
    sabitler.py      bölge, ihtiyaç sınıfı, kaynak gibi sabit listeler
    tablolar.py      veritabanı tabloları ve kısıtları
    semalar.py       API girişlerinin doğrulanması
    servis.py        iş kuralları (öneri üretimi, geri bildirim kaydı, eşik kontrolü)
    guvenlik.py      güvenlik katmanı (alışılmadık girdi, uyarılar, güvenli miktar)
    hatalar.py       Türkçe hata iletileri ve utf-8 yanıtlar
    erisim.py        çiftçi uçları: istemci anahtarı ve istek sınırı
    panel.py / panel.html  yerel yönetim paneli (bilgi, grafikler, tarla haritası ve tarla ekleme)
    static/leaflet/  harita kitaplığı Leaflet 1.9.4 (BSD-2 lisansı dosyada)
    main.py          FastAPI uygulaması ve uçlar
  ml/
    etiket_kurali.py sentetik veri için etiket ve iyileştirme kuralları (varsayımsal eşikler)
    sentetik_veri.py SENTETİK veri üreteci ve komut satırı aracı
    veri.py          eğitim verisinin okunması ve sabit test seti
    egitim.py        eğitim, değerlendirme, karşılaştırma, sürüm kaydı ve rapor
    dongu.py         kendini geliştirme döngüsü: eşik, karşılaştırma, onay, red, geri dönüş
  araclar/
    sqlite_sema_yenile.py  geliştirme veritabanını yeni şemaya taşıma, kayıtları "test" yapma
    sablon_aktar.py        doldurulmuş uzman şablonunu denetleyip güvenli sınır tablosuna aktarma
    doz_aktar.py           doz şablonunu güvenli sınır kontrolüyle doz tablosuna aktarma
    sablon_ortak.py        iki şablonun ortak katı kuralları (birim, besin, bölge, sayı)
    yedekle.py             günlük yedek (veritabanı + modeller), denetim ve eski yedek temizliği
    yedek_gorevi_olustur.ps1  günlük yedek için Windows Görev Zamanlayıcı görevi
    sema_guncelle.py       şema geçişleri: önce yedek, sonra Alembic güncellemesi
    model_kritik_test.py   model ve güvenlik katmanı için kritik testler (veritabanı kopyasında, rapor üretir)
    tarla_ekle.py          GeoJSON dosyasından uydu takibi için tarla ekleme
    uydu_gorevi_olustur.ps1  günlük uydu işi için Windows Görev Zamanlayıcı görevi
  uydu/
    kaynaklar/temel.py     veri kaynağı arayüzü (değiştirilebilir sağlayıcı)
    kaynaklar/planetary.py Microsoft Planetary Computer kaynağı
    kaynaklar/grd.py       Sentinel-1 ham radar (GRD): GCP ile yerleştirme, kalibrasyon, gürültü düşme
    islem.py               NDVI / NDRE / NDMI, SCL maskesi, VV / VH / VH-VV
    kayit.py               ölçüm kaydı ve zaman serisi
    gunluk.py              günlük güncelleme, yeniden deneme, Türkçe log
    gecis.py               uydu geçiş takvimi: yörünge verisi önbelleği, geçiş ve tarama şeridi hesabı
  sablonlar/
    uzman_doz_ve_guvenli_sinir_tablosu.csv  ziraat mühendisinin dolduracağı şablon
    OKUBENI.txt                             şablonun nasıl doldurulacağı
  ornekler/
    ornek_tarla_cukurova.geojson  ÖRNEK tarla sınırı (canlı uydu denemesi için)
  Paneli-Ac.bat      servisi başlatıp yönetim panelini tarayıcıda açar
  migrations/        Alembic şema geçişleri (versions/0001_baslangic.py ...); ayarları alembic.ini
  yedekler/          günlük yedekler (Git'e girmez)
  tests/             otomatik testler
  veri/              yerel SQLite dosyası (Git'e girmez)
  model_kayitlari/   eğitilmiş model sürümleri
  requirements.txt   sabitlenmiş paket sürümleri
```

## API uçları

Bütün uçlar ve örnek gövdeler: servis çalışırken `http://127.0.0.1:8077/docs`. Yanıtlar `application/json; charset=utf-8`.

### Çiftçi / kooperatif uygulaması uçları

`KBT_ISTEMCI_ANAHTARLARI` ayarlıysa `X-Istemci-Anahtari` başlığı gerekir (yoksa **401**); üretimde anahtar
tanımlı değilse bu uçlar kapalıdır (**403**). İstemci başına dakikada `KBT_ISTEK_SINIRI_DAKIKA` (60) istek;
aşılırsa **429** ve `Retry-After`. `/saglik` her zaman açık ve sınırsızdır.

| Uç | Yöntem | Açıklama |
|---|---|---|
| `/saglik` | GET | Servis, ortam, veritabanı, aktif model, yönetici uçlarının açık/kapalı olduğu |
| `/oneriler` | POST | Toprak analizi (+ isteğe bağlı `tarla_id`) → güvenlik katmanından geçmiş öneri (aktif model yoksa **503**) |
| `/oneriler/{id}` | GET | Kaydedilmiş öneri ve hangi model sürümünün verdiği |
| `/toprak-ornekleri/{id}` | GET | Kaydedilmiş toprak analizi |
| `/geri-bildirimler` | POST | `oneri_id`, `sonuc` (`ise_yaradi` / `yaramadi` / `emin_degilim`), `notlar`; eşik dolarsa arka planda yeniden eğitim |
| `/hasat-sonuclari` | POST | `ornek_id`, `oneri_id`, `urun`, `verim_kg_da`, `oneri_uygulandi`, `kontrol_verim_kg_da` |
| `/model/durum` | GET | Sürümler, aktif sürüm, eşik durumu, son 10 olay (yalnızca okuma) |
| `/tarlalar` | GET | Kayıtlı tarlalar (analiz girerken tarla seçmek için) |
| `/tarlalar/{id}` | GET | Tarla bilgisi ve uydu ölçüm sayıları |
| `/tarlalar/{id}/gecisler` | GET | Önümüzdeki 14 günde tarlayı görebilecek Sentinel geçişleri (olası görüntü tarihleri) |
| `/tarlalar/{id}/zaman-serisi` | GET | `gosterge` (ndvi, ndre, ndmi, vv, vh, vh_vv), `baslangic`, `bitis` |

Hasat kuralları: ürün, toprak örneğindeki ürünle aynı olmalı; öneri o örneğe ait olmalı; gerçek ve sentetik
kayıtlar birbirine bağlanamaz; kontrol parseli verimi yalnızca öneri uygulandıysa girilir.

### Yönetici uçları

`X-Yonetici-Anahtari` başlığı gerekir. Sunucuda `KBT_YONETICI_ANAHTARI` (en az 16 karakter) ayarlanmamışsa
bu uçlar **tamamen kapalıdır** (403); anahtar eksik veya hatalıysa 401.

| Uç | Yöntem | Açıklama |
|---|---|---|
| `/guvenli-sinirlar` | GET / POST | Uzman onaylı üst sınırlar (ürün, besin, kg/dönüm, kaynak belge, onaylayan, onay tarihi). Aynı ürün+besin ikinci kez girilirse **409** |
| `/guvenli-sinirlar/{id}` | DELETE | Sınırı siler (değiştirmek için: sil, yeniden ekle) |
| `/doz-onerileri` | GET / POST | Uzman onaylı sınıf → miktar tablosu (ürün, besin, sınıf, kg/dönüm, kaynak, onaylayan) |
| `/doz-onerileri/{id}` | DELETE | Satırı siler |
| `/model/surumler` | GET | Bütün sürümler, ölçüler, karşılaştırma kararları, onaylayan |
| `/model/surumler/{surum}/rapor` | GET | Sürümün Türkçe değerlendirme raporu (Markdown) |
| `/model/inceleme` | GET | "Yaramadı" alan, uzmanın bakması gereken öneriler |
| `/model/kontrol` | POST | `{"zorla": false}` eşik dolduysa, `true` her durumda yeni sürüm eğitir ve karşılaştırır (devreye almaz) |
| `/model/onayla` | POST | `{"surum": "v2", "kisi": "Ad Soyad"}` daha iyi bulunmuş adayı devreye alır |
| `/model/geri-don` | POST | `{"surum": "v1", "kisi": "Ad Soyad"}` arşivdeki sürüme döner |
| `/model/reddet` | POST | `{"surum": "v3", "kisi": "Ad Soyad", "neden": "..."}` onay bekleyen adayı reddeder |
| `/tarlalar` | POST | `{"ad", "il", "sinir_geojson"}` uydu takibi için tarla (Polygon/MultiPolygon, 0,1–100.000 dekar) |
| `/tarlalar/{id}/uydu-guncelle` | POST | Bu tarla için yeni Sentinel-1/2 görüntülerini hemen işler |
| `/toprak-ornekleri/{id}/tarla` | PUT | `{"tarla_id": 3}` kayıtlı analizi tarlaya bağlar; `null` bağı kaldırır |

Döngü kurallarına aykırı işlemler (ör. reddedilmiş sürümü onaylamak) **409** ve Türkçe gerekçe döner.

### Hata iletileri

Doğrulama hataları alan alan Türkçe döner:

```json
{"detail": "Girdi hatalı – ph: en fazla 10 olmalı",
 "hatalar": [{"alan": "ph", "ileti": "en fazla 10 olmalı"}]}
```

### Örnek istekler (Windows PowerShell)

```powershell
# Öneri
$analiz = '{"kaynak":"sentetik","bolge":"Akdeniz","il":"Adana","urun":"Pamuk","ph":7.7,"organik_madde_yuzde":1.5,"toplam_azot_yuzde":0.09,"fosfor_mg_kg":12,"potasyum_mg_kg":330,"nem_yuzde":18,"ec_ds_m":0.7,"kirec_yuzde":14}'
Invoke-RestMethod http://127.0.0.1:8077/oneriler -Method Post -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($analiz))

# Geri bildirim
Invoke-RestMethod http://127.0.0.1:8077/geri-bildirimler -Method Post -ContentType "application/json" -Body '{"oneri_id":1,"kaynak":"sentetik","sonuc":"ise_yaradi"}'

# Yönetici: sürümler
Invoke-RestMethod http://127.0.0.1:8077/model/surumler -Headers @{ "X-Yonetici-Anahtari" = $env:KBT_YONETICI_ANAHTARI }
```

## Gerçek kullanıma geçmeden önce (kontrol listesi)

Bu servis şu an **geliştirme** aşamasındadır. Çiftçiye gerçek öneri vermeden önce:

- [ ] **Gerçek veri:** gerçek toprak analizleri ve ziraat mühendisi etiketleri (`etiketler`, `etiketleyen` = uzman adı).
      Sentetik veriyle eğitilmiş hiçbir model kullanılmaz (`KBT_ORTAM=uretim` bunu zorlar).
- [ ] **Gerçek test seti:** en az 50 gerçek, uzman etiketli ve hasadı bilinen kayıt (bu olmadan yeni sürüm devreye alınamaz).
- [ ] **Sınıfa göre miktar:** şablon her ürün/bölge/besin için bir **aralık** verir; "ihtiyaç yüksekse kaç kg" bilgisi
      (`doz_onerileri`) ziraat mühendisinden ayrıca alınmalı. Aralıktan miktar türetmek tarımsal bir karardır; sistem bunu kendisi yapmaz.
- [ ] **Uzman tabloları:** `guvenli_sinirlar` ve `doz_onerileri` ziraat mühendisince doldurulmalı; güvenlik
      eşikleri (EC 4, pH 5,0 / 8,5, iyileştirme tetikleyicileri) ve etiket eşikleri onaylanmalı.
- [ ] **KVKK:** veri sunucuda toplanacağı için gizlilik metni, aydınlatma ve açık rıza; hukukçu onayı.
- [x] ~~**Kullanıcı girişi:**~~ istemci (uygulama/kooperatif) anahtarı ve istek sınırı eklendi (3 Aralık 2026).
      Kalan: çiftçi başına kişisel hesap (Supabase kararıyla birlikte).
- [ ] **Yönetici anahtarı:** güçlü, gizli tutulan bir `KBT_YONETICI_ANAHTARI`; ileride kişi bazlı yönetici hesapları.
- [x] ~~**PostgreSQL uyumu:**~~ PostgreSQL 16.2'de 199 test, Alembic geçişleri ve `pg_dump` yedeği denendi (5 Aralık 2026).
      Kalan: sunucuda kalıcı PostgreSQL kurulumu ve `KBT_DATABASE_URL` ayarı (sunucu kararıyla birlikte).
- [x] ~~**Şema geçişleri:**~~ Alembic eklendi (3 Aralık 2026); PostgreSQL'de de denenmeli.
- [ ] **Test seti sürümleme:** yeni ürün/bölgeler için sabit test setinin bilinçli olarak, yeni bir sürümle genişletilmesi.
- [ ] **Çok sunucu:** aynı anda tek eğitim kuralı şu an işlem içi kilitle; birden çok sunucuda veritabanı kilidi.
- [x] ~~**Yedekleme:**~~ günlük yedek kuruldu (3 Aralık 2026). Kalan: yedeğin başka bir diske/sunucuya da
      kopyalanması ve hata kayıtlarının izlenmesi (ör. haftalık özet).
- [ ] **KB TOPRAK uygulamasıyla bağlantı:** uygulama bugün yalnızca cihazda çalışıyor; bu servise bağlanması ayrı bir iştir.
