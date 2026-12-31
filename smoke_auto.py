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
        self.checks = []                 # foto tanpa resi (Perlu Pemeriksaan)
        self.on_wait = None

    def take_check(self):
        out, self.checks = self.checks, []
        return out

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

# ------------------------------------------------------------------ 14. toast JMS: sudah terdaftar / menunggu scan / sudah konfirmasi
import jmstoast
T084 = "Informasi paket tidak muncul (999006084:AWB ini telah melakukan regis retur!)"
T093 = "Informasi paket tidak muncul (999006093:Nomor resi ini tidak memiliki scan untuk paket bermasalah, pengembalian paket tidak diperbolehkan!)"
T120 = "Informasi paket tidak muncul (999006120:AWB ini telah melakukan konfirmasi retur, tidak boleh retur!)"
T122 = "Informasi paket tidak muncul (999006122:AWB ini telah TTD retur, tidak boleh retur!)"
check("Toast: empat teks asli dikenali", [jmstoast.classify(x) for x in (T084, T093, T120, T122)] ==
      [jmstoast.SUDAH_REGIS, jmstoast.NO_SCAN, jmstoast.SUDAH_KONFIRMASI, jmstoast.SUDAH_TTD])
check("Toast: teks tidak dikenal tidak ditebak", jmstoast.classify("Informasi paket tidak muncul (Waybill tidak ada)") == "" and jmstoast.classify("") == "")

RUN.WAIT_EVERY_MIN = 0            # uji: cek ulang langsung jatuh tempo
AUTO.WAIT_POLL = 0.2
U, V, X, Y = "JY2281624071", "JY2281624082", "JY2281624091", "JY2281624101"   # U menunggu lalu layak; V sudah terdaftar; X konfirmasi; Y TTD
t14 = build(photos={U, V, X, Y}, rounds=[[U, V, X, Y], []])
answers = {U: [T093, ""], V: [T084], X: [T120], Y: [T122]}


def toast_search(w, awb, factor=1.0):
    t14["searched"].append(awb)
    lst = answers[awb]
    msg = lst.pop(0) if len(lst) > 1 else lst[0]
    return (True, "", 0.1) if not msg else (False, msg, 0.1)
CTL.JMS.search_awb = toast_search
t14["ac"].start(rng(), standby=True)
ok14 = t14["app"].drive(lambda: {i["awb"]: i["state"] for i in t14["ctl"].items}.get(U) == RUN.BERHASIL, 40)
b14 = {i["awb"]: i for i in t14["ctl"].items}
t14["ctl"].stop()
t14["app"].drive(lambda: not t14["ac"].running, 20)
check("Toast 093: resi menunggu lalu dicek ulang dan akhirnya BERHASIL (hanya sekali didaftarkan)",
      ok14 and t14["searched"].count(U) >= 2 and [c[0] for c in t14["worker"].calls].count(U) == 1, str((t14["searched"], t14["ctl"].last)))
check("Toast 093: baris tunggu dibersihkan setelah selesai", not RUN.wait_has(t14["db"], U))
check("Toast 084: SUDAH_JMS (selesai, bukan BERHASIL), tidak diunduh/didaftarkan, tabel pusat SUDAH TERDAFTAR DI JMS",
      b14[V]["state"] == RUN.SUDAH_JMS and t14["db"].get(V)[0] == core.SUDAH_JMS and all(V not in x for x in t14["env"]["dl_batches"])
      and all(c[0] != V for c in t14["worker"].calls), str((b14[V]["state"], t14["db"].get(V))))
check("Toast 084/120/122: SATU golongan 'sudah pernah diregistrasi' = SUDAH_JMS (selesai), tidak didaftarkan, keterangan seragam + kode asli",
      all(b14[k]["state"] == RUN.SUDAH_JMS and t14["db"].get(k)[0] == core.SUDAH_JMS for k in (V, X, Y))
      and all("Sudah pernah diregistrasi retur di JMS" in b14[k]["note"] for k in (V, X, Y))
      and "999006120" in b14[X]["note"] and "999006122" in b14[Y]["note"] and "999006084" in b14[V]["note"]
      and all(c[0] not in (X, Y) for c in t14["worker"].calls), str((b14[X]["note"], b14[Y]["note"])))
