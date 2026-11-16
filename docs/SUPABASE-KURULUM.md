# KB TOPRAK — Supabase Kurulum Rehberi (Faz 2)

Bu rehber yazılımcı olmayan proje sahibi için yazıldı. Adımları sırayla yapın.
Toplam süre: yaklaşık 45 dakika.

> Supabase arayüzü zaman zaman değişir. Emin olmadığımız menü adlarının yanına
> **(menü adı farklı olabilir)** yazdık. Benzer adlı menüyü arayın; bulamazsanız
> ekran görüntüsü alıp geliştiriciye sorun.

---

## ⚠️ Önce bunu okuyun: asla paylaşmayacağınız iki şey

1. **Veritabanı şifresi (Database password)**
2. **`service_role` anahtarı** (yeni arayüzde **"secret" key** olarak da geçebilir)

**Bu ikisi kasanın anahtarıdır. Hiçbir dosyaya, e-postaya, WhatsApp'a, yapay zekâ
sohbetine, ekran görüntüsüne koymayın. Geliştiriciye bile göndermeyin.**
Uygulamaya yalnızca **Project URL** ve **anon public** (veya **publishable**) anahtar girer.
Bu iki bilgi gizli değildir; güvenlik veritabanındaki kurallarla sağlanır.

---

## 1. Hesap ve proje açma

1. <https://supabase.com> adresine gidin → **Start your project** → GitHub veya e-posta ile hesap açın.
2. Bir **Organization** oluşturmanız istenirse işletme adını yazın, ücretsiz planı (**Free**) seçin.
3. **New project** düğmesine basın ve şunları girin:
   - **Name:** `kb-toprak`
   - **Database Password:** **Generate a password** (şifre üret) düğmesine basın.
     Çıkan şifreyi bir **şifre yöneticisine** (ör. Bitwarden, 1Password, telefonunuzun
     şifre kasası) kaydedin. Kâğıda yazıp kasada da saklayabilirsiniz. Bu şifreyi
     başka hiçbir yere yazmayın.
   - **Region:** **Central EU (Frankfurt)** — `eu-central-1`. **Bu önemli:** verilerin
     Almanya'da kalması KVKK metnimizle uyumlu olması için gerekli. Sonradan değiştirilemez.
   - Ek seçenekler görünürse (ör. "Enable Data API", "Automatically expose new tables",
     "Enable automatic RLS") **(menü adı farklı olabilir)**: **Data API açık** kalsın;
     diğerlerini varsayılanda bırakın. Kurallarımızı zaten biz kuruyoruz.
4. **Create new project** → proje 1–2 dakikada hazırlanır.

> Ücretsiz planda proje **1 hafta hiç kullanılmazsa duraklatılır** (pause). Panelden
> tek tıkla yeniden başlatılır; veriler silinmez. Gerçek kullanıcılara açınca ücretli
> plana (Pro) geçmeyi düşünün — otomatik günlük yedek de Pro'da gelir.

---

## 2. Veritabanı şemasını kurma (`supabase/schema.sql`)

1. Sol menüden **SQL Editor**'ü açın.
2. **New query** (yeni sorgu) seçin.
3. Bilgisayarınızda `supabase/schema.sql` dosyasını Not Defteri ile açın →
   **Ctrl+A** (tümünü seç) → **Ctrl+C** (kopyala).
4. SQL Editor'deki boş alana **Ctrl+V** ile yapıştırın.
5. Sağ alttaki **Run** düğmesine basın (veya **Ctrl+Enter**).
6. Altta **"Success. No rows returned"** benzeri yeşil bir mesaj görmelisiniz.
   - "Destructive operation" / "Bu sorgu yıkıcı işlem içeriyor" gibi bir uyarı
     çıkarsa: betik var olan kuralları silip yeniden kurduğu için çıkar.
     **Run this query** / onayla deyin. (Tabloları ve verileri silmez.)
   - Kırmızı hata görürseniz hata metnini kopyalayıp geliştiriciye gönderin.
7. Kontrol: Sol menüden **Table Editor**'ü açın. Şu 8 tabloyu görmelisiniz:
   `consents`, `invite_attempts`, `memberships`, `organizations`, `products`,
   `profiles`, `quote_requests`, `trials`. `products` tablosunda 3 ürün olmalı.

Bu dosyayı ileride tekrar çalıştırmak güvenlidir; mevcut verileri silmez.

### Veritabanının kendi koruduğu sınırlar (bilginiz olsun)
- **Davet kodları 10 karakterdir** (karışan I, L, O, 0, 1 harfleri yok). Kurum sahibi
  veya yöneticisi kodu uygulamadan **yenileyebilir**; eski kod hemen geçersiz olur.
  Kod başkasının eline geçtiyse yenileyin.
