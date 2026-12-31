"""Segarkan JMS berkala (v0.24.0) - FITUR OPSIONAL, bawaan MATI.
Menyegarkan (reload) halaman JMS yang sedang dipakai (Registrasi Retur dan Print Resi) pada jam/hari/interval yang diatur, supaya
sesi tetap terpakai dan popup yang menumpuk tertangani pada waktu yang aman. Hanya membaca/menyegarkan halaman; tidak membaca
sandi dan tidak menyelesaikan puzzle geser. Catatan jujur: menyegarkan halaman TIDAK menjamin sesi JMS diperpanjang bila server
memakai batas waktu mutlak; hasilnya dicatat di Riwayat Login JMS supaya terbukti dari data.

Cara aman: penyegaran hanya dijalankan di TITIK AMAN pada utas bot JMS (di antara dua resi, bukan di tengah satu resi), jadi
registrasi/print/pengecekan berhenti sejenak lalu lanjut otomatis; resi yang sudah BERHASIL tidak pernah diulang karena status
tersimpan di database. Pembacaan WhatsApp tidak menyentuh JMS sehingga tidak perlu dijeda."""
import datetime as dt
import threading
import time

import loginlog

DEFAULTS = {"enabled": False, "start": "18:00", "days": [1, 1, 1, 1, 1, 1, 1], "interval": 30, "last_ts": 0.0}
MIN_INTERVAL, MAX_INTERVAL = 5, 240
S_OFF, S_WAIT, S_PENDING, S_RUN, S_OK, S_FAIL, S_LOGIN, S_POPUP, S_SKIP = "off", "wait", "pending", "run", "ok", "fail", "login", "popup", "skip"


# ---------------------------------------------------------------------------- pengaturan
def parse_hhmm(s):
    """'18:00' -> menit sejak 00:00, atau None bila tidak valid."""
    try:
        h, m = str(s).strip().replace(".", ":").split(":")
        h, m = int(h), int(m)
        return h * 60 + m if 0 <= h < 24 and 0 <= m < 60 else None
    except Exception:
        return None


def normalize(cfg):
    """Pengaturan yang aman dari berkas konfigurasi (nilai rusak -> bawaan). Mengembalikan dict baru."""
    c = dict(DEFAULTS)
    try:
        c.update({k: v for k, v in (cfg or {}).items() if k in DEFAULTS})
    except Exception:
        pass
    c["enabled"] = bool(c["enabled"])
    if parse_hhmm(c["start"]) is None:
        c["start"] = DEFAULTS["start"]
    d = c["days"] if isinstance(c["days"], (list, tuple)) and len(c["days"]) == 7 else DEFAULTS["days"]
    c["days"] = [1 if x else 0 for x in d]
    try:
        c["interval"] = min(max(int(c["interval"]), MIN_INTERVAL), MAX_INTERVAL)
    except Exception:
        c["interval"] = DEFAULTS["interval"]
    try:
        c["last_ts"] = float(c["last_ts"] or 0)
    except Exception:
        c["last_ts"] = 0.0
    return c


# ---------------------------------------------------------------------------- jadwal (murni, mudah diuji)
def _slots(day, start_min, interval):
    base = dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=start_min)
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time())
    s = base
    while s < end:
        yield s
        s += dt.timedelta(minutes=interval)


def schedule(cfg, now, last_ts):
    """Mengembalikan (jatuh_tempo, berikutnya). Jatuh tempo = ada jadwal yang sudah lewat DAN belum disegarkan (satu kali saja,
    tidak ganda). Jadwal: hari terpilih, mulai jam `start`, tiap `interval` menit sampai tengah malam, waktu lokal komputer."""
    c = normalize(cfg)
    if not c["enabled"]:
        return False, None
    sm = parse_hhmm(c["start"])
    last = dt.datetime.fromtimestamp(last_ts) if last_ts else None
    due = False
    if c["days"][now.weekday()]:
        past = [s for s in _slots(now.date(), sm, c["interval"]) if s <= now]
        if past and (last is None or last < past[-1]):
            due = True
    nxt = None
    for add in range(0, 8):
        d = now.date() + dt.timedelta(days=add)
        if not c["days"][d.weekday()]:
            continue
        for s in _slots(d, sm, c["interval"]):
            if s > now:
                nxt = s
                break
        if nxt:
            break
    return due, nxt


