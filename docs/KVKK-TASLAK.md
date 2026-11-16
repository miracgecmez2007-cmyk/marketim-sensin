# KB TOPRAK — KVKK Aydınlatma Metni ve Açık Rıza (TASLAK)

> **TASLAK — hukuki görüş değildir.** Sürüm: `2026-11-taslak`. Gerçek üye verisi toplanmadan önce bir KVKK uzmanı/avukat tarafından gözden geçirilmeli; köşeli parantezli alanlar doldurulmalıdır.

## 1. Aydınlatma metni (kısa sürüm — uygulamada gösterilir)

**Veri sorumlusu:** [Unvan], [Adres], [E-posta].

KB TOPRAK hesabı açtığınızda şu verileri işleriz:
- **Kimlik ve iletişim:** e-posta adresi, ad soyad, (isteğe bağlı) telefon.
- **Saha verileri:** girdiğiniz ürün, çeşit, bölge/ilçe metni, sezon ve parsel verimleri (kg/dönüm).
- **Kurum bilgisi:** üyesi olduğunuz kooperatif/bayi ve rolünüz.
- **Teklif talepleri:** formda yazdığınız ad, telefon, il/ilçe, ürün ve mesaj.
- **Teknik kayıtlar:** giriş zamanı ve onay kayıtları.

**Amaçlar:** hesabınızı açmak ve korumak; ölçümlerinizi saklamak ve sizin seçiminizle kurumunuzla paylaşmak; ölçümlerinizden istatistik hesaplamak; teklif taleplerinize dönmek; yasal yükümlülükleri yerine getirmek.

**Hukuki sebepler (KVKK m.5):** bir sözleşmenin kurulması veya ifası (hesap ve hizmet), veri sorumlusunun meşru menfaati (güvenlik kayıtları), hukuki yükümlülük; pazarlama iletişimi için açık rızanız.

**Aktarım:** Veriler hizmet sağlayıcımız Supabase'in **Almanya (Frankfurt)** sunucularında saklanır. Bu bir yurt dışı aktarımdır ve KVKK m.9 kapsamındaki güvencelerle (ör. standart sözleşme ve Kurul'a bildirim) yapılır. [Hukukçu: dayanak ve bildirim durumu teyit edilecek.] Verileriniz satılmaz; kurumunuzla yalnızca "Ölçümlerimi kurumumla paylaş" seçeneğini açarsanız paylaşılır.

**Saklama süresi:** hesabınız açık olduğu sürece; hesabı silmenizden sonra en geç [30] gün içinde silinir veya anonim hale getirilir (yasal saklama yükümlülükleri hariç).

**Haklarınız (KVKK m.11):** verilerinizin işlenip işlenmediğini öğrenme, bilgi isteme, düzeltilmesini veya silinmesini isteme, aktarıldığı tarafları öğrenme, itiraz etme ve zararın giderilmesini isteme. Başvuru: [E-posta]. Uygulamada **Ayarlar → Hesap** bölümünden verilerinizi indirebilir ve hesabınızı silebilirsiniz.

## 2. Onay kutuları (uygulamada ayrı ayrı)
1. **Zorunlu bilgilendirme:** "Aydınlatma metnini okudum." (rıza değil, okundu bilgisi; `kvkk_notice`)
2. **Açık rıza (bulut kullanımı için):** "Ölçüm ve hesap verilerimin Almanya'daki sunucularda saklanmasına açık rıza veriyorum." (`kvkk_explicit`) — [Hukukçu: m.9 kapsamında standart sözleşme yeterliyse bu kutu gerekmeyebilir; karar verilene kadar ayrı ve işaretsiz gelir.]
3. **İsteğe bağlı:** "KB TOPRAK'tan bilgilendirme ve kampanya mesajları almak istiyorum." (`marketing`) — Ticari elektronik ileti için ayrıca İYS kaydı gerekir. [Hukukçu teyidi.]

Kutular önceden işaretli gelmez. 1 ve 2 işaretlenmeden bulut hesabı açılmaz; uygulama cihazda kullanılmaya devam eder.

## 3. Yayından önce yapılacaklar
- [ ] Veri sorumlusu unvanı, adresi, iletişim e-postası
- [ ] Hukukçu incelemesi; yurt dışı aktarım dayanağı ve Kurul bildirimi
- [ ] VERBİS kayıt yükümlülüğünün değerlendirilmesi
- [ ] Supabase veri işleme sözleşmesi (DPA) ve standart sözleşme
- [ ] Saklama süresinin kesinleştirilmesi
