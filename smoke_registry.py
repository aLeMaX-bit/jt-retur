"""Uji registry bersama (registry.py) dengan SERVER TIRUAN (bukan Supabase asli): pendaftaran, antrean kirim,
dua komputer, klaim, offline, pemutus sirkuit, batas waktu, dan perilaku bila dimatikan. Tanpa data pelanggan."""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


import core
import m4_jms as JMS
import m4_run as RUN
import registry as R

KEY = "sb_publishable_fake_key"


# ------------------------------------------------------------------ server tiruan (meniru fungsi SQL dadju_*)
class Srv:
    def __init__(self):
        self.lock = threading.Lock()
        self.awb = {}                    # awb -> dict(status, source, machine, claim_until)
        self.machines = {}               # token -> id
        self.codes = {"KODE1": True}
        self.conflicts = []
        self.mode = ""                   # "" | "down" | "slow"
        self.calls = []
        self.auto = (True, 30)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self):
        return "https://127.0.0.1:%d" % self.port

    def _handler(self):
        srv = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n) or b"{}")
                fn = self.path.rsplit("/", 1)[-1]
                if srv.mode == "slow":
                    time.sleep(6)
                if srv.mode == "down":
                    return self._send(503, {"message": "down"})
                if self.headers.get("apikey") != KEY:
                    return self._send(401, {"message": "Invalid API key"})
                try:
                    out = srv.call(fn, body)
                except PermissionError:
                    return self._send(400, {"message": "AUTH"})
                except ValueError as e:
                    return self._send(400, {"message": str(e)})
                self._send(200, out)

            def _send(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
        return H

    def call(self, fn, p):
        with self.lock:
            self.calls.append(fn)
            if fn == "dadju_daftar":
                if not self.codes.pop(p["p_code"].upper(), False):
                    raise ValueError("KODE")
                tok = "tok%d" % (len(self.machines) + 1)
                self.machines[tok] = "mid%d" % (len(self.machines) + 1)
                return {"machine_id": self.machines[tok], "token": tok}
            m = self.machines.get(p.get("p_token"))
            if not m:
                raise PermissionError()
            now = time.time()
            if fn == "dadju_cek_batch":
                out = []
                for a in p["p_awbs"]:
                    r = self.awb.get(a)
                    if r and r["status"] == "DONE":
                        out.append({"awb": a, "state": "DONE"})
                    elif r and r["status"] == "CLAIM" and r["claim_until"] > now and r["machine"] != m:
                        out.append({"awb": a, "state": "CLAIMED"})
                    else:
                        if p.get("p_claim"):
                            self.awb[a] = dict(status="CLAIM", source="", machine=m, claim_until=now + p["p_claim_min"] * 60)
                        out.append({"awb": a, "state": "FREE"})
                return out
            if fn == "dadju_kirim_batch":
                acc = conf = 0
                for it in p["p_items"]:
                    a, s = it["awb"].upper(), it["source"]
                    r = self.awb.get(a)
                    if r and r["status"] == "DONE" and r["source"] == "bot" and s == "bot" and r["machine"] != m:
                        self.conflicts.append(a)
                        conf += 1
                    elif not r or r["status"] == "CLAIM":
                        self.awb[a] = dict(status="DONE", source=s, machine=m, claim_until=0)
                    acc += 1
                return {"accepted": acc, "conflicts": conf}
            if fn == "dadju_lepas":
                n = 0
                for a in p["p_awbs"]:
                    r = self.awb.get(a)
                    if r and r["status"] == "CLAIM" and r["machine"] == m:
                        del self.awb[a]
                        n += 1
                return n
            if fn == "dadju_status":
                return {"done_count": sum(1 for r in self.awb.values() if r["status"] == "DONE"), "claim_count": 0,
                        "conflict_count": len(self.conflicts), "machines": len(self.machines), "db_mb": 9.5, "limit_mb": 500,
                        "auto_enabled": self.auto[0], "auto_days": self.auto[1]}
            if fn == "dadju_hitung_hapus":
                if p["p_days"] < 3:
                    raise ValueError("UMUR_MINIMAL_3_HARI")
                return {"would_delete": 7}
            if fn == "dadju_hapus":
                if p["p_days"] < 3:
                    raise ValueError("UMUR_MINIMAL_3_HARI")
                return {"deleted": 7}
            if fn == "dadju_set_auto":
                self.auto = (p["p_enabled"], p["p_days"])
                return {}
            if fn == "dadju_bersih_jika_perlu":
                return {"deleted": -1}
        raise ValueError("fungsi tidak dikenal " + fn)


# server tiruan bicara HTTP biasa (bukan HTTPS) -> uji memakai http:// lewat pembungkus kecil pada check_url
_orig_check_url = R.check_url
R.check_url = lambda u: (u or "").strip().rstrip("/") if (u or "").startswith(("http://127.0.0.1", "https://")) else ""

S = Srv()
HTTP = "http://127.0.0.1:%d" % S.port


def mkdb():
    return core.DB(os.path.join(tempfile.mkdtemp(), "r.db"))


def mkreg(db, token=None, enabled=True, url=None):
    r = R.Registry(db)
    r.cfg = {"enabled": enabled, "url": url or HTTP, "key": KEY, "token": token or "", "name": "T", "machine_id": ""}
    return r


def outbox(db):
    return db.c.execute("SELECT awb, source FROM reg_outbox ORDER BY created").fetchall()


# ------------------------------------------------------------------ 1. dimatikan = tidak ada perubahan perilaku
dbA = mkdb()
R.ACTIVE = None
dbA.set("JY0000000001", 1, "x", core.BERHASIL, "ok")
check("Tanpa registry: tidak ada antrean, perilaku lama", outbox(dbA) == [] and dbA.get("JY0000000001")[0] == core.BERHASIL)
rA = R.Registry(dbA)
R.ACTIVE = rA
check("Belum dikonfigurasi: tidak aktif, check() kosong, tidak ada antrean",
      not rA.active() and rA.check(["JY0000000002"]) == {} and (dbA.set("JY0000000002", 2, "x", core.BERHASIL, "") or outbox(dbA) == []))

# ------------------------------------------------------------------ 2. pendaftaran komputer
dbA = mkdb()
rA = R.Registry(dbA)
R.ACTIVE = rA
check("Daftar: kode salah ditolak (kode)", rA.register(HTTP, KEY, "SALAH", "Kantor 1") == "kode")
check("Daftar: kolom kosong ditolak (config)", rA.register(HTTP, KEY, "", "Kantor 1") == "config")
check("Daftar: kunci salah (key)", rA.register(HTTP, "kunci_salah", "KODE1", "Kantor 1") == "key")
check("Daftar: kode benar berhasil", rA.register(HTTP, KEY, "KODE1", "Kantor 1") is None and rA.active())
check("Daftar: kode hanya sekali pakai", mkreg(mkdb()).register(HTTP, KEY, "KODE1", "Kantor 2") == "kode")
raw = open(os.path.join(R.DATA_DIR, R.CFG_NAME), encoding="utf-8").read()
cfgd = json.loads(raw)
check("Daftar: token tidak tertulis polos di registry.json, dan terbaca kembali",
      "tok1" not in raw and cfgd["how"] in ("dpapi", "plain") and R.load_cfg()["token"] == "tok1" and R.load_cfg()["enabled"])
rA.cfg["token"] = "tok1"

# ------------------------------------------------------------------ 3. antrean kirim (transaksi sama) dan idempotensi
A1, A2, A3 = "JY1000000001", "JY1000000002", "JY1000000003"
dbA.set(A1, 1, "x", core.BERHASIL, "ok")
dbA.set(A2, 2, "x", core.SUDAH_JMS, "sudah")
dbA.set(A3, 3, "x", core.TIDAK_BISA, "tidak")
check("Antrean: hanya BERHASIL dan SUDAH JMS yang masuk (bot / jms)", sorted(outbox(dbA)) == [(A1, "bot"), (A2, "jms")], str(outbox(dbA)))
dbA.set(A1, 1, "x", core.BERHASIL, "lagi")
check("Antrean: status ditulis dua kali tidak membuat antrean ganda", len(outbox(dbA)) == 2)
dbA.set("JY1000000004", 4, "x", core.SUDAH_JMS, "dari registry", sync=False)
check("Antrean: sync=False (tanda dari registry) tidak diantrekan", len(outbox(dbA)) == 2)
check("Kirim: sync_once mengirim semuanya, antrean kosong, server DONE",
      rA.sync_once() == 2 and outbox(dbA) == [] and S.awb[A1]["status"] == "DONE" and S.awb[A1]["source"] == "bot" and S.awb[A2]["source"] == "jms")
check("Kirim: cache DONE lokal terisi", rA._cache_done([A1, A2]) == {A1, A2})
dbA.c.execute("INSERT INTO reg_outbox(event_id,awb,source,created) VALUES('x1',?,?,'2026-01-01')", (A1, "bot"))
dbA.c.commit()
check("Kirim ulang resi sama dari komputer sama: aman (tanpa konflik)", rA.sync_once() == 1 and S.conflicts == [])

# ------------------------------------------------------------------ 4. dua komputer: klaim dan DONE
dbB = mkdb()
rB = mkreg(dbB)
check("Komputer B daftar", rB.register(HTTP, KEY, "KODE1", "B") == "kode")      # kode sudah habis
S.codes["KODE2"] = True
check("Komputer B daftar dengan kode baru", rB.register(HTTP, KEY, "KODE2", "Kantor 2") is None)
R.ACTIVE = rA
X = "JY2000000001"
check("A: resi bebas -> FREE dan diklaim", rA.check([X]) == {X: "FREE"})
check("B: resi yang diklaim A -> CLAIMED", rB.check([X]) == {X: "CLAIMED"})
check("B: cek tanpa klaim tidak mengubah apa pun", rB.check(["JY2000000009"], claim=False) == {"JY2000000009": "FREE"} and "JY2000000009" not in S.awb)
R.ACTIVE = rA
dbA.set(X, 1, "x", core.BERHASIL, "ok")
rA.sync_once()
check("B: setelah A berhasil -> DONE", rB.check([X]) == {X: "DONE"})
check("B: DONE di-cache selamanya (tanpa tanya server lagi)",
      (S.calls.clear() or rB.check([X])) == {X: "DONE"} and "dadju_cek_batch" not in S.calls)
R.ACTIVE = rB
rB.db.set(X, 1, "x", core.BERHASIL, "dobel")
check("A dan B kebetulan sama-sama BERHASIL -> konflik tercatat di server, status tetap DONE",
      rB.sync_once() == 1 and S.conflicts == [X] and S.awb[X]["status"] == "DONE" and outbox(rB.db) == [])
R.ACTIVE = rA

# ------------------------------------------------------------------ 5. register_batch memakai registry
class Env:
    def __init__(self, script):
        self.script, self.calls = script, []

    def log(self, m):
        pass

    def online(self):
        return True

    def wait_online(self, log):
        return True

    def settle_popups(self, s):
        return 0

    def process(self, job, factor, log):
        self.calls.append(job["awb"])
        return self.script[job["awb"]][0], self.script[job["awb"]][1], 1.0


def mk(db, awbs):
    out = []
    for n, a in enumerate(awbs, 1):
        out.append(dict(RUN._blank(a, n), photo="C:\\foto\\%s.jpg" % a, state=RUN.SIAP,
                        reason="Penerima Menolak Menerima Paket", decision="TOLAK"))
        RUN.save_row(db, out[-1])
    return out


def reg_run(items, db, env):
    return RUN.register_batch(items, db, env, threading.Event(), threading.Event(), exc_stop=(RuntimeError,), exc_popup=(KeyError,))


dbC = mkdb()
rC = mkreg(dbC)
S.codes["KODE3"] = True
rC.register(HTTP, KEY, "KODE3", "Kantor 3")
R.ACTIVE = rC
D, C, F = "JY3000000001", "JY3000000002", "JY3000000003"
S.awb[D] = dict(status="DONE", source="bot", machine="midX", claim_until=0)
S.awb[C] = dict(status="CLAIM", source="", machine="midX", claim_until=time.time() + 600)
items = mk(dbC, [D, C, F])
env = Env({F: (core.BERHASIL, "1: Permintaan Berhasil")})
res = reg_run(items, dbC, env)
check("Registrasi: resi DONE di komputer lain -> SUDAH JMS, bot tidak menyentuhnya", env.calls == [F] and dbC.get(D)[0] == core.SUDAH_JMS
      and "komputer lain" in dbC.get(D)[1] and items[0]["state"] == RUN.SUDAH_JMS, str(env.calls))
check("Registrasi: resi diklaim komputer lain -> MENUNGGU (dicek lagi sebentar), tidak diproses",
      items[1]["state"] == RUN.MENUNGGU and RUN.wait_has(dbC, C) and dbC.get(C)[0] == core.MENUNGGU_SCAN)
check("Registrasi: resi bebas diproses BERHASIL", dbC.get(F)[0] == core.BERHASIL and res["ok"] == 1 and res.get("sudah") == 1 and res.get("menunggu") == 1)
ob = dict(outbox(dbC))
check("Registrasi: hanya hasil bot sendiri yang diantrekan (bukan tanda dari registry)", ob == {F.upper(): "bot"}, str(ob))

# resi yang diklaim tapi tidak jadi dikerjakan (berhenti) dilepas
G1, G2 = "JY3000000011", "JY3000000012"
items = mk(dbC, [G1, G2])
env = Env({G1: (core.PERIKSA, "Hasil simpan tidak jelas"), G2: (core.BERHASIL, "")})
reg_run(items, dbC, env)
check("Registrasi: berhenti di tengah -> klaim resi yang tidak dikerjakan dilepas", G2 not in S.awb and env.calls == [G1], str(S.awb.get(G2)))

# ------------------------------------------------------------------ 6. check_batch (tanpa klaim)
class CEnv(Env):
    def search(self, awb, factor):
        self.calls.append(awb)
        return True, "", 0.5


K1, K2 = "JY4000000001", "JY4000000002"
S.awb[K1] = dict(status="DONE", source="jms", machine="midX", claim_until=0)
itemsK = [dict(RUN._blank(a, n), photo=None, state=RUN.FOTO_HILANG, reason="Penerima Menolak Menerima Paket") for n, a in enumerate([K1, K2], 1)]
for it in itemsK:
    RUN.save_row(dbC, it)
cenv = CEnv({})
rk = JMS.check_batch(itemsK, dbC, cenv, threading.Event(), threading.Event())
check("Cek kelayakan: resi DONE di registry dilewati tanpa membuka JMS; tidak ada klaim baru", cenv.calls == [K2] and itemsK[0]["state"] == RUN.SUDAH_JMS
      and K2 not in S.awb and rk["layak"] == 1, str(cenv.calls))

# ------------------------------------------------------------------ 7. server bermasalah: bot jalan terus
S.mode = "down"
dbD = mkdb()
rD = mkreg(dbD, token="tok1")
R.ACTIVE = rD
t0 = time.time()
M = "JY5000000001"
check("Server mati: check() kosong (bot lanjut seperti biasa)", rD.check([M]) == {})
items = mk(dbD, [M])
env = Env({M: (core.BERHASIL, "ok")})
reg_run(items, dbD, env)
check("Server mati: resi tetap diproses dan BERHASIL, hasil masuk antrean", env.calls == [M] and dbD.get(M)[0] == core.BERHASIL and outbox(dbD) == [(M, "bot")])
n = rD.sync_once()
row = dbD.c.execute("SELECT tries, next_try, last_error FROM reg_outbox").fetchone()
check("Server mati: kirim gagal, antrean TETAP ada, percobaan naik, jeda berikutnya di masa depan",
      n == 0 and len(outbox(dbD)) == 1 and row[0] == 1 and row[1] > time.time() + 10 and row[2], str(row))
rD.fails = 0
rD.check(["JY5000000002"])
rD.check(["JY5000000003"])
rD.check(["JY5000000004"])
check("Pemutus sirkuit: setelah 3 kegagalan server dijeda (tidak ditanya lagi)", rD.breaker_open())
S.calls.clear()
rD.check(["JY5000000005"])
check("Pemutus sirkuit terbuka: tidak ada panggilan jaringan", S.calls == [])
S.mode = ""
rD.reload()
dbD.c.execute("UPDATE reg_outbox SET next_try=0")
dbD.c.commit()
check("Server pulih: antrean terkirim", rD.sync_once() == 1 and outbox(dbD) == [] and S.awb[M]["status"] == "DONE")

# koneksi ditolak (tidak ada server) dan batas waktu
rE = mkreg(mkdb(), token="tok1", url="http://127.0.0.1:1")
t0 = time.time()
check("Koneksi ditolak: cepat dan tidak melempar galat", rE.check(["JY6000000001"]) == {} and time.time() - t0 < 4 and "net" in rE.last_error, rE.last_error)
S.mode = "slow"
rF = mkreg(mkdb(), token="tok1")
t0 = time.time()
r_slow = rF.check(["JY6000000002"])
el = time.time() - t0
check("Server lambat: JMS menunggu paling lama ~batas waktu (3 dtk), bukan 6 dtk", r_slow == {} and el < 4.5, "%.1f dtk" % el)
S.mode = ""

# token ditolak (komputer dicabut)
rG = mkreg(mkdb(), token="tokSALAH")
check("Token ditolak server: tidak dianggap 'server mati', galat jelas, bot lanjut", rG.check(["JY6000000003"]) == {} and rG.last_error.startswith("auth") and not rG.breaker_open())

# ------------------------------------------------------------------ 8. status, hapus, hapus otomatis
st = rA.server_status()
check("Status server terbaca", st["done_count"] >= 2 and st["limit_mb"] == 500 and rA.local_status()["pending"] == 0)
check("Hapus: hitung dulu, lalu hapus", rA.count_old(30) == 7 and rA.delete_old(30) == 7)
try:
    rA.delete_old(2)
    ok2 = False
except R.RegError as e:
    ok2 = e.kind == "umur"
check("Hapus: kurang dari 3 hari ditolak", ok2)
rA.set_auto(False, 7)
check("Hapus otomatis diubah", S.auto == (False, 7))

# riwayat lokal
R.ACTIVE = None
dbH = mkdb()
dbH.set("JY7000000001", 1, "x", core.BERHASIL, "")
dbH.set("JY7000000002", 2, "x", core.SUDAH_JMS, "")
dbH.set("JY7000000003", 3, "x", core.TIDAK_BISA, "")
dbH.c.execute("UPDATE awb SET updated='2020-01-01 00:00:00' WHERE awb='JY7000000002'")
dbH.c.commit()
rH = mkreg(dbH, token="tok1")
check("Riwayat lokal: hanya yang selesai dan masih baru yang diantrekan", rH.backfill(30) == 1 and outbox(dbH) == [("JY7000000001", "bot")])
R.ACTIVE = None

# ------------------------------------------------------------------ 9. daftar otomatis (kode bersama yang ditanam saat build)
import embedded_cfg
cfg_path = os.path.join(R.DATA_DIR, R.CFG_NAME)


def rm_cfg():
    if os.path.exists(cfg_path):
        os.remove(cfg_path)


rm_cfg()
check("Tanpa konfigurasi tertanam: tidak ada pendaftaran otomatis", R.embedded() is None and not R.Registry(mkdb()).auto_pending())
S.codes["BERSAMA"] = True
embedded_cfg.URL, embedded_cfg.KEY, embedded_cfg.CODE = HTTP, KEY, "BERSAMA"
check("Konfigurasi tertanam terbaca", R.embedded() == (HTTP, KEY, "BERSAMA"))
dbZ = mkdb()
rZ = R.Registry(dbZ)
check("Belum terdaftar + ada konfigurasi tertanam: menunggu daftar otomatis", rZ.auto_pending() and rZ.local_status()["auto"])
S.mode = "down"
check("Daftar otomatis gagal karena server mati: tidak berhenti, dijadwalkan ulang",
      rZ.auto_register() == "server" and not rZ.auto_stop and not rZ.configured())
rZ._auto_step()
check("Setelah gagal, percobaan berikutnya ditunda (tidak memukul server terus-menerus)", rZ.auto_next > time.time() + 10)
S.mode = ""
rZ.auto_next = 0
rZ._auto_step()
check("Server pulih: komputer mendaftar sendiri, aktif, tanpa mengisi apa pun", rZ.configured() and rZ.active() and rZ.cfg["name"] == R.computer_name()
      and R.load_cfg()["token"] == rZ.cfg["token"], str(rZ.last_error))
check("Setelah terdaftar tidak mendaftar lagi", not rZ.auto_pending() and rZ.auto_register() is None)
dbZ.set("JY8000000001", 1, "x", core.BERHASIL, "")
R.ACTIVE = rZ
dbZ.set("JY8000000002", 1, "x", core.BERHASIL, "")
check("Komputer yang terdaftar otomatis ikut mengirim hasil", rZ.sync_once() >= 1 and S.awb["JY8000000002"]["status"] == "DONE")
# kode ditolak (ditutup): berhenti mencoba
rm_cfg()
embedded_cfg.CODE = "TUTUP"
rY = R.Registry(mkdb())
check("Kode bersama ditutup: berhenti mencoba dan galat jelas", rY.auto_register() == "kode" and rY.auto_stop and not rY.auto_pending()
      and "kode" in rY.last_error)
# komputer yang sengaja dimatikan pengguna tidak dihidupkan lagi oleh daftar otomatis
embedded_cfg.CODE = "BERSAMA"
S.codes["BERSAMA"] = True
rm_cfg()
rX = R.Registry(mkdb())
rX.auto_register()
rX.set_enabled(False)
rX2 = R.Registry(mkdb())
check("Dimatikan pengguna: tetap mati setelah aplikasi dibuka ulang", rX2.configured() and not rX2.active() and not rX2.auto_pending())
embedded_cfg.URL = embedded_cfg.KEY = embedded_cfg.CODE = ""
R.ACTIVE = None

print("\nGAGAL:" if FAILS else "\nSEMUA OK", FAILS if FAILS else "")
sys.exit(1 if FAILS else 0)
