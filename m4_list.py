"""Menu 4 "POD → Retur", Tahap 2: daftar resi (dari Excel atau Input Resi Manual) yang tersimpan di database lokal.
Tanpa Tkinter dan tanpa jaringan, sehingga seluruh logikanya bisa diuji tanpa tampilan.

Aturan dari instruksi 14 Des:
  - Excel hanya perlu kolom resi (tidak ada kolom alasan); datanya tersimpan dan dapat dipakai lagi tanpa unggah ulang.
  - Input Resi Manual: sampai 1.000 resi, ditempel, aneka pemisah, duplikat dibuang satu yang tersisa, divalidasi dengan
    aturan resi GLOBAL (resi.py: valid / tidak valid / tidak lengkap / tidak terbaca).
  - Daftar bisa dikelola (tambah, hapus, ubah) sebelum diproses; Excel dan manual memakai mekanisme yang sama.
  - Resi yang sudah BERHASIL diregistrasi (tabel `awb`, database pusat registrasi) dilewati otomatis; yang gagal boleh diulang.
  - Resi yang bukan "valid" tidak pernah ikut diproses otomatis; hanya ditandai untuk diperiksa manual.

Seluruh perubahan langsung disimpan (SQLite), jadi tidak ada yang hilang saat aplikasi ditutup. Keadaan tiap resi
(valid dan seterusnya) TIDAK disimpan, melainkan dinilai ulang saat daftar dibuka, sehingga perubahan Menu Format Resi
langsung berlaku.
"""
import datetime as dt
import os

import resi as R

T_LIST = "m4_daftar"
T_ITEM = "m4_daftar_resi"
SRC_EXCEL, SRC_MANUAL, SRC_WA = "excel", "manual", "wa"
MAX_MANUAL = R.MAX_MANUAL
DONE = "BERHASIL"                  # status di tabel awb yang berarti resi sudah diregistrasi (dilewati)
F_ALL, F_DONE = "all", "done"      # filter tampilan di samping empat keadaan resi
FILTERS = (F_ALL,) + R.STATES + (F_DONE,)


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def default_name(source, now=None):
    now = now or dt.datetime.now()
    return "%s %s" % ({SRC_EXCEL: "Excel", SRC_WA: "WhatsApp"}.get(source, "Manual"), now.strftime("%d-%m-%Y %H:%M"))