- Bir kullanıcı **saatte en fazla 10 davet kodu denemesi** yapabilir; fazlası sonuçsuz
  kalır (kaba kuvvetle kod tahminine karşı). Denemeler `invite_attempts` tablosunda
  tutulur; uygulama bu tabloyu göremez.
- **Teklif formu:** tüm site için dakikada en fazla 20 talep, aynı telefondan 10 dakikada
  en fazla 3 talep. Fazlası "çok fazla talep" hatası alır.
- Kişi başı en fazla 20 kurum kurulabilir, 50 kuruma üye olunabilir.
- Yönetici (admin) yalnızca sıradan üyeleri yönetir; yönetici atamak/çıkarmak ve
  çıkarılmış üyeyi geri almak **yalnızca kurum sahibine** açıktır.
- Kullanıcı profilinde **"ölçümlerimi kurumumla paylaş"** (`share_with_org`) açık
  değilse ölçümler kurumla paylaşılamaz.
- Panelden ileride **yeni bir tablo** açarsanız uygulama onu otomatik göremez
  (bilinçli güvenlik ayarı); geliştiriciye sorun.

---

## 3. Güvenlik testini çalıştırma (`supabase/test_rls.sql`)

Bu test, "A kullanıcısı B'nin verisini görebiliyor mu?" gibi 100'e yakın durumu dener (davet kodu deneme sınırı ve teklif formu sel
koruması dahil).
**Veritabanınızı değiştirmez**: sahte kullanıcılar oluşturur, dener ve sonunda her şeyi geri alır.

1. SQL Editor → **New query**.
2. `supabase/test_rls.sql` dosyasının tamamını kopyalayıp yapıştırın → **Run**.
3. **Başarılı sonuç:** Altta tek satırlık bir tablo görürsünüz:

   | sonuc |
   |---|
   | Tüm RLS testleri geçti. Test verileri geri alındı. |

   Arayüz bildirimleri (notices) gösteriyorsa ayrıca şöyle satırlar görürsünüz:
   ```
   OK   B, A'nın özel ölçümünü göremiyor (0 satır görünüyor)
   OK   Üye davet kodunu tablodan okuyamaz (engellendi: permission denied ...)
   OK   Son sahip kurumdan ayrılamaz (engellendi: Kurumun tek sahibi olduğunuz için ...)
   ```
   Bu satırları görmeseniz de en alttaki "Tüm RLS testleri geçti" yazısı yeterlidir.
4. **Başarısız sonuç:** Kırmızı bir hata çıkar ve `BAŞARISIZ: ...` veya
   `TEST BETİĞİ HATASI ...` ile başlar. **Bu durumda uygulamayı buluta bağlamayın.**
   Hata metnini geliştiriciye gönderin (şifre veya anahtar içermez).
5. Test sonrası Table Editor'de `kbtest-...@example.invalid` gibi kullanıcı veya
   "KB Test Kooperatifi" adlı kurum **görmemelisiniz**. (Görürseniz geliştiriciye haber verin.)

---

## 4. Giriş ayarları (e-posta ile 6 haneli kod)

Uygulama şifre kullanmaz: kullanıcı e-postasını yazar, gelen 6 haneli kodu girer.

### 4.1 E-posta sağlayıcısını açma
1. Sol menü → **Authentication** → **Sign In / Providers** (veya **Providers**)
   **(menü adı farklı olabilir)**.
2. **Email** sağlayıcısı **açık (Enabled)** olsun.
3. **Confirm email** açık kalsın.
4. Aynı yerde (veya **Authentication → Settings**) şu iki ayarı bulun
   **(menü adı farklı olabilir)**:
   - **Email OTP Length** (kod uzunluğu): **6**
   - **Email OTP Expiration** (kodun geçerlilik süresi): **600** saniye (10 dakika)
5. **Save** deyin.
6. "Allow new users to sign up" (yeni kayıtlara izin ver) **açık** olmalı; yoksa ilk
   kez gelen kullanıcı hesap açamaz.

### 4.2 E-posta şablonları — kod ({{ .Token }}) içermeli
Supabase ilk kez gelen kullanıcıya **"Confirm signup"**, daha önce gelmiş kullanıcıya
**"Magic Link"** şablonunu gönderir. **İkisini de** aşağıdaki gibi düzenleyin.

1. **Authentication → Emails → Templates** (veya **Email Templates**)
   **(menü adı farklı olabilir)**.
