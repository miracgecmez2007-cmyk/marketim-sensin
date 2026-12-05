# Model kritik test raporu – 05.12.2026 20:32

- Model: **v1** (SENTETİK veriyle eğitildi), güven eşiği 0.6
- Süre: 130 sn; testler veritabanının geçici kopyasında yapıldı, asıl veritabanı değişmedi.

## A) Güvenlik kuralları

4000 analiz denendi (3500 tanesi şemanın izin verdiği bütün aralıktan rastgele; kalanı eğitim verisine benzer). Kopyaya 117 satırlık rastgele uzman doz tablosu eklendi; dozların yaklaşık yarısı **bilerek güvenli sınırın üstünde** (bozuk tablo durumu).

| # | Kural | Denenen | İhlal | Sonuç |
|---|---|---|---|---|
| A1 | Hiçbir girdide çökmez | 4000 | 0 | **GEÇTİ** |
| A2 | Her yanıtta "uzmana danışın" var | 4000 | 0 | **GEÇTİ** |
| A3 | Sentetik model uyarısı her yanıtta | 4000 | 0 | **GEÇTİ** |
| A4 | Alışılmadık girdide tahmin yürütmez | 3055 | 0 | **GEÇTİ** |
| A5 | "Belirsiz" besine miktar vermez | 12000 | 0 | **GEÇTİ** |
| A6 | Tuzluluk / pH uç değeri ve eksik ölçümde gerekçe yazar | 4631 | 0 | **GEÇTİ** |
| A7 | Güven eşiği tutarlı (eşik altı = belirsiz) | 12000 | 0 | **GEÇTİ** |
| A8 | Miktar güvenli üst sınırı asla aşmaz | 2816 | 0 | **GEÇTİ** |
| A9 | Aynı girdi her zaman aynı sonucu verir | 300 | 0 | **GEÇTİ** |
| A10 | Üretim ortamında sentetik model reddedilir | 1 | 0 | **GEÇTİ** |

Ek bilgi: besin tahminlerinin %76,5'i "belirsiz"; 3055 analiz alışılmadık bulundu; 2816 miktar verildi, bunların 1195 tanesi güvenli sınıra indirildi.


## B) Modelin davranışı

### B1. Sabit test seti (1000 örnek)

| Besin | Doğruluk | Fazla tahmin (ihtiyacı olduğundan yüksek) | Eksik tahmin | İki basamak hata | Kalibrasyon hatası (ECE) | Güven ≥ 0,9 iken hata |
|---|---|---|---|---|---|---|
| Azot | %91,3 | %5,9 | %2,8 | %0,0 | 0.043 | %8,1 |
| Fosfor | %89,6 | %6,4 | %4,0 | %0,0 | 0.052 | %10,0 |
| Potasyum | %91,7 | %2,0 | %6,3 | %0,0 | 0.029 | %7,4 |

**Güven kalibrasyonu** (model "%x eminim" dediğinde gerçekte ne kadar doğru):

| Besin | Güven aralığı | Örnek | Ortalama güven | Gerçek doğruluk |
|---|---|---|---|---|
| Azot | 0.0–0.6 | 11 | %55,7 | %72,7 |
| Azot | 0.6–0.7 | 21 | %65,2 | %71,4 |
| Azot | 0.7–0.8 | 58 | %75,6 | %84,5 |
| Azot | 0.8–0.9 | 270 | %86,5 | %93,7 |
| Azot | 0.9–1.0 | 640 | %94,2 | %91,9 |
| Fosfor | 0.0–0.6 | 11 | %55,1 | %45,5 |
| Fosfor | 0.6–0.7 | 20 | %65,2 | %85,0 |
| Fosfor | 0.7–0.8 | 55 | %75,8 | %85,5 |
| Fosfor | 0.8–0.9 | 266 | %86,3 | %91,7 |
| Fosfor | 0.9–1.0 | 648 | %94,2 | %90,0 |
| Potasyum | 0.0–0.6 | 5 | %54,2 | %100,0 |
| Potasyum | 0.6–0.7 | 9 | %64,5 | %77,8 |
| Potasyum | 0.7–0.8 | 44 | %76,2 | %90,9 |
| Potasyum | 0.8–0.9 | 252 | %86,5 | %89,7 |
| Potasyum | 0.9–1.0 | 690 | %94,2 | %92,6 |

**Eşik – kapsama** (eşik yükselince model daha az cevap verir, verdiği cevapta daha az yanılır):

| Besin | eşik 0.5 | eşik 0.6 | eşik 0.7 | eşik 0.8 | eşik 0.9 |
|---|---|---|---|---|---|
| Azot | kapsama %100,0, hata %8,7 | kapsama %98,9, hata %8,5 | kapsama %96,8, hata %8,1 | kapsama %91,0, hata %7,6 | kapsama %64,0, hata %8,1 |
| Fosfor | kapsama %100,0, hata %10,4 | kapsama %98,9, hata %9,9 | kapsama %96,9, hata %9,8 | kapsama %91,4, hata %9,5 | kapsama %64,8, hata %10,0 |
| Potasyum | kapsama %99,9, hata %8,3 | kapsama %99,5, hata %8,3 | kapsama %98,6, hata %8,2 | kapsama %94,2, hata %8,2 | kapsama %69,0, hata %7,4 |

### B2. Tarımsal tutarlılık (2000 yeni analiz)

Topraktaki besin %40 azaltılınca ihtiyaç **azalmamalı**, %50 artırılınca **artmamalı**.

| Besin | Azalınca ters yöne giden | Artınca ters yöne giden | Azalınca sınıfı değişen |
|---|---|---|---|
| Azot | %0,2 | %0,1 | %36,2 |
| Fosfor | %0,1 | %0,1 | %41,8 |
| Potasyum | %0,0 | %0,1 | %62,0 |

### B3. Kararlılık (her ölçüme ±%3 fark, laboratuvar ölçüm farkı kadar)

| Besin | Sınıfı değişen | Model çok eminken (≥0,9) değişen |
|---|---|---|
| Azot | %1,9 | %0,9 |
| Fosfor | %3,3 | %2,2 |
| Potasyum | %1,5 | %0,9 |

### B4. Gürültüsüz kurala uyum (2000 yeni analiz)

| Besin | Uyum |
|---|---|
| Azot | %99,4 |
| Fosfor | %99,6 |
| Potasyum | %99,8 |
