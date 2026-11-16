-- =====================================================================
-- KB TOPRAK — Faz 2 veritabanı şeması (Supabase / Postgres 15+)
-- Kaynak: docs/FAZ2-VERI-SOZLESMESI.md (bu dosya o belgeye uyar)
--
-- NASIL ÇALIŞTIRILIR: Supabase panelinde SQL Editor → yeni sorgu →
-- bu dosyanın tamamını yapıştırın → Run. Yeni (boş) bir projede
-- çalıştırılmak üzere yazıldı; tekrar çalıştırmak da güvenlidir
-- (var olan tablolar ve veriler silinmez, kurallar ve yetkiler yeniden kurulur).
--
-- GÜVENLİK İLKESİ: İstemciye (uygulamaya) güvenilmez. Kim neyi
-- okuyup yazabilir, burada RLS (satır güvenliği) ve GRANT ile belirlenir.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 0) Uzantılar
-- gen_random_uuid() Postgres 13+ çekirdeğinde var; pgcrypto GEREKMEZ.
-- Davet kodu da gen_random_uuid() içindeki güçlü rastgelelikten üretilir.
-- ---------------------------------------------------------------------


-- ---------------------------------------------------------------------
-- 1) TABLOLAR
-- ---------------------------------------------------------------------

-- Kurumlar (kooperatif / bayi / işletme)
create table if not exists public.organizations (
  id             uuid primary key default gen_random_uuid(),
  name           text not null,
  type           text not null,
  province_plate text null,
  invite_code    text not null,
  created_by     uuid null references auth.users (id) on delete set null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  constraint organizations_name_len    check (char_length(btrim(name)) between 2 and 120),
  constraint organizations_type_chk    check (type in ('kooperatif', 'bayi', 'isletme')),
  constraint organizations_plate_chk   check (province_plate is null
                                              or (province_plate ~ '^[0-9]{2}$'
                                                  and province_plate between '01' and '81')),
  -- Yeni kodlar 10 karakterdir; {8,10} yalnızca eski sürümle açılmış kodlar için tolerans
  constraint organizations_invite_fmt  check (invite_code ~ '^[A-Z0-9]{8,10}$'),
  constraint organizations_invite_key  unique (invite_code)
);
comment on table public.organizations is 'Kurumlar. invite_code sütunu üyelere kapalıdır; yalnızca my_organizations() ile owner/admin görür.';

-- Kullanıcı profili (auth.users ile 1–1)
create table if not exists public.profiles (
  id                   uuid primary key references auth.users (id) on delete cascade,
  full_name            text null,
  phone                text null,
  kvkk_notice_version  text null,
  kvkk_notice_at       timestamptz null,
  kvkk_consent_version text null,
  kvkk_consent_at      timestamptz null,
  marketing_ok         boolean not null default false,
  share_with_org       boolean not null default false,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now(),
  constraint profiles_full_name_len check (full_name is null or char_length(full_name) <= 120),
  constraint profiles_phone_len     check (phone is null or char_length(phone) <= 20),
  constraint profiles_notice_v_len  check (kvkk_notice_version is null or char_length(kvkk_notice_version) <= 40),
  constraint profiles_consent_v_len check (kvkk_consent_version is null or char_length(kvkk_consent_version) <= 40)
);
comment on table public.profiles is 'Kullanıcı profili; yeni kullanıcı oluşunca tetikleyici boş satır açar. share_with_org=true olmadan kurumla ölçüm paylaşılamaz.';

-- Kurum üyelikleri
create table if not exists public.memberships (
  org_id     uuid not null references public.organizations (id) on delete cascade,
  user_id    uuid not null references auth.users (id) on delete cascade,
  role       text not null,
  status     text not null default 'active',
  created_at timestamptz not null default now(),
  constraint memberships_pkey       primary key (org_id, user_id),
  constraint memberships_role_chk   check (role in ('owner', 'admin', 'agronomist', 'member')),
  constraint memberships_status_chk check (status in ('active', 'removed'))
);
comment on table public.memberships is 'Kurum üyeliği. Doğrudan eklenemez/silinemez; create_organization / join_organization / leave_organization ile değişir.';

-- Davet kodu denemeleri (kaba kuvvet / brute force sınırı için).
-- Uygulama bu tabloya erişemez; yalnızca join_organization() yazar.
create table if not exists public.invite_attempts (
  user_id uuid not null default auth.uid(),
  at      timestamptz not null default now()
);
comment on table public.invite_attempts is 'Davet kodu denemeleri. Saatte 10''dan fazla deneme sonuçsuz kalır. İstemci erişimi yok.';

