# KB TOPRAK Tasarım Sistemi (Faz 1)

Güncelleme: 10 Kasım 2026 · Kaynak: aylex.ai incelemesi + KB TOPRAK kullanılabilirlik denetimi

## Yön
aylex.ai'ın sade, güven veren SaaS dilinden **esinlenilir**; logo, isim, metin ve düzen kopyalanmaz.
KB TOPRAK kendi kimliğini toprak ve orman tonlarıyla kurar.

İlkeler:
1. **Sakin toprak paleti.** Neon, cam efekti (backdrop-blur), gradyan metin ve emoji ikon yok.
2. **Önce görev.** Her ekranda tek bir birincil eylem.
3. **Kanıtı göster, iddia etme.** n, güven aralığı ve "belirsiz" durumu her zaman görünür. Hazır verim/tasarruf rakamı yok.
4. **Önce telefon.** 390px'de tek elle kullanılır; dokunma alanı ≥ 44px (birincil butonlar 48px).
5. **Çizgiyle ayır, gölgeyle değil.** İnce kenarlık ve zemin tonları.

## Renk değişkenleri
| Değişken | Açık tema | Koyu tema |
|---|---|---|
| `--bg` | `#F6F5F0` | `#0D1410` |
| `--bg-2` | `#EDEBE3` | `#131C16` |
| `--bg-3` | `#E3E0D6` | `#1A251E` |
| `--surface` | `#FFFFFF` | `#131C16` |
| `--ink` | `#15201A` | `#ECEEE8` |
| `--ink-2` | `#3C4A41` | `#B7BFB8` |
| `--muted` | `#5F6B63` | `#808A83` (yalnızca 14px üstü / ikincil metin) |
| `--border` | `rgba(21,32,26,.10)` | `rgba(236,238,232,.10)` |
| `--border-strong` | `rgba(21,32,26,.20)` | `rgba(236,238,232,.20)` |
| `--primary` | `#1F5E3B` | `#7CC68F` |
| `--primary-ink` | `#FFFFFF` | `#0D1410` |
| `--primary-soft` | `rgba(31,94,59,.08)` | `rgba(124,198,143,.12)` |
| `--accent` (odak halkası, aktif çizgi) | `#65A30D` | `#A3E635` |
| `--success` | `#15803D` | `#4ADE80` |
| `--warning` | `#B45309` | `#FBBF24` |
| `--danger` | `#B91C1C` | `#F87171` |
| `--info` | `#1D4ED8` | `#93C5FD` |
| `--chart-ctrl` (kontrol parseli) | `#64748B` | `#94A3B8` |
| `--chart-kb` (KB parseli) | `#1F5E3B` | `#7CC68F` |

