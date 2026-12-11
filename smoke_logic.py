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


# ---- Tahap 3: Excel, pemetaan alasan, foto POD, resi, terjemahan Tutorial ----
import hashlib
from openpyxl import Workbook
import reasons
import resi as resi_std

wbp = os.path.join(tempfile.mkdtemp(), "No. Waybill.xlsx")
wb = Workbook()
ws = wb.active
ws.append(["No. Waybill", "Alasan", "kolom lain"])
ws.append(["JY2283307727", "Menolak pembayaran DFOD / COD", "x"])
ws.append([None, None, None])                       # baris kosong diabaikan
ws.append([1353684258.0, "Telepon tidak diangkat atau non-aktif", "y"])   # resi angka tersimpan sebagai angka
ws.append(["JY2283307727", "Menolak pembayaran DFOD / COD", "z"])          # duplikat
wb.save(wbp)
h0 = hashlib.sha256(open(wbp, "rb").read()).hexdigest()
rows = core.read_excel(wbp)
check("Excel: baris kosong diabaikan", len(rows) == 3, str([r["awb"] for r in rows]))
check("Excel: resi angka tidak menjadi '123.0'", rows[1]["awb"] == "1353684258", rows[1]["awb"])
check("Excel: duplikat ditandai", rows[2]["dup"] is True and rows[0]["dup"] is False)
check("Excel asli tidak berubah", hashlib.sha256(open(wbp, "rb").read()).hexdigest() == h0)

cfg = reasons.default_cfg()
dd, prob, remark, warn, _ = core.map_reason("Menolak pembayaran DFOD / COD", cfg)
check("DFOD/COD -> Penerima Menolak Menerima Paket (bukan 'Menolak Pembayaran DFOD')",
      dd == "Penerima Menolak Menerima Paket" and remark == "Menolak pembayaran DFOD / COD", "%s | %s" % (dd, remark))
dd, prob, remark, warn, _ = core.map_reason("Telepon tidak diangkat atau non-aktif", cfg)
check("Telepon tidak diangkat -> Penerima Tidak Dapat Dihubungi", dd == "Penerima Tidak Dapat Dihubungi", str(dd))

ph = tempfile.mkdtemp()
for n in ("JY1.jpg", "JY1.jpeg", "JY2.jpeg", "JY3X.jpg"):
    open(os.path.join(ph, n), "wb").write(b"x")
check("Foto: .jpg diutamakan bila ada keduanya", core.find_photo(ph, "JY1").endswith("JY1.jpg"))
check("Foto: .jpeg dipakai bila hanya itu", core.find_photo(ph, "JY2").endswith("JY2.jpeg"))
check("Foto: tidak memakai foto AWB lain", core.find_photo(ph, "JY3") is None)
open(os.path.join(ph, "JY4.jpg"), "wb").write(b"x")
check("Foto: folder yang berubah dibaca ulang", core.find_photo(ph, "JY4") is not None)

# ---- v0.17.0: Format Resi (dua mode) ----
STRICT = {"mode": "strict", "letters": ["JY", "JX", "JD", "JO", "JZ", "JJ"], "digits": ["13"]}
resi_std.set_cfg(STRICT)
check("Resi (diatur) valid JY + 10 angka", resi_std.is_valid("jy2281623672"))
for _p in ("JY", "JX", "JD", "JO", "JZ", "JJ"):
    check("Resi (diatur) awalan %s" % _p, resi_std.is_valid(_p + "1234567890"))
check("Resi (diatur) valid 13 + 8 angka", resi_std.is_valid("1353684258"))
check("Resi (diatur) JY pendek ditolak", not resi_std.is_valid("JY22816"))
check("Resi (diatur) huruf lain ditolak", not resi_std.is_valid("ABC1234567890") and not resi_std.is_valid("JA1234567890"))
check("Resi (diatur) 10 angka awalan 14 ditolak sebelum didaftarkan", not resi_std.is_valid("1453684258"))
check("Resi (diatur) 11/12 tidak dipakai", not resi_std.is_valid("1153684258") and not resi_std.is_valid("1253684258"))
check("Resi (diatur) alasan 'Nomor resi salah'", "Nomor resi salah" in resi_std.check("1453684258")[1])
check("Resi (diatur) 9 dan 11 angka ditolak", not resi_std.is_valid("135368425") and not resi_std.is_valid("13536842581"))
check("Saran awalan dari resi salah", resi_std.suggest_prefix("1453684258") == ("digits", "14") and
      resi_std.suggest_prefix("jq1234567890") == ("letters", "JQ") and resi_std.suggest_prefix("abc") is None)
_c14 = dict(STRICT, digits=["13", "14"])
check("Resi (diatur) awalan 14 diterima setelah ditambahkan", resi_std.is_valid("1453684258", _c14))
check("Pola WhatsApp (diatur): banyak resi", resi_std.find_all("a JY2401221925, JY2499891042 b 1353684258 1453684258 JQ1234567890") ==
      ["JY2401221925", "JY2499891042", "1353684258"])
resi_std.set_cfg({"mode": "free", "letters": STRICT["letters"], "digits": ["13"]})
check("Resi (bawaan) awalan apa pun diterima", resi_std.is_valid("1453684258") and resi_std.is_valid("JQ1234567890"))
check("Resi (bawaan) kosong ditolak, spasi dirapikan", not resi_std.is_valid("   ") and resi_std.normalize(" jy 123 ") == "JY123")
check("Pola WhatsApp (bawaan): banyak resi, awalan baru, telepon diabaikan",
      resi_std.find_all("JY2401221925\nJY2499891042 1453684258 telp 0812345678 +62 851-1968-1560") ==
      ["JY2401221925", "JY2499891042", "1453684258"])
check("Pola WhatsApp (bawaan): bukan bagian angka lebih panjang", resi_std.find_all("12345678901234") == [])
_cp = os.path.join(tempfile.mkdtemp(), "resi_format.json")
resi_std.save(dict(STRICT, digits=["13", "14"]), _cp)
check("Pengaturan resi disimpan dan dibaca ulang", resi_std.load(_cp)["digits"] == ["13", "14"] and resi_std.load(_cp)["mode"] == "strict")
open(_cp, "w").write("{rusak")
check("Berkas pengaturan resi rusak -> bawaan", resi_std.load(_cp) == resi_std.default_cfg())
resi_std.set_cfg(resi_std.default_cfg())
check("Mode bawaan = tidak mengenal awalan", resi_std.default_cfg()["mode"] == "free")
import keepalive
check("keepalive: aman di non-Windows / format waktu", keepalive.float_windows("x", True) in (0,) or os.name == "nt")

import tutorial_text
try:
    import tutorial
except ImportError:      # tkinter tidak ada (mis. Linux tanpa Tk): uji ini jalan di CI Windows
    tutorial = None
base = tutorial.DATA if tutorial else None
for lang in (("en", "zh") if tutorial else ()):
    d = tutorial_text.DATA[lang]
    same = True
    for k in ("retur", "pod", "print"):
        a, b = base[k], d[k]
        same &= [len(g[1]) for g in a["groups"]] == [len(g[1]) for g in b["groups"]]
        same &= len(a["notes"][1]) == len(b["notes"][1])
    same &= len(tutorial.TABLE_TIPS[1]) == len(tutorial_text.TIPS[lang][1])
    check("Tutorial %s: struktur sama dengan versi Indonesia" % lang, same)

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
