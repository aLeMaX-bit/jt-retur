"""Bot Download POD: unduh foto bukti dari grup WhatsApp Web, simpan sebagai <RESI>.jpg.

Alur (meniru cara manual admin):
  admin membuka WhatsApp Web + grup -> bot membuka panel "Cari Pesan" (kaca pembesar) bila belum terbuka
  -> menempel resi satu per satu -> klik hasil -> foto diunduh -> disimpan dengan nama resi.
Resi tidak ada ("Pesan tidak ditemukan") dilewati.

ATURAN KESELAMATAN: bot TIDAK PERNAH mengetik atau menekan Enter di kolom pesan.
Mengetik hanya setelah fokus terbukti berada di kolom pencarian (bukan kolom pesan). Tanpa tombol Enter.
"""
import base64
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import core
import resi as R

CHROME_PROFILE = Path(core.DATA_DIR) / "chrome-wa"
TRACE = Path(core.DATA_DIR) / "pod_trace.txt"
DIAG = Path(core.DATA_DIR) / "pod_diagnosa.json"
MIN_BYTES = 20_000

ST_TODO = "BELUM DIPROSES"
ST_OK = "DIUNDUH"
ST_EXIST = "SUDAH ADA"
ST_NOTFOUND = "PESAN TIDAK DITEMUKAN"
ST_FAIL = "GAGAL UNDUH"
ST_BAD = "RESI TIDAK VALID"
ST_DUP = "DUPLIKAT"
ST_STOP = "BERHENTI"

# ------------------------------------------------------------------ JavaScript
_COMPOSER_RE = r"/ketik pesan|type a message|tulis pesan/i"

JS_FIND_SEARCH = """() => {
  document.querySelectorAll('[data-pod-search]').forEach(e => e.removeAttribute('data-pod-search'));
  const comp = %s;
  const txt = e => [e.getAttribute('placeholder'), e.getAttribute('aria-label'), e.getAttribute('aria-placeholder'),
     e.getAttribute('data-placeholder'), e.parentElement ? e.parentElement.innerText.slice(0, 40) : ''].join(' ');
  const cands = [...document.querySelectorAll('input:not([type="file"]):not([type="hidden"]), [contenteditable="true"], [role="textbox"]')]
    .filter(e => e.offsetParent !== null && !e.closest('#side') && !e.closest('#pane-side') && !e.closest('footer'));
  for (const e of cands) {
    const t = txt(e);
    if (comp.test(t)) continue;                       // kolom pesan: terlarang
    if (!/\\bcari\\b|search/i.test(t)) continue;      // harus jelas kolom pencarian
    e.setAttribute('data-pod-search', '1');
    return true;
  }
  return false;
}""" % _COMPOSER_RE

# Fokus harus di kolom pencarian yang sudah ditandai, bukan kolom pesan.
JS_FOCUS_OK = """() => {
  const a = document.activeElement;
  if (!a || a.getAttribute('data-pod-search') !== '1') return false;
  if (a.closest('footer')) return false;
  const t = (a.parentElement ? a.parentElement.innerText : '') + ' ' + (a.getAttribute('aria-placeholder') || '');
  return !%s.test(t);
}""" % _COMPOSER_RE

JS_MAGNIFIER = """() => {
  document.querySelectorAll('[data-pod-mag]').forEach(e => e.removeAttribute('data-pod-mag'));
  const heads = [...document.querySelectorAll('header')]
    .filter(h => h.offsetParent !== null && !h.closest('#side') && !h.closest('#pane-side'));
  for (const h of heads) {
    for (const e of h.querySelectorAll('[data-icon], button, [role="button"]')) {
      const inner = e.querySelector('[data-icon]');
      const di = (e.getAttribute('data-icon') || '') + ' ' + (inner ? inner.getAttribute('data-icon') : '');
      const al = e.getAttribute('aria-label') || '';
      if (/search/i.test(di) || /^(cari|search)/i.test(al)) {
        const t = e.closest('button, [role="button"]') || e;
        t.setAttribute('data-pod-mag', '1');
        return true;
      }
    }
  }
  return false;
}"""