Kurallar: lime (`--accent`) açık zeminde metin rengi olarak kullanılmaz. Tema: sistem tercihine uyar (`prefers-color-scheme`), kullanıcı açık/koyu seçebilir (seçim `localStorage`'da, try/catch ile).

## Yazı
- Arayüz: **Inter** (Google Fonts, isteğe bağlı) → yedek `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`. Rakamlar `font-variant-numeric: tabular-nums`.
- Büyük başlıklar (display, h1): yerel serif yığını `"Iowan Old Style", "Palatino Linotype", Georgia, serif`, ağırlık 500, harf aralığı −0.01em. (Dış serif fontu yüklenmez; tek dosya + internetsiz kuralı.)
- Ölçek (mobil / masaüstü px): display 36/56 · h1 28/36 · h2 22/28 · h3 18/20 · body 16 · small 14 · caption 13 (alt sınır).
- Ağırlıklar 400 / 500 / 600. 800–900 kullanılmaz.
- Üst başlık (eyebrow): Inter 12px, 600, büyük harf, 0.08em.

## Diğer değişkenler
- Boşluk (4px tabanı): 4, 8, 12, 16, 24, 32, 48, 64, 96. Mobil kenar boşluğu 16px.
- Köşe: sm 6 · md 10 (buton, giriş) · lg 14 (kart) · xl 20 (alttan panel) · pill 9999.
- Gölge: sm `0 1px 2px rgba(16,24,20,.06)` · overlay `0 24px 60px -24px rgba(16,24,20,.35)`. Koyu temada gölge yerine zemin tonu + kenarlık.
- Hareket: arayüz 150ms `cubic-bezier(.4,0,.2,1)` · panel 300ms · bölüm girişi 600ms `cubic-bezier(.16,1,.3,1)`. `prefers-reduced-motion` ile kapanır.

## Bileşenler (durumlarıyla)
- **Button**: primary / secondary / ghost / danger · default, hover, active, focus-visible (2px `--accent` halka), disabled, loading. Yükseklik 48 (kompakt 40).
- **Input / Select / Sayı alanı**: default, focus, error (altında mesaj), disabled. Birim sonda ("kg/da"). Sayılar `inputmode="decimal"`.
- **Seçim kartı / segment kontrol**: büyük, ikonlu; normal, seçili, odak.
- **Kart**: statik, tıklanabilir, seçili.
- **Stat tile**: değer + birim + n + tarih.
- **Durum bandı**: Bilgi, Uyarı, Pozitif fark, Belirsiz, Yetersiz veri, Örnek veri.
- **Stepper** (adım göstergesi), **alt sekme çubuğu** (mobil), **yan menü** (masaüstü), **üst çubuk**.
- **Alttan panel / modal**, **toast** ("Geri al" eylemli), **boş durum** (ikon + tek cümle + birincil eylem).
- **Tablo → mobilde kart listesi**, harita lejantı, güven aralığı grafiği (SVG, sıfır çizgisi görünür).
- **Rozet**: "Tescil No: …" yalnızca numara varsa. "Onaylı / Doğrulanmış" rozeti yoktur.
- İkonlar: tek set, satır içi SVG (dış kütüphane yok).

## Bilgi mimarisi (tek dosya, `#/rota` ile)
| Rota | Ekran |
|---|---|
| `#/ozet` | Özet (varsayılan) |
| `#/sihirbaz` | Saha Sihirbazı (5 adım) |
| `#/denemeler` | Denemeler: ölçüm girişi + sonuç |
| `#/harita` | Türkiye Toprak ve Ürün Haritası |
| `#/bilgi` | Bilgi Bankası + SSS |
| `#/urunler` | Ürünler |
| `#/ayarlar` | Ayarlar: tema, veriler (CSV, yedek al / geri yükle, sıfırla), işletme bilgisi, hakkında |

- **Masaüstü (≥ 1024px):** solda yan menü (Özet, Sihirbaz, Denemeler, Harita, Bilgi Bankası, Ürünler; altta Ayarlar). Üst çubukta arama, tema düğmesi, "Teklif iste".
- **Mobil (< 1024px):** alt sekme çubuğu: Özet · Denemeler · **＋** (Ölçüm gir / Sihirbaz) · Harita · Daha fazla (Bilgi, Ürünler, Ayarlar, Yardımcı). Sabit yüzen asistan butonu yok; yardımcı "Daha fazla" ve Bilgi ekranından açılır.

## Ekranlar
**Özet** — selam satırı; "Sıradaki adım" kartı (veri yoksa: "İlk ölçümünü gir" / "Sihirbazı başlat"); 3 stat tile (ölçüm sayısı, ürün grubu sayısı, n ≥ 3 olan grup sayısı); son denemeler listesi ve durum rozetleri ("Veri toplanıyor", "Belirsiz", "Pozitif fark (n=…)"). Verim iddiası yok.

**Saha Sihirbazı** (kural tabanlı; "yapay zekâ" denmez) — 5 adım, her ekranda tek soru, büyük seçim kartları: Bölge → Ürün → Toprak + pH (bilmiyorum seçeneği) → Sulama → Ana sorun. Üstte ilerleme, altta yapışkan "Devam / Geri". Sonuç: "Kurallara göre öneri" etiketi, "Neden" satırı, 3 adım, dikkat notları, etiket dozu uyarısı, "Deneme planı" ve "Teklif iste".

**Denemeler** — üstte ürün seçici ve büyük durum bandı; güven aralığı grafiği; ölçüm listesi (mobilde kart). "Yeni ölçüm" alttan panel: ürün/çeşit/bölge/sezon (son girilenler hatırlanır), iki büyük sayı alanı (Kontrol / KB, kg/da). "Bu ne demek?" açıklaması. Örnek veri "ÖRNEK" etiketli, tek dokunuşla kaldırılır. Silmede "Geri al" toast.

**Karşılama** — ilk açılışta 3 kartlık kısa tanıtım (Ne işe yarar · Nasıl deneme yapılır · Verileriniz bu cihazda kalır), atlanabilir.

## İçerik kuralları (değişmez)
1. Kanıtlanmamış verim, tasarruf veya yüzde iddiası yok; sonuçlar yalnızca kullanıcının girdiği veriden.
2. "Onaylı", "Tescilli", "Verified", "Doğrulanmış" yok (tescil numarası olmadan).
3. Sihirbaz ve yardımcı "yapay zekâ" diye tanıtılmaz.
4. Tek dosya, internetsiz; CDN kütüphanesi yok (yalnızca Inter isteğe bağlı).
5. Kullanıcı girdisi sayfaya basılmadan önce `esc()` ile kaçırılır.
6. 1280px ve 390px'de konsol hatası ve yatay taşma yok.
