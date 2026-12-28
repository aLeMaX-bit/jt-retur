"""Uji skrip SQL registry (supabase/dadju_registry.sql) di Postgres lokal. Dijalankan MANUAL (butuh psql + server Postgres):
   python tools/test_registry_sql.py <host/socket> <port>
Membuat basis data sementara, meniru peran `anon`, lalu menguji hak akses, pendaftaran, klaim, kirim, konflik, hapus."""
import json
import subprocess
import sys

HOST, PORT = sys.argv[1], sys.argv[2]
DB = "dadju_t"
SQL = __file__.replace("tools/test_registry_sql.py", "supabase/dadju_registry.sql").replace("tools\\test_registry_sql.py", "supabase\\dadju_registry.sql")
FAILS = []


def psql(sql, db=DB, role=None, check=True):
    cmd = ["psql", "-h", HOST, "-p", PORT, "-U", "postgres", "-At", "-q", "-d", db, "-v", "ON_ERROR_STOP=1", "-c", (("set role %s; " % role) if role else "") + sql]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(r.stderr.strip())
    return r.stdout.strip(), r.returncode, r.stderr.strip()


def anon(sql):
    out, rc, err = psql(sql, role="anon", check=False)
    return rc, out.splitlines()[-1] if out else "", err


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


psql("drop database if exists %s" % DB, db="postgres")
psql("create database %s" % DB, db="postgres")
psql("create role anon nologin; create role authenticated nologin;", check=False)
psql("create schema extensions; create extension pgcrypto with schema extensions;")
for i in range(2):                                   # dua kali: aman diulang
    r = subprocess.run(["psql", "-h", HOST, "-p", PORT, "-U", "postgres", "-q", "-d", DB, "-v", "ON_ERROR_STOP=1", "-f", SQL], capture_output=True, text=True)
    check("Skrip berjalan (kali ke-%d)" % (i + 1), r.returncode == 0, r.stderr.strip()[-200:])

rc, out, err = anon("select count(*) from dadju.awb")
check("anon TIDAK bisa membaca tabel langsung", rc != 0, err[:80])
rc, out, err = anon("select dadju.buat_kode()")
check("anon TIDAK bisa membuat kode pendaftaran", rc != 0, err[:80])
rc, out, err = anon("select public.dadju_status('x')")
check("Token salah/pendek ditolak", rc != 0 and "AUTH" in err, err[:80])
rc, out, err = anon("select public.dadju_daftar('SALAH','PC1')")
check("Kode pendaftaran salah ditolak", rc != 0 and "KODE" in err)

code = psql("select dadju.buat_kode()")[0]
rc, out, err = anon("select public.dadju_daftar('%s','PC-Satu')" % code)
reg1 = json.loads(out)
check("Daftar komputer 1 dengan kode", rc == 0 and len(reg1["token"]) == 48, out[:60])
rc, out, err = anon("select public.dadju_daftar('%s','PC-Dua')" % code)
check("Kode hanya sekali pakai", rc != 0 and "KODE" in err)
T1 = reg1["token"]
T2 = json.loads(anon("select public.dadju_daftar('%s','PC-Dua')" % psql("select dadju.buat_kode()")[0])[1])["token"]
h = psql("select token_hash from dadju.machines where name='PC-Satu'")[0]
check("Token tidak disimpan polos (hanya hash)", h != T1 and len(h) == 64)


def cek(tok, awbs, claim="true"):
    rc, out, err = anon("select public.dadju_cek_batch('%s', array[%s], %s)" % (tok, ",".join("'%s'" % a for a in awbs), claim))
    return {x["awb"]: x["state"] for x in json.loads(out)} if rc == 0 else err


check("Resi baru: FREE", cek(T1, ["JY1", "JY2"]) == {"JY1": "FREE", "JY2": "FREE"})
check("Resi diklaim PC1: PC2 melihat CLAIMED", cek(T2, ["JY1", "JY2"]) == {"JY1": "CLAIMED", "JY2": "CLAIMED"})
check("PC1 sendiri tetap boleh (FREE)", cek(T1, ["JY1"]) == {"JY1": "FREE"})
check("Cek tanpa klaim tidak mengubah apa pun", cek(T2, ["JY9"], "false") == {"JY9": "FREE"} and psql("select count(*) from dadju.awb where awb='JY9'")[0] == "0")
anon_out = anon("select public.dadju_lepas('%s', array['JY2'])" % T1)
check("Lepas klaim", anon_out[1] == "1" and cek(T2, ["JY2"]) == {"JY2": "FREE"})
psql("update dadju.awb set claim_until = now() - interval '1 minute' where awb='JY1'")
check("Klaim kedaluwarsa bisa diambil alih PC2", cek(T2, ["JY1"]) == {"JY1": "FREE"})
rc, out, err = anon("select public.dadju_kirim_batch('%s', '[{\"awb\":\"JY1\",\"source\":\"bot\"}, {\"awb\":\"jy3\",\"source\":\"jms\"}]'::jsonb)" % T2)
check("Kirim batch diterima", rc == 0 and json.loads(out) == {"accepted": 2, "conflicts": 0}, out)
check("Kirim ulang event yang sama idempotent (tanpa baris ganda, tanpa konflik)",
      json.loads(anon("select public.dadju_kirim_batch('%s', '[{\"awb\":\"JY1\",\"source\":\"bot\"}]'::jsonb)" % T2)[1])["conflicts"] == 0 and psql("select count(*) from dadju.awb where awb='JY1'")[0] == "1")
