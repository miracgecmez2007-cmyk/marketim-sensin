# Faz 2 Veri Sözleşmesi (veritabanı ↔ uygulama)

Güncelleme: 17 Kasım 2026. Veritabanı (`supabase/schema.sql`) ve uygulama (`kb-toprak.html`) bu belgeye birebir uyar.
Bir ad değişecekse önce bu belge değişir.

## Altyapı
- Supabase projesi, bölge **Frankfurt (eu-central-1)**. Postgres + Auth (GoTrue) + PostgREST.
- Uygulama Supabase JS kütüphanesi **kullanmaz**; doğrudan `fetch` ile REST çağırır (tek dosya, CDN yok kuralı).
- İstemcide yalnızca **anon (public) key** bulunur. `service_role` anahtarı hiçbir dosyaya yazılmaz.
- Tüm güvenlik **RLS** ile veritabanında sağlanır; istemciye güvenilmez.

## Kimlik doğrulama (e-posta ile 6 haneli kod, şifresiz)
| Amaç | İstek |
|---|---|
| Kod gönder | `POST {url}/auth/v1/otp` gövde `{"email": "...", "create_user": true}` |
| Kodu doğrula | `POST {url}/auth/v1/verify` gövde `{"type": "email", "email": "...", "token": "123456"}` → `access_token`, `refresh_token`, `expires_in`, `user` |
| Oturum yenile | `POST {url}/auth/v1/token?grant_type=refresh_token` gövde `{"refresh_token": "..."}` |
| Çıkış | `POST {url}/auth/v1/logout` (Authorization ile) |

Her istekte `apikey: {anonKey}` başlığı; oturum varsa `Authorization: Bearer {access_token}`.
Supabase e-posta şablonu `{{ .Token }}` içermelidir (kurulum belgesinde anlatılır).

## Tablolar (şema `public`)
Tüm `id` alanları `uuid default gen_random_uuid()` (aksi yazılmadıkça). Zaman alanları `timestamptz`.

### organizations (kurum: kooperatif / bayi / işletme)
`id`, `name text not null` (2–120 karakter), `type text not null check in ('kooperatif','bayi','isletme')`, `province_plate text null` (2 haneli, '01'–'81'), `invite_code text unique not null` (10 karakter, karışmayan büyük harf + rakam, sunucu üretir; yalnızca owner/admin `my_organizations` ile görür), `created_by uuid` (auth.users), `created_at`, `updated_at`.

### profiles (kullanıcı profili; auth.users ile 1–1)
`id uuid primary key references auth.users on delete cascade`, `full_name text` (≤120), `phone text null` (≤20), `kvkk_notice_version text null`, `kvkk_notice_at timestamptz null`, `kvkk_consent_version text null`, `kvkk_consent_at timestamptz null`, `marketing_ok boolean not null default false`, `share_with_org boolean not null default false`, `created_at`, `updated_at`.
Yeni kullanıcı oluşunca tetikleyici boş profil satırı açar.

### memberships (kurum üyeliği)
`org_id uuid references organizations on delete cascade`, `user_id uuid references auth.users on delete cascade`, `role text not null check in ('owner','admin','agronomist','member')`, `status text not null default 'active' check in ('active','removed')`, `created_at`; birincil anahtar `(org_id, user_id)`.

### trials (tek satır = bir eşleştirilmiş ölçüm; yerel kayıtla birebir)
`id`, `client_id text not null` (cihazdaki kaydın kimliği, ≤64), `user_id uuid not null default auth.uid() references auth.users on delete cascade`, `org_id uuid null references organizations on delete set null`, `crop text not null` (1–80), `variety text not null default ''` (≤80), `region text not null default ''` (≤120), `season text not null default ''` (≤40), `ctrl_kg_da numeric(10,2) not null check (ctrl_kg_da >= 0 and ctrl_kg_da <= 100000)`, `kb_kg_da numeric(10,2) not null check (aynı)`, `visibility text not null default 'private' check in ('private','org')`, `measured_at date null`, `created_at`, `updated_at` (tetikleyici günceller), `deleted_at timestamptz null` (yumuşak silme).
`unique (user_id, client_id)` — istemci aynı kaydı tekrar gönderirse üzerine yazar (idempotent).
`visibility = 'org'` ise `org_id` boş olamaz. **Örnek (ÖRNEK) kayıtlar asla buluta gönderilmez.**

### products (katalog; yalnızca panelden düzenlenir)
`id text primary key` (ör. `kb-bio-gel`), `name text not null`, `category text not null`, `description text not null default ''`, `dose_text text not null default ''`, `tescil_no text not null default ''`, `tescil_doc_url text not null default ''`, `label_url text not null default ''`, `active boolean not null default true`, `sort int not null default 0`, `updated_at`.
Başlangıç verisi: KB Bio-Gel, KB Liquid Organic, KB Nitro-Boost (uygulamadaki metinlerle aynı; `tescil_no` boş).