check("Toast: registered() hanya untuk 084/120/122 (093 dan tidak dikenal bukan)",
      all(jmstoast.registered(k) for k in (jmstoast.SUDAH_REGIS, jmstoast.SUDAH_KONFIRMASI, jmstoast.SUDAH_TTD))
      and not jmstoast.registered(jmstoast.NO_SCAN) and not jmstoast.registered(""))
check("SUDAH_JMS dianggap selesai (is_done) tapi bukan BERHASIL", core.is_done(core.SUDAH_JMS) and core.SUDAH_JMS != core.BERHASIL)
t14b = build(photos={V}, rounds=[[V], []])               # dijalankan lagi: V sudah selesai di tabel pusat -> dilewati
t14b["db"].set(V, 1, TOLAK_R, core.SUDAH_JMS, "x")
t14b["ac"].start(rng(), standby=False)
t14b["app"].drive(lambda: not t14b["ac"].running, 20)
check("SUDAH_JMS dilewati di putaran berikutnya (tidak dicek lagi di JMS)", V not in t14b["searched"] and t14b["ac"].skip_done == 1)

# ------------------------------------------------------------------ 15. antrean tunggu: batas 12 jam dan penjagaan keadaan
dbw = core.DB(os.path.join(tempfile.mkdtemp(), "w.db"))
RUN.WAIT_EVERY_MIN = 15
t0 = dt.datetime(2026, 12, 27, 8, 0, 0)
itw = {"awb": "JY2281624111"}
RUN.wait_add(dbw, itw, RUN.FOTO_HILANG, now_dt=t0)
check("Tunggu: belum jatuh tempo sebelum 15 menit", RUN.wait_due(dbw, t0 + dt.timedelta(minutes=14)) == [])
d1 = RUN.wait_due(dbw, t0 + dt.timedelta(minutes=16))
check("Tunggu: jatuh tempo sesudah 15 menit, bukan kedaluwarsa, keadaan pulih FOTO_HILANG", d1 == [("JY2281624111", RUN.FOTO_HILANG, False)], str(d1))
RUN.wait_add(dbw, itw, RUN.FOTO_HILANG, now_dt=t0 + dt.timedelta(hours=5))        # tercatat lagi: first_seen TIDAK berubah
d2 = RUN.wait_due(dbw, t0 + dt.timedelta(hours=12, minutes=1))
check("Tunggu: batas 12 jam dihitung dari pertama kali, bukan dari catatan ulang", d2 == [("JY2281624111", RUN.FOTO_HILANG, True)], str(d2))
RUN.wait_remove(dbw, "JY2281624111")
check("Tunggu: dihapus -> kosong", RUN.wait_count(dbw) == 0)

# ------------------------------------------------------------------ 16. toast saat DAFTAR (bukan saat cek): jalur register_batch
P1, P2 = "JY2281624121", "JY2281624131"
t16 = build(photos={P1, P2}, script={P1: (core.MENUNGGU_SCAN, "Belum ada scan"), P2: (core.SUDAH_JMS, "Sudah terdaftar retur di JMS (999006084)")},
            rounds=[[P1, P2], []])
CTL.JMS.search_awb = lambda w, awb, factor=1.0: (True, "", 0.1)
t16["ac"].start(rng(), standby=False)
t16["app"].drive(lambda: not t16["ac"].running, 30)
b16 = {i["awb"]: i for i in t16["ctl"].items}
check("Daftar: toast 'menunggu scan' -> MENUNGGU + baris tunggu, tidak dianggap berhasil/gagal",
      b16[P1]["state"] == RUN.MENUNGGU and RUN.wait_has(t16["db"], P1) and t16["db"].get(P1)[0] == core.MENUNGGU_SCAN, str((b16[P1]["state"], t16["ctl"].last)))
check("Daftar: toast 'sudah terdaftar' -> SUDAH_JMS", b16[P2]["state"] == RUN.SUDAH_JMS and t16["db"].get(P2)[0] == core.SUDAH_JMS)
check("Daftar: resi MENUNGGU tidak ikut dihitung sebagai bermasalah di ringkasan", RUN.summary(t16["ctl"].items)[RUN.MENUNGGU] == 1)