JS_PANEL = """resi => {
  const inp = document.querySelector('[data-pod-search="1"]');
  if (!inp) return {err: 'noinput'};
  let root = inp;
  for (let e = inp.parentElement; e; e = e.parentElement) {
    if (e.offsetHeight >= window.innerHeight * 0.6 && e.id !== 'app') { root = e; break; }
  }
  const text = root.innerText || '';
  document.querySelectorAll('[data-pod-hit]').forEach(e => e.removeAttribute('data-pod-hit'));
  const hits = [...root.querySelectorAll('*')].filter(n => n.children.length === 0 &&
    (n.textContent || '').toUpperCase().includes(resi) && !n.closest('[contenteditable="true"]') &&
    !['INPUT', 'SCRIPT', 'STYLE'].includes(n.tagName) && !n.closest('#main') && !n.closest('footer'));
  hits.forEach((n, i) => n.setAttribute('data-pod-hit', String(i)));
  return {notfound: /pesan tidak ditemukan|no messages? found|tidak ada pesan/i.test(text),
          loading: /mencari pesan|searching/i.test(text), hits: hits.length};
}"""

JS_MSG_IDS = """resi => [...document.querySelectorAll('#main div[data-id]')]
  .filter(e => (e.innerText || '').toUpperCase().includes(resi)).map(e => e.getAttribute('data-id'))"""

# Gambar utama (terbesar, bukan emoji/avatar) dalam 1 pesan. null = bukan foto.
JS_MEDIA = """el => {
  el.querySelectorAll('[data-wa-media]').forEach(i => i.removeAttribute('data-wa-media'));
  let best = null, area = 0;
  for (const i of el.querySelectorAll('img')) {
    if (i.hasAttribute('data-plain-text') || i.classList.contains('emoji')) continue;
    const a = i.offsetWidth * i.offsetHeight;
    if (a > area) { area = a; best = i; }
  }
  if (!best || area < 120 * 120) return null;
  best.setAttribute('data-wa-media', '1');
  // buram = ada filter blur pada gambar/pembungkusnya
  let blur = false;
  for (let n = best; n && n !== el; n = n.parentElement) {
    if (/blur/i.test(getComputedStyle(n).filter || '')) { blur = true; break; }
  }
  const src = best.src || '';
  const kind = src.startsWith('blob:') ? 'blob' : (src.startsWith('data:') ? 'data' : 'other');
  const dl = !!el.querySelector('[data-icon="media-download"], [data-icon^="download"]');
  return { loaded: kind === 'blob' && !blur, kind: kind, blur: blur, dl: dl,
           w: best.naturalWidth, h: best.naturalHeight, area: Math.round(area) };
}"""

JS_DL_ITEM = """() => {
  document.querySelectorAll('[data-pod-dl]').forEach(e => e.removeAttribute('data-pod-dl'));
  const items = [...document.querySelectorAll('[role="menuitem"], li, div[role="button"], button, span')]
    .filter(e => e.offsetParent !== null && /^(unduh|download)$/i.test((e.innerText || '').trim()) && e.children.length <= 2);
  if (!items.length) return false;
  const t = items[0].closest('[role="menuitem"], li, button, [role="button"]') || items[0];
  t.setAttribute('data-pod-dl', '1');
  return true;
}"""

JS_MAXW = """() => Math.max(0, ...[...document.querySelectorAll('img[src^="blob:"]')]
  .map(i => i.complete ? i.naturalWidth : 0))"""

JS_BLOB = """async () => {
  const imgs = [...document.querySelectorAll('img[src^="blob:"]')].sort((a, b) => b.naturalWidth - a.naturalWidth);
  if (!imgs.length) return null;
  const blob = await (await fetch(imgs[0].src)).blob();
  return await new Promise(r => { const f = new FileReader(); f.onload = () => r(String(f.result).split(',')[1]); f.readAsDataURL(blob); });
}"""

JS_HEADER_TITLE = """() => {
  const h = [...document.querySelectorAll('#main header, header')].find(x => x.offsetParent !== null && !x.closest('#side'));
  if (!h) return '';
  const t = h.querySelector('[title]');
  if (t && t.getAttribute('title')) return t.getAttribute('title');
  return ((h.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean)[0]) || '';
}"""