check("Resi terdaftar terlihat DONE oleh PC1 (huruf besar/kecil sama)", cek(T1, ["JY1", "jy3"]) == {"JY1": "DONE", "JY3": "DONE"})
out = json.loads(anon("select public.dadju_kirim_batch('%s', '[{\"awb\":\"JY1\",\"source\":\"bot\"}]'::jsonb)" % T1)[1])
check("Dua komputer sama-sama 'bot' berhasil: tercatat sebagai konflik", out["conflicts"] == 1 and psql("select count(*) from dadju.conflicts")[0] == "1")
rc, out, err = anon("select public.dadju_cek_batch('%s', array(select 'A'||g from generate_series(1,501) g))" % T1)
check("Batch > 500 ditolak", rc != 0 and "BATCH_BESAR" in err)

st = json.loads(anon("select public.dadju_status('%s')" % T1)[1])
check("Status: jumlah, ukuran, pengaturan, bawaan hapus otomatis 30 hari", st["done_count"] == 2 and st["auto_enabled"] is True and st["auto_days"] == 30 and st["limit_mb"] == 500 and st["db_mb"] > 0, str(st))

psql("update dadju.awb set updated_at = now() - interval '40 days' where awb='JY3'")
rc, out, err = anon("select public.dadju_hapus('%s', 2)" % T1)
check("Hapus manual: umur minimal 3 hari", rc != 0 and "UMUR_MINIMAL" in err)
check("Hitung dulu sebelum hapus (konfirmasi)", json.loads(anon("select public.dadju_hitung_hapus('%s', 30)" % T1)[1])["would_delete"] == 1)
check("Hapus manual menghapus yang lebih tua saja", json.loads(anon("select public.dadju_hapus('%s', 30)" % T1)[1])["deleted"] == 1 and psql("select count(*) from dadju.awb where status='DONE'")[0] == "1")
check("Hapus tercatat di log server", psql("select count(*) from dadju.delete_log where kind='manual'")[0] == "1")

psql("insert into dadju.awb(awb,status,source,machine_id,updated_at) select 'OLD'||g,'DONE','bot',(select id from dadju.machines limit 1), now()-interval '45 days' from generate_series(1,5) g")
check("Hapus otomatis (cadangan lewat aplikasi) berjalan", json.loads(anon("select public.dadju_bersih_jika_perlu('%s')" % T1)[1])["deleted"] == 5)
check("Hapus otomatis tidak berjalan lagi dalam 24 jam", json.loads(anon("select public.dadju_bersih_jika_perlu('%s')" % T1)[1])["deleted"] == -1)
check("Pengaturan hapus otomatis bisa diubah", json.loads(anon("select public.dadju_set_auto('%s', false, 7)" % T1)[1]) == {"auto_enabled": False, "auto_days": 7})
rc, out, err = anon("select public.dadju_set_auto('%s', true, 1)" % T1)
check("Umur hapus otomatis minimal 3 hari", rc != 0)

psql("select dadju.cabut_komputer((select id from dadju.machines where name='PC-Dua'))")
rc, out, err = anon("select public.dadju_status('%s')" % T2)
check("Komputer yang dicabut ditolak", rc != 0 and "AUTH" in err)
# ---- kode bersama (v0.23.1)
rc, out, err = anon("select dadju.buat_kode_bersama()")
check("anon TIDAK bisa membuat kode bersama", rc != 0)
rc, out, err = anon("select dadju.tutup_kode_bersama('X')")
check("anon TIDAK bisa menutup kode bersama", rc != 0)
sc = psql("select dadju.buat_kode_bersama()")[0]
check("Kode bersama dibuat (18 karakter, tanpa batas waktu)", len(sc) == 18 and psql("select expires_at is null and shared from dadju.codes where shared limit 1")[0] == "t")
toks = []
for i in range(5):
    rc, out, err = anon("select public.dadju_daftar('%s','Komputer-%d')" % (sc.lower(), i))
    toks.append(json.loads(out)["token"] if rc == 0 else None)
check("Kode bersama dipakai 5 komputer berbeda (huruf kecil juga diterima)", all(toks) and len(set(toks)) == 5)
check("Tiap komputer punya token sendiri dan bisa bekerja", all(json.loads(anon("select public.dadju_status('%s')" % t)[1])["machines"] >= 5 for t in toks))
check("Penggunaan tercatat", psql("select uses from dadju.codes where shared")[0] == "5")
check("Kode bersama tidak ikut terhapus/kedaluwarsa: tetap berlaku setelah waktu berlalu",
      (psql("update dadju.codes set created_at = now() - interval '400 days' where shared") or True)
      and anon("select public.dadju_daftar('%s','Komputer-lama')" % sc)[0] == 0)
psql("select dadju.tutup_kode_bersama('%s')" % sc)
rc, out, err = anon("select public.dadju_daftar('%s','Komputer-baru')" % sc)
check("Kode bersama yang ditutup ditolak", rc != 0 and "KODE" in err)
check("Komputer yang sudah terdaftar tetap bekerja setelah kode ditutup", anon("select public.dadju_status('%s')" % toks[0])[0] == 0)
lim = psql("select dadju.buat_kode_bersama(2)")[0]
r = [anon("select public.dadju_daftar('%s','B%d')" % (lim, i))[0] for i in range(3)]
check("Kode bersama dengan batas 2 komputer: ketiga ditolak", r[0] == 0 and r[1] == 0 and r[2] != 0)
rc, out, err = anon("select public.dadju_daftar('%s','PC-Tiga')" % psql("select dadju.buat_kode()")[0])
check("Kode sekali pakai lama tetap bekerja", rc == 0)
print("RINGKAS GAGAL=%s" % FAILS)
psql("drop database %s" % DB, db="postgres", check=False)
sys.exit(1 if FAILS else 0)