### quote_requests (teklif talepleri)
`id`, `created_at`, `user_id uuid null default auth.uid()`, `org_id uuid null`, `name text not null` (2–120), `phone text not null` (7–20), `city text not null default ''` (≤80), `product_id text null references products`, `message text not null default ''` (≤1000), `status text not null default 'yeni' check in ('yeni','arandi','teklif_verildi','kapandi')`.

### consents (onay kaydı; değiştirilemez günlük)
`id`, `user_id uuid not null default auth.uid()`, `kind text not null check in ('kvkk_notice','kvkk_explicit','marketing')`, `version text not null`, `granted boolean not null`, `created_at`.

## Yardımcı fonksiyonlar (RPC: `POST {url}/rest/v1/rpc/<ad>`)
| Ad | Girdi | Çıktı | Not |
|---|---|---|---|
| `create_organization` | `p_name text, p_type text, p_plate text` | kurum satırı | Çağıran `owner` olur; davet kodu üretilir. |
| `join_organization` | `p_code text` | `org_id uuid` veya `null` | Geçerli kodla `member` olarak katılır (zaten üyeyse aynı id döner). Kod geçersizse, son 1 saatte 10 deneme aşıldıysa ya da kullanıcı o kurumdan çıkarıldıysa **hata değil `null`** döner (deneme kaydı korunur). |
| `rotate_invite_code` | `p_org uuid` | yeni kod `text` | Yalnızca owner/admin. Eski kod hemen geçersiz olur. |
| `my_organizations` | — | `org_id, name, type, role, invite_code` | `invite_code` yalnızca owner/admin için dolu, diğerlerine `null`. |
| `leave_organization` | `p_org uuid` | — | Son owner ayrılamaz (hata). Ayrılanın kurumla paylaştığı ölçümler özele döner. |

Fonksiyonlar `security definer`, `set search_path = public`, girdi doğrular.

## Satır güvenliği (RLS) — özet kural
- **profiles:** yalnızca kendi satırını okur/günceller.
- **organizations:** yalnızca üyesi olduğu (status `active`) kurumları okur; yalnızca owner/admin günceller; doğrudan insert yok (RPC ile).
- **memberships:** kendi satırlarını ve owner/admin olduğu kurumların satırlarını okur; rol değişikliği/çıkarma yalnızca owner/admin; doğrudan insert yok (RPC ile).
- **trials:** kendi satırlarını okur/yazar/siler; ayrıca `visibility='org'` ve `deleted_at is null` olan, aktif üyesi olduğu kurumların satırlarını **yalnızca okur**. Yazarken `user_id = auth.uid()` ve `org_id` doluysa aktif üyelik şart.
- **products:** herkes (anon dahil) `active = true` olanları okur; yazma yok (yalnızca panel/service_role).
- **quote_requests:** anon ve oturumlu kullanıcı ekleyebilir (alan sınırlarıyla); okuma yalnızca kendi kaydı veya kurumunun owner/admin'i.
- **consents:** yalnızca kendi kaydını ekler ve okur; güncelleme/silme yok.

## Uygulama tarafı anahtarlar (localStorage, hepsi try/catch içinde)
| Anahtar | İçerik |
|---|---|
| `kb_toprak_trials_v4` | Mevcut yerel ölçümler (değişmez). Kayda eklenen alanlar: `updatedAt` (ms), `sync` (`'local'` · `'pending'` · `'synced'`), `remoteId` (uuid, varsa). |
| `kb_toprak_tombstones_v1` | Silinen ve bulutta da silinmesi gereken `client_id` listesi. |
| `kb_toprak_session_v1` | `{access_token, refresh_token, expires_at, user:{id,email}}` |
| `kb_toprak_cloud_meta_v1` | `{lastPullAt, orgId, shareWithOrg}` |

`BULUT = { url: "", anonKey: "" }` yapılandırması `ISLETME` bloğunun yanında durur. Boşsa bulut özellikleri gizlenir ve uygulama bugünkü gibi yalnızca cihazda çalışır.

## KVKK metin sürümleri
`kvkk_notice_version` ve `kvkk_consent_version` = `"2026-11-taslak"` (hukukçu onayından sonra değişir).

## Güvenlik incelemesi sonrası eklemeler (17 Kasım 2026)
- **invite_attempts** (`user_id`, `at`): yalnızca `join_organization` yazar; istemciye kapalı (RLS açık, yetki yok). Saatte 10 deneme sınırı.
- **trials** ekleme/güncelleme ek şartı: `visibility = 'private'` ya da kullanıcının `profiles.share_with_org = true` olması (paylaşım onayı sunucuda da denetlenir).
- **quote_requests** sınırı: dakikada toplam 20, aynı telefondan 10 dakikada 3 talep; aşılırsa Türkçe hata. `user_id` ve `org_id` silinen kullanıcı/kurumda `null` olur.
- Yalnızca **owner** admin rolünü değiştirebilir veya çıkarılmış üyeyi yeniden etkinleştirebilir; admin yalnızca üyeleri yönetir.
- İleride eklenecek tablo ve fonksiyonlar anon/authenticated'a kendiliğinden açılmaz (varsayılan yetkiler geri alındı).