-- Saha ölçümleri (bir satır = bir eşleştirilmiş ölçüm)
create table if not exists public.trials (
  id          uuid primary key default gen_random_uuid(),
  client_id   text not null,
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  org_id      uuid null references public.organizations (id) on delete set null,
  crop        text not null,
  variety     text not null default '',
  region      text not null default '',
  season      text not null default '',
  ctrl_kg_da  numeric(10,2) not null,
  kb_kg_da    numeric(10,2) not null,
  visibility  text not null default 'private',
  measured_at date null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  deleted_at  timestamptz null,
  constraint trials_client_id_len   check (char_length(client_id) between 1 and 64),
  constraint trials_crop_len        check (char_length(btrim(crop)) >= 1 and char_length(crop) <= 80),
  constraint trials_variety_len     check (char_length(variety) <= 80),
  constraint trials_region_len      check (char_length(region) <= 120),
  constraint trials_season_len      check (char_length(season) <= 40),
  constraint trials_ctrl_range      check (ctrl_kg_da >= 0 and ctrl_kg_da <= 100000),
  constraint trials_kb_range        check (kb_kg_da >= 0 and kb_kg_da <= 100000),
  constraint trials_visibility_chk  check (visibility in ('private', 'org')),
  -- Kurumla paylaşılan kayıtta kurum boş olamaz
  constraint trials_org_visibility  check (visibility = 'private' or org_id is not null),
  -- İstemci aynı kaydı tekrar gönderirse üzerine yazar (idempotent upsert)
  constraint trials_user_client_key unique (user_id, client_id)
);
comment on table public.trials is 'Saha ölçümleri. ÖRNEK kayıtlar buluta gönderilmez. deleted_at = yumuşak silme.';

-- Ürün kataloğu (yalnızca panelden / service_role ile düzenlenir)
create table if not exists public.products (
  id             text primary key,
  name           text not null,
  category       text not null,
  description    text not null default '',
  dose_text      text not null default '',
  tescil_no      text not null default '',
  tescil_doc_url text not null default '',
  label_url      text not null default '',
  active         boolean not null default true,
  sort           int not null default 0,
  updated_at     timestamptz not null default now()
);
comment on table public.products is 'Ürün kataloğu. Herkes aktif ürünleri okur; yazma yalnızca Supabase panelinden.';

-- Teklif talepleri
create table if not exists public.quote_requests (
  id         uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  user_id    uuid null default auth.uid(),
  org_id     uuid null,
  name       text not null,
  phone      text not null,
  city       text not null default '',
  product_id text null references public.products (id),
  message    text not null default '',
  status     text not null default 'yeni',
  constraint quote_requests_user_fk     foreign key (user_id) references auth.users (id) on delete set null,
  constraint quote_requests_org_fk      foreign key (org_id) references public.organizations (id) on delete set null,
  constraint quote_requests_name_len    check (char_length(btrim(name)) between 2 and 120 and char_length(name) <= 120),
  constraint quote_requests_phone_len   check (char_length(btrim(phone)) between 7 and 20 and char_length(phone) <= 20),
  constraint quote_requests_city_len    check (char_length(city) <= 80),
  constraint quote_requests_message_len check (char_length(message) <= 1000),
  constraint quote_requests_status_chk  check (status in ('yeni', 'arandi', 'teklif_verildi', 'kapandi'))
);
comment on table public.quote_requests is 'Teklif talepleri. Ziyaretçi ve üye ekleyebilir (hız sınırlı); okuma: kendi kaydı veya kurumunun owner/admin''i.';

-- Onay kayıtları (değiştirilemez günlük)
create table if not exists public.consents (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null default auth.uid(),
  kind       text not null,
  version    text not null,
  granted    boolean not null,
  created_at timestamptz not null default now(),
  constraint consents_kind_chk    check (kind in ('kvkk_notice', 'kvkk_explicit', 'marketing')),
  constraint consents_version_len check (char_length(version) between 1 and 40)
);
comment on table public.consents is 'KVKK onay günlüğü. Yalnızca eklenir; güncelleme/silme yoktur.';
-- BİLİNÇLİ OLARAK auth.users'a bağlı (foreign key) DEĞİL: kullanıcı hesabı silinse bile
-- onay kaydı hukuki ispat olarak kalır (yalnızca kullanıcı kimliği uuid'i; ad/e-posta yok).
-- Ne kadar süre saklanacağına veri sorumlusu / hukukçu karar vermeli (docs/KVKK-TASLAK.md).
comment on column public.consents.user_id is 'Bilinçli olarak foreign key yok: hesap silinse de onay kaydı ispat için kalır. Saklama süresine hukukçu karar verir.';


-- ---------------------------------------------------------------------
-- 1b) ESKİ SÜRÜMDEN GÜNCELLEME (tekrar çalıştırmada eksikleri tamamlar;
--     yeni projede hiçbir şey yapmaz)
-- ---------------------------------------------------------------------
alter table public.organizations drop constraint if exists organizations_invite_fmt;
alter table public.organizations add constraint organizations_invite_fmt
  check (invite_code ~ '^[A-Z0-9]{8,10}$');

