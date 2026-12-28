-- ============================================================================
-- Dadju Retur - Registry AWB global (Supabase)            Skrip v1 (28 Des 2026)
-- Jalankan SEKALI di Supabase > SQL Editor > New query > tempel seluruh isi ini > Run.
-- Aman diulang (tidak menghapus data yang sudah ada).
--
-- Isi server HANYA: nomor resi, status, waktu server, ID komputer. Tanpa data pelanggan.
-- Keamanan: tabel ada di skema privat `dadju` (tidak terbuka lewat API). Aplikasi hanya memanggil fungsi
-- `dadju_*` dengan TOKEN per komputer (hash token disimpan, bukan token). Kunci rahasia (service_role)
-- TIDAK dipakai aplikasi dan TIDAK boleh ditempel di aplikasi / chat / repo.
-- ============================================================================

create extension if not exists pgcrypto with schema extensions;
create schema if not exists dadju;
revoke all on schema dadju from public;

-- ---------------------------------------------------------------- tabel
create table if not exists dadju.machines (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  token_hash  text not null unique,
  created_at  timestamptz not null default now(),
  last_seen   timestamptz,
  revoked     boolean not null default false
);

create table if not exists dadju.codes (
  code_hash   text primary key,
  created_at  timestamptz not null default now(),
  expires_at  timestamptz not null,
  used_at     timestamptz,
  used_by     uuid
);

-- v0.23.1: kode bersama (tanpa batas waktu, banyak komputer). Penambahan bersifat aditif agar aman dijalankan ulang.
alter table dadju.codes alter column expires_at drop not null;
alter table dadju.codes add column if not exists shared   boolean not null default false;
alter table dadju.codes add column if not exists max_uses int;
alter table dadju.codes add column if not exists uses     int not null default 0;
alter table dadju.codes add column if not exists revoked  boolean not null default false;

create table if not exists dadju.awb (
  awb          text primary key,
  status       text not null check (status in ('DONE', 'CLAIM')),
  source       text check (source in ('bot', 'jms')),
  machine_id   uuid references dadju.machines (id),
  claim_until  timestamptz,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);
create index if not exists awb_updated_idx on dadju.awb (updated_at);

create table if not exists dadju.conflicts (
  id         bigserial primary key,
  awb        text not null,
  machine_a  uuid,
  machine_b  uuid,
  at         timestamptz not null default now(),
  note       text
);

create table if not exists dadju.settings (key text primary key, value text not null);
insert into dadju.settings (key, value) values
  ('auto_delete_enabled', 'true'),
  ('auto_delete_days', '30'),
  ('storage_limit_mb', '500'),
  ('last_auto_run', '')
on conflict (key) do nothing;

create table if not exists dadju.delete_log (
  id          bigserial primary key,
  at          timestamptz not null default now(),
  machine_id  uuid,
  kind        text not null,
  days        int,
  n           int
);

alter table dadju.machines   enable row level security;
alter table dadju.codes      enable row level security;
alter table dadju.awb        enable row level security;
alter table dadju.conflicts  enable row level security;
alter table dadju.settings   enable row level security;
alter table dadju.delete_log enable row level security;

-- ---------------------------------------------------------------- fungsi dalam (tidak dapat dipanggil dari aplikasi)
create or replace function dadju._auth(p_token text) returns uuid
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare v uuid;
begin
  if p_token is null or length(p_token) < 20 then
    raise exception 'AUTH' using errcode = '28000';
  end if;
  select id into v from dadju.machines
   where token_hash = encode(extensions.digest(p_token, 'sha256'), 'hex') and not revoked;
  if v is null then
    raise exception 'AUTH' using errcode = '28000';
  end if;
  update dadju.machines set last_seen = now()
   where id = v and (last_seen is null or last_seen < now() - interval '1 minute');
  return v;
end $$;

create or replace function dadju._bersih(p_kind text, p_machine uuid, p_days int) returns int
language plpgsql security definer set search_path = dadju, pg_temp as $$
declare n int;
begin
  delete from dadju.awb where status = 'DONE' and updated_at < now() - make_interval(days => p_days);
  get diagnostics n = row_count;
  delete from dadju.awb where status = 'CLAIM' and claim_until < now() - interval '1 day';
  insert into dadju.delete_log (machine_id, kind, days, n) values (p_machine, p_kind, p_days, n);
  return n;
end $$;

