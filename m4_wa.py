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
import os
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
S_CHECK = "periksa"       # foto tanpa resi di caption (atau caption gagal terbaca): Perlu Pemeriksaan, tidak ditebak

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
  const HEAD = /^(hari ini|kemarin|today|yesterday|senin|selasa|rabu|kamis|jumat|jum'at|sabtu|minggu|monday|tuesday|wednesday|thursday|friday|saturday|sunday|\\d{1,4}\\s*[\\/.\\-]\\s*\\d{1,2}\\s*[\\/.\\-]\\s*\\d{1,4})$/i;
  const CLK = /^\\d{1,2}\\s*[:.]\\s*\\d{2}(\\s*[AaPp]\\.?\\s*[Mm]\\.?)?$/;
  const out = [];
  let head = '';
  const walk = document.createTreeWalker(main, NodeFilter.SHOW_ELEMENT);
  let el;
  while ((el = walk.nextNode())) {
    if (el.matches('div[data-id]')) {
      const pre = el.querySelector('[data-pre-plain-text]');
      let photo = false;
      for (const i of el.querySelectorAll('img')) {
        if (i.hasAttribute('data-plain-text') || i.classList.contains('emoji')) continue;
        if (i.offsetWidth * i.offsetHeight >= 14400) { photo = true; break; }
      }
      let vt = '';
      for (const n of el.querySelectorAll('*')) {
        if (n.children.length) continue;
        const x = (n.textContent || '').trim();
        if (x.length <= 9 && CLK.test(x)) vt = x;
      }
      out.push([el.getAttribute('data-id') || '', pre ? (pre.getAttribute('data-pre-plain-text') || '') : '',
                el.innerText || '', photo, vt, head]);
    } else if (!el.children.length) {
      const x = (el.textContent || '').trim();
      if (x.length > 0 && x.length <= 14 && HEAD.test(x) && !el.closest('div[data-id]')) head = x;
    }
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


WEEKDAYS = {"senin": 0, "selasa": 1, "rabu": 2, "kamis": 3, "jumat": 4, "jum'at": 4, "sabtu": 5, "minggu": 6,
            "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
CLOCK_RE = re.compile(r"^\s*(\d{1,2})\s*[:.]\s*(\d{2})(?:\s*([AaPp])\.?\s*[Mm]\.?)?\s*$")
HEAD_DATE_RE = re.compile(r"^\s*(\d{1,4})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{1,4})\s*$")


def parse_header(text, today, order="dmy"):
    """Penanda tanggal di atas pesan ('Hari Ini', 'Kemarin', nama hari, atau tanggal penuh) -> date, atau None.
    'Hari Ini' dihitung terhadap `today` (hari saat pembacaan)."""
    s = (text or "").strip().lower()
    if not s:
        return None
    if s in ("hari ini", "today"):
        return today
    if s in ("kemarin", "yesterday"):
        return today - dt.timedelta(days=1)
    if s in WEEKDAYS:
        return today - dt.timedelta(days=(today.weekday() - WEEKDAYS[s]) % 7 or 7)
    m = HEAD_DATE_RE.match(s)
    if not m:
        return None
    a, b, c = m.groups()
    try:
        if len(a) == 4:
            return dt.date(int(a), int(b), int(c))
        yr = int(c)
        yr += 2000 if yr < 100 else 0
        x, y = int(a), int(b)
        day, month = (x, y) if order == "dmy" else (y, x)
        return dt.date(yr, month, day)
    except ValueError:
        return None


def parse_visible_clock(text):
    """Jam yang tampak di gelembung pesan ('16.35', '4:35 PM') -> (jam, menit), atau None."""
    m = CLOCK_RE.match(text or "")
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap.upper() == "P" else 0)
    return (h, mi) if 0 <= h <= 23 and 0 <= mi <= 59 else None


class _Seen:
    """Pesan yang sudah terbaca, berdasarkan data-id. Teks chat tidak disimpan: hanya resi, jam, dan tanda foto.

    Waktu pesan, urutan kepercayaan: (1) jam lengkap dari data-pre-plain-text; (2) penanda tanggal di atas pesan +
    jam yang tampak di gelembung pesan (dipakai hanya bila cocok dengan (1) pada pesan yang punya keduanya); (3) mewarisi
    jam pesan di atasnya (hanya untuk pengambilan resi, bukan bukti)."""

    def __init__(self, reader, today=None):
        self.rd = reader
        self.m = {}
        self.today = today or dt.date.today()
        self.cmp_ok = self.cmp_bad = 0          # pesan berjam ganda: penanda tanggal+jam tampak cocok / tidak cocok dengan jam lengkap
        self.bad_order = set()                  # pesan yang jamnya lebih awal dari pesan di atasnya (urutan layar tidak wajar)

    def _vis(self, rec):
        if not (rec.get("vt") and rec.get("dh")):
            return None
        clk = parse_visible_clock(rec["vt"])
        day = parse_header(rec["dh"], self.today, self.rd.order())
        if clk is None or day is None:
            return None
        return dt.datetime(day.year, day.month, day.day, clk[0], clk[1])

    def vis_trusted(self):
        """Penanda tampak dipercaya selama tidak sering bertentangan dengan jam lengkap."""
        return self.cmp_bad == 0 or self.cmp_bad * 10 <= self.cmp_ok

    def exact(self, rec):
        """Waktu yang BUKTI (jam lengkap, atau penanda tanggal+jam tampak yang dipercaya), atau None."""
        d = self.rd.parse(rec["stamp"]) if rec["stamp"] else None
        if d is not None:
            return d
        v = rec.get("vis")
        return v if (v is not None and self.vis_trusted()) else None

    def add_rows(self, rows):
        """rows dari JS_HARVEST (urutan layar: atas = lama). Pesan tanpa jam mewarisi jam pesan sebelumnya.
        Baris boleh 4 kolom (id, jam lengkap, teks, foto) atau 6 kolom (+ jam tampak, penanda tanggal)."""
        prev = None
        last_exact = None
        new = 0
        for row in rows:
            mid, stamp, text, photo = row[0], row[1], row[2], row[3]
            vt = row[4] if len(row) > 4 else ""
            dh = row[5] if len(row) > 5 else ""
            if not mid:
                continue
            if stamp:
                self.rd.vote(stamp)
            rec = self.m.get(mid)
            if rec is None:
                rec = self.m[mid] = {"stamp": stamp, "resis": R.find_all(text), "photo": bool(photo), "prev": None,
                                     "vt": vt, "dh": dh, "vis": None, "cmp": False}
                new += 1
            else:
                if stamp and not rec["stamp"]:
                    rec["stamp"] = stamp
                if photo:
                    rec["photo"] = True
                if vt and not rec.get("vt"):
                    rec["vt"] = vt
                if dh and not rec.get("dh"):
                    rec["dh"] = dh
            if rec["vis"] is None:
                rec["vis"] = self._vis(rec)
            if not rec["cmp"] and rec["vis"] is not None and rec["stamp"]:
                full = self.rd.parse(rec["stamp"])
                if full is not None:
                    rec["cmp"] = True
                    if full == rec["vis"]:
                        self.cmp_ok += 1
                    else:
                        self.cmp_bad += 1
            ex = self.exact(rec)
            if ex is not None:
                if last_exact is not None and ex < last_exact - dt.timedelta(minutes=2):
                    self.bad_order.add(mid)
                last_exact = ex
            cur = ex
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
        d = self.exact(rec)
        return d if d is not None else rec["prev"]

    def oldest(self):
        ds = [d for d in (self.when(r) for r in self.m.values()) if d is not None]
        return min(ds) if ds else None

    def newest(self):
        ds = [d for d in (self.when(r) for r in self.m.values()) if d is not None]
        return max(ds) if ds else None

    def stamped(self):
        """Jumlah pesan yang waktunya terbukti (bukan warisan)."""
        return sum(1 for r in self.m.values() if self.exact(r) is not None)

    def visible_only(self):
        """Pesan yang waktunya terbukti HANYA dari penanda tanggal + jam tampak (tanpa jam lengkap)."""
        return sum(1 for r in self.m.values() if not (r["stamp"] and self.rd.parse(r["stamp"]) is not None) and self.exact(r) is not None)


def _trace(msg):
    """Jejak pembacaan grup (TANPA isi chat: hanya jam, posisi gulir, jumlah pesan, tahap tunggu) ke wa_read_trace.txt di folder
    data, supaya penyebab bacaan berhenti bisa dibuktikan. Dipangkas bila lebih dari 1 MB. Tidak pernah menimbulkan galat."""
    try:
        import core
        path = os.path.join(core.DATA_DIR, "wa_read_trace.txt")
        if os.path.exists(path) and os.path.getsize(path) > 1000000:
            with open(path, "rb") as f:
                f.seek(-300000, 2)
                tail = f.read()
            with open(path, "wb") as f:
                f.write(tail)
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (dt.datetime.now().strftime("%d/%m %H:%M:%S"), msg))
    except Exception:
        pass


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
    rows, in_range, photos, text_only, unknown, checks = [], 0, 0, 0, 0, []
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
            if not rec["resis"]:                      # foto tanpa resi di caption: ditandai, JANGAN menebak
                checks.append({"resi": "", "when": d, "id": mid, "check": True})
        elif rec["resis"]:
            text_only += 1
    checks.sort(key=lambda x: x["when"], reverse=rng.newest_first)
    rows.sort(key=lambda x: (x[0], x[1]), reverse=rng.newest_first)
    out, got = [], set()
    for d, r, mid in rows:
        if r in got:
            continue
        got.add(r)
        out.append({"resi": r, "when": d, "id": mid})
    return out, dict(in_range=in_range, photos=photos, text_only=text_only, unknown=unknown, checks=checks, no_resi=len(checks))


def scan(page, rng, stop=None, log=None, tick=None, max_seconds=900, settle=1.1, hint=None, recover_waits=None, today=None, on_wait=None):
    """Baca chat dari pesan terbaru ke atas sampai jam awal terlewati (atau semua pesan muat di layar). Memakai Scanner,
    jadi aturannya sama dengan Full Otomatis: 'complete' HANYA bila ada bukti (pesan lebih lama dari awal rentang terlihat,
    atau semua pesan muat di layar) dan tidak ada celah antar gulir yang belum tersambung. Bila WhatsApp berhenti memuat
    pesan lama (setelah pemulihan bertahap), hasilnya TOP dengan complete=False dan `oldest` menunjukkan sampai mana.
    tick(n_pesan, tertua) dipanggil tiap putaran. Mengembalikan dict: entries, reason, complete, seen, order, + hitungan + progress."""
    log = log or (lambda m: None)
    sc = Scanner(page, rng, stop=stop, log=log, hint=hint, max_seconds=max_seconds, settle=settle,
                 recover_waits=recover_waits, today=today)
    sc.on_wait = on_wait
    sc.start()
    while not sc.finished:
        sc.step()
        if tick:
            tick(len(sc.seen.m), sc.seen.oldest())
    try:
        page.evaluate(JS_SCROLL, "bottom")                    # kembalikan tampilan ke pesan terbaru
    except Exception:
        pass
    seen = sc.seen
    entries, st = entries_from(seen, rng)
    log("scan: %d pesan terbaca, %d terbukti jamnya, %d resi" % (len(seen.m), seen.stamped(), len(entries)))
    res = dict(entries=entries, reason=sc.reason, complete=sc.complete, seen=len(seen.m), stamped=seen.stamped(),
               order=sc.rd.order(), steps=sc.steps, secs=round(time.time() - sc.t0, 1), progress=sc.progress())
    res.update(st)
    return res


# ------------------------------------------------------------------ bukti bacaan dan penyimpanan
def _fmt_dt(d):
    return d.strftime("%d-%m %H:%M") if d else "-"


def verdict(prog, rng, tr=None):
    """Kalimat pendek yang jujur tentang sampai mana bacaan TERBUKTI (dari progress() Scanner / hasil scan())."""
    import i18n
    tr = tr or i18n.t
    old, start = prog.get("oldest"), rng.start.strftime("%d-%m %H:%M")
    if prog.get("reason") == STOP and not prog.get("complete"):
        out = tr("m4w_v_stop", _fmt_dt(old), start)
    elif prog.get("complete"):
        out = tr("m4w_v_ok", _fmt_dt(old), start) if prog.get("proof") == "batas" else tr("m4w_v_all", _fmt_dt(old))
    elif prog.get("unlinked"):
        out = tr("m4w_v_gap", prog["unlinked"], _fmt_dt(old), start)
    elif prog.get("proof") == "atas" or prog.get("reason") == TOP:
        out = tr("m4w_v_top", _fmt_dt(old), start)
    else:
        out = tr("m4w_v_stop", _fmt_dt(old), start)
    if prog.get("bad_order"):
        out += " " + tr("m4w_v_order", prog["bad_order"])
    return out


def ensure_store(db):
    if getattr(db, "_m4_wa_ok", False):
        return
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS m4_wa_baca(
            id INTEGER PRIMARY KEY AUTOINCREMENT, kapan TEXT, mode TEXT, rentang_awal TEXT, rentang_akhir TEXT,
            tertua TEXT, terbaru TEXT, bukti TEXT, lengkap INTEGER, alasan TEXT, pesan INTEGER, terbukti INTEGER,
            hanya_tampak INTEGER, celah INTEGER, janggal INTEGER, resi INTEGER)""")
        db.c.execute("CREATE TABLE IF NOT EXISTS m4_wa_hasil(resi TEXT PRIMARY KEY, kapan TEXT, state TEXT)")
        db.c.commit()
    try:
        db._m4_wa_ok = True
    except AttributeError:
        pass


def _iso(d):
    return d.strftime("%Y-%m-%d %H:%M") if d else ""


def _from_iso(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None
    except ValueError:
        return None


def save_scan(db, rng, prog, mode, n_resi):
    """Catat satu bacaan (TITIK bacaan): rentang, tertua/terbaru yang terbukti, bukti, lengkap atau tidak, hitungan.
    Tidak menyimpan isi chat, nomor HP, atau nama."""
    ensure_store(db)
    with db.lock:
        db.c.execute("""INSERT INTO m4_wa_baca(kapan,mode,rentang_awal,rentang_akhir,tertua,terbaru,bukti,lengkap,alasan,pesan,
            terbukti,hanya_tampak,celah,janggal,resi) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), mode, _iso(rng.start), _iso(rng.end), _iso(prog.get("oldest")),
                      _iso(prog.get("newest")), prog.get("proof") or "", 1 if prog.get("complete") else 0, prog.get("reason") or "",
                      int(prog.get("total") or 0), int(prog.get("proven") or 0), int(prog.get("visible_only") or 0),
                      int(prog.get("gaps") or 0), int(prog.get("bad_order") or 0), int(n_resi)))
        db.c.commit()