do $mig$
begin
  if not exists (select 1 from pg_constraint
                  where conname = 'quote_requests_user_fk'
                    and conrelid = 'public.quote_requests'::regclass) then
    alter table public.quote_requests
      add constraint quote_requests_user_fk foreign key (user_id)
      references auth.users (id) on delete set null;
  end if;
  if not exists (select 1 from pg_constraint
                  where conname = 'quote_requests_org_fk'
                    and conrelid = 'public.quote_requests'::regclass) then
    alter table public.quote_requests
      add constraint quote_requests_org_fk foreign key (org_id)
      references public.organizations (id) on delete set null;
  end if;
end;
$mig$;


-- ---------------------------------------------------------------------
-- 2) İNDEKSLER
-- ---------------------------------------------------------------------
create index if not exists trials_org_id_idx            on public.trials (org_id) where deleted_at is null;
create index if not exists trials_user_updated_idx      on public.trials (user_id, updated_at);
create index if not exists memberships_user_id_idx      on public.memberships (user_id);
create index if not exists organizations_created_by_idx on public.organizations (created_by);
create index if not exists invite_attempts_user_at_idx  on public.invite_attempts (user_id, at);
create index if not exists quote_requests_created_idx   on public.quote_requests (created_at desc);
create index if not exists quote_requests_org_idx       on public.quote_requests (org_id) where org_id is not null;
create index if not exists quote_requests_user_idx      on public.quote_requests (user_id) where user_id is not null;
create index if not exists consents_user_idx            on public.consents (user_id);


-- ---------------------------------------------------------------------
-- 3) YARDIMCI FONKSİYONLAR
-- Not: Tüm tablo adları public. ile tam yazılır (search_path saldırısına karşı).
-- ---------------------------------------------------------------------

-- updated_at alanını sunucu saatine çeker (istemcinin gönderdiği değer yok sayılır)
create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = public
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

-- Çağıran kullanıcı bu kurumun AKTİF üyesi mi?
-- SECURITY DEFINER: memberships tablosunu RLS'siz okur → politikalarda
-- kullanıldığında sonsuz döngü (recursive RLS) oluşmaz.
create or replace function public.is_org_member(org uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
      from public.memberships m
     where m.org_id = org
       and m.user_id = auth.uid()
       and m.status = 'active'
  );
$$;

-- Çağıran kullanıcı bu kurumun AKTİF owner/admin'i mi?
create or replace function public.is_org_admin(org uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
      from public.memberships m
     where m.org_id = org
       and m.user_id = auth.uid()
       and m.status = 'active'
       and m.role in ('owner', 'admin')
  );
$$;

-- 10 karakterlik davet kodu üretir. Karışan karakterler (I, L, O, 0, 1) yok.
-- Alfabe 31 karakter (31^10 ≈ 8×10^14 olasılık); modülo yanlılığını önlemek
-- için 248 ve üstü baytlar atılır.
create or replace function public.generate_invite_code()
returns text
language plpgsql
volatile
set search_path = public
as $$
declare
  v_alphabet constant text := 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
  -- UUID v4'te 6. ve 8. baytın bazı bitleri sabittir; yalnızca tamamen rastgele baytlar kullanılır
  v_pos      constant int[] := array[0, 1, 2, 3, 4, 5, 9, 10, 11, 12, 13, 14, 15];
  v_bytes    bytea;
  v_code     text := '';
  v_b        int;
  i          int;
begin
  while char_length(v_code) < 10 loop
    v_bytes := decode(replace(gen_random_uuid()::text, '-', ''), 'hex');
    foreach i in array v_pos loop
      v_b := get_byte(v_bytes, i);
      if v_b < 248 then
        v_code := v_code || substr(v_alphabet, (v_b % 31) + 1, 1);
        exit when char_length(v_code) = 10;
      end if;
    end loop;
  end loop;
  return v_code;
end;
$$;


-- ---------------------------------------------------------------------
-- 4) TETİKLEYİCİLER
-- ---------------------------------------------------------------------

-- updated_at tetikleyicileri
drop trigger if exists organizations_set_updated_at on public.organizations;
create trigger organizations_set_updated_at
  before insert or update on public.organizations
  for each row execute function public.set_updated_at();

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
  before insert or update on public.profiles
  for each row execute function public.set_updated_at();

drop trigger if exists trials_set_updated_at on public.trials;
create trigger trials_set_updated_at
  before insert or update on public.trials
  for each row execute function public.set_updated_at();

drop trigger if exists products_set_updated_at on public.products;
create trigger products_set_updated_at
  before insert or update on public.products
  for each row execute function public.set_updated_at();

-- Yeni kullanıcı (auth.users) oluşunca boş profil satırı açar
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id) values (new.id)
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Şema sonradan kurulduysa, mevcut kullanıcılar için eksik profilleri tamamla
insert into public.profiles (id)
select u.id from auth.users u
on conflict (id) do nothing;

