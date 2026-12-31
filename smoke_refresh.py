"""Uji v0.24 Tahap 6: Segarkan JMS berkala (jms_refresh.py). Halaman JMS TIRUAN (tanpa Chrome); utas Worker asli dipakai."""
import datetime as dt
import os
import queue
import sys
import tempfile
import threading
import time

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import automation
import jms_refresh as JR
import loginlog

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


def at(y, mo, d, h, mi=0):
    return dt.datetime(y, mo, d, h, mi)


# ---------------------------------------------------------------- jadwal (hari: 2026-12-28 = Senin)
base = dict(enabled=True, start="18:00", days=[1, 1, 1, 1, 1, 0, 0], interval=30, last_ts=0)
mon = lambda h, m=0: at(2026, 12, 28, h, m)
check("Bawaan MATI", JR.DEFAULTS["enabled"] is False and JR.normalize(None)["enabled"] is False)
check("Mati: tidak pernah jatuh tempo", JR.schedule(dict(base, enabled=False), mon(18, 5), 0) == (False, None))
check("Sebelum jam mulai: belum jatuh tempo, berikutnya 18:00", JR.schedule(base, mon(17, 59), 0) == (False, mon(18)))
check("Tepat jam mulai: jatuh tempo", JR.schedule(base, mon(18), 0)[0] is True)
due, nxt = JR.schedule(base, mon(18, 5), 0)
check("18:05: jatuh tempo, berikutnya 18:30", due and nxt == mon(18, 30))
last = mon(18, 6).timestamp()
check("Sudah disegarkan di slot 18:00: TIDAK ganda sampai 18:30", JR.schedule(base, mon(18, 20), last)[0] is False)
check("Slot 18:30 datang: jatuh tempo lagi", JR.schedule(base, mon(18, 31), last)[0] is True)
check("Aplikasi dibuka telat 20:10: hanya SATU penyegaran (bukan serentetan)", JR.schedule(base, mon(20, 10), 0)[0] is True and JR.schedule(base, mon(20, 10), mon(20, 11).timestamp())[0] is False)
sat = at(2026, 1, 3, 19)                                      # Sabtu: tidak dipilih
check("Hari tidak dipilih: tidak jatuh tempo; berikutnya Senin 18:00", JR.schedule(base, sat, 0) == (False, at(2026, 1, 5, 18)))
check("Jadwal berhenti tengah malam (23:45 masih jatuh tempo, 00:10 hari berikutnya mulai ulang dari 18:00)", JR.schedule(base, mon(23, 45), 0)[0] and JR.schedule(base, at(2026, 12, 29, 0, 10), mon(23, 40).timestamp())[0] is False)
check("Interval 60 menit", JR.schedule(dict(base, interval=60), mon(18, 5), 0)[1] == mon(19))
check("Jam mulai tengah hari + interval menit", JR.schedule(dict(base, start="07:15", interval=45), mon(7, 20), 0)[1] == mon(8))
bad = JR.normalize({"enabled": 1, "start": "99:99", "days": [1], "interval": "x", "last_ts": "abc"})
check("Konfigurasi rusak -> bawaan aman", bad["start"] == "18:00" and len(bad["days"]) == 7 and bad["interval"] == 30 and bad["last_ts"] == 0.0 and bad["enabled"] is True)
check("Interval dibatasi 5..240", JR.normalize({"interval": 1})["interval"] == 5 and JR.normalize({"interval": 9999})["interval"] == 240)
check("Jam dapat ditulis 18.00 atau 18:00", JR.parse_hhmm("18.00") == 1080 and JR.parse_hhmm("7:5") == 425 and JR.parse_hhmm("25:00") is None)


# ---------------------------------------------------------------- halaman JMS tiruan + Worker asli
class Resp:
    def __init__(self, st):
        self.status = st


class Loc:
    def __init__(self, n):
        self.n = n

    def count(self):
        return self.n