def last_scan(db):
    """Titik bacaan terakhir (dict) atau None."""
    ensure_store(db)
    with db.lock:
        r = db.c.execute("""SELECT kapan,mode,rentang_awal,rentang_akhir,tertua,terbaru,bukti,lengkap,alasan,pesan,terbukti,celah,resi
            FROM m4_wa_baca ORDER BY id DESC LIMIT 1""").fetchone()
    if not r:
        return None
    return dict(kapan=r[0], mode=r[1], start=_from_iso(r[2]), end=_from_iso(r[3]), oldest=_from_iso(r[4]), newest=_from_iso(r[5]),
                proof=r[6], complete=bool(r[7]), reason=r[8], total=r[9], proven=r[10], gaps=r[11], resi=r[12])


def save_rows(db, rows):
    """Simpan daftar hasil Semi Otomatis (resi, jam pesan, keadaan) supaya tidak hilang saat aplikasi ditutup."""
    ensure_store(db)
    with db.lock:
        db.c.execute("DELETE FROM m4_wa_hasil")
        db.c.executemany("INSERT OR REPLACE INTO m4_wa_hasil(resi,kapan,state) VALUES(?,?,?)",
                         [(e["resi"], e["when"].strftime("%Y-%m-%d %H:%M"), e["state"]) for e in rows if e.get("resi")])
        db.c.commit()


