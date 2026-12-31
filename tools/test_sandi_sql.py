"""Uji skrip supabase/dadju_patch_sandi_admin.sql di Postgres lokal (MANUAL: python tools/test_sandi_sql.py <host/socket> <port>).
Sandi di sini hanya contoh uji, bukan sandi sungguhan."""
import os
import subprocess
import sys

HOST, PORT = sys.argv[1], sys.argv[2]
DB = "dadju_s"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


def runfile(f):
    return subprocess.run(["psql", "-h", HOST, "-p", PORT, "-U", "postgres", "-q", "-d", DB, "-v", "ON_ERROR_STOP=1", "-f", os.path.join(ROOT, "supabase", f)], capture_output=True, text=True)


psql("drop database if exists %s" % DB, db="postgres")
psql("create database %s" % DB, db="postgres")
psql("create role anon nologin; create role authenticated nologin;", check=False)
psql("create schema extensions; create extension pgcrypto with schema extensions;")
check("Skrip dasar berjalan", runfile("dadju_registry.sql").returncode == 0)
for i in range(2):
    r = runfile("dadju_patch_sandi_admin.sql")
    check("Skrip sandi berjalan (kali ke-%d, aman diulang)" % (i + 1), r.returncode == 0, r.stderr.strip()[-200:])

code = psql("select dadju.buat_kode()")[0]
import json
tok = json.loads(psql("select public.dadju_daftar('%s','PC-UJI')" % code, role="anon")[0].splitlines()[-1])["token"]
T = tok

rc, out, err = anon("select public.dadju_sandi_status('%s')" % T)
check("Sebelum sandi diatur: tidak wajib sandi", rc == 0 and '"required": false' in out, out)
rc, out, err = anon("select public.dadju_hapus('%s', 30)" % T)
check("Sebelum sandi diatur: perilaku lama (tanpa sandi) tetap jalan", rc == 0, err[:80])
rc, out, err = anon("select public.dadju_set_auto('%s', true, 30, null)" % T)
check("Sebelum sandi diatur: versi bersandi juga jalan (sandi kosong)", rc == 0, err[:80])

rc, out, err = anon("select dadju.atur_sandi_admin('SandiUji1')")
check("anon TIDAK bisa mengatur sandi", rc != 0)
rc, out, err = anon("select * from dadju.admin_pw")
check("anon TIDAK bisa membaca tabel sandi", rc != 0)
psql("select dadju.atur_sandi_admin('SandiUji1')")
check("Sandi tersimpan sebagai hash bcrypt (bukan teks asli)", psql("select hash like '$2%' and hash not like '%SandiUji1%' from dadju.admin_pw")[0] == "t")
out, rc, err = psql("select dadju.atur_sandi_admin('abc')", check=False)
check("Sandi terlalu pendek ditolak", rc != 0 and "SANDI_PENDEK" in err)

rc, out, err = anon("select public.dadju_sandi_status('%s')" % T)
check("Setelah diatur: wajib sandi", '"required": true' in out, out)
rc, out, err = anon("select public.dadju_hapus('%s', 30)" % T)
check("Versi LAMA (tanpa sandi) ditutup", rc != 0 and "SANDI" in err, err[:80])
rc, out, err = anon("select public.dadju_set_auto('%s', false, 30)" % T)
check("Set-auto versi LAMA ditutup", rc != 0 and "SANDI" in err)
rc, out, err = anon("select public.dadju_set_auto('%s', false, 30, null)" % T)
check("Tanpa sandi ditolak", rc == 0 and "SANDI_SALAH" in out, out)
rc, out, err = anon("select public.dadju_set_auto('%s', false, 30, 'salah')" % T)
check("Sandi salah ditolak", rc == 0 and "SANDI_SALAH" in out, out)
check("Pengaturan TIDAK berubah oleh percobaan gagal", psql("select value from dadju.settings where key='auto_delete_enabled'")[0] == "true")
rc, out, err = anon("select public.dadju_set_auto('%s', false, 45, 'SandiUji1')" % T)
check("Sandi benar diterima, pengaturan berubah", rc == 0 and psql("select value from dadju.settings where key='auto_delete_enabled'")[0] == "false"
      and psql("select value from dadju.settings where key='auto_delete_days'")[0] == "45", err[:80])
rc, out, err = anon("select public.dadju_hapus('%s', 30, 'SandiUji1')" % T)
check("Hapus dengan sandi benar jalan", rc == 0 and '"deleted"' in out, err[:80])
rc, out, err = anon("select public.dadju_hapus('%s', 2, 'SandiUji1')" % T)
check("Umur minimal 3 hari tetap berlaku", rc != 0 and "UMUR_MINIMAL" in err)

# pengunci: 5 salah / 10 menit
for _ in range(5):
    anon("select public.dadju_hapus('%s', 30, 'salah')" % T)
rc, out, err = anon("select public.dadju_hapus('%s', 30, 'SandiUji1')" % T)
check("Setelah 5 kali salah: terkunci walau sandi benar", rc == 0 and "SANDI_TERKUNCI" in out and psql("select count(*) from dadju.sandi_gagal")[0] == "5", out)
psql("update dadju.sandi_gagal set at = now() - interval '11 minutes'")
rc, out, err = anon("select public.dadju_hapus('%s', 30, 'SandiUji1')" % T)
check("Kunci terbuka setelah 10 menit", rc == 0 and '"deleted"' in out, out)
psql("select dadju.atur_sandi_admin('SandiBaru22')")
rc, out, err = anon("select public.dadju_set_auto('%s', true, 30, 'SandiUji1')" % T)
check("Lupa sandi: admin mengganti lewat SQL, sandi lama tidak berlaku", "SANDI_SALAH" in out, out)
rc, out, err = anon("select public.dadju_set_auto('%s', true, 30, 'SandiBaru22')" % T)
check("Sandi baru berlaku", rc == 0 and "error" not in out, out)
rc, out, err = anon("select public.dadju_cek_batch('%s', array['JY0000000001'], false, 10)" % T)
check("Fungsi lain (cek resi) tidak butuh sandi", rc == 0, err[:80])
psql("delete from dadju.admin_pw")
rc, out, err = anon("select public.dadju_hapus('%s', 30)" % T)
check("Sandi dihapus admin: kembali perilaku lama", rc == 0, err[:80])
print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