class Page:
    def __init__(self, name, ev):
        self.name, self.ev, self.url = name, ev, "https://jms.jntexpress.id/app/operatingPlatformIndex/returnManageAdd"
        self.status, self.closed, self.after_reload_url, self.inputs = 200, False, None, 1

    def reload(self, **k):
        self.ev.append("reload:" + self.name)
        time.sleep(0.05)
        if self.after_reload_url:
            self.url = self.after_reload_url
        return Resp(self.status)

    def wait_for_load_state(self, *a, **k):
        pass

    def locator(self, sel):
        return Loc(self.inputs)

    def is_closed(self):
        return self.closed


def mkworker(ev, unknown_popup=False):
    w = automation.Worker()
    w.page = Page("reg", ev)
    w.settle_popups = lambda s=3.0: 0

    def nopop(s=8.0):
        if unknown_popup:
            raise automation.PopupBlocked("Ada popup JMS yang tidak bisa ditutup bot: aneh")
    w.ensure_no_popup = nopop
    w.goto_register = lambda: ev.append("goto_register")
    return w


def wait(cond, t=10):
    t0 = time.time()
    while time.time() - t0 < t:
        if cond():
            return True
        time.sleep(0.05)
    return False


def mkctl(w, cfg, now):
    saved = []
    c = JR.Ctl(lambda: cfg, lambda: saved.append(1), lambda: w, now=lambda: now[0], log=lambda m: LOGS.append(m))
    return c


LOGS = []

# ---- 1. bot menganggur: jadwal tiba -> penyegaran jalan lewat antrean, sukses, tidak ganda
ev = []
w = mkworker(ev)
w.print_page = Page("print", ev)
cfg = {"jms_refresh": dict(base)}
now = [mon(18, 5)]
ctl = mkctl(w, cfg, now)
ctl_off = mkctl(w, {}, now)
ctl_off.tick()
ctl_off2 = mkctl(w, {"jms_refresh": dict(base, enabled=False)}, now)
ctl_off2.tick()
time.sleep(0.3)
check("Mati (bawaan): tick tidak menyentuh JMS dan status Nonaktif", ev == [] and ctl_off.status_text() == "Nonaktif" and ctl_off2.status_text() == "Nonaktif", str(ev))
ctl.tick()
check("Bot menganggur: jadwal tiba -> halaman Registrasi dan Print sama-sama disegarkan", wait(lambda: ctl.state == JR.S_OK) and ev == ["reload:reg", "reload:print"], str(ev))
check("Hasil dicatat ke Riwayat Login JMS", any("berhasil" in m for m in LOGS), str(LOGS))
check("last_ts tersimpan (tidak jatuh tempo lagi di slot yang sama)", cfg["jms_refresh"]["last_ts"] > 0 and (ctl.tick(), True)[1])
n = len(ev)
now[0] = mon(18, 20)
ctl.tick()
time.sleep(0.3)
check("Tidak ada penyegaran ganda di slot yang sama", len(ev) == n)
check("Teks status: terakhir berhasil + berikutnya", "berhasil" in ctl.status_text() and "berikutnya" in ctl.status_text(), ctl.status_text())
# perubahan pengaturan langsung berlaku tanpa mulai ulang
ctl.update(enabled=False)
check("Dimatikan lewat pengaturan: langsung Nonaktif", ctl.status_text() == "Nonaktif")

# ---- 2. bot BEKERJA: penyegaran terjadi di antara dua resi, bukan di tengah satu resi
ev2 = []
w2 = mkworker(ev2)
cfg3 = {"jms_refresh": dict(base)}
now3 = [mon(18, 5)]
ctl3 = mkctl(w2, cfg3, now3)
done = threading.Event()
trigger = threading.Event()
stop = threading.Event()


def bot_job():
    for i in range(1, 7):
        w2.safe_point(stop.is_set)
        ev2.append("mulai%d" % i)
        if i == 2:
            trigger.set()
            time.sleep(0.4)                                   # resi 2 masih berjalan saat penyegaran diminta
        ev2.append("selesai%d" % i)
    done.set()


