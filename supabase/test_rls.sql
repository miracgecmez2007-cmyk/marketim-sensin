-- =====================================================================
-- KB TOPRAK — RLS (satır güvenliği) testi
--
-- NASIL ÇALIŞTIRILIR: schema.sql'i çalıştırdıktan SONRA, SQL Editor'de
-- yeni bir sorguya bu dosyanın tamamını yapıştırıp Run'a basın.
--
-- VERİTABANINIZI DEĞİŞTİRMEZ: Tüm testler tek bir işlem (transaction)
-- içindeki bir kayıt noktasında (savepoint) çalışır ve sonunda bilerek
-- GERİ ALINIR (rollback). Sahte kullanıcılar, kurumlar, ölçümler ve teklif
-- talepleri kalmaz. Bir test başarısız olursa betik "BAŞARISIZ: ..."
-- hatasıyla durur ve yine hiçbir şey kaydedilmez.
--
-- BAŞARI: En altta tek satırlık sonuç tablosu görürsünüz:
--   "Tüm RLS testleri geçti. Test verileri geri alındı."
-- Ayrıca (görünüyorsa) her test için "OK ..." bildirimi yazılır.
--
-- Kullanıcılar: A (org1 sahibi), B (org1 üyesi → yönetici), C (org2 sahibi,
-- sonra org1'e katılır), D (hiçbir kuruma üye değil; deneme sınırı testi)
-- Kullanıcı taklidi: set role authenticated + request.jwt.claims (Supabase standardı)
-- =====================================================================

do $kbtest$
declare
  v_a      constant uuid := '11111111-1111-4111-8111-111111111111';
  v_b      constant uuid := '22222222-2222-4222-8222-222222222222';
  v_c      constant uuid := '33333333-3333-4333-8333-333333333333';
  v_d      constant uuid := '44444444-4444-4444-8444-444444444444';
  v_org1   uuid;
  v_org2   uuid;
  v_code1  text;
  v_code2  text;
  v_code_x text;
  v_role   text;
  v_ret    uuid;
  v_t_priv uuid;
  v_t_org  uuid;
  v_t_del  uuid;
  v_n      bigint;
  i        int;
begin
  -- Bu iç blok sonunda bilerek hata fırlatır → içindeki HER ŞEY geri alınır.
  begin

    -- -----------------------------------------------------------------
    -- Test yardımcıları (geçici; geri alma ile birlikte silinir)
    -- -----------------------------------------------------------------
    create function pg_temp.kb_login(p_uid uuid) returns void
    language plpgsql as $f$
    begin
      perform set_config('role', 'authenticated', true);
      perform set_config('request.jwt.claims',
                         json_build_object('sub', p_uid, 'role', 'authenticated')::text, true);
      perform set_config('request.jwt.claim.sub', p_uid::text, true);
      perform set_config('request.jwt.claim.role', 'authenticated', true);
    end $f$;

    create function pg_temp.kb_anon() returns void
    language plpgsql as $f$
    begin
      perform set_config('role', 'anon', true);
      perform set_config('request.jwt.claims', '{"role":"anon"}', true);
      perform set_config('request.jwt.claim.sub', '', true);
      perform set_config('request.jwt.claim.role', 'anon', true);
    end $f$;

    create function pg_temp.kb_admin() returns void
    language plpgsql as $f$
    begin
      perform set_config('role', 'none', true);   -- oturum sahibine (postgres) dön
      perform set_config('request.jwt.claims', '{}', true);
      perform set_config('request.jwt.claim.sub', '', true);
      perform set_config('request.jwt.claim.role', '', true);
    end $f$;

    -- Koşul doğru olmalı
    create function pg_temp.kb_check(p_ok boolean, p_label text) returns void
    language plpgsql as $f$
    begin
      if p_ok is distinct from true then
        raise exception 'BAŞARISIZ: %', p_label;
      end if;
      raise notice 'OK   %', p_label;
    end $f$;

    -- Komut güvenlik nedeniyle HATA vermeli (yetki/RLS/kısıt/RPC hatası).
    -- Yazım hatası gibi beklenmeyen hatalar "TEST BETİĞİ HATASI" olarak durdurur.
    create function pg_temp.kb_must_fail(p_sql text, p_label text) returns void
    language plpgsql as $f$
    begin
      begin
        execute p_sql;
      exception
        when insufficient_privilege or check_violation or raise_exception
             or not_null_violation or foreign_key_violation then
          raise notice 'OK   % (engellendi: %)', p_label, sqlerrm;
          return;
        when others then
          raise exception 'TEST BETİĞİ HATASI (%) [%]: %', p_label, sqlstate, sqlerrm;
      end;
      raise exception 'BAŞARISIZ: % — işlem engellenmeliydi ama başarılı oldu', p_label;
    end $f$;

    -- UPDATE/DELETE hiçbir satırı etkilememeli (RLS sessizce süzer) ya da yetki hatası vermeli
    create function pg_temp.kb_no_rows(p_sql text, p_label text) returns void
    language plpgsql as $f$
    declare v_cnt bigint;
    begin
      begin
        execute p_sql;
        get diagnostics v_cnt = row_count;
      exception
        when insufficient_privilege then
          raise notice 'OK   % (yetki yok: %)', p_label, sqlerrm;
          return;
      end;
      if v_cnt <> 0 then
        raise exception 'BAŞARISIZ: % — % satır değişti, 0 olmalıydı', p_label, v_cnt;
      end if;
      raise notice 'OK   % (0 satır etkilendi)', p_label;
    end $f$;

    -- count(*) sorgusu 0 dönmeli ya da yetki hatası vermeli
    create function pg_temp.kb_hidden(p_sql text, p_label text) returns void
    language plpgsql as $f$
    declare v_cnt bigint;
    begin
      begin
        execute p_sql into v_cnt;
      exception
        when insufficient_privilege then
          raise notice 'OK   % (yetki yok: %)', p_label, sqlerrm;
          return;
      end;
      if coalesce(v_cnt, 0) <> 0 then
        raise exception 'BAŞARISIZ: % — % satır görünüyor, 0 olmalıydı', p_label, v_cnt;
      end if;
      raise notice 'OK   % (0 satır görünüyor)', p_label;
    end $f$;

    grant execute on function pg_temp.kb_login(uuid)            to public;
    grant execute on function pg_temp.kb_anon()                 to public;
    grant execute on function pg_temp.kb_admin()                to public;
    grant execute on function pg_temp.kb_check(boolean, text)   to public;
    grant execute on function pg_temp.kb_must_fail(text, text)  to public;
    grant execute on function pg_temp.kb_no_rows(text, text)    to public;
    grant execute on function pg_temp.kb_hidden(text, text)     to public;

    -- -----------------------------------------------------------------
    -- Kurulum (yönetici olarak): 4 sahte kullanıcı
    -- -----------------------------------------------------------------
    insert into auth.users (id, instance_id, aud, role, email,
                            raw_app_meta_data, raw_user_meta_data, created_at, updated_at)
    values
      (v_a, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
       'kbtest-a@example.invalid', '{}'::jsonb, '{}'::jsonb, now(), now()),
      (v_b, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
       'kbtest-b@example.invalid', '{}'::jsonb, '{}'::jsonb, now(), now()),
      (v_c, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
       'kbtest-c@example.invalid', '{}'::jsonb, '{}'::jsonb, now(), now()),
      (v_d, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
       'kbtest-d@example.invalid', '{}'::jsonb, '{}'::jsonb, now(), now());

    perform pg_temp.kb_check(
      (select count(*) from public.profiles where id in (v_a, v_b, v_c, v_d)) = 4,
      'Yeni kullanıcılar için profil satırları otomatik açıldı');
    perform pg_temp.kb_check(
      (select count(*) from public.products
        where id in ('kb-bio-gel', 'kb-liquid-organic', 'kb-nitro-boost')) = 3,
      '3 başlangıç ürünü yüklü');

    -- -----------------------------------------------------------------
    -- A: kurum 1'i kurar
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_a);

    select o.id, o.invite_code into v_org1, v_code1
      from public.create_organization('KB Test Kooperatifi', 'kooperatif', '23') o;
    perform pg_temp.kb_check(v_org1 is not null and v_code1 ~ '^[A-HJKMNP-Z2-9]{10}$',
      'A kurum oluşturdu; 10 karakterli, karışmayan harflerle davet kodu üretildi');

    select mo.role, mo.invite_code into v_role, v_code_x
      from public.my_organizations() mo where mo.org_id = v_org1;
    perform pg_temp.kb_check(v_role = 'owner' and v_code_x = v_code1,
      'Sahip (A) davet kodunu my_organizations ile görüyor');

    perform pg_temp.kb_must_fail(
      'select public.create_organization(''X'', ''kooperatif'', null)',
      'Çok kısa kurum adı reddedilir');
    perform pg_temp.kb_must_fail(
      'select public.create_organization(''Deneme Kurumu'', ''sirket'', null)',
      'Geçersiz kurum türü reddedilir');
    perform pg_temp.kb_must_fail(
      'select public.create_organization(''Deneme Kurumu'', ''bayi'', ''99'')',
      'Geçersiz il plakası (99) reddedilir');
    perform pg_temp.kb_must_fail(
      'select invite_code from public.organizations',
      'Davet kodu tablodan doğrudan okunamaz (sahip için bile; yalnızca my_organizations)');
    perform pg_temp.kb_must_fail(
      'insert into public.organizations (name, type, invite_code) values (''Sahte'', ''bayi'', ''ABCDEFGHJK'')',
      'Kurum tablosuna doğrudan ekleme yapılamaz');
    perform pg_temp.kb_must_fail(
      format('delete from public.organizations where id = %L', v_org1),
      'Sahip bile kurumu doğrudan silemez');
    perform pg_temp.kb_must_fail(
      format('insert into public.profiles (id) values (%L)', v_a),
      'Profil tablosuna doğrudan ekleme yapılamaz');

    -- Paylaşım izni (share_with_org) olmadan kurumla paylaşılan ölçüm eklenemez
    perform pg_temp.kb_must_fail(
      format('insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da, visibility)
              values (''a-noshare'', %L, ''Buğday'', 400, 420, ''org'')', v_org1),
      'share_with_org=false iken kurumla paylaşılan ölçüm eklenemez');
    update public.profiles set share_with_org = true where id = v_a;

    -- A'nın ölçümleri: özel, kurumla paylaşılan, paylaşılan ama silinmiş
    insert into public.trials (client_id, crop, ctrl_kg_da, kb_kg_da)
    values ('a-priv', 'Buğday', 400, 440)
    returning id into v_t_priv;

    insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da, visibility)
    values ('a-org', v_org1, 'Buğday', 410, 455, 'org')
    returning id into v_t_org;

    insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da, visibility, deleted_at)
    values ('a-del', v_org1, 'Mısır', 1200, 1250, 'org', now())
    returning id into v_t_del;

    perform pg_temp.kb_check(
      (select count(*) from public.trials where id = v_t_priv) = 1,
      'A kendi özel ölçümünü görüyor');
    perform pg_temp.kb_check(
      (select count(*) from public.trials where id = v_t_del) = 1,
      'A kendi silinmiş (deleted_at dolu) ölçümünü görüyor (eşitleme için)');

    -- Aynı client_id ile tekrar gönderim üzerine yazar (idempotent upsert)
    insert into public.trials (client_id, crop, ctrl_kg_da, kb_kg_da)
    values ('a-priv', 'Buğday', 400, 445)
    on conflict (user_id, client_id) do update set kb_kg_da = excluded.kb_kg_da;
    perform pg_temp.kb_check(
      (select count(*) from public.trials where client_id = 'a-priv') = 1
      and (select kb_kg_da from public.trials where id = v_t_priv) = 445,
      'Aynı client_id tekrar gönderilince kopya oluşmuyor, kayıt güncelleniyor');

    perform pg_temp.kb_must_fail(
      'insert into public.trials (client_id, crop, ctrl_kg_da, kb_kg_da, visibility)
       values (''a-bad'', ''Buğday'', 1, 1, ''org'')',
      'visibility=org iken org_id boş olamaz');
    perform pg_temp.kb_must_fail(
      'insert into public.trials (client_id, crop, ctrl_kg_da, kb_kg_da)
       values (''a-neg'', ''Buğday'', -5, 1)',
      'Negatif verim reddedilir');

    -- -----------------------------------------------------------------
    -- B: yanlış kod (NULL), sonra doğru kodla kurum 1'e katılır
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_b);

    v_ret := public.join_organization('ZZZZZZZZZZ');
    perform pg_temp.kb_check(v_ret is null, 'Yanlış davet kodu NULL döndürür (hata değil)');
    perform pg_temp.kb_must_fail(
      'select public.join_organization(''abc'')',
      'Biçimi bozuk davet kodu hata verir');

    v_ret := public.join_organization(lower(v_code1));
    perform pg_temp.kb_check(v_ret = v_org1,
      'B doğru kodla (küçük harfle yazsa da) kuruma katıldı');
    v_ret := public.join_organization(v_code1);
    perform pg_temp.kb_check(v_ret = v_org1,
      'Tekrar katılma aynı kurum kimliğini döndürüyor');

    select mo.role, mo.invite_code into v_role, v_code_x
      from public.my_organizations() mo where mo.org_id = v_org1;
    perform pg_temp.kb_check(v_role = 'member' and v_code_x is null,
      'Üye (B) my_organizations''ta davet kodunu göremiyor (null)');
    perform pg_temp.kb_must_fail(
      'select invite_code from public.organizations',
      'Üye davet kodunu tablodan okuyamaz');
    perform pg_temp.kb_must_fail(
      'select count(*) from public.organizations where invite_code = ''ABCDEFGHJK''',
      'Davet kodu filtrede (where invite_code=...) kullanılamaz');
    perform pg_temp.kb_check(
      (select count(*) from public.organizations where id = v_org1) = 1,
      'Üye kendi kurumunun adını görebiliyor');
    perform pg_temp.kb_must_fail(
      format('select public.rotate_invite_code(%L)', v_org1),
      'Üye davet kodunu yenileyemez');

    -- Ölçüm görünürlüğü
    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where id = %L', v_t_priv),
      'B, A''nın özel ölçümünü göremiyor');
    perform pg_temp.kb_check(
      (select count(*) from public.trials where id = v_t_org) = 1,
      'B, A''nın kurumla paylaşılan ölçümünü görüyor');
    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where id = %L', v_t_del),
      'Yumuşak silinmiş kurum ölçümü diğer üyelere görünmüyor');

    -- Başkasının ölçümüne yazma
    perform pg_temp.kb_no_rows(
      format('update public.trials set crop = ''HACK'' where id = %L', v_t_org),
      'B, A''nın paylaşılan ölçümünü güncelleyemez');
    perform pg_temp.kb_no_rows(
      format('update public.trials set crop = ''HACK'' where id = %L', v_t_priv),
      'B, A''nın özel ölçümünü güncelleyemez');
    perform pg_temp.kb_no_rows(
      format('delete from public.trials where id = %L', v_t_org),
      'B, A''nın paylaşılan ölçümünü silemez');
    perform pg_temp.kb_must_fail(
      format('insert into public.trials (user_id, client_id, crop, ctrl_kg_da, kb_kg_da)
              values (%L, ''b-sahte'', ''Buğday'', 1, 1)', v_a),
      'B, A adına ölçüm ekleyemez');

    -- Profil
    perform pg_temp.kb_hidden(
      format('select count(*) from public.profiles where id = %L', v_a),
      'B, A''nın profilini göremiyor');
    update public.profiles set full_name = 'Test B', share_with_org = true where id = v_b;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'B kendi profilini güncelleyebiliyor (paylaşım izni açıldı)');
    perform pg_temp.kb_no_rows(
      format('update public.profiles set full_name = ''HACK'' where id = %L', v_a),
      'B, A''nın profilini güncelleyemez');

    -- B kendi ölçümünü kurumla paylaşır (olumlu test)
    insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da, visibility)
    values ('b-org', v_org1, 'Arpa', 300, 320, 'org');
    perform pg_temp.kb_check(true, 'B kendi ölçümünü kurumla paylaşabildi');

    -- Üyelik ve kurum yetkileri
    perform pg_temp.kb_no_rows(
      format('update public.memberships set role = ''owner'' where org_id = %L and user_id = %L', v_org1, v_b),
      'Üye kendi rolünü değiştiremez');
    perform pg_temp.kb_no_rows(
      format('update public.memberships set role = ''member'' where org_id = %L and user_id = %L', v_org1, v_a),
      'Üye başkasının rolünü değiştiremez');
    perform pg_temp.kb_must_fail(
      format('insert into public.memberships (org_id, user_id, role) values (%L, %L, ''owner'')', v_org1, v_c),
      'Üyelik tablosuna doğrudan ekleme yapılamaz');
    perform pg_temp.kb_must_fail(
      format('delete from public.memberships where org_id = %L', v_org1),
      'Üyelik tablosundan doğrudan silme yapılamaz');
    perform pg_temp.kb_no_rows(
      format('update public.organizations set name = ''Ele Geçirildi'' where id = %L', v_org1),
      'Üye kurum bilgisini değiştiremez');
    perform pg_temp.kb_check(
      (select count(*) from public.memberships where org_id = v_org1) = 1,
      'Üye, kurumun diğer üyelik satırlarını göremiyor (yalnızca kendi satırı)');

    -- -----------------------------------------------------------------
    -- C: kurum 2'yi kurar; kurum 1'e erişemez
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_c);

    select o.id into v_org2
      from public.create_organization('KB Test Bayi', 'bayi', null) o;
    perform pg_temp.kb_check(v_org2 is not null and v_org2 <> v_org1, 'C ayrı bir kurum (org2) kurdu');

    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where org_id = %L or user_id in (%L, %L)', v_org1, v_a, v_b),
      'C, kurum 1''in hiçbir ölçümünü göremiyor');
    perform pg_temp.kb_hidden(
      format('select count(*) from public.organizations where id = %L', v_org1),
      'C, kurum 1''i göremiyor');
    perform pg_temp.kb_must_fail(
      format('insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da, visibility)
              values (''c-x'', %L, ''Buğday'', 400, 420, ''org'')', v_org1),
      'C, üyesi olmadığı kurum 1 adına ölçüm ekleyemez (visibility=org)');
    perform pg_temp.kb_must_fail(
      format('insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da)
              values (''c-y'', %L, ''Buğday'', 400, 420)', v_org1),
      'C, üyesi olmadığı kurumun kimliğini özel ölçüme de yazamaz');

    -- -----------------------------------------------------------------
    -- A: kendi ölçümünü başka kuruma / başka kullanıcıya taşıyamaz
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_a);
    perform pg_temp.kb_must_fail(
      format('update public.trials set org_id = %L where id = %L', v_org2, v_t_priv),
      'A, kendi ölçümünü üyesi olmadığı kuruma (UPDATE ile) taşıyamaz');
    perform pg_temp.kb_must_fail(
      format('update public.trials set user_id = %L where id = %L', v_b, v_t_priv),
      'A, ölçümün sahibini (user_id) değiştiremez');

    -- Davet kodu yenileme (sahip)
    v_code2 := public.rotate_invite_code(v_org1);
    perform pg_temp.kb_check(v_code2 ~ '^[A-HJKMNP-Z2-9]{10}$' and v_code2 <> v_code1,
      'Sahip davet kodunu yeniledi (yeni 10 karakterli kod)');
    select mo.invite_code into v_code_x from public.my_organizations() mo where mo.org_id = v_org1;
    perform pg_temp.kb_check(v_code_x = v_code2, 'my_organizations yeni kodu gösteriyor');

    perform pg_temp.kb_login(v_c);
    v_ret := public.join_organization(v_code1);
    perform pg_temp.kb_check(v_ret is null, 'Eski (yenilenmiş) davet kodu artık NULL döndürüyor');
    v_ret := public.join_organization(v_code2);
    perform pg_temp.kb_check(v_ret = v_org1, 'Yeni davet koduyla katılım çalışıyor (C kurum 1''e üye oldu)');

    -- -----------------------------------------------------------------
    -- Roller: A, B'yi yönetici yapar; yönetici yalnızca sıradan üyeleri yönetir
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_a);
    update public.memberships set role = 'admin' where org_id = v_org1 and user_id = v_b;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'Sahip, üyeyi yönetici (admin) yapabildi');

    perform pg_temp.kb_login(v_b);
    perform pg_temp.kb_must_fail(
      format('update public.memberships set role = ''member'' where org_id = %L and user_id = %L', v_org1, v_a),
      'Yönetici, sahibin rolünü düşüremez');
    perform pg_temp.kb_no_rows(
      format('update public.memberships set role = ''owner'' where org_id = %L and user_id = %L', v_org1, v_b),
      'Yönetici kendi rolünü yükseltemez');
    perform pg_temp.kb_must_fail(
      format('update public.memberships set role = ''owner'' where org_id = %L and user_id = %L', v_org1, v_c),
      'Yönetici başkasını sahip (owner) yapamaz');
    perform pg_temp.kb_must_fail(
      format('update public.memberships set role = ''admin'' where org_id = %L and user_id = %L', v_org1, v_c),
      'Yönetici başkasını yönetici yapamaz (yalnızca sahip)');
    update public.memberships set role = 'agronomist' where org_id = v_org1 and user_id = v_c;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'Yönetici sıradan üyeyi ziraat mühendisi (agronomist) yapabildi');
    select mo.invite_code into v_code_x from public.my_organizations() mo where mo.org_id = v_org1;
    perform pg_temp.kb_check(v_code_x = v_code2, 'Yönetici davet kodunu my_organizations ile görüyor');
    perform pg_temp.kb_check(
      (select count(*) from public.memberships where org_id = v_org1) = 3,
      'Yönetici kurumun tüm üyelik satırlarını görüyor');
    update public.memberships set status = 'removed' where org_id = v_org1 and user_id = v_c;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'Yönetici sıradan üyeyi çıkarabildi');
    perform pg_temp.kb_must_fail(
      format('update public.memberships set status = ''active'' where org_id = %L and user_id = %L', v_org1, v_c),
      'Yönetici çıkarılmış üyeyi geri alamaz (yalnızca sahip)');

    perform pg_temp.kb_login(v_a);
    update public.memberships set status = 'active' where org_id = v_org1 and user_id = v_c;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'Sahip çıkarılmış üyeyi geri alabildi');

    -- -----------------------------------------------------------------
    -- Ayrılma
    -- -----------------------------------------------------------------
    perform pg_temp.kb_check(
      (select count(*) from public.trials where client_id = 'b-org' and user_id = v_b) = 1,
      'A, B''nin kurumla paylaştığı ölçümü görüyor');
    perform pg_temp.kb_must_fail(
      format('select public.leave_organization(%L)', v_org1),
      'Son sahip kurumdan ayrılamaz');

    perform pg_temp.kb_login(v_b);
    perform public.leave_organization(v_org1);
    perform pg_temp.kb_check(
      (select count(*) from public.my_organizations() mo where mo.org_id = v_org1) = 0,
      'B kurumdan ayrıldı');
    perform pg_temp.kb_check(
      (select visibility = 'private' and org_id is null
         from public.trials where client_id = 'b-org' and user_id = v_b),
      'Ayrılan üyenin paylaştığı ölçüm otomatik olarak özel hale geldi');
    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where id = %L', v_t_org),
      'Ayrılan üye artık kurum ölçümlerini göremiyor');

    perform pg_temp.kb_login(v_a);
    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where user_id = %L', v_b),
      'Ayrılan üyenin ölçümleri artık kurumda görünmüyor');

    -- Kendi isteğiyle ayrılan tekrar katılabilir
    perform pg_temp.kb_login(v_b);
    v_ret := public.join_organization(v_code2);
    perform pg_temp.kb_check(v_ret = v_org1, 'Kendi isteğiyle ayrılan üye tekrar katılabildi');
    update public.trials set visibility = 'org', org_id = v_org1 where client_id = 'b-org' and user_id = v_b;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'B ölçümünü yeniden kurumla paylaştı');

    -- -----------------------------------------------------------------
    -- Çıkarılan üye
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_a);
    perform pg_temp.kb_check(
      (select count(*) from public.trials where client_id = 'b-org' and user_id = v_b) = 1,
      'A, B''nin yeniden paylaştığı ölçümü görüyor');
    update public.memberships set status = 'removed' where org_id = v_org1 and user_id = v_b;
    get diagnostics v_n = row_count;
    perform pg_temp.kb_check(v_n = 1, 'Sahip üyeyi kurumdan çıkarabildi');
    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where user_id = %L', v_b),
      'Çıkarılan üyenin paylaştığı ölçümler kurumdan gizlendi');

    perform pg_temp.kb_login(v_b);
    v_ret := public.join_organization(v_code2);
    perform pg_temp.kb_check(v_ret is null, 'Çıkarılan üye aynı kodla geri dönemez (NULL)');
    perform pg_temp.kb_hidden(
      format('select count(*) from public.organizations where id = %L', v_org1),
      'Çıkarılan üye kurumu göremiyor');
    perform pg_temp.kb_hidden(
      format('select count(*) from public.trials where id = %L', v_t_org),
      'Çıkarılan üye kurum ölçümlerini göremiyor');
    perform pg_temp.kb_must_fail(
      format('insert into public.trials (client_id, org_id, crop, ctrl_kg_da, kb_kg_da, visibility)
              values (''b-yeni'', %L, ''Arpa'', 300, 310, ''org'')', v_org1),
      'Çıkarılan üye kurum adına ölçüm ekleyemez');

    -- -----------------------------------------------------------------
    -- Davet kodu deneme sınırı (D): 10 yanlış denemeden sonra doğru kod bile NULL
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_d);
    for i in 1..10 loop
      v_ret := public.join_organization('ZZZZZZZZZZ');
      if v_ret is not null then
        raise exception 'BAŞARISIZ: yanlış kod bir kurum döndürdü (deneme %)', i;
      end if;
    end loop;
    perform pg_temp.kb_check(true, '10 yanlış deneme NULL döndürdü');
    v_ret := public.join_organization(v_code2);
    perform pg_temp.kb_check(v_ret is null, 'Bir saatteki 11. deneme geçerli kodla bile NULL döndürüyor');
    perform pg_temp.kb_check(
      (select count(*) from public.my_organizations()) = 0,
      'Deneme sınırına takılan kullanıcı kuruma katılmadı');
    perform pg_temp.kb_hidden('select count(*) from public.invite_attempts',
      'Kullanıcı deneme kayıtlarını göremiyor');

    -- -----------------------------------------------------------------
    -- Ürünler: oturumlu kullanıcı yazamaz
    -- -----------------------------------------------------------------
    perform pg_temp.kb_login(v_a);
    perform pg_temp.kb_must_fail(
      'insert into public.products (id, name, category) values (''x'', ''X'', ''X'')',
      'Oturumlu kullanıcı ürün ekleyemez');
    perform pg_temp.kb_must_fail(
      'update public.products set name = ''HACK''',
      'Oturumlu kullanıcı ürün güncelleyemez');
    perform pg_temp.kb_must_fail(
      'delete from public.products',
      'Oturumlu kullanıcı ürün silemez');

    -- -----------------------------------------------------------------
    -- Onay kayıtları (consents)
    -- -----------------------------------------------------------------
    insert into public.consents (kind, version, granted) values ('kvkk_notice', '2026-11-taslak', true);
    perform pg_temp.kb_check(
      (select count(*) from public.consents where user_id = v_a) = 1,
      'A kendi onay kaydını ekleyip okuyabiliyor');
    perform pg_temp.kb_must_fail(
      format('insert into public.consents (user_id, kind, version, granted) values (%L, ''marketing'', ''2026-11-taslak'', true)', v_b),
      'Başkası adına onay kaydı eklenemez');
    perform pg_temp.kb_must_fail(
      'update public.consents set granted = false',
      'Onay kaydı değiştirilemez');
    perform pg_temp.kb_must_fail(
      'delete from public.consents',
      'Onay kaydı silinemez');

    -- -----------------------------------------------------------------
    -- Teklif talepleri (oturumlu)
    -- -----------------------------------------------------------------
    insert into public.quote_requests (name, phone, city, product_id, message, org_id)
    values ('Test A', '05551112233', 'Elazığ', 'kb-liquid-organic', 'Deneme', v_org1);
    perform pg_temp.kb_check(
      (select count(*) from public.quote_requests where user_id = v_a) = 1,
      'Üye kendi teklif talebini görüyor');
    perform pg_temp.kb_must_fail(
      format('insert into public.quote_requests (name, phone, user_id) values (''Test A'', ''05551112234'', %L)', v_b),
      'Oturumlu kullanıcı teklif talebine başkasının user_id''sini yazamaz');

    perform pg_temp.kb_login(v_d);
    perform pg_temp.kb_hidden(
      'select count(*) from public.quote_requests',
      'Başka kullanıcı teklif taleplerini göremiyor');
    perform pg_temp.kb_must_fail(
      format('insert into public.quote_requests (name, phone, org_id) values (''Test D'', ''05551112235'', %L)', v_org1),
      'Üyesi olmadığı kurum adına teklif talebi gönderilemez');

    -- -----------------------------------------------------------------
    -- Ziyaretçi (anon, oturumsuz)
    -- -----------------------------------------------------------------
    perform pg_temp.kb_anon();
    perform pg_temp.kb_check(
      (select count(*) from public.products
        where id in ('kb-bio-gel', 'kb-liquid-organic', 'kb-nitro-boost')) = 3,
      'Ziyaretçi aktif ürünleri görüyor');
    perform pg_temp.kb_hidden('select count(*) from public.trials',          'Ziyaretçi ölçümleri göremiyor');
    perform pg_temp.kb_hidden('select count(*) from public.profiles',        'Ziyaretçi profilleri göremiyor');
    perform pg_temp.kb_hidden('select count(*) from public.organizations',   'Ziyaretçi kurumları göremiyor');
    perform pg_temp.kb_hidden('select count(*) from public.memberships',     'Ziyaretçi üyelikleri göremiyor');
    perform pg_temp.kb_hidden('select count(*) from public.consents',        'Ziyaretçi onay kayıtlarını göremiyor');
    perform pg_temp.kb_hidden('select count(*) from public.invite_attempts', 'Ziyaretçi deneme kayıtlarını göremiyor');

    -- Önce geçersiz girdiler (hepsi geri alınır, sayıma girmez)
    perform pg_temp.kb_must_fail(
      'insert into public.quote_requests (name, phone) values (''A'', ''05551234567'')',
      'Çok kısa adla teklif talebi reddedilir');
    perform pg_temp.kb_must_fail(
      'insert into public.quote_requests (name, phone) values (''Test Kişi'', ''123'')',
      'Çok kısa telefonla teklif talebi reddedilir');
    perform pg_temp.kb_must_fail(
      format('insert into public.quote_requests (name, phone, message) values (''Test Kişi'', ''05551234567'', %L)',
             repeat('x', 1001)),
      '1000 karakterden uzun mesaj reddedilir');
    perform pg_temp.kb_must_fail(
      format('insert into public.quote_requests (name, phone, org_id) values (''Test Kişi'', ''05551234567'', %L)', v_org1),
      'Ziyaretçi kurum alanını dolduramaz');
    perform pg_temp.kb_must_fail(
      'insert into public.quote_requests (name, phone, status) values (''Test Kişi'', ''05551234567'', ''kapandi'')',
      'Ziyaretçi talep durumunu belirleyemez');
    perform pg_temp.kb_must_fail(
      format('select public.join_organization(%L)', v_code2),
      'Ziyaretçi join_organization çağıramaz');
    perform pg_temp.kb_must_fail(
      format('select public.rotate_invite_code(%L)', v_org1),
      'Ziyaretçi rotate_invite_code çağıramaz');
    perform pg_temp.kb_must_fail(
      'select * from public.my_organizations()',
      'Ziyaretçi my_organizations çağıramaz');
    perform pg_temp.kb_must_fail(
      'select public.create_organization(''Ziyaretçi Kurumu'', ''bayi'', null)',
      'Ziyaretçi kurum oluşturamaz');
    perform pg_temp.kb_must_fail(
      'insert into public.products (id, name, category) values (''y'', ''Y'', ''Y'')',
      'Ziyaretçi ürün ekleyemez');

    -- Geçerli talep
    insert into public.quote_requests (name, phone, city, product_id, message)
    values ('Test Çiftçi', '0555 123 45 67', 'Elazığ', 'kb-bio-gel', 'Fiyat almak istiyorum.');
    perform pg_temp.kb_check(true, 'Ziyaretçi teklif talebi gönderebildi');
    perform pg_temp.kb_hidden('select count(*) from public.quote_requests',
      'Ziyaretçi teklif taleplerini (kendi gönderdiği dahil) okuyamaz');

    -- Aynı telefon sınırı: 10 dakikada 3 talep olur, 4. reddedilir (boşluk/tire fark etmez)
    insert into public.quote_requests (name, phone) values ('Test Çiftçi', '0555-123-45-67');
    insert into public.quote_requests (name, phone) values ('Test Çiftçi', '05551234567');
    perform pg_temp.kb_check(true, 'Aynı telefondan 3 talep kabul edildi');
    perform pg_temp.kb_must_fail(
      'insert into public.quote_requests (name, phone) values (''Test Çiftçi'', ''0 555 123 45 67'')',
      'Aynı telefondan 10 dakikada 4. talep reddedilir');

    -- Genel sel sınırı: 1 dakikada 20 talep olur, 21. reddedilir
    perform pg_temp.kb_admin();
    select count(*) into v_n from public.quote_requests
     where created_at > now() - interval '1 minute';
    perform pg_temp.kb_anon();
    for i in 1..greatest(0, 20 - v_n)::int loop
      insert into public.quote_requests (name, phone)
      values ('Sel Testi', format('0532%s', lpad(i::text, 7, '0')));
    end loop;
    perform pg_temp.kb_check(true, 'Bir dakikada 20 talebe kadar kabul edildi');
    perform pg_temp.kb_must_fail(
      'insert into public.quote_requests (name, phone) values (''Sel Testi'', ''05329999999'')',
      'Bir dakikadaki 21. teklif talebi reddedilir');

    -- Pasif ürün gizlenir
    perform pg_temp.kb_admin();
    update public.products set active = false where id = 'kb-nitro-boost';
    perform pg_temp.kb_anon();
    perform pg_temp.kb_hidden(
      'select count(*) from public.products where id = ''kb-nitro-boost''',
      'Pasif (active=false) ürün ziyaretçiye görünmez');

    -- -----------------------------------------------------------------
    -- Son kontrol (yönetici olarak): A'nın verileri bozulmadı
    -- -----------------------------------------------------------------
    perform pg_temp.kb_admin();
    perform pg_temp.kb_check(
      (select crop from public.trials where id = v_t_org) = 'Buğday'
      and (select crop from public.trials where id = v_t_priv) = 'Buğday'
      and (select user_id from public.trials where id = v_t_priv) = v_a
      and (select org_id from public.trials where id = v_t_priv) is null,
      'A''nın ölçümleri başkaları tarafından değiştirilmedi');
    perform pg_temp.kb_check(
      (select role from public.memberships where org_id = v_org1 and user_id = v_a) = 'owner',
      'A hâlâ kurum 1''in sahibi');
    perform pg_temp.kb_check(
      (select name from public.organizations where id = v_org1) = 'KB Test Kooperatifi',
      'Kurum adı değişmedi');
    perform pg_temp.kb_check(
      (select count(*) from public.profiles where id = v_a and full_name is null) = 1,
      'A''nın profil adı değişmedi');
    perform pg_temp.kb_check(
      (select count(*) from public.invite_attempts where user_id = v_d) = 11,
      'D''nin 11 denemesi kayda geçti (NULL dönüşte geri alınmadı)');

    -- Her şeyi geri al
    raise exception 'KBTEST_GERI_AL';

  exception when others then
    if sqlerrm = 'KBTEST_GERI_AL' then
      raise notice 'Tüm testler geçti; test verileri geri alındı (veritabanınız değişmedi).';
    else
      raise;  -- gerçek hata: aynı mesajla durdur
    end if;
  end;
end;
$kbtest$;

-- Buraya ulaşıldıysa tüm testler geçmiştir (aksi halde yukarıda kırmızı hata görünür).
select 'Tüm RLS testleri geçti. Test verileri geri alındı.' as sonuc;
