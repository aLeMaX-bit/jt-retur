"""Uji v0.24 Tahap 5: Pusat Belajar POD (pod_learn.py) + kait di m4_run. Foto SINTETIS (byte acak) dan data buatan, tanpa data pelanggan."""
import datetime as dt
import hashlib
import json
import os
import queue
import sqlite3
import sys
import tempfile
import threading
import zipfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import m4_run as RUN
import pod_learn as PL
import podvision as pv

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


PH = tempfile.mkdtemp()


def photo(name, seed):
    p = os.path.join(PH, name)
    with open(p, "wb") as fh:
        fh.write(hashlib.sha256(seed.encode()).digest() * 400)
    return p


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


S = PL.Store(os.path.join(tempfile.mkdtemp(), "pl"))
p1, p2 = photo("JY1.jpg", "a"), photo("JY2.jpg", "b")
before = (sha(p1), os.path.getmtime(p1), os.path.getsize(p1))
i1 = S.record("JY1", p1, pv.TOLAK, "ada-tulisan", "v1")
check("Rekam: baris dibuat, status MENUNGGU, salinan ada dan sama isinya", i1 and S.get(i1)["status"] == PL.S_WAIT and sha(S.photo_path(S.get(i1))) == sha(p1))
check("Rekam: foto ASLI tidak berubah (isi, waktu ubah, ukuran)", before == (sha(p1), os.path.getmtime(p1), os.path.getsize(p1)))
check("Rekam: SHA-256, komputer, waktu, versi mesin tercatat", S.get(i1)["sha"] == sha(p1) and S.get(i1)["computer"] and S.get(i1)["created"] and S.get(i1)["ver"] == "v1")
check("Rekam ulang foto sama: tidak ada baris baru", S.record("JY1", p1, pv.TOLAK, "ada-tulisan", "v1") == i1 and len(S.rows()) == 1)
i1b = S.record("JY1", p1, pv.PERIKSA, "ragu", "v2")
check("Mesin baru menebak lain untuk foto sama: tebakan diperbarui, jejak 'analisis_ulang' tersimpan", i1b == i1 and S.get(i1)["machine"] == pv.PERIKSA
      and S.c.execute("SELECT COUNT(*) FROM riwayat WHERE kind='analisis_ulang'").fetchone()[0] == 1)
pdup = photo("JY9.jpg", "a")                                     # isi sama dengan JY1, resi lain
i9 = S.record("JY9", pdup, pv.TIDAK, "tak-ada", "v1")
r9 = S.get(i9)
check("Foto kembar: ditandai dup_of, TIDAK disalin dua kali, tidak dihapus", r9["dup_of"] == i1 and r9["copy_rel"] == "" and S.photo_path(r9) == S.photo_path(S.get(i1)))
n_files = sum(len(f) for _r, _d, f in os.walk(os.path.join(S.dir, "foto")))
check("Hanya satu salinan fisik untuk foto kembar", n_files == 1, str(n_files))
i2 = S.record("JY2", p2, pv.TIDAK, "tak-ada", "v1")

# keputusan admin
import m4_run
r = S.decide(i2, m4_run.DD_TIDAK)
check("Admin setuju tebakan mesin: BENAR, tidak tak-cocok", r == (PL.S_OK, False) and S.get(i2)["status"] == PL.S_OK, str(r))
r = S.decide(i2, m4_run.DD_TOLAK)
check("Admin beda dari tebakan tegas mesin: DIKOREKSI + tanda tak cocok", r == (PL.S_FIX, True) and S.get(i2)["admin_dd"] == m4_run.DD_TOLAK, str(r))
r = S.decide(i1, m4_run.DD_TOLAK)                                # mesin ragu (PERIKSA) -> admin memutuskan
check("Mesin ragu lalu admin memutuskan: DIKOREKSI tanpa tanda tak cocok (tidak ada tebakan tegas)", r == (PL.S_FIX, False), str(r))
check("Alasan admin opsional disimpan (pilihan cepat + teks)", S.set_why(i2, PL.QUICK_REASONS[0], "tulisan di pojok") and "pojok" in S.get(i2)["admin_why"] and PL.QUICK_REASONS[0] in S.get(i2)["admin_why"])
check("Alasan boleh dikosongkan", S.set_why(i2, "", "") and S.get(i2)["admin_why"] is None)
check("Tolak foto (tidak layak contoh) dan buka lagi", S.reject(i9, "salah foto") and S.get(i9)["status"] == PL.S_REJ and S.reopen(i9) and S.get(i9)["status"] == PL.S_WAIT)
check("Alasan kosong tidak dianggap keputusan", S.decide(i1, "  ") is None)

# riwayat hanya-tambah
def fails_sql(sql):
    try:
        S.c.execute(sql)
        S.c.commit()
        return False
    except sqlite3.DatabaseError:
        return True