w2.submit(bot_job)
trigger.wait(5)
ctl3.tick()
check("Penyegaran diminta saat bot bekerja", wait(lambda: done.is_set()))
i_rl = ev2.index("reload:reg")
check("Penyegaran terjadi di antara resi (setelah selesai2, sebelum mulai3), tidak di tengah resi", ev2[i_rl - 1] == "selesai2" and ev2[i_rl + 1] == "mulai3", str(ev2))
check("Bot melanjutkan otomatis dan semua 6 resi selesai", ev2.count("selesai6") == 1 and ev2.count("reload:reg") == 1)
check("Status: berhasil", ctl3.state == JR.S_OK)

# ---- 3. sesi habis di tengah pekerjaan: bot dijeda, login manual terdeteksi, lanjut
ev3 = []
w3 = mkworker(ev3)
w3.REFRESH_LOGIN_POLL = 0.1
w3.page.after_reload_url = "https://jms.jntexpress.id/login"
cfg4 = {"jms_refresh": dict(base)}
ctl4 = mkctl(w3, cfg4, [mon(18, 5)])
trig3, done3 = threading.Event(), threading.Event()


def bot3():
    for i in range(1, 5):
        w3.safe_point(stop.is_set)
        ev3.append("mulai%d" % i)
        if i == 1:
            trig3.set()
            time.sleep(0.2)
        ev3.append("selesai%d" % i)
    done3.set()


w3.submit(bot3)
trig3.wait(5)
ctl4.tick()
check("Sesi habis: bot DIJEDA (resi 2 tidak mulai) dan status 'Sesi habis'", wait(lambda: ctl4.state == JR.S_LOGIN) and "mulai2" not in ev3 and "login manual" in ctl4.status_text(), ctl4.status_text())
time.sleep(0.5)
check("Selama menunggu login: tetap dijeda", "mulai2" not in ev3 and not done3.is_set())
w3.page.url = "https://jms.jntexpress.id/app/operatingPlatformIndex/returnManageAdd"      # pengguna login manual
check("Login manual terdeteksi: halaman Registrasi dibuka lagi dan bot lanjut otomatis", wait(lambda: done3.is_set()) and "goto_register" in ev3 and ev3.index("goto_register") < ev3.index("mulai2"), str(ev3))
check("Resi tidak diulang setelah login (tiap resi hanya sekali)", all(ev3.count("mulai%d" % i) == 1 for i in range(1, 5)))
check("Dicatat ke riwayat: sesi habis dan login ulang", any("sesi sudah habis" in m for m in LOGS) and any("login ulang" in m for m in LOGS))

# ---- 4. sesi habis, tombol Hentikan ditekan saat menunggu
ev4 = []
w4 = mkworker(ev4)
w4.REFRESH_LOGIN_POLL = 0.1
w4.page.after_reload_url = "https://jms.jntexpress.id/login"
st4 = threading.Event()
res4 = {}
ctl5 = mkctl(w4, {"jms_refresh": dict(base)}, [mon(18, 5)])
w4.refresh_cb = ctl5._cb
ctl5.running = True
w4.refresh_req.set()
th = threading.Thread(target=lambda: res4.update(r=w4.safe_point(st4.is_set)))
th.start()
time.sleep(0.5)
st4.set()
th.join(5)
check("Hentikan saat menunggu login: bot keluar dengan pesan (tidak menggantung)", not th.is_alive() and "dihentikan" in str(res4.get("r")), str(res4))

# ---- 5. bot menganggur + sesi habis: tidak menahan antrean
ev5 = []
w5 = mkworker(ev5)
w5.page.after_reload_url = "https://jms.jntexpress.id/login"
ctl6 = mkctl(w5, {"jms_refresh": dict(base)}, [mon(18, 5)])
ctl6.tick()
check("Menganggur + sesi habis: selesai cepat, status Sesi habis, pengendali tidak macet", wait(lambda: ctl6.state == JR.S_LOGIN and not ctl6.running))
ran = []
w5.submit(lambda: ran.append(1))
check("Antrean worker tidak tertahan (perintah lain tetap jalan)", wait(lambda: ran == [1]))

