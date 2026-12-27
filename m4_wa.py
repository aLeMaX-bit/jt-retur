"""Menu 4 "POD → Retur": baca grup WhatsApp menurut rentang waktu. Logika murni; Playwright hanya dipakai lewat objek
`page` yang diberikan pemanggil, jadi bisa diuji dengan halaman tiruan.

ATURAN KESELAMATAN (sama dengan Download POD): bot hanya MEMBACA. Ia menggulir daftar pesan dan membaca atribut serta
teks pesan. Bot TIDAK mengetik, TIDAK menekan Enter, TIDAK mengklik pesan atau kolom pesan. Isi chat tidak dicatat di
log maupun database: yang disimpan hanya nomor resi dan jam pesan.

Cara kerja: pesan WhatsApp Web = `#main div[data-id]`; jam pesan dibaca dari atribut `data-pre-plain-text`
(contoh `[14.30, 23/12/2026] Nama: `). Format tanggal (hari/bulan atau bulan/hari) dipelajari dari pesan yang tidak
meragukan (hari lebih dari 12) dan dari bahasa browser. Bila jam pesan tidak bisa dibaca, TIDAK ADA resi yang diambil.
"""
import datetime as dt
import re
import time

import resi as R

NEW_FIRST = "baru"          # dari chat terbaru menuju chat lama
OLD_FIRST = "lama"          # dari chat lama menuju chat terbaru

# hasil pembacaan (kolom reason)
OK, TOP, STOP, TIMEOUT = "ok", "top", "stop", "timeout"
NO_MAIN, NO_MSG, NO_STAMP = "no_main", "no_msg", "no_stamp"
PROBLEMS = (NO_MAIN, NO_MSG, NO_STAMP)

# keadaan baris hasil
S_NEW, S_DONE, S_IN_LIST = "baru", "berhasil", "ada"

STAMP_RE = re.compile(
    r"\[\s*(\d{1,2})\s*[:.]\s*(\d{2})(?:\s*([AaPp])\.?\s*[Mm]\.?)?\s*,\s*"
    r"(\d{1,4})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{1,4})\s*\]")


# ------------------------------------------------------------------ jam pesan
class StampReader:
    """Membaca `data-pre-plain-text`. Urutan tanggal ('dmy' atau 'mdy') dipelajari dari bukti, bukan ditebak."""

    def __init__(self, hint="dmy"):
        self.hint = hint if hint in ("dmy", "mdy") else "dmy"
        self.votes = {"dmy": 0, "mdy": 0}
        self._voted = set()

    @staticmethod
    def hint_from_language(lang):
        """Bahasa browser -> urutan tanggal bawaan. Hanya en-US (dan 'en' polos) memakai bulan/hari."""
        l = (lang or "").strip().lower()
        return "mdy" if l in ("en", "en-us") else "dmy"

    def order(self):
        if self.votes["dmy"] != self.votes["mdy"]:
            return "dmy" if self.votes["dmy"] > self.votes["mdy"] else "mdy"
        return self.hint

    @staticmethod
    def _raw(attr):
        m = STAMP_RE.search(attr or "")
        if not m:
            return None
        h, mi, ap, x, y, z = m.groups()
        h, mi = int(h), int(mi)
        if ap:
            if not 1 <= h <= 12:
                return None
            h = h % 12 + (12 if ap.upper() == "P" else 0)
        return h, mi, x, y, z

    def vote(self, attr):
        """Catat bukti urutan tanggal dari satu jam pesan (sekali per teks yang sama)."""
        if attr in self._voted:
            return
        self._voted.add(attr)
        raw = self._raw(attr)
        if not raw or len(raw[2]) == 4:
            return
        a, b = int(raw[2]), int(raw[3])
        if a > 12 >= b:
            self.votes["dmy"] += 1
        elif b > 12 >= a:
            self.votes["mdy"] += 1

    def parse(self, attr):
        """'[14.30, 23/12/2026] Nama: ' -> datetime atau None (tidak berlaku bila tanggal mustahil)."""
        raw = self._raw(attr)
        if not raw:
            return None
        h, mi, x, y, z = raw
        try:
            if len(x) == 4:                                   # tahun-bulan-hari
                return dt.datetime(int(x), int(y), int(z), h, mi)
            yr = int(z)
            if yr < 100:
                yr += 2000
            a, b = int(x), int(y)
            day, month = (a, b) if self.order() == "dmy" else (b, a)
            return dt.datetime(yr, month, day, h, mi)
        except ValueError:
            return None


