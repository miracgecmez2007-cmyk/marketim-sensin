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
| 2 | Veri şeması (toprak örneği, öneri, geri bildirim, hasat) | Bekliyor |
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
    db.py            veritabanı bağlantısı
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
