"""Pusat Belajar POD (v0.24.0). Menyimpan contoh foto POD + tebakan mesin + keputusan admin di komputer ini, supaya nanti
dianalisis dan mesin foto bisa diperbaiki lewat VERSI BARU. Bot TIDAK belajar sendiri; mesin foto tidak pernah berubah otomatis.

Aturan:
- Penyimpanan terpisah (pod_learning/pod_learning.db). Kegagalan di sini TIDAK PERNAH menghentikan registrasi retur
  (semua pintu masuk dibungkus aman dan mengembalikan None/False bila gagal).
- Foto asli tidak disentuh: yang disimpan adalah SALINAN (nama = SHA-256). Foto kembar ditandai (dup_of), tidak dihapus.
- Riwayat hanya-tambah (pemicu SQLite menolak UPDATE/DELETE pada tabel riwayat).
- Foto, alasan admin, dan caption HANYA di komputer ini: tidak dikirim ke Supabase, tidak masuk log, laporan Excel biasa, CI, atau repo.
- Tidak ada penghapusan otomatis (hanya peringatan ruang)."""
import csv
import datetime as dt
import hashlib
import io
import json
import os
import shutil
import sqlite3
import threading
import time
import zipfile

import core

DIR_NAME = "pod_learning"
S_WAIT, S_OK, S_FIX, S_REJ = "MENUNGGU", "BENAR", "DIKOREKSI", "DITOLAK"
STATUSES = (S_WAIT, S_OK, S_FIX, S_REJ)
KEEP_DAILY, KEEP_WEEKLY = 7, 4
WARN_GB_DEFAULT = 10
QUICK_REASONS = ("ada tulisan retur tapi tidak terbaca", "foto buram", "tulisan terpotong", "lainnya")

SCHEMA = """
CREATE TABLE IF NOT EXISTS foto(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    awb TEXT NOT NULL, sha TEXT, copy_rel TEXT, size INTEGER,
    machine TEXT, evidence TEXT, ver TEXT, detail TEXT,
    status TEXT NOT NULL DEFAULT 'MENUNGGU',
    admin_dd TEXT, admin_why TEXT, hint TEXT,
    caption TEXT, computer TEXT, created TEXT, decided TEXT,
    dup_of INTEGER, source TEXT DEFAULT 'baru', src_key TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS foto_awb ON foto(awb);
CREATE INDEX IF NOT EXISTS foto_sha ON foto(sha);
CREATE INDEX IF NOT EXISTS foto_status ON foto(status);
CREATE TABLE IF NOT EXISTS riwayat(
    id INTEGER PRIMARY KEY AUTOINCREMENT, foto_id INTEGER, at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TRIGGER IF NOT EXISTS riwayat_no_update BEFORE UPDATE ON riwayat BEGIN SELECT RAISE(ABORT, 'riwayat hanya-tambah'); END;
CREATE TRIGGER IF NOT EXISTS riwayat_no_delete BEFORE DELETE ON riwayat BEGIN SELECT RAISE(ABORT, 'riwayat hanya-tambah'); END;
"""
COLS = ("id", "awb", "sha", "copy_rel", "size", "machine", "evidence", "ver", "detail", "status", "admin_dd", "admin_why",
        "hint", "caption", "computer", "created", "decided", "dup_of", "source", "src_key")


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def base_dir():
    return os.path.join(core.DATA_DIR, DIR_NAME)


def computer_id():
    try:
        import registry
        return registry.computer_name()
    except Exception:
        return os.environ.get("COMPUTERNAME", "Komputer")[:60]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def machine_dd(decision):
    """Alasan JMS yang MENURUT MESIN cocok dengan keputusannya (kosong bila mesin ragu)."""
    import m4_run as RUN
    import podvision as pv
    return {pv.TOLAK: RUN.DD_TOLAK, pv.TIDAK: RUN.DD_TIDAK}.get(decision or "", "")