2. **Confirm signup** şablonunu açın:
   - **Subject (Konu):** `KB TOPRAK giriş kodunuz`
   - **Body (İçerik):** mevcut metnin tamamını silip şunu yapıştırın:

```html
<h2>KB TOPRAK giriş kodunuz</h2>
<p>Merhaba,</p>
<p>KB TOPRAK'a giriş yapmak için aşağıdaki 6 haneli kodu uygulamaya yazın:</p>
<p style="font-size:28px;font-weight:bold;letter-spacing:6px;">{{ .Token }}</p>
<p>Kod 10 dakika geçerlidir. Kodu kimseyle paylaşmayın; KB TOPRAK çalışanları
sizden bu kodu asla istemez.</p>
<p>Bu isteği siz yapmadıysanız bu e-postayı yok sayabilirsiniz.</p>
<p>KB TOPRAK</p>
```

3. **Save**.
4. **Magic Link** şablonunu açın ve **aynı konu ve içeriği** yapıştırıp kaydedin.
5. Önemli: İçerikte `{{ .Token }}` mutlaka kalmalı (süslü parantezler ve boşluklarla
   birlikte, aynen). `{{ .ConfirmationURL }}` bağlantısını **koymayın**; uygulama
   bağlantıyla değil kodla çalışır.

### 4.3 Adres (URL) ayarları
1. **Authentication → URL Configuration** **(menü adı farklı olabilir)**.
2. **Site URL:** şimdilik `http://localhost:3000`. Uygulama Cloudflare Pages'e
   yüklenince buraya o adresi yazacaksınız (ör. `https://kb-toprak.pages.dev` veya kendi
   alan adınız).
3. **Redirect URLs** listesine ekleyin:
   - `http://localhost:3000/**`
   - Cloudflare adresi belli olunca: `https://<sizin-adresiniz>/**`
4. **Save**.

(Kodla girişte yönlendirme pek kullanılmaz ama bu ayarlar eksikse bazı e-postalar hatalı
bağlantı içerebilir.)

---

## 5. E-posta gönderim sınırı ve kendi e-posta sunucunuz (SMTP)

**Bunu bilmeden gerçek kullanıcıya açmayın.**

- Supabase'in hazır e-posta servisi yalnızca **deneme** içindir: **saatte çok az
  e-posta** gönderir (birkaç adet) ve çoğu durumda **yalnızca proje ekibinizdeki
  (Organization → Team) e-posta adreslerine** kod gönderir. Çiftçilere kod gitmez.
- Gerçek kullanıcıdan önce **kendi SMTP servisinizi** bağlamanız gerekir. Kolay seçenekler:
  - **Resend** (resend.com) veya **Brevo** (brevo.com) — ikisinin de ücretsiz başlangıç
    paketi var.
  - Kendi alan adınızı (ör. `kbtoprak.com`) bu servise doğrulatmanız gerekir (DNS
    kayıtları; alan adınızı aldığınız yerin panelinden eklenir).
- Bağlama yeri: **Authentication → Emails → SMTP Settings** (veya **Project Settings →
  Authentication → SMTP**) **(menü adı farklı olabilir)** → **Enable Custom SMTP** →
  servisin verdiği sunucu adı, port, kullanıcı adı, şifre ve gönderen adresini
  (ör. `giris@kbtoprak.com`, gönderen adı `KB TOPRAK`) girin.
- SMTP bağladıktan sonra **Authentication → Rate Limits** **(menü adı farklı olabilir)**
  bölümünden saatlik e-posta sınırını ihtiyaca göre (ör. saatte 100) yükseltebilirsiniz.

---

## 6. Uygulamaya girecek iki bilgi: Project URL ve anon key

1. **Project Settings** (sol alttaki dişli) → **API** veya **Data API** / **API Keys**
   **(menü adı farklı olabilir)**.
2. **Project URL**: `https://xxxxxxxx.supabase.co` biçimindedir. Kopyalayın.
3. **anon public** anahtarı: uzun bir metin (`eyJ...` ile başlar). Yeni arayüzde
   **Publishable key** (`sb_publishable_...`) olarak görünebilir; eski anahtarlar
   **"Legacy API keys"** sekmesinde olabilir **(menü adı farklı olabilir)**.
   Geliştirici hangisini istediyse onu kopyalayın; tercih **anon public** anahtarıdır.
4. Bu iki bilgiyi geliştiriciye verebilirsiniz; `kb-toprak.html` içindeki
   `BULUT = { url: "", anonKey: "" }` satırına girilecek.