# Diagnosa struktur (tanpa isi chat: huruf -> x, angka -> 9)
JS_DIAG = """() => {
  const mask = s => String(s).replace(/[A-Za-z]/g, 'x').replace(/[0-9]/g, '9').slice(0, 60);
  const okAttr = (n, v) => ['role','data-icon','data-testid','tabindex','contenteditable','id','type','data-tab'].includes(n) ||
    (n === 'aria-label' && v.length <= 30 && !/[0-9]/.test(v));
  const attrs = el => { const o = {}; for (const a of el.attributes || []) {
      if (okAttr(a.name, a.value)) o[a.name] = a.value;
      else if (a.name.startsWith('data-') || a.name === 'aria-label' || a.name === 'placeholder') o[a.name] = mask(a.value); }
    return o; };
  const sk = (el, d) => { if (!el || d > 5) return null;
    return {t: el.tagName.toLowerCase(), a: attrs(el), n: el.children.length,
            k: [...el.children].slice(0, 4).map(c => sk(c, d + 1)).filter(Boolean)}; };
  const q = (r, s) => r ? r.querySelectorAll(s).length : -1;
  const m = document.querySelector('#main');
  const heads = [...document.querySelectorAll('header')].filter(h => !h.closest('#side'));
  return {
    has_main: !!m, has_side: !!document.querySelector('#side'),
    counts_main: {'div[data-id]': q(m, 'div[data-id]'), 'img': q(m, 'img'), 'img[blob]': q(m, 'img[src^="blob:"]'),
                  'footer': q(m, 'footer'), 'header': q(m, 'header')},
    icons_header: heads.map(h => [...new Set([...h.querySelectorAll('[data-icon]')].map(e => e.getAttribute('data-icon')))]),
    buttons_header: heads.map(h => [...h.querySelectorAll('button, [role="button"]')].map(e => attrs(e))).slice(0, 1),
    inputs: [...document.querySelectorAll('input, [contenteditable="true"], [role="textbox"]')]
      .map(e => ({t: e.tagName.toLowerCase(), a: attrs(e), in_footer: !!e.closest('footer'), in_side: !!e.closest('#side'),
                  in_main: !!e.closest('#main'), ph: mask((e.getAttribute('placeholder') || '') + '|' + (e.parentElement ? e.parentElement.innerText.slice(0, 20) : ''))})).slice(0, 8),
    skeleton_header: heads[0] ? sk(heads[0], 0) : null
  };
}"""