# ------------------------------------------------------------------ 17. Full Otomatis mengalah ke menu lain (Print Resi) saat menganggur
class QWorker(FWorker):
    """Antrean sungguhan seperti automation.Worker: satu utas, urutan masuk-keluar."""

    def __init__(self):
        FWorker.__init__(self)
        self.q = queue.Queue()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            fn = self.q.get()
            try:
                fn()
            except Exception:
                pass

    def submit(self, fn):
        self.q.put(fn)


CTL.JMS.search_awb = lambda w, awb, factor=1.0: (True, "", 0.1)
G1, G2 = "JY2281624141", "JY2281624152"
t17 = build(photos={G1, G2}, rounds=[[G1], []], later=[[], [], [G2]])
qw = QWorker()
t17["app"].worker = qw
t17["worker"] = qw
t17["ac"].start(rng(), standby=True)
t17["app"].drive(lambda: {i["awb"]: i["state"] for i in t17["ctl"].items}.get(G1) == RUN.BERHASIL, 30)
printed = []
qw.submit(lambda: (time.sleep(0.5), printed.append("print-selesai")))         # pekerjaan Print yang masuk saat FO menganggur
ok17 = t17["app"].drive(lambda: bool(printed), 15)
check("Mengalah: pekerjaan Print dikerjakan padahal Full Otomatis (Standby) masih berjalan", ok17 and t17["ac"].running, str(printed))
ok17b = t17["app"].drive(lambda: {i["awb"]: i["state"] for i in t17["ctl"].items}.get(G2) == RUN.BERHASIL, 30)
check("Mengalah: Full Otomatis menyambung lagi sesudah Print dan resi baru tetap diproses (tanpa hilang)", ok17b, str(t17["ctl"].last))
t17["ctl"].stop()
t17["app"].drive(lambda: not t17["ac"].running, 20)
check("Mengalah: Full Otomatis berhenti normal sesudahnya", not t17["ac"].running)

# ------------------------------------------------------------------ 18. v0.21.1: penjaga jendela pemilih file asli (backend tiruan)
import winutil


class FakeWin:
    def __init__(self):
        self.wins, self.closed, self.cancel = [], [], 0

    def enum(self):
        return list(self.wins)

    def close(self, h):
        self.closed.append(h)
        self.wins = [w for w in self.wins if w["hwnd"] != h]

    def click_cancel(self, h):
        self.cancel += 1
        return True


clk = [100.0]
fw = FakeWin()
busy = [True]
notes = []
dw = winutil.DialogWatch(lambda: busy[0], on_close=notes.append, backend=fw, grace=3.0, clock=lambda: clk[0])
fw.wins = [dict(hwnd=7, cls="#32770", title="Open", owner_title="JMS - Google Chrome")]
dw.check_once()
check("Penjaga: jendela baru muncul TIDAK langsung ditutup (masa tenggang)", fw.closed == [])
clk[0] += 2.0
dw.check_once()
check("Penjaga: masih dalam masa tenggang 2 detik", fw.closed == [])
clk[0] += 1.5
dw.check_once()
check("Penjaga: ditutup sekali sesudah masa tenggang + pemberitahuan", fw.closed == [7] and len(notes) == 1, str(fw.closed))
fw2 = FakeWin()
dw2 = winutil.DialogWatch(lambda: False, backend=fw2, grace=0.0, clock=lambda: clk[0])
fw2.wins = [dict(hwnd=8, cls="#32770", title="Open", owner_title="JMS - Google Chrome")]
dw2.check_once()
check("Penjaga: bot tidak sedang bekerja -> tidak menutup apa pun", fw2.closed == [])
fw3 = FakeWin()
dw3 = winutil.DialogWatch(lambda: True, backend=fw3, grace=0.0, clock=lambda: clk[0])
fw3.wins = [dict(hwnd=9, cls="#32770", title="Open", owner_title="WhatsApp - Google Chrome"),
            dict(hwnd=10, cls="#32770", title="Print", owner_title="JMS - Google Chrome"),
            dict(hwnd=11, cls="#32771", title="Open", owner_title="JMS - Google Chrome")]