-- Dijalankan penjadwal server (pg_cron) bila tersedia; tidak dapat dipanggil dari aplikasi.
create or replace function dadju.bersih_otomatis() returns int
language plpgsql security definer set search_path = dadju, pg_temp as $$
declare en text; dy int; n int := -1;
begin
  select value into en from dadju.settings where key = 'auto_delete_enabled';
  select value::int into dy from dadju.settings where key = 'auto_delete_days';
  if en = 'true' and dy >= 3 then
    n := dadju._bersih('auto', null, dy);
    update dadju.settings set value = to_char(now(), 'YYYY-MM-DD"T"HH24:MI:SSOF') where key = 'last_auto_run';
  end if;
  return n;
end $$;

-- ---------------------------------------------------------------- admin (jalankan di SQL Editor, BUKAN dari aplikasi)
-- Kode pendaftaran sekali pakai untuk satu komputer baru. Contoh:  select dadju.buat_kode();
create or replace function dadju.buat_kode(p_jam int default 24) returns text
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare c text;
begin
  c := upper(encode(extensions.gen_random_bytes(6), 'hex'));
  insert into dadju.codes (code_hash, expires_at)
  values (encode(extensions.digest(c, 'sha256'), 'hex'), now() + make_interval(hours => p_jam));
  return c;
end $$;

-- Kode bersama: satu kode untuk banyak komputer, tanpa batas waktu.  select dadju.buat_kode_bersama();
-- p_maks = batas jumlah komputer (null = tanpa batas). Tutup kapan saja:  select dadju.tutup_kode_bersama('KODE');
create or replace function dadju.buat_kode_bersama(p_maks int default null) returns text
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare c text;
begin
  c := upper(encode(extensions.gen_random_bytes(9), 'hex'));
  insert into dadju.codes (code_hash, expires_at, shared, max_uses)
  values (encode(extensions.digest(c, 'sha256'), 'hex'), null, true, p_maks);
  return c;
end $$;

create or replace function dadju.tutup_kode_bersama(p_code text) returns void
language sql security definer set search_path = dadju, extensions, pg_temp as
$$ update dadju.codes set revoked = true
   where code_hash = encode(extensions.digest(upper(btrim(p_code)), 'sha256'), 'hex') $$;

-- Cabut satu komputer (misal hilang/diganti):  select dadju.cabut_komputer('<id>');
create or replace function dadju.cabut_komputer(p_id uuid) returns void
language sql security definer set search_path = dadju, pg_temp as
$$ update dadju.machines set revoked = true where id = p_id $$;

-- ---------------------------------------------------------------- API untuk aplikasi (skema public, prefiks dadju_)
create or replace function public.dadju_daftar(p_code text, p_name text) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare h text; rec dadju.codes; tok text; mid uuid;
begin
  if p_code is null or p_name is null or btrim(p_name) = '' then
    raise exception 'KODE' using errcode = '22023';
  end if;
  h := encode(extensions.digest(upper(btrim(p_code)), 'sha256'), 'hex');
  select * into rec from dadju.codes where code_hash = h for update;
  if not found or rec.revoked
     or (rec.expires_at is not null and rec.expires_at <= now())
     or (not rec.shared and rec.used_at is not null)
     or (rec.shared and rec.max_uses is not null and rec.uses >= rec.max_uses) then
    raise exception 'KODE' using errcode = '22023';
  end if;
  tok := encode(extensions.gen_random_bytes(24), 'hex');
  insert into dadju.machines (name, token_hash)
  values (left(btrim(p_name), 60), encode(extensions.digest(tok, 'sha256'), 'hex'))
  returning id into mid;
  if rec.shared then
    update dadju.codes set uses = uses + 1, used_at = now() where code_hash = h;
  else
    update dadju.codes set used_at = now(), used_by = mid where code_hash = h;
  end if;
  return jsonb_build_object('machine_id', mid, 'token', tok);
end $$;

