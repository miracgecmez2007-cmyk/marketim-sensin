# KB TOPRAK Tasarım Sistemi (Faz 1)

Güncelleme: 19 Kasım 2026 (koyu yeşil-siyah varsayılan tema) · Kaynak: aylex.ai incelemesi + KB TOPRAK kullanılabilirlik denetimi

## Yön
aylex.ai'ın sade, güven veren SaaS dilinden **esinlenilir**; logo, isim, metin ve düzen kopyalanmaz.
KB TOPRAK kendi kimliğini toprak ve orman tonlarıyla kurar.

İlkeler:
1. **Yeşil-siyah zemin, limon vurgu.** İlk tasarımın havası korunur; ağır cam efekti, gradyan metin ve emoji ikon yok.
2. **Önce görev.** Her ekranda tek bir birincil eylem.
3. **Kanıtı göster, iddia etme.** n, güven aralığı ve "belirsiz" durumu her zaman görünür. Hazır verim/tasarruf rakamı yok.
4. **Önce telefon.** 390px'de tek elle kullanılır; dokunma alanı ≥ 44px (birincil butonlar 48px).
5. **Çizgiyle ayır, gölgeyle değil.** İnce kenarlık ve zemin tonları.

## Renk değişkenleri
Varsayılan tema **Koyu** (ilk tasarımın yeşil-siyah zemini + canlı limon vurgu). Açık tema Ayarlar'dan seçilir.

| Değişken | Koyu tema (varsayılan) | Açık tema |
|---|---|---|
| `--bg` | `#04170C` | `#F6F5F0` |
| `--bg-2` | `#061E10` | `#EDEBE3` |
| `--bg-3` | `#0B2A17` | `#E3E0D6` |
| `--surface` | `#092615` | `#FFFFFF` |
| `--ink` | `#F1F5F9` | `#15201A` |
| `--ink-2` | `#CBD5E1` | `#3C4A41` |
| `--muted` | `#94A3B8` (yalnızca 14px ve üstü) | `#5F6B63` |
| `--border` | `rgba(74,222,128,.18)` | `rgba(21,32,26,.10)` |
| `--border-strong` | `rgba(74,222,128,.32)` | `rgba(21,32,26,.20)` |
| `--primary` | `#A3E635` (limon) | `#166534` (orman yeşili) |
| `--primary-hover` | `#BEF264` | `#14532D` |
| `--primary-ink` | `#04170C` | `#FFFFFF` |
| `--primary-soft` | `rgba(163,230,53,.12)` | `rgba(22,101,52,.08)` |
| `--accent` (aktif çizgi, ilerleme) | `#A3E635` | `#65A30D` (metin rengi olarak kullanılmaz) |
| `--focus` (odak halkası) | `#A3E635` + limon parıltı | `#4D7C0F` + hafif parıltı |
| `--success` / `--success-text` | `#4ADE80` | `#15803D` / `#166534` |
| `--warning` / `--warning-text` | `#FBBF24` | `#B45309` / `#92400E` |
| `--danger` / `--danger-text` | `#F87171` / `#FCA5A5` | `#B91C1C` / `#991B1B` |
| `--info` / `--info-text` | `#93C5FD` | `#1D4ED8` / `#1E40AF` |
| `--chart-ctrl` (kontrol parseli) | `#94A3B8` | `#64748B` |
| `--chart-kb` (KB parseli) | `#A3E635` | `#166534` |
| `--map-stroke` (il sınırı) | `#04170C` | `#FFFFFF` |
| `theme-color` (telefon üst çubuğu) | `#04170C` | `#166534` |

Karakter değişkenleri (ilk tasarımdan, ölçülü):