# ------------------------------------------------------------------ rentang waktu
class Range:
    """Rentang [start, end], batas ikut. newest_first: arah baca (True = dari chat terbaru ke lama)."""

    def __init__(self, start, end, newest_first=True):
        if end < start:
            start, end = end, start
        self.start, self.end, self.newest_first = start, end, bool(newest_first)

    def has(self, when):
        return self.start <= when <= self.end

    def text(self):
        f = "%d-%m-%Y %H:%M"
        return "%s – %s" % (self.start.strftime(f), self.end.strftime(f))


def parse_date(s):
    """'23/12/2026', '23-12-2026', '23.12.2026' atau '2026-12-23' -> date, atau None."""
    m = re.fullmatch(r"\s*(\d{1,4})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{1,4})\s*", s or "")
    if not m:
        return None
    a, b, c = m.groups()
    try:
        if len(a) == 4:
            return dt.date(int(a), int(b), int(c))
        y = int(c)
        y += 2000 if y < 100 else 0
        return dt.date(y, int(b), int(a))
    except ValueError:
        return None


def parse_clock(s):
    """'8', '08:30', '8.30' -> (jam, menit), atau None."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:\s*[:.]\s*(\d{2}))?\s*", s or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return (h, mi) if 0 <= h <= 23 and 0 <= mi <= 59 else None


MODES = ("today", "yesterday", "day", "span")


def build_range(mode, d1="", d2="", t1="00:00", t2="23:59", newest_first=True, today=None):
    """Susun Range dari isian tampilan. Mengembalikan (Range, "") atau (None, kode galat) dengan kode galat
    "date" (tanggal tidak terbaca) atau "time" (jam tidak terbaca)."""
    today = today or dt.date.today()
    c1, c2 = parse_clock(t1), parse_clock(t2)
    if c1 is None or c2 is None:
        return None, "time"
    if mode == "today":
        a = b = today
    elif mode == "yesterday":
        a = b = today - dt.timedelta(days=1)
    elif mode == "day":
        a = b = parse_date(d1)
    else:
        a, b = parse_date(d1), parse_date(d2 or d1)
    if a is None or b is None:
        return None, "date"
    start = dt.datetime(a.year, a.month, a.day, c1[0], c1[1])
    end = dt.datetime(b.year, b.month, b.day, c2[0], c2[1]) + dt.timedelta(seconds=59)
    return Range(start, end, newest_first), ""


# ------------------------------------------------------------------ JavaScript (hanya membaca)
JS_HARVEST = """() => {
  const main = document.querySelector('#main');
  if (!main) return null;
  const out = [];
  for (const el of main.querySelectorAll('div[data-id]')) {
    const pre = el.querySelector('[data-pre-plain-text]');
    let photo = false;
    for (const i of el.querySelectorAll('img')) {
      if (i.hasAttribute('data-plain-text') || i.classList.contains('emoji')) continue;
      if (i.offsetWidth * i.offsetHeight >= 14400) { photo = true; break; }
    }
    out.push([el.getAttribute('data-id') || '', pre ? (pre.getAttribute('data-pre-plain-text') || '') : '',
              el.innerText || '', photo]);
  }
  return out;
}"""

# Gulir daftar pesan. dir: 'up' (satu layar ke atas), 'bottom' (ke pesan terbaru). null = tidak ada daftar yang
# bisa digulir (semua pesan sudah muat di layar).
JS_SCROLL = """dir => {
  const first = document.querySelector('#main div[data-id]');
  if (!first) return null;
  let sc = first.parentElement;
  while (sc && sc !== document.body) {
    const o = getComputedStyle(sc).overflowY;
    if ((o === 'auto' || o === 'scroll') && sc.scrollHeight > sc.clientHeight + 4) break;
    sc = sc.parentElement;
  }
  if (!sc || sc === document.body) return null;
  if (dir === 'bottom') sc.scrollTop = sc.scrollHeight;
  else if (dir === 'down') sc.scrollTop = Math.min(sc.scrollHeight, sc.scrollTop + Math.max(150, sc.clientHeight * 0.4));
  else sc.scrollTop = Math.max(0, sc.scrollTop - Math.max(200, sc.clientHeight * 0.85));
  return {top: sc.scrollTop, h: sc.scrollHeight, c: sc.clientHeight};
}"""


class _Seen:
    """Pesan yang sudah terbaca, berdasarkan data-id. Teks chat tidak disimpan: hanya resi, jam, dan tanda foto."""

    def __init__(self, reader):
        self.rd = reader
        self.m = {}

    def add_rows(self, rows):
        """rows dari JS_HARVEST (urutan layar: atas = lama). Pesan tanpa jam mewarisi jam pesan sebelumnya."""
        prev = None
        new = 0
        for mid, stamp, text, photo in rows:
            if not mid:
                continue
            if stamp:
                self.rd.vote(stamp)
            rec = self.m.get(mid)
            if rec is None:
                rec = self.m[mid] = {"stamp": stamp, "resis": R.find_all(text), "photo": bool(photo), "prev": None}
                new += 1
            else:
                if stamp and not rec["stamp"]:
                    rec["stamp"] = stamp
                if photo:
                    rec["photo"] = True
            cur = self.rd.parse(rec["stamp"]) if rec["stamp"] else None
            if cur is None:
                if rec["prev"] is None:
                    rec["prev"] = prev        # tanpa jam sendiri: mewarisi jam pesan di atasnya pada layar yang sama
                eff = rec["prev"]
            else:
                eff = cur
            if eff is not None:
                prev = eff
        return new

    def when(self, rec):
        d = self.rd.parse(rec["stamp"]) if rec["stamp"] else None
        return d if d is not None else rec["prev"]

    def oldest(self):
        ds = [d for d in (self.when(r) for r in self.m.values()) if d is not None]
        return min(ds) if ds else None

    def stamped(self):
        return sum(1 for r in self.m.values() if r["stamp"] and self.rd.parse(r["stamp"]) is not None)


def _sleep(sec, stop):
    end = time.time() + sec
    while time.time() < end:
        if stop is not None and stop.is_set():
            return
        time.sleep(0.1)


def _lang(page):
    try:
        return page.evaluate("() => navigator.language || ''")
    except Exception:
        return ""


def entries_from(seen, rng):
    """Resi dari pesan FOTO di dalam rentang. Satu resi satu kali (yang muncul lebih dulu menurut arah baca)."""
    rows, in_range, photos, text_only, unknown = [], 0, 0, 0, 0
    for mid, rec in seen.m.items():
        d = seen.when(rec)
        if d is None:
            unknown += 1
            continue
        if not rng.has(d):
            continue
        in_range += 1
        if rec["photo"]:
            photos += 1
            for r in rec["resis"]:
                rows.append((d, r, mid))
        elif rec["resis"]:
            text_only += 1
    rows.sort(key=lambda x: (x[0], x[1]), reverse=rng.newest_first)
    out, got = [], set()
    for d, r, mid in rows:
        if r in got:
            continue
        got.add(r)
        out.append({"resi": r, "when": d, "id": mid})
    return out, dict(in_range=in_range, photos=photos, text_only=text_only, unknown=unknown)


def scan(page, rng, stop=None, log=None, tick=None, max_seconds=900, settle=1.1, hint=None):
    """Baca chat dari pesan terbaru ke atas sampai jam awal terlewati (atau awal chat tercapai).
    tick(n_pesan, tertua) dipanggil tiap putaran. Mengembalikan dict: entries, reason, complete, seen, order, + hitungan."""
    log = log or (lambda m: None)
    rd = StampReader(hint or StampReader.hint_from_language(_lang(page)))
    seen = _Seen(rd)
    t0 = time.time()
    reason, complete, no_growth, steps = OK, False, 0, 0
    try:
        page.evaluate(JS_SCROLL, "bottom")
    except Exception:
        pass
    _sleep(0.7, stop)
    while True:
        if stop is not None and stop.is_set():
            reason = STOP
            break
        if time.time() - t0 > max_seconds:
            reason = TIMEOUT
            break
        rows = page.evaluate(JS_HARVEST)
        if rows is None:
            reason = NO_MAIN
            break
        seen.add_rows(rows)
        if not seen.m:
            reason = NO_MSG
            break
        if tick:
            tick(len(seen.m), seen.oldest())
        if seen.stamped() == 0 and steps >= 2:
            reason = NO_STAMP
            break
        old = seen.oldest()
        if old is not None and old <= rng.start:
            complete = True
            break
        pos = page.evaluate(JS_SCROLL, "up")
        if pos is None:                                       # semua pesan sudah muat di layar
            complete = True
            reason = OK
            break
        steps += 1
        n0 = len(seen.m)
        _sleep(0.12, stop)
        seen.add_rows(page.evaluate(JS_HARVEST) or [])
        if pos["top"] <= 2:                                   # di puncak: WhatsApp sedang memuat pesan lebih lama
            end = time.time() + settle
            while len(seen.m) == n0 and time.time() < end and not (stop is not None and stop.is_set()):
                time.sleep(0.15)
                seen.add_rows(page.evaluate(JS_HARVEST) or [])
            if len(seen.m) == n0:
                no_growth += 1
                if no_growth >= 3:                            # awal chat: tidak ada pesan yang lebih lama
                    complete, reason = True, TOP
                    break
            else:
                no_growth = 0
        else:
            no_growth = 0
    try:
        page.evaluate(JS_SCROLL, "bottom")                    # kembalikan tampilan ke pesan terbaru
    except Exception:
        pass
    entries, st = entries_from(seen, rng)
    log("scan: %d pesan terbaca, %d berjam, %d resi" % (len(seen.m), seen.stamped(), len(entries)))
    res = dict(entries=entries, reason=reason, complete=complete, seen=len(seen.m), stamped=seen.stamped(),
               order=rd.order(), steps=steps, secs=round(time.time() - t0, 1))
    res.update(st)
    return res


# ------------------------------------------------------------------ keadaan tiap hasil
def classify(entries, db, in_list=()):
    """Beri keadaan: sudah BERHASIL di tabel pusat `awb` (dilewati), sudah ada di daftar aktif, atau baru."""
    import core
    have = set(in_list)
    out = []
    for e in entries:
        h = db.get(e["resi"])
        if h and core.is_done(h[0]):
            st = S_DONE
        elif e["resi"] in have:
            st = S_IN_LIST
        else:
            st = S_NEW
        out.append(dict(e, state=st))
    return out


# ------------------------------------------------------------------ Mode Standby (pesan baru saja)
class Watcher:
    """Memantau pesan BARU di bagian bawah chat. `prime()` mencatat pesan yang sudah ada (tidak diproses);
    `poll()` mengembalikan resi dari pesan foto yang baru muncul sesudahnya."""

    def __init__(self, page, hint=None):
        self.page = page
        self.rd = StampReader(hint or StampReader.hint_from_language(_lang(page)))
        self.seen = _Seen(self.rd)
        self.known = set()
        self.ready = False

    def _rows(self):
        try:
            self.page.evaluate(JS_SCROLL, "bottom")
        except Exception:
            pass
        return self.page.evaluate(JS_HARVEST)

    def prime(self):
        rows = self._rows()
        if rows is None:
            return False
        self.seen.add_rows(rows)
        self.known = set(self.seen.m)
        self.ready = True
        return True

    def poll(self):
        """Daftar entri baru: {"resi","when","id"}. None bila halaman chat tidak terbaca."""
        rows = self._rows()
        if rows is None:
            return None
        self.seen.add_rows(rows)
        out = []
        for mid in [m for m in self.seen.m if m not in self.known]:
            rec = self.seen.m[mid]
            self.known.add(mid)
            if rec["photo"] and rec["resis"]:
                d = self.seen.when(rec) or dt.datetime.now()
                out.extend({"resi": r, "when": d, "id": mid} for r in rec["resis"])
        return out


# ------------------------------------------------------------------ pintu masuk (membuka sambungan ke Chrome WhatsApp)
def _attach_page(p, log):
    import wa_pod
    browser, page = wa_pod.attach(p, log)
    return browser, page


def scan_job(rng, stop, log=None, tick=None):
    """Dijalankan di utas sendiri: sambung ke Chrome WhatsApp (CDP), baca grup yang terbuka, putuskan sambungan."""
    from playwright.sync_api import sync_playwright
    log = log or (lambda m: None)
    with sync_playwright() as p:
        browser, page = _attach_page(p, log)
        try:
            return scan(page, rng, stop, log, tick)
        finally:
            try:
                browser.close()                 # hanya memutus sambungan; Chrome tetap terbuka
            except Exception:
                pass


def standby_job(stop, log, on_new, paused=None, interval=15.0):
    """Mode Standby: pantau pesan baru sampai `stop`. on_new(entri) dipanggil bila ada foto baru dengan resi.
    paused() True = jangan menyentuh halaman (bot lain sedang memakai WhatsApp)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, page = _attach_page(p, log)
        try:
            w = Watcher(page)
            if not w.prime():
                raise RuntimeError("no_main")
            log("standby siap")
            while not stop.is_set():
                _sleep(interval, stop)
                if stop.is_set():
                    break
                if paused is not None and paused():
                    continue
                new = w.poll()
                if new:
                    on_new(new)
        finally:
            try:
                browser.close()
            except Exception:
                pass


