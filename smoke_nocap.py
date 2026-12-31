"""Uji v0.24 Tahap 2: foto tanpa resi ditandai (tidak ditebak), banyak resi dalam satu caption, status tunggu hidup, jejak baca.
Data sintetis dan halaman TIRUAN saja."""
import datetime as dt
import os
import sys
import tempfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import m4_wa as W

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


class FakePage:
    """Halaman tiruan: tidak ada pesan, semua evaluate kosong; mencatat bahwa tidak pernah ada klik/ketik."""
    def __init__(self):
        self.calls = []
        self.mouse = self
        self.keyboard = self

    def evaluate(self, js, *a):
        self.calls.append("evaluate")
        return []

    def wheel(self, *a, **k):
        self.calls.append("wheel")

    def move(self, *a, **k):
        self.calls.append("move")

    def click(self, *a, **k):
        self.calls.append("KLIK")

    def type(self, *a, **k):
        self.calls.append("KETIK")

    def press(self, *a, **k):
        self.calls.append("KETIK")

    def bring_to_front(self):
        self.calls.append("front")

    def __getattr__(self, n):
        def f(*a, **k):
            self.calls.append(n)
            return None
        return f


D = dt.datetime(2026, 12, 28, 10, 0)
rng = W.Range(D - dt.timedelta(hours=1), D + dt.timedelta(hours=3), True)

# ---- entries_from: foto tanpa resi, foto 2 resi, teks tanpa foto, resi ganda, luar rentang
sc = W.Scanner(FakePage(), rng)
rows = []
stamp = lambda m: "[%s, 28/12/2026] Pengirim:" % (D + dt.timedelta(minutes=m)).strftime("%H.%M")
rows.append(("m1", stamp(0), "JY1000000001", True))                 # foto + 1 resi
rows.append(("m2", stamp(5), "", True))                              # foto tanpa caption
rows.append(("m3", stamp(10), "JY1000000002 JY1000000003", True))    # foto + 2 resi
rows.append(("m4", stamp(15), "JY1000000004", False))                # teks saja, bukan foto
rows.append(("m5", stamp(20), "JY1000000001", True))                 # resi ganda
rows.append(("m6", stamp(25), "halo apa kabar", True))               # foto, caption tanpa resi
rows.append(("m7", (D - dt.timedelta(hours=5)).strftime("[%H.%M, 28/12/2026] X:"), "", True))   # di luar rentang
sc.seen.add_rows(rows)
out, st = W.entries_from(sc.seen, rng)
rs = sorted(e["resi"] for e in out)
check("Resi dari foto: 3 resi unik (ganda sekali, teks saja tidak ikut)", rs == ["JY1000000001", "JY1000000002", "JY1000000003"], rs)
check("Foto tanpa resi di dalam rentang = 2 (m2, m6), luar rentang tidak ikut", st["no_resi"] == 2 and len(st["checks"]) == 2, st["no_resi"])
check("Foto tanpa resi tidak diberi resi tebakan", all(c["resi"] == "" and c.get("check") for c in st["checks"]))

# ---- Scanner.take_check: satu kali per pesan, hanya setelah selesai / cukup terbaca
sc.finished = True
c1 = sc.take_check()
c2 = sc.take_check()
check("take_check: 2 foto tanpa resi, kedua kali kosong (tidak dobel)", len(c1) == 2 and c2 == [], (len(c1), len(c2)))

# ---- save_rows tidak menyimpan baris tanpa resi
db = core.DB()
W.save_rows(db, [{"resi": "", "when": D, "id": "m2", "state": W.S_CHECK}, {"resi": "JY1000000001", "when": D, "id": "m1", "state": W.S_NEW}])
loaded = W.load_rows(db)
check("save_rows: baris tanpa resi dilewati, resi biasa tersimpan", [r["resi"] for r in loaded] == ["JY1000000001"], loaded)

# ---- status tunggu hidup: dilaporkan hampir tiap detik, tanpa klik/ketik
pg = FakePage()
s2 = W.Scanner(pg, rng, recover_waits=(3, 2))
reports = []
s2.on_wait = lambda stage, total, remaining, old: reports.append((stage, total, remaining, old))
r1 = s2._recover_stage()
check("Tahap 1 selesai tanpa pesan baru -> False", r1 is False, r1)
check("Status tunggu dilaporkan >=2 kali dengan sisa detik menurun", len(reports) >= 2 and reports[0][2] >= reports[-1][2], reports)
check("Status berisi nomor tahap dan jumlah tahap", reports and reports[0][0] == 1 and reports[0][1] == 2, reports[:1])
r2 = s2._recover_stage()
r3 = s2._recover_stage()
check("Tahap habis -> None", r2 is False and r3 is None, (r2, r3))
check("Hanya menggulir/membaca: tidak pernah klik atau ketik", "KLIK" not in pg.calls and "KETIK" not in pg.calls, set(pg.calls))

# ---- jejak baca
tp = os.path.join(core.DATA_DIR, "wa_read_trace.txt")
check("Jejak baca ditulis (wa_read_trace.txt)", os.path.exists(tp) and os.path.getsize(tp) > 0)
txt = open(tp, encoding="utf-8").read() if os.path.exists(tp) else ""
check("Jejak tidak memuat isi chat/resi", "JY1000000001" not in txt and "halo apa kabar" not in txt)
check("Total waktu tunggu bawaan 300 detik", sum(W.Scanner.RECOVER_WAITS) == 300)

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
