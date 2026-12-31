"""Uji pembacaan bertahap WhatsApp (m4_wa.Scanner) dengan halaman TIRUAN tanpa Chrome: pemulihan saat WhatsApp berhenti
memuat pesan lama. Data sintetis saja."""
import datetime as dt
import os
import sys
import tempfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m4_wa as W

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


START = dt.datetime(2026, 12, 24, 0, 0)
MSGS = []
for i in range(48):                                   # 48 pesan, tiap 30 menit mulai 00:00
    d = START + dt.timedelta(minutes=30 * i)
    MSGS.append(("m%03d" % i, "[%02d.%02d, %02d/%02d/%d] Kurir: " % (d.hour, d.minute, d.day, d.month, d.year),
                 "POD JY%010d" % (2300000000 + i), True))


class FakePage:
    """Layar menampilkan pesan dari indeks `lo` sampai akhir. Gulir 'up' memuat 10 pesan lebih lama KECUALI sedang macet;
    macet berakhir setelah `unlock_after` kali digeser ke bawah (pancingan). unlock_after=None: macet selamanya."""

    def __init__(self, lo, unlock_after):
        self.lo, self.unlock_after, self.downs, self.ups = lo, unlock_after, 0, 0
        self.clicks = 0

    def stalled(self):
        return self.unlock_after is None or self.downs < self.unlock_after

    def evaluate(self, js, arg=None):
        if js is W.JS_HARVEST:
            return [list(m) for m in MSGS[self.lo:]]
        if js is W.JS_SCROLL:
            if arg == "down":
                self.downs += 1
                return {"top": 50, "h": 1000, "c": 500}
            if arg == "up":
                self.ups += 1
                if not self.stalled() and self.lo > 0:
                    self.lo = max(0, self.lo - 10)
                return {"top": 0, "h": 1000, "c": 500}
            return {"top": 900, "h": 1000, "c": 500}
        return "id"                                    # bahasa browser


def run(page, rng, **kw):
    sc = W.Scanner(page, rng, settle=0.05, min_reads=1, **kw)
    sc.start()
    out, n = [], 0
    while not sc.finished and n < 500:
        sc.step()
        n += 1
        out += [e["resi"] for e in sc.take_new()]
    out += [e["resi"] for e in sc.take_new()]
    return sc, out


rng, _ = W.build_range("day", d1="24/12/2026")

# 1. lancar: tidak pernah macet -> lengkap sampai jam awal rentang
sc, out = run(FakePage(38, 0), rng, recover_waits=(0.05, 0.05))
check("Lancar: lengkap dan semua 48 resi diambil", sc.complete and len(out) == 48 and sc.reason != W.TOP, str((sc.reason, len(out))))

# 2. macet sebentar: pemulihan memancing WhatsApp memuat lagi -> tetap lengkap, tidak berhenti di tengah
pg = FakePage(38, 2)
sc, out = run(pg, rng, recover_waits=(0.05, 0.05, 0.05, 0.05))
check("Macet lalu pulih: pembacaan lanjut sampai awal rentang (bukan berhenti di tengah)", sc.complete and len(out) == 48, str((sc.reason, len(out), pg.downs)))
check("Macet lalu pulih: pemulihan memakai geser kecil (bukan klik)", pg.downs >= 2 and pg.clicks == 0)

# 3. macet selamanya: berhenti dengan jujur (TIDAK lengkap), bukan berpura-pura selesai
pg = FakePage(38, None)
sc, out = run(pg, rng, recover_waits=(0.05, 0.05, 0.05))
check("Macet terus: berhenti dengan alasan TOP tetapi TIDAK lengkap", sc.finished and sc.reason == W.TOP and not sc.complete, str((sc.reason, sc.complete)))
check("Macet terus: resi yang sudah terbaca tetap diberikan (jam ada di rentang)", len(out) == 10 and sc.seen.oldest() > rng.start, str((len(out), sc.seen.oldest())))
check("Macet terus: semua tahap pemulihan dijalani (8 tahap bawaan, total 5 menit)", len(W.Scanner.RECOVER_WAITS) == 8 and sum(W.Scanner.RECOVER_WAITS) == 300)

# 4. tombol Hentikan memotong pemulihan
import threading
ev = threading.Event()
pg = FakePage(38, None)
sc = W.Scanner(pg, rng, stop=ev, settle=0.05, min_reads=1, recover_waits=(30, 30))
sc.start()
ev.set()
sc.step()
check("Hentikan: berhenti seketika walau tahap pemulihan 30 detik", sc.finished and sc.reason == W.STOP)

# 5. status pemulihan untuk teks layar
pg = FakePage(38, None)
sc = W.Scanner(pg, rng, settle=0.01, min_reads=1, recover_waits=(0.02, 0.02, 0.02, 0.02))
sc.start()
seen_rec = None
for _ in range(40):
    sc.step()
    if sc.recovering():
        seen_rec = sc.recovering()
        break
check("Status pemulihan tersedia (tahap, jumlah)", seen_rec is not None and seen_rec[1] == 4, str(seen_rec))

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
