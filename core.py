"""Logika inti J&T Retur by aLeMax: Excel, foto POD, database SQLite, laporan."""
import os
import re
import sqlite3
import threading
import datetime as dt
from openpyxl import load_workbook, Workbook

APP_NAME = "Dadju Retur"
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "JTReturByAleMax")
PROFILE_DIR = os.path.join(DATA_DIR, "chrome-profile")
DB_PATH = os.path.join(DATA_DIR, "retur.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
SELECTORS_PATH = os.path.join(DATA_DIR, "selectors.json")
os.makedirs(DATA_DIR, exist_ok=True)

# Status
BERHASIL = "BERHASIL"
GAGAL = "GAGAL"
DUPLIKAT = "DUPLIKAT"
BELUM = "BELUM DIPROSES"
PERIKSA = "PERLU PEMERIKSAAN"
ALASAN_KOSONG = "ALASAN KOSONG"
ALASAN_ASING = "ALASAN TIDAK DIKENALI"
FOTO_HILANG = "FOTO TIDAK DITEMUKAN"
TIDAK_BISA = "TIDAK DAPAT REGISTRASI RETUR"
RESI_BURUK = "RESI TIDAK VALID"
SUDAH_JMS = "SUDAH TERDAFTAR DI JMS"          # JMS menolak karena resi sudah didaftarkan retur (bukan oleh bot ini)
MENUNGGU_SCAN = "MENUNGGU SCAN BERMASALAH"    # JMS: belum ada scan paket bermasalah; dicek ulang berkala
UNGGAH_ULANG = "UNGGAH FOTO GAGAL"             # unggah foto gagal SEBELUM Simpan: dicoba ulang otomatis (nilai sementara, tidak disimpan)
DONE = (BERHASIL, SUDAH_JMS)                   # keadaan selesai: tidak boleh didaftarkan lagi


def is_done(status):
    """Resi dengan status ini tidak boleh dikerjakan lagi (sudah berhasil, atau sudah terdaftar di JMS)."""
    return status in DONE

import reasons
import resi as resi_std

DD_TIDAK_DIHUBUNGI = reasons.DD_TIDAK_DIHUBUNGI
DD_MENOLAK_PAKET = reasons.DD_MENOLAK_PAKET


def map_reason(text, cfg=None):
    """Return (dropdown, status_masalah_atau_None, remark, warn) memakai reasons.json."""
    r = reasons.resolve(text, cfg or reasons.load())
    prob = {"empty": ALASAN_KOSONG, "unknown": ALASAN_ASING,
            "empty_stop": PERIKSA, "unknown_stop": PERIKSA}.get(r["problem"])
    return r["dropdown"], prob, r["remark"], r["warn"], r["problem"]


def read_excel(path):
    """Baca kolom A (AWB) dan B (alasan). Mulai baris 1 bila A1 berisi nomor resi, mulai baris 2 bila A1 berisi
    judul/header (aturan 25 Des). File asli tidak diubah.
    Memakai lembar aktif; jika lembar itu tidak berisi AWB, coba lembar lain."""
    wb = load_workbook(path, read_only=True, data_only=True)
    sheets = [wb.active] + [s for s in wb.worksheets if s.title != wb.active.title]
    rows = []
    for ws in sheets:
        rows, seen = [], set()
        for i, r in enumerate(ws.iter_rows(min_row=1, max_col=2, values_only=True), 1):
            v = r[0]
            if i == 1 and not resi_std.cell_is_resi(v):
                continue                 # A1 = judul/header: mulai dari A2
            if isinstance(v, float) and v.is_integer():
                v = int(v)  # resi angka (mis. 13xxxxxxxx) yang tersimpan sebagai angka di Excel: jangan jadi "123.0"
            awb = str(v).strip() if v is not None else ""
            reason = str(r[1]).strip() if len(r) > 1 and r[1] is not None else ""
            if not awb:
                continue
            rows.append({"awb": awb, "reason": reason, "dup": awb in seen})
            seen.add(awb)
        if rows:
            break
    wb.close()
    return rows


_PHOTO_CACHE = {}


def _photo_index(folder):
    """Daftar isi folder disimpan sementara (dibaca ulang bila folder berubah), agar ribuan AWB tidak
    membaca folder yang sama berulang-ulang."""
    try:
        mt = os.stat(folder).st_mtime_ns
    except OSError:
        return {}
    hit = _PHOTO_CACHE.get(folder)
    if hit and hit[0] == mt:
        return hit[1]
    files = {f.lower(): f for f in os.listdir(folder)}
    _PHOTO_CACHE.clear()
    _PHOTO_CACHE[folder] = (mt, files)
    return files


def find_photo(folder, awb):
    """Nama foto harus sama persis dengan AWB. Utamakan .jpg, lalu .jpeg."""
    if not folder or not os.path.isdir(folder):
        return None
    files = _photo_index(folder)
    for ext in (".jpg", ".jpeg"):
        k = (awb + ext).lower()
        if k in files:
            return os.path.join(folder, files[k])
    for ext in (".jpg", ".jpeg"):  # foto baru yang belum masuk daftar sementara (waktu folder belum berubah)
        p = os.path.join(folder, awb + ext)
        if os.path.isfile(p):
            _PHOTO_CACHE.clear()
            return p
    return None


class DB:
    def __init__(self, path=DB_PATH):
        self.lock = threading.RLock()
        self.c = sqlite3.connect(path, timeout=30, check_same_thread=False)
        self.c.execute("""CREATE TABLE IF NOT EXISTS awb(
            awb TEXT PRIMARY KEY, urut INTEGER, reason TEXT, status TEXT,
            note TEXT, updated TEXT)""")
        import registry
        registry.ensure_tables(self.c)
        self.c.commit()

    def get(self, awb):
        with self.lock:
            return self.c.execute("SELECT status, note FROM awb WHERE awb=?", (awb,)).fetchone()

    def set(self, awb, urut, reason, status, note="", touch=True, sync=True):
        """sync=False: tanda yang berasal dari registry bersama tidak dikirim balik ke server (hindari putaran).
        touch=False: bila baris sudah ada, hanya urut/alasan yang diperbarui; status, keterangan dan
        waktu proses (kolom updated) TIDAK diubah, supaya Validasi tidak menggeser tanggal laporan."""
        with self.lock:
            if not touch and self.c.execute("SELECT 1 FROM awb WHERE awb=?", (awb,)).fetchone():
                self.c.execute("UPDATE awb SET urut=?, reason=? WHERE awb=?", (urut, reason, awb))
                self.c.commit()
                return
            self.c.execute("""INSERT INTO awb(awb,urut,reason,status,note,updated) VALUES(?,?,?,?,?,?)
                ON CONFLICT(awb) DO UPDATE SET urut=excluded.urut, reason=excluded.reason,
                status=excluded.status, note=excluded.note, updated=excluded.updated""",
                           (awb, urut, reason, status, note, dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            if sync and status in DONE:                  # antrean registry ditulis dalam transaksi yang SAMA dengan status
                import registry
                registry.enqueue_tx(self.c, awb, status)
            self.c.commit()

    def all(self):
        with self.lock:
            return self.c.execute("SELECT urut, awb, reason, status, note, updated FROM awb ORDER BY urut").fetchall()


def validate(rows, folder, db):
    """Hasilkan daftar item siap tampil: awb, reason, dropdown, photo, status, note."""
    items = []
    rcfg = reasons.load()
    for i, r in enumerate(rows, 1):
        valid, why = resi_std.check(r["awb"])
        if valid:
            r["awb"] = resi_std.normalize(r["awb"])
        dd, err, remark, warn, prob = map_reason(r["reason"], rcfg)
        photo = find_photo(folder, r["awb"])
        prev = db.get(r["awb"])
        status, note = BELUM, ""
        if prev and prev[0] in DONE:
            status = prev[0]
            note = "Sudah berhasil sebelumnya, dilewati" if status == BERHASIL else "Sudah terdaftar di JMS, dilewati"
        elif r["dup"]:
            status, note = DUPLIKAT, "AWB ganda di Excel"
        elif not valid:
            status, note = RESI_BURUK, why or "Nomor resi salah"
        elif err:
            status = err
            note = ("Alasan Excel kosong" if prob.startswith("empty") else "Alasan di Excel: '%s' tidak dikenali" % r["reason"])
            if prob.endswith("_stop"):
                note += " (pengaturan: berhenti dan tanya)"
        elif not photo:
            status, note = FOTO_HILANG, "Foto AWB .jpg/.jpeg tidak ditemukan"
        elif warn:
            note = warn
        items.append({"urut": i, "awb": r["awb"], "reason": r["reason"], "dropdown": dd, "remark": remark,
                      "photo": photo, "status": status, "note": note})
        if not r["dup"] and not (prev and prev[0] in DONE):
            same = bool(prev) and prev[0] == status and (prev[1] or "") == (note or "")
            db.set(r["awb"], i, r["reason"], status, note, touch=not same)
    return items


def report_dates(db):
    """Daftar (tanggal, jumlah AWB) dari kolom 'updated', terbaru dulu."""
    with db.lock:
        return db.c.execute("SELECT substr(updated,1,10) d, COUNT(*) FROM awb "
                            "GROUP BY d ORDER BY d DESC").fetchall()


def select_rows(db, dates=None, awbs=None, hide_belum=False):
    """dates: None = semua, atau koleksi 'YYYY-MM-DD'. awbs: None atau koleksi AWB (Excel terpilih)."""
    out = []
    ds = set(dates) if dates is not None else None   # kumpulan kosong = tidak ada tanggal terpilih = tidak ada data
    aw = set(awbs) if awbs is not None else None
    for r in db.all():
        if ds is not None and (r[5] or "")[:10] not in ds:
            continue
        if aw is not None and r[1] not in aw:
            continue
        if hide_belum and r[3] == BELUM:
            continue
        out.append(r)
    return out


def _style_sheet(ws, header=True, wrap_col=None, max_width=70):
    """Lebar kolom menyesuaikan isi terpanjang (tidak terpotong), judul tebal, teks panjang dilipat."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    for col in ws.columns:
        longest = 0
        for c in col:
            v = "" if c.value is None else str(c.value)
            longest = max(longest, max((len(x) for x in v.split("\n")), default=0))
        width = min(max(longest + 3, 10), max_width)
        ws.column_dimensions[get_column_letter(col[0].column)].width = width
    if header:
        fill = PatternFill("solid", fgColor="DDE7F3")
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = fill
        ws.freeze_panes = "A2"
    else:
        for c in ws["A"]:
            c.font = Font(bold=True)
    if wrap_col:
        for row in ws.iter_rows(min_row=2):
            cell = row[wrap_col - 1]
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def export_report(db, out_dir, dates=None, awbs=None, hide_belum=False):
    rows = select_rows(db, dates, awbs, hide_belum)
    wb = Workbook()
    s = wb.active
    s.title = "Ringkasan"
    cnt = lambda *st: sum(1 for r in rows if r[3] in st)
    bermasalah = cnt(PERIKSA, ALASAN_KOSONG, ALASAN_ASING, FOTO_HILANG, TIDAK_BISA, RESI_BURUK)
    for line in [("Total AWB", len(rows)), ("Berhasil", cnt(BERHASIL)), ("Gagal", cnt(GAGAL)),
                 ("Duplikat", cnt(DUPLIKAT)), ("Bermasalah", bermasalah), ("Belum diproses", cnt(BELUM)),
                 ("Sudah terdaftar di JMS", cnt(SUDAH_JMS)), ("Menunggu scan bermasalah", cnt(MENUNGGU_SCAN))]:
        s.append(line)
    d = wb.create_sheet("Detail AWB")
    d.append(["No", "AWB", "Alasan Excel", "Status", "Keterangan", "Waktu proses"])
    for n, r in enumerate(rows, 1):
        d.append([n] + list(r[1:]))
    _style_sheet(s, header=False, wrap_col=None)
    _style_sheet(d, header=True, wrap_col=5)
    if dates and len(dates) == 1:
        tag = sorted(dates)[0]
    elif dates:
        ds = sorted(dates)
        tag = "%s_sd_%s" % (ds[0], ds[-1])
    else:
        tag = dt.date.today().strftime("%Y-%m-%d")
    path = os.path.join(out_dir, "LAPORAN_RETUR_%s.xlsx" % tag)
    wb.save(path)
    return path


def cleanup_diagnostics(days=14, max_bytes=1_000_000, keep_bytes=200_000):
    """Berkas diagnosa (tangkapan layar/HTML halaman JMS, jejak) bisa memuat data pelanggan dan tidak boleh
    menumpuk: hapus yang lebih tua dari `days` hari; log yang membesar dipangkas ke bagian akhirnya."""
    import time as _t
    old = _t.time() - days * 86400
    try:
        names = os.listdir(DATA_DIR)
    except OSError:
        return
    for n in names:
        path = os.path.join(DATA_DIR, n)
        try:
            if not os.path.isfile(path):
                continue
            low = n.lower()
            if (low.startswith("debug_") or low.endswith("_diagnosa.json") or low == "print_diagnosa.png") \
                    and os.path.getmtime(path) < old:
                os.remove(path)
            elif low in ("popup_log.txt", "upload_trace.txt", "print_diagnosa.txt", "pod_trace.txt", "error.log") \
                    and os.path.getsize(path) > max_bytes:
                with open(path, "rb") as fh:
                    fh.seek(-keep_bytes, os.SEEK_END)
                    tail = fh.read()
                with open(path, "wb") as fh:
                    fh.write(tail)
        except OSError:
            pass