def ensure_tables(db):
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS m4_daftar(
            id INTEGER PRIMARY KEY AUTOINCREMENT, nama TEXT NOT NULL, sumber TEXT, dibuat TEXT, diubah TEXT)""")
        db.c.execute("""CREATE TABLE IF NOT EXISTS m4_daftar_resi(
            daftar_id INTEGER NOT NULL, urut INTEGER NOT NULL, resi TEXT NOT NULL, raw TEXT,
            PRIMARY KEY(daftar_id, resi))""")
        db.c.execute("CREATE INDEX IF NOT EXISTS m4_daftar_resi_urut ON m4_daftar_resi(daftar_id, urut)")
        db.c.commit()


# ------------------------------------------------------------------ daftar tersimpan
def create_list(db, name, entries, source):
    """Buat daftar baru dari entri hasil resi.parse_text / read_resi_file. Return id daftar."""
    name = (name or "").strip() or default_name(source)
    now = _now()
    with db.lock:
        cur = db.c.execute("INSERT INTO m4_daftar(nama,sumber,dibuat,diubah) VALUES(?,?,?,?)", (name, source, now, now))
        lid = cur.lastrowid
        seen, rows = set(), []
        for e in entries:
            if e["resi"] in seen:
                continue
            seen.add(e["resi"])
            rows.append((lid, len(rows) + 1, e["resi"], e.get("raw") or e["resi"]))
        db.c.executemany("INSERT OR IGNORE INTO m4_daftar_resi(daftar_id,urut,resi,raw) VALUES(?,?,?,?)", rows)
        db.c.commit()
    return lid


def list_info(db, lid):
    with db.lock:
        r = db.c.execute("SELECT id, nama, sumber, dibuat, diubah FROM m4_daftar WHERE id=?", (lid,)).fetchone()
    return dict(id=r[0], nama=r[1], sumber=r[2], dibuat=r[3], diubah=r[4]) if r else None


def all_lists(db, cfg=None):
    """Semua daftar tersimpan, yang terbaru diubah di atas: id, nama, sumber, dibuat, diubah, n (jumlah resi),
    n_valid (jumlah resi valid menurut aturan resi yang berlaku sekarang)."""
    cfg = cfg or R.load()
    with db.lock:
        heads = db.c.execute("SELECT id, nama, sumber, dibuat, diubah FROM m4_daftar "
                             "ORDER BY diubah DESC, id DESC").fetchall()
        cnt = {}
        for lid, resi in db.c.execute("SELECT daftar_id, resi FROM m4_daftar_resi"):
            c = cnt.setdefault(lid, [0, 0])
            c[0] += 1
            c[1] += R.reclassify(resi, cfg)["state"] == R.ST_VALID
    return [dict(id=h[0], nama=h[1], sumber=h[2], dibuat=h[3], diubah=h[4],
                 n=cnt.get(h[0], [0, 0])[0], n_valid=cnt.get(h[0], [0, 0])[1]) for h in heads]


def rename_list(db, lid, name):
    name = (name or "").strip()
    if not name:
        return False
    with db.lock:
        db.c.execute("UPDATE m4_daftar SET nama=?, diubah=? WHERE id=?", (name, _now(), lid))
        db.c.commit()
    return True


def delete_list(db, lid):
    with db.lock:
        db.c.execute("DELETE FROM m4_daftar_resi WHERE daftar_id=?", (lid,))
        db.c.execute("DELETE FROM m4_daftar WHERE id=?", (lid,))
        db.c.commit()


# ------------------------------------------------------------------ isi satu daftar
def _touch(db, lid):
    db.c.execute("UPDATE m4_daftar SET diubah=? WHERE id=?", (_now(), lid))


def get_items(db, lid, cfg=None):
    """Isi daftar berurutan; keadaan tiap resi dinilai ulang dengan aturan resi yang berlaku sekarang."""
    cfg = cfg or R.load()
    with db.lock:
        rows = db.c.execute("SELECT resi, raw, urut FROM m4_daftar_resi WHERE daftar_id=? ORDER BY urut", (lid,)).fetchall()
    out = []
    for resi, raw, urut in rows:
        v = R.reclassify(resi, cfg)
        v["raw"], v["urut"] = raw or resi, urut
        v["resi"] = resi                   # tampilkan persis yang tersimpan
        out.append(v)
    return out


def add_entries(db, lid, entries):
    """Tambahkan entri ke akhir daftar. Resi yang sudah ada dilewati. Return (ditambah, sudah_ada)."""
    with db.lock:
        top = db.c.execute("SELECT COALESCE(MAX(urut),0) FROM m4_daftar_resi WHERE daftar_id=?", (lid,)).fetchone()[0]
        add = skip = 0
        for e in entries:
            cur = db.c.execute("INSERT OR IGNORE INTO m4_daftar_resi(daftar_id,urut,resi,raw) VALUES(?,?,?,?)",
                               (lid, top + add + 1, e["resi"], e.get("raw") or e["resi"]))
            if cur.rowcount:
                add += 1
            else:
                skip += 1
        if add:
            _touch(db, lid)
        db.c.commit()
    return add, skip


def remove_items(db, lid, resis):
    resis = list(dict.fromkeys(resis))
    with db.lock:
        n = 0
        for i in range(0, len(resis), 400):
            ch = resis[i:i + 400]
            cur = db.c.execute("DELETE FROM m4_daftar_resi WHERE daftar_id=? AND resi IN (%s)" % ",".join("?" * len(ch)),
                               [lid] + ch)
            n += cur.rowcount
        if n:
            _touch(db, lid)
        db.c.commit()
    return n


def clear_items(db, lid):
    with db.lock:
        cur = db.c.execute("DELETE FROM m4_daftar_resi WHERE daftar_id=?", (lid,))
        _touch(db, lid)
        db.c.commit()
        return cur.rowcount


def replace_item(db, lid, old, new_text, cfg=None):
    """Ubah satu resi. Teks baru dibaca dengan aturan yang sama; bila isinya beberapa resi, yang pertama menggantikan
    posisi lama dan sisanya ditambahkan di akhir. Resi baru yang sudah ada di daftar menggabungkan (yang lama dibuang).
    Return {"ok", "merged", "added", "resi"}; ok=False bila teks baru kosong."""
    cfg = cfg or R.load()
    items = R.parse_text(new_text, cfg)["items"]
    if not items:
        n = R.normalize(R._fold(new_text))
        if not n:
            return dict(ok=False, merged=False, added=0, resi="")
        items = [R.reclassify(n, cfg)]
    with db.lock:
        row = db.c.execute("SELECT urut FROM m4_daftar_resi WHERE daftar_id=? AND resi=?", (lid, old)).fetchone()
        if not row:
            return dict(ok=False, merged=False, added=0, resi="")
        urut = row[0]
        db.c.execute("DELETE FROM m4_daftar_resi WHERE daftar_id=? AND resi=?", (lid, old))
        first, merged, extra = items[0], False, 0
        cur = db.c.execute("INSERT OR IGNORE INTO m4_daftar_resi(daftar_id,urut,resi,raw) VALUES(?,?,?,?)",
                           (lid, urut, first["resi"], first.get("raw") or first["resi"]))
        merged = not cur.rowcount
        top = db.c.execute("SELECT COALESCE(MAX(urut),0) FROM m4_daftar_resi WHERE daftar_id=?", (lid,)).fetchone()[0]
        for e in items[1:]:
            cur = db.c.execute("INSERT OR IGNORE INTO m4_daftar_resi(daftar_id,urut,resi,raw) VALUES(?,?,?,?)",
                               (lid, top + extra + 1, e["resi"], e.get("raw") or e["resi"]))
            extra += cur.rowcount
        _touch(db, lid)
        db.c.commit()
    return dict(ok=True, merged=merged, added=extra, resi=first["resi"])


# ------------------------------------------------------------------ riwayat (database pusat registrasi)
def history_map(db, resis):
    """{resi: (status, keterangan)} dari tabel `awb` (database pusat registrasi). Hanya resi yang sudah pernah
    diproses (status selain 'BELUM DIPROSES') yang dikembalikan."""
    import core
    resis = list(dict.fromkeys(resis))
    out = {}
    with db.lock:
        for i in range(0, len(resis), 400):
            ch = resis[i:i + 400]
            q = "SELECT awb, status, note FROM awb WHERE awb IN (%s)" % ",".join("?" * len(ch))
            for a, s, n in db.c.execute(q, ch):
                if s and s != core.BELUM:
                    out[a] = (s, n or "")
    return out


# ------------------------------------------------------------------ daftar aktif (pengendali tanpa tampilan)
class ActiveList:
    """Satu daftar yang sedang dikerjakan. Semua perubahan langsung ke database."""

    def __init__(self, db, list_id=None):
        self.db = db
        ensure_tables(db)
        self.id = None
        self.name = ""
        self.source = ""
        self.items = []
        self.hist = {}
        if list_id:
            self.open(list_id)

    # ---- membuka dan membuat
    def open(self, lid):
        info = list_info(self.db, lid)
        if not info:
            self.id, self.name, self.source, self.items, self.hist = None, "", "", [], {}
            return False
        self.id, self.name, self.source = info["id"], info["nama"], info["sumber"]
        self.refresh()
        return True

    def refresh(self):
        """Baca ulang isi dan riwayat (aturan Format Resi atau database pusat mungkin berubah)."""
        if self.id is None:
            self.items, self.hist = [], {}
            return
        self.items = get_items(self.db, self.id)
        self.hist = history_map(self.db, [it["resi"] for it in self.items])

    def create(self, name, parsed, source):
        """Buat daftar baru dari hasil parse (dict dengan "items") dan jadikan aktif. Return id."""
        lid = create_list(self.db, name, parsed["items"], source)
        self.open(lid)
        return lid

    # ---- mengelola isi
    def add_text(self, text):
        """Tambahkan resi dari teks tempelan ke daftar aktif. Return dict hasil parse + added + existed."""
        if self.id is None:
            raise ValueError("no-list")
        parsed = R.parse_text(text)
        added, existed = add_entries(self.db, self.id, parsed["items"])
        self.refresh()
        parsed.update(added=added, existed=existed)
        return parsed

    def remove(self, resis):
        n = remove_items(self.db, self.id, resis) if self.id is not None else 0
        self.refresh()
        return n

    def remove_problems(self):
        """Buang semua resi yang bukan 'valid'. Return jumlah yang dibuang."""
        return self.remove([it["resi"] for it in self.items if it["state"] != R.ST_VALID])

    def edit(self, old, new_text):
        res = replace_item(self.db, self.id, old, new_text) if self.id is not None else dict(ok=False)
        self.refresh()
        return res

    def clear(self):
        n = clear_items(self.db, self.id) if self.id is not None else 0
        self.refresh()
        return n

    def rename(self, name):
        ok = self.id is not None and rename_list(self.db, self.id, name)
        if ok:
            self.name = name.strip()
        return ok

    def delete(self):
        """Hapus daftar aktif dari database (tidak bisa dikembalikan)."""
        if self.id is not None:
            delete_list(self.db, self.id)
        self.id, self.name, self.source, self.items, self.hist = None, "", "", [], {}

    # ---- membaca
    def is_done(self, resi):
        h = self.hist.get(resi)
        return bool(h and h[0] == DONE)

    def ready(self):
        """Resi valid yang belum berhasil diregistrasi, berurutan: inilah yang boleh diproses."""
        return [it["resi"] for it in self.items if it["state"] == R.ST_VALID and not self.is_done(it["resi"])]

    def summary(self):
        c = R.count_states(self.items)
        done = sum(1 for it in self.items if self.is_done(it["resi"]))
        return dict(total=len(self.items), valid=c[R.ST_VALID], tidak_valid=c[R.ST_INVALID],
                    tidak_lengkap=c[R.ST_SHORT], tidak_terbaca=c[R.ST_UNREAD],
                    problems=len(self.items) - c[R.ST_VALID], done=done, ready=len(self.ready()))

    def rows(self, flt=F_ALL):
        """Baris tampilan: n, resi, state, code, args, suggest, hist (status|""), hist_note."""
        out = []
        for n, it in enumerate(self.items, 1):
            h = self.hist.get(it["resi"])
            if flt == F_DONE:
                if not (h and h[0] == DONE):
                    continue
            elif flt in R.STATES and it["state"] != flt:
                continue
            out.append(dict(it, n=n, hist=(h[0] if h else ""), hist_note=(h[1] if h else "")))
        return out


# ------------------------------------------------------------------ laporan
def export_xlsx(items, hist, out_dir, name=""):
    """Ekspor isi daftar ke Excel (Ringkasan + Daftar). Berkas asli tidak disentuh; hasil di folder pilihan pengguna."""
    from openpyxl import Workbook
    import core
    wb = Workbook()
    s = wb.active
    s.title = "Ringkasan"
    c = R.count_states(items)
    s.append(("Daftar resi", name))
    s.append(("Dibuat", dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
    s.append(("Total resi", len(items)))
    for st in R.STATES:
        s.append((R.STATE_ID[st], c[st]))
    s.append(("Sudah berhasil diregistrasi", sum(1 for it in items if hist.get(it["resi"], ("",))[0] == DONE)))
    d = wb.create_sheet("Daftar")
    d.append(["No", "Resi", "Keadaan", "Keterangan", "Riwayat registrasi"])
    for n, it in enumerate(items, 1):
        h = hist.get(it["resi"])
        d.append([n, it["resi"], R.STATE_ID[it["state"]], R.describe(it), (h[0] if h else "")])
    core._style_sheet(s, header=False, wrap_col=None)
    core._style_sheet(d, header=True, wrap_col=4)
    path = os.path.join(out_dir, "DAFTAR_RESI_%s.xlsx" % dt.datetime.now().strftime("%Y-%m-%d_%H%M"))
    wb.save(path)
    return path