check("Riwayat hanya-tambah: UPDATE ditolak", fails_sql("UPDATE riwayat SET kind='x'"))
check("Riwayat hanya-tambah: DELETE ditolak", fails_sql("DELETE FROM riwayat"))
check("Riwayat mencatat rekam + keputusan", S.c.execute("SELECT COUNT(*) FROM riwayat WHERE kind='keputusan'").fetchone()[0] >= 3)

# sakelar dan kegagalan tidak mengganggu
S.set_enabled(False)
check("Dimatikan: tidak merekam", S.record("JY3", photo("JY3.jpg", "c"), pv.TOLAK, "", "v1") is None and not S.find("JY3"))
S.set_enabled(True)
check("Foto hilang saat rekam: tidak melempar galat (baris tanpa foto)", S.record("JY4", os.path.join(PH, "tidak_ada.jpg"), pv.TIDAK, "", "v1") is not None)
bad = PL.Store(os.path.join(tempfile.mkdtemp(), "bad"))
bad.close()
check("Penyimpanan rusak/tertutup: record() mengembalikan None, TIDAK melempar galat", bad.record("X", p1, pv.TOLAK, "", "v1") is None and bad.last_error != "")

# kait di m4_run: analisis dan pilihan admin; kegagalan belajar tidak mengganggu registrasi
PL.reset_for_tests()
import core as _c
db = _c.DB(os.path.join(tempfile.mkdtemp(), "m.db"))
RUN.ensure_table(db)
pa, pb = photo("JY5.jpg", "e"), photo("JY6.jpg", "f")
its = [dict(RUN._blank("JY5", 1), photo=pa), dict(RUN._blank("JY6", 2), photo=pb)]
for it in its:
    RUN.save_row(db, it)
q = queue.Queue()
RUN.analyse_items(its, db, 2, threading.Event(), q, analyse=lambda path, cancel, resi: {"decision": pv.PERIKSA, "evidence": "ragu", "secs": 0.1})
st = PL.get()
check("m4_run: tiap foto yang dianalisis ikut tersimpan di Pusat Belajar", st is not None and {r["awb"] for r in st.rows()} == {"JY5", "JY6"} and all(r["machine"] == pv.PERIKSA for r in st.rows()))
check("m4_run: registrasi tetap jalan (item PERIKSA di Daftar Periksa)", all(i["state"] == RUN.PERIKSA for i in its))
RUN.admin_set_reason(db, "JY5", m4_run.DD_TIDAK)
fid, mism = RUN.LEARN_LAST["JY5"]
check("m4_run: pilihan admin tercatat di Pusat Belajar (DIKOREKSI karena mesin ragu)", st.get(fid)["admin_dd"] == m4_run.DD_TIDAK and st.get(fid)["status"] == PL.S_FIX and mism is False)
_orig_get = PL.get
PL.get = lambda: (_ for _ in ()).throw(RuntimeError("belajar rusak"))
pc = photo("JY7.jpg", "g")
it7 = dict(RUN._blank("JY7", 3), photo=pc)
RUN.save_row(db, it7)
q2 = queue.Queue()
RUN.analyse_items([it7], db, 1, threading.Event(), q2, analyse=lambda path, cancel, resi: {"decision": pv.PERIKSA, "evidence": "x", "secs": 0.1})
ok_adm = RUN.admin_set_reason(db, "JY7", m4_run.DD_TOLAK)
PL.get = _orig_get
check("Belajar RUSAK total: analisis dan pilihan admin tetap berhasil seperti biasa", it7["state"] == RUN.PERIKSA and ok_adm is True and RUN.load_rows(db)["JY7"]["by_admin"] == 1)

# ruang dan cadangan
S.set_meta("warn_gb", "1")
check("Peringatan ruang hanya bila melewati batas", S.stats()["warn"] is False and S.stats()["bytes"] > 0)
S2 = PL.Store(os.path.join(tempfile.mkdtemp(), "bk"))
S2.record("JY1", p1, pv.TOLAK, "", "v1")
d0 = dt.date(2026, 12, 1)
for k in range(12):
    S2.backup_if_due(d0 + dt.timedelta(days=k))
hd = sorted(os.listdir(os.path.join(S2.dir, "cadangan", "harian")))
wk = sorted(os.listdir(os.path.join(S2.dir, "cadangan", "mingguan")))
check("Cadangan harian: hanya 7 terakhir yang disimpan", len(hd) == 7 and hd[-1] == "pod_20261212.db", str(hd))
check("Cadangan mingguan: satu per minggu (2 dalam 12 hari)", len(wk) == 2, str(wk))
check("Cadangan hari yang sama tidak dibuat dua kali", S2.backup_if_due(d0 + dt.timedelta(days=11)) == [])
S2.record("JY8", p2, pv.TIDAK, "", "v1")
bk = os.path.join(S2.dir, "cadangan", "harian", hd[-1])
ok_r, safe = S2.restore(bk)
check("Pulihkan: berhasil, cadangan pengaman dibuat dulu, data kembali ke keadaan cadangan",
      ok_r and os.path.isfile(safe) and {r["awb"] for r in S2.rows()} == {"JY1"} and S2.c.execute("PRAGMA integrity_check").fetchone()[0] == "ok", str(safe))