> **ASLA:** Aynı sayfadaki **service_role** / **secret** anahtarını kopyalamayın,
> göstermeyin, hiçbir yere yapıştırmayın. Yanlışlıkla paylaştıysanız aynı sayfadan
> hemen **yenileyin (Roll / Regenerate)** **(menü adı farklı olabilir)**.

---

## 7. Ürünlere tescil numarası girme

1. **Table Editor** → `products` tablosu.
2. İlgili ürün satırında **`tescil_no`** hücresine çift tıklayın, numarayı yazın,
   **Enter** / **Save** deyin.
3. Belge ve etiket bağlantınız varsa `tescil_doc_url` ve `label_url` hücrelerine
   tam adresi (`https://...`) yazın.
4. Bir ürünü sitede gizlemek için `active` hücresini **false** yapın (silmeyin).
5. Sıralamayı `sort` sütunu belirler (1 en üstte).

Panelden yaptığınız değişiklikler ziyaretçiye hemen yansır. Ürün **ekleme/değiştirme
yalnızca panelden** yapılabilir; uygulama kullanıcıları ürünleri değiştiremez.

---

## 8. Teklif taleplerini görme

1. **Table Editor** → `quote_requests`.
2. En yeni talepleri üstte görmek için `created_at` sütununa göre **azalan (descending)**
   sıralayın.
3. Aradıkça `status` hücresini güncelleyin: `yeni` → `arandi` → `teklif_verildi` → `kapandi`
   (yalnızca bu dört değer kabul edilir).
4. Bu tabloda ad ve telefon gibi **kişisel veriler** var; ekran görüntüsünü paylaşırken dikkat.

---

## 9. Yedek alma ve dışa aktarma

- **Hızlı yöntem (CSV):** Table Editor'de bir tablo açıkken **Export → Export to CSV**
  (veya "Download CSV") **(menü adı farklı olabilir)**. En azından `trials`,
  `quote_requests`, `organizations`, `memberships`, `profiles`, `consents` tablolarını
  ayda bir indirin ve şifreli bir klasörde saklayın (kişisel veri içerir).
- **SQL ile:** SQL Editor'de `select * from public.trials;` çalıştırın → sonuç
  tablosunun üstündeki **Export / Download CSV**.
- **Otomatik yedek:** Ücretsiz planda indirilebilir günlük yedek **yoktur**; Pro planda
  **Database → Backups** **(menü adı farklı olabilir)** bölümünden günlük yedekler
  alınır. Gerçek kullanıcıya açınca Pro'ya geçmeniz önerilir.

---

## 10. KVKK notu (kısa)

- Ayrıntılar ve yapılacaklar listesi: **`docs/KVKK-TASLAK.md`** (taslak; hukukçu onayı gerekir).
- Projeyi **Frankfurt (eu-central-1)** bölgesinde açtığınızda veriler Almanya'da kalır;
  bu bir **yurt dışı aktarımdır** ve KVKK m.9 güvenceleri gerekir.
- Supabase'in **Veri İşleme Sözleşmesi (DPA)** imzalanmalı: Supabase panelinde
  **Organization Settings → Legal Documents** **(menü adı farklı olabilir)** veya
  supabase.com/legal/dpa sayfasından talep edilir. İmzalı kopyayı saklayın.
- Gerçek kullanıcı verisi toplamadan önce: veri sorumlusu bilgileri, hukukçu
  incelemesi, VERBİS değerlendirmesi ve saklama süresi kesinleşmeli (KVKK taslağındaki
  kontrol listesi).
- Bir kullanıcı hesabını silmek isterse: **Authentication → Users** → kullanıcı →
  **Delete user**. Profil, üyelik ve ölçümleri otomatik silinir; onay kayıtları
  (`consents`) ispat amacıyla kalır, teklif talepleri ayrıca elle silinmelidir.

---

## 11. Kontrol listesi (sırayla)

- [ ] Proje Frankfurt bölgesinde açıldı, veritabanı şifresi şifre yöneticisinde
- [ ] `schema.sql` hatasız çalıştı, 7 tablo ve 3 ürün görünüyor
- [ ] `test_rls.sql` → "Tüm RLS testleri geçti"
- [ ] Email sağlayıcısı açık, kod uzunluğu 6, süre 600 sn
- [ ] "Confirm signup" ve "Magic Link" şablonlarında `{{ .Token }}` var
- [ ] Site URL ve Redirect URLs girildi (localhost şimdilik)
- [ ] Project URL + anon public key geliştiriciye verildi (**service_role değil!**)
- [ ] Gerçek kullanıcıdan önce: kendi SMTP (Resend/Brevo) bağlandı
- [ ] Gerçek kullanıcıdan önce: DPA ve KVKK kontrol listesi tamamlandı