-- Cek sekumpulan resi. Hasil per resi: DONE (sudah terdaftar), CLAIMED (sedang dikerjakan komputer lain), FREE (boleh).
-- p_claim = true: resi FREE langsung diklaim untuk komputer ini selama p_claim_min menit (mencegah dua komputer mengerjakan resi sama).
create or replace function public.dadju_cek_batch(p_token text, p_awbs text[], p_claim boolean default true, p_claim_min int default 5)
returns jsonb language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); a text; rec dadju.awb; out jsonb := '[]'::jsonb; st text; n int;
begin
  if coalesce(array_length(p_awbs, 1), 0) > 500 then
    raise exception 'BATCH_BESAR' using errcode = '22023';
  end if;
  p_claim_min := least(greatest(coalesce(p_claim_min, 5), 1), 30);
  foreach a in array coalesce(p_awbs, array[]::text[]) loop
    a := upper(btrim(a));
    continue when a is null or a = '';
    select * into rec from dadju.awb where awb = a for update;
    if not found then
      st := 'FREE';
      if p_claim then
        insert into dadju.awb (awb, status, machine_id, claim_until)
        values (a, 'CLAIM', m, now() + make_interval(mins => p_claim_min))
        on conflict (awb) do nothing;
        get diagnostics n = row_count;
        if n = 0 then
          select * into rec from dadju.awb where awb = a;
          st := case when rec.status = 'DONE' then 'DONE'
                     when rec.machine_id = m or rec.claim_until < now() then 'FREE' else 'CLAIMED' end;
        end if;
      end if;
    elsif rec.status = 'DONE' then
      st := 'DONE';
    elsif rec.machine_id = m then
      st := 'FREE';
      if p_claim then
        update dadju.awb set claim_until = now() + make_interval(mins => p_claim_min), updated_at = now() where awb = a;
      end if;
    elsif rec.claim_until < now() then
      st := 'FREE';                                  -- klaim komputer lain sudah kedaluwarsa
      if p_claim then
        update dadju.awb set machine_id = m, claim_until = now() + make_interval(mins => p_claim_min), updated_at = now() where awb = a;
      end if;
    else
      st := 'CLAIMED';
    end if;
    out := out || jsonb_build_array(jsonb_build_object('awb', a, 'state', st));
  end loop;
  return out;
end $$;

-- Kirim resi yang sudah terdaftar. p_items: [{"awb":"JY...","source":"bot"|"jms"}]. Aman dikirim ulang (idempotent).
create or replace function public.dadju_kirim_batch(p_token text, p_items jsonb) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); it jsonb; a text; s text; rec dadju.awb; acc int := 0; conf int := 0;
begin
  if jsonb_typeof(p_items) <> 'array' or jsonb_array_length(p_items) > 500 then
    raise exception 'BATCH_BESAR' using errcode = '22023';
  end if;
  for it in select * from jsonb_array_elements(p_items) loop
    a := upper(btrim(it ->> 'awb'));
    s := case when (it ->> 'source') = 'jms' then 'jms' else 'bot' end;
    continue when a is null or a = '';
    select * into rec from dadju.awb where awb = a for update;
    if not found then
      insert into dadju.awb (awb, status, source, machine_id) values (a, 'DONE', s, m);
    elsif rec.status = 'CLAIM' then
      update dadju.awb set status = 'DONE', source = s, machine_id = m, claim_until = null, updated_at = now() where awb = a;
    elsif rec.source = 'bot' and s = 'bot' and rec.machine_id is distinct from m then
      insert into dadju.conflicts (awb, machine_a, machine_b, note)
      values (a, rec.machine_id, m, 'Dua komputer sama-sama berhasil mendaftarkan resi ini; periksa kemungkinan ganda di JMS');
      conf := conf + 1;
    end if;
    acc := acc + 1;
  end loop;
  return jsonb_build_object('accepted', acc, 'conflicts', conf);
end $$;

-- Lepas klaim milik komputer ini (resi tidak jadi dikerjakan).
create or replace function public.dadju_lepas(p_token text, p_awbs text[]) returns int
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); n int;
begin
  delete from dadju.awb
   where status = 'CLAIM' and machine_id = m and awb = any (select upper(btrim(x)) from unnest(coalesce(p_awbs, array[]::text[])) x);
  get diagnostics n = row_count;
  return n;
end $$;

create or replace function public.dadju_status(p_token text) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); r jsonb;
begin
  select jsonb_build_object(
    'machine_id', m,
    'done_count', (select count(*) from dadju.awb where status = 'DONE'),
    'claim_count', (select count(*) from dadju.awb where status = 'CLAIM' and claim_until > now()),
    'conflict_count', (select count(*) from dadju.conflicts),
    'oldest', (select min(updated_at) from dadju.awb where status = 'DONE'),
    'db_mb', round(pg_database_size(current_database()) / 1048576.0, 1),
    'limit_mb', (select value::int from dadju.settings where key = 'storage_limit_mb'),
    'auto_enabled', (select value = 'true' from dadju.settings where key = 'auto_delete_enabled'),
    'auto_days', (select value::int from dadju.settings where key = 'auto_delete_days'),
    'last_auto_run', (select nullif(value, '') from dadju.settings where key = 'last_auto_run'),
    'machines', (select count(*) from dadju.machines where not revoked),
    'server_time', now()
  ) into r;
  return r;
