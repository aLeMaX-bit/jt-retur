"""Uji v0.22: penanda tanggal + jam yang tampak, bukti 'selesai', celah antar gulir, penyimpanan titik bacaan.
Halaman TIRUAN dan data sintetis saja (tanpa data pelanggan)."""
import datetime as dt
import os
import sys
import tempfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import i18n
import m4_wa as W

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


TODAY = dt.date(2026, 12, 28)           # Senin
check("Penanda 'Hari Ini'", W.parse_header("Hari Ini", TODAY) == TODAY)
check("Penanda 'Kemarin'", W.parse_header("Kemarin", TODAY) == dt.date(2026, 12, 27))
check("Penanda nama hari (Jumat = 25 Des)", W.parse_header("Jumat", TODAY) == dt.date(2026, 12, 25))
check("Penanda nama hari yang sama dengan hari ini = 7 hari lalu", W.parse_header("Senin", TODAY) == dt.date(2026, 12, 21))
check("Penanda tanggal penuh dmy", W.parse_header("23/12/2026", TODAY, "dmy") == dt.date(2026, 12, 23))
check("Penanda tanggal penuh mdy", W.parse_header("12/23/2026", TODAY, "mdy") == dt.date(2026, 12, 23))
check("Penanda tidak dikenal -> None", W.parse_header("Pesan terenkripsi", TODAY) is None)
check("Jam tampak 16.35", W.parse_visible_clock("16.35") == (16, 35))
check("Jam tampak 4:35 PM", W.parse_visible_clock("4:35 PM") == (16, 35))
check("Jam tampak bukan jam -> None", W.parse_visible_clock("JY123") is None and W.parse_visible_clock("25.10") is None)

# ---- pesan TANPA jam lengkap, hanya penanda tanggal + jam tampak
START = dt.datetime(2026, 12, 27, 20, 0)
MSGS = []                                # 36 pesan, tiap 30 menit mulai 27 Des 20:00 -> 28 Des 13:30
for i in range(36):
    d = START + dt.timedelta(minutes=30 * i)
    head = "Hari Ini" if d.date() == TODAY else "Kemarin"
    MSGS.append(["m%03d" % i, "", "POD JY%010d" % (2500000000 + i), True, "%02d.%02d" % (d.hour, d.minute), head])


class Page:
    def __init__(self, lo, step=10, mode="ok"):
        self.lo, self.step, self.mode, self.ups = lo, step, mode, 0

    def evaluate(self, js, arg=None):
        if js is W.JS_HARVEST:
            if self.mode == "gap" and self.ups > 0:                  # layar baru tidak menyambung dengan yang lama
                return [list(m) for m in MSGS[max(0, self.lo - 5):self.lo]] if self.ups % 2 else [list(m) for m in MSGS[self.lo:]]
            return [list(m) for m in MSGS[self.lo:]]
        if js is W.JS_SCROLL:
            if arg == "up":
                self.ups += 1
                if self.lo > 0:
                    self.lo = max(0, self.lo - self.step)
                return {"top": 0, "h": 1000, "c": 500}
            return {"top": 900, "h": 1000, "c": 500}
        return "id"


def run(page, rng, **kw):
    sc = W.Scanner(page, rng, settle=0.05, min_reads=1, recover_waits=(0.02, 0.02), today=TODAY, **kw)
    sc.start()
    n = 0
    while not sc.finished and n < 300:
        sc.step()
        n += 1
    return sc


rng = W.Range(dt.datetime(2026, 12, 28, 0, 0), dt.datetime(2026, 12, 28, 23, 59, 59), True)
sc = run(Page(30), rng)
p = sc.progress()
check("Tanpa jam lengkap: waktu dibaca dari penanda tanggal + jam tampak, bukan NO_STAMP", sc.reason != W.NO_STAMP and p["proven"] > 0 and p["visible_only"] == p["proven"], str(p))
check("Selesai terbukti: pesan tertua melewati awal rentang (bukti 'batas')", sc.complete and p["proof"] == "batas" and p["oldest"] <= rng.start, str(p))
entries = sc.take_new()
want = [e for e in MSGS if rng.has(START + dt.timedelta(minutes=30 * int(e[0][1:])))]
check("Resi hanya dari pesan di dalam rentang (hari ini 00.00-23.59)", len(entries) == len(want) and all(rng.has(e["when"]) for e in entries), "%d/%d" % (len(entries), len(want)))
check("Kalimat bukti: terbukti lengkap", "Terbukti lengkap" in W.verdict(p, rng, i18n.t), W.verdict(p, rng, i18n.t))

# ---- WhatsApp macet di tengah: JANGAN bilang selesai
class Stuck(Page):
    def evaluate(self, js, arg=None):
        if js is W.JS_SCROLL and arg == "up":
            self.ups += 1
            return {"top": 0, "h": 1000, "c": 500}               # tidak memuat apa pun lagi
        return Page.evaluate(self, js, arg)


sc = run(Stuck(30), rng)
p = sc.progress()
txt = W.verdict(p, rng, i18n.t)
check("Macet di tengah: TIDAK lengkap, alasan TOP, bukti 'atas'", (not sc.complete) and sc.reason == W.TOP and p["proof"] == "atas", str(p))
check("Macet di tengah: kalimat menyebut jam berhenti dan 'BELUM terbukti'", "BELUM terbukti" in txt and p["oldest"].strftime("%d-%m %H:%M") in txt, txt)

# ---- celah antar gulir
sc = run(Page(30, mode="gap"), rng)
check("Celah antar gulir terdeteksi", sc.gaps >= 1, "gaps=%d unlinked=%d complete=%s" % (sc.gaps, sc.unlinked, sc.complete))
check("Celah yang tidak tersambung -> TIDAK dinyatakan lengkap", (sc.unlinked == 0) or (not sc.complete), "unlinked=%d complete=%s" % (sc.unlinked, sc.complete))

