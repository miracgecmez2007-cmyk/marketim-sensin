# KB TOPRAK — Yayına alma (Cloudflare Pages, bulutsuz)

Uygulama yalnızca cihaz modunda yayına çıkar: ölçümler telefonda kalır, sunucuya veri gitmez (`BULUT` boş kalır). Çiftçiler adresi açar, **Ana ekrana ekle** ile kurar ve internetsiz kullanır.

## Yayından önce (zorunlu)
1. **İşletme bilgileri:** `kb-toprak.html` içindeki `ISLETME` bölümünü doldurun (`ad`, `whatsapp` ülke koduyla yalnızca rakam, ör. `905xxxxxxxxx`, `telefon`, `eposta`, `adres`). WhatsApp numarası sonradan da girilebilir: boşken uygulama teklif düğmelerini gizler, yayın betiği yalnızca uyarı verir.
2. **Gizlilik metni:** `gizlilik.html` içindeki tüm köşeli parantezli alanları (`[Unvan]`, `[Adres]`, `[E-posta]`, `[MERSİS / Vergi no — gerekiyorsa]`, `[KEP adresi — varsa]`, `[saklama süresi]`, `[Hukukçu teyidi]`, `[Hukukçu: m.9 dayanağı teyit edilecek]`) doldurun veya hukukçunun onayladığı metinle değiştirin; metni bir hukukçuya okutun; sonra "TASLAK" uyarısını kaldırın.
3. `BULUT` bölümüne dokunmayın (boş kalmalı).
4. Uzman kontrolleri için: `docs/UZMAN-KONTROL-LISTESI.md`.

## Yayın klasörünü hazırlama
Betiğin iki kullanımı vardır. Klasörde PowerShell açıp:

**Gerçek yayın** (çiftçilere duyurulacak adres):

```
powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1
```

Betik önce **yayın kontrolü** yapar. Aşağıdakilerden biri varsa kırmızı hata yazar, `yayin` klasörünü oluşturmaz veya değiştirmez ve **çıkış kodu 1** ile durur:
- `gizlilik.html` içinde "TASLAK" uyarısı duruyorsa,
- `gizlilik.html` içinde köşeli parantezli alan (`<span class="ph">…</span>`) kaldıysa,
- `kb-toprak.html` içindeki `ISLETME.whatsapp` doldurulmuş ama yalnızca rakam (10–15 hane, ülke koduyla) değilse.

`ISLETME.whatsapp` **boşsa** betik durmaz; yalnızca sarı uyarı yazar ve yayın klasörünü normal (şeritsiz) üretir. WhatsApp numarası sonradan girilebilir; numara boşken uygulama teklif düğmelerini gizler. Numara girildikten sonra betiği yeniden çalıştırıp yeni sürümü yükleyin.

Hepsi tamamsa `yayin` klasörünü her seferinde sıfırdan oluşturur ve içine yalnızca şunları koyar: `index.html` (Google Fonts bağlantısı çıkarılmış `kb-toprak.html`), `gizlilik.html`, `manifest.webmanifest`, `sw.js`, `icons\`, `_headers` (güvenlik başlıkları). Dosya listesini ve toplam boyutu yazar; eksik dosya varsa hata verip durur.

**Önizleme** (bilgiler henüz eksikken iç deneme için):

```
powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1 -Taslak
```

Eksikler olsa da `yayin` klasörünü oluşturur, açık kalan maddeleri sarı uyarıyla listeler ve `index.html` ile `gizlilik.html` sayfalarının en üstüne kırmızı **"Önizleme sürümü — gerçek yayın değildir"** şeridi ekler (ayrıca sayfa başlığına "[Önizleme]" ve arama motorları için `noindex`). Böylece taslak, gerçek siteyle karıştırılamaz. Önizleme sürümünü ayrı bir Cloudflare projesine (ör. `kb-toprak-onizleme`) yükleyin; çiftçilere duyurulacak projeye yalnızca `-Taslak` olmadan üretilen klasörü yükleyin. Önizlemeden sonra gerçek yayına geçerken betiği `-Taslak` olmadan yeniden çalıştırın; şerit kendiliğinden kalkar.

Simgeleri yeniden üretmek gerekirse: `powershell -NoProfile -ExecutionPolicy Bypass -File tools\ikon-uret.ps1`

## Cloudflare Pages'e yükleme (ilk kez)
Menü adları Cloudflare tarafından değiştirilebilir; aşağıdaki adlar yaklaşık olarak verilmiştir.
1. dash.cloudflare.com'da ücretsiz hesapla giriş yapın.
2. **Workers & Pages** → **Create** (Oluştur) → **Pages** sekmesi → **Upload assets** / **Direct upload** (dosya yükleyerek).
3. Proje adını girin (ör. `kb-toprak`; adres `kb-toprak.pages.dev` olur).
4. `yayin` klasörünü sürükleyip bırakın (klasörün **içindekiler** kök dizinde olmalı: `index.html` en üstte) → **Deploy** (Yayınla).
5. Telefonda adresi açıp deneyin: Ayarlar → "Uygulamayı telefona kur".

## Güncelleme
1. `kb-toprak.html` (veya diğer dosyalar) üzerinde değişikliği yapın.
2. `sw.js` içindeki `CACHE = "kbtoprak-v1"` sürümünü bir artırın (ör. `kbtoprak-v2`). Böylece eski önbellek temizlenir.
3. `yayin-hazirla.ps1` betiğini yeniden çalıştırın (gerçek yayın için `-Taslak` olmadan).
4. Cloudflare'de projeyi açın → **Create deployment** / **Upload new version** (yeni sürüm yükle) → `yayin` klasörünü yeniden bırakın.
5. Uygulamayı açık olan kullanıcılar "Uygulamanın yeni sürümü hazır — Yenile" bildirimini görür; basınca yeni sürüm açılır. Basmazlarsa uygulama tamamen kapatılıp açıldığında yeni sürüme geçer.

## GitHub Pages önizlemesi (4 Aralık 2026)

Önizleme sürümü yayında: **https://miracgecmez2007-cmyk.github.io/marketim-sensin/**

- Kaynak: `marketim-sensin` deposunun `gh-pages` dalı. Dalda yalnızca `yayin-hazirla.ps1 -Taslak` çıktısı ve
  `.nojekyll` vardır (`_headers` GitHub'da kullanılmadığı için konmaz).
- Sayfalarda kırmızı "Önizleme sürümü" şeridi ve `noindex` vardır; hukuk ve uzman onayı gelmeden gerçek yayın yapılmaz.
- GitHub Pages `_headers` dosyasını okumaz; bu yüzden Cloudflare'deki güvenlik başlıkları (CSP vb.) önizlemede yoktur.

Güncelleme (proje klasöründe):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1 -Taslak
```

Sonra `yayin` klasörünün içeriği (`_headers` hariç, `.nojekyll` ekli) `gh-pages` dalına yeni bir kayıt olarak gönderilir.
Uygulama dosyaları değiştiyse önce `sw.js` içindeki `CACHE` sürümü artırılır.

## Notlar
- Yayındaki site başka hiçbir siteden dosya yüklemez (yazı tipi dahil; sistem yazı tipi kullanılır). `_headers` içindeki Content-Security-Policy bunu tarayıcıya da zorunlu kılar. İleride bulut açılırsa `*.supabase.co` bağlantısına zaten izin verilmiştir.
- `yayin/` klasörü git'e girmez (`.gitignore`).