def load_rows(db):
    ensure_store(db)
    with db.lock:
        rs = db.c.execute("SELECT resi,kapan,state FROM m4_wa_hasil ORDER BY kapan DESC, resi").fetchall()
    out = []
    for resi, k, st in rs:
        d = _from_iso(k)
        if d is not None:
            out.append({"resi": resi, "when": d, "state": st if st in (S_NEW, S_DONE, S_IN_LIST) else S_NEW})
    return out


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
        self.check_new = []              # pesan foto baru tanpa resi di caption (ditandai Perlu Pemeriksaan)

    def take_check(self):
        out, self.check_new = self.check_new, []
        return out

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
            elif rec["photo"]:
                d = self.seen.when(rec) or dt.datetime.now()
                self.check_new.append({"resi": "", "when": d, "id": mid, "check": True})
        return out


# ------------------------------------------------------------------ pintu masuk (membuka sambungan ke Chrome WhatsApp)
def _attach_page(p, log):
    import wa_pod
    browser, page = wa_pod.attach(p, log)
    return browser, page


def scan_job(rng, stop, log=None, tick=None, on_wait=None):
    """Dijalankan di utas sendiri: sambung ke Chrome WhatsApp (CDP), baca grup yang terbuka, putuskan sambungan."""
    from playwright.sync_api import sync_playwright
    log = log or (lambda m: None)
    with sync_playwright() as p:
        browser, page = _attach_page(p, log)
        try:
            return scan(page, rng, stop, log, tick, on_wait=on_wait)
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

    RECOVER_WAITS = (5, 10, 20, 30, 45, 60, 60, 70)      # detik; pemulihan bertahap bila WhatsApp berhenti memuat pesan lama (total 5 menit)

    def __init__(self, page, rng, stop=None, log=None, hint=None, max_seconds=6 * 3600, settle=1.1, min_reads=3,
                 recover_waits=None, today=None):
        self.page, self.rng, self.stop = page, rng, stop
        self.recover_waits = tuple(self.RECOVER_WAITS if recover_waits is None else recover_waits)
        self.stage = 0                  # tahap pemulihan yang sudah dijalani (0 = belum macet)
        self.log = log or (lambda m: None)
        self.rd = StampReader(hint or StampReader.hint_from_language(_lang(page)))
        self.seen = _Seen(self.rd, today)
        self.max_seconds, self.settle, self.min_reads = max_seconds, settle, min_reads
        self.gaps = 0                   # celah antar gulir yang terdeteksi (layar baru tidak menyambung dengan layar sebelumnya)
        self.unlinked = 0               # celah yang TIDAK berhasil disambung lagi
        self.proof = ""                 # bukti selesai: batas (awal rentang terlewati) / semua_muat / atas (WhatsApp berhenti memuat) / ''
        self.on_wait = None             # fungsi(tahap, jumlah_tahap, sisa_detik, tertua) dipanggil tiap detik saat menunggu WhatsApp memuat
        self.nocap_done = set()         # pesan foto tanpa resi yang sudah dilaporkan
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
        ids = set()
        for r in rows:
            if r and r[0]:
                self.reads[r[0]] = self.reads.get(r[0], 0) + 1
                ids.add(r[0])
        self.last_ids = ids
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
            _trace("BERHENTI: batas waktu %d detik, tertua=%s" % (self.max_seconds, self.seen.oldest()))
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
            self.finished, self.complete, self.proof = True, self.unlinked == 0, "batas"
            _trace("SELESAI: pesan tertua %s sudah melewati awal rentang %s (celah belum tersambung=%d)" % (old, self.rng.start, self.unlinked))
            return
        before = set(getattr(self, "last_ids", ()))
        pos = self.page.evaluate(JS_SCROLL, "up")
        if pos is None:                                       # semua pesan sudah muat di layar
            self.finished, self.complete, self.proof = True, self.unlinked == 0, "semua_muat"
            _trace("SELESAI: semua pesan sudah muat di layar")
            return
        self.steps += 1
        n0 = len(self.seen.m)
        _sleep(0.12, self.stop)
        self._add(self.page.evaluate(JS_HARVEST) or [])
        self._link_check(before)
        try:
            _trace("putaran %d: gulir=%s tinggi=%s layar=%s pesan=%d tertua=%s tanpa_tambah=%d tahap=%d" % (
                self.steps, pos.get("top"), pos.get("h"), pos.get("c"), len(self.seen.m),
                self.seen.oldest().strftime("%d-%m %H:%M") if self.seen.oldest() else "-", self.no_growth, self.stage))
        except Exception:
            pass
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
                        self.finished, self.complete, self.reason, self.proof = True, False, TOP, "atas"
                        _trace("BERHENTI (belum sampai awal rentang %s): WhatsApp tidak memuat pesan lama; tertua=%s" % (self.rng.start, self.seen.oldest()))
                        return
            else:
                self.no_growth, self.stage = 0, 0
        else:
            self.no_growth = 0

    def _link_check(self, before):
        """Layar sesudah menggulir harus menyambung dengan layar sebelumnya (ada pesan yang sama). Bila tidak, ada celah:
        geser sedikit ke bawah untuk menyambung lagi; bila tetap tidak menyambung, hitung sebagai celah yang belum tersambung."""
        now = set(getattr(self, "last_ids", ()))
        if not before or not now or not before.isdisjoint(now):
            return
        self.gaps += 1
        try:
            self.page.evaluate(JS_SCROLL, "down")
            _sleep(0.15, self.stop)
            self._add(self.page.evaluate(JS_HARVEST) or [])
        except Exception:
            pass
        if before.isdisjoint(set(getattr(self, "last_ids", ()))):
            self.unlinked += 1

    def progress(self):
        """Ringkasan bukti bacaan: tertua/terbaru yang TERBUKTI waktunya, jumlah pesan, celah, urutan janggal, bukti selesai."""
        s = self.seen
        return dict(oldest=s.oldest(), newest=s.newest(), total=len(s.m), proven=s.stamped(), visible_only=s.visible_only(),
                    gaps=self.gaps, unlinked=self.unlinked, bad_order=len(s.bad_order), proof=self.proof,
                    complete=self.complete, reason=self.reason)

    def _nudge(self, strong=False):
        """Memancing WhatsApp memuat pesan lama seperti pengguna sungguhan: gulir RODA MOUSE di atas daftar pesan (tidak
        mengklik dan tidak mengetik apa pun). Bila `strong`, jendela WhatsApp dibawa ke depan dulu (tab yang tertutup/terlindung
        jendela lain bisa membuat WhatsApp berhenti memuat)."""
        try:
            if strong:
                self.page.bring_to_front()
            box = self.page.locator("#main").first.bounding_box(timeout=1500)
            if box:
                self.page.mouse.move(box["x"] + box["width"] * 0.55, box["y"] + box["height"] * 0.5)
                self.page.mouse.wheel(0, -700)
        except Exception:
            pass

    def _recover_stage(self):
        """Satu tahap pemulihan (satu panggilan step = satu tahap, jadi unduhan dan tombol Hentikan tetap berjalan):
        geser sedikit ke bawah lalu ke atas, gulir roda mouse (tahap 3 dan 6 juga membawa WhatsApp ke depan), lalu tunggu
        `recover_waits[stage]` detik sambil melaporkan sisa waktu tiap detik (`on_wait`) supaya layar tidak terlihat beku.
        True = pesan bertambah; False = belum, tahap berikutnya menyusul; None = tahap habis. Hanya MEMBACA dan
        menggulir; tidak pernah mengetik atau mengklik di kolom pesan."""
        if self.stage >= len(self.recover_waits):
            _trace("PEMULIHAN HABIS: WhatsApp tidak memuat pesan lama, tertua=%s" % self.seen.oldest())
            return None
        wait = self.recover_waits[self.stage]
        self.stage += 1
        n0 = len(self.seen.m)
        total = len(self.recover_waits)
        _trace("tunggu tahap %d/%d selama %d detik (pesan=%d, tertua=%s)" % (self.stage, total, wait, n0, self.seen.oldest()))
        try:
            self.page.evaluate(JS_SCROLL, "down")
            _sleep(min(0.4, wait), self.stop)
            self.page.evaluate(JS_SCROLL, "up")
        except Exception:
            pass
        self._nudge(strong=self.stage in (3, 6))
        end = time.time() + wait
        last_cb = 0.0
        while time.time() < end and not (self.stop is not None and self.stop.is_set()):
            time.sleep(min(0.3, max(0.01, wait / 5)))
            try:
                self._add(self.page.evaluate(JS_HARVEST) or [])
            except Exception:
                pass
            if len(self.seen.m) > n0:
                _trace("tahap %d: pesan bertambah (%d -> %d)" % (self.stage, n0, len(self.seen.m)))
                return True
            now = time.time()
            if self.on_wait is not None and now - last_cb >= 1.0:
                last_cb = now
                try:
                    o = self.seen.oldest()
                    self.on_wait(self.stage, total, max(0, int(end - now)), o.strftime("%d-%m %H:%M") if o else "-")
                except Exception:
                    pass
        _trace("tahap %d selesai: pesan tidak bertambah" % self.stage)
        return False

    def take_check(self):
        """Pesan FOTO di dalam rentang yang TIDAK punya resi di caption (atau caption gagal terbaca): satu kali per pesan,
        ditandai Perlu Pemeriksaan. Resi tidak pernah ditebak."""
        out = []
        for mid, rec in self.seen.m.items():
            if mid in self.nocap_done or not rec["photo"] or rec["resis"]:
                continue
            d = self.seen.when(rec)
            if d is None or not self.rng.has(d):
                continue
            if not self.finished and self.reads.get(mid, 0) < self.min_reads:
                continue
            self.nocap_done.add(mid)
            out.append({"resi": "", "when": d, "id": mid, "check": True})
        out.sort(key=lambda x: x["when"], reverse=self.rng.newest_first)
        return out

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
