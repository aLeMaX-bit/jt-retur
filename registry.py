"""Registry resi bersama (Supabase) untuk beberapa komputer. Tahap 2A.

Aturan utama:
- Hanya resi, status (BERHASIL / SUDAH TERDAFTAR DI JMS), waktu dan ID komputer yang dikirim. Tidak ada foto, nama pelanggan, nomor HP.
- Bila belum dikonfigurasi / dimatikan: TIDAK ADA perubahan perilaku (semua fungsi di sini diam).
- JMS tidak pernah menunggu server lama: batas waktu pendek, pemutus sirkuit setelah gagal berulang.
- Pengiriman lewat antrean lokal (reg_outbox) yang ditulis dalam transaksi yang SAMA dengan penulisan status, lalu dikirim
  oleh thread sinkronisasi sendiri (tanpa memegang db.lock saat jaringan).
- Aplikasi tidak butuh kunci rahasia: hanya URL proyek + kunci anon/publishable + kode sekali pakai. Token komputer
  disimpan terlindungi (Windows DPAPI) di registry.json.
"""
import base64
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
import datetime as dt

import core

DATA_DIR = core.DATA_DIR
CFG_NAME = "registry.json"

CLAIM_MIN = 10                  # klaim sementara (menit) untuk satu kelompok kecil resi
CHUNK = 10                      # resi dicek/diklaim per kelompok
TIMEOUT = 3.0                   # detik; JMS tidak boleh menunggu server lebih lama dari ini
BACKOFF = (15, 60, 300, 900, 3600)
BREAKER_FAILS = 3
BREAKER_PAUSE = 300
FREE_TTL = 60
CLEAN_EVERY = 24 * 3600
AUTO_RETRY = (30, 120, 600)     # detik antar percobaan daftar otomatis bila belum ada koneksi

SRC_BOT, SRC_JMS = "bot", "jms"


class RegError(Exception):
    def __init__(self, kind, msg=""):
        super().__init__(msg or kind)
        self.kind = kind        # net | auth | kode | key | umur | besar | server | config


# ------------------------------------------------------------------ token terlindungi (Windows DPAPI)
def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes
    if os.name != "nt":
        raise OSError("bukan Windows")

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    bin_ = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    f = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    ok = f(ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(out))
    if not ok:
        raise OSError("DPAPI gagal")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def protect_token(tok):
    """(nilai_tersimpan, metode). Metode 'dpapi' bila berhasil; bila tidak, 'plain' (tetap lokal di komputer ini)."""
    try:
        return base64.b64encode(_dpapi(tok.encode(), True)).decode(), "dpapi"
    except Exception:
        return base64.b64encode(tok.encode()).decode(), "plain"


def unprotect_token(val, how):
    try:
        raw = base64.b64decode(val.encode())
        return (_dpapi(raw, False) if how == "dpapi" else raw).decode()
    except Exception:
        return ""


def embedded():
    """(url, key, kode) yang ditanam saat build, atau None bila tidak ada."""
    try:
        import embedded_cfg as e
        u, k, c = check_url(getattr(e, "URL", "")), (getattr(e, "KEY", "") or "").strip(), (getattr(e, "CODE", "") or "").strip()
        return (u, k, c) if u and k and c else None
    except Exception:
        return None


def computer_name():
    try:
        n = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "").strip()
    except Exception:
        n = ""
    return n[:60] or "Komputer"


# ------------------------------------------------------------------ konfigurasi
def _cfg_path():
    return os.path.join(DATA_DIR, CFG_NAME)


def load_cfg():
    c = {"enabled": False, "url": "", "key": "", "token": "", "name": "", "machine_id": ""}
    try:
        with open(_cfg_path(), encoding="utf-8") as f:
            d = json.load(f)
        for k in ("enabled", "url", "key", "name", "machine_id"):
            if k in d:
                c[k] = d[k]
        c["enabled"] = bool(c["enabled"])
        c["token"] = unprotect_token(d.get("token", ""), d.get("how", "plain")) if d.get("token") else ""
    except Exception:
        pass
    return c


