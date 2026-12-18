"""Menu 4 "POD → Retur", Tahap 1: logika Mode Uji Akurasi (tanpa Tkinter dan tanpa jaringan).

Pengguna menaruh foto POD yang jawabannya sudah diketahui ke dalam dua folder:
  TOLAK                  foto yang penerimanya membalas atau memegang paket
  TIDAK_BISA_DIHUBUNGI   foto yang hanya berisi pesan kurir
Setiap foto dianalisis oleh podvision (di komputer ini saja), lalu hasilnya dibandingkan dengan nama foldernya.
Hasil disimpan di tabel `uji_akurasi` pada database lokal, sehingga foto yang sama (berkas, ukuran, waktu ubah, dan
versi mesin sama) tidak dianalisis dua kali dan uji bisa dilanjutkan setelah aplikasi ditutup.
"""
import datetime as dt
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import podvision as pv

EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
TOLAK, TIDAK = pv.TOLAK, pv.TIDAK
BENAR, SALAH, PERIKSA = "BENAR", "SALAH", "PERIKSA"      # penilaian (kunci internal)
NEED_FOR_1PCT = 299                                      # 1-(0.05)^(1/299) = 0,99%: foto benar semua agar batas salah < 1%

DEC_ID = {TOLAK: "Tolakan", TIDAK: "Tidak bisa dihubungi", pv.PERIKSA: "Perlu periksa"}
EVID_ID = {"balasan": "Ada balasan penerima (sisi kiri)",
           "celah": "Balasan ditemukan di sela pesan kurir",
           "orang": "Foto penerima memegang paket",
           "sepi": "Hanya pesan kurir, sisi kiri kosong",
           "isi-di-kiri": "Ada coretan di sisi kiri, ragu",
           "balasan-resi-lain": "Balasan untuk resi lain, periksa",
           "panel-tak-dikenal": "Layar chat tidak dikenali",
           "gagal-baca": "Foto tidak bisa dibaca"}


def _natkey(s):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", str(s))]


def dir_label(name):
    """Nama folder -> TOLAK / TIDAK / None. Huruf besar-kecil, spasi, garis bawah, dan tanda hubung diabaikan."""
    n = re.sub(r"[\s_\-.]+", "", str(name)).lower()
    if n.startswith("tolak"):
        return TOLAK
    if n.startswith("tidak"):
        return TIDAK
    return None


def _photos(root):
    out = []
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            if f.lower().endswith(EXTS):
                out.append(os.path.join(dp, f))
    out.sort(key=lambda p: _natkey(os.path.relpath(p, root)))
    return out


def scan(folder):
    """(daftar_item, info). Folder yang dipilih berisi subfolder TOLAK dan/atau TIDAK_BISA_DIHUBUNGI, atau folder
    yang dipilih sendiri bernama seperti itu. Foto di dalam subfolder-nya ikut dihitung."""
    items = []
    info = {"dirs": {}, "counts": {TOLAK: 0, TIDAK: 0}}
    if not folder or not os.path.isdir(folder):
        return items, info
    found = {}
    try:
        for d in sorted(os.listdir(folder), key=_natkey):
            p = os.path.join(folder, d)
            lab = dir_label(d) if os.path.isdir(p) else None
            if lab and lab not in found:
                found[lab] = (d, p)
    except OSError:
        pass
    if not found:
        base = os.path.basename(os.path.normpath(folder))
        lab = dir_label(base)
        if lab:
            found[lab] = (base, folder)
    for lab in (TOLAK, TIDAK):
        if lab not in found:
            continue
        d, p = found[lab]
        ps = _photos(p)
        info["dirs"][lab] = d
        info["counts"][lab] = len(ps)
        for fp in ps:
            items.append(dict(path=fp, name=os.path.relpath(fp, p).replace("\\", "/"), label=lab, decision="",
                              evidence="", grade="", secs=0.0, cached=False, detail=""))
    return items, info


def grade(label, decision):
    """TOLAK/TIDAK yang sama dengan label = BENAR, berbeda = SALAH; PERIKSA (atau selain itu) = PERIKSA."""
    if decision in (TOLAK, TIDAK):
        return BENAR if decision == label else SALAH
    return PERIKSA


