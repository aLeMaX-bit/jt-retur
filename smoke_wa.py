"""Uji baca grup WhatsApp (m4_wa) pada halaman WhatsApp TIRUAN di Chrome sungguhan (Windows CI atau Linux)."""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import time

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


import m4_wa as W

D = dt.datetime

# ------------------------------------------------------------------ logika murni
rd = W.StampReader("dmy")
check("jam id-ID", rd.parse("[14.30, 23/12/2026] Kurir: ") == D(2026, 12, 23, 14, 30))
check("jam 24 jam titik dua", rd.parse("[08:05, 03/11/2026] x: ") == D(2026, 11, 3, 8, 5))
rd2 = W.StampReader("mdy")
check("jam en-US PM", rd2.parse("[2:30 PM, 12/22/2026] x: ") == D(2026, 12, 22, 14, 30))
check("jam en-US 12 AM", rd2.parse("[12:05 AM, 12/22/2026] x: ") == D(2026, 12, 22, 0, 5))
check("jam en-US 12 PM", rd2.parse("[12:05 PM, 12/22/2026] x: ") == D(2026, 12, 22, 12, 5))
check("jam spasi sempit sebelum PM", rd2.parse("[2:30\u202fPM, 12/22/2026] x: ") == D(2026, 12, 22, 14, 30))
check("jam tahun lebih dulu", rd.parse("[14.30, 2026-12-23] x: ") == D(2026, 12, 23, 14, 30))
check("jam tahun dua digit", rd.parse("[14.30, 23/12/26] x: ") == D(2026, 12, 23, 14, 30))
check("jam rusak ditolak", rd.parse("bukan jam") is None and rd.parse("") is None and rd.parse(None) is None)
check("tanggal mustahil ditolak", rd.parse("[14.30, 31/02/2026] x: ") is None)
check("jam 25 ditolak", rd.parse("[25.30, 23/12/2026] x: ") is None)
r3 = W.StampReader("dmy")
a = "[10.00, 03/11/2026] x: "
check("ambigu mengikuti petunjuk dmy", r3.parse(a) == D(2026, 11, 3, 10, 0))
r3.vote("[10.00, 11/13/2026] x: ")
r3.vote("[10.00, 11/14/2026] x: ")
check("bukti bulan/hari mengalahkan petunjuk", r3.order() == "mdy" and r3.parse(a) == D(2026, 3, 11, 10, 0))
check("bahasa en-US = mdy", W.StampReader.hint_from_language("en-US") == "mdy")
check("bahasa id-ID = dmy", W.StampReader.hint_from_language("id-ID") == "dmy" and W.StampReader.hint_from_language("") == "dmy")
check("bahasa en-GB = dmy", W.StampReader.hint_from_language("en-GB") == "dmy")
check("tanggal d/m/y", W.parse_date("23/12/2026") == dt.date(2026, 12, 23) and W.parse_date("2026-12-23") == dt.date(2026, 12, 23)
      and W.parse_date("3.1.26") == dt.date(2026, 1, 3))
check("tanggal salah", W.parse_date("31/02/2026") is None and W.parse_date("abc") is None and W.parse_date("") is None)
check("jam masukan", W.parse_clock("8") == (8, 0) and W.parse_clock("08:30") == (8, 30) and W.parse_clock("8.45") == (8, 45)
      and W.parse_clock("24:00") is None and W.parse_clock("8:75") is None and W.parse_clock("") is None)
today = dt.date(2026, 12, 23)
rg, err = W.build_range("today", t1="08:00", t2="17:30", today=today)
check("rentang hari ini", rg and rg.start == D(2026, 12, 23, 8, 0) and rg.end == D(2026, 12, 23, 17, 30, 59) and err == "")
rg, err = W.build_range("yesterday", today=today)
check("rentang kemarin satu hari penuh", rg.start == D(2026, 12, 22, 0, 0) and rg.end == D(2026, 12, 22, 23, 59, 59))
rg, err = W.build_range("day", d1="20/12/2026", today=today)
check("rentang satu hari", rg.start.date() == dt.date(2026, 12, 20) and rg.end.date() == dt.date(2026, 12, 20))
rg, err = W.build_range("span", d1="22/12/2026", d2="20/12/2026", t1="09:00", t2="10:00", newest_first=False, today=today)
check("rentang terbalik dirapikan", rg.start < rg.end and rg.start.date() == dt.date(2026, 12, 20) and rg.end.date() == dt.date(2026, 12, 22) and not rg.newest_first)
check("rentang tanggal salah", W.build_range("day", d1="xx", today=today) == (None, "date"))
check("rentang jam salah", W.build_range("today", t1="99", today=today) == (None, "time"))
check("batas rentang ikut", rg.has(rg.start) and rg.has(rg.end) and not rg.has(rg.end + dt.timedelta(seconds=1)))