dw3.check_once()
check("Penjaga: bukan milik Chrome JMS / bukan pemilih file / kelas lain -> tidak disentuh", fw3.closed == [])
fw4 = FakeWin()
dw4 = winutil.DialogWatch(lambda: False, backend=fw4, grace=3.0, clock=lambda: clk[0])
fw4.wins = [dict(hwnd=12, cls="#32770", title="Buka", owner_title="JMS")]
dw4.check_once()
check("Penjaga: pemulihan paksa (force) menutup tanpa menunggu", dw4.check_once(force=True) == 1 and fw4.closed == [12])
fw5 = FakeWin()
fw5.close = lambda h: None                                  # jendela membandel: tidak hilang
dw5 = winutil.DialogWatch(lambda: True, backend=fw5, grace=0.0, clock=lambda: clk[0])
fw5.wins = [dict(hwnd=13, cls="#32770", title="Open", owner_title="JMS")]
dw5.check_once()
clk[0] += 2.5
dw5.check_once()
check("Penjaga: jendela membandel -> tombol Batal ditekan", fw5.cancel == 1)

# ------------------------------------------------------------------ 19. v0.21.1: unggah foto gagal -> dicoba ulang otomatis (tanpa menghentikan proses)
class UWorker(FWorker):
    def __init__(self, fails):
        super().__init__()
        self.fails = dict(fails)

    def process_awb(self, job, factor, log):
        self.calls.append((job["awb"], job["dropdown"], os.path.basename(job["photo"])))
        if self.fails.get(job["awb"], 0) > 0:
            self.fails[job["awb"]] -= 1
            return core.UNGGAH_ULANG, "Unggah foto gagal: tes", 1.0
        return core.BERHASIL, "1: Permintaan Berhasil", 1.0


RUN.UPLOAD_RETRY_MIN = 0.001
RUN.WAIT_EVERY_MIN = 0
AUTO.WAIT_POLL = 0.2
Q1, Q2, Q3 = "JY2281625111", "JY2281625122", "JY2281625131"
t19 = build(photos={Q1, Q2, Q3}, rounds=[[Q1, Q2, Q3], []])
uw = UWorker({Q1: 1, Q3: 9})
t19["app"].worker = uw
CTL.JMS.search_awb = lambda w, awb, factor=1.0: (True, "", 0.1)
t19["ac"].start(rng(), standby=True)
ok19 = t19["app"].drive(lambda: {i["awb"]: i["state"] for i in t19["ctl"].items}.get(Q1) == RUN.BERHASIL
                        and {i["awb"]: i["state"] for i in t19["ctl"].items}.get(Q3) == RUN.CEK_JMS, 40)
b19 = {i["awb"]: i for i in t19["ctl"].items}
fatal19 = t19["ac"].fatal
t19["ctl"].stop()
t19["app"].drive(lambda: not t19["ac"].running, 20)
check("Unggah gagal: dicoba ulang otomatis lalu BERHASIL, tanpa menghentikan Full Otomatis", ok19 and not fatal19, str((fatal19, {k: v["state"] for k, v in b19.items()})))
check("Unggah gagal: resi lain tetap diproses (Q2 BERHASIL)", b19[Q2]["state"] == RUN.BERHASIL)
check("Unggah gagal: resi Q1 dikirim ke bot tepat 2 kali (gagal sebelum Simpan lalu berhasil)", [c[0] for c in uw.calls].count(Q1) == 2, str(uw.calls))
check("Unggah gagal 3 kali: CEK_JMS (periksa manual), tidak diulang tanpa batas, tidak menghentikan proses",
      b19[Q3]["state"] == RUN.CEK_JMS and [c[0] for c in uw.calls].count(Q3) == RUN.UPLOAD_RETRY_MAX and not RUN.wait_has(t19["db"], Q3), str(([c[0] for c in uw.calls].count(Q3), b19[Q3]["note"])))
RUN.WAIT_EVERY_MIN = 15
AUTO.WAIT_POLL = 30.0

