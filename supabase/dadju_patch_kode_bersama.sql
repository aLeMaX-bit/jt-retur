-- Dadju Retur v0.23.1: tambahan kode bersama (untuk server yang sudah memakai skrip v0.23.0)

-- v0.23.1: kode bersama (tanpa batas waktu, banyak komputer). Penambahan bersifat aditif agar aman dijalankan ulang.
alter table dadju.codes alter column expires_at drop not null;
alter table dadju.codes add column if not exists shared   boolean not null default false;
alter table dadju.codes add column if not exists max_uses int;
alter table dadju.codes add column if not exists uses     int not null default 0;
alter table dadju.codes add column if not exists revoked  boolean not null default false;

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

revoke all on function dadju.buat_kode_bersama(int) from public;
revoke all on function dadju.tutup_kode_bersama(text) from public;