| Değişken | Koyu tema | Açık tema |
|---|---|---|
| `--brand-grad` (logo kutusu) | `linear-gradient(135deg,#22C55E,#A3E635)`, koyu simge `#04170C` | aynı |
| `--btn-primary-bg` (birincil buton) | aynı degrade, koyu yazı `#04170C`; hover `#4ADE80→#BEF264` | düz `--primary`, beyaz yazı |
| `--card-glow` (tıklanabilir kart / seçim kartı hover) | ince limon kenar + çok hafif iç parıltı | hafif gölge |
| `--input-bg` | `#061E10` | `--surface` |
| `--topbar-bg` / `--tabbar-bg` | `rgba(4,23,12,.86)` / `rgba(6,30,16,.92)` + `blur(12px)`; desteklenmezse düz renk | düz `--bg` / `--surface` |
| `--body-glow` | üstte çok hafif yeşil ışıma (radial) | yok |
| `--pill-on` (seçili filtre) | limon zemin, koyu yazı | `--ink` zemin, `--bg` yazı |

Kurallar:
- Lime yalnızca koyu zeminde metin olabilir; açık temada yalnızca çizgi/ikon/vurgu.
- Degrade yalnızca logo kutusu ve birincil butonda; gövde metninde degrade yok. Cam efekti (backdrop-filter) yalnızca üst çubuk ve alt sekme çubuğunda, düz renk yedeğiyle.
- Tema: **Koyu (varsayılan) / Açık / Sistem**. Kayıt `localStorage` `kb_toprak_theme` = `dark` | `light` | `system` (try/catch). Kayıt yoksa Koyu; "Sistem" cihazın açık/koyu ayarını izler. Tema ilk boyamadan önce `<head>` içindeki küçük betikle uygulanır.
- Kontrast (1280 ve 390px, iki tema, 7 ekran, ölçüldü): gövde metni ≥ 4,5:1, büyük metin ≥ 3:1. Harita dolguları koyu zeminde ≥ 5,5:1 ayırt edilir; il numaraları `#15201A` %90 opaklık.

## Yazı
- Arayüz: **Inter** (Google Fonts, isteğe bağlı) → yedek `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`. Rakamlar `font-variant-numeric: tabular-nums`.
- Büyük başlıklar (display, h1): yerel serif yığını `"Iowan Old Style", "Palatino Linotype", Georgia, serif`, ağırlık 500, harf aralığı −0.01em. (Dış serif fontu yüklenmez; tek dosya + internetsiz kuralı.)
- Ölçek (mobil / masaüstü px): display 36/56 · h1 28/36 · h2 22/28 · h3 18/20 · body 16 · small 14 · caption 13 (alt sınır).
- Ağırlıklar 400 / 500 / 600. 800–900 kullanılmaz.
- Üst başlık (eyebrow): Inter 12px, 600, büyük harf, 0.08em.

## Diğer değişkenler
- Boşluk (4px tabanı): 4, 8, 12, 16, 24, 32, 48, 64, 96. Mobil kenar boşluğu 16px.
- Köşe: sm 6 · md 10 (buton, giriş) · lg 14 (kart) · xl 20 (alttan panel) · pill 9999.
- Gölge: sm `0 1px 2px rgba(16,24,20,.06)` · overlay `0 24px 60px -24px rgba(16,24,20,.35)`. Koyu temada gölge yerine zemin tonu + ince yeşil kenarlık; yalnızca katmanlarda (panel/modal) koyu gölge.
- Hareket: arayüz 150ms `cubic-bezier(.4,0,.2,1)` · panel 300ms · bölüm girişi 600ms `cubic-bezier(.16,1,.3,1)`. `prefers-reduced-motion` ile kapanır.

## Bileşenler (durumlarıyla)
- **Button**: primary / secondary / ghost / danger · default, hover, active, focus-visible (2px `--focus` halka + limon parıltı), disabled, loading. Yükseklik 48 (kompakt 40).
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
| `#/takvim` | Takvim: ay görünümü (pazartesi başlar), seçili günün işleri, geciken ve yaklaşan (30 gün) işler, iş formu, telefon takvimine (.ics) aktarma, isteğe bağlı bildirim. Veri `localStorage` `kb_toprak_tasks_v1` (yalnızca bu cihazda). Stiller `<style id="takvim-css">` bloğunda, yalnızca tasarım değişkenleriyle |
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