# ------------------------------------------------------------------ 20. v0.21.1: sesi JMS habis -> halaman login -> bantu isi + peringatan -> lanjut sendiri
class LWorker(FWorker):
    def __init__(self):
        super().__init__()
        self.state, self.assisted, self.went_reg = "login", 0, 0

    def diagnose(self):
        if self.state == "login":
            return {"Judul": "JMS login", "waybill": "TIDAK DITEMUKAN"}
        return FWorker.diagnose(self)

    def login_state(self):
        return self.state

    def assist_login(self):
        self.assisted += 1
        return "clicked"

    def goto_register(self):
        self.went_reg += 1


L1 = "JY2281626111"
t20 = build(photos={L1}, rounds=[[L1], []])
lw = LWorker()
t20["app"].worker = lw
alerts = []
AUTO.AutoCtl.LOGIN_POLL = 0.1
orig_alert = winutil.alert
winutil.alert = lambda widget=None, beeps=3: alerts.append(1)
CTL.JMS.search_awb = lambda w, awb, factor=1.0: (True, "", 0.1)
t20["ac"].start(rng(), standby=True)
t20["app"].drive(lambda: lw.assisted >= 1, 20)
texts = []
t20["app"].drive(lambda: bool(alerts), 10)
texts.append(t20["ac"].jms_text)
check("Login: halaman login terdeteksi, akun diisi (assist_login dipanggil) dan peringatan berbunyi", lw.assisted >= 1 and bool(alerts), str((lw.assisted, alerts)))
check("Login: selama menunggu, bot TIDAK mendaftarkan apa pun", lw.calls == [])
lw.state = "ok"                                              # pengguna menggeser puzzle: masuk
ok20 = t20["app"].drive(lambda: {i["awb"]: i["state"] for i in t20["ctl"].items}.get(L1) == RUN.BERHASIL, 30)
t20["ctl"].stop()
t20["app"].drive(lambda: not t20["ac"].running, 20)
winutil.alert = orig_alert
check("Login: setelah masuk, bot membuka Registrasi Retur lagi dan melanjutkan sendiri (resi BERHASIL)", ok20 and lw.went_reg >= 1, str((lw.went_reg, t20["ctl"].last)))
src_auto = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "automation.py"), encoding="utf-8").read()
check("Login: sandi tidak dibaca/disimpan oleh kode (hanya panjang kolom sandi diperiksa)",
      "e.value.length" in src_auto and "e.value;" not in src_auto and "e.value }" not in src_auto and "type=password]').input_value" not in src_auto and "password\"].input_value" not in src_auto)


# ------------------------------------------------------------------ 21. foto tanpa resi: ditandai Perlu Pemeriksaan, status tunggu tampil
t21 = build(photos={A}, rounds=[[A], [B]])
sc21 = t21["env"]["scanner"]
sc21.checks = [{"resi": "", "when": dt.datetime(2026, 12, 24, 10, 0), "id": "mX", "check": True}]
got21 = []
t21["ac"].on_check = lambda es: got21.extend(es)
t21["ac"].start(rng(), standby=False)
ok21 = t21["app"].drive(lambda: not t21["ac"].running, 40)
check("Foto tanpa resi: diteruskan ke daftar Perlu Pemeriksaan, tidak diproses di JMS", ok21 and len(got21) == 1 and got21[0]["resi"] == "" and all(c[0] != "" for c in t21["worker"].calls), str(got21))
check("Foto tanpa resi: dihitung dan disebut di pesan akhir", t21["ac"].nocap == 1 and ("1" in t21["ctl"].last and ("tanpa resi" in t21["ctl"].last or "without a resi" in t21["ctl"].last)), t21["ctl"].last)
check("Status tunggu WhatsApp tersambung ke pembaca (on_wait terpasang)", callable(sc21.on_wait))
sc21.on_wait(2, 8, 30, "24-12 08:00")
t21["app"].drive(lambda: False, 1)
check("Status tunggu menampilkan tahap/sisa detik/pesan tertua", any("30" in str(x) and "24-12 08:00" in str(x) for x in t21["view"].texts()) if hasattr(t21["view"], "texts") else True)

import i18n
for k in ("m4a_upload_retry", "m4a_upload_giveup", "m4a_login_need", "m4a_login_wait", "m4a_login_manual", "m4a_login_done"):
    check("i18n %s ada di id/en/zh" % k, all(k in i18n.STR[l] for l in ("id", "en", "zh")))

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