-- Üyelik güncelleme koruması:
--  * kurum/kullanıcı alanı değiştirilemez
--  * admin yalnızca member/agronomist üyeleri yönetir (rol değiştirir, çıkarır);
--    owner/admin rolü vermek-almak, owner/admin'i çıkarmak ve çıkarılmış
--    üyeyi geri almak YALNIZCA owner'a açık
--  * kurumun son aktif owner'ı düşürülemez/çıkarılamaz
-- Eşzamanlılık: kurum satırı kilitlenir (iki owner aynı anda birbirini düşüremez).
-- (Panelden / service_role ile yapılan işlemlerde auth.uid() boştur; kontrol atlanır.)
create or replace function public.memberships_guard()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_uid      uuid := auth.uid();
  v_is_owner boolean;
begin
  if new.org_id is distinct from old.org_id or new.user_id is distinct from old.user_id then
    raise exception 'Üyelik kaydının kurumu veya kullanıcısı değiştirilemez.';
  end if;

  if v_uid is null then
    return new;
  end if;

  perform 1 from public.organizations o where o.id = old.org_id for update;

  v_is_owner := exists (
    select 1 from public.memberships m
     where m.org_id = old.org_id and m.user_id = v_uid
       and m.role = 'owner' and m.status = 'active'
  );

  if not v_is_owner
     and (new.role is distinct from old.role or new.status is distinct from old.status) then
    if old.role in ('owner', 'admin') or new.role in ('owner', 'admin') then
      raise exception 'Sahip ve yönetici rollerini yalnızca kurum sahibi değiştirebilir.';
    end if;
    if old.status = 'removed' and new.status = 'active' then
      raise exception 'Çıkarılmış bir üyeyi yalnızca kurum sahibi geri alabilir.';
    end if;
  end if;

  if old.role = 'owner' and old.status = 'active'
     and (new.role <> 'owner' or new.status <> 'active')
     and not exists (
       select 1 from public.memberships m
        where m.org_id = old.org_id and m.user_id <> old.user_id
          and m.role = 'owner' and m.status = 'active'
     ) then
    raise exception 'Kurumun son sahibi düşürülemez veya çıkarılamaz. Önce başka bir üyeyi sahip yapın.';
  end if;

  return new;
end;
$$;

drop trigger if exists memberships_guard on public.memberships;
create trigger memberships_guard
  before update on public.memberships
  for each row execute function public.memberships_guard();

-- Üyelik bittiğinde (ayrılma = satır silinir, çıkarılma = status 'removed')
-- o kişinin bu kurumla paylaştığı ölçümler özel hale getirilir.
create or replace function public.memberships_unshare()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'DELETE' then
    update public.trials
       set visibility = 'private', org_id = null
     where user_id = old.user_id and org_id = old.org_id;
    return old;
  elsif old.status = 'active' and new.status <> 'active' then
    update public.trials
       set visibility = 'private', org_id = null
     where user_id = old.user_id and org_id = old.org_id;
  end if;
  return new;
end;
$$;

drop trigger if exists memberships_unshare on public.memberships;
create trigger memberships_unshare
  after update or delete on public.memberships
  for each row execute function public.memberships_unshare();

-- Kurum silinirse (yalnızca panelden mümkün) paylaşılan ölçümler önce özele çekilir;
-- aksi halde org_id boşalınca "paylaşılan kayıtta kurum boş olamaz" kuralı silmeyi engellerdi.
create or replace function public.organizations_before_delete()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  update public.trials
     set visibility = 'private', org_id = null
   where org_id = old.id;
  return old;
end;
$$;

drop trigger if exists organizations_before_delete on public.organizations;
create trigger organizations_before_delete
  before delete on public.organizations
  for each row execute function public.organizations_before_delete();

-- Teklif talebi seli (flood) koruması:
--  * son 1 dakikada toplam 20'den fazla talep → hata
--  * aynı telefondan (yalnızca rakamlar karşılaştırılır) son 10 dakikada 3'ten fazla → hata
-- Danışma kilidi (advisory lock) eşzamanlı eklemelerde sayımın doğru kalmasını sağlar.
create or replace function public.quote_requests_rate_limit()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_digits text := regexp_replace(coalesce(new.phone, ''), '[^0-9]', '', 'g');
begin
  perform pg_advisory_xact_lock(hashtext('kb_toprak_quote_requests_rate'));

  if (select count(*) from public.quote_requests q
       where q.created_at > now() - interval '1 minute') >= 20 then
    raise exception 'Şu anda çok fazla teklif talebi alınıyor. Lütfen birkaç dakika sonra tekrar deneyin.';
  end if;

  if (select count(*) from public.quote_requests q
       where q.created_at > now() - interval '10 minutes'
         and regexp_replace(q.phone, '[^0-9]', '', 'g') = v_digits) >= 3 then
    raise exception 'Bu telefon numarasıyla kısa sürede çok fazla talep gönderildi. Lütfen daha sonra tekrar deneyin.';
  end if;

  return new;
