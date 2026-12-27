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


# ---------------------------------------------------------------- Menu 4: analisis foto POD + Uji Akurasi
import i18n
import m4_logic as M
import podvision as pv

_mk = {k for k in i18n.STR["id"] if k.startswith("m4_") or k == "tab_podretur"}
check("Menu 4: kunci terjemahan ada", len(_mk) >= 60, str(len(_mk)))
for _lg in ("en", "zh"):
    check("Menu 4: kunci %s sama dengan Indonesia" % _lg,
          _mk == {k for k in i18n.STR[_lg] if k.startswith("m4_") or k == "tab_podretur"})
    check("Menu 4: tidak ada teks kosong (%s)" % _lg, all(i18n.STR[_lg][k].strip() for k in _mk))
_save_lang = i18n.LANG
_fmt_ok = True
for _lg in ("id", "en", "zh"):
    i18n.LANG = _lg
    try:
        for _k, _a in (("m4_sum_head", (3, 4, "1,5")), ("m4_sum_cls", ("x", 1, 2, 3, 4, "5%")), ("m4_sum_need", (299,)),
                       ("m4_scan_ok", (1, 2, 3)), ("m4_progress", (1, 2, "x")), ("m4_confirm", (3,)),
                       ("m4_stopped", (1, 2)), ("m4_done", (5,)), ("m4_fatal", ("x",)), ("m4_export_ok", ("p",)),
                       ("m4_path", ("p",))):
            _fmt_ok &= bool(i18n.t(_k, *_a)) and "{" not in i18n.t(_k, *_a)
    except Exception as e:
        _fmt_ok = False
        print("format teks gagal:", _lg, e)
i18n.LANG = _save_lang
check("Menu 4: teks berparameter terisi benar di tiga bahasa", _fmt_ok)

check("Menu 4: nama folder -> label", M.dir_label("TOLAK") == M.TOLAK and M.dir_label("Tolakan 2") == M.TOLAK and
      M.dir_label("tidak_bisa_dihubungi") == M.TIDAK and M.dir_label("TIDAK BISA DIHUBUNGI") == M.TIDAK and
      M.dir_label("lain") is None)
check("Menu 4: penilaian", M.grade(M.TOLAK, M.TOLAK) == M.BENAR and M.grade(M.TOLAK, M.TIDAK) == M.SALAH and
      M.grade(M.TIDAK, "PERIKSA") == M.PERIKSA)
_S = M.summarize([dict(label=M.TOLAK, decision=M.TOLAK, grade=M.BENAR, secs=2.0),
                  dict(label=M.TIDAK, decision=M.TOLAK, grade=M.SALAH, secs=4.0),
                  dict(label=M.TIDAK, decision="", grade="", secs=0.0)])
check("Menu 4: ringkasan", _S["total"] == 3 and _S["done"] == 2 and _S["ok"] == 1 and _S["bad"] == 1 and
      abs(_S["avg"] - 3.0) < 1e-9 and _S["cls"][M.TIDAK]["ub"] is not None, str(_S))
check("Menu 4: batas atas 0 salah dari 299 ~ 1%", 0.0095 < pv.upper_bound(0, 299) < 0.0105, str(pv.upper_bound(0, 299)))
check("Menu 4: jumlah pekerja", M.worker_count(1, 8) == 1 and M.worker_count(2, 8) == 2 and M.worker_count(3, 8) == 4 and
      M.worker_count(3, 2) == 2 and M.worker_count(2, 1) == 1)

