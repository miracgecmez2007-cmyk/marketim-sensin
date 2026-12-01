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
| 5 | Kendini geliştirme döngüsü (eşik, karşılaştırma, onaylı devreye alma, sürüm kaydı, geri dönüş) | Bekliyor |
| 6 | Güvenlik katmanı (güvenli sınırlar, "uzmana danışın") | Bekliyor |
| 7 | API, testler, README | Kısmen (her adımda güncellenir) |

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
guvenli_sinirlar (bağımsız; uzman onaylı üst sınırlar)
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

**guvenli_sinirlar:** `urun`, `besin` (`N` / `P2O5` / `K2O`), `ust_sinir_kg_da` (saf besin, kg/dönüm),
`kaynak_belge`, `onaylayan`, `onay_tarihi`.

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

Tarayıcıda: `http://127.0.0.1:8077/saglik` (servis durumu) ve `http://127.0.0.1:8077/docs` (API belgesi).

## Testler

```bash
.venv\Scripts\python -m pytest
```

Testler her seferinde geçici bir veritabanı kullanır; gerçek verilere dokunmaz.

## Ayarlar

Ayarlar ortam değişkenlerinden veya `kb-toprak-model/.env` dosyasından okunur (`.env` Git'e girmez):

| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `KBT_DATABASE_URL` | `sqlite:///.../veri/kbtoprak.db` | PostgreSQL örneği: `postgresql+psycopg://kullanici:sifre@sunucu:5432/kbtoprak` |
| `KBT_MODEL_KLASORU` | `model_kayitlari/` | Model sürümlerinin saklandığı klasör |
| `KBT_YENIDEN_EGITIM_ESIGI` | `200` | Kaç yeni geri bildirimde yeniden eğitim başlar (5. adımda kullanılacak) |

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
    main.py          FastAPI uygulaması ve uçlar
  ml/
    etiket_kurali.py sentetik veri için etiket ve iyileştirme kuralları (varsayımsal eşikler)
    sentetik_veri.py SENTETİK veri üreteci ve komut satırı aracı
    veri.py          eğitim verisinin okunması ve sabit test seti
    egitim.py        eğitim, değerlendirme, karşılaştırma, sürüm kaydı ve rapor
  tests/             otomatik testler
  veri/              yerel SQLite dosyası (Git'e girmez)
  model_kayitlari/   eğitilmiş model sürümleri
  requirements.txt   sabitlenmiş paket sürümleri
```

## API uçları

| Uç | Yöntem | Açıklama |
|---|---|---|
| `/saglik` | GET | Servis, sürüm, veritabanı bağlantısı ve aktif model bilgisi |

Öneri, geri bildirim, hasat ve model yönetimi uçları sonraki adımlarda eklenecek.