end;
$$;

drop trigger if exists quote_requests_rate_limit on public.quote_requests;
create trigger quote_requests_rate_limit
  before insert on public.quote_requests
  for each row execute function public.quote_requests_rate_limit();


-- ---------------------------------------------------------------------
-- 5) RPC FONKSİYONLARI (POST {url}/rest/v1/rpc/<ad>)
-- ---------------------------------------------------------------------

-- Kurum oluşturur; çağıran 'owner' olur; 10 karakterlik davet kodu üretilir.
create or replace function public.create_organization(p_name text, p_type text, p_plate text default null)
returns public.organizations
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_uid   uuid := auth.uid();
  v_name  text := btrim(coalesce(p_name, ''));
  v_type  text := lower(btrim(coalesce(p_type, '')));
  v_plate text := nullif(btrim(coalesce(p_plate, '')), '');
  v_org   public.organizations;
  v_try   int := 0;
begin
  if v_uid is null then
    raise exception 'Bu işlem için oturum açmanız gerekiyor.';
  end if;
  if char_length(v_name) < 2 or char_length(v_name) > 120 then
    raise exception 'Kurum adı 2 ile 120 karakter arasında olmalı.';
  end if;
  if v_type not in ('kooperatif', 'bayi', 'isletme') then
    raise exception 'Kurum türü kooperatif, bayi veya isletme olmalı.';
  end if;
  if v_plate is not null then
    if v_plate ~ '^[0-9]$' then
      v_plate := '0' || v_plate;          -- '6' → '06'
    end if;
    if v_plate !~ '^[0-9]{2}$' or v_plate < '01' or v_plate > '81' then
      raise exception 'İl plaka kodu 01 ile 81 arasında olmalı.';
    end if;
  end if;

  -- Aynı kullanıcının eşzamanlı istekleri sırayla işlenir (sınır aşılamasın)
  perform pg_advisory_xact_lock(hashtext(v_uid::text));

  if (select count(*) from public.organizations o where o.created_by = v_uid) >= 20 then
    raise exception 'Bir kullanıcı en fazla 20 kurum oluşturabilir.';
  end if;

  loop
    v_try := v_try + 1;
    begin
      insert into public.organizations (name, type, province_plate, invite_code, created_by)
      values (v_name, v_type, v_plate, public.generate_invite_code(), v_uid)
      returning * into v_org;
      exit;
    exception when unique_violation then
      if v_try >= 10 then
        raise exception 'Davet kodu üretilemedi, lütfen tekrar deneyin.';
      end if;
    end;
  end loop;

  insert into public.memberships (org_id, user_id, role, status)
  values (v_org.id, v_uid, 'owner', 'active');

  return v_org;
end;
$$;

-- Davet koduyla 'member' olarak katılır.
-- DÖNÜŞ: kurum id'si (başarılı ya da zaten aktif üye) VEYA NULL.
-- NULL şu durumların HEPSİNDE döner ve bilinçli olarak ayırt edilmez
-- (kaba kuvvetle kod tahminine bilgi sızdırmamak için):
--   kod yanlış · son 1 saatte 10'dan fazla deneme · kurumdan çıkarılmış · 50 üyelik sınırı dolu.
-- Hata (exception) yalnızca: oturum yok veya kod biçimi bozuk.
-- Not: NULL döndürmek (hata yerine) deneme kaydının geri alınmamasını sağlar.
create or replace function public.join_organization(p_code text)
returns uuid
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_uid    uuid := auth.uid();
  v_code   text := upper(regexp_replace(coalesce(p_code, ''), '[[:space:]-]', '', 'g'));
  v_org    uuid;
  v_status text;
begin
  if v_uid is null then
    raise exception 'Bu işlem için oturum açmanız gerekiyor.';
  end if;
  if v_code !~ '^[A-Z0-9]{8,10}$' then
    raise exception 'Davet kodu 10 karakter olmalı (harf ve rakam).';
  end if;

  perform pg_advisory_xact_lock(hashtext(v_uid::text));

  -- Önce denemeyi kaydet (eski kayıtları temizleyerek)
  delete from public.invite_attempts a
   where a.user_id = v_uid and a.at < now() - interval '1 day';
  insert into public.invite_attempts (user_id) values (v_uid);

  if (select count(*) from public.invite_attempts a
       where a.user_id = v_uid and a.at > now() - interval '1 hour') > 10 then
    return null;
  end if;

  select o.id into v_org from public.organizations o where o.invite_code = v_code;
  if v_org is null then
    return null;
  end if;

  select m.status into v_status
    from public.memberships m
   where m.org_id = v_org and m.user_id = v_uid;

  if v_status = 'active' then
    return v_org;
  elsif v_status = 'removed' then
    return null;
  end if;

  if (select count(*) from public.memberships m where m.user_id = v_uid and m.status = 'active') >= 50 then
    return null;
  end if;

  insert into public.memberships (org_id, user_id, role, status)
  values (v_org, v_uid, 'member', 'active')
  on conflict (org_id, user_id) do nothing;

  return v_org;