ok2, why = S2.restore(os.path.join(PH, "JY1.jpg"))
check("Pulihkan dari berkas rusak: ditolak, data sekarang aman", ok2 is False and {r["awb"] for r in S2.rows()} == {"JY1"}, why)
ok3, safe3 = S2.restore(safe)
check("Pulihkan bisa dibatalkan lewat cadangan pengaman", ok3 and {r["awb"] for r in S2.rows()} == {"JY1", "JY8"})

# ekspor
S.set_meta("x", "1")
S.update = None
for r_ in S.rows():
    S.c.execute("UPDATE foto SET caption=? WHERE id=?", ("JY-CAPTION-RAHASIA", r_["id"]))
S.c.commit()
out = tempfile.mkdtemp()
fz = S.export_zip(out, include_caption=False, part_mb=0)          # part_mb=0 memaksa satu foto per bagian
check("Ekspor: dibagi beberapa bagian bila besar", len(fz) >= 2, str(len(fz)))
z1 = zipfile.ZipFile(fz[0])
names = z1.namelist()
csvtxt = z1.read("data.csv").decode("utf-8-sig")
check("Ekspor: bagian 1 memuat data.csv, manifest.json, peringatan privasi", {"data.csv", "manifest.json", "PETUNJUK_PRIVASI.txt"} <= set(names))
check("Ekspor: caption TIDAK ikut kecuali dicentang", "CAPTION-RAHASIA" not in csvtxt and "caption" not in csvtxt.splitlines()[0])
fz2 = S.export_zip(tempfile.mkdtemp(), include_caption=True)
check("Ekspor: caption ikut bila dicentang", "CAPTION-RAHASIA" in zipfile.ZipFile(fz2[0]).read("data.csv").decode("utf-8-sig"))
allnames = [n for f in fz for n in zipfile.ZipFile(f).namelist() if n.startswith("foto/")]
check("Ekspor: semua foto unik ada, foto kembar tidak digandakan", len(allnames) == len(set(allnames)) == len({r["sha"] for r in S.rows() if r["sha"] and not r["dup_of"]}), str(len(allnames)))
check("Ekspor: kolom alasan admin dan kembar ikut", "alasan_admin_teks" in csvtxt and "kembar_dari" in csvtxt)

# impor data lama
db2 = _c.DB(os.path.join(tempfile.mkdtemp(), "old.db"))
RUN.ensure_table(db2)
import m4_logic as ML
ML.ensure_table(db2)
old = dict(RUN._blank("JY20", 1), photo=photo("JY20.jpg", "h"), decision=pv.TIDAK, evidence="tak-ada", ver="v0", reason=m4_run.DD_TOLAK, by_admin=1, state=RUN.ALASAN)
RUN.save_row(db2, old)
RUN.save_row(db2, dict(RUN._blank("JY21", 2), photo=os.path.join(PH, "hilang.jpg"), decision=pv.TOLAK, evidence="x", ver="v0"))
db2.c.execute("INSERT INTO uji_akurasi(path,label,decision,evidence,secs,size,mtime,ver,ts,detail) VALUES(?,?,?,?,?,?,?,?,?,?)",
              (photo("JY22.jpg", "i"), "tolak", pv.TOLAK, "ok", 0.1, 1, 1.0, "v0", "2026-12-01 00:00:00", ""))
db2.c.commit()
S3 = PL.Store(os.path.join(tempfile.mkdtemp(), "imp"))
n, sk = S3.import_old(db2)
rows3 = {r["awb"]: r for r in S3.rows()}
check("Impor: 3 catatan lama masuk sebagai MENUNGGU (bukan dianggap benar)", n == 3 and all(r["status"] == PL.S_WAIT for r in rows3.values()), str((n, sk)))
check("Impor: pilihan admin lama dan label folder uji hanya PETUNJUK", "admin lama memilih" in rows3["JY20"]["hint"] and "tolak" in rows3["JY22"]["hint"] and rows3["JY20"]["admin_dd"] is None)
check("Impor: foto yang sudah tidak ada tetap diimpor tanpa foto", rows3["JY21"]["copy_rel"] == "" and S3.photo_path(rows3["JY21"]) == "")
n2, _ = S3.import_old(db2)
check("Impor aman diulang (tidak menggandakan)", len(S3.rows()) == 3, str(len(S3.rows())))

# privasi: tidak ada kode yang mengirim data belajar ke luar
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pod_learn.py"), encoding="utf-8").read()
check("Privasi: pod_learn tidak memakai jaringan/registry untuk mengirim data", all(w not in src for w in ("urllib", "requests", "http://", "https://", "rpc(", "supabase")))
rg = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "registry.py"), encoding="utf-8").read()
check("Privasi: registry tidak menyentuh pod_learn", "pod_learn" not in rg)
print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