# ------------------------------------------------------------------ pembacaan bertahap (Full Otomatis)
class Scanner:
    """Seperti `scan`, tetapi satu putaran satu waktu (`step`) dan resi bisa diambil begitu pesannya terbaca
    (`take_new`), tanpa menunggu seluruh rentang selesai. Hanya MEMBACA, sama seperti `scan`.

    Arah baca "baru dulu": resi diberikan segera setelah pesan foto berjam di dalam rentang terbaca dua kali lebih
    (supaya gambar sempat dimuat). Arah "lama dulu": seluruh rentang dibaca sampai selesai, baru resi diberikan
    berurutan dari yang paling lama. Resi yang sama hanya diberikan satu kali."""

    RECOVER_WAITS = (5, 10, 20, 30, 45, 60)      # detik; pemulihan bertahap bila WhatsApp berhenti memuat pesan lama (total ~3 menit)

    def __init__(self, page, rng, stop=None, log=None, hint=None, max_seconds=6 * 3600, settle=1.1, min_reads=3,
                 recover_waits=None):
        self.page, self.rng, self.stop = page, rng, stop
        self.recover_waits = tuple(self.RECOVER_WAITS if recover_waits is None else recover_waits)
        self.stage = 0                  # tahap pemulihan yang sudah dijalani (0 = belum macet)
        self.log = log or (lambda m: None)
        self.rd = StampReader(hint or StampReader.hint_from_language(_lang(page)))
        self.seen = _Seen(self.rd)
        self.max_seconds, self.settle, self.min_reads = max_seconds, settle, min_reads
        self.reads = {}                 # data-id -> berapa kali terbaca
        self.done_ids = set()           # pesan yang sudah diberikan atau di luar rentang
        self.got = set()                # resi yang sudah diberikan
        self.no_growth = 0
        self.steps = 0
        self.finished = False
        self.complete = False
        self.reason = OK
        self.t0 = None

    def _add(self, rows):
        if rows is None:
            return None
        self.seen.add_rows(rows)
        for r in rows:
            if r and r[0]:
                self.reads[r[0]] = self.reads.get(r[0], 0) + 1
        return len(rows)

    def start(self):
        self.t0 = time.time()
        try:
            self.page.evaluate(JS_SCROLL, "bottom")
        except Exception:
            pass
        _sleep(0.7, self.stop)

    def reposition(self):
        """Tampilan sudah bergeser (mis. sesudah mengunduh foto): kembali ke pesan terbaru, putaran berikutnya
        menggulir ke atas lagi. Pesan yang sudah terbaca tidak diberikan dua kali."""
        try:
            self.page.evaluate(JS_SCROLL, "bottom")
        except Exception:
            pass
        _sleep(0.5, self.stop)

    def step(self):
        """Satu putaran baca + gulir. Mengatur `finished` / `reason` / `complete`."""
        if self.finished:
            return
        if self.t0 is None:
            self.start()
        if self.stop is not None and self.stop.is_set():
            self.finished, self.reason = True, STOP
            return
        if time.time() - self.t0 > self.max_seconds:
            self.finished, self.reason = True, TIMEOUT
            return
        if self._add(self.page.evaluate(JS_HARVEST)) is None:
            self.finished, self.reason = True, NO_MAIN
            return
        if not self.seen.m:
            self.finished, self.reason = True, NO_MSG
            return
        if self.seen.stamped() == 0 and self.steps >= 2:
            self.finished, self.reason = True, NO_STAMP
            return
        old = self.seen.oldest()
        if old is not None and old <= self.rng.start:
            self.finished, self.complete = True, True
            return
        pos = self.page.evaluate(JS_SCROLL, "up")
        if pos is None:                                       # semua pesan sudah muat di layar
            self.finished, self.complete = True, True
            return
        self.steps += 1
        n0 = len(self.seen.m)
        _sleep(0.12, self.stop)
        self._add(self.page.evaluate(JS_HARVEST) or [])
        if pos["top"] <= 2:                                   # di puncak: WhatsApp sedang memuat pesan lebih lama
            end = time.time() + self.settle
            while len(self.seen.m) == n0 and time.time() < end and not (self.stop is not None and self.stop.is_set()):
                time.sleep(0.15)
                self._add(self.page.evaluate(JS_HARVEST) or [])
            if len(self.seen.m) == n0:
                self.no_growth += 1
                if self.no_growth >= 3:                       # tidak ada pesan lama yang dimuat: awal chat ATAU WhatsApp macet
                    g = self._recover_stage()
                    if g is True:                             # pesan lama akhirnya dimuat
                        self.no_growth, self.stage = 0, 0
                    elif g is None:                           # semua tahap pemulihan habis: jangan berpura-pura lengkap
                        self.finished, self.complete, self.reason = True, False, TOP
                        return
            else:
                self.no_growth, self.stage = 0, 0
        else:
            self.no_growth = 0

    def _recover_stage(self):
        """Satu tahap pemulihan (satu panggilan step = satu tahap, jadi unduhan dan tombol Hentikan tetap berjalan):
        geser sedikit ke bawah lalu ke atas (memancing WhatsApp memuat), lalu tunggu `recover_waits[stage]` detik.
        True = pesan bertambah; False = belum, tahap berikutnya menyusul; None = tahap habis. Hanya MEMBACA dan
        menggulir; tidak pernah mengetik atau mengklik."""
        if self.stage >= len(self.recover_waits):
            return None
        wait = self.recover_waits[self.stage]
        self.stage += 1
        n0 = len(self.seen.m)
        try:
            self.page.evaluate(JS_SCROLL, "down")
            _sleep(min(0.4, wait), self.stop)
            self.page.evaluate(JS_SCROLL, "up")
        except Exception:
            pass
        end = time.time() + wait
        while time.time() < end and not (self.stop is not None and self.stop.is_set()):
            time.sleep(min(0.3, max(0.01, wait / 5)))
            self._add(self.page.evaluate(JS_HARVEST) or [])
            if len(self.seen.m) > n0:
                return True
        return False

    def recovering(self):
        """(tahap sekarang, jumlah tahap) bila sedang memulihkan, kalau tidak None. Dipakai untuk teks status."""
        return (self.stage, len(self.recover_waits)) if self.stage > 0 and not self.finished else None

    def take_new(self):
        """Entri {"resi","when","id"} yang baru siap diberikan (lihat penjelasan kelas)."""
        if not self.rng.newest_first and not self.finished:
            return []
        final = self.finished
        rows = []
        for mid, rec in self.seen.m.items():
            if mid in self.done_ids:
                continue
            d = self.seen.when(rec)
            if d is None:
                continue
            if not self.rng.has(d):
                self.done_ids.add(mid)
                continue
            if not (rec["photo"] and rec["resis"]):
                continue                                      # bisa jadi gambarnya belum dimuat: tetap kandidat
            if not final and self.reads.get(mid, 0) < self.min_reads:
                continue
            self.done_ids.add(mid)
            for r in rec["resis"]:
                rows.append((d, r, mid))
        rows.sort(key=lambda x: (x[0], x[1]), reverse=self.rng.newest_first)
        out = []
        for d, r, mid in rows:
            if r in self.got:
                continue
            self.got.add(r)
            out.append({"resi": r, "when": d, "id": mid})
        return out

    def seed_watcher(self, watcher):
        """Serahkan pesan yang sudah terbaca ke Watcher (Standby) supaya tidak ada celah dan tidak ada pengulangan."""
        watcher.rd = self.rd
        watcher.seen = self.seen
        watcher.known = set(self.seen.m)
        watcher.ready = True
        return watcher