# ---- penanda tampak bertentangan dengan jam lengkap -> tidak dipercaya
def stamp(d):
    return "[%02d.%02d, %02d/%02d/%d] Kurir: " % (d.hour, d.minute, d.day, d.month, d.year)


bad = []
for i in range(30):
    d = START + dt.timedelta(minutes=30 * i)
    bad.append(["b%03d" % i, stamp(d) if i % 2 == 0 else "", "POD JY%010d" % (2600000000 + i), True, "%02d.%02d" % (d.hour, d.minute), "Kemarin"])   # penanda SALAH untuk pesan hari ini
rd = W.StampReader("dmy")
seen = W._Seen(rd, TODAY)
seen.add_rows(bad)
check("Penanda tampak yang sering bertentangan tidak dipercaya", not seen.vis_trusted(), "ok=%d bad=%d" % (seen.cmp_ok, seen.cmp_bad))
check("Tanpa kepercayaan: pesan tanpa jam lengkap tidak dianggap terbukti", seen.stamped() == 15, str(seen.stamped()))

# ---- urutan janggal
seen2 = W._Seen(W.StampReader("dmy"), TODAY)
seen2.add_rows([["x1", stamp(dt.datetime(2026, 12, 28, 10, 0)), "a", True], ["x2", stamp(dt.datetime(2026, 12, 28, 9, 0)), "b", True]])
check("Urutan jam janggal terhitung", len(seen2.bad_order) == 1)

# ---- penyimpanan titik bacaan (tanpa isi chat)
db = core.DB(os.path.join(tempfile.mkdtemp(), "w.db"))
check("Belum ada bacaan -> None", W.last_scan(db) is None)
W.save_scan(db, rng, p, "semi", 7)
ls = W.last_scan(db)
check("Titik bacaan tersimpan dan terbaca ulang", ls and ls["oldest"] == p["oldest"].replace(second=0, microsecond=0) and ls["resi"] == 7 and ls["complete"] is False and ls["proof"] == "atas", str(ls))
rows = [{"resi": "JY2500000001", "when": dt.datetime(2026, 12, 28, 9, 5), "state": W.S_NEW},
        {"resi": "JY2500000002", "when": dt.datetime(2026, 12, 28, 10, 5), "state": W.S_DONE}]
W.save_rows(db, rows)
back = W.load_rows(db)
check("Hasil Semi Otomatis tersimpan permanen dan dimuat ulang (urut terbaru dulu)", [r["resi"] for r in back] == ["JY2500000002", "JY2500000001"] and back[0]["state"] == W.S_DONE)
db2 = core.DB(db.c.execute("PRAGMA database_list").fetchone()[2])
check("Data tetap ada setelah database dibuka lagi", len(W.load_rows(db2)) == 2 and W.last_scan(db2) is not None)
cols = [r[1] for r in db.c.execute("PRAGMA table_info(m4_wa_baca)")] + [r[1] for r in db.c.execute("PRAGMA table_info(m4_wa_hasil)")]
check("Tabel tidak punya kolom isi chat / nomor HP / nama", not any(k in c for c in cols for k in ("teks", "isi", "nama", "telepon", "hp", "text", "phone")), str(cols))

for k in ("m4w_v_ok", "m4w_v_all", "m4w_v_top", "m4w_v_stop", "m4w_v_gap", "m4w_v_order", "m4w_last_scan"):
    check("i18n %s ada di id/en/zh" % k, all(k in i18n.STR[l] for l in ("id", "en", "zh")))

# ---- DOM sungguhan: JS_HARVEST membaca penanda tanggal + jam tampak (butuh Chrome; dilewati bila tidak ada)
HTML = """<html><body><div id="main"><div id="list">
<div><span>Kemarin</span></div>
<div data-id="d1"><div><img width="200" height="200"><span>POD JY2700000001</span><span>23.10</span></div></div>
<div><span>Hari Ini</span></div>
<div data-id="d2"><div><img width="200" height="200"><span>POD JY2700000002</span><span>00.05</span></div></div>
<div data-id="d3"><div><span data-pre-plain-text="[08.15, 28/12/2026] Kurir: ">teks JY2700000003</span><span>08.15</span></div></div>
</div></div></body></html>"""
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch(channel="chrome", headless=True)
        except Exception:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, args=["--no-sandbox"])
        pg = br.new_page()
        pg.set_content(HTML)
        rows = pg.evaluate(W.JS_HARVEST)
        br.close()
    got = {r[0]: (r[4], r[5], bool(r[3])) for r in rows}
    check("DOM: jam tampak dan penanda tanggal terbaca per pesan",
          got.get("d1") == ("23.10", "Kemarin", True) and got.get("d2") == ("00.05", "Hari Ini", True) and got.get("d3")[:2] == ("08.15", "Hari Ini"), str(got))
    seen3 = W._Seen(W.StampReader("dmy"), TODAY)
    seen3.add_rows(rows)
    d1, d2 = seen3.when(seen3.m["d1"]), seen3.when(seen3.m["d2"])
    check("DOM: waktu lengkap dari penanda + jam tampak (Kemarin 23.10 dan Hari Ini 00.05)",
          d1 == dt.datetime(2026, 12, 27, 23, 10) and d2 == dt.datetime(2026, 12, 28, 0, 5), "%s %s" % (d1, d2))
    check("DOM: pesan dengan jam lengkap dan penanda cocok dihitung cocok", seen3.cmp_ok == 1 and seen3.cmp_bad == 0)
except Exception as e:                                         # noqa
    print("LEWATI uji DOM (Chrome tidak tersedia):", type(e).__name__, str(e)[:80])

print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