# ------------------------------------------------------------------ halaman WhatsApp tiruan
PAGE = """<html><body style="margin:0"><div id="app"><div id="side"></div>
<div id="main" style="height:520px;display:flex;flex-direction:column">
 <header><span title="POD WHO04 2026">POD WHO04 2026</span></header>
 <div id="scroller" style="flex:1;overflow-y:auto"><div id="list"></div></div>
 <footer><div id="composer" contenteditable="true" aria-placeholder="Ketik pesan"></div></footer>
</div></div>
<script>
const H = __DATA__;
const BATCH = __BATCH__, FIRST_N = __FIRSTN__;
const IMG = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
window.__clicks = 0; window.__keys = 0;
document.addEventListener('click', () => window.__clicks++, true);
document.addEventListener('keydown', () => window.__keys++, true);
let first = Math.max(0, H.length - FIRST_N);
const list = document.getElementById('list'), sc = document.getElementById('scroller');
function mk(m) {
  const d = document.createElement('div'); d.setAttribute('data-id', m.id); d.style.padding = '8px'; d.style.minHeight = '90px';
  let h = '';
  if (m.photo) h += '<img src="' + IMG + '" width="200" height="200" style="display:block">';
  if (m.stamp) h += '<div class="copyable-text" data-pre-plain-text="' + m.stamp + '"><span class="selectable-text">' + m.caption + '</span></div>';
  else h += '<span>' + m.caption + '</span>';
  d.innerHTML = h; return d;
}
for (let i = first; i < H.length; i++) list.appendChild(mk(H[i]));
sc.scrollTop = sc.scrollHeight;
let loading = false;
sc.addEventListener('scroll', () => {
  if (sc.scrollTop <= 10 && first > 0 && !loading) {
    loading = true;
    setTimeout(() => {
      const h0 = sc.scrollHeight, from = Math.max(0, first - BATCH);
      const frag = document.createDocumentFragment();
      for (let i = from; i < first; i++) frag.appendChild(mk(H[i]));
      list.insertBefore(frag, list.firstChild); first = from;
      sc.scrollTop = sc.scrollTop + (sc.scrollHeight - h0);
      loading = false;
    }, 250);
  }
});
window.addNew = (m) => { H.push(m); list.appendChild(mk(m)); sc.scrollTop = sc.scrollHeight; };
</script></body></html>"""


def stamp(d, fmt):
    if fmt == "id":
        return "[%02d.%02d, %02d/%02d/%d] Kurir: " % (d.hour, d.minute, d.day, d.month, d.year)
    h12 = d.hour % 12 or 12
    return "[%d:%02d %s, %d/%d/%d] Kurir: " % (h12, d.minute, "PM" if d.hour >= 12 else "AM", d.month, d.day, d.year)


def make_history(start, n, step_min, fmt="id", every_text=7, no_stamp_every=0):
    """n pesan, tiap pesan `step_min` menit sesudah yang sebelumnya. Mengembalikan (daftar pesan, resi per pesan)."""
    out = []
    for i in range(n):
        d = start + dt.timedelta(minutes=step_min * i)
        resi = "JY%010d" % (2200000000 + i)
        photo = (i % every_text != 3)
        out.append(dict(id="false_120363@g.us_%04d_x@lid" % i, when=d, resi=resi, photo=photo,
                        stamp=("" if (no_stamp_every and i % no_stamp_every == 1) else stamp(d, fmt)),
                        caption=("POD %s" % resi) if photo else ("Mohon cek %s" % resi)))
    return out


def page_html(hist, batch=15, first_n=12):
    data = [dict(id=m["id"], stamp=m["stamp"], caption=m["caption"], photo=m["photo"]) for m in hist]
    return PAGE.replace("__DATA__", json.dumps(data)).replace("__BATCH__", str(batch)).replace("__FIRSTN__", str(first_n))


from playwright.sync_api import sync_playwright


def launch(p):
    try:
        return p.chromium.launch(channel="chrome", headless=True)
    except Exception:
        return p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, args=["--no-sandbox"])


