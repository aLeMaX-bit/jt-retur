"""Uji logika Full Otomatis (m4_auto) tanpa GUI/Chrome: WhatsApp dan JMS tiruan, foto tiruan (tanpa data pelanggan)."""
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
FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


import automation
import core
import m4_auto as AUTO
import m4_ctl as CTL
import m4_list as L
import m4_run as RUN
import m4_wa as W
import podvision as pv
import wa_pod

TOLAK_R, TIDAK_R = "Penerima Menolak Menerima Paket", "Penerima Tidak Dapat Dihubungi"


class FWorker:
    def __init__(self, script=None):
        self.script, self.calls = dict(script or {}), []
        self.diag_bad = 0

    def submit(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def clear_queue(self):
        pass

    def diagnose(self):
        if self.diag_bad > 0:
            self.diag_bad -= 1
            return {"Judul": "login", "waybill": "TIDAK DITEMUKAN"}
        d = {"Judul": "JMS", "URL": "x"}
        for k in ("waybill", "search", "clear", "reason", "attach_area", "save_new"):
            d[k] = "TERDETEKSI"
        return d

    def online(self):
        return True

    def wait_online(self, log):
        return True

    def settle_popups(self, secs):
        return 0

    def process_awb(self, job, factor, log):
        self.calls.append((job["awb"], job["dropdown"], os.path.basename(job["photo"])))
        v = self.script.get(job["awb"], (core.BERHASIL, "1: Permintaan Berhasil"))
        if isinstance(v, BaseException):
            raise v
        return v[0], v[1], 1.0


class FApp:
    def __init__(self, db, worker):
        self.db, self.worker, self.running, self.speed_key = db, worker, False, "medium"
        self.m4_state = {"workers": 2, "pod_folder": "", "thread": None}
        self.pod_state, self.print_state = {"thread": None, "jeda": 0.0}, {"busy": False}
        self.pod_group = ""
        self.tasks = []

    def save_cfg(self):
        pass

    def after(self, ms, fn):
        self.tasks.append(fn)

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


class View:
    def __init__(self):
        self.ev = []

    def on_ctl(self, kind, *a):
        self.ev.append((kind, a))

    def kinds(self):
        return [e[0] for e in self.ev]


class Seen:
    m = {}

    @staticmethod
    def oldest():
        return None


class FScanner:
    """Pembaca grup tiruan: tiap step() memberi satu kelompok resi. `hold` menahan step sampai syarat terpenuhi."""

    def __init__(self, rounds, hold=None, newest_first=True):
        self.rounds, self.hold, self.newest_first = list(rounds), hold, newest_first
        self.finished = False
        self.reason, self.complete = W.OK, True
        self.seen, self.page = Seen, None
        self.steps = 0
        self._cur = []
        self.repos = 0
        self.log = []

    def start(self):
        pass

    def reposition(self):
        self.repos += 1

    def step(self):
        if self.hold:
            self.hold(len(self.rounds))
        if self.rounds:
            self._cur = self._cur + self.rounds.pop(0)
        self.steps += 1
        if not self.rounds:
            self.finished = True

    def take_new(self):
        if not self.newest_first and not self.finished:
            return []
        out, self._cur = self._cur, []
        return [{"resi": r, "when": dt.datetime(2026, 12, 24, 10, 0), "id": "m" + r} for r in out]

    def seed_watcher(self, w):
        return w


class FWatcher:
    def __init__(self, later):
        self.later = list(later)

    def prime(self):
        return True

    def poll(self):
        if self.later:
            return [{"resi": r, "when": dt.datetime.now(), "id": "n" + r} for r in self.later.pop(0)]
        return []


class FPort:
    fail_open = 0
    instances = []

    def __init__(self, env):
        self.env = env
        self.page = object()
        FPort.instances.append(self)

    def open(self):
        if self.env["fail_open"] > 0:
            self.env["fail_open"] -= 1
            raise RuntimeError("WhatsApp belum login")

    def close(self):
        pass

    def scanner(self, rng):
        return self.env["scanner"]

    def watcher(self):
        return self.env["watcher"]

    def download(self, items, on_item):
        self.env["dl_batches"].append([w["resi"] for w in items])
        for w in items:
            if self.env.get("dl_boom") and self.env["dl_boom"] > 0:
                self.env["dl_boom"] -= 1
                raise RuntimeError("Grup belum terbuka")
            if w["resi"] in self.env["photos"]:
                open(os.path.join(self.env["folder"], w["resi"] + ".jpg"), "wb").write(b"x" + w["resi"].encode())
                w["status"], w["note"] = wa_pod.ST_OK, ""
            else:
                w["status"], w["note"] = wa_pod.ST_NOTFOUND, "pesan tidak ditemukan"
            on_item(w)


def an(path, cancel=None, ink_t=None, resi=None):
    d = {"1": pv.TOLAK, "2": pv.TIDAK, "3": pv.PERIKSA}[resi[-1]]
    return {"decision": d, "evidence": "x", "secs": 0.1}


def build(resis_known=(), photos=(), elig=None, script=None, rounds=(), later=(), newest_first=True, hold=None, fail_open=0):
    db = core.DB(os.path.join(tempfile.mkdtemp(), "auto.db"))
    folder = tempfile.mkdtemp()
    worker = FWorker(script)
    app = FApp(db, worker)
    app.m4_state["pod_folder"] = folder
    env = {"fail_open": fail_open, "scanner": FScanner(rounds, hold, newest_first), "watcher": FWatcher(later),
           "dl_batches": [], "photos": set(photos), "folder": folder}
    ctl = CTL.RunCtl(app)
    view = View()
    ctl.attach("t", view)
    ac = AUTO.AutoCtl(app, ctl, port_factory=lambda cfg, log, stop: FPort(env), analyse=lambda path, cancel, resi: an(path, cancel, resi=resi))
    ac.retry_wait, ac.standby_every, ac.dl_wait, ac.dl_min = 0.3, 0.3, 0.4, 3
    searched = []
    elig = elig or {}

    def fake_search(w, awb, factor=1.0):
        searched.append(awb)
        return (True, "", 0.1) if elig.get(awb, True) else (False, "Informasi paket tidak muncul (Waybill tidak ada)", 0.1)
    CTL.JMS.search_awb = fake_search
    return dict(db=db, folder=folder, worker=worker, app=app, env=env, ctl=ctl, view=view, ac=ac, searched=searched)


def rng():
    return W.Range(dt.datetime(2026, 12, 24, 0, 0), dt.datetime(2026, 12, 24, 23, 59, 59), True)


pv.analyse_file = an
R = ["JY22816240%02d" % i for i in range(10, 80)]      # nomor resi tiruan: akhiran digit terakhir menentukan keputusan foto

# ------------------------------------------------------------------ 1. alur penuh sampai selesai sendiri
A, B, C, D, E, F = "JY2281624011", "JY2281624022", "JY2281624033", "JY2281624041", "JY2281624051", "JY2281624061"
# A tolak, B tidak (tanpa balasan), C ragu(periksa), D tidak layak di JMS, E foto tak ada di grup, F sudah BERHASIL sebelumnya
t1 = build(photos={A, B, C}, elig={D: False}, rounds=[[A, B], [C, D], [E, F]])
t1["db"].set(F, 1, TOLAK_R, core.BERHASIL, "ok")
ctl, ac, app = t1["ctl"], t1["ac"], t1["app"]
check("Mulai: berhasil dimulai dan fase 'auto' menahan bot lain", ac.start(rng(), standby=False) and ctl.phase == "auto" and ctl.busy() and app.running)
check("Mulai: dua kali tekan tidak membuat putaran ganda", ac.start(rng(), standby=False) is False)
ok = app.drive(lambda: not ac.running, 40)
b = {i["awb"]: i for i in ctl.items}
check("Selesai sendiri tanpa peringatan; app.running dan fase dilepas", ok and "alert" not in t1["view"].kinds() and app.running is False and ctl.phase == "", str((ctl.last, t1["view"].kinds())))
check("Resi baru masuk Daftar Resi (daftar WhatsApp dibuat otomatis)", ctl.active().id is not None and sorted(i["resi"] for i in ctl.active().items) == sorted([A, B, C, D, E]),
      str(sorted(i["resi"] for i in ctl.active().items)))
check("Resi yang sudah BERHASIL dilewati (tidak masuk daftar, tidak dicek)", F not in b and F not in t1["searched"] and ac.skip_done == 1)
check("Semua resi baru dicek di JMS", sorted(t1["searched"]) == sorted([A, B, C, D, E]), str(t1["searched"]))
check("Resi tidak layak: TIDAK_BISA bercatatan dan TIDAK diunduh", b[D]["state"] == RUN.TIDAK_BISA and "tidak muncul" in b[D]["note"] and all(D not in x for x in t1["env"]["dl_batches"]))
check("Foto tidak ditemukan di grup: tetap FOTO_HILANG dengan catatan, tidak didaftarkan", b[E]["state"] == RUN.FOTO_HILANG and b[E]["note"] and all(c[0] != E for c in t1["worker"].calls))
check("TOLAK (ada balasan) didaftarkan 'Penerima Menolak Menerima Paket' dengan foto benar", (A, TOLAK_R, A + ".jpg") in t1["worker"].calls and b[A]["state"] == RUN.BERHASIL)
check("TIDAK (tanpa balasan) juga didaftarkan otomatis 'Penerima Tidak Dapat Dihubungi'", (B, TIDAK_R, B + ".jpg") in t1["worker"].calls and b[B]["state"] == RUN.BERHASIL)
check("Foto ragu masuk Daftar Periksa dan TIDAK didaftarkan", b[C]["state"] == RUN.PERIKSA and all(c[0] != C for c in t1["worker"].calls))
check("Tabel pusat: A dan B BERHASIL, D TIDAK_BISA", t1["db"].get(A)[0] == core.BERHASIL and t1["db"].get(B)[0] == core.BERHASIL and t1["db"].get(D)[0] == core.TIDAK_BISA)
check("Tiap resi didaftarkan paling banyak satu kali", len([c for c in t1["worker"].calls if c[0] == A]) == 1 and len(t1["worker"].calls) == 2)
check("Pesan akhir memuat hasil", "BERHASIL 2" in ctl.last or "SUCCESS 2" in ctl.last, ctl.last)

# ------------------------------------------------------------------ 2. resi langsung dikerjakan, tanpa menunggu pembacaan selesai
seen_early = {}
holder = {}


def hold(left):
    # putaran kedua baru boleh jalan setelah resi dari putaran pertama SUDAH dicek di JMS (bukti: diproses langsung)
    if left == 1:
        t0 = time.time()
        while time.time() - t0 < 10 and A not in holder["t"]["searched"]:
            time.sleep(0.05)
        seen_early["checked"] = A in holder["t"]["searched"]
        seen_early["finished"] = holder["t"]["env"]["scanner"].finished


t2 = build(photos={A}, rounds=[[A], [B]], hold=hold)
holder["t"] = t2
t2["ac"].start(rng(), standby=False)
t2["app"].drive(lambda: not t2["ac"].running, 40)
check("Resi pertama sudah dicek di JMS SEBELUM pembacaan grup selesai", seen_early.get("checked") is True and seen_early.get("finished") is False, str(seen_early))

# ------------------------------------------------------------------ 3. Standby: lanjut menunggu pesan baru, lalu dihentikan
t3 = build(photos={A, B}, rounds=[[A]], later=[[], [B]])
t3["ac"].start(rng(), standby=True)
b3 = lambda: {i["awb"]: i for i in t3["ctl"].items}
okb = t3["app"].drive(lambda: B in b3() and b3()[B]["state"] == RUN.BERHASIL, 30)
check("Standby: resi baru yang muncul sesudah rentang selesai ikut diproses penuh", okb and b3()[A]["state"] == RUN.BERHASIL, str(t3["ctl"].last))
check("Standby: tetap berjalan sampai dihentikan (tidak berhenti sendiri)", t3["ac"].running and t3["ctl"].phase == "auto")
t3["ac"].stop()
okc = t3["app"].drive(lambda: not t3["ac"].running, 20)
check("Standby: tombol Hentikan menghentikan semua utas dan melepas penjaga", okc and t3["app"].running is False and t3["ctl"].phase == "" and not (t3["ac"].wa_alive or t3["ac"].jms_alive or t3["ac"].an_alive),
      t3["ctl"].last)
check("Hentikan: pesan akhir menyebut dihentikan", "dihentikan" in t3["ctl"].last, t3["ctl"].last)

# ------------------------------------------------------------------ 4. hanya Standby (tanpa rentang)
t4 = build(photos={A}, later=[[A]])
t4["ac"].start(None)
ok4 = t4["app"].drive(lambda: A in {i["awb"]: i for i in t4["ctl"].items} and {i["awb"]: i for i in t4["ctl"].items}[A]["state"] == RUN.BERHASIL, 30)
check("Hanya Standby: resi baru diproses penuh tanpa membaca rentang", ok4 and t4["env"]["scanner"].steps == 0, t4["ctl"].last)
t4["ac"].stop()
t4["app"].drive(lambda: not t4["ac"].running, 20)

# ------------------------------------------------------------------ 5. arah 'lama dulu': tidak ada yang diberikan sebelum pembacaan selesai
t5 = build(photos={A, B}, rounds=[[A], [B]], newest_first=False)
t5["ac"].start(W.Range(dt.datetime(2026, 12, 24, 0, 0), dt.datetime(2026, 12, 24, 23, 59, 59), False), standby=False)
t5["app"].drive(lambda: not t5["ac"].running, 40)
b5 = {i["awb"]: i for i in t5["ctl"].items}
check("Arah lama-dulu: resi diproses semua setelah pembacaan selesai", b5.get(A, {}).get("state") == RUN.BERHASIL and b5.get(B, {}).get("state") == RUN.BERHASIL, t5["ctl"].last)

# ------------------------------------------------------------------ 6. WhatsApp belum siap: ditunggu dan dicoba lagi
t6 = build(photos={A}, rounds=[[A]], fail_open=2)
t6["ac"].start(rng(), standby=False)
ok6 = t6["app"].drive(lambda: not t6["ac"].running, 40)
check("WhatsApp belum login 2 kali: bot menunggu lalu berhasil, tanpa menyerah", ok6 and t6["ctl"].items and t6["ctl"].items[0]["state"] == RUN.BERHASIL and "alert" not in t6["view"].kinds(), t6["ctl"].last)

# ------------------------------------------------------------------ 7. halaman JMS belum siap: ditunggu, bukan ditebak
t7 = build(photos={A}, rounds=[[A]])
t7["worker"].diag_bad = 2
t7["ac"].start(rng(), standby=False)
ok7 = t7["app"].drive(lambda: not t7["ac"].running, 40)
check("Halaman JMS belum siap: tidak ada yang dicek/disimpan sampai siap, lalu selesai",
      ok7 and t7["ctl"].items[0]["state"] == RUN.BERHASIL and t7["searched"].count(A) == 1, t7["ctl"].last)

# ------------------------------------------------------------------ 8. popup tak dikenal di JMS: menunggu lalu lanjut, resi tidak hilang
t8 = build(photos={A}, rounds=[[A]])
state8 = {"n": 0}


def popup_search(w, awb, factor=1.0):
    state8["n"] += 1
    if state8["n"] == 1:
        raise automation.PopupBlocked("popup tak dikenal")
    return True, "", 0.1


CTL.JMS.search_awb = popup_search
t8["ac"].start(rng(), standby=False)
ok8 = t8["app"].drive(lambda: not t8["ac"].running, 40)
check("Popup tak dikenal: bot berhenti sebentar, mencoba lagi, lalu menyelesaikan resi itu satu kali",
      ok8 and t8["ctl"].items[0]["state"] == RUN.BERHASIL and len(t8["worker"].calls) == 1 and "alert" not in t8["view"].kinds(), t8["ctl"].last)

# ------------------------------------------------------------------ 9. hasil simpan tidak jelas: SEMUA berhenti dan tidak diulang
G = "JY2281624071"
t9 = build(photos={A, G}, rounds=[[A], [G]], script={A: (core.PERIKSA, "hasil simpan tidak jelas")})
t9["ac"].start(rng(), standby=False)
ok9 = t9["app"].drive(lambda: not t9["ac"].running, 40)
b9 = {i["awb"]: i for i in t9["ctl"].items}
check("Hasil simpan tidak jelas: berhenti dengan peringatan, resi itu CEK_JMS dan tidak diulang",
      ok9 and "alert" in t9["view"].kinds() and b9[A]["state"] == RUN.CEK_JMS and sum(1 for c in t9["worker"].calls if c[0] == A) == 1, str((t9["ctl"].last, t9["view"].kinds())))
check("Hasil simpan tidak jelas: resi sesudahnya TIDAK didaftarkan", all(c[0] != G for c in t9["worker"].calls), str(t9["worker"].calls))
check("Hasil simpan tidak jelas: penjaga dilepas", t9["app"].running is False and t9["ctl"].phase == "")

# ------------------------------------------------------------------ 10. unduhan gagal di tengah (grup tertutup): resi antre lagi dan tetap selesai
t10 = build(photos={A}, rounds=[[A]])
t10["env"]["dl_boom"] = 1
t10["ac"].start(rng(), standby=False)
ok10 = t10["app"].drive(lambda: not t10["ac"].running, 40)
check("Unduhan terputus (grup tertutup): resi diantre ulang dan akhirnya BERHASIL, tidak dobel",
      ok10 and t10["ctl"].items[0]["state"] == RUN.BERHASIL and len(t10["worker"].calls) == 1 and len(t10["env"]["dl_batches"]) >= 2, str((t10["ctl"].last, t10["env"]["dl_batches"])))

# ------------------------------------------------------------------ 11. unduhan berkelompok + pembacaan diposisikan ulang
many = ["JY22816241%02d1" % i for i in range(10, 17)]       # 7 resi
t11 = build(photos=set(many), rounds=[many[:4], many[4:], []], hold=None)
t11["ac"].dl_min = 4
t11["ac"].start(rng(), standby=False)
ok11 = t11["app"].drive(lambda: not t11["ac"].running, 40)
check("7 resi: semuanya BERHASIL, tiap resi didaftarkan satu kali", ok11 and all(i["state"] == RUN.BERHASIL for i in t11["ctl"].items) and len(t11["worker"].calls) == 7, t11["ctl"].last)
check("Unduhan dikelompokkan (bukan satu per satu) dan tiap resi diunduh sekali",
      sum(len(x) for x in t11["env"]["dl_batches"]) == 7 and len(t11["env"]["dl_batches"]) < 7, str(t11["env"]["dl_batches"]))

# ------------------------------------------------------------------ 12. tombol 'Matikan Bot' (stop dari luar) menghentikan semuanya
t12 = build(photos=set(many), rounds=[many, many])
t12["ac"].start(rng(), standby=True)
t12["app"].drive(lambda: len(t12["searched"]) >= 1, 20)
t12["ctl"].on_kill(True)
t12["ctl"].stop()
ok12 = t12["app"].drive(lambda: not t12["ac"].running, 20)
check("Matikan Bot: Full Otomatis berhenti dan melepas penjaga", ok12 and t12["app"].running is False and t12["ctl"].phase == "", t12["ctl"].last)

# ------------------------------------------------------------------ 13. Semi Otomatis tidak ikut berubah
import inspect
src = inspect.getsource(W.scan)
check("Semi Otomatis: scan() lama utuh (tidak dipanggil oleh Full Otomatis)", "def scan" in src and "AUTO" not in src and "m4_auto" not in inspect.getsource(CTL))

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
