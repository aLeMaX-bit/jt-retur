-- ============================================================================
-- Dadju Retur v0.24.0 - Sandi admin untuk pengaturan sinkronisasi            (aditif, aman diulang)
-- Jalankan SEKALI di Supabase > SQL Editor > New query > tempel > Run.  (Sesudah skrip dadju_registry.sql)
--
-- Yang dilindungi sandi: ubah Hapus otomatis (nyala/mati/umur) dan "Hapus sekarang".
-- Sandi disimpan HANYA sebagai hash di server (bcrypt), satu sandi untuk semua komputer. Aplikasi tidak menyimpan sandi.
-- Salah sandi 5 kali dalam 10 menit = terkunci 10 menit (untuk semua komputer).
--
-- ATUR / GANTI SANDI (jalankan sendiri di SQL Editor, JANGAN kirim sandi ke chat):
--     select dadju.atur_sandi_admin('SANDI-BARU-ANDA');
-- LUPA SANDI: jalankan perintah di atas lagi dengan sandi baru.
-- HAPUS SANDI (kembali tanpa sandi):   delete from dadju.admin_pw;
-- ============================================================================

create table if not exists dadju.admin_pw (
  id      int primary key default 1 check (id = 1),
  hash    text not null,
  set_at  timestamptz not null default now()
);
alter table dadju.admin_pw enable row level security;

create table if not exists dadju.sandi_gagal (
  id          bigserial primary key,
  at          timestamptz not null default now(),
  machine_id  uuid
);
alter table dadju.sandi_gagal enable row level security;

create or replace function dadju.atur_sandi_admin(p_sandi text) returns void
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
begin
  if p_sandi is null or length(p_sandi) < 6 then
    raise exception 'SANDI_PENDEK' using errcode = '22023';
  end if;
  insert into dadju.admin_pw (id, hash, set_at) values (1, extensions.crypt(p_sandi, extensions.gen_salt('bf', 10)), now())
  on conflict (id) do update set hash = excluded.hash, set_at = now();
  delete from dadju.sandi_gagal;
end $$;

-- True bila sandi sudah diatur.
create or replace function dadju._sandi_diatur() returns boolean
language sql security definer set search_path = dadju, extensions, pg_temp as
$$ select exists (select 1 from dadju.admin_pw) $$;

-- Periksa sandi. Belum diatur = 'OK' (perilaku lama). Sudah diatur: wajib benar; 5 salah / 10 menit = terkunci.
-- Mengembalikan teks ('OK' / 'SANDI_SALAH' / 'SANDI_TERKUNCI') dan TIDAK melempar galat, supaya catatan percobaan salah
-- ikut tersimpan (galat membatalkan transaksi, sehingga penghitung kunci tidak akan pernah terisi).
create or replace function dadju._cek_sandi(p_sandi text, p_machine uuid) returns text
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare h text; bad int;
begin
  select hash into h from dadju.admin_pw where id = 1;
  if h is null then
    return 'OK';
  end if;
  delete from dadju.sandi_gagal where at < now() - interval '1 day';
  select count(*) into bad from dadju.sandi_gagal where at > now() - interval '10 minutes';
  if bad >= 5 then
    return 'SANDI_TERKUNCI';
  end if;
  if p_sandi is null or extensions.crypt(p_sandi, h) <> h then
    insert into dadju.sandi_gagal (machine_id) values (p_machine);
    return 'SANDI_SALAH';
  end if;
  return 'OK';
end $$;

-- Aplikasi bertanya dulu: perlu sandi atau tidak?
create or replace function public.dadju_sandi_status(p_token text) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token);
begin
  return jsonb_build_object('required', dadju._sandi_diatur());
end $$;

-- Versi BERSANDI
create or replace function public.dadju_hapus(p_token text, p_days int, p_sandi text) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); n int; c text;
begin
  c := dadju._cek_sandi(p_sandi, m);
  if c <> 'OK' then
    return jsonb_build_object('error', c);
  end if;
  if p_days is null or p_days < 3 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  n := dadju._bersih('manual', m, p_days);
  return jsonb_build_object('deleted', n);
end $$;

create or replace function public.dadju_set_auto(p_token text, p_enabled boolean, p_days int, p_sandi text) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); c text;
begin
  c := dadju._cek_sandi(p_sandi, m);
  if c <> 'OK' then
    return jsonb_build_object('error', c);
  end if;
  if p_days is null or p_days < 3 or p_days > 365 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  update dadju.settings set value = case when p_enabled then 'true' else 'false' end where key = 'auto_delete_enabled';
  update dadju.settings set value = p_days::text where key = 'auto_delete_days';
  return jsonb_build_object('auto_enabled', p_enabled, 'auto_days', p_days);
end $$;

-- Versi LAMA (tanpa sandi): ditutup begitu sandi diatur, jadi aplikasi lama tidak bisa menembus sandi.
create or replace function public.dadju_hapus(p_token text, p_days int) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token); n int;
begin
  if dadju._sandi_diatur() then
    raise exception 'SANDI_SALAH' using errcode = '28000';
  end if;
  if p_days is null or p_days < 3 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  n := dadju._bersih('manual', m, p_days);
  return jsonb_build_object('deleted', n);
end $$;

create or replace function public.dadju_set_auto(p_token text, p_enabled boolean, p_days int) returns jsonb
language plpgsql security definer set search_path = dadju, extensions, pg_temp as $$
declare m uuid := dadju._auth(p_token);
begin
  if dadju._sandi_diatur() then
    raise exception 'SANDI_SALAH' using errcode = '28000';
  end if;
  if p_days is null or p_days < 3 or p_days > 365 then
    raise exception 'UMUR_MINIMAL_3_HARI' using errcode = '22023';
  end if;
  update dadju.settings set value = case when p_enabled then 'true' else 'false' end where key = 'auto_delete_enabled';
  update dadju.settings set value = p_days::text where key = 'auto_delete_days';
  return jsonb_build_object('auto_enabled', p_enabled, 'auto_days', p_days);
end $$;

-- ---------------------------------------------------------------- hak akses
revoke all on function dadju.atur_sandi_admin(text) from public;
revoke all on function dadju._sandi_diatur() from public;
revoke all on function dadju._cek_sandi(text, uuid) from public;
revoke all on function public.dadju_sandi_status(text) from public;
revoke all on function public.dadju_hapus(text, int, text) from public;
revoke all on function public.dadju_set_auto(text, boolean, int, text) from public;
revoke all on function public.dadju_hapus(text, int) from public;
revoke all on function public.dadju_set_auto(text, boolean, int) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    grant execute on function public.dadju_sandi_status(text) to anon;
    grant execute on function public.dadju_hapus(text, int, text) to anon;
    grant execute on function public.dadju_set_auto(text, boolean, int, text) to anon;
    grant execute on function public.dadju_hapus(text, int) to anon;
    grant execute on function public.dadju_set_auto(text, boolean, int) to anon;
  end if;
end $$;