def save_cfg(c):
    os.makedirs(DATA_DIR, exist_ok=True)
    val, how = protect_token(c["token"]) if c.get("token") else ("", "plain")
    d = {"enabled": bool(c.get("enabled")), "url": c.get("url", ""), "key": c.get("key", ""), "name": c.get("name", ""),
         "machine_id": c.get("machine_id", ""), "token": val, "how": how}
    tmp = _cfg_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _cfg_path())


def check_url(u):
    u = (u or "").strip().rstrip("/")
    return u if u.lower().startswith("https://") and "." in u[8:] and " " not in u else ""


# ------------------------------------------------------------------ panggilan server
def rpc(cfg, fn, payload, timeout=TIMEOUT):
    url = check_url(cfg.get("url"))
    key = (cfg.get("key") or "").strip()
    if not url or not key:
        raise RegError("config")
    h = {"Content-Type": "application/json", "apikey": key}
    if key.startswith("eyJ"):
        h["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url + "/rest/v1/rpc/" + fn, json.dumps(payload).encode(), h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        try:
            msg = str(json.loads(e.read().decode("utf-8", "replace")).get("message", ""))
        except Exception:
            msg = ""
        if "SANDI_TERKUNCI" in msg:
            raise RegError("sandi_lock", msg)
        if "SANDI" in msg:
            raise RegError("sandi", msg)
        if "AUTH" in msg:
            raise RegError("auth", msg)
        if "KODE" in msg:
            raise RegError("kode", msg)
        if "UMUR_MINIMAL" in msg:
            raise RegError("umur", msg)
        if "BATCH_BESAR" in msg:
            raise RegError("besar", msg)
        if e.code in (401, 403, 404):
            raise RegError("key", "HTTP %d" % e.code)
        raise RegError("server", "HTTP %d %s" % (e.code, msg))
    except (urllib.error.URLError, socket.timeout, OSError, ValueError) as e:
        raise RegError("net", str(e))
    try:
        return json.loads(body.decode("utf-8")) if body else None
    except Exception:
        raise RegError("server", "balasan tidak terbaca")


def now_s():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ tabel lokal
def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS reg_outbox(
        event_id TEXT PRIMARY KEY, awb TEXT, source TEXT, tries INTEGER DEFAULT 0, next_try REAL DEFAULT 0,
        last_error TEXT DEFAULT '', created TEXT, UNIQUE(awb, source))""")
    conn.execute("CREATE TABLE IF NOT EXISTS reg_cache(awb TEXT PRIMARY KEY, state TEXT, seen REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS reg_meta(k TEXT PRIMARY KEY, v TEXT)")


def src_for(status):
    return SRC_BOT if status == core.BERHASIL else SRC_JMS if status == core.SUDAH_JMS else None


class Registry:
    """Satu objek per aplikasi. Semua metode publik aman dipanggil dari thread mana pun dan TIDAK melempar galat."""

    def __init__(self, db):
        self.db = db
        self.lock = threading.Lock()
        self.cfg = load_cfg()
        self.fails = 0
        self.open_until = 0.0
        self.last_error = ""
        self.last_ok = ""
        self.wake = threading.Event()
        self.stop_ev = threading.Event()
        self.thread = None
        self.mem_free = {}                      # awb -> waktu FREE terakhir (cache pendek di memori)
        self.last_clean = 0.0
        self.auto_tries = 0
        self.auto_next = 0.0
        self.auto_stop = False

    # ---- pendaftaran otomatis (kode bersama yang ditanam saat build)
    def auto_pending(self):
        return bool(embedded()) and not self.configured() and not self.auto_stop

    def auto_register(self):
        """Satu percobaan. Mengembalikan None bila berhasil / tidak perlu, atau jenis galat. Tidak melempar galat."""
        e = embedded()
        if not e or self.configured():
            return None
        r = self.register(e[0], e[1], e[2], computer_name())
        if r is None:
            try:
                self.backfill(30)
            except Exception:
                pass
            return None
        self.last_error = "daftar otomatis: " + r
        if r in ("kode", "key", "config"):       # salah/ditutup: jangan dicoba terus
            self.auto_stop = True
        return r

    def _auto_step(self):
        if not self.auto_pending() or time.time() < self.auto_next:
            return
        r = self.auto_register()
        if r is not None and not self.auto_stop:
            self.auto_next = time.time() + AUTO_RETRY[min(self.auto_tries, len(AUTO_RETRY) - 1)]
            self.auto_tries += 1

    # ---- status
    def active(self):
        c = self.cfg
        return bool(c.get("enabled") and check_url(c.get("url")) and c.get("key") and c.get("token"))

    def configured(self):
        c = self.cfg
        return bool(check_url(c.get("url")) and c.get("key") and c.get("token"))

    def breaker_open(self):
        return time.time() < self.open_until

    def _ok(self):
        self.fails = 0
        self.open_until = 0.0
        self.last_error = ""
        self.last_ok = now_s()

    def _fail(self, e):
        self.fails += 1
        self.last_error = "%s: %s" % (getattr(e, "kind", "?"), e)
        if self.fails >= BREAKER_FAILS:
            self.open_until = time.time() + BREAKER_PAUSE

    def reload(self):
        self.cfg = load_cfg()
        self.fails, self.open_until = 0, 0.0
        self.wake.set()

    def _call(self, fn, payload, timeout=TIMEOUT):
        p = dict(payload)
        p["p_token"] = self.cfg.get("token", "")
        try:
            r = rpc(self.cfg, fn, p, timeout)
        except RegError as e:
            if e.kind in ("net", "server"):
                self._fail(e)
            else:
                self.last_error = "%s: %s" % (e.kind, e)
            raise
        self._ok()
        return r

    # ---- antrean kirim (dipanggil DB.set di dalam transaksi yang sama; TANPA commit di sini)
    def enqueue_tx(self, conn, awb, status):
        src = src_for(status)
        if not src or not self.active():
            return
        conn.execute("INSERT OR IGNORE INTO reg_outbox(event_id, awb, source, created) VALUES(?,?,?,?)",
                     (uuid.uuid4().hex, awb.upper(), src, now_s()))
        self.wake.set()

    def pending(self):
        with self.db.lock:
            return self.db.c.execute("SELECT COUNT(*) FROM reg_outbox").fetchone()[0]

    def backfill(self, days=30):
        """Masukkan riwayat lokal (BERHASIL / SUDAH JMS dalam `days` hari terakhir) ke antrean. Mengembalikan jumlah."""
        since = (dt.datetime.now() - dt.timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        n = 0
        with self.db.lock:
            rows = self.db.c.execute("SELECT awb, status FROM awb WHERE status IN (?,?) AND updated>=?",
                                     (core.BERHASIL, core.SUDAH_JMS, since)).fetchall()
            for awb, st in rows:
                cur = self.db.c.execute("INSERT OR IGNORE INTO reg_outbox(event_id, awb, source, created) VALUES(?,?,?,?)",
                                        (uuid.uuid4().hex, awb.upper(), src_for(st), now_s()))
                n += cur.rowcount
            self.db.c.commit()
        self.wake.set()
        return n

    # ---- pengecekan sebelum mendaftar
    def _cache_done(self, awbs):
        out = set()
        with self.db.lock:
            for i in range(0, len(awbs), 400):
                part = awbs[i:i + 400]
                q = "SELECT awb FROM reg_cache WHERE state='DONE' AND awb IN (%s)" % ",".join("?" * len(part))
                out.update(r[0] for r in self.db.c.execute(q, part).fetchall())
        return out

    def _remember_done(self, awbs):
        if not awbs:
            return
        with self.db.lock:
            self.db.c.executemany("INSERT OR REPLACE INTO reg_cache(awb,state,seen) VALUES(?,'DONE',?)",
                                  [(a, time.time()) for a in awbs])
            self.db.c.commit()

    def check(self, awbs, claim=True):
        """{awb: 'DONE'|'CLAIMED'|'FREE'}. Kosong/tidak lengkap bila server tidak bisa dijangkau: pemanggil lanjut seperti biasa."""
        if not awbs or not self.active() or self.breaker_open():
            return {}
        up = {a: a.upper() for a in awbs}
        res = {}
        try:
            known = self._cache_done(list(up.values()))
        except Exception:
            known = set()
        ask = []
        for a, u in up.items():
            if u in known:
                res[a] = "DONE"
            elif not claim and time.time() - self.mem_free.get(u, 0) < FREE_TTL:
                res[a] = "FREE"
            else:
                ask.append(a)
        for i in range(0, len(ask), 100):
            part = ask[i:i + 100]
            try:
                r = self._call("dadju_cek_batch", {"p_awbs": [up[a] for a in part], "p_claim": bool(claim),
                                                   "p_claim_min": CLAIM_MIN}) or []
            except RegError:
                return res
            except Exception as e:
                self._fail(e)
                return res
            back = {str(x.get("awb", "")).upper(): x.get("state") for x in r if isinstance(x, dict)}
            done = []
            for a in part:
                st = back.get(up[a])
                if st in ("DONE", "CLAIMED", "FREE"):
                    res[a] = st
                    if st == "DONE":
                        done.append(up[a])
                    elif st == "FREE":
                        self.mem_free[up[a]] = time.time()
            self._remember_done(done)
        return res

    def release(self, awbs):
        if not awbs or not self.active() or self.breaker_open():
            return
        try:
            self._call("dadju_lepas", {"p_awbs": [a.upper() for a in awbs]})
        except Exception:
            pass

    # ---- thread sinkronisasi
    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_ev.clear()
        self.thread = threading.Thread(target=self._loop, name="registry-sync", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_ev.set()
        self.wake.set()

    def _loop(self):
        while not self.stop_ev.is_set():
            self.wake.wait(5.0)
            self.wake.clear()
            if self.stop_ev.is_set():
                break
            try:
                self._auto_step()
                self.sync_once()
            except Exception as e:
                self.last_error = "sync: %s" % e

    def sync_once(self):
        """Kirim satu putaran antrean. Mengembalikan jumlah terkirim (untuk uji)."""
        if not self.active() or self.breaker_open():
            return 0
        sent = 0
        while not self.stop_ev.is_set():
            with self.db.lock:
                rows = self.db.c.execute("SELECT event_id, awb, source, tries FROM reg_outbox WHERE next_try<=? "
                                         "ORDER BY created LIMIT 200", (time.time(),)).fetchall()
            if not rows:
                break
            items = [{"awb": r[1], "source": r[2]} for r in rows]
            try:
                self._call("dadju_kirim_batch", {"p_items": items}, timeout=8.0)
            except RegError as e:
                self._retry(rows, e)
                break
            except Exception as e:
                self._fail(e)
                self._retry(rows, e)
                break
            with self.db.lock:
                self.db.c.executemany("DELETE FROM reg_outbox WHERE event_id=?", [(r[0],) for r in rows])
                self.db.c.commit()
            self._remember_done([r[1] for r in rows])
            sent += len(rows)
            if len(rows) < 200:
                break
        if sent:
            self._set_meta("last_sync", now_s())
        self._maybe_clean()
        return sent

    def _retry(self, rows, e):
        with self.db.lock:
            for ev, _a, _s, tries in rows:
                wait = BACKOFF[min(tries, len(BACKOFF) - 1)]
                self.db.c.execute("UPDATE reg_outbox SET tries=tries+1, next_try=?, last_error=? WHERE event_id=?",
                                  (time.time() + wait, str(e)[:200], ev))
            self.db.c.commit()

    def _set_meta(self, k, v):
        with self.db.lock:
            self.db.c.execute("INSERT OR REPLACE INTO reg_meta(k,v) VALUES(?,?)", (k, v))
            self.db.c.commit()

    def get_meta(self, k, default=""):
        with self.db.lock:
            r = self.db.c.execute("SELECT v FROM reg_meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    def _maybe_clean(self):
        if time.time() - self.last_clean < CLEAN_EVERY:
            return
        self.last_clean = time.time()
        try:
            self._call("dadju_bersih_jika_perlu", {})
        except Exception:
            pass

    # ---- dialog Status Sinkronisasi
    def local_status(self):
        return {"enabled": self.cfg.get("enabled", False), "configured": self.configured(), "name": self.cfg.get("name", ""),
                "pending": self.pending() if self.configured() else 0, "last_ok": self.last_ok,
                "last_sync": self.get_meta("last_sync"), "error": self.last_error, "breaker": self.breaker_open(),
                "auto": self.auto_pending()}

    def server_status(self):
        return self._call("dadju_status", {}, timeout=6.0)

    def count_old(self, days):
        return int((self._call("dadju_hitung_hapus", {"p_days": int(days)}, timeout=6.0) or {}).get("would_delete", 0))

    def sandi_required(self):
        """True bila server memakai sandi admin. Server yang belum memakai skrip sandi (fungsi tidak ada) = False (perilaku lama)."""
        try:
            return bool((self._call("dadju_sandi_status", {}, timeout=6.0) or {}).get("required"))
        except RegError as e:
            if e.kind == "key":                      # fungsi tidak ada di server (skrip sandi belum dijalankan)
                return False
            raise

    @staticmethod
    def _sandi_result(r):
        """Server menjawab {'error': 'SANDI_SALAH'|'SANDI_TERKUNCI'} (bukan galat HTTP) agar hitungan salah-sandi tersimpan."""
        if isinstance(r, dict) and r.get("error"):
            e = str(r["error"])
            raise RegError("sandi_lock" if "TERKUNCI" in e else "sandi", e)
        return r or {}

    def delete_old(self, days, sandi=None):
        if sandi is None:
            return int((self._call("dadju_hapus", {"p_days": int(days)}, timeout=15.0) or {}).get("deleted", 0))
        return int(self._sandi_result(self._call("dadju_hapus", {"p_days": int(days), "p_sandi": sandi}, timeout=15.0)).get("deleted", 0))

    def set_auto(self, enabled, days, sandi=None):
        """sandi=None: panggilan lama (server tanpa sandi). Sandi tidak pernah disimpan di aplikasi."""
        if sandi is None:
            self._call("dadju_set_auto", {"p_enabled": bool(enabled), "p_days": int(days)}, timeout=6.0)
        else:
            self._sandi_result(self._call("dadju_set_auto", {"p_enabled": bool(enabled), "p_days": int(days), "p_sandi": sandi}, timeout=6.0))

    def register(self, url, key, code, name):
        """Daftarkan komputer ini memakai kode sekali pakai. Mengembalikan None bila berhasil, atau RegError.kind."""
        url, key = check_url(url), (key or "").strip()
        if not url or not key or not (code or "").strip() or not (name or "").strip():
            return "config"
        try:
            r = rpc({"url": url, "key": key}, "dadju_daftar", {"p_code": code.strip(), "p_name": name.strip()}, 8.0)
        except RegError as e:
            return e.kind
        if not isinstance(r, dict) or not r.get("token"):
            return "server"
        self.cfg = {"enabled": True, "url": url, "key": key, "token": r["token"], "name": name.strip(),
                    "machine_id": str(r.get("machine_id", ""))}
        save_cfg(self.cfg)
        self._ok()
        self.wake.set()
        return None

    def set_enabled(self, on):
        self.cfg["enabled"] = bool(on)
        save_cfg(self.cfg)
        self.wake.set()


# ------------------------------------------------------------------ objek aktif (dibaca core.DB.set)
ACTIVE = None


def install(db):
    global ACTIVE
    ensure_tables(db.c)
    db.c.commit()
    ACTIVE = Registry(db)
    ACTIVE.wake.set()                                   # daftar otomatis langsung saat aplikasi dibuka
    ACTIVE.start()
    return ACTIVE


def enqueue_tx(conn, awb, status):
    r = ACTIVE
    if r is not None:
        try:
            r.enqueue_tx(conn, awb, status)
        except Exception:
            pass


# ------------------------------------------------------------------ pintu pemeriksaan bersama (dipakai bot LAMA: Excel dan input manual)
class Gate:
    """Menanyakan registry bersama SEBELUM sebuah resi dikerjakan di JMS (satu aturan yang sama dengan bot WhatsApp / Daftar Resi).
    verdict(): 'DONE' (sudah didaftarkan komputer lain), 'CLAIMED' (sedang dikerjakan komputer lain), 'FREE' (boleh, klaim diambil)
    atau '' (registry mati / server tidak terjangkau: lanjut seperti biasa, JMS sendiri menolak resi ganda). Jaringan per kelompok
    kecil (CHUNK), hasilnya diingat selama satu putaran."""

    def __init__(self, claim=True):
        self.claim = claim
        self.seen = {}

    @staticmethod
    def on():
        r = ACTIVE
        return r is not None and r.active()

    def verdict(self, awb, upcoming=()):
        r = ACTIVE
        if r is None or not r.active():
            return ""
        if awb not in self.seen:
            grp = [awb] + [a for a in upcoming if a != awb and a not in self.seen][:CHUNK - 1]
            try:
                got = r.check(grp, claim=self.claim)
            except Exception:
                got = {}
            for a in grp:
                self.seen[a] = got.get(a, "")
        return self.seen.get(awb, "")

    def forget(self, awb):
        self.seen.pop(awb, None)

    def screen(self, it, rest, db, tr):
        """Keputusan untuk SATU item bot lama (kunci: awb, urut, reason) sebelum menyentuh JMS. Mengembalikan None (kerjakan) atau
        (status, catatan, kunci_log) bila dilewati; keadaan sudah ditulis ke database. tr(kunci, *arg) = fungsi terjemah."""
        h = db.get(it["awb"])
        if h and core.is_done(h[0]):                       # menu lain sudah menyelesaikannya selagi antre
            note = "Sudah berhasil sebelumnya, dilewati" if h[0] == core.BERHASIL else "Sudah terdaftar di JMS, dilewati"
            it["status"], it["note"] = h[0], note
            return h[0], note, ""
        rv = self.verdict(it["awb"], [x["awb"] for x in rest])
        if rv == "DONE":
            note = tr("reg_note_done")
            it["status"], it["note"] = core.SUDAH_JMS, note
            db.set(it["awb"], it["urut"], it["reason"], core.SUDAH_JMS, note, sync=False)
            return core.SUDAH_JMS, note, "reg_skip_done"
        if rv == "CLAIMED":                                # komputer lain sedang mengerjakan: jangan disentuh
            self.forget(it["awb"])
            note = tr("reg_note_claimed2")
            it["status"], it["note"] = core.BELUM, note
            db.set(it["awb"], it["urut"], it["reason"], core.BELUM, note)
            return core.BELUM, note, "reg_skip_claimed"
        return None

    def release_unused(self, db):
        """Lepas klaim sementara untuk resi yang diklaim tetapi tidak jadi dikerjakan (berhenti di tengah, dsb.)."""
        r = ACTIVE
        if r is None or not self.seen:
            return 0
        rel = []
        for a, v in self.seen.items():
            if v == "FREE":
                h = db.get(a)
                if not (h and core.is_done(h[0])):
                    rel.append(a)
        if rel:
            r.release(rel)
        return len(rel)


def precheck_items(items, db, note=""):
    """Langkah 'Validasi' bot lama: resi berstatus BELUM yang SUDAH didaftarkan komputer lain ditandai SUDAH TERDAFTAR DI JMS
    (tanpa klaim, tanpa membuka JMS). Mengembalikan jumlah yang ditandai. Server mati / tidak aktif: tidak melakukan apa pun."""
    g = Gate(claim=False)
    if not g.on():
        return 0
    todo = [i for i in items if i.get("status") == core.BELUM]
    n = 0
    for k, it in enumerate(todo):
        if g.verdict(it["awb"], [x["awb"] for x in todo[k + 1:]]) == "DONE":
            it["status"], it["note"] = core.SUDAH_JMS, note
            db.set(it["awb"], it["urut"], it["reason"], core.SUDAH_JMS, note, sync=False)
            n += 1
    return n