end $$;

-- Hapus manual resi DONE yang lebih tua dari p_days hari (minimal 3 hari). Klaim aktif, konflik, komputer tidak ikut dihapus.
create or replace function public.dadju_hapus(p_token text, p_days int) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); n int;
begin
  if p_days is null or p_days < 3 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  n := dadju._bersih('manual', m, p_days);
  return jsonb_build_object('deleted', n);
end $$;

-- Hitung berapa yang AKAN dihapus (untuk dialog konfirmasi), tanpa menghapus.
create or replace function public.dadju_hitung_hapus(p_token text, p_days int) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); n int;
begin
  if p_days is null or p_days < 3 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  select count(*) into n from dadju.awb where status = 'DONE' and updated_at < now() - make_interval(days => p_days);
  return jsonb_build_object('would_delete', n);
end $$;

create or replace function public.dadju_set_auto(p_token text, p_enabled boolean, p_days int) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token);
begin
  if p_days is null or p_days < 3 or p_days > 365 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  update dadju.settings set value = case when p_enabled then 'true' else 'false' end where key = 'auto_delete_enabled';
  update dadju.settings set value = p_days::text where key = 'auto_delete_days';
  return jsonb_build_object('auto_enabled', p_enabled, 'auto_days', p_days);
end $$;

-- Cadangan bila penjadwal server (pg_cron) tidak ada: aplikasi memanggil ini; hanya berjalan paling sering 1x per 24 jam.
create or replace function public.dadju_bersih_jika_perlu(p_token text) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); lr text; n int := -1;
begin
  select value into lr from dadju.settings where key = 'last_auto_run';
  if lr = '' or lr is null or lr::timestamptz < now() - interval '24 hours' then
    n := dadju.bersih_otomatis();
  end if;
  return jsonb_build_object('deleted', n);
end $$;

-- ---------------------------------------------------------------- hak akses: aplikasi hanya boleh memanggil fungsi dadju_*
revoke all on function public.dadju_daftar(text, text) from public;
revoke all on function public.dadju_cek_batch(text, text[], boolean, int) from public;
revoke all on function public.dadju_kirim_batch(text, jsonb) from public;
revoke all on function public.dadju_lepas(text, text[]) from public;
revoke all on function public.dadju_status(text) from public;
revoke all on function public.dadju_hapus(text, int) from public;
revoke all on function public.dadju_hitung_hapus(text, int) from public;
revoke all on function public.dadju_set_auto(text, boolean, int) from public;
revoke all on function public.dadju_bersih_jika_perlu(text) from public;
revoke all on all functions in schema dadju from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    grant execute on function public.dadju_daftar(text, text) to anon;
    grant execute on function public.dadju_cek_batch(text, text[], boolean, int) to anon;
    grant execute on function public.dadju_kirim_batch(text, jsonb) to anon;
    grant execute on function public.dadju_lepas(text, text[]) to anon;
    grant execute on function public.dadju_status(text) to anon;
    grant execute on function public.dadju_hapus(text, int) to anon;
    grant execute on function public.dadju_hitung_hapus(text, int) to anon;
    grant execute on function public.dadju_set_auto(text, boolean, int) to anon;
    grant execute on function public.dadju_bersih_jika_perlu(text) to anon;
  end if;
end $$;

-- ---------------------------------------------------------------- hapus otomatis oleh server (pg_cron), bila tersedia di paket Anda
-- Bila blok ini gagal / pg_cron tidak ada, abaikan: aplikasi memakai dadju_bersih_jika_perlu sebagai cadangan.
do $$
begin
  create extension if not exists pg_cron;
  perform cron.schedule('dadju-bersih', '17 3 * * *', 'select dadju.bersih_otomatis()');
exception when others then
  raise notice 'pg_cron tidak tersedia (%), memakai cadangan lewat aplikasi', sqlerrm;
end $$;

-- Selesai. Langkah berikut: buat kode pendaftaran untuk tiap komputer:  select dadju.buat_kode();