def summarize(items):
    S = {"total": len(items), "done": 0, "ok": 0, "bad": 0, "chk": 0, "secs": 0.0, "cls": {}}
    for lab in (TOLAK, TIDAK):
        S["cls"][lab] = dict(n=0, done=0, ok=0, bad=0, chk=0, ub=None)
    for it in items:
        c = S["cls"][it["label"]]
        c["n"] += 1
        if not it["decision"]:
            continue
        S["done"] += 1
        c["done"] += 1
        S["secs"] += float(it.get("secs") or 0.0)
        k = {BENAR: "ok", SALAH: "bad"}.get(it["grade"], "chk")
        S[k] += 1
        c[k] += 1
    for c in S["cls"].values():
        c["ub"] = pv.upper_bound(c["bad"], c["done"]) if c["done"] else None
    S["avg"] = S["secs"] / S["done"] if S["done"] else 0.0
    return S


# ------------------------------------------------------------------ penyimpanan hasil (SQLite)
def _ver():
    return "%s|%s" % (pv.ENGINE_VER, pv.INK_T)


def ensure_table(db):
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS uji_akurasi(
            path TEXT PRIMARY KEY, label TEXT, decision TEXT, evidence TEXT, secs REAL,
            size INTEGER, mtime REAL, ver TEXT, ts TEXT, detail TEXT)""")
        db.c.commit()


def cache_get(db, path, size, mtime):
    with db.lock:
        return db.c.execute("SELECT decision, evidence, secs, detail FROM uji_akurasi "
                            "WHERE path=? AND size=? AND mtime=? AND ver=?", (path, size, mtime, _ver())).fetchone()


def cache_put(db, it, size, mtime):
    with db.lock:
        db.c.execute("INSERT OR REPLACE INTO uji_akurasi(path,label,decision,evidence,secs,size,mtime,ver,ts,detail) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (it["path"], it["label"], it["decision"], it["evidence"], it["secs"], size, mtime, _ver(),
                      dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), it.get("detail", "")))
        db.c.commit()


def cache_clear(db, paths):
    with db.lock:
        db.c.executemany("DELETE FROM uji_akurasi WHERE path=?", [(p,) for p in paths])
        db.c.commit()


def load_cached(db, items):
    """Isi item dengan hasil lama dari database (tanpa menganalisis). Kembalikan jumlah item yang terisi."""
    n = 0
    for it in items:
        if it["decision"]:
            continue
        try:
            st = os.stat(it["path"])
        except OSError:
            continue
        r = cache_get(db, it["path"], st.st_size, st.st_mtime)
        if r:
            it.update(decision=r[0], evidence=r[1], secs=float(r[2] or 0.0), detail=r[3] or "", cached=True)
            it["grade"] = grade(it["label"], it["decision"])
            n += 1
    return n


# ------------------------------------------------------------------ menjalankan uji
def run_batch(items, db, workers, stop, out):
    """Analisis semua item yang belum punya keputusan memakai `workers` pekerja paralel. Hasil dikirim ke antrean
    `out` (queue.Queue) agar tampilan (utas utama) yang memprosesnya: ("item", item) tiap foto selesai, lalu
    ("end", None), atau ("fatal", pesan) bila komponen pembaca foto tidak tersedia. `stop` = threading.Event."""
    todo = [it for it in items if not it["decision"]]
    fatal = []

    def fill(it, r, cached):
        it["decision"] = r["decision"]
        it["evidence"] = r["evidence"]
        it["secs"] = float(r.get("secs") or 0.0)
        it["cached"] = cached
        extra = {k: v for k, v in r.items() if k not in ("decision", "evidence", "secs", "engine")}
        it["detail"] = json.dumps(extra, ensure_ascii=False) if extra else ""
        it["grade"] = grade(it["label"], it["decision"])

    def one(it):
        if stop.is_set():
            return
        try:
            st = os.stat(it["path"])
        except OSError as e:
            fill(it, dict(decision=pv.PERIKSA, evidence="gagal-baca", secs=0.0, error=str(e)[:80]), False)
            out.put(("item", it))
            return
        c = cache_get(db, it["path"], st.st_size, st.st_mtime)
        if c:
            it.update(decision=c[0], evidence=c[1], secs=float(c[2] or 0.0), detail=c[3] or "", cached=True)
            it["grade"] = grade(it["label"], it["decision"])
        else:
            r = pv.analyse_file(it["path"], stop.is_set)
            fill(it, r, False)
            cache_put(db, it, st.st_size, st.st_mtime)
        out.put(("item", it))

    def guarded(it):
        try:
            one(it)
        except pv.Cancelled:
            pass
        except pv.VisionUnavailable as e:
            fatal.append(str(e))
            stop.set()
        except Exception as e:   # satu foto bermasalah tidak boleh menghentikan seluruh uji
            try:
                fill(it, dict(decision=pv.PERIKSA, evidence="gagal-baca", secs=0.0,
                              error="%s: %s" % (type(e).__name__, str(e)[:80])), False)
                out.put(("item", it))
            except Exception:
                pass

    try:
        with ThreadPoolExecutor(max_workers=max(1, int(workers))) as ex:
            list(ex.map(guarded, todo))
    finally:
        out.put(("fatal", fatal[0]) if fatal else ("end", None))


def worker_count(level, cpus=None):
    """level 1 = hemat, 2 = seimbang, 3 = cepat."""
    cpus = cpus or os.cpu_count() or 2
    return {1: 1, 2: min(2, cpus), 3: max(1, min(4, cpus))}.get(int(level), 2)


# ------------------------------------------------------------------ laporan Excel
def pct(x, lang_id=True):
    s = "%.1f" % (100.0 * x)
    return s.replace(".", ",") if lang_id else s


def export_xlsx(items, S, out_dir, folder=""):
    """Laporan Uji Akurasi: sheet Ringkasan, Detail, dan Perlu Dicek (hanya SALAH dan PERIKSA). Lebar kolom otomatis."""
    from openpyxl import Workbook
    import core
    wb = Workbook()
    s = wb.active
    s.title = "Ringkasan"
    s.append(("Laporan Uji Akurasi POD", ""))
    s.append(("Dibuat", dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
    s.append(("Mesin analisis", _ver()))
    s.append(("Folder uji", folder))
    s.append(("Total foto", S["total"]))
    s.append(("Sudah dianalisis", S["done"]))
    s.append(("Benar", S["ok"]))
    s.append(("Salah", S["bad"]))
    s.append(("Perlu periksa", S["chk"]))
    s.append(("Rata-rata detik per foto", round(S["avg"], 2)))
    for lab, nm in ((TOLAK, "Foto TOLAK"), (TIDAK, "Foto TIDAK_BISA_DIHUBUNGI")):
        c = S["cls"][lab]
        s.append((nm + " - jumlah dianalisis", c["done"]))
        s.append((nm + " - benar", c["ok"]))
        s.append((nm + " - salah", c["bad"]))
        s.append((nm + " - perlu periksa", c["chk"]))
        s.append((nm + " - batas atas laju salah (keyakinan 95%)",
                  "" if c["ub"] is None else "%s%%" % pct(c["ub"])))
    s.append(("Catatan", "Batas atas dihitung dari jumlah foto uji; makin banyak foto, makin ketat. "
                         "Agar batas atas di bawah 1%% diperlukan sedikitnya %d foto per kelompok tanpa satu pun salah."
                         % NEED_FOR_1PCT))
    head = ["No", "Berkas", "Seharusnya", "Hasil bot", "Penilaian", "Bukti", "Detik"]

    def row(n, it):
        return [n, it["name"], DEC_ID.get(it["label"], it["label"]), DEC_ID.get(it["decision"], ""),
                it["grade"] or "", EVID_ID.get(it["evidence"], it["evidence"]), round(it["secs"], 2)]
    d = wb.create_sheet("Detail")
    d.append(head)
    for n, it in enumerate(items, 1):
        d.append(row(n, it))
    w = wb.create_sheet("Perlu Dicek")
    w.append(head)
    for n, it in enumerate(items, 1):
        if it["decision"] and it["grade"] in (SALAH, PERIKSA):
            w.append(row(n, it))
    core._style_sheet(s, header=False, wrap_col=None)
    core._style_sheet(d, header=True, wrap_col=6)
    core._style_sheet(w, header=True, wrap_col=6)
    path = os.path.join(out_dir, "LAPORAN_UJI_AKURASI_%s.xlsx" % dt.datetime.now().strftime("%Y-%m-%d_%H%M"))
    wb.save(path)
    return path