end;
$$;

-- Davet kodunu yeniler (yalnızca owner/admin). Yeni kodu döndürür; eski kod hemen geçersizdir.
create or replace function public.rotate_invite_code(p_org uuid)
returns text
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_uid  uuid := auth.uid();
  v_code text;
  v_try  int := 0;
begin
  if v_uid is null then
    raise exception 'Bu işlem için oturum açmanız gerekiyor.';
  end if;
  if p_org is null then
    raise exception 'Kurum belirtilmedi.';
  end if;
  if not public.is_org_admin(p_org) then
    raise exception 'Davet kodunu yalnızca kurum sahibi veya yöneticisi yenileyebilir.';
  end if;

  perform 1 from public.organizations o where o.id = p_org for update;

  loop
    v_try := v_try + 1;
    v_code := public.generate_invite_code();
    begin
      update public.organizations set invite_code = v_code where id = p_org;
      exit;
    exception when unique_violation then
      if v_try >= 10 then
        raise exception 'Davet kodu üretilemedi, lütfen tekrar deneyin.';
      end if;
    end;
  end loop;

  return v_code;
end;
$$;

-- Çağıranın aktif üyelikleri. invite_code yalnızca owner/admin için dolu.
create or replace function public.my_organizations()
returns table (org_id uuid, name text, type text, role text, invite_code text)
language sql
stable
security definer
set search_path = public
as $$
  select o.id,
         o.name,
         o.type,
         m.role,
         case when m.role in ('owner', 'admin') then o.invite_code else null end
    from public.memberships m
    join public.organizations o on o.id = m.org_id
   where m.user_id = auth.uid()
     and m.status = 'active'
   order by o.name;
$$;

-- Kurumdan ayrılır (üyelik satırı silinir; paylaşılan ölçümler özele döner).
-- Son owner ayrılamaz. Kurum satırı kilitlenir (iki owner aynı anda ayrılamasın).
create or replace function public.leave_organization(p_org uuid)
returns void
language plpgsql
volatile
security definer
set search_path = public
as $$
declare
  v_uid  uuid := auth.uid();
  v_role text;
begin
  if v_uid is null then
    raise exception 'Bu işlem için oturum açmanız gerekiyor.';
  end if;
  if p_org is null then
    raise exception 'Kurum belirtilmedi.';
  end if;

  perform 1 from public.organizations o where o.id = p_org for update;

  select m.role into v_role
    from public.memberships m
   where m.org_id = p_org and m.user_id = v_uid and m.status = 'active';

  if v_role is null then
    raise exception 'Bu kurumun aktif üyesi değilsiniz.';
  end if;

  if v_role = 'owner' and not exists (
    select 1 from public.memberships m
     where m.org_id = p_org and m.user_id <> v_uid
       and m.role = 'owner' and m.status = 'active'
  ) then
    raise exception 'Kurumun tek sahibi olduğunuz için ayrılamazsınız. Önce başka bir üyeyi sahip yapın.';
  end if;

  delete from public.memberships m
   where m.org_id = p_org and m.user_id = v_uid;
end;
$$;


-- ---------------------------------------------------------------------
-- 6) SATIR GÜVENLİĞİ (RLS) — her tabloda açık
-- ---------------------------------------------------------------------
alter table public.organizations   enable row level security;
alter table public.profiles        enable row level security;
alter table public.memberships     enable row level security;
alter table public.invite_attempts enable row level security;  -- politika YOK = istemciye tamamen kapalı
alter table public.trials          enable row level security;
alter table public.products        enable row level security;
alter table public.quote_requests  enable row level security;
alter table public.consents        enable row level security;

-- profiles: yalnızca kendi satırı (ekleme tetikleyiciyle, silme hesap silinince)
drop policy if exists profiles_select_own on public.profiles;
create policy profiles_select_own on public.profiles
  for select to authenticated
  using (id = (select auth.uid()));

drop policy if exists profiles_update_own on public.profiles;
create policy profiles_update_own on public.profiles
  for update to authenticated
  using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

-- organizations: üyesi olduğu kurumları okur; owner/admin günceller; insert/delete yok
drop policy if exists organizations_select_member on public.organizations;
create policy organizations_select_member on public.organizations
  for select to authenticated
  using (public.is_org_member(id));

drop policy if exists organizations_update_admin on public.organizations;
create policy organizations_update_admin on public.organizations
  for update to authenticated
  using (public.is_org_admin(id))
  with check (public.is_org_admin(id));