def expect(hist, rng):
    """Resi yang seharusnya terbaca: pesan FOTO di dalam rentang, satu kali, menurut arah baca."""
    sel = [m for m in hist if m["photo"] and rng.has(m["when"])]
    sel.sort(key=lambda m: m["when"], reverse=rng.newest_first)
    return [m["resi"] for m in sel]


with sync_playwright() as p:
    br = launch(p)

    def open_page(hist, locale="id-ID", **kw):
        ctx = br.new_context(locale=locale, viewport={"width": 700, "height": 560})
        pg = ctx.new_page()
        pg.set_content(page_html(hist, **kw))
        return ctx, pg

    # ---- A. format id-ID, tiga hari, rentang satu hari di tengah
    hist = make_history(D(2026, 12, 20, 6, 0), 220, 20)               # 20 Des 06:00 sampai sekitar 23 Des 00:00
    ctx, pg = open_page(hist)
    rng, _ = W.build_range("day", d1="21/12/2026", t1="00:00", t2="23:59", newest_first=True)
    ticks = []
    t0 = time.time()
    r = W.scan(pg, rng, tick=lambda n, o: ticks.append(n))
    got = [e["resi"] for e in r["entries"]]
    want = expect(hist, rng)
    check("A. resi cocok persis (id-ID, terbaru dulu)", got == want and len(want) > 20, "got=%d want=%d" % (len(got), len(want)))
    check("A. selesai lengkap", r["complete"] and r["reason"] in (W.OK, W.TOP), "%s %s" % (r["reason"], r["complete"]))
    check("A. urutan tanggal dmy", r["order"] == "dmy")
    check("A. tanpa ketik/klik di chat", pg.evaluate("[window.__clicks, window.__keys]") == [0, 0])
    check("A. kolom pesan tetap kosong", pg.evaluate("document.getElementById('composer').innerText.trim()") == "")
    check("A. tampilan dikembalikan ke bawah", pg.evaluate("(() => { const s = document.getElementById('scroller'); return s.scrollHeight - s.scrollTop - s.clientHeight < 5; })()"))
    check("A. pesan teks dengan resi tidak diambil", r["text_only"] > 0 and not any(
        (m["resi"] in got) for m in hist if not m["photo"] and rng.has(m["when"])))
    check("A. tick dipanggil", len(ticks) >= 3)
    check("A. cepat (di bawah 60 detik)", time.time() - t0 < 60, "%.1f detik" % (time.time() - t0))
    ctx.close()

    # ---- B. arah baca lama -> baru
    ctx, pg = open_page(hist)
    rng2, _ = W.build_range("day", d1="21/12/2026", t1="08:00", t2="12:00", newest_first=False)
    r = W.scan(pg, rng2)
    check("B. lama dulu, jam 08-12", [e["resi"] for e in r["entries"]] == expect(hist, rng2) and len(r["entries"]) > 5)
    check("B. waktu hasil ada di rentang", all(rng2.has(e["when"]) for e in r["entries"]))
    ctx.close()

    # ---- C. format en-US dengan tanggal ambigu (1-12 Des) dan bahasa en-US
    histu = make_history(D(2026, 12, 1, 6, 0), 150, 60, fmt="us")
    ctx, pg = open_page(histu, locale="en-US")
    rngu, _ = W.build_range("span", d1="05/12/2026", d2="06/12/2026", t1="00:00", t2="23:59")
    r = W.scan(pg, rngu)
    check("C. en-US tanggal ambigu terbaca benar", [e["resi"] for e in r["entries"]] == expect(histu, rngu) and r["order"] == "mdy",
          "order=%s got=%d want=%d" % (r["order"], len(r["entries"]), len(expect(histu, rngu))))
    ctx.close()

    # ---- D. bahasa browser id tetapi tanggal bulan/hari: bukti (hari > 12) menang atas petunjuk
    histv = make_history(D(2026, 12, 8, 6, 0), 120, 60, fmt="us")     # 8-13 Des: ada hari > 12
    ctx, pg = open_page(histv, locale="id-ID")
    rngv, _ = W.build_range("day", d1="10/12/2026", t1="00:00", t2="23:59")
    r = W.scan(pg, rngv)
    check("D. bukti hari>12 mengalahkan bahasa browser", [e["resi"] for e in r["entries"]] == expect(histv, rngv) and r["order"] == "mdy",
          "order=%s" % r["order"])
    ctx.close()

    # ---- E. chat pendek: semua muat di layar, tanpa daftar yang bisa digulir
    hs = make_history(D(2026, 12, 23, 9, 0), 3, 10)
    ctx, pg = open_page(hs, first_n=3)
    pg.evaluate("document.querySelectorAll('[data-id]').forEach(e => e.style.minHeight = '20px')")
    pg.evaluate("document.querySelectorAll('img').forEach(i => { i.width = 125; i.height = 125; })")
    rngs, _ = W.build_range("day", d1="23/12/2026")
    r = W.scan(pg, rngs)
    check("E. chat pendek lengkap", r["complete"] and [e["resi"] for e in r["entries"]] == expect(hs, rngs), "%s %s" % (r["reason"], len(r["entries"])))
    ctx.close()

    # ---- F. rentang lebih tua dari awal chat: berhenti di awal chat
    ctx, pg = open_page(hist)
    rngo, _ = W.build_range("span", d1="10/12/2026", d2="20/12/2026", t1="00:00", t2="23:59")
    r = W.scan(pg, rngo, recover_waits=(0.05, 0.05))
    check("F. awal chat tercapai: hasil ada, tetapi TIDAK dinyatakan lengkap (v0.22: tidak terbukti; bisa awal grup atau WhatsApp macet)",
          r["reason"] == W.TOP and not r["complete"] and r["progress"]["proof"] == "atas" and [e["resi"] for e in r["entries"]] == expect(hist, rngo),
          "%s %d" % (r["reason"], len(r["entries"])))
    ctx.close()

    # ---- G. jam pesan tidak terbaca sama sekali: tidak ada resi diambil
    hn = make_history(D(2026, 12, 21, 6, 0), 60, 20)
    for m in hn:
        m["stamp"] = ""
    ctx, pg = open_page(hn)
    rngn, _ = W.build_range("day", d1="21/12/2026")
    r = W.scan(pg, rngn)
    check("G. tanpa jam: alasan no_stamp dan tidak ada resi", r["reason"] == W.NO_STAMP and r["entries"] == [], r["reason"])
    ctx.close()

    # ---- H. sebagian pesan tanpa jam mewarisi jam pesan di atasnya
    hp = make_history(D(2026, 12, 21, 6, 0), 90, 20, no_stamp_every=5)
    ctx, pg = open_page(hp)
    rngp, _ = W.build_range("day", d1="21/12/2026", t1="10:00", t2="12:00")
    r = W.scan(pg, rngp)
    got = {e["resi"] for e in r["entries"]}
    exact = {m["resi"] for m in hp if m["photo"] and m["stamp"] and rngp.has(m["when"])}
    check("H. semua pesan berjam tertangkap", exact <= got, "hilang=%s" % sorted(exact - got)[:3])
    check("H. tidak ada pesan di luar rentang (kecuali warisan 1 langkah)", all(
        rngp.start - dt.timedelta(minutes=20) <= e["when"] <= rngp.end for e in r["entries"]))
    ctx.close()

    # ---- I. dihentikan di tengah
    ctx, pg = open_page(hist)
    ev = threading.Event()
    rngx, _ = W.build_range("span", d1="20/12/2026", d2="23/12/2026")
    ev.set()
    r = W.scan(pg, rngx, stop=ev)
    check("I. berhenti seketika bila Hentikan ditekan", r["reason"] == W.STOP and not r["complete"])
    ctx.close()

    # ---- J. halaman bukan WhatsApp / grup belum terbuka
    ctx = br.new_context()
    pg = ctx.new_page()
    pg.set_content("<html><body>bukan whatsapp</body></html>")
    r = W.scan(pg, rngs)
    check("J. tanpa #main -> no_main", r["reason"] == W.NO_MAIN and r["entries"] == [])
    pg.set_content("<html><body><div id='main'></div></body></html>")
    r = W.scan(pg, rngs)
    check("J. grup kosong -> no_msg", r["reason"] == W.NO_MSG and r["entries"] == [])
    ctx.close()

    # ---- K. Mode Standby: hanya pesan baru
    hk = make_history(D(2026, 12, 23, 6, 0), 40, 10)
    ctx, pg = open_page(hk)
    wt = W.Watcher(pg)
    check("K. prime berhasil", wt.prime() and wt.ready)
    check("K. tidak ada yang baru setelah prime", wt.poll() == [])
    pg.evaluate("window.addNew({id:'false_120363@g.us_NEW1_x@lid', stamp:'[13.05, 23/12/2026] Kurir: ', caption:'POD JY2299999991 dan JY2299999992', photo:true})")
    pg.evaluate("window.addNew({id:'false_120363@g.us_NEW2_x@lid', stamp:'[13.06, 23/12/2026] Kurir: ', caption:'cek JY2299999993', photo:false})")
    new = wt.poll()
    check("K. dua resi dari foto baru, teks biasa diabaikan", [e["resi"] for e in new] == ["JY2299999991", "JY2299999992"], str([e["resi"] for e in new]))
    check("K. poll berikutnya kosong", wt.poll() == [])
    pg.evaluate("window.addNew({id:'false_120363@g.us_NEW3_x@lid', stamp:'[13.10, 23/12/2026] Kurir: ', caption:'POD JY2299999994', photo:true})")
    check("K. foto baru berikutnya terbaca", [e["resi"] for e in wt.poll()] == ["JY2299999994"])
    check("K. tanpa ketik/klik", pg.evaluate("[window.__clicks, window.__keys]") == [0, 0])
    ctx.close()

    # ---- L. pembacaan bertahap (Full Otomatis): hasil sama dengan scan(), resi keluar sebelum selesai
    def run_scanner(pg, rng_, mid=None):
        sc = W.Scanner(pg, rng_)
        sc.start()
        out, first_step, n = [], None, 0
        while not sc.finished and n < 2000:
            sc.step()
            n += 1
            got_ = sc.take_new()
            if got_ and first_step is None:
                first_step = n
            out += [e["resi"] for e in got_]
            if mid and n == mid[0]:
                mid[1](sc)
        out += [e["resi"] for e in sc.take_new()]
        return sc, out, first_step, n

    ctx, pg = open_page(hist)
    sc, out, first_step, nsteps = run_scanner(pg, rng)
    check("L1. bertahap = scan() lama (terbaru dulu, tanpa dobel)", out == expect(hist, rng) and len(out) > 20, "got=%d want=%d" % (len(out), len(expect(hist, rng))))
    check("L1. resi pertama keluar sebelum pembacaan selesai", first_step is not None and first_step < nsteps, "%s/%s" % (first_step, nsteps))
    check("L1. selesai lengkap", sc.complete and sc.reason in (W.OK, W.TOP))
    check("L1. tanpa ketik/klik", pg.evaluate("[window.__clicks, window.__keys]") == [0, 0])
    # Standby melanjutkan dari pembacaan: tidak mengulang yang lama, hanya yang baru
    wt = sc.seed_watcher(W.Watcher(pg))
    check("L1. Standby sesudah rentang: tidak ada yang lama diulang", wt.poll() == [])
    pg.evaluate("window.addNew({id:'false_120363@g.us_NEWL_x@lid', stamp:'[10.05, 23/12/2026] Kurir: ', caption:'POD JY2288888881', photo:true})")
    check("L1. Standby sesudah rentang: foto baru terbaca", [e["resi"] for e in wt.poll()] == ["JY2288888881"])
    ctx.close()

    ctx, pg = open_page(hist)
    scb = W.Scanner(pg, rng2)
    scb.start()
    emitted_early = []
    k = 0
    while not scb.finished and k < 2000:
        scb.step()
        k += 1
        if not scb.finished:
            emitted_early += scb.take_new()
    out2 = [e["resi"] for e in scb.take_new()]
    check("L2. lama dulu: tidak ada yang keluar sebelum selesai, lalu urut dari yang paling lama", not emitted_early and out2 == expect(hist, rng2) and len(out2) > 5,
          "early=%d got=%d want=%d" % (len(emitted_early), len(out2), len(expect(hist, rng2))))
    ctx.close()

    ctx, pg = open_page(hist)

    def jump(sc_):
        pg.evaluate("document.getElementById('scroller').scrollTop = 0")      # tampilan melompat (seperti sesudah mengunduh)
        sc_.reposition()
    sc3, out3, _f3, _n3 = run_scanner(pg, rng, mid=(6, jump))
    check("L3. tampilan melompat lalu diposisikan ulang: hasil tetap sama, tanpa dobel", out3 == expect(hist, rng) and len(set(out3)) == len(out3),
          "got=%d want=%d" % (len(out3), len(expect(hist, rng))))
    ctx.close()

    br.close()

print()
print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
