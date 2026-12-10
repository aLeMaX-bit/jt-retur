"""Uji logika tanpa GUI/Chrome (Tahap 2): laporan, tanggal proses, pembaruan, port WhatsApp, pembersihan."""
import os
import sys
import tempfile
import time

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


import core
import updater

db = core.DB(os.path.join(tempfile.mkdtemp(), "t.db"))
db.set("JY1", 1, "a", core.BERHASIL, "ok")
db.set("JY2", 2, "b", core.BELUM, "")
rows_all = core.select_rows(db, None)
check("select_rows None = semua", len(rows_all) == 2, str(len(rows_all)))
check("select_rows himpunan kosong = tidak ada", core.select_rows(db, set()) == [])
d = rows_all[0][5][:10]
check("select_rows tanggal terpilih", len(core.select_rows(db, {d})) == 2)

# Validasi tidak boleh menggeser waktu proses bila status/keterangan sama
db.c.execute("UPDATE awb SET updated='2020-01-02 03:04:05' WHERE awb='JY2'")
db.c.commit()
db.set("JY2", 5, "b2", core.BELUM, "", touch=False)
r = [x for x in db.all() if x[1] == "JY2"][0]
check("touch=False menjaga waktu proses", r[5].startswith("2020-01-02") and r[0] == 5 and r[2] == "b2", str(r))
db.set("JY2", 5, "b2", core.GAGAL, "x")
r = [x for x in db.all() if x[1] == "JY2"][0]
check("perubahan status memperbarui waktu", not r[5].startswith("2020-01-02"), str(r))

# Unduh tanpa SHA-256 ditolak
try:
    updater.download("https://example.invalid/x.exe", os.path.join(tempfile.mkdtemp(), "x.exe"), require_sha256=True)
    check("update tanpa SHA-256 ditolak", False)
except ValueError as e:
    check("update tanpa SHA-256 ditolak", "SHA-256" in str(e), str(e))
except Exception as e:
    check("update tanpa SHA-256 ditolak", False, repr(e))
bat = updater.bat_text("C:\\a\\D.exe", "C:\\n.exe", "C:\\l.log")
check("skrip update memulihkan versi lama bila gagal", "tasklist" in bat and ".bak" in bat and "memulihkan" in bat)

# Port WhatsApp dinamis
import wa_pod
p1, p2 = wa_pod.free_port(), wa_pod.free_port()
check("port WhatsApp bebas dan bukan 9222", p1 > 1024 and p1 != 9222, str(p1))
check("tanpa Chrome WA, port tidak dianggap terbuka", wa_pod.port_open() is False)

# Pembersihan berkas diagnosa
dd = core.DATA_DIR
old = os.path.join(dd, "debug_lama.html")
new = os.path.join(dd, "debug_baru.html")
for f in (old, new):
    open(f, "w").write("x")
os.utime(old, (time.time() - 40 * 86400,) * 2)
big = os.path.join(dd, "popup_log.txt")
open(big, "wb").write(b"A" * 1_500_000 + b"AKHIR")
core.cleanup_diagnostics()
check("diagnosa lama dihapus, baru dipertahankan", not os.path.exists(old) and os.path.exists(new))
check("log besar dipangkas, bagian akhir dijaga", os.path.getsize(big) <= 200_001 and open(big, "rb").read().endswith(b"AKHIR"))

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