# ---------------------------------------------------------------- DB + rencana
def init_db(db):
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS pod(
            resi TEXT PRIMARY KEY, urut INTEGER, status TEXT, note TEXT, path TEXT, updated TEXT)""")
        db.c.commit()


def db_set(db, resi, urut, status, note="", path=""):
    with db.lock:
        db.c.execute("""INSERT INTO pod(resi,urut,status,note,path,updated) VALUES(?,?,?,?,?,?)
            ON CONFLICT(resi) DO UPDATE SET urut=excluded.urut, status=excluded.status, note=excluded.note,
            path=excluded.path, updated=excluded.updated""",
                       (resi, urut, status, note, path, dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        db.c.commit()


def photo_file(folder, resi):
    """File foto yang sudah ada untuk resi ini (.jpg dulu, lalu .jpeg), atau None."""
    for ext in (".jpg", ".jpeg"):
        p = Path(folder) / (resi + ext)
        if p.exists() and p.stat().st_size > 0:
            return p
    return None


def build_plan(rows, folder):
    """rows dari resi.read_pod_excel -> daftar item dengan status awal."""
    items = []
    for i, r in enumerate(rows, 1):
        st, note = ST_TODO, ""
        if not r["valid"]:
            st, note = ST_BAD, "%s (dibaca: '%s')" % (r.get("why") or "Nomor resi salah", r["raw"])
        elif r["dup"]:
            st, note = ST_DUP, "Resi ganda di Excel"
        elif folder and photo_file(folder, r["resi"]):
            st, note = ST_EXIST, "Foto sudah ada di folder, dilewati"
        items.append({"urut": i, "resi": r["resi"], "status": st, "note": note})
    return items


def export_report(items, out_dir):
    from openpyxl import Workbook
    wb = Workbook()
    s = wb.active
    s.title = "Ringkasan"
    cnt = lambda st: sum(1 for x in items if x["status"] == st)
    for line in [("Total resi", len(items)), ("Diunduh", cnt(ST_OK)), ("Sudah ada", cnt(ST_EXIST)),
                 ("Pesan tidak ditemukan", cnt(ST_NOTFOUND)), ("Gagal unduh", cnt(ST_FAIL)),
                 ("Resi tidak valid", cnt(ST_BAD)), ("Duplikat", cnt(ST_DUP)), ("Belum diproses", cnt(ST_TODO))]:
        s.append(line)
    d = wb.create_sheet("Detail Resi")
    d.append(["No", "Resi", "Status", "Keterangan"])
    for x in items:
        d.append([x["urut"], x["resi"], x["status"], x["note"]])
    path = os.path.join(out_dir, "LAPORAN_POD_%s.xlsx" % dt.date.today().strftime("%Y-%m-%d"))
    wb.save(path)
    return path


# ------------------------------------------------------------- Chrome / browser
def find_chrome():
    cands = []
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        root = os.environ.get(env)
        if root:
            cands.append(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        root = os.environ.get(env)
        if root:
            cands.append(Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    for c in cands:
        if c.exists():
            return str(c)
    return shutil.which("chrome") or shutil.which("msedge")


PORT_FILE = CHROME_PROFILE / "dadju_port.txt"


def current_port():
    """Port debug Chrome WhatsApp milik aplikasi ini (dipilih acak saat dibuka, disimpan di profilnya),
    supaya tidak bentrok dengan Chrome lain yang memakai port tetap seperti 9222."""
    try:
        return int(PORT_FILE.read_text().strip())
    except Exception:
        return None


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_open(port=None):
    port = port or current_port()
    if not port:
        return False
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def open_chrome_wa(log):
    """Buka Chrome khusus WhatsApp (profil terpisah + port debug). Login WhatsApp cukup sekali."""
    if port_open():
        log("Chrome WhatsApp sudah terbuka.")
        return True
    exe = find_chrome()
    if not exe:
        log("Chrome/Edge tidak ditemukan di komputer ini.")
        return False
    CHROME_PROFILE.mkdir(parents=True, exist_ok=True)
    port = free_port()
    PORT_FILE.write_text(str(port))
    args = [exe, "--remote-debugging-port=%d" % port, "--remote-debugging-address=127.0.0.1",
            "--user-data-dir=%s" % CHROME_PROFILE,
            "--no-first-run", "--no-default-browser-check",
            "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-features=CalculateNativeWinOcclusion", "https://web.whatsapp.com"]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200
    subprocess.Popen(args, **kw)
    for _ in range(24):
        time.sleep(0.5)
        if port_open():
            return True
    log("Chrome terbuka tapi port debug belum aktif. Tutup semua jendela Chrome khusus itu lalu coba lagi.")
    return False


def attach(p, log):
    """Sambung ke tab WhatsApp yang sudah terbuka. Return (browser, page)."""
    if not port_open():
        raise RuntimeError("Chrome WhatsApp belum terbuka. Klik 'Buka Chrome WhatsApp', login, buka grup POD.")
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:%d" % current_port())
    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
    pages = [pg for pg in ctx.pages if "web.whatsapp.com" in pg.url]
    if not pages:
        raise RuntimeError("Tab WhatsApp Web tidak ditemukan di Chrome khusus itu.")
    page = pages[0]
    for pg in pages:
        try:
            if pg.evaluate("() => !!document.querySelector('#pane-side')"):
                page = pg
                break
        except Exception:
            pass
    page.bring_to_front()
    return browser, page


def trace(msg):
    try:
        with open(TRACE, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (dt.datetime.now().strftime("%d/%m %H:%M:%S"), msg))
    except Exception:
        pass


def norm_name(s):
    """Samakan nama grup (spasi, huruf besar/kecil, angka 0 vs huruf O)."""
    return re.sub(r"\s+", " ", s or "").strip().lower().replace("0", "o")


class Stopped(Exception):
    pass


# ------------------------------------------------------------------------ Bot
class PodBot:
    def __init__(self, page, folder, log, stop, jeda=3.0, group="", on_group=None):
        self.page, self.folder, self.log, self.stop = page, Path(folder), log, stop
        self.jeda = jeda
        self.group, self.on_group = group, on_group
        self.saved = 0

    def sleep(self, sec):
        end = time.time() + sec
        while time.time() < end:
            if self.stop.is_set():
                raise Stopped()
            time.sleep(0.15)

    # ---- pemeriksaan halaman ------------------------------------------------
    def group_title(self):
        try:
            return (self.page.evaluate(JS_HEADER_TITLE) or "").strip()
        except Exception:
            return ""

    def close_wa_popup(self):
        """Tutup popup pemberitahuan WhatsApp yang jelas aman (tombol Nanti/Tutup/Mengerti). Tidak menyentuh
        kolom ketik, dan tidak menekan tombol lain. Isi popup tidak dicatat."""
        try:
            lab = self.page.evaluate(JS_WA_POPUP)
        except Exception:
            return False
        if lab:
            self.log("Popup WhatsApp ditutup (tombol '%s')." % lab)
            trace("popup WA ditutup tombol=%s" % lab)
            try:
                self.sleep(0.5)
            except Stopped:
                raise
            return True
        return False

    def check_group_open(self):
        if not self.page.locator("#main").count():
            raise RuntimeError("Grup belum terbuka. Buka grup POD di WhatsApp Web dulu, lalu coba lagi.")

    def search_ready(self):
        try:
            return bool(self.page.evaluate(JS_FIND_SEARCH))
        except Exception:
            return False

    def ensure_search(self):
        """Pastikan panel 'Cari Pesan' terbuka dan kolom pencarian teridentifikasi aman."""
        if self.search_ready():
            return
        self.log("Panel Cari Pesan belum terbuka, membukanya lewat kaca pembesar...")
        opened = False
        try:
            if self.page.evaluate(JS_MAGNIFIER):
                self.page.locator('[data-pod-mag="1"]').first.click(timeout=4000)
                opened = True
        except Exception:
            pass
        if not opened:  # pintasan WhatsApp untuk 'cari di chat'
            self.page.keyboard.press("Control+Alt+Shift+F")
        for _ in range(16):
            self.sleep(0.25)
            if self.search_ready():
                return
        self.log("Bot tidak bisa membuka kaca pembesar sendiri. Klik kaca pembesar di grup secara manual; "
                 "bot menunggu sampai 60 detik...")
        for _ in range(240):
            self.sleep(0.25)
            if self.search_ready():
                return
        raise RuntimeError("Kolom pencarian tidak ditemukan. Tekan 'Simpan Diagnosa' lalu kirim hasilnya.")

    # ---- mencari satu resi ----------------------------------------------------
    def type_resi(self, resi):
        page = self.page
        if not self.search_ready():
            self.ensure_search()
        box = page.locator('[data-pod-search="1"]').first
        box.click(timeout=4000)  # klik hanya di kolom yang sudah terbukti kolom pencarian
        if not page.evaluate(JS_FOCUS_OK):
            raise RuntimeError("Fokus bukan di kolom pencarian; dihentikan demi keamanan (tidak mengetik).")
        page.keyboard.press("Control+A")
        page.keyboard.type(resi, delay=25)  # TANPA Enter: hasil muncul otomatis

    def wait_results(self, resi, secs=9):
        """Return ('found', jumlah) / ('notfound', 0) / ('timeout', 0)."""
        last = None
        for _ in range(int(secs / 0.4)):
            self.sleep(0.4)
            st = self.page.evaluate(JS_PANEL, resi)
            last = st
            if st.get("err"):
                return "timeout", 0
            if st["hits"] > 0 and not st["loading"]:
                return "found", st["hits"]
            if st["notfound"]:
                return "notfound", 0
        if last and last.get("hits"):
            return "found", last["hits"]
        return "timeout", 0

    # ---- unduh --------------------------------------------------------------
    def wait_media(self, msg, resi="", secs=12):
        """Cek foto di pesan. Dari trace nyata: foto yang terdeteksi 'buram' (thumbnail data:) tetap bisa
        diunduh langsung lewat menu Unduh, jadi JANGAN menunggu lama. Menunggu hanya sebentar (1,5 dtk),
        atau sampai 6 dtk bila ada ikon unduh yang baru saja diklik."""
        clicked = False
        info = None
        limit = None
        i = 0
        while True:
            info = msg.evaluate(JS_MEDIA)
            if info is None:
                return None
            if i == 0:
                trace("%s foto: %s buram=%s jenis=%s ukuran=%sx%s ikon_unduh=%s" % (
                    resi, "JELAS" if info["loaded"] else "BURAM", info["blur"], info["kind"],
                    info["w"], info["h"], info["dl"]))
                limit = 12 if info["dl"] else 3  # jumlah putaran 0,5 dtk
            if info["loaded"]:
                if i > 0:
                    trace("%s foto menjadi jelas setelah %.1f dtk" % (resi, i * 0.5))
                return info
            if info["dl"] and not clicked and i >= 1:  # minta WhatsApp mengunduhnya
                clicked = True
                try:
                    msg.locator('[data-icon="media-download"], [data-icon^="download"]').first.click(timeout=3000)
                    trace("%s klik ikon unduh pada pesan" % resi)
                except Exception as e:
                    trace("%s klik ikon unduh gagal: %s" % (resi, str(e)[:60]))
            i += 1
            if i >= limit:
                break
            self.sleep(0.5)
        trace("%s foto belum jelas setelah %.1f dtk, langsung coba unduh" % (resi, i * 0.5))
        return info

    def _save_download(self, trigger, tmp):
        with self.page.expect_download(timeout=15000) as d:
            trigger()
        d.value.save_as(str(tmp))

    def fetch_image(self, msg, tmp, resi):
        """Coba 3 cara: menu klik kanan 'Unduh', tombol unduh di penampil, lalu salin blob gambar.
        Catatan: tombol Esc di WhatsApp Web menutup chat, jadi hanya ditekan bila ada menu/penampil yang terbuka."""
        page = self.page
        # 1) klik kanan pada foto -> Unduh
        menu_open = False
        try:
            msg.locator('img[data-wa-media="1"]').first.click(button="right", timeout=4000)
            menu_open = True
            self.sleep(0.5)
            if page.evaluate(JS_DL_ITEM):
                self._save_download(lambda: page.locator('[data-pod-dl="1"]').first.click(timeout=4000), tmp)
                menu_open = False  # menu menutup sendiri setelah item dipilih
                if tmp.exists() and tmp.stat().st_size >= MIN_BYTES:
                    trace("%s cara=menu_klik_kanan ok" % resi)
                    return True
                tmp.unlink(missing_ok=True)
        except Stopped:
            raise
        except Exception as e:
            trace("%s menu_klik_kanan gagal: %s" % (resi, str(e)[:80]))
        if menu_open:
            page.keyboard.press("Escape")  # hanya menutup menu yang kita buka
            self.sleep(0.4)
        # 2) buka penampil foto -> tombol unduh, 3) salin blob (hanya bila penampil benar-benar terbuka)
        viewer = False
        try:
            info = msg.evaluate(JS_MEDIA)
            thumb = info["w"] if info else 0
            msg.locator('img[data-wa-media="1"]').first.click(timeout=4000)
            for _ in range(16):
                if page.evaluate(JS_MAXW) > thumb:
                    break
                self.sleep(0.5)
            self.sleep(0.8)
            viewer = page.evaluate(JS_MAXW) > thumb or page.locator('[data-icon^="download"]').count() > 0
            if viewer:
                try:
                    btn = page.locator('[data-icon^="download"]').first
                    btn.wait_for(timeout=6000)
                    self._save_download(lambda: btn.click(), tmp)
                    if tmp.exists() and tmp.stat().st_size >= MIN_BYTES:
                        trace("%s cara=penampil_unduh ok" % resi)
                        return True
                    tmp.unlink(missing_ok=True)
                except Stopped:
                    raise
                except Exception:
                    pass
                b64 = page.evaluate(JS_BLOB)
                if b64:
                    tmp.write_bytes(base64.b64decode(b64))
                    if tmp.stat().st_size >= MIN_BYTES:
                        trace("%s cara=blob ok" % resi)
                        return True
                    tmp.unlink(missing_ok=True)
            else:
                trace("%s penampil foto tidak terbuka" % resi)
        except Stopped:
            raise
        except Exception as e:
            trace("%s penampil gagal: %s" % (resi, str(e)[:80]))
        finally:
            if viewer:
                page.keyboard.press("Escape")  # menutup penampil foto
                self.sleep(0.6)
        return False

    def save_for_caption(self, tmp, resi, caption_resis):
        """Simpan <resi>.jpg; salin untuk semua resi lain di caption yang filenya belum ada."""
        self.folder.mkdir(parents=True, exist_ok=True)
        targets = [resi] + [r for r in caption_resis if r != resi]
        first = None
        names = []
        for r in targets:
            dest = self.folder / (r + ".jpg")
            if photo_file(self.folder, r):
                continue
            if first is None:
                shutil.move(str(tmp), str(dest))
                first = dest
            else:
                shutil.copyfile(first, dest)
            names.append(r)
        tmp.unlink(missing_ok=True)
        return names

    def download_one(self, resi):
        """Return (status, note)."""
        page = self.page
        self.type_resi(resi)
        res, total = self.wait_results(resi)
        if res == "timeout":  # coba sekali lagi
            self.type_resi(resi)
            res, total = self.wait_results(resi)
        trace("%s hasil_pencarian=%s hits=%s" % (resi, res, total))
        if res == "notfound":
            return ST_NOTFOUND, "Pesan tidak ditemukan di grup"
        if res == "timeout":
            return ST_NOTFOUND, "Tidak ada hasil pencarian (cek koneksi/WhatsApp)"
        tmp = self.folder / (".pod_%s.part" % resi)
        self.folder.mkdir(parents=True, exist_ok=True)
        for k in range(min(total, 4)):
            st = page.evaluate(JS_PANEL, resi)
            if st.get("err") or st["hits"] <= k:
                break
            try:
                page.locator('[data-pod-hit="%d"]' % k).first.click(timeout=4000)
            except Exception:
                continue
            self.sleep(2.2)
            for mid in page.evaluate(JS_MSG_IDS, resi):
                msg = page.locator('#main div[data-id="%s"]' % mid).first
                if msg.evaluate(JS_MEDIA) is None:  # pesan teks, bukan foto
                    continue
                caption = R.find_all(msg.inner_text(timeout=3000))
                if resi not in caption:
                    continue
                if not self.wait_media(msg, resi):
                    trace("%s pesan bukan foto" % resi)
                    continue
                if self.fetch_image(msg, tmp, resi):
                    names = self.save_for_caption(tmp, resi, caption)
                    self.saved += len(names)
                    note = "Disimpan: " + ", ".join(names) if names else "Foto sudah ada"
                    return ST_OK, note
        tmp.unlink(missing_ok=True)
        return ST_FAIL, "Pesan ditemukan tetapi foto gagal diunduh (lihat pod_trace.txt)"

    # ---- seluruh daftar ---------------------------------------------------------
    def run(self, items, on_item):
        """items: dari build_plan. on_item(item) dipanggil tiap status berubah."""
        todo = [x for x in items if x["status"] == ST_TODO]
        self.log("Memproses %d resi..." % len(todo))
        self.check_group_open()
        cur = self.group_title()
        if self.group and cur and norm_name(self.group) != norm_name(cur):
            raise RuntimeError("Grup yang terbuka ('%s') berbeda dari grup sebelumnya ('%s'). Buka grup yang benar, "
                               "atau tekan 'Reset Grup' bila memang ingin mengganti." % (cur, self.group))
        if cur and not self.group and self.on_group:
            self.on_group(cur)
            self.log("Grup dikunci: %s" % cur)
        self.ensure_search()
        for n, it in enumerate(todo, 1):
            if self.stop.is_set():
                break
            if photo_file(self.folder, it["resi"]):  # bisa saja terisi dari salinan caption sebelumnya
                it["status"], it["note"] = ST_EXIST, "Foto sudah ada di folder, dilewati"
                on_item(it)
                continue
            self.log("[%d/%d] %s" % (n, len(todo), it["resi"]))
            self.close_wa_popup()
            try:
                it["status"], it["note"] = self.download_one(it["resi"])
            except Stopped:
                break
            except Exception as e:
                it["status"], it["note"] = ST_FAIL, str(e)[:160]
                trace("%s error: %s" % (it["resi"], str(e)[:160]))
                if "demi keamanan" in str(e):
                    on_item(it)
                    raise
            on_item(it)
            try:
                self.sleep(random.uniform(self.jeda * 0.7, self.jeda * 1.4))
            except Stopped:
                break
        self.log("Selesai. %d file disimpan di %s" % (self.saved, self.folder))


# ---------------------------------------------------------------- pintu masuk
def run_job(cfg, items, on_item, log, stop):
    """cfg: folder, jeda. Dijalankan di thread terpisah."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, page = attach(p, log)
        try:
            bot = PodBot(page, cfg["folder"], log, stop, cfg.get("jeda", 3.0), cfg.get("group", ""),
                         cfg.get("on_group"))
            bot.run(items, on_item)
        finally:
            try:
                browser.close()  # hanya memutus sambungan; Chrome tetap terbuka
            except Exception:
                pass


