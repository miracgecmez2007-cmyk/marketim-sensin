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
| 3 | Sentetik başlangıç verisi (açıkça "SENTETİK" etiketli) | Bekliyor |
| 4 | Başlangıç modeli: eğitim ve değerlendirme | Bekliyor |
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
        │               │
        └──< hasat_sonuclari (oneri_id isteğe bağlı)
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

**geri_bildirimler:** `oneri_id`, `sonuc` (`ise_yaradi` / `yaramadi` / `emin_degilim`), `notlar`.

**hasat_sonuclari:** `ornek_id`, `oneri_id` (isteğe bağlı), `urun`, `sezon`, `verim_kg_da` (0–100.000),
`oneri_uygulandi`, `kontrol_verim_kg_da` (yan yana kontrol parseli, isteğe bağlı).

**model_surumleri:** `surum`, `durum` (`aday` / `aktif` / `arsiv` / `reddedildi`), `sentetik_veriyle`,
`egitim_veri_sayisi`, `metrikler`, `dosya_yolu`, `onaylayan`, `onay_tarihi`.

**guvenli_sinirlar:** `urun`, `besin` (`N` / `P2O5` / `K2O`), `ust_sinir_kg_da` (saf besin, kg/dönüm),
`kaynak_belge`, `onaylayan`, `onay_tarihi`.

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