# ---- 6. popup tak dikenal, HTTP 500, halaman kosong, JMS belum dibuka
ev6 = []
w6 = mkworker(ev6, unknown_popup=True)
ctl7 = mkctl(w6, {"jms_refresh": dict(base)}, [mon(18, 5)])
got = {}
trig6 = threading.Event()


def bot6():
    got["r"] = w6.safe_point(stop.is_set)
    trig6.set()


w6.refresh_cb = ctl7._cb
ctl7.running = True
w6.refresh_req.set()
w6.submit(bot6)
check("Popup tak dikenal: bot diminta BERHENTI dengan pesan, status Popup", wait(trig6.is_set) and "popup" in str(got["r"]).lower() and ctl7.state == JR.S_POPUP, str(got))
ev7 = []
w7 = mkworker(ev7)
w7.page.status = 500
ctl8 = mkctl(w7, {"jms_refresh": dict(base)}, [mon(18, 5)])
ctl8.tick()
check("HTTP 500: status Gagal, bot tidak berhenti, tidak melempar galat", wait(lambda: ctl8.state == JR.S_FAIL) and "HTTP 500" in ctl8.info, ctl8.info)
ev8 = []
w8 = mkworker(ev8)
w8.page.inputs = 0
w8.safe_point  # noqa
ctl9 = mkctl(w8, {"jms_refresh": dict(base)}, [mon(18, 5)])
import jms_refresh
orig_sleep = time.sleep
ctl9.tick()
check("Halaman tidak tampil setelah disegarkan: Gagal (diperiksa, bukan dianggap berhasil)", wait(lambda: ctl9.state == JR.S_FAIL, 25) and "tidak tampil" in ctl9.info, ctl9.info)
w9 = automation.Worker()
ctl10 = mkctl(w9, {"jms_refresh": dict(base)}, [mon(18, 5)])
ctl10.tick()
check("JMS belum dibuka: dilewati dengan pesan jelas", wait(lambda: ctl10.state == JR.S_SKIP) and "belum dibuka" in ctl10.info)

# ---- 7. bot lain: loop register_batch / check_batch memakai titik aman dan berhenti bila diminta
import m4_run as RUN
import m4_jms as JMS
import core
src = {f: open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f), encoding="utf-8").read() for f in ("app.py", "m4_run.py", "m4_jms.py", "ui_print.py", "m4_ctl.py", "automation.py")}
check("Titik aman terpasang di semua bot: Excel/manual, Daftar Resi+Full Otomatis, Cek kelayakan, Print Resi",
      "safe_point" in src["app.py"] and "safe_point" in src["m4_run.py"] and "safe_point" in src["m4_jms.py"] and "safe_point" in src["ui_print.py"]
      and "def safe_point" in src["m4_ctl.py"] and "RefreshMixin" in src["automation.py"])
db = core.DB(os.path.join(tempfile.mkdtemp(), "t.db"))
RUN.ensure_table(db)


class Env:
    def __init__(self, blk):
        self.blk, self.log, self.processed = blk, (lambda m: None), []

    def online(self):
        return True

    def wait_online(self, log):
        return True

    def settle_popups(self, s):
        return 0

    def safe_point(self, stop):
        return self.blk

    def process(self, job, factor, log):
        self.processed.append(job["awb"])
        return core.BERHASIL, "", 0.1


it = dict(RUN._blank("JY9000000001", 1), photo="x.jpg", state=RUN.SIAP, reason=RUN.DD_TOLAK, decision="TOLAK")
RUN.save_row(db, it)
env = Env("Ada popup JMS yang tidak bisa ditutup bot: x")
r = RUN.register_batch([it], db, env, threading.Event(), threading.Event())
check("register_batch: titik aman minta berhenti -> berhenti 'popup', resi TIDAK diproses", r["stopped"] == "popup" and env.processed == [], str(r))
print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
