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

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