def check_job(log):
    """Periksa kesiapan WhatsApp Web tanpa mengunduh apa pun. Return dict."""
    from playwright.sync_api import sync_playwright
    res = {}
    with sync_playwright() as p:
        browser, page = attach(p, log)
        try:
            bot = PodBot(page, ".", log, __import__("threading").Event())
            res["Tab WhatsApp"] = "siap" if page.evaluate("() => !!document.querySelector('#pane-side')") else "belum login"
            res["Grup terbuka"] = "ya" if page.locator("#main").count() else "TIDAK"
            res["Nama grup"] = bot.group_title() or "(tidak terbaca)"
            res["Pesan terbaca"] = page.eval_on_selector_all("#main div[data-id]", "els => els.length")
            res["Kolom Cari Pesan"] = "terbuka" if bot.search_ready() else "belum terbuka"
            res["Kaca pembesar"] = "terdeteksi" if page.evaluate(JS_MAGNIFIER) else "tidak terdeteksi"
        finally:
            try:
                browser.close()
            except Exception:
                pass
    return res


JS_WA_POPUP = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 40 && r.height > 40 &&
      getComputedStyle(e).visibility !== 'hidden'; };
  const SAFE = /^(nanti|nanti saja|tutup|close|later|not now|mengerti|got it)$/i;
  const DANGER = /(hapus|delete|kirim|send|keluar|log ?out|blokir|block|laporkan|report|unduh|download|setuju|agree|terima|accept|lanjut|continue|^ya$|^yes$)/i;
  for (const d of document.querySelectorAll('[role=dialog], [data-animate-modal-popup]')) {
    if (!vis(d)) continue;
    if (d.querySelector('input, textarea, [contenteditable=true]')) continue;
    const bs = Array.from(d.querySelectorAll('button, [role=button]')).filter(b => { const r = b.getBoundingClientRect(); return r.width > 4 && r.height > 4; });
    const lab = b => ((b.innerText || b.getAttribute('aria-label') || '') + '').trim();
    if (bs.some(b => DANGER.test(lab(b)))) continue;
    const ok = bs.find(b => SAFE.test(lab(b)));
    if (ok) { const l = lab(ok); ok.click(); return l; }
  }
  return '';
}"""


JS_FOTO_DIAG = r"""() => {
  const mask = v => (v || '').replace(/[A-Za-z]/g, 'x').replace(/[0-9]/g, '9').slice(0, 40);
  const main = document.querySelector('#main');
  if (!main) return {error: 'tidak ada #main (grup belum dibuka)'};
  const vh = window.innerHeight, out = [];
  const msgs = Array.from(main.querySelectorAll('div[data-id]'));
  for (const m of msgs) {
    const r = m.getBoundingClientRect();
    if (r.bottom < 0 || r.top > vh) continue;                 // hanya yang terlihat di layar
    const imgs = Array.from(m.querySelectorAll('img')).filter(i => i.offsetWidth * i.offsetHeight >= 120 * 120);
    if (!imgs.length) continue;
    const nodes = []; let n = 0;
    const walk = (el, depth) => {
      if (n > 120 || depth > 16) return;
      n++;
      const cs = getComputedStyle(el), o = {t: el.tagName.toLowerCase(), d: depth};
      for (const a of ['data-icon','data-testid','role','aria-busy','aria-hidden','aria-valuenow','data-visualcompletion','loading','decoding'])
        if (el.hasAttribute(a)) o[a] = el.getAttribute(a);
      if (el.hasAttribute('aria-label')) o['aria-label'] = mask(el.getAttribute('aria-label'));
      if (el.className && typeof el.className === 'string') o.cls = el.className.slice(0, 80);
      if (cs.filter && cs.filter !== 'none') o.filter = cs.filter;
      if (cs.opacity !== '1') o.opacity = cs.opacity;
      if (cs.visibility !== 'visible') o.visibility = cs.visibility;
      if (cs.backgroundImage && cs.backgroundImage !== 'none') o.bg = cs.backgroundImage.slice(0, 12);
      if (el.tagName === 'IMG') {
        const s = el.src || '';
        o.src = s.startsWith('blob:') ? 'blob' : s.startsWith('data:') ? 'data' : s ? 'other' : 'kosong';
        o.natural = el.naturalWidth + 'x' + el.naturalHeight; o.shown = el.offsetWidth + 'x' + el.offsetHeight;
        o.complete = el.complete;
      }
      if (el.tagName === 'CANVAS') o.canvas = el.width + 'x' + el.height;
      nodes.push(o);
      for (const c of el.children) walk(c, depth + 1);
    };
    walk(m, 0);
    out.push({top: Math.round(r.top), height: Math.round(r.height), imgs: imgs.length, nodes: nodes});
    if (out.length >= 6) break;
  }
  return {viewport: vh, messages: out};
}"""

FOTO_DIAG = Path(core.DATA_DIR) / "pod_foto_diagnosa.json"


def foto_diag_page(page, label):
    """Tambahkan satu catatan keadaan elemen foto (tanpa isi chat). label: 'jelas' / 'loading'."""
    import time as _t
    data = page.evaluate(JS_FOTO_DIAG)
    entry = {"waktu": _t.strftime("%Y-%m-%d %H:%M:%S"), "keadaan_menurut_admin": label, "data": data}
    try:
        old = json.loads(FOTO_DIAG.read_text(encoding="utf-8"))
        if not isinstance(old, list):
            old = []
    except Exception:
        old = []
    old.append(entry)
    FOTO_DIAG.write_text(json.dumps(old[-20:], indent=1, ensure_ascii=False), encoding="utf-8")
    return len(old[-20:]), data


def foto_diag_job(log, label):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, page = attach(p, log)
        try:
            n, data = foto_diag_page(page, label)
        finally:
            try:
                browser.close()
            except Exception:
                pass
    return str(FOTO_DIAG), n, data


def diag_job(log):
    """Tulis pod_diagnosa.json (struktur halaman tanpa isi chat)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, page = attach(p, log)
        try:
            data = page.evaluate(JS_DIAG)
            DIAG.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        finally:
            try:
                browser.close()
            except Exception:
                pass
    return str(DIAG)
