# KB TOPRAK — Yayına alma (Cloudflare Pages, bulutsuz)

Uygulama yalnızca cihaz modunda yayına çıkar: ölçümler telefonda kalır, sunucuya veri gitmez (`BULUT` boş kalır). Çiftçiler adresi açar, **Ana ekrana ekle** ile kurar ve internetsiz kullanır.

## Yayından önce (zorunlu)
1. **İşletme bilgileri:** `kb-toprak.html` içindeki `ISLETME` bölümünü doldurun (`ad`, `whatsapp` ülke koduyla yalnızca rakam, ör. `905xxxxxxxxx`, `telefon`, `eposta`, `adres`). WhatsApp numarası boşsa teklif formu gönderilemez.
2. **Gizlilik metni:** `gizlilik.html` içindeki `[Unvan]`, `[Adres]`, `[E-posta]` alanlarını doldurun ve metni bir hukukçuya okutun; sonra "TASLAK" uyarısını kaldırın.
3. `BULUT` bölümüne dokunmayın (boş kalmalı).

## Yayın klasörünü hazırlama
Klasörde PowerShell açıp:

```
powershell -NoProfile -ExecutionPolicy Bypass -File yayin-hazirla.ps1
```

Betik `yayin` klasörünü her seferinde sıfırdan oluşturur ve içine yalnızca şunları koyar: `index.html` (Google Fonts bağlantısı çıkarılmış `kb-toprak.html`), `gizlilik.html`, `manifest.webmanifest`, `sw.js`, `icons\`, `_headers` (güvenlik başlıkları). Dosya listesini ve toplam boyutu yazar; eksik dosya varsa hata verip durur. Sarı uyarılar (WhatsApp boş, köşeli parantezli alanlar) yayından önce giderilmelidir.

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
3. `yayin-hazirla.ps1` betiğini yeniden çalıştırın.
4. Cloudflare'de projeyi açın → **Create deployment** / **Upload new version** (yeni sürüm yükle) → `yayin` klasörünü yeniden bırakın.
5. Uygulamayı açık olan kullanıcılar "Uygulamanın yeni sürümü hazır — Yenile" bildirimini görür; basınca yeni sürüm açılır. Basmazlarsa uygulama tamamen kapatılıp açıldığında yeni sürüme geçer.

## Notlar
- Yayındaki site başka hiçbir siteden dosya yüklemez (yazı tipi dahil; sistem yazı tipi kullanılır). `_headers` içindeki Content-Security-Policy bunu tarayıcıya da zorunlu kılar. İleride bulut açılırsa `*.supabase.co` bağlantısına zaten izin verilmiştir.
- `yayin/` klasörü git'e girmez (`.gitignore`).