-- memberships: kendi satırları + owner/admin olduğu kurumların satırları okunur.
-- Güncelleme yalnızca owner/admin ve KENDİ satırı hariç (kimse kendi rolünü değiştiremez).
-- Ayrıntılı rol kuralları memberships_guard tetikleyicisinde. Doğrudan insert/delete yok.
drop policy if exists memberships_select on public.memberships;
create policy memberships_select on public.memberships
  for select to authenticated
  using (user_id = (select auth.uid()) or public.is_org_admin(org_id));

drop policy if exists memberships_update_admin on public.memberships;
create policy memberships_update_admin on public.memberships
  for update to authenticated
  using (public.is_org_admin(org_id) and user_id <> (select auth.uid()))
  with check (public.is_org_admin(org_id) and user_id <> (select auth.uid()));

-- trials: kendi satırları (oku/yaz/sil) + kurumla paylaşılanları YALNIZCA okur.
-- Kurumla paylaşmak (visibility='org') için profilde share_with_org = true olmalı.
drop policy if exists trials_select_own on public.trials;
create policy trials_select_own on public.trials
  for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists trials_select_org on public.trials;
create policy trials_select_org on public.trials
  for select to authenticated
  using (
    visibility = 'org'
    and deleted_at is null
    and org_id is not null
    and public.is_org_member(org_id)
  );

drop policy if exists trials_insert_own on public.trials;
create policy trials_insert_own on public.trials
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and (org_id is null or public.is_org_member(org_id))
    and (visibility = 'private'
         or exists (select 1 from public.profiles p
                     where p.id = (select auth.uid()) and p.share_with_org))
  );

drop policy if exists trials_update_own on public.trials;
create policy trials_update_own on public.trials
  for update to authenticated
  using (user_id = (select auth.uid()))
  with check (
    user_id = (select auth.uid())
    and (org_id is null or public.is_org_member(org_id))
    and (visibility = 'private'
         or exists (select 1 from public.profiles p
                     where p.id = (select auth.uid()) and p.share_with_org))
  );

drop policy if exists trials_delete_own on public.trials;
create policy trials_delete_own on public.trials
  for delete to authenticated
  using (user_id = (select auth.uid()));

-- products: herkes aktif ürünleri okur; yazma politikası YOK (yalnızca panel)
drop policy if exists products_select_active on public.products;
create policy products_select_active on public.products
  for select to anon, authenticated
  using (active);

-- quote_requests: ziyaretçi ve üye ekler; okuma kendi kaydı veya kurumunun owner/admin'i
drop policy if exists quote_requests_insert_anon on public.quote_requests;
create policy quote_requests_insert_anon on public.quote_requests
  for insert to anon
  with check (user_id is null and org_id is null);

drop policy if exists quote_requests_insert_auth on public.quote_requests;
create policy quote_requests_insert_auth on public.quote_requests
  for insert to authenticated
  with check (
    (user_id is null or user_id = (select auth.uid()))
    and (org_id is null or public.is_org_member(org_id))
  );

drop policy if exists quote_requests_select on public.quote_requests;
create policy quote_requests_select on public.quote_requests
  for select to authenticated
  using (
    user_id = (select auth.uid())
    or (org_id is not null and public.is_org_admin(org_id))
  );

-- consents: yalnızca kendi kaydını ekler ve okur; güncelleme/silme yok
drop policy if exists consents_insert_own on public.consents;
create policy consents_insert_own on public.consents
  for insert to authenticated
  with check (user_id = (select auth.uid()));

drop policy if exists consents_select_own on public.consents;
create policy consents_select_own on public.consents
  for select to authenticated
  using (user_id = (select auth.uid()));