# ---------------------------------------------------------------------------- pengendali (satu per aplikasi)
class Ctl:
    """Penjadwal. get_cfg() -> dict pengaturan (diubah dialog, dibaca ulang tiap detik: perubahan langsung berlaku tanpa mulai ulang);
    save() menyimpan konfigurasi; worker() -> automation.Worker."""

    def __init__(self, get_cfg, save, worker, now=None, log=None):
        self.get_cfg, self.save, self.worker = get_cfg, save, worker
        self.now = now or dt.datetime.now
        self.log = log or loginlog.write
        self.state = S_OFF
        self.info = ""
        self.t_event = None
        self.running = False
        self.lock = threading.Lock()
        self._stop = threading.Event()
        self._th = None

    def cfg(self):
        c = self.get_cfg()
        return c

    def settings(self):
        return normalize(self.cfg().get("jms_refresh"))

    def update(self, **kw):
        """Ubah pengaturan (dari dialog). Berlaku langsung."""
        c = self.cfg()
        cur = normalize(c.get("jms_refresh"))
        cur.update(kw)
        c["jms_refresh"] = normalize(cur)
        self.save()

    # -- satu pemeriksaan jadwal (dipanggil tiap beberapa detik)
    def tick(self):
        s = self.settings()
        if not s["enabled"]:
            if not self.running:
                self.state, self.info = S_OFF, ""
            return False
        now = self.now()
        due, nxt = schedule(s, now, s["last_ts"])
        if self.running:
            return False
        if due:
            return self.start_refresh(manual=False)
        if self.state in (S_OFF, S_PENDING):
            self.state = S_WAIT
        self.nxt = nxt
        return False

    def start_refresh(self, manual=True):
        w = self.worker()
        if w is None:
            self._finish(S_SKIP, "bot JMS tidak tersedia")
            return False
        with self.lock:
            if self.running:
                return False
            self.running = True
        try:
            w.refresh_cb = self._cb
            self.state, self.info = S_PENDING, ""
            w.request_refresh()
            return True
        except Exception as e:
            self._finish(S_FAIL, "%s" % str(e)[:100])
            return False

    def _finish(self, state, info):
        self.state, self.info = state, info
        self.t_event = self.now()
        self.running = False
        try:
            self.update(last_ts=time.time())
        except Exception:
            pass

    def _cb(self, event, info=""):
        """Dipanggil dari utas worker JMS."""
        if event == "start":
            self.state, self.info = S_RUN, ""
            self.log("penyegaran JMS dimulai")
        elif event == "ok":
            self._finish(S_OK, info)
            self.log("penyegaran JMS berhasil, sesi masih aktif%s" % ((" (%s)" % info) if info else ""))
        elif event == "login":
            self.state, self.info = S_LOGIN, info
            self.log("penyegaran JMS: sesi sudah habis (halaman login muncul)%s" % ((" - %s" % info) if info else ""))
        elif event == "login_idle":                  # bot menganggur: tidak menahan antrean; login manual lalu penyegaran berikutnya
            self._finish(S_LOGIN, info)
            self.log("penyegaran JMS: sesi sudah habis, menunggu login manual (bot sedang menganggur)")
        elif event == "resume":
            self._finish(S_OK, info)
            self.log("penyegaran JMS: login ulang terdeteksi, bot dilanjutkan")
        elif event == "popup":
            self._finish(S_POPUP, info)
            self.log("penyegaran JMS: popup tidak dikenal, bot dihentikan untuk diperiksa: %s" % info)
        elif event == "fail":
            self._finish(S_FAIL, info)
            self.log("penyegaran JMS gagal: %s" % info)
        elif event == "skip":
            self._finish(S_SKIP, info)
            self.log("penyegaran JMS dilewati: %s" % info)

    # -- teks status untuk layar
    def status_text(self):
        s = self.settings()
        if not s["enabled"]:
            return "Nonaktif"
        hm = lambda d: d.strftime("%d-%m %H:%M") if d.date() != self.now().date() else d.strftime("%H:%M")
        if self.state == S_PENDING:
            return "Dijeda: menunggu bot selesai satu resi, lalu menyegarkan"
        if self.state == S_RUN:
            return "Menyegarkan JMS sekarang..."
        if self.state == S_LOGIN:
            return "Sesi JMS habis: login manual, bot lanjut otomatis"
        if self.state == S_POPUP:
            return "Popup tidak dikenal: tutup manual, lalu mulai lagi"
        _due, nxt = schedule(s, self.now(), s["last_ts"])
        tail = ("berikutnya %s" % hm(nxt)) if nxt else "tidak ada hari terpilih"
        if self.state == S_OK and self.t_event:
            return "Terakhir %s berhasil | %s" % (hm(self.t_event), tail)
        if self.state == S_FAIL:
            return "Gagal (%s) | %s" % (self.info, tail)
        if self.state == S_SKIP:
            return "Dilewati: %s | %s" % (self.info, tail)
        return "Aktif | %s" % tail

    def start(self):
        if self._th is None:
            def loop():
                while not self._stop.wait(5.0):
                    try:
                        self.tick()
                    except Exception:
                        pass
            self._th = threading.Thread(target=loop, daemon=True)
            self._th.start()

    def stop(self):
        self._stop.set()