_av, _why = pv.available()
print("pembaca foto:", _av, _why, flush=True)
check("Menu 4: OpenCV dan NumPy terpasang", pv.LIB_ERR is None, str(pv.LIB_ERR))
check("Menu 4: aset pendeteksi wajah ada", os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", pv.CASCADE_FILE)))
if pv.LIB_ERR is None:
    _fd = pv._face_detector()
    check("Menu 4: pendeteksi wajah OpenCV termuat", _fd["kind"] == "cv2", str(_fd["kind"]))
    try:
        from skimage import data as _skd
        import cv2 as _cv
        _astro = _cv.cvtColor(_skd.astronaut(), _cv.COLOR_RGB2BGR)
        _p = pv._person(_astro, [])
        check("Menu 4: wajah pada foto contoh dikenali", _p["face"] >= 1 or _p["skin"] > 0.06, str(_p))
    except ImportError:
        print("lewati uji wajah (scikit-image tidak terpasang)")

if pv.LIB_ERR is None:
    # pv-1.3: fungsi bantu baru pada lapis pemeriksa coretan kiri (diuji dengan gambar tiruan, tanpa Tesseract)
    import numpy as _np
    import cv2 as _cv3
    _rng = _np.random.RandomState(7)
    _g = (_np.full((400, 600), 20, _np.uint8) + _rng.randint(0, 4, (400, 600)).astype(_np.uint8))
    _g[:, 200:] += 20   # tepi panel: latar kiri gelap, kanan lebih terang, setinggi panel
    _e = pv._left_edge_soft(_g, 150, 260, 0, 400)
    check("Menu 4: tepi kolase halus terdeteksi", _e is not None and 195 < _e < 240, str(_e))
    _g2 = (_np.full((400, 600), 20, _np.uint8) + _rng.randint(0, 4, (400, 600)).astype(_np.uint8))
    _g2[100:180, 200:] += 20   # hanya setinggi satu gelembung (balasan): BUKAN tepi panel
    check("Menu 4: gelembung pendek bukan tepi panel", pv._left_edge_soft(_g2, 150, 260, 0, 400) is None)
    check("Menu 4: latar rata bukan tepi panel", pv._left_edge_soft(_g2[:, :190], 20, 150, 0, 400) is None)
    check("Menu 4: 'etik pesan' dikenali sebagai bilah", pv._barlike("etik pesan") and pv._barlike("tik pesan") and pv._barlike("Ketik pesan"))
    check("Menu 4: balasan biasa bukan bilah", not pv._barlike("iya benar om") and not pv._barlike("Retur") and not pv._barlike("tolak"))
    _im = _np.full((300, 300, 3), 90, _np.uint8)
    _im[150:, :] = 245   # kotak bilah (putih) mulai y=150
    _pt = pv._pill_top(_im, dict(x0=100, x1=200, y0=200), 20.0)
    check("Menu 4: tepi atas kotak bilah terukur", _pt is not None and 146 <= _pt <= 152, str(_pt))
    # gambar 1000x1000: batas "komponen kecil" = 5% sisi terpanjang = 50 px
    _ic = _np.full((1000, 1000, 3), 235, _np.uint8)
    _cv3.circle(_ic, (500, 500), 20, (150, 150, 230), 3)   # cincin merah muda pucat (BGR) seukuran ikon "gagal terkirim"
    _n1 = int((pv._grad(_ic)[440:560, 440:560] > 40).sum())
    check("Menu 4: ikon merah pucat kecil tidak jadi coretan", _n1 == 0, str(_n1))
    _bl = _np.full((1000, 1000, 3), 235, _np.uint8)
    _bl[300:600, 300:600] = (150, 150, 230)   # blok merah muda BESAR (misal foto): tepinya tetap terhitung
    _n2 = int((pv._grad(_bl) > 40).sum())
    check("Menu 4: blok merah muda besar tetap terhitung", _n2 > 0, str(_n2))
    _tx = _np.full((1000, 1000, 3), 235, _np.uint8)
    _cv3.putText(_tx, "iya", (300, 500), _cv3.FONT_HERSHEY_SIMPLEX, 2.0, (20, 20, 20), 4)
    _n3 = int((pv._grad(_tx) > 40).sum())
    check("Menu 4: tulisan hitam tetap terhitung", _n3 > 0, str(_n3))

if _av:
    import cv2 as _cv
    import queue as _queue
    import threading as _th
    import openpyxl as _ox
    _root = tempfile.mkdtemp()
    for _sub in ("TOLAK", "TIDAK_BISA_DIHUBUNGI"):
        os.makedirs(os.path.join(_root, _sub))
    for _i in range(2):
        _cv.imwrite(os.path.join(_root, "TOLAK", "t%d.png" % _i), pv._synthetic_chat(True))
        _cv.imwrite(os.path.join(_root, "TIDAK_BISA_DIHUBUNGI", "n%d.png" % _i), pv._synthetic_chat(False))
    _cv.imwrite(os.path.join(_root, "TIDAK_BISA_DIHUBUNGI", "kosong.png"), 255 * __import__("numpy").ones((600, 400, 3), "uint8"))
    open(os.path.join(_root, "TOLAK", "rusak.jpg"), "wb").write(b"ini bukan gambar")
    _items, _info = M.scan(_root)
    for _n, _it in enumerate(_items, 1):
        _it["n"] = _n
    check("Menu 4: scan menemukan 3 TOLAK dan 3 TIDAK", _info["counts"] == {M.TOLAK: 3, M.TIDAK: 3}, str(_info["counts"]))
    _db = core.DB(os.path.join(tempfile.mkdtemp(), "m4.db"))
    M.ensure_table(_db)
    _q, _stop = _queue.Queue(), _th.Event()
    _t0 = time.time()
    M.run_batch(_items, _db, 2, _stop, _q)
    _msgs = []
    while not _q.empty():
        _msgs.append(_q.get_nowait())
    check("Menu 4: antrean berakhir dengan 'end'", _msgs and _msgs[-1][0] == "end", str(_msgs[-1:]))
    _by = {it["name"]: it for it in _items}
    check("Menu 4: foto tiruan dengan balasan = TOLAK/BENAR",
          all(_by["t%d.png" % i]["decision"] == M.TOLAK and _by["t%d.png" % i]["grade"] == M.BENAR for i in range(2)),
          str([(_by["t%d.png" % i]["decision"], _by["t%d.png" % i]["evidence"]) for i in range(2)]))
    check("Menu 4: foto tiruan tanpa balasan = TIDAK/BENAR",
          all(_by["n%d.png" % i]["decision"] == M.TIDAK and _by["n%d.png" % i]["grade"] == M.BENAR for i in range(2)),
          str([(_by["n%d.png" % i]["decision"], _by["n%d.png" % i]["evidence"]) for i in range(2)]))
    check("Menu 4: foto kosong tidak ditebak (PERIKSA)", _by["kosong.png"]["decision"] == "PERIKSA" and
          _by["kosong.png"]["grade"] == M.PERIKSA, str(_by["kosong.png"]["decision"]))
    check("Menu 4: berkas rusak = PERIKSA/gagal-baca", _by["rusak.jpg"]["decision"] == "PERIKSA" and
          _by["rusak.jpg"]["evidence"] == "gagal-baca", str((_by["rusak.jpg"]["decision"], _by["rusak.jpg"]["evidence"])))
    _S = M.summarize(_items)
    check("Menu 4: ringkasan 6 foto (4 benar, 0 salah, 2 periksa)", (_S["total"], _S["ok"], _S["bad"], _S["chk"]) == (6, 4, 0, 2),
          str((_S["total"], _S["ok"], _S["bad"], _S["chk"])))
    print("waktu uji 6 foto tiruan: %.1f detik" % (time.time() - _t0), flush=True)
    # hasil tersimpan: pemindaian ulang langsung terisi tanpa analisis
    _items2, _ = M.scan(_root)
    check("Menu 4: hasil lama dibaca dari database", M.load_cached(_db, _items2) == 6 and all(i["decision"] for i in _items2))
    _q2 = _queue.Queue(); _t1 = time.time()
    M.run_batch(_items2, _db, 2, _th.Event(), _q2)
    check("Menu 4: uji ulang tidak menganalisis lagi", time.time() - _t1 < 3.0, "%.2fs" % (time.time() - _t1))
    # berkas berubah -> hasil lama tidak dipakai
    _p = os.path.join(_root, "TOLAK", "t0.png")
    _cv.imwrite(_p, pv._synthetic_chat(False))
    _items3, _ = M.scan(_root)
    check("Menu 4: berkas yang diubah dianalisis ulang", M.load_cached(_db, _items3) == 5)
    # hentikan
    _items4, _ = M.scan(_root)
    _ev = _th.Event(); _ev.set(); _q4 = _queue.Queue()
    M.run_batch(_items4, _db, 1, _ev, _q4)
    check("Menu 4: tombol hentikan -> tidak ada foto baru dianalisis", not any(i["decision"] for i in _items4))
    # laporan Excel
    _out = tempfile.mkdtemp()
    _xp = M.export_xlsx(_items, M.summarize(_items), _out, _root)
    _wb = _ox.load_workbook(_xp)
    check("Menu 4: laporan Excel punya 3 sheet", _wb.sheetnames == ["Ringkasan", "Detail", "Perlu Dicek"], str(_wb.sheetnames))
    check("Menu 4: laporan Detail 6 baris + judul", _wb["Detail"].max_row == 7, str(_wb["Detail"].max_row))
    check("Menu 4: laporan Perlu Dicek memuat 2 foto", _wb["Perlu Dicek"].max_row == 3, str(_wb["Perlu Dicek"].max_row))
    check("Menu 4: lebar kolom Berkas diatur", (_wb["Detail"].column_dimensions["B"].width or 0) >= 10)
    ok, rep = pv.selftest()
    print("\n".join(rep), flush=True)
    check("Menu 4: uji komponen (selftest) lolos", ok)
else:
    print("LEWATI uji mesin foto: komponen belum lengkap di komputer ini (%s)" % _why, flush=True)

# ---------------------------------------------------------------- Menu 4 Tahap 2: Daftar Resi (aturan resi 4 keadaan, Excel, manual)
import re as _re2
import resi as R2
import m4_list as L2
R2.set_cfg(R2.default_cfg())
_cases = [("JY2281623672", "valid"), ("jy2281623672", "valid"), ("1328162367", "valid"), ("*JY2281623672*", "valid"),
          ("JY22816236", "tidak_lengkap"), ("JY228162367", "tidak_lengkap"), ("132816236", "tidak_lengkap"),
          ("J2281623672", "tidak_lengkap"), ("JY22816236721", "tidak_valid"), ("JYX2281623672", "tidak_valid"),
          ("0812345678", "tidak_valid"), ("081234567890", "tidak_valid"), ("6281234567890", "tidak_valid"),
          ("JY2281?23672", "tidak_terbaca"), ("JY2281623672?", "tidak_terbaca"), ("JY-2281623672", "tidak_terbaca"),
          ("JY22816236O2", "tidak_terbaca"), ("13281623O7", "tidak_terbaca"), ("J02281623672", "tidak_terbaca"),
          ("2026-12-19", None), ("12.500.000", None), ("No", None), ("Resi", None), ("12", None), ("1328162", None),
          ("POD2026", None), ("", None)]
_bad = [(tok, st, R2.state_of(tok) or None) for tok, st in _cases if (R2.state_of(tok) or None) != st]
check("Tahap 2: klasifikasi resi (%d kasus)" % len(_cases), not _bad, str(_bad))
check("Tahap 2: saran perbaikan hanya usulan", R2.classify("JY22816236O2")["suggest"] == "JY2281623602" and
      R2.classify("JY-2281623672")["suggest"] == "JY2281623672" and R2.classify("JY228162367?")["suggest"] == "")
_r = R2.parse_text("JY2281623672\nJY2281623673, JY2281623674;JY2281623675\tJY2281623676 \"JY2281623677\" 'JY2281623678'")
check("Tahap 2: tujuh pemisah (Enter, spasi, koma, titik koma, tab, tanda petik)",
      [e["resi"] for e in _r["items"]] == ["JY22816236%02d" % i for i in range(72, 79)], str(len(_r["items"])))
_r = R2.parse_text("JY2281623672 JY2281623672 jy2281623672\nJY2281623672")
check("Tahap 2: ganda dibuang, satu tersisa", len(_r["items"]) == 1 and _r["dups"] == 3 and _r["items"][0]["n"] == 4)
check("Tahap 2: dua resi menyatu dipecah", [e["resi"] for e in R2.parse_text("JY2281623672JY2281623673")["items"]] ==
      ["JY2281623672", "JY2281623673"])
check("Tahap 2: 11 angka tidak dipecah", [e["state"] for e in R2.parse_text("JY22816236721")["items"]] == ["tidak_valid"])
check("Tahap 2: awalan terpisah spasi disambung hanya bila terdaftar",
      [e["resi"] for e in R2.parse_text("JY 2281623672")["items"]] == ["JY2281623672"] and
      [e["resi"] for e in R2.parse_text("No 1328162367")["items"]] == ["1328162367"])
check("Tahap 2: daftar bernomor dan kalimat", [e["resi"] for e in R2.parse_text("1. JY2281623672\n2. 1328162367\nResi: JY2281623673, ya")["items"]] ==
      ["JY2281623672", "1328162367", "JY2281623673"])
_big = R2.parse_text("\n".join("JY%010d" % (2281000000 + i) for i in range(1000)))
check("Tahap 2: 1.000 resi terbaca", len(_big["items"]) == 1000 and R2.count_states(_big["items"])["valid"] == 1000)
R2.set_cfg({"mode": R2.MODE_STRICT, "letters": ["JY"], "digits": ["13"]})
check("Tahap 2: mode awalan diatur -> awalan lain tidak valid",
      R2.classify("JZ2281623672")["code"] == "prefix_letters" and R2.classify("1428162367")["code"] == "prefix_digits" and
      R2.state_of("JY2281623672") == "valid")
R2.set_cfg(R2.default_cfg())
check("Tahap 2: semua resi valid juga lolos aturan lama (check/find_all)",
      all(R2.check(e["resi"])[0] and R2.find_all(e["resi"]) == [e["resi"]] for e in _big["items"][:50]))
# berkas
import openpyxl as _ox2
_dd = tempfile.mkdtemp()
_wb2 = _ox2.Workbook(); _ws2 = _wb2.active
_ws2.append(["Resi", "Nama", "No"])
for _i, _v in enumerate(["JY2281623672", 1328162367, 1328162368.0, "JY2281623672", "JY22816236", "JY 2281623673"], 1):
    _ws2.append([_v, "Budi", _i])
_xp2 = os.path.join(_dd, "r.xlsx"); _wb2.save(_xp2)
_rf = R2.read_resi_file(_xp2)
check("Tahap 2: Excel: hanya kolom A dibaca, angka dan spasi dirapikan",
      _rf["column"] == "A" and not _rf["others"] and [e["resi"] for e in _rf["items"]] ==
      ["JY2281623672", "1328162367", "1328162368", "JY22816236", "JY2281623673"] and _rf["dups"] == 1, str(_rf["column"]))
# ---- Aturan 25 Des: hanya kolom A; A1 resi -> mulai A1; A1 judul -> mulai A2 ----
_wa = _ox2.Workbook(); _wsa = _wa.active
_wsa.append(["JY2281623672", "Telepon tidak diangkat atau non-aktif", "JY9999999999"])   # A1 = resi
_wsa.append(["JY2281623673", "Menolak pembayaran DFOD / COD", "JY8888888888"])
_wsa.append([None, None, "JY7777777777"])
_pa = os.path.join(_dd, "a1resi.xlsx"); _wa.save(_pa)
_wh = _ox2.Workbook(); _wsh = _wh.active
_wsh.append(["No. Waybill", "Alasan", "JY9999999999"])      # A1 = judul
_wsh.append(["JY2281623672", "Telepon tidak diangkat atau non-aktif", "JY8888888888"])
_wsh.append(["JY2281623673", "Menolak pembayaran DFOD / COD", None])
_ph = os.path.join(_dd, "a1judul.xlsx"); _wh.save(_ph)
check("Kolom A: Registrasi Retur A1 resi -> baris 1 ikut, alasan kolom B terbaca",
      [(r["awb"], r["reason"]) for r in core.read_excel(_pa)] ==
      [("JY2281623672", "Telepon tidak diangkat atau non-aktif"), ("JY2281623673", "Menolak pembayaran DFOD / COD")])
check("Kolom A: Registrasi Retur A1 judul -> mulai A2",
      [r["awb"] for r in core.read_excel(_ph)] == ["JY2281623672", "JY2281623673"])
check("Kolom A: POD/Print A1 resi -> mulai A1, kolom lain diabaikan",
      [r["resi"] for r in R2.read_pod_excel(_pa)] == ["JY2281623672", "JY2281623673"])
check("Kolom A: POD/Print A1 judul -> mulai A2, kolom lain diabaikan",
      [r["resi"] for r in R2.read_pod_excel(_ph)] == ["JY2281623672", "JY2281623673"])
_ra = R2.read_resi_file(_pa); _rh = R2.read_resi_file(_ph)
check("Kolom A: Menu 4 A1 resi -> mulai A1",
      [e["resi"] for e in _ra["items"]] == ["JY2281623672", "JY2281623673"] and _ra["column"] == "A" and not _ra["others"])
check("Kolom A: Menu 4 A1 judul -> mulai A2",
      [e["resi"] for e in _rh["items"]] == ["JY2281623672", "JY2281623673"] and _rh["column"] == "A")
_cc = os.path.join(_dd, "c2.csv"); open(_cc, "w", encoding="utf-8").write("JY2281623672,JY9999999999\nJY2281623673,x\n")
check("Kolom A: CSV A1 resi -> mulai A1, kolom B diabaikan",
      [e["resi"] for e in R2.read_resi_file(_cc)["items"]] == ["JY2281623672", "JY2281623673"])
check("Kolom A: cell_is_resi membedakan judul dan resi",
      all(R2.cell_is_resi(x) for x in ("JY2281623672", "JY22816236", 1328162367, "JY 2281623672"))
      and not any(R2.cell_is_resi(x) for x in ("No. Waybill", "AWB", "Resi", "Nomor Resi", None, "")))
# ---- v0.20.2: favorit alasan retur dan alamat web JMS
import jmsurl as _ju2
_fp2 = os.path.join(_dd, "fav.json")
_fv2 = reasons.Favs(path=_fp2)
for _x in ("B", "C", "A"):
    _fv2.toggle(_x)
_fv2.move("A", -1)
check("Favorit alasan: urutan klik dan pindah atas/bawah, tersimpan", _fv2.get() == ["B", "A", "C"] and reasons.load(_fp2)["favorites"] == ["B", "A", "C"])
_fv2.toggle("B")
check("Favorit alasan: toggle kedua melepas", reasons.load(_fp2)["favorites"] == ["A", "C"])
_jp = os.path.join(_dd, "jms.json")
check("Alamat JMS: bawaan bila belum disimpan", _ju2.load(_jp) == {"reg": _ju2.DEFAULT_REG, "print": _ju2.DEFAULT_PRINT})
_ju2.save({"reg": "https://baru.example.id/a/b", "print": "https://baru.example.id/c?x=1"}, _jp)
check("Alamat JMS: tersimpan dan terbaca", _ju2.load(_jp)["reg"] == "https://baru.example.id/a/b" and _ju2.load(_jp)["print"].endswith("?x=1"))
check("Alamat JMS: validasi",
      not _ju2.check("")[0] and not _ju2.check("http://jms.jntexpress.id/a")[0] and not _ju2.check("https://a b.id")[0]
      and _ju2.check("https://jms.jntexpress.id/a")[2] and not _ju2.check("https://lain.id/a")[2] and _ju2.check("https://lain.id/a")[0])
open(_jp, "w").write('{"reg": "bukan alamat", "print": ""}')
check("Alamat JMS: isi rusak diabaikan, kembali ke bawaan", _ju2.load(_jp)["reg"] == _ju2.DEFAULT_REG and _ju2.load(_jp)["print"] == _ju2.DEFAULT_PRINT)
check("Alamat JMS: halaman Management Retur dikenali", _ju2.is_print_page(_ju2.DEFAULT_PRINT) and not _ju2.is_print_page(_ju2.DEFAULT_REG))
_cp = os.path.join(_dd, "c.csv"); open(_cp, "w", encoding="utf-8").write("Resi;Nama\nJY2281623672;A\nJY2281623673;B\n")
check("Tahap 2: CSV titik koma", len(R2.read_resi_file(_cp)["items"]) == 2)
_tp = os.path.join(_dd, "t.txt"); open(_tp, "w", encoding="utf-8").write("JY2281623672\r\nJY2281623673\r\n")
check("Tahap 2: TXT", len(R2.read_resi_file(_tp)["items"]) == 2)
_xl = os.path.join(_dd, "old.xls"); open(_xl, "wb").write(b"x")
try:
    R2.read_resi_file(_xl); _xls_ok = False
except ValueError as _e2:
    _xls_ok = str(_e2) == "xls"
check("Tahap 2: .xls lama ditolak dengan sandi 'xls'", _xls_ok)
# daftar tersimpan dan riwayat pusat
_db2 = core.DB(os.path.join(tempfile.mkdtemp(), "m4l.db"))
_A = L2.ActiveList(_db2)
_A.create("Uji", R2.parse_text("JY2281623672 JY2281623673 JY22816236 JY2281?23672 081234567890"), L2.SRC_MANUAL)
_S = _A.summary()
check("Tahap 2: ringkasan daftar", (_S["total"], _S["valid"], _S["tidak_valid"], _S["tidak_lengkap"], _S["tidak_terbaca"]) == (5, 2, 1, 1, 1), str(_S))
_ad = _A.add_text("JY2281623673, JY2281623680\n1328162367")
check("Tahap 2: tambah ke daftar (2 baru, 1 sudah ada)", (_ad["added"], _ad["existed"]) == (2, 1))
_db2.set("JY2281623672", 1, "x", core.BERHASIL, "")
_db2.set("1328162367", 2, "x", core.BELUM, "")
_A.refresh()
check("Tahap 2: yang BERHASIL dilewati, BELUM bukan riwayat",
      _A.is_done("JY2281623672") and "1328162367" not in _A.hist and "1328162367" in _A.ready() and "JY2281623672" not in _A.ready(), str(_A.ready()))
_ed = _A.edit("JY22816236", "JY2281623690")
check("Tahap 2: ubah resi (tetap di posisi, jadi valid)", _ed["ok"] and [i["resi"] for i in _A.items].index("JY2281623690") == 2)
_ed = _A.edit("JY2281?23672", "JY2281623673")
check("Tahap 2: ubah jadi resi yang sudah ada -> digabung", _ed["ok"] and _ed["merged"])
check("Tahap 2: buang yang bermasalah", _A.remove_problems() == 1 and _A.summary()["problems"] == 0)
check("Tahap 2: hapus terpilih", _A.remove(["JY2281623673", "TIDAKADA"]) == 1)
_lid2 = L2.create_list(_db2, "", R2.parse_text("1328162368 1328162369")["items"], L2.SRC_EXCEL)
_ls = L2.all_lists(_db2)
check("Tahap 2: daftar tersimpan (2 daftar, nama bawaan Excel)", len(_ls) == 2 and any(x["nama"].startswith("Excel ") for x in _ls), str(_ls))
_B = L2.ActiveList(_db2, _lid2)
R2.set_cfg({"mode": R2.MODE_STRICT, "letters": ["JY"], "digits": ["12"]}); _B.refresh()
_strict_bad = all(i["state"] == "tidak_valid" for i in _B.items)
R2.set_cfg(R2.default_cfg()); _B.refresh()
check("Tahap 2: aturan Format Resi yang berubah langsung berlaku pada daftar tersimpan",
      _strict_bad and all(i["state"] == "valid" for i in _B.items))
check("Tahap 2: ganti nama dan hapus daftar", _B.rename("B baru") and L2.list_info(_db2, _lid2)["nama"] == "B baru" and
      (_B.delete() or True) and L2.list_info(_db2, _lid2) is None and len(L2.all_lists(_db2)) == 1)
_xo = L2.export_xlsx(_A.items, _A.hist, tempfile.mkdtemp(), _A.name)
_wbx = _ox2.load_workbook(_xo)
check("Tahap 2: ekspor daftar Excel (2 lembar)", _wbx.sheetnames == ["Ringkasan", "Daftar"] and _wbx["Daftar"].max_row == len(_A.items) + 1)
# terjemahan
_pre = ("m4l_", "m4w_", "m4s_")
_nk = [k for k in i18n.STR["id"] if k.startswith(_pre)]
check("Tahap 2: kunci terjemahan Daftar Resi ada (%d)" % len(_nk), len(_nk) >= 100)
_miss = [(lg, k) for lg in ("en", "zh") for k in _nk if not i18n.STR[lg].get(k, "").strip()]
check("Tahap 2: tiga bahasa lengkap", not _miss, str(_miss[:5]))
_ph = [k for k in _nk if len({len(_re2.findall(r"%[sd]", i18n.STR[lg][k])) for lg in ("id", "en", "zh")}) != 1]
check("Tahap 2: jumlah %-penampung sama di tiga bahasa", not _ph, str(_ph))
check("Tahap 2: setiap kode alasan resi punya terjemahan", all("m4w_" + c in i18n.STR["id"] for c in R2.WHY_ID if c != "ok"))
check("Tahap 2: keadaan resi punya label", all("m4l_s_" + st in i18n.STR["id"] for st in R2.STATES))

# ---------------------------------------------------------------- Menu 4 Tahap 2: Proses dari folder foto (m4_run)
import queue as _q5
import sqlite3
import threading as _th5
import m4_run as RUN
# Aturan 24 Des: foto tanpa balasan (TIDAK) otomatis didaftarkan "Penerima Tidak Dapat Dihubungi"; hanya PERIKSA (ragu) menunggu admin.
check("Aturan baru: AUTO_TIDAK menyala secara bawaan", RUN.AUTO_TIDAK is True)
check("Aturan baru: TOLAK -> SIAP 'Penerima Menolak Menerima Paket'", RUN.decide(pv.TOLAK) == (RUN.SIAP, "Penerima Menolak Menerima Paket"))
check("Aturan baru: TIDAK -> SIAP 'Penerima Tidak Dapat Dihubungi'", RUN.decide(pv.TIDAK) == (RUN.SIAP, "Penerima Tidak Dapat Dihubungi"))
check("Aturan baru: foto ragu (PERIKSA) tetap ke Daftar Periksa tanpa alasan", RUN.decide(pv.PERIKSA) == (RUN.PERIKSA, ""))
RUN.AUTO_TIDAK = False  # bagian uji di bawah memakai kasus TIDAK sebagai "menunggu admin" (saklar dimatikan)

_db5 = core.DB(os.path.join(tempfile.mkdtemp(), "run.db"))
_f5 = tempfile.mkdtemp()
_R = ["JY2281623672", "JY2281623673", "JY2281623674", "JY2281623675", "JY2281623676", "JY2281623677"]
for _rr, _ext in ((_R[0], ".jpg"), (_R[1], ".jpeg"), (_R[2], ".jpg"), (_R[4], ".jpg"), (_R[5], ".jpg")):
    open(os.path.join(_f5, _rr + _ext), "wb").write(b"foto-" + _rr.encode() + b"x" * 50)
open(os.path.join(_f5, _R[2] + ".jpeg"), "wb").write(b"jpeg-kedua")
_it5 = RUN.plan(_db5, _R, _f5)
_by5 = {i["awb"]: i for i in _it5}
check("Proses: rencana 6 resi menurut urutan daftar", [i["awb"] for i in _it5] == _R and [i["urut"] for i in _it5] == [1, 2, 3, 4, 5, 6])
check("Proses: foto .jpg diutamakan, .jpeg dipakai bila .jpg tidak ada",
      _by5[_R[0]]["photo"].endswith(_R[0] + ".jpg") and _by5[_R[1]]["photo"].endswith(_R[1] + ".jpeg") and
      _by5[_R[2]]["photo"].endswith(_R[2] + ".jpg"))
check("Proses: tanpa foto = FOTO TIDAK DITEMUKAN (m4_proses dan tabel pusat)",
      _by5[_R[3]]["state"] == RUN.FOTO_HILANG and _db5.get(_R[3])[0] == core.FOTO_HILANG and
      "tidak ditemukan" in _db5.get(_R[3])[1], str(_db5.get(_R[3])))
check("Proses: foto ada = keadaan BARU", all(_by5[r]["state"] == RUN.BARU for r in (_R[0], _R[1], _R[2], _R[4], _R[5])))
_sm = RUN.summary(_it5)
check("Proses: ringkasan rencana", (_sm["total"], _sm["to_analyse"], _sm[RUN.FOTO_HILANG], _sm["to_run"]) == (6, 5, 1, 0), str(_sm))
# rencana harus benar-benar tersimpan (bukan hanya terlihat di sambungan yang sama): baca lewat sambungan kedua
_p5 = _db5.c.execute("PRAGMA database_list").fetchone()[2]
_c5b = sqlite3.connect(_p5, timeout=5)
_n5 = _c5b.execute("SELECT COUNT(*) FROM m4_proses").fetchone()[0]
_a5 = _c5b.execute("SELECT status FROM awb WHERE awb=?", (_R[3],)).fetchone()
_c5b.close()
check("Proses: rencana tersimpan permanen (terlihat dari sambungan kedua)", _n5 == 6 and _a5 and _a5[0] == core.FOTO_HILANG, str((_n5, _a5)))


# Kesalahan nyata yang ditemukan CI Windows: di aplikasi asli tidak ada yang membuat tabel m4_proses (uji lama membuatnya
# sendiri sehingga tidak ketahuan). Sekarang setiap pintu masuk modul membuatnya sendiri; uji di bawah memakai basis data
# BARU tanpa memanggil ensure_table.
def _has_tbl(db_):
    return db_.c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='m4_proses'").fetchone() is not None


def _fresh_db():
    return core.DB(os.path.join(tempfile.mkdtemp(), "baru.db"))


_fd = _fresh_db()
check("Proses: basis data baru memang belum punya tabel m4_proses", not _has_tbl(_fd))
_fr_ok = {}
for _nm, _fn in (("plan", lambda d: RUN.plan(d, ["JY2281623690"], _f5)),
                 ("plan tanpa folder", lambda d: RUN.plan(d, ["JY2281623690"], "")),
                 ("load_rows", lambda d: RUN.load_rows(d)),
                 ("save_row", lambda d: RUN.save_row(d, RUN._blank("JY2281623690", 1))),
                 ("delete_rows", lambda d: RUN.delete_rows(d, ["JY2281623690"])),
                 ("accuracy", lambda d: RUN.accuracy(d))):
    _d1 = _fresh_db()
    try:
        _fn(_d1)
        _fr_ok[_nm] = _has_tbl(_d1)
    except Exception as _e1:
        _fr_ok[_nm] = "GALAT %r" % (_e1,)
check("Proses: setiap pintu masuk modul membuat tabel m4_proses sendiri", all(v is True for v in _fr_ok.values()), str(_fr_ok))
_d2 = _fresh_db()
RUN.ensure_table(_d2)
RUN.ensure_table(_d2)
check("Proses: ensure_table aman dipanggil berulang", _has_tbl(_d2) and getattr(_d2, "_m4_proses_ok", False))

_calls5 = []


def _fake_an(path, cancel, resi):
    _calls5.append((os.path.basename(path), resi))
    n = resi[-2:]
    if n == "72":
        return {"decision": pv.TOLAK, "evidence": "balasan-kiri", "secs": 1.5, "panels": 2}
    if n == "73":
        return {"decision": pv.TIDAK, "evidence": "tanpa-balasan", "secs": 2.0}
    if n == "74":
        return {"decision": pv.PERIKSA, "evidence": "kolase", "secs": 0.5}
    if n == "76":
        raise RuntimeError("berkas rusak")
    return {"decision": pv.TIDAK, "evidence": "tanpa-balasan", "secs": 1.0}


_o5, _s5 = _q5.Queue(), _th5.Event()
RUN.analyse_items(_it5, _db5, 2, _s5, _o5, analyse=_fake_an)
_m5 = []
while not _o5.empty():
    _m5.append(_o5.get_nowait())
check("Proses: antrean analisis: 5 foto lalu 'end'", [m[0] for m in _m5].count("item") == 5 and _m5[-1][0] == "end", str([m[0] for m in _m5]))
check("Proses: resi dari daftar diteruskan ke mesin foto", sorted(_calls5) == sorted(
      [(_R[0] + ".jpg", _R[0]), (_R[1] + ".jpeg", _R[1]), (_R[2] + ".jpg", _R[2]), (_R[4] + ".jpg", _R[4]), (_R[5] + ".jpg", _R[5])]), str(_calls5))
check("Proses: TOLAK -> SIAP dengan alasan 'Penerima Menolak Menerima Paket'",
      _by5[_R[0]]["state"] == RUN.SIAP and _by5[_R[0]]["reason"] == "Penerima Menolak Menerima Paket" and _by5[_R[0]]["by_admin"] == 0)
check("Proses (saklar AUTO_TIDAK mati): TIDAK menunggu admin, usulan tersedia",
      RUN.AUTO_TIDAK is False and _by5[_R[1]]["state"] == RUN.PERIKSA and _by5[_R[1]]["reason"] == "" and
      RUN.suggestion(pv.TIDAK) == "Penerima Tidak Dapat Dihubungi" and RUN.suggestion(pv.TOLAK) == "")
check("Proses: PERIKSA menunggu admin", _by5[_R[2]]["state"] == RUN.PERIKSA)
check("Proses: foto yang gagal dibaca = PERIKSA/gagal-baca, proses lain jalan terus",
      _by5[_R[4]]["state"] == RUN.PERIKSA and _by5[_R[4]]["evidence"] == "gagal-baca" and "RuntimeError" in _by5[_R[4]]["detail"],
      str((_by5[_R[4]]["state"], _by5[_R[4]]["evidence"], _by5[_R[4]]["detail"])))
_rw = RUN.load_rows(_db5)
check("Proses: hasil analisis tersimpan di m4_proses", _rw[_R[0]]["decision"] == pv.TOLAK and _rw[_R[0]]["ver"] and
      _rw[_R[0]]["secs"] == 1.5 and _rw[_R[0]]["size"] > 0)
check("Proses: tabel pusat BELUM disentuh oleh analisis", _db5.get(_R[0]) is None)
# rencana ulang: hasil segar dibawa, galat dianalisis ulang
_it5b = RUN.plan(_db5, _R, _f5)
_by5b = {i["awb"]: i for i in _it5b}
check("Proses: rencana ulang membawa hasil analisis (tanpa analisis ulang)",
      [_by5b[r]["state"] for r in (_R[0], _R[1], _R[2])] == [RUN.SIAP, RUN.PERIKSA, RUN.PERIKSA] and
      _by5b[_R[0]]["decision"] == pv.TOLAK and _by5b[_R[0]]["reason"] == "Penerima Menolak Menerima Paket")
check("Proses: foto yang gagal dibaca dianalisis ulang pada rencana berikutnya", _by5b[_R[4]]["state"] == RUN.BARU)
# foto diganti isinya -> dianalisis ulang
open(os.path.join(_f5, _R[0] + ".jpg"), "wb").write(b"isi-baru-lebih-panjang" * 10)
_it5c = RUN.plan(_db5, _R, _f5)
check("Proses: foto yang berubah dianalisis ulang", {i["awb"]: i for i in _it5c}[_R[0]]["state"] == RUN.BARU)
# versi mesin berubah -> hasil lama tidak dipakai
RUN.analyse_items(_it5c, _db5, 1, _th5.Event(), _q5.Queue(), analyse=_fake_an)
_ev0 = pv.ENGINE_VER
pv.ENGINE_VER = "pv-lain"
_it5d = RUN.plan(_db5, _R, _f5)
pv.ENGINE_VER = _ev0
check("Proses: versi mesin berubah -> hasil lama tidak dipakai", all(i["state"] == RUN.BARU for i in _it5d if i["photo"] and i["awb"] != _R[3]),
      str([i["state"] for i in _it5d]))
_it5e = RUN.plan(_db5, _R, _f5)
RUN.analyse_items(_it5e, _db5, 2, _th5.Event(), _q5.Queue(), analyse=_fake_an)
_by5 = {i["awb"]: i for i in _it5e}
# resi yang sudah BERHASIL di tabel pusat tidak dianalisis dan tidak didaftar lagi
_db5.set(_R[5], 6, "x", core.BERHASIL, "dari menu lain")
_n_before = len(_calls5)
_it5h = RUN.plan(_db5, _R, _f5)
_oh = _q5.Queue()
RUN.analyse_items(_it5h, _db5, 2, _th5.Event(), _oh, analyse=_fake_an)
check("Proses: resi yang sudah BERHASIL (menu lain) = BERHASIL, tidak dianalisis lagi",
      {i["awb"]: i for i in _it5h}[_R[5]]["state"] == RUN.BERHASIL and "sebelumnya" in {i["awb"]: i for i in _it5h}[_R[5]]["note"] and
      not any(c[1] == _R[5] for c in _calls5[_n_before:]), str(_calls5[_n_before:]))
_db5.set(_R[5], 6, "", core.BELUM, "")
# folder salah / flashdisk dicabut: pilihan admin dan bukti TIDAK hilang
_it5i = RUN.plan(_db5, _R, _f5)
RUN.analyse_items(_it5i, _db5, 2, _th5.Event(), _q5.Queue(), analyse=_fake_an)
RUN.admin_set_reason(_db5, _R[1], "Penerima Tidak Dapat Dihubungi")
_ac0 = RUN.accuracy(_db5)
_it5j = RUN.plan(_db5, _R, os.path.join(_f5, "folder-yang-tidak-ada"))
_bj = {i["awb"]: i for i in _it5j}
check("Proses: folder tidak ada -> semua FOTO TIDAK DITEMUKAN tetapi tabel pusat tidak diubah, bukti admin utuh",
      all(i["state"] == RUN.FOTO_HILANG for i in _it5j) and _db5.get(_R[1]) is None and RUN.accuracy(_db5) == _ac0 and
      RUN.load_rows(_db5)[_R[1]]["by_admin"] == 1, str((_ac0, RUN.accuracy(_db5))))
_it5k = RUN.plan(_db5, _R, _f5)
check("Proses: folder benar kembali -> pilihan admin dan hasil analisis pulih",
      {i["awb"]: i for i in _it5k}[_R[1]]["state"] == RUN.ALASAN and {i["awb"]: i for i in _it5k}[_R[1]]["reason"] == "Penerima Tidak Dapat Dihubungi" and
      {i["awb"]: i for i in _it5k}[_R[0]]["state"] == RUN.SIAP)
# satu foto dipindah sementara (waktu ubah tetap) -> FOTO TIDAK DITEMUKAN di kedua tabel, lalu pulih
_ph = {i["awb"]: i for i in _it5k}[_R[0]]["photo"]
os.rename(_ph, _ph + ".sementara")
_it5l = RUN.plan(_db5, _R, _f5)
check("Proses: foto hilang sementara -> FOTO TIDAK DITEMUKAN (tabel pusat juga)", {i["awb"]: i for i in _it5l}[_R[0]]["state"] == RUN.FOTO_HILANG and
      _db5.get(_R[0])[0] == core.FOTO_HILANG)
os.rename(_ph + ".sementara", _ph)
_it5m = RUN.plan(_db5, _R, _f5)
check("Proses: foto kembali -> status 'tidak ditemukan' dicabut dan hasil analisis pulih", {i["awb"]: i for i in _it5m}[_R[0]]["state"] == RUN.SIAP and
      _db5.get(_R[0])[0] == core.BELUM, str((_db5.get(_R[0]), {i["awb"]: i for i in _it5m}[_R[0]]["state"])))
# berhenti di tengah analisis
_it5f = RUN.plan(_db5, _R, _f5)
for _i in _it5f:
    if _i["photo"]:
        _i["state"] = RUN.BARU
_sf = _th5.Event(); _sf.set()
_of = _q5.Queue()
RUN.analyse_items(_it5f, _db5, 2, _sf, _of, analyse=_fake_an)
_mf = []
while not _of.empty():
    _mf.append(_of.get_nowait())
check("Proses: Hentikan -> tidak ada foto baru dianalisis, antrean tetap berakhir", [m[0] for m in _mf] == ["end"], str(_mf))
# mesin foto tidak tersedia -> galat fatal
def _no_vis(path, cancel, resi):
    raise pv.VisionUnavailable("OpenCV tidak ada")


_it5g = [dict(i) for i in _it5e]
for _i in _it5g:
    if _i["photo"]:
        _i["state"] = RUN.BARU
_og = _q5.Queue()
RUN.analyse_items(_it5g, _db5, 2, _th5.Event(), _og, analyse=_no_vis)
_mg = []
while not _og.empty():
    _mg.append(_og.get_nowait())
check("Proses: pembaca foto tidak tersedia -> pesan 'fatal'", _mg and _mg[-1][0] == "fatal" and "OpenCV" in _mg[-1][1], str(_mg[-1:]))

# ---- Daftar Periksa: pilihan admin dan bukti akurasi
_db6 = core.DB(os.path.join(tempfile.mkdtemp(), "run6.db"))
_R6 = ["JY2281623681", "JY2281623682", "JY2281623683", "JY2281623684"]
_f6 = tempfile.mkdtemp()
for _rr in _R6:
    open(os.path.join(_f6, _rr + ".jpg"), "wb").write(b"p-" + _rr.encode())


def _fake6(path, cancel, resi):
    return {"decision": {"81": pv.TOLAK, "82": pv.TIDAK, "83": pv.TIDAK, "84": pv.PERIKSA}[resi[-2:]],
            "evidence": "x", "secs": 1.0}


_i6 = RUN.plan(_db6, _R6, _f6)
RUN.analyse_items(_i6, _db6, 1, _th5.Event(), _q5.Queue(), analyse=_fake6)
check("Daftar Periksa: hanya TIDAK dan PERIKSA yang menunggu (3 dari 4)", [r["awb"] for r in RUN.pending(_db6)] == _R6[1:], str([r["awb"] for r in RUN.pending(_db6)]))
check("Daftar Periksa: 11 pilihan alasan seperti dropdown JMS", len(RUN.reason_options()) == 11 and
      "Penerima Menolak Menerima Paket" in RUN.reason_options() and "Penerima Tidak Dapat Dihubungi" in RUN.reason_options())
check("Daftar Periksa: pilih alasan = usulan bot -> setuju", RUN.admin_set_reason(_db6, _R6[1], "Penerima Tidak Dapat Dihubungi") and
      RUN.load_rows(_db6)[_R6[1]]["agree"] == 1 and RUN.load_rows(_db6)[_R6[1]]["state"] == RUN.ALASAN and RUN.load_rows(_db6)[_R6[1]]["by_admin"] == 1)
check("Daftar Periksa: pilih alasan lain dari usulan -> koreksi", RUN.admin_set_reason(_db6, _R6[2], "Alamat Tidak Dapat Ditemukan") and
      RUN.load_rows(_db6)[_R6[2]]["agree"] == 0)
check("Daftar Periksa: bot PERIKSA tidak masuk hitungan akurasi", RUN.admin_set_reason(_db6, _R6[3], "Pengirim Meminta Retur") and
      RUN.load_rows(_db6)[_R6[3]]["agree"] is None)
_ac = RUN.accuracy(_db6)
check("Daftar Periksa: bukti akurasi 1 dikonfirmasi, 1 dikoreksi, perlu 299", (_ac["ok"], _ac["bad"], _ac["n"], _ac["need"], _ac["enough"]) == (1, 1, 2, 299, False), str(_ac))
check("Daftar Periksa: tidak bisa memilih alasan untuk resi yang sudah SIAP otomatis atau alasan kosong",
      not RUN.admin_set_reason(_db6, _R6[0], "Dangerous Goods") and not RUN.admin_set_reason(_db6, _R6[1], "  ") and
      not RUN.admin_set_reason(_db6, "TIDAKADA", "Dangerous Goods"))
check("Daftar Periksa: batalkan pilihan", RUN.admin_clear(_db6, _R6[1]) and RUN.load_rows(_db6)[_R6[1]]["state"] == RUN.PERIKSA and
      RUN.load_rows(_db6)[_R6[1]]["reason"] == "" and RUN.accuracy(_db6)["ok"] == 0 and not RUN.admin_clear(_db6, _R6[0]))
_i6b = RUN.plan(_db6, _R6, _f6)
_b6 = {i["awb"]: i for i in _i6b}
check("Daftar Periksa: pilihan admin dibawa pada rencana berikutnya", _b6[_R6[2]]["state"] == RUN.ALASAN and
      _b6[_R6[2]]["reason"] == "Alamat Tidak Dapat Ditemukan" and _b6[_R6[2]]["by_admin"] == 1 and _b6[_R6[2]]["agree"] == 0)

# ---- putaran registrasi dengan bot JMS tiruan
class _FStop(Exception):
    pass


class _FPop(Exception):
    pass


class _Env:
    def __init__(self, script, online=True, back=True):
        self.script, self.calls, self.logs, self.up, self.back, self.popups = dict(script), [], [], online, back, 2
        self.waits = 0

    def log(self, m):
        self.logs.append(m)

    def online(self):
        return self.up

    def wait_online(self, log):
        self.waits += 1
        self.up = self.back
        return self.back

    def settle_popups(self, secs):
        return self.popups

    def process(self, job, factor, log):
        self.calls.append((job["awb"], job["dropdown"], job["photo"], round(factor, 3)))
        v = self.script[job["awb"]]
        if isinstance(v, BaseException):
            raise v
        return v[0], v[1], 1.2


def _mk(db, awbs, states=None, reason="Penerima Menolak Menerima Paket"):
    out = []
    for n, a in enumerate(awbs, 1):
        out.append(dict(RUN._blank(a, n), photo="C:\\foto\\%s.jpg" % a, state=(states or {}).get(a, RUN.SIAP),
                        reason=reason, decision=pv.TOLAK))
        RUN.save_row(db, out[-1])
    return out


def _reg(items, db, env, stop=None, pause=None, **kw):
    return RUN.register_batch(items, db, env, stop or _th5.Event(), pause or _th5.Event(), exc_stop=_FStop,
                              exc_popup=_FPop, **kw)


_db7 = core.DB(os.path.join(tempfile.mkdtemp(), "run7.db"))
_A7 = ["JY2281623691", "JY2281623692", "JY2281623693"]
_i7 = _mk(_db7, _A7, {_A7[1]: RUN.ALASAN})
_i7[1]["reason"] = "Penerima Tidak Dapat Dihubungi"
_e7 = _Env({_A7[0]: (core.BERHASIL, "1: Permintaan Berhasil"), _A7[1]: (core.TIDAK_BISA, "Informasi paket tidak muncul"),
            _A7[2]: (core.BERHASIL, "ok")})
_upd, _prog = [], []
_r7 = _reg(_i7, _db7, _e7, on_update=lambda it: _upd.append((it["awb"], it["state"])), on_progress=lambda k, n: _prog.append((k, n)))
check("Registrasi: ringkasan (2 berhasil, 1 tidak bisa, selesai semua)", (_r7["ok"], _r7["tidak_bisa"], _r7["cek"], _r7["done"], _r7["stopped"]) == (2, 1, 0, 3, ""), str(_r7))
check("Registrasi: popup ditutup dulu lalu foto dan alasan yang benar dikirim ke bot",
      _e7.calls[0][:3] == (_A7[0], "Penerima Menolak Menerima Paket", "C:\\foto\\%s.jpg" % _A7[0]) and
      _e7.calls[1][1] == "Penerima Tidak Dapat Dihubungi" and any("2" in l and "popup" in l for l in _e7.logs[:1]), str(_e7.calls) + str(_e7.logs[:1]))
check("Registrasi: BERHASIL ke tabel pusat HANYA setelah bot melapor BERHASIL",
      _db7.get(_A7[0])[0] == core.BERHASIL and _db7.get(_A7[2])[0] == core.BERHASIL and _db7.get(_A7[1])[0] == core.TIDAK_BISA)
check("Registrasi: keadaan di m4_proses mengikuti", [RUN.load_rows(_db7)[a]["state"] for a in _A7] == [RUN.BERHASIL, RUN.TIDAK_BISA, RUN.BERHASIL])
check("Registrasi: pembaruan tampilan dan progres dilaporkan", [u[1] for u in _upd] == [RUN.BERHASIL, RUN.TIDAK_BISA, RUN.BERHASIL] and _prog[-1] == (3, 3), str(_upd) + str(_prog))

# hasil tidak jelas (PERIKSA): berhenti, bukan BERHASIL, tidak dilanjutkan
_B7 = ["JY2281623701", "JY2281623702", "JY2281623703"]
_i7b = _mk(_db7, _B7)
_e7b = _Env({_B7[0]: (core.BERHASIL, ""), _B7[1]: (core.PERIKSA, "Hasil simpan tidak jelas"), _B7[2]: (core.BERHASIL, "")})
_r7b = _reg(_i7b, _db7, _e7b)
check("Registrasi: hasil tidak jelas menghentikan putaran (resi berikutnya tidak disentuh)", [c[0] for c in _e7b.calls] == _B7[:2] and
      _r7b["stopped"] == "cek" and _r7b["cek"] == 1 and _i7b[2]["state"] == RUN.SIAP, str(_r7b))
check("Registrasi: hasil tidak jelas ditulis PERLU PEMERIKSAAN, bukan BERHASIL", _db7.get(_B7[1])[0] == core.PERIKSA and
      RUN.load_rows(_db7)[_B7[1]]["state"] == RUN.CEK_JMS and _db7.get(_B7[2]) is None)
# galat umum dan galat 'berhenti' dari bot lama
_C7 = ["JY2281623711", "JY2281623712"]
_i7c = _mk(_db7, _C7)
_e7c = _Env({_C7[0]: RuntimeError("boom\nbaris dua"), _C7[1]: (core.BERHASIL, "")})
_r7c = _reg(_i7c, _db7, _e7c)
check("Registrasi: galat tak terduga -> PERLU PEMERIKSAAN dan berhenti", _r7c["stopped"] == "error" and len(_e7c.calls) == 1 and
      _db7.get(_C7[0])[0] == core.PERIKSA and "Error: boom" in _db7.get(_C7[0])[1] and _i7c[0]["state"] == RUN.CEK_JMS)
_D7 = ["JY2281623721", "JY2281623722"]
_i7d = _mk(_db7, _D7)
_e7d = _Env({_D7[0]: _FStop("Formulir tidak bisa dikosongkan"), _D7[1]: (core.BERHASIL, "")})
_r7d = _reg(_i7d, _db7, _e7d)
check("Registrasi: StopRun dari bot -> PERLU PEMERIKSAAN dan berhenti", _r7d["stopped"] == "cek" and len(_e7d.calls) == 1 and
      _db7.get(_D7[0])[0] == core.PERIKSA and "Formulir tidak bisa dikosongkan" in _db7.get(_D7[0])[1])
_E7 = ["JY2281623731", "JY2281623732"]
_i7e = _mk(_db7, _E7)
_e7e = _Env({_E7[0]: _FPop("Popup tidak dikenal"), _E7[1]: (core.BERHASIL, "")})
_r7e = _reg(_i7e, _db7, _e7e)
check("Registrasi: popup tak dikenal -> berhenti tanpa mengubah status resi", _r7e["stopped"] == "popup" and
      _i7e[0]["state"] == RUN.SIAP and _db7.get(_E7[0]) is None and len(_e7e.calls) == 1)
# resi yang sudah BERHASIL di tabel pusat tidak didaftar ganda
_F7 = ["JY2281623741", "JY2281623742"]
_db7.set(_F7[0], 1, "x", core.BERHASIL, "dari menu lain")
_i7f = _mk(_db7, _F7)
_e7f = _Env({_F7[0]: (core.BERHASIL, ""), _F7[1]: (core.BERHASIL, "")})
_r7f = _reg(_i7f, _db7, _e7f)
check("Registrasi: yang sudah BERHASIL di tabel pusat dilewati (tanpa daftar ganda)", [c[0] for c in _e7f.calls] == [_F7[1]] and
      _r7f["skipped"] == 1 and _i7f[0]["state"] == RUN.BERHASIL and _r7f["ok"] == 1, str(_r7f))
# yang bukan SIAP/ALASAN atau tanpa alasan dilewati diam-diam
_G7 = ["JY2281623751", "JY2281623752", "JY2281623753"]
_i7g = _mk(_db7, _G7, {_G7[0]: RUN.PERIKSA, _G7[1]: RUN.FOTO_HILANG})
_e7g = _Env({_G7[2]: (core.BERHASIL, "")})
_reg(_i7g, _db7, _e7g)
check("Registrasi: hanya SIAP dan ALASAN yang dikirim ke bot", [c[0] for c in _e7g.calls] == [_G7[2]])
# internet
_H7 = ["JY2281623761", "JY2281623762"]
_i7h = _mk(_db7, _H7)
_e7h = _Env({_H7[0]: (core.BERHASIL, ""), _H7[1]: (core.BERHASIL, "")}, online=False, back=False)
_r7h = _reg(_i7h, _db7, _e7h)
check("Registrasi: internet tidak pulih -> berhenti tanpa menyentuh resi", _r7h["stopped"] == "offline" and not _e7h.calls and _e7h.waits == 1)
_i7h2 = _mk(_db7, _H7)
_e7h2 = _Env({_H7[0]: (core.BERHASIL, ""), _H7[1]: (core.BERHASIL, "")}, online=False, back=True)
_r7h2 = _reg(_i7h2, _db7, _e7h2)
check("Registrasi: internet pulih -> lanjut", _r7h2["ok"] == 2 and _e7h2.waits == 1)
_I7 = ["JY2281623771"]
_i7i = _mk(_db7, _I7)


class _EnvDrop(_Env):
    def process(self, job, factor, log):
        self.up = False
        raise RuntimeError("koneksi putus")


_e7i = _EnvDrop({}, online=True, back=True)
_r7i = _reg(_i7i, _db7, _e7i)
check("Registrasi: internet putus saat proses -> catatan 'periksa di JMS', tidak diulang", _r7i["stopped"] == "error" and
      "|" in _db7.get(_I7[0])[1] and _e7i.waits == 1 and _db7.get(_I7[0])[0] == core.PERIKSA, str(_db7.get(_I7[0])))
# berhenti dan jeda
_J7 = ["JY2281623781", "JY2281623782"]
_i7j = _mk(_db7, _J7)
_sj = _th5.Event(); _sj.set()
_e7j = _Env({_J7[0]: (core.BERHASIL, ""), _J7[1]: (core.BERHASIL, "")})
_r7j = _reg(_i7j, _db7, _e7j, stop=_sj)
check("Registrasi: Hentikan sebelum mulai -> tidak ada resi diproses", not _e7j.calls and _r7j["stopped"] == "stop")
_i7k = _mk(_db7, _J7)
_pk, _sk = _th5.Event(), _th5.Event()
_pk.set()
_e7k = _Env({_J7[0]: (core.BERHASIL, ""), _J7[1]: (core.BERHASIL, "")})
_resk = {}
_tk = _th5.Thread(target=lambda: _resk.update(_reg(_i7k, _db7, _e7k, stop=_sk, pause=_pk)))
_tk.start(); time.sleep(0.6)
_held = not _e7k.calls
_pk.clear(); _tk.join(10)
check("Registrasi: Jeda menahan proses, Lanjutkan meneruskan", _held and len(_e7k.calls) == 2 and _resk.get("ok") == 2)
_i7l = _mk(_db7, _J7)
_pl, _sl = _th5.Event(), _th5.Event()
_pl.set()
_e7l = _Env({_J7[0]: (core.BERHASIL, ""), _J7[1]: (core.BERHASIL, "")})
_resl = {}
_tl = _th5.Thread(target=lambda: _resl.update(_reg(_i7l, _db7, _e7l, stop=_sl, pause=_pl)))
_tl.start(); time.sleep(0.4); _sl.set(); _tl.join(10)
check("Registrasi: Hentikan saat Jeda -> berhenti tanpa memproses", not _e7l.calls and _resl.get("stopped") == "stop")
# kecepatan otomatis
_K7 = ["JY2281623791", "JY2281623792"]
_i7m = _mk(_db7, _K7)
_e7m = _Env({_K7[0]: (core.BERHASIL, ""), _K7[1]: (core.BERHASIL, "")})
_reg(_i7m, _db7, _e7m, factor=1.0, auto_speed=True)
check("Registrasi: kecepatan Otomatis menyesuaikan faktor (1.2 detik -> 0.8)", _e7m.calls[0][3] == 1.0 and abs(_e7m.calls[1][3] - 0.8) < 1e-6, str(_e7m.calls))
# ulangi yang gagal
_L7 = _i7b + _i7c + _i7d
_n7 = RUN.reset_failed(_db7, _L7)
check("Ulangi yang Gagal: hanya yang gagal kembali siap, tabel pusat kembali BELUM", _n7 == 3 and
      all(i["state"] == RUN.SIAP for i in _L7 if i["awb"] in (_B7[1], _C7[0], _D7[0])) and
      _db7.get(_B7[1])[0] == core.BELUM and _db7.get(_B7[0])[0] == core.BERHASIL)
_adm = dict(RUN._blank("JY2281623799", 1), state=RUN.CEK_JMS, reason="Dangerous Goods", by_admin=1, photo="C:\\f.jpg")
RUN.save_row(_db7, _adm)
RUN.reset_failed(_db7, [_adm])
check("Ulangi yang Gagal: pilihan admin tetap (ALASAN)", _adm["state"] == RUN.ALASAN)

# ---- uji nyata mesin foto pada gambar tiruan (nama foto = resi), hanya bila komponen ada
if _av:
    import cv2 as _cv5
    _fr = tempfile.mkdtemp()
    _cv5.imwrite(os.path.join(_fr, "JY2345678901.jpg"), pv._synthetic_chat(True))
    open(os.path.join(_fr, "JY2345678902.jpg"), "wb").write(b"bukan gambar")
    _dbr = core.DB(os.path.join(tempfile.mkdtemp(), "runr.db"))
    _ir = RUN.plan(_dbr, ["JY2345678901", "JY2345678902"], _fr)
    _qr = _q5.Queue()
    RUN.analyse_items(_ir, _dbr, 2, _th5.Event(), _qr)
    _br = {i["awb"]: i for i in _ir}
    check("Proses (mesin nyata): foto tiruan dengan balasan -> TOLAK -> SIAP, alasan menolak paket",
          _br["JY2345678901"]["decision"] == pv.TOLAK and _br["JY2345678901"]["state"] == RUN.SIAP and
          _br["JY2345678901"]["reason"] == "Penerima Menolak Menerima Paket", str((_br["JY2345678901"]["decision"], _br["JY2345678901"]["evidence"])))
    check("Proses (mesin nyata): berkas rusak -> PERIKSA (tidak ditebak)", _br["JY2345678902"]["state"] == RUN.PERIKSA)

# ---- terjemahan teks log yang dipakai putaran registrasi
check("Proses: kunci log lama tersedia untuk putaran registrasi",
      all(k in i18n.STR["id"] and k in i18n.STR["en"] and k in i18n.STR["zh"] for k in
          ("net_lost_wait", "net_back_check", "net_lost_check", "popup_before", "stop_done", "processing", "offline_stop",
           "stopped_err", "needs_check")))

# ---------------------------------------------------------------- Menu 4 Tahap 2: pengendali Proses (m4_ctl) dengan bot JMS tiruan
import m4_ctl as CTL
import m4_list as _L5
import resi as _R5


class _FWorker:
    """Bot Registrasi Retur tiruan: perintah dijalankan di utas sendiri seperti Worker.submit."""

    def __init__(self, script, page_ok=True, run_jobs=True):
        self.script, self.calls, self.page_ok, self.run_jobs = dict(script), [], page_ok, run_jobs
        self.gate = None
        self.queue_cleared = 0

    def submit(self, fn):
        if self.run_jobs:
            _th5.Thread(target=fn, daemon=True).start()

    def clear_queue(self):
        self.queue_cleared += 1

    def diagnose(self):
        if self.page_ok is None:
            raise RuntimeError("Browser belum dibuka.")
        d = {"Judul": "JMS", "URL": "x"}
        for k in ("waybill", "search", "clear", "reason", "attach_area", "save_new"):
            d[k] = "TERDETEKSI"
        if self.page_ok is False:
            d["attach_area"] = "TIDAK DITEMUKAN"
        return d

    def online(self):
        return True

    def wait_online(self, log):
        return True

    def settle_popups(self, secs):
        return 0

    def process_awb(self, job, factor, log):
        self.calls.append((job["awb"], job["dropdown"], job["photo"]))
        if self.gate is not None:
            self.gate.wait(10)
        v = self.script.get(job["awb"], (core.BERHASIL, "1: Permintaan Berhasil"))
        if isinstance(v, BaseException):
            raise v
        return v[0], v[1], 1.0


class _FApp:
    def __init__(self, db, worker):
        self.db, self.worker, self.running, self.speed_key = db, worker, False, "medium"
        self.m4_state = {"workers": 2, "pod_folder": "", "thread": None}
        self.pod_state, self.print_state = {"thread": None}, {"busy": False}
        self.tasks = []

    def after(self, ms, fn):
        self.tasks.append(fn)

    def any_busy(self):
        return bool(self.running)

    def drive(self, cond, timeout=30.0):
        t0 = time.time()
        while time.time() - t0 < timeout:
            tasks, self.tasks = self.tasks, []
            for f in tasks:
                f()
            if cond():
                return True
            time.sleep(0.03)
        return False


class _View:
    def __init__(self):
        self.ev = []

    def on_ctl(self, kind, *a):
        self.ev.append((kind, a))

    def kinds(self):
        return [e[0] for e in self.ev]


_db8 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl.db"))
_f8 = tempfile.mkdtemp()
_RS = ["JY2281623801", "JY2281623802", "JY2281623803", "JY2281623804", "JY2281623805"]
for _rr in _RS[:4]:
    open(os.path.join(_f8, _rr + ".jpg"), "wb").write(b"foto-" + _rr.encode())


def _an8(path, cancel=None, ink_t=None, resi=None):
    return {"decision": {"01": pv.TOLAK, "02": pv.TIDAK, "03": pv.PERIKSA, "04": pv.TOLAK}[resi[-2:]], "evidence": "x", "secs": 0.1}


_real_an = pv.analyse_file
pv.analyse_file = _an8
_fw = _FWorker({_RS[3]: (core.TIDAK_BISA, "Informasi paket tidak muncul")})
_app8 = _FApp(_db8, _fw)
_app8.m4_state["active"] = _L5.ActiveList(_db8)
_app8.m4_state["active"].create("Uji", _R5.parse_text(" ".join(_RS + ["JY22816238"])), _L5.SRC_MANUAL)   # 5 valid + 1 tidak lengkap
_app8.m4_state["pod_folder"] = _f8
_ctl = CTL.RunCtl(_app8)
check("pengendali Proses membuat tabel m4_proses sendiri", _has_tbl(_db8))
check("pengendali Proses: resi bermasalah dihitung tidak ikut diproses (1 dari 6)", _ctl.skipped() == 1 and len(_ctl.resis()) == 5, str((_ctl.skipped(), len(_ctl.resis()))))
_v8 = _View()
_ctl.attach("t", _v8)
_S8 = _ctl.prepare()
check("Pengendali: hanya resi valid dibaca (5 dari 6), 1 foto tidak ada",
      (_S8["total"], _S8[RUN.FOTO_HILANG], _S8["to_analyse"]) == (5, 1, 4) and _ctl.stale() is False, str(_S8))
check("Pengendali: daftar atau folder berubah -> rencana usang", (_app8.m4_state.__setitem__("pod_folder", _f8 + "x") or _ctl.stale()) is True and
      (_app8.m4_state.__setitem__("pod_folder", _f8) or _ctl.stale()) is False)
check("Pengendali: bot lain tidak sibuk", _ctl.other_busy() is False)
_ctl.start(register=True, analyse=True)
check("Pengendali: selama analisis fase = analisis dan bot lain tidak bisa mulai (utas dihitung)", _ctl.phase == "analisis" and _ctl.busy())
_ok8 = _app8.drive(lambda: not _ctl.busy())
_by8 = {i["awb"]: i for i in _ctl.items}
check("Pengendali: proses selesai", _ok8 and _app8.running is False and _ctl.reg == "")
check("Pengendali: yang TOLAK didaftarkan dengan alasan menolak paket dan foto yang benar",
      [c[0] for c in _fw.calls] == [_RS[0], _RS[3]] and all(c[1] == "Penerima Menolak Menerima Paket" for c in _fw.calls) and
      _fw.calls[0][2].endswith(_RS[0] + ".jpg"), str(_fw.calls))
check("Pengendali: hasil per resi (berhasil, menunggu admin, tidak dapat registrasi, foto hilang)",
      (_by8[_RS[0]]["state"], _by8[_RS[1]]["state"], _by8[_RS[2]]["state"], _by8[_RS[3]]["state"], _by8[_RS[4]]["state"]) ==
      (RUN.BERHASIL, RUN.PERIKSA, RUN.PERIKSA, RUN.TIDAK_BISA, RUN.FOTO_HILANG),
      str([_by8[r]["state"] for r in _RS]))
check("Pengendali: tabel pusat: BERHASIL hanya untuk yang dilaporkan bot",
      _db8.get(_RS[0])[0] == core.BERHASIL and _db8.get(_RS[3])[0] == core.TIDAK_BISA and _db8.get(_RS[1]) is None and
      _db8.get(_RS[4])[0] == core.FOTO_HILANG)
check("Pengendali: tampilan diberi kabar (item, progres, selesai, segarkan)",
      {"item", "prog", "say", "refresh", "state"} <= set(_v8.kinds()) and "alert" not in _v8.kinds(), str(sorted(set(_v8.kinds()))))
check("Pengendali: pesan akhir memuat hasil", "1 berhasil" in _ctl.last or "1 succeeded" in _ctl.last, _ctl.last)

# Daftar Periksa: admin memilih, lalu daftarkan hanya yang siap
_ctl.stop_ev.clear()
check("Daftar Periksa (pengendali): dua resi menunggu", [i["awb"] for i in _ctl.checks()] == [_RS[1], _RS[2]])
check("Daftar Periksa (pengendali): usulan bot dipakai hanya bila ada (1 diterima, 1 dilewati)",
      _ctl.accept_suggestion([_RS[1], _RS[2]]) == (1, 1) and _by8[_RS[1]]["state"] == RUN.ALASAN and _by8[_RS[1]]["agree"] == 1)
check("Daftar Periksa (pengendali): alasan admin untuk resi PERIKSA", _ctl.apply_reason([_RS[2]], "Alamat Tidak Dapat Ditemukan") == 1 and
      _by8[_RS[2]]["reason"] == "Alamat Tidak Dapat Ditemukan" and _by8[_RS[2]]["by_admin"] == 1)
_ctl.undo_reason([_RS[2]])
check("Daftar Periksa (pengendali): batalkan pilihan", _by8[_RS[2]]["state"] == RUN.PERIKSA and _by8[_RS[2]]["reason"] == "")
_ctl.apply_reason([_RS[2]], "Dangerous Goods")
_fw.calls.clear()
_ctl.prepare(touch=False)
_by8 = {i["awb"]: i for i in _ctl.items}
check("Pengendali: rencana ulang membawa pilihan admin dan hasil akhir", _by8[_RS[1]]["state"] == RUN.ALASAN and _by8[_RS[2]]["state"] == RUN.ALASAN and
      _by8[_RS[0]]["state"] == RUN.BERHASIL and _by8[_RS[3]]["state"] == RUN.TIDAK_BISA)
_ctl.start(register=True, analyse=False, limit=1)
_app8.drive(lambda: not _ctl.busy())
check("Pengendali: batas 'uji 5 pertama' dihormati (di sini 1) dan alasan admin dipakai",
      len(_fw.calls) == 1 and _fw.calls[0][:2] == (_RS[1], "Penerima Tidak Dapat Dihubungi"), str(_fw.calls))
_ctl.start(register=True, analyse=False)
_app8.drive(lambda: not _ctl.busy())
check("Pengendali: sisa dikerjakan, yang sudah BERHASIL tidak diulang",
      [c[0] for c in _fw.calls] == [_RS[1], _RS[2]] and _fw.calls[1][1] == "Dangerous Goods", str(_fw.calls))
check("Pengendali: bukti akurasi tercatat (1 dikonfirmasi)", RUN.accuracy(_db8)["ok"] == 1 and RUN.accuracy(_db8)["bad"] == 0)
check("Pengendali: tidak ada lagi yang menunggu, 'siap' kosong", not _ctl.checks() and not _ctl.runnable())

# gagal pra-pemeriksaan: halaman tidak siap -> tidak ada resi disentuh
_db9 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl9.db"))
for _pg, _lab in ((False, "elemen halaman hilang"), (None, "browser belum dibuka")):
    _fw9 = _FWorker({}, page_ok=_pg)
    _app9 = _FApp(_db9, _fw9)
    _app9.m4_state["active"] = _L5.ActiveList(_db9)
    _app9.m4_state["active"].create("U", _R5.parse_text(_RS[0] + " " + _RS[3]), _L5.SRC_MANUAL)
    _app9.m4_state["pod_folder"] = _f8
    _c9 = CTL.RunCtl(_app9)
    _w9 = _View(); _c9.attach("t", _w9)
    _c9.prepare()
    _c9.start(register=True, analyse=True)
    _app9.drive(lambda: not _c9.busy())
    _db9.c.execute("DELETE FROM awb"); _db9.c.execute("DELETE FROM m4_proses"); _db9.c.commit()
    check("Pengendali: %s -> tidak ada resi disentuh, ada peringatan" % _lab, not _fw9.calls and "alert" in _w9.kinds() and _app9.running is False and
          all(i["state"] in (RUN.SIAP, RUN.PERIKSA) for i in _c9.items), str(_c9.last))

# Hentikan di tengah registrasi
_fw10 = _FWorker({})
_fw10.gate = _th5.Event()
_db10 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl10.db"))
_app10 = _FApp(_db10, _fw10)
_app10.m4_state["active"] = _L5.ActiveList(_db10)
_app10.m4_state["active"].create("U", _R5.parse_text(_RS[0] + " " + _RS[3]), _L5.SRC_MANUAL)
_app10.m4_state["pod_folder"] = _f8
_c10 = CTL.RunCtl(_app10)
_c10.prepare()
_c10.start(register=True, analyse=True)
_app10.drive(lambda: _c10.phase == "registrasi" and len(_fw10.calls) == 1, 20)
check("Pengendali: saat registrasi, penanda 'sedang berjalan' aktif dan edit Daftar Periksa dikunci",
      _app10.running is True and _c10.can_edit() is False and _c10.other_busy() is False)
_c10.stop()
_fw10.gate.set()
_app10.drive(lambda: not _c10.busy())
check("Pengendali: Hentikan -> resi kedua tidak disentuh, keadaannya tetap SIAP", len(_fw10.calls) == 1 and
      {i["awb"]: i for i in _c10.items}[_RS[3]]["state"] == RUN.SIAP and _app10.running is False and "dihentikan" in _c10.last, _c10.last)

# Matikan Bot saat pekerjaan registrasi masih mengantre
_fw11 = _FWorker({}, run_jobs=False)
_db11 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl11.db"))
_app11 = _FApp(_db11, _fw11)
_app11.m4_state["active"] = _L5.ActiveList(_db11)
_app11.m4_state["active"].create("U", _R5.parse_text(_RS[0]), _L5.SRC_MANUAL)
_app11.m4_state["pod_folder"] = _f8
_c11 = CTL.RunCtl(_app11)
_c11.prepare()
_c11.start(register=True, analyse=True)
_app11.drive(lambda: _c11.reg == "queued", 20)
check("Pengendali: pekerjaan menunggu di antrean worker, penanda 'running' menyala", _c11.reg == "queued" and _app11.running is True)
_c11.on_kill(queue_cleared=True)
_app11.drive(lambda: not _c11.busy())
check("Pengendali: Matikan Bot membersihkan penanda walau pekerjaan tidak sempat jalan", _app11.running is False and _c11.reg == "" and not _fw11.calls)
# Ulangi yang gagal
_fw12 = _FWorker({_RS[0]: (core.PERIKSA, "Hasil simpan tidak jelas")})
_db12 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl12.db"))
_app12 = _FApp(_db12, _fw12)
_app12.m4_state["active"] = _L5.ActiveList(_db12)
_app12.m4_state["active"].create("U", _R5.parse_text(_RS[0] + " " + _RS[3]), _L5.SRC_MANUAL)
_app12.m4_state["pod_folder"] = _f8
_c12 = CTL.RunCtl(_app12)
_w12 = _View(); _c12.attach("t", _w12)
_c12.prepare()
_c12.start(register=True, analyse=True)
_app12.drive(lambda: not _c12.busy())
check("Pengendali: hasil tidak jelas -> berhenti, peringatan, resi berikutnya tidak disentuh, bukan BERHASIL",
      [c[0] for c in _fw12.calls] == [_RS[0]] and "alert" in _w12.kinds() and _db12.get(_RS[0])[0] == core.PERIKSA and
      {i["awb"]: i for i in _c12.items}[_RS[0]]["state"] == RUN.CEK_JMS and _db12.get(_RS[3]) is None, str(_fw12.calls))
check("Pengendali: yang gagal terdaftar untuk diulang", [i["awb"] for i in _c12.failed()] == [_RS[0]])
_fw12.script[_RS[0]] = (core.BERHASIL, "ok")
check("Pengendali: Ulangi yang Gagal menyiapkan ulang", _c12.reset_failed() == 1 and _db12.get(_RS[0])[0] == core.BELUM)
_c12.start(register=True, analyse=False)
_app12.drive(lambda: not _c12.busy())
check("Pengendali: setelah diulang berhasil, lalu resi berikutnya jalan", _db12.get(_RS[0])[0] == core.BERHASIL and _db12.get(_RS[3])[0] == core.BERHASIL)
# laporan
_xr = RUN.export_xlsx(_c12.items, _db12, tempfile.mkdtemp(), "uji")
_wr = _ox2.load_workbook(_xr)
check("Proses: laporan Excel (Ringkasan + Detail, satu baris per resi)", _wr.sheetnames == ["Ringkasan", "Detail"] and _wr["Detail"].max_row == len(_c12.items) + 1, str(_wr.sheetnames))
pv.analyse_file = _real_an
# terjemahan Proses
_nk2 = [k for k in i18n.STR["id"] if k.startswith(("m4r_", "m4s_run", "m4s_check"))]
check("Proses: kunci terjemahan ada (%d)" % len(_nk2), len(_nk2) >= 90)
check("Proses: tiga bahasa lengkap", not [(lg, k) for lg in ("en", "zh") for k in _nk2 if not i18n.STR[lg].get(k, "").strip()])
check("Proses: jumlah %-penampung sama di tiga bahasa", not [k for k in _nk2 if len({tuple(_re2.findall(r"%[sd]", i18n.STR[lg][k])) for lg in ("id", "en", "zh")}) != 1])
check("Proses: setiap keadaan punya label", all("m4r_s_" + st in i18n.STR["id"] for st in RUN.STATES))
_ck = ("m4_fatal", "ask_test_title", "retry_periksa_warn", "retry_title", "kill_bot", "copy_all_btn", "open_data", "m4_export_ok", "m4_flt", "m4_w_label")
check("Proses: kunci lama yang dipakai ulang tersedia di tiga bahasa", all(k in i18n.STR[lg] for k in _ck for lg in ("id", "en", "zh")))


# ====================================================================================================
# Tahap 3: cek JMS (m4_jms) + unduh dari WhatsApp di pengendali Proses
# ====================================================================================================
import m4_jms as JMS3
import m4_wa as W3

_nk3 = [k for k in i18n.STR["id"] if k.startswith("m4w_") and k not in ("m4w_bad_shape",) and not k.startswith(
    ("m4w_junk", "m4w_letters3", "m4w_long", "m4w_ocr", "m4w_phone", "m4w_prefix", "m4w_short"))]
check("WhatsApp: kunci terjemahan ada (%d)" % len(_nk3), len(_nk3) >= 60)
check("WhatsApp: tiga bahasa lengkap", not [(lg, k) for lg in ("en", "zh") for k in _nk3 if not i18n.STR[lg].get(k, "").strip()])
check("WhatsApp: jumlah %-penampung sama di tiga bahasa", not [k for k in _nk3 if len({tuple(_re2.findall(r"%[sd]", i18n.STR[lg][k])) for lg in ("id", "en", "zh")}) != 1])
check("WhatsApp: kunci galat tanggal/jam dan keadaan ada", all(k in i18n.STR["id"] for k in ("m4w_bad_date", "m4w_bad_time", "m4w_s_baru", "m4w_s_berhasil", "m4w_s_ada", "m4w_p_no_main", "m4w_p_no_msg", "m4w_p_no_stamp")))

# --- search_awb dengan halaman tiruan (logika saja; halaman JMS asli belum pernah dicoba)
class _Loc:
    def __init__(self, page, name):
        self.page, self.name = page, name
        self.first = self

    def fill(self, v, timeout=0):
        self.page.log.append(("fill", v))

    def click(self, timeout=0):
        self.page.log.append(("click", self.name))
        self.page.searched = True


class _Page3:
    def __init__(self):
        self.log, self.searched = [], False

    def locator(self, sel):
        return _Loc(self, sel)


class _W3:
    def __init__(self, info, toast="", empty_after=True):
        self.page, self.info, self.toast, self.empty_after = _Page3(), info, toast, empty_after
        self.cleared = 0

    def _page(self):
        return self.page

    def ensure_no_popup(self):
        pass

    def retry(self, fn):
        return fn()

    def dismiss_popups(self):
        pass

    def mark_toasts(self):
        pass

    def has_info(self):
        return self.info and self.page.searched

    def error_toast(self):
        return self.toast if self.page.searched else ""

    def clear_form(self):
        self.cleared += 1

    def form_empty(self):
        return self.empty_after


_w3a = _W3(True)
_r3a = JMS3.search_awb(_w3a, "JY2281623801")
check("Cek JMS: paket ditemukan -> layak, formulir dikosongkan, tidak ada tombol simpan",
      _r3a[0] is True and _w3a.cleared == 1 and [x for x in _w3a.page.log if x[0] == "click"] == [("click", automation_sel)] if (automation_sel := __import__("automation").SEL["search"]) else False, str(_w3a.page.log))
_w3b = _W3(False, toast="Waybill tidak ada")
_r3b = JMS3.search_awb(_w3b, "JY2281623802")
check("Cek JMS: paket tidak muncul -> tidak layak dengan keterangan, formulir tetap dikosongkan",
      _r3b[0] is False and "Informasi paket tidak muncul" in _r3b[1] and "Waybill tidak ada" in _r3b[1] and _w3b.cleared == 1, str(_r3b))
_w3c = _W3(True, empty_after=False)
try:
    JMS3.search_awb(_w3c, "JY2281623803")
    _raised = False
except __import__("automation").StopRun:
    _raised = True
check("Cek JMS: formulir tidak bisa dikosongkan -> berhenti (StopRun)", _raised)


class _Env3:
    def __init__(self, script, online=True):
        self.script, self.calls, self._on, self.logs = script, [], online, []

    def log(self, m):
        self.logs.append(m)

    def online(self):
        return self._on

    def wait_online(self, log):
        return False

    def settle_popups(self, secs):
        return 0

    def search(self, awb, factor):
        self.calls.append(awb)
        v = self.script[awb]
        if isinstance(v, BaseException):
            raise v
        return v


class _Pop(Exception):
    pass


class _Stp(Exception):
    pass


_db3 = core.DB(os.path.join(tempfile.mkdtemp(), "c3.db"))
_L3 = ["JY2281623811", "JY2281623812", "JY2281623813", "JY2281623814"]
_its3 = RUN.plan(_db3, _L3, tempfile.mkdtemp())
_db3.set(_L3[3], 4, "", core.BERHASIL, "1: Permintaan Berhasil")
_e3 = _Env3({_L3[0]: (True, "", 1.0), _L3[1]: (False, "Informasi paket tidak muncul", 1.0), _L3[2]: (True, "", 1.0), _L3[3]: (True, "", 1.0)})
_r3 = JMS3.check_batch(_its3, _db3, _e3, _th5.Event(), _th5.Event(), exc_stop=_Stp, exc_popup=_Pop)
_b3 = {i["awb"]: i for i in _its3}
check("Cek JMS (batch): 2 layak, 1 tidak, 1 dilewati karena sudah BERHASIL (tidak dicari lagi)",
      (_r3["layak"], _r3["tidak"], _r3["skipped"], _r3["stopped"]) == (2, 1, 1, "") and _L3[3] not in _e3.calls, str((_r3, _e3.calls)))
check("Cek JMS (batch): layak ditandai, tidak layak jadi TIDAK_BISA dan tercatat di tabel pusat",
      _b3[_L3[0]].get("elig") and not _b3[_L3[1]].get("elig") and _b3[_L3[1]]["state"] == RUN.TIDAK_BISA and
      _db3.get(_L3[1])[0] == core.TIDAK_BISA and (_db3.get(_L3[0]) or (None,))[0] not in (core.TIDAK_BISA, core.BERHASIL) and _b3[_L3[3]]["state"] == RUN.BERHASIL)
_its3b = RUN.plan(_db3, _L3[:3], tempfile.mkdtemp())
_r3p = JMS3.check_batch(_its3b, _db3, _Env3({_L3[0]: _Pop("popup"), _L3[1]: (True, "", 1), _L3[2]: (True, "", 1)}), _th5.Event(), _th5.Event(),
                        exc_stop=_Stp, exc_popup=_Pop)
check("Cek JMS (batch): popup tak tertutup -> berhenti, resi sisanya tidak disentuh", _r3p["stopped"] == "popup" and _r3p["layak"] == 0)
_ev3 = _th5.Event(); _ev3.set()
check("Cek JMS (batch): tombol Hentikan dihormati", JMS3.check_batch(_its3b, _db3, _Env3({}), _ev3, _th5.Event(), exc_stop=_Stp, exc_popup=_Pop)["stopped"] == "stop")
check("Cek JMS (batch): internet putus dan tak pulih -> berhenti 'offline', tidak mencari",
      JMS3.check_batch(_its3b, _db3, _Env3({}, online=False), _th5.Event(), _th5.Event(), exc_stop=_Stp, exc_popup=_Pop)["stopped"] == "offline")

# --- pengendali: cek JMS -> unduh WhatsApp -> analisis -> daftarkan
_db13 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl13.db"))
_f13 = tempfile.mkdtemp()
_X = ["JY2281623821", "JY2281623822", "JY2281623823", "JY2281623824", "JY2281623825"]
_elig13 = {_X[0]: True, _X[1]: False, _X[2]: True, _X[3]: True, _X[4]: True}
_searched13, _dl13 = [], []
_real_search, _real_run_job = CTL.JMS.search_awb, wa_pod.run_job


def _fake_search(w, awb, factor=1.0):
    _searched13.append(awb)
    return (True, "", 0.1) if _elig13[awb] else (False, "Informasi paket tidak muncul (Waybill tidak ada)", 0.1)


def _fake_run_job(cfg, items, on_item, log, stop):
    for w in items:
        _dl13.append(w["resi"])
        if w["resi"] in (_X[0], _X[2]):
            open(os.path.join(cfg["folder"], w["resi"] + ".jpg"), "wb").write(b"foto-" + w["resi"].encode())
            w["status"], w["note"] = wa_pod.ST_OK, ""
        else:
            w["status"], w["note"] = wa_pod.ST_NOTFOUND, "pesan tidak ditemukan"
        on_item(w)


def _an13(path, cancel=None, ink_t=None, resi=None):
    return {"decision": pv.TOLAK if resi.endswith("21") else pv.TIDAK, "evidence": "x", "secs": 0.1}


CTL.JMS.search_awb, wa_pod.run_job, pv.analyse_file = _fake_search, _fake_run_job, _an13
_fw13 = _FWorker({})
_app13 = _FApp(_db13, _fw13)
_app13.pod_group, _app13.save_cfg = "", lambda: None
_app13.pod_state.update(jeda=0.0)
_app13.m4_state["active"] = _L5.ActiveList(_db13)
_app13.m4_state["active"].create("WA", _R5.parse_text(" ".join(_X)), _L5.SRC_WA)
_app13.m4_state["pod_folder"] = _f13
_c13 = CTL.RunCtl(_app13)
_v13 = _View(); _c13.attach("t", _v13)
_S13 = _c13.prepare()
check("Alur WhatsApp: 5 resi tanpa foto di awal", _S13[RUN.FOTO_HILANG] == 5, str(_S13))
_c13.start(register=True, analyse=True, fetch=True, check=True)
check("Alur WhatsApp: fase pertama = cek JMS dan bot lain tidak bisa mulai", _c13.phase == "cek" and _c13.busy())
_ok13 = _app13.drive(lambda: not _c13.busy(), 40)
_b13 = {i["awb"]: i for i in _c13.items}
check("Alur WhatsApp: selesai tanpa peringatan", _ok13 and "alert" not in _v13.kinds() and _app13.running is False, str((_c13.last, _v13.kinds())))
check("Alur WhatsApp: semua resi dicek di JMS lebih dulu", sorted(_searched13) == sorted(_X), str(_searched13))
check("Alur WhatsApp: resi yang tidak layak TIDAK diunduh dan jadi TIDAK_BISA bercatatan",
      _X[1] not in _dl13 and _b13[_X[1]]["state"] == RUN.TIDAK_BISA and "tidak muncul" in _b13[_X[1]]["note"] and _db13.get(_X[1])[0] == core.TIDAK_BISA)
check("Alur WhatsApp: hanya yang layak diunduh", sorted(_dl13) == sorted([_X[0], _X[2], _X[3], _X[4]]), str(_dl13))
check("Alur WhatsApp: foto tidak ditemukan di grup -> tetap FOTO_HILANG dengan catatan, tidak didaftarkan",
      _b13[_X[3]]["state"] == RUN.FOTO_HILANG and _b13[_X[3]]["note"] and all(c[0] != _X[3] for c in _fw13.calls))
check("Alur WhatsApp: foto yang diunduh dianalisis; TOLAK didaftarkan dengan foto yang benar, TIDAK masuk Daftar Periksa",
      [c[0] for c in _fw13.calls] == [_X[0]] and _fw13.calls[0][1] == "Penerima Menolak Menerima Paket" and _fw13.calls[0][2].endswith(_X[0] + ".jpg") and
      _b13[_X[0]]["state"] == RUN.BERHASIL and _b13[_X[2]]["state"] == RUN.PERIKSA, str((_fw13.calls, [_b13[x]["state"] for x in _X])))
check("Alur WhatsApp: urutan daftar tidak berubah", [i["awb"] for i in sorted(_c13.items, key=lambda i: i["urut"])] == _X)
check("Alur WhatsApp: pesan akhir memuat hasil pendaftaran", "1" in _c13.last, _c13.last)

# batas 'uji dulu': hanya sebanyak itu yang dicek dan diunduh
_searched13.clear(); _dl13.clear()
_db14 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl14.db"))
_f14 = tempfile.mkdtemp()
_app14 = _FApp(_db14, _FWorker({}))
_app14.pod_group, _app14.save_cfg = "", lambda: None
_app14.pod_state.update(jeda=0.0)
_app14.m4_state["active"] = _L5.ActiveList(_db14)
_app14.m4_state["active"].create("WA2", _R5.parse_text(" ".join(_X)), _L5.SRC_WA)
_app14.m4_state["pod_folder"] = _f14
_c14 = CTL.RunCtl(_app14)
_c14.prepare()
_c14.start(register=False, analyse=False, limit=2, fetch=True, check=True)
_app14.drive(lambda: not _c14.busy(), 40)
check("Alur WhatsApp: batas uji 2 -> hanya 2 resi dicek", len(_searched13) == 2, str(_searched13))

# tanpa cek (check=False) langsung unduh; popup di JMS menghentikan sebelum unduh
_searched13.clear(); _dl13.clear()


def _pop_search(w, awb, factor=1.0):
    raise CTL.automation_mod_popup("popup") if hasattr(CTL, "automation_mod_popup") else __import__("automation").PopupBlocked("popup")


CTL.JMS.search_awb = _pop_search
_db15 = core.DB(os.path.join(tempfile.mkdtemp(), "ctl15.db"))
_app15 = _FApp(_db15, _FWorker({}))
_app15.pod_group, _app15.save_cfg = "", lambda: None
_app15.pod_state.update(jeda=0.0)
_app15.m4_state["active"] = _L5.ActiveList(_db15)
_app15.m4_state["active"].create("WA3", _R5.parse_text(" ".join(_X[:2])), _L5.SRC_WA)
_app15.m4_state["pod_folder"] = tempfile.mkdtemp()
_c15 = CTL.RunCtl(_app15)
_v15 = _View(); _c15.attach("t", _v15)
_c15.prepare()
_c15.start(register=True, analyse=True, fetch=True, check=True)
_app15.drive(lambda: not _c15.busy(), 40)
check("Alur WhatsApp: popup JMS saat cek -> berhenti dengan peringatan, tidak ada unduhan", not _dl13 and "alert" in _v15.kinds() and _app15.running is False, str(_c15.last))
CTL.JMS.search_awb, wa_pod.run_job, pv.analyse_file = _real_search, _real_run_job, _real_an
check("WhatsApp: daftar dari WhatsApp diberi nama bertanggal", _L5.default_name(_L5.SRC_WA).startswith("WhatsApp "))

# ------------------------------------------------------------------ v0.21.0: urutan cetak Print Resi
import printbot as _PB
_rows = [dict(resi="JY0000000001", raw="a", valid=True, dup=False), dict(resi="JY0000000002", raw="b", valid=True, dup=False),
         dict(resi="JY0000000001", raw="c", valid=True, dup=True), dict(resi="XX", raw="d", valid=False, dup=False, why="salah"),
         dict(resi="JY0000000003", raw="e", valid=True, dup=False)]
_plan = _PB.build_plan(_rows, printed=("JY0000000002",))
_fw = _PB.print_order([x for x in _plan if x["status"] == _PB.PR_TODO], False)
_rv = _PB.print_order([x for x in _plan if x["status"] == _PB.PR_TODO], True)
check("Urutan Asli: urutan Excel dipertahankan", [x["urut"] for x in _fw] == [1, 5])
check("Balik Urutan: hanya urutan kerja dibalik, nomor urut Excel tetap", [x["urut"] for x in _rv] == [5, 1] and [x["resi"] for x in _rv] == ["JY0000000003", "JY0000000001"])
check("Balik Urutan: resi ganda tetap 'Resi ganda' (resi teratas yang dipakai), salah baca & sudah tercetak tidak ikut",
      [x["status"] for x in _plan] == [_PB.PR_TODO, _PB.PR_OK, _PB.PR_DUP, _PB.PR_BAD, _PB.PR_TODO] and _plan[2]["note"] == "Resi ganda di Excel")
check("Balik Urutan: daftar asli tidak berubah (salinan baru)", [x["urut"] for x in _plan] == [1, 2, 3, 4, 5])

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