-- ---------------------------------------------------------------------
-- 7) YETKİLER (GRANT / REVOKE)
-- Supabase varsayılanda anon/authenticated'a tüm tablo yetkilerini verir.
-- Önce hepsini geri alıp yalnızca gerekenleri veriyoruz (RLS'e ek ikinci kilit).
-- ---------------------------------------------------------------------
grant usage on schema public to anon, authenticated, service_role;

-- Gelecekte bu betiği çalıştıran rolün (SQL Editor'de genelde "postgres")
-- public şemasında oluşturacağı YENİ tablo/fonksiyonlar anon/authenticated'a
-- otomatik açılmasın. Not: Postgres'in "fonksiyonlar herkese (PUBLIC)
-- çalıştırılabilir" yerleşik varsayılanı şema bazında geri alınamaz (bu satır
-- PUBLIC için etkisizdir); bu yüzden aşağıda her fonksiyon için ayrıca REVOKE var.
-- Panelden ileride yeni tablo açarsanız uygulamanın görmesi için GRANT gerekir.
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke execute on functions from public, anon, authenticated;

revoke all on table
  public.organizations, public.profiles, public.memberships, public.invite_attempts,
  public.trials, public.products, public.quote_requests, public.consents
from public, anon, authenticated;

grant all on table
  public.organizations, public.profiles, public.memberships, public.invite_attempts,
  public.trials, public.products, public.quote_requests, public.consents
to service_role;

-- organizations: invite_code HARİÇ sütunlar okunabilir (sütun düzeyinde yetki).
-- Sonuç: invite_code ne okunabilir ne de filtrede (where invite_code=...) kullanılabilir.
-- DİKKAT (uygulama için): select=* kullanılamaz; sütunlar tek tek yazılmalı.
grant select (id, name, type, province_plate, created_by, created_at, updated_at)
  on public.organizations to authenticated;
grant update (name, type, province_plate) on public.organizations to authenticated;

-- profiles
grant select on public.profiles to authenticated;
grant update (full_name, phone, kvkk_notice_version, kvkk_notice_at,
              kvkk_consent_version, kvkk_consent_at, marketing_ok, share_with_org)
  on public.profiles to authenticated;

-- memberships: yalnızca rol/durum güncellenebilir; insert/delete yok
grant select on public.memberships to authenticated;
grant update (role, status) on public.memberships to authenticated;

-- invite_attempts: istemciye HİÇBİR yetki yok (yalnızca join_organization yazar)

-- trials
grant select, insert, update, delete on public.trials to authenticated;

-- products: yalnızca okuma
grant select on public.products to anon, authenticated;

-- quote_requests: ziyaretçi yalnızca form alanlarını ekleyebilir, okuyamaz
grant insert (name, phone, city, product_id, message) on public.quote_requests to anon;
grant insert (name, phone, city, product_id, message, org_id, user_id) on public.quote_requests to authenticated;
grant select on public.quote_requests to authenticated;

-- consents: yalnızca ekleme ve okuma
grant insert (user_id, kind, version, granted) on public.consents to authenticated;
grant select on public.consents to authenticated;

-- Fonksiyonlar: Postgres varsayılanda herkese EXECUTE verir; geri alıyoruz.
revoke execute on function
  public.set_updated_at(),
  public.is_org_member(uuid),
  public.is_org_admin(uuid),
  public.generate_invite_code(),
  public.handle_new_user(),
  public.memberships_guard(),
  public.memberships_unshare(),
  public.organizations_before_delete(),
  public.quote_requests_rate_limit(),
  public.create_organization(text, text, text),
  public.join_organization(text),
  public.rotate_invite_code(uuid),
  public.my_organizations(),
  public.leave_organization(uuid)
from public, anon, authenticated;

-- Oturumlu kullanıcı: 5 RPC + politikaların kullandığı 2 yardımcı.
-- (Ziyaretçi/anon hiçbir fonksiyonu çağıramaz.)
grant execute on function
  public.is_org_member(uuid),
  public.is_org_admin(uuid),
  public.create_organization(text, text, text),
  public.join_organization(text),
  public.rotate_invite_code(uuid),
  public.my_organizations(),
  public.leave_organization(uuid)
to authenticated;

grant execute on function
  public.is_org_member(uuid),
  public.is_org_admin(uuid),
  public.generate_invite_code(),
  public.create_organization(text, text, text),
  public.join_organization(text),
  public.rotate_invite_code(uuid),
  public.my_organizations(),
  public.leave_organization(uuid)
to service_role;


-- ---------------------------------------------------------------------
-- 8) BAŞLANGIÇ VERİSİ — ürünler (uygulamadaki metinlerle aynı; tescil_no boş)
-- Var olan satırların üzerine yazmaz (panelden girilen tescil no korunur).
-- ---------------------------------------------------------------------
insert into public.products (id, name, category, description, dose_text, sort) values
  ('kb-bio-gel', 'KB Bio-Gel', 'Toprak Düzenleyici',
   'Jel yapılı toprak düzenleyici. Kullanım zamanı, dozu ve uygulama şekli ürün etiketine göre belirlenir.',
   '1.0 - 1.5 L / Dönüm', 1),
  ('kb-liquid-organic', 'KB Liquid Organic', 'Sıvı Organik Gübre',
   'Sıvı organik gübre. İçerik, doz ve uygulama dönemi için ürün etiketini okuyun.',
   '2.0 - 2.5 L / Dönüm', 2),
  ('kb-nitro-boost', 'KB Nitro-Boost', 'Biyolojik Aşılayıcı',
   'Mikrobiyal içerikli biyolojik aşılayıcı. Saklama ve uygulama koşulları ürün etiketinde belirtilir.',
   '1.0 L / Dönüm', 3)
on conflict (id) do nothing;

-- REST katmanına (PostgREST) yeni tablo ve fonksiyonları hemen tanıt
notify pgrst, 'reload schema';

-- Bitti. Şimdi supabase/test_rls.sql dosyasını çalıştırın.
