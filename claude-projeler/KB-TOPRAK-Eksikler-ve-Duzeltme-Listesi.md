# KB TOPRAK Sayfası: Eksikler ve Düzeltme Listesi

Nov 10, 2026 · @Miraç

Sayfa hata vermeden açılıyor, ancak üç grupta ciddi eksik var: görünüm bozuk, içerik güven sorunu yaratıyor ve bazı kısımlar boş bırakılmış. Bulgular, dosyanın tamamı okunarak ve sayfa masaüstü ile mobil genişlikte açılarak doğrulandı.

## 1. Görünüm bozuk

Dört kesin kodlama hatası sayfa düzenini bozuyor; hepsi ek bilgi gerekmeden düzeltilebilir.

| Hata | Sonuç |
| --- | --- |
| Tailwind yüklenmiyor. `lg:flex`, `md:grid-cols-3` gibi sınıflar kullanılmış ama kütüphane eklenmemiş. | Masaüstünde üst menü ve "Teklif" butonu hiç görünmüyor. Ürün ve makale kartları yan yana değil alt alta diziliyor. |
| 10 etikette `style` iki kez yazılmış; tarayıcı ikincisini atıyor. | Form panellerinin iç boşluğu sıfır, arama kutusu dağınık, "Saha t-Testi Motoru" linki mavi ve altı çizili çıkıyor. |
| `justify-content:between` 16 yerde geçersiz; doğrusu `space-between`. | Başlıktaki öğeler sola yığılıyor. |
| Formülleri çizecek bir kütüphane yok. | `$\bar{d}$` gibi 18 parça düz metin olarak çıkıyor. Bir makale başlığı `$ar{d} pm t cdot SE$` şeklinde bozuluyor. |

## 2. İçerik ve güvenilirlik

En önemli grup bu: sayfa kanıtlamadığı şeyleri kanıtlanmış gibi gösteriyor.

| Eksik | Ayrıntı |
| --- | --- |
| Örnek veri gerçek sonuç gibi sunuluyor | Sayfa ilk açılışta 4 hazır kayıtla "+43.8 kg/dönüm artış doğrulanmıştır" diyor. SSS'deki "uydurma oranlar kaldırıldı" cümlesiyle çelişiyor. "Sıfırla"dan sonra sayfa yenilenince örnekler geri geliyor. |
| Buğday ve mısır aynı teste giriyor | Farklı ürünlerin kg farkı tek havuzda toplanmamalı. Ürün ve sezon filtresi gerekiyor. |
| "Yapay zekâ" sihirbazı 3 dallı bir if/else | Bölge, pH ve ürün seçimi öneriyi değiştirmiyor. Kuru tarım buğdayına "damla sulama" ve "dikim çukuru" öneriyor. "%15 su tasarrufu" ve "%15-20 gübre azaltma" rakamları hâlâ duruyor. |
| "Sınırsız Asistan" 5 hazır cevaplı kelime eşleştirmesi | Diğer her soruya aynı genel cümleyi veriyor. |
| "ONAYLI / VERIFIED" ve "Tescilli" etiketleri | Ürünlerin resmi tescili varsa belge numarası eklenmeli. Yoksa bu ifadeler hukuki risk taşır. |

## 3. Boş ve yer tutucu kısımlar

Altı yerde içerik eksik ya da geçici değerle bırakılmış.

| Kısım | Durum |
| --- | --- |
| WhatsApp numarası | `905000000000` yer tutucu; teklif formu kimseye ulaşmıyor. |
| Bilgi bankası | 4 kart var, hiçbirinin içeriği yok ve tıklanmıyor. |
| Ürün dozajları | Kodda tanımlı ama kartlarda gösterilmiyor. |
| Deneme verileri | Yalnızca ziyaretçinin kendi tarayıcısında kalıyor. Üyeler arası paylaşım ve dışa aktarma yok. |
| "Saf çevrimdışı" iddiası | Grafik ve font internetten geliyor; internetsiz grafik çıkmıyor. |
| İsim ve kurumsal bilgi | KB TOPRAK / KB TARIM ve kooperatif / işletme karışık. Adres, iletişim ve KVKK notu yok. |

## Durum ve sonraki adım

İlk iki grup ile üçüncü grubun çoğu düzeltildi ve masaüstü ile mobilde test edildi; üç konu bilgi bekliyor.

Düzeltilenler:

- Görünüm gerçek CSS'e taşındı; menü, kart ızgaraları ve formüller düzgün görünüyor.
- Örnek veri kendiliğinden yüklenmiyor; yüklenirse "ÖRNEK" olarak işaretleniyor.
- Analiz ürün bazında yapılıyor; buğday ve mısır ayrı değerlendiriliyor.
- Sihirbaz altı girdinin hepsini kullanıyor; yüzde iddiaları kaldırıldı.
- Asistan hazır yanıtlı yardımcı olarak tanıtılıyor.
- Bilgi bankası makalelerine içerik eklendi; dozajlar kartlarda görünüyor.
- Grafik internetsiz çiziliyor; CSV dışa aktarma eklendi.

Açık kalanlar:

- [ ] Gerçek WhatsApp numarası (varsa telefon, e-posta, adres)
- [ ] Ürünlerin tescil numaraları; girilene kadar tescil rozeti gösterilmiyor
- [ ] Marka adı ve kurum türü: KB TOPRAK mı KB TARIM mı, kooperatif mi işletme mi