# ---------------------------------------------------------------------------- bagian Worker (utas bot JMS)
class RefreshMixin:
    """Ditambahkan ke automation.Worker. Penyegaran SELALU berjalan di utas worker (Playwright hanya boleh dipakai dari utas itu)."""
    REFRESH_LOGIN_POLL = 3.0

    def _rinit(self):
        if not hasattr(self, "refresh_req"):
            self.refresh_req = threading.Event()
            self.refresh_cb = None

    def request_refresh(self):
        self._rinit()
        self.refresh_req.set()
        self.submit(self.refresh_job)            # bila bot sedang menganggur: jalan lewat antrean; bila bot bekerja: di titik aman

    def refresh_job(self):
        self._rinit()
        if self.refresh_req.is_set():
            self.refresh_session(in_loop=False)

    def safe_point(self, stop=None):
        """Dipanggil bot di AWAL tiap resi (formulir kosong). Mengembalikan None (lanjut) atau teks alasan bila bot harus berhenti
        (popup tak dikenal). TIDAK PERNAH melempar galat."""
        self._rinit()
        if not self.refresh_req.is_set():
            return None
        try:
            r = self.refresh_session(in_loop=True, stop=stop)
            return r.get("block") if r else None
        except Exception as e:                    # noqa: BLE001
            self._rcb("fail", str(e)[:100])
            return None

    def _rcb(self, event, info=""):
        cb = getattr(self, "refresh_cb", None)
        if cb:
            try:
                cb(event, info)
            except Exception:
                pass

    def _pages_in_use(self):
        out = []
        for p in (getattr(self, "page", None), getattr(self, "print_page", None)):
            try:
                if p is not None and not p.is_closed() and p not in out:
                    out.append(p)
            except Exception:
                pass
        return out

    def _reload(self, p, main):
        resp = p.reload(wait_until="domcontentloaded", timeout=30000)
        if resp is not None and getattr(resp, "status", 200) >= 400:
            raise RuntimeError("server menjawab HTTP %s" % resp.status)
        try:
            p.wait_for_load_state("load", timeout=20000)
        except Exception:
            pass
        t0 = time.time()
        while time.time() - t0 < 15:                              # halaman benar-benar tampil (ada kolom isian)
            try:
                if p.locator("input:visible").count():
                    break
            except Exception:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("halaman tidak tampil setelah disegarkan")
        if main:
            self.settle_popups(4.0)                               # popup lama ditutup dengan aturan yang sudah ada
            self.ensure_no_popup(6.0)                             # popup tak dikenal: berhenti (PopupBlocked)

    def refresh_session(self, in_loop, stop=None):
        self._rinit()
        self.refresh_req.clear()
        pages = self._pages_in_use()
        if not pages:
            self._rcb("skip", "JMS belum dibuka")
            return {"state": "skip"}
        self._rcb("start")
        try:
            for p in pages:
                self._reload(p, main=(p is getattr(self, "page", None)))
        except Exception as e:
            if e.__class__.__name__ == "PopupBlocked":
                self._rcb("popup", str(e)[:120])
                return {"state": "popup", "block": str(e)}
            self._rcb("fail", str(e)[:120])
            return {"state": "fail"}
        try:
            st = self.login_state()
        except Exception:
            st = "ok"
        if st != "login":
            self._rcb("ok", "%d halaman" % len(pages))
            return {"state": "ok"}
        self._rcb("login", "menunggu login manual")
        if not in_loop:
            self._rcb("login_idle", "menunggu login manual")
            return {"state": "login"}
        # di tengah pekerjaan: bot DIJEDA, antrean tersimpan di database; tunggu pengguna login lagi, lalu lanjut otomatis
        last_note = time.time()
        while True:
            if stop and stop():
                self._rcb("fail", "dihentikan saat menunggu login")
                return {"state": "login", "block": "dihentikan saat menunggu login"}
            time.sleep(self.REFRESH_LOGIN_POLL)
            try:
                if self.login_state() != "login":
                    break
            except Exception:
                pass
            if time.time() - last_note > 300:
                last_note = time.time()
                if getattr(self, "notify", None):
                    try:
                        self.notify("Sesi JMS habis. Login manual di Chrome; bot melanjutkan otomatis.")
                    except Exception:
                        pass
        try:
            self.goto_register()
            self.settle_popups(4.0)
            self.ensure_no_popup(6.0)
        except Exception as e:
            if e.__class__.__name__ == "PopupBlocked":
                self._rcb("popup", str(e)[:120])
                return {"state": "popup", "block": str(e)}
        self._rcb("resume", "")
        return {"state": "ok"}