class Store:
    """Satu sambungan SQLite sendiri (terpisah dari database utama), aman antar utas."""

    def __init__(self, folder=None):
        self.dir = folder or base_dir()
        self.lock = threading.RLock()
        self.c = None
        self.last_error = ""
        self._open()

    # ------------------------------------------------------------------ dasar
    def _open(self):
        os.makedirs(os.path.join(self.dir, "foto"), exist_ok=True)
        self.dbpath = os.path.join(self.dir, "pod_learning.db")
        self.c = sqlite3.connect(self.dbpath, check_same_thread=False, timeout=20)
        self.c.executescript(SCHEMA)
        self.c.commit()

    def close(self):
        with self.lock:
            try:
                self.c.close()
            except Exception:
                pass

    def get_meta(self, key, default=""):
        with self.lock:
            r = self.c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set_meta(self, key, value):
        with self.lock:
            self.c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", (key, str(value)))
            self.c.commit()

    def enabled(self):
        return self.get_meta("on", "1") != "0"

    def set_enabled(self, on):
        self.set_meta("on", "1" if on else "0")

    def warn_gb(self):
        try:
            return max(1, int(self.get_meta("warn_gb", str(WARN_GB_DEFAULT))))
        except ValueError:
            return WARN_GB_DEFAULT

    def log(self, foto_id, kind, detail=None):
        with self.lock:
            self.c.execute("INSERT INTO riwayat(foto_id,at,kind,detail) VALUES(?,?,?,?)",
                           (foto_id, now(), kind, json.dumps(detail, ensure_ascii=False, default=str) if detail is not None else None))

    def _row(self, r):
        return dict(zip(COLS, r)) if r else None

    def get(self, foto_id):
        with self.lock:
            return self._row(self.c.execute("SELECT %s FROM foto WHERE id=?" % ",".join(COLS), (foto_id,)).fetchone())

    def find(self, awb, sha=None):
        """Baris terbaru untuk resi (dan foto dengan sha bila diberikan)."""
        with self.lock:
            if sha:
                r = self.c.execute("SELECT %s FROM foto WHERE awb=? AND sha=? ORDER BY id DESC LIMIT 1" % ",".join(COLS), (awb, sha)).fetchone()
            else:
                r = self.c.execute("SELECT %s FROM foto WHERE awb=? ORDER BY id DESC LIMIT 1" % ",".join(COLS), (awb,)).fetchone()
        return self._row(r)

    def photo_path(self, row):
        """Lokasi salinan foto (foto kembar memakai salinan baris aslinya). Kosong bila tidak ada."""
        rel = row.get("copy_rel") or ""
        if not rel and row.get("dup_of"):
            o = self.get(row["dup_of"])
            rel = (o or {}).get("copy_rel") or ""
        p = os.path.join(self.dir, rel) if rel else ""
        return p if p and os.path.isfile(p) else ""

    # ------------------------------------------------------------------ rekam
    def record(self, awb, photo, decision, evidence="", ver="", detail="", caption=None, source="baru", hint="", src_key=None):
        """Simpan satu foto dan tebakan mesin. Mengembalikan id baris, atau None bila gagal/mati (tidak pernah melempar galat)."""
        try:
            if not self.enabled():
                return None
            sha, size, rel = "", 0, ""
            if photo and os.path.isfile(photo):
                sha, size = sha256_file(photo), os.path.getsize(photo)
            with self.lock:
                if src_key:
                    ex = self.c.execute("SELECT id FROM foto WHERE src_key=?", (src_key,)).fetchone()
                    if ex:
                        return ex[0]
                same = self.find(awb, sha) if sha else None
                if same:                                          # foto yang sama dianalisis lagi: perbarui tebakan, simpan jejaknya
                    if (same["machine"], same["evidence"], same["ver"]) != (decision, evidence, ver):
                        self.c.execute("UPDATE foto SET machine=?, evidence=?, ver=?, detail=? WHERE id=?", (decision, evidence, ver, detail, same["id"]))
                        self.log(same["id"], "analisis_ulang", {"machine": decision, "evidence": evidence, "ver": ver})
                        self.c.commit()
                    return same["id"]
                dup = None
                if sha:
                    d = self.c.execute("SELECT id FROM foto WHERE sha=? AND dup_of IS NULL ORDER BY id LIMIT 1", (sha,)).fetchone()
                    dup = d[0] if d else None
                    if dup is None:
                        ext = os.path.splitext(photo)[1].lower() or ".jpg"
                        rel = os.path.join("foto", sha[:2], sha + ext)
                        dst = os.path.join(self.dir, rel)
                        if not os.path.isfile(dst):
                            os.makedirs(os.path.dirname(dst), exist_ok=True)
                            tmp = dst + ".tmp"
                            shutil.copyfile(photo, tmp)
                            os.replace(tmp, dst)
                cur = self.c.execute(
                    "INSERT INTO foto(awb,sha,copy_rel,size,machine,evidence,ver,detail,status,hint,caption,computer,created,dup_of,source,src_key) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (awb, sha, rel, size, decision, evidence, ver, detail, S_WAIT, hint, caption, computer_id(), now(), dup, source, src_key))
                fid = cur.lastrowid
                self.log(fid, "rekam", {"awb": awb, "machine": decision, "evidence": evidence, "ver": ver, "dup_of": dup, "source": source})
                self.c.commit()
                return fid
        except Exception as e:                                    # belajar TIDAK BOLEH mengganggu registrasi
            self.last_error = "%s: %s" % (type(e).__name__, str(e)[:120])
            try:
                self.c.rollback()
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------ keputusan admin
    def decide(self, foto_id, admin_dd, why=None):
        """Admin memilih alasan JMS untuk foto ini. Status: BENAR bila sama dengan tebakan mesin, selain itu DIKOREKSI.
        Mengembalikan (status, tak_cocok) atau None. `tak_cocok` = mesin punya tebakan tegas yang BERBEDA dengan pilihan admin."""
        try:
            with self.lock:
                row = self.get(foto_id)
                if not row or not (admin_dd or "").strip():
                    return None
                guess = machine_dd(row["machine"])
                ok = bool(guess) and admin_dd == guess
                status = S_OK if ok else S_FIX
                self.c.execute("UPDATE foto SET admin_dd=?, status=?, decided=?, admin_why=COALESCE(?, admin_why) WHERE id=?",
                               (admin_dd, status, now(), why, foto_id))
                self.log(foto_id, "keputusan", {"admin_dd": admin_dd, "status": status, "computer": computer_id()})
                self.c.commit()
                return status, bool(guess) and not ok
        except Exception as e:
            self.last_error = "%s: %s" % (type(e).__name__, str(e)[:120])
            return None

    def reject(self, foto_id, why=""):
        """Foto tidak layak jadi contoh (mis. salah foto)."""
        try:
            with self.lock:
                if not self.get(foto_id):
                    return False
                self.c.execute("UPDATE foto SET status=?, decided=?, admin_why=COALESCE(?, admin_why) WHERE id=?", (S_REJ, now(), why or None, foto_id))
                self.log(foto_id, "ditolak", {"why": why})
                self.c.commit()
                return True
        except Exception as e:
            self.last_error = str(e)[:120]
            return False

    def set_why(self, foto_id, quick="", text=""):
        """Alasan admin (opsional) mengapa pilihannya berbeda dari tebakan mesin."""
        why = " | ".join(x.strip() for x in (quick, text) if x and x.strip())
        try:
            with self.lock:
                self.c.execute("UPDATE foto SET admin_why=? WHERE id=?", (why or None, foto_id))
                self.log(foto_id, "alasan_admin", {"why": why})
                self.c.commit()
            return True
        except Exception as e:
            self.last_error = str(e)[:120]
            return False

    def reopen(self, foto_id):
        """Kembalikan ke Menunggu Periksa (riwayat lama tetap tersimpan)."""
        try:
            with self.lock:
                self.c.execute("UPDATE foto SET status=?, decided=NULL WHERE id=?", (S_WAIT, foto_id))
                self.log(foto_id, "dibuka_lagi", None)
                self.c.commit()
            return True
        except Exception as e:
            self.last_error = str(e)[:120]
            return False

    # ------------------------------------------------------------------ daftar dan hitungan
    def rows(self, status=None, limit=5000):
        q = "SELECT %s FROM foto" % ",".join(COLS)
        args = ()
        if status:
            q += " WHERE status=?"
            args = (status,)
        q += " ORDER BY id DESC LIMIT %d" % int(limit)
        with self.lock:
            return [self._row(r) for r in self.c.execute(q, args).fetchall()]

    def stats(self):
        with self.lock:
            c = dict(self.c.execute("SELECT status, COUNT(*) FROM foto GROUP BY status").fetchall())
            dup = self.c.execute("SELECT COUNT(*) FROM foto WHERE dup_of IS NOT NULL").fetchone()[0]
            nophoto = self.c.execute("SELECT COUNT(*) FROM foto WHERE (copy_rel IS NULL OR copy_rel='') AND dup_of IS NULL").fetchone()[0]
        total = sum(c.values())
        used = self.usage_bytes()
        return {"total": total, "wait": c.get(S_WAIT, 0), "ok": c.get(S_OK, 0), "fix": c.get(S_FIX, 0), "rej": c.get(S_REJ, 0),
                "dup": dup, "nophoto": nophoto, "bytes": used, "warn": used >= self.warn_gb() * (1 << 30)}

    def usage_bytes(self):
        n = 0
        for root, _d, files in os.walk(self.dir):
            for f in files:
                try:
                    n += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        return n

    # ------------------------------------------------------------------ cadangan
    def _backup_to(self, dest_db):
        os.makedirs(os.path.dirname(dest_db), exist_ok=True)
        tmp = dest_db + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        dst = sqlite3.connect(tmp)
        try:
            with self.lock:
                self.c.backup(dst)
        finally:
            dst.close()
        os.replace(tmp, dest_db)
        return dest_db

    def backup_if_due(self, today=None):
        """Cadangan harian (simpan 7) dan mingguan (simpan 4) dari BASIS DATA keputusan, di komputer ini.
        Foto salinan bersifat hanya-tambah dan tidak ikut disalin ulang. Mengembalikan daftar berkas baru."""
        made = []
        try:
            today = today or dt.date.today()
            root = os.path.join(self.dir, "cadangan")
            daily = os.path.join(root, "harian", "pod_%s.db" % today.strftime("%Y%m%d"))
            if not os.path.isfile(daily):
                made.append(self._backup_to(daily))
            wdir = os.path.join(root, "mingguan")
            os.makedirs(wdir, exist_ok=True)
            ws = sorted(f for f in os.listdir(wdir) if f.endswith(".db"))
            last = dt.datetime.strptime(ws[-1][4:12], "%Y%m%d").date() if ws else None
            if last is None or (today - last).days >= 7:
                made.append(self._backup_to(os.path.join(wdir, "pod_%s.db" % today.strftime("%Y%m%d"))))
            for sub, keep in (("harian", KEEP_DAILY), ("mingguan", KEEP_WEEKLY)):
                d = os.path.join(root, sub)
                files = sorted(f for f in os.listdir(d) if f.endswith(".db")) if os.path.isdir(d) else []
                for f in files[:-keep]:
                    try:
                        os.remove(os.path.join(d, f))
                    except OSError:
                        pass
        except Exception as e:
            self.last_error = "cadangan: %s" % str(e)[:100]
        return made

    def list_backups(self):
        out = []
        root = os.path.join(self.dir, "cadangan")
        for sub in ("harian", "mingguan"):
            d = os.path.join(root, sub)
            if os.path.isdir(d):
                out += [os.path.join(d, f) for f in sorted(os.listdir(d), reverse=True) if f.endswith(".db")]
        return out

    def restore(self, backup_db):
        """Pulihkan dari cadangan. Lebih dulu dibuat cadangan pengaman dari keadaan sekarang. Mengembalikan (ok, pesan)."""
        try:
            chk = sqlite3.connect(backup_db)
            try:
                ok = chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and chk.execute("SELECT COUNT(*) FROM foto").fetchone() is not None
            finally:
                chk.close()
            if not ok:
                return False, "cadangan rusak"
            safe = self._backup_to(os.path.join(self.dir, "cadangan", "pra_pulih_%s.db" % dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
            src = sqlite3.connect(backup_db)
            try:
                with self.lock:
                    src.backup(self.c)
                    self.c.executescript(SCHEMA)
                    self.log(None, "pemulihan", {"dari": os.path.basename(backup_db), "pengaman": os.path.basename(safe)})
                    self.c.commit()
            finally:
                src.close()
            return True, safe
        except Exception as e:
            return False, "%s: %s" % (type(e).__name__, str(e)[:120])

    # ------------------------------------------------------------------ ekspor untuk Claude
    def export_zip(self, out_dir, include_caption=False, part_mb=150):
        """ZIP berbagian: bagian 1 berisi data.csv + manifest.json + PETUNJUK; foto dibagi per bagian (maks ~part_mb MB).
        Caption hanya ikut bila diminta. Mengembalikan daftar berkas ZIP."""
        os.makedirs(out_dir, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        rows = self.rows(limit=10 ** 7)
        rows.sort(key=lambda r: r["id"])
        cols = ["id", "awb", "sha256", "file", "tebakan_mesin", "bukti", "versi_mesin", "status", "alasan_dipilih_admin", "alasan_admin_teks",
                "petunjuk", "komputer", "dibuat", "diputuskan", "kembar_dari", "sumber"] + (["caption"] if include_caption else [])
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        parts, cur, cur_size, entries = [], [], 0, []
        for r in rows:
            p = self.photo_path(r)
            fname = ""
            if p and not r.get("dup_of"):
                fname = "foto/%s%s" % (r["sha"], os.path.splitext(p)[1])
                sz = os.path.getsize(p)
                if cur and cur_size + sz > part_mb * (1 << 20):
                    parts.append(cur)
                    cur, cur_size = [], 0
                cur.append((p, fname))
                cur_size += sz
            elif r.get("dup_of") and r.get("sha"):
                fname = "foto/%s%s" % (r["sha"], os.path.splitext(p or ".jpg")[1])
            w.writerow([r["id"], r["awb"], r["sha"], fname, r["machine"], r["evidence"], r["ver"], r["status"], r["admin_dd"] or "",
                        r["admin_why"] or "", r["hint"] or "", r["computer"], r["created"], r["decided"] or "", r["dup_of"] or "",
                        r["source"]] + ([r["caption"] or ""] if include_caption else []))
            entries.append({"id": r["id"], "file": fname})
        if cur or not parts:
            parts.append(cur)
        files = []
        for i, items in enumerate(parts, 1):
            zp = os.path.join(out_dir, "POD_Learning_%s_bagian%d_dari%d.zip" % (stamp, i, len(parts)))
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                if i == 1:
                    z.writestr("data.csv", "\ufeff" + buf.getvalue())
                    z.writestr("manifest.json", json.dumps({"dibuat": now(), "komputer": computer_id(), "bagian": len(parts), "baris": len(rows),
                                                            "caption_ikut": bool(include_caption), "foto_per_bagian": [len(x) for x in parts]}, ensure_ascii=False, indent=1))
                    z.writestr("PETUNJUK_PRIVASI.txt", PRIVACY_TEXT)
                for p, name in items:
                    z.write(p, name)
            files.append(zp)
        return files

    # ------------------------------------------------------------------ impor data lama
    def import_old(self, db):
        """Salin catatan lama (m4_proses, uji_akurasi) ke penyimpanan belajar sebagai MENUNGGU PERIKSA. Pilihan admin lama
        dan label folder uji dicatat sebagai petunjuk (BUKAN dianggap benar). Aman diulang. Mengembalikan (diimpor, dilewati)."""
        n = skip = 0
        try:
            with db.lock:
                try:
                    prow = db.c.execute("SELECT awb, photo, decision, evidence, ver, reason, by_admin, detail FROM m4_proses WHERE photo IS NOT NULL AND photo<>'' AND decision<>''").fetchall()
                except sqlite3.OperationalError:
                    prow = []
                try:
                    urow = db.c.execute("SELECT path, label, decision, evidence, ver FROM uji_akurasi WHERE decision<>''").fetchall()
                except sqlite3.OperationalError:
                    urow = []
        except Exception:
            return 0, 0
        for awb, photo, dec, ev, ver, reason, by_admin, detail in prow:
            hint = ("admin lama memilih: %s" % reason) if (by_admin and reason) else ""
            r = self.record(awb, photo, dec, ev or "", ver or "", detail or "", source="impor_proses", hint=hint, src_key="proses:%s" % awb)
            n, skip = (n + 1, skip) if r else (n, skip + 1)
        for path, label, dec, ev, ver in urow:
            awb = os.path.splitext(os.path.basename(path or ""))[0]
            hint = ("label folder uji: %s" % label) if label else ""
            r = self.record(awb, path, dec, ev or "", ver or "", "", source="impor_uji", hint=hint, src_key="uji:%s" % path)
            n, skip = (n + 1, skip) if r else (n, skip + 1)
        return n, skip


PRIVACY_TEXT = """PERINGATAN PRIVASI
Berkas ini berisi FOTO POD (bisa memuat nama, alamat, nomor HP penerima) dan keputusan admin.
- Kirim hanya ke pihak yang berwenang menganalisisnya (mis. sesi Claude yang Anda kendalikan).
- Jangan unggah ke tempat umum, grup chat, atau repositori publik.
- Hapus dari komputer/penyimpanan penerima setelah analisis selesai.
Isi: data.csv (satu baris per foto), foto/ (salinan, nama = SHA-256), manifest.json.
Foto kembar tidak disalin dua kali: kolom kembar_dari menunjuk id aslinya.
"""

# ---------------------------------------------------------------------------- penyimpanan bersama (satu per aplikasi)
_STORE = None
_LOCK = threading.Lock()


def get():
    """Penyimpanan belajar; None bila tidak bisa dibuka (aplikasi tetap jalan)."""
    global _STORE
    with _LOCK:
        if _STORE is None:
            try:
                _STORE = Store()
            except Exception:
                return None
        return _STORE


def reset_for_tests():
    global _STORE
    with _LOCK:
        if _STORE is not None:
            _STORE.close()
        _STORE = None


def on_analysed(it):
    """Dipanggil setelah mesin memutuskan satu foto (m4_run.analyse_items). Aman: tidak pernah melempar galat."""
    try:
        s = get()
        if s is not None and it.get("photo"):
            s.record(it["awb"], it["photo"], it.get("decision") or "", it.get("evidence") or "", it.get("ver") or "", it.get("detail") or "")
    except Exception:
        pass


def on_admin(awb, photo, dropdown):
    """Dipanggil saat admin memilih alasan di Daftar Periksa. Mengembalikan (id, tak_cocok) atau None. Aman."""
    try:
        s = get()
        if s is None or not s.enabled():
            return None
        sha = sha256_file(photo) if photo and os.path.isfile(photo) else None
        row = s.find(awb, sha) or s.find(awb)
        fid = row["id"] if row else None
        if fid is None:
            return None
        r = s.decide(fid, dropdown)
        return (fid, r[1]) if r else None
    except Exception:
        return None


# ---------------------------------------------------------------------------- pratinjau foto di dalam aplikasi
def preview_png(path, maxw, maxh):
    """Foto -> byte PNG yang muat di maxw x maxh (untuk tk.PhotoImage). Memakai OpenCV (sudah ada di aplikasi), TANPA aplikasi
    foto Windows dan tanpa mengubah foto asli. Mengembalikan (png_bytes, lebar_asli, tinggi_asli) atau None bila tidak terbaca."""
    try:
        import cv2
        import numpy as np
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            return None
        h, w = img.shape[:2]
        f = min(maxw / float(w), maxh / float(h), 1.0)
        if f < 1.0:
            img = cv2.resize(img, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        return (buf.tobytes(), w, h) if ok else None
    except Exception:
        return None
