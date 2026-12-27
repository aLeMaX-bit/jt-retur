"""Bot Print Resi (halaman Management Retur JMS). Berjalan di thread Worker.
Langkah: isi No. Waybill -> Cari -> centang baris -> Print AWB -> (pratinjau) -> Print -> OK.
Langkah setelah 'Print AWB' BELUM pernah terlihat langsung (printer belum terpasang) -> ada mode UJI COBA
yang berhenti di pratinjau tanpa menekan Print, dan semua keadaan tak dikenal berakhir PERLU PEMERIKSAAN."""
import os
import re
import time
import datetime as dt

import jmsurl
import printwin
from core import DATA_DIR

URL_PRINT = jmsurl.DEFAULT_PRINT   # bawaan; alamat yang dipakai bot dari jmsurl.print_url()
PR_TODO, PR_OK, PR_TEST = "BELUM DIPROSES", "TERCETAK", "UJI COBA OK"
PR_NOTFOUND, PR_CLODOP, PR_CHECK = "AWB TIDAK DITEMUKAN", "PLUG-IN CETAK BELUM ADA", "PERLU PEMERIKSAAN"
PR_BAD, PR_DUP, PR_STOP = "RESI TIDAK VALID", "DUPLIKAT", "DIHENTIKAN"

SEL_WB = ("xpath=//label[contains(.,'No. Waybill')]/following::input[1]",
          "input[placeholder*='Waybill' i]", "input[placeholder*='waybill' i]")
CLODOP_RE = re.compile(r"clodop|plug-?in|catatan|unduh", re.I)
PRINT_BTN_RE = re.compile(r"^\s*(print|cetak|打印)\s*$", re.I)
PREVIEW_WAIT = 10          # detik menunggu jendela 'Preview for Print' (dulu 25; resi bermasalah jadi lama sekali)

DIAG = os.path.join(DATA_DIR, "print_diagnosa.txt")


class PrintStop(Exception):
    pass


class StepFail(Exception):
    pass


def init_db(db):
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS prt(
            resi TEXT PRIMARY KEY, urut INTEGER, status TEXT, note TEXT, updated TEXT)""")
        db.c.commit()


def db_set(db, resi, urut, status, note=""):
    with db.lock:
        db.c.execute("""INSERT INTO prt(resi,urut,status,note,updated) VALUES(?,?,?,?,?)
            ON CONFLICT(resi) DO UPDATE SET urut=excluded.urut, status=excluded.status, note=excluded.note,
            updated=excluded.updated""", (resi, urut, status, note, dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        db.c.commit()


def db_printed(db):
    with db.lock:
        return {r[0] for r in db.c.execute("SELECT resi FROM prt WHERE status=?", (PR_OK,))}


def build_plan(rows, printed=()):
    items = []
    for i, r in enumerate(rows, 1):
        st, note = PR_TODO, ""
        if not r["valid"]:
            st, note = PR_BAD, "%s (dibaca: '%s')" % (r.get("why") or "Nomor resi salah", r["raw"])
        elif r["dup"]:
            st, note = PR_DUP, "Resi ganda di Excel"
        elif r["resi"] in printed:
            st, note = PR_OK, "Sudah tercetak sebelumnya, tidak dicetak ulang"
        items.append({"urut": i, "resi": r["resi"], "status": st, "note": note})
    return items


def print_order(items, reverse=False):
    """Urutan CETAK/tampil. Dipakai SESUDAH build_plan: validasi, resi ganda (resi teratas dipakai, yang lain 'Resi ganda')
    dan nomor urut `urut` tetap menurut Excel; hanya urutan pengerjaan yang dibalik. Mengembalikan daftar baru."""
    return list(reversed(items)) if reverse else list(items)


def export_report(items, out_dir):
    from openpyxl import Workbook
    wb = Workbook()
    s = wb.active
    s.title = "Ringkasan"
    s.append(("Total resi", len(items)))
    for st in (PR_OK, PR_TEST, PR_NOTFOUND, PR_CLODOP, PR_CHECK, PR_BAD, PR_DUP, PR_TODO):
        s.append((st, sum(1 for x in items if x["status"] == st)))
    d = wb.create_sheet("Detail Resi")
    d.append(["No", "Resi", "Status", "Keterangan"])
    for x in items:
        d.append([x["urut"], x["resi"], x["status"], x["note"]])
    path = os.path.join(out_dir, "LAPORAN_PRINT_%s.xlsx" % dt.date.today().strftime("%Y-%m-%d"))
    wb.save(path)
    return path


# ------------------------------------------------------------------ Worker
class PrintMixin:
    """Metode tambahan untuk automation.Worker."""

    def browser_alive(self):
        """Chrome benar-benar masih hidup (bukan hanya objek lama): ada halaman terbuka yang bisa dijawab."""
        if not self.ctx:
            return False
        try:
            live = [p for p in self.ctx.pages if not p.is_closed()]
            if not live:
                return False
            live[0].evaluate("1")
            return True
        except Exception:
            return False

    def open_print_page(self):
        """Pakai tab Management Retur yang sudah terbuka; bila belum ada, buka tab baru."""
        if not self.browser_alive():
            raise RuntimeError("Browser belum dibuka. Klik 'Buka Website J&T' di tab Registrasi Retur, lalu login.")
        pg = None
        for p in self.ctx.pages:
            u = p.url or ""
            if jmsurl.is_print_page(u):
                pg = p
                break
        if pg is None:
            pg = self.ctx.new_page()
            pg.goto(jmsurl.print_url())
        self.print_page = pg
        return pg

    def _with_page(self, pg, fn):
        """Jalankan fn dengan halaman Management Retur sebagai halaman aktif Worker, lalu kembalikan."""
        old, old_h = self.page, self._handled
        hp = self.__dict__.setdefault("_hpages", [])
        self.page = pg
        self._handled = pg if pg in hp else None
        try:
            self._page()  # memasang penutup popup sekali per halaman
            if pg not in hp:
                hp.append(pg)
            return fn()
        finally:
            self.page, self._handled = old, old_h

    def _vis_dialog_text(self, p):
        try:
            return p.evaluate("""() => Array.from(document.querySelectorAll('.el-dialog, .el-message-box, [role=dialog]'))
                .filter(e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2 &&
                    getComputedStyle(e).display !== 'none'; })
                .map(e => (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 200))""")
        except Exception:
            return []

    def _print_button(self, p):
        """Tombol bertuliskan persis Print/Cetak yang terlihat (di halaman atau dialog)."""
        loc = p.locator("button:visible, .el-button:visible, [role=button]:visible")
        for i in range(min(loc.count(), 60)):
            try:
                b = loc.nth(i)
                if PRINT_BTN_RE.match(b.inner_text(timeout=300) or ""):
                    return b
            except Exception:
                continue
        return None

    def print_diag(self, p, resi, why):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            btns = p.evaluate("""() => Array.from(document.querySelectorAll('button, .el-button, [role=button]'))
                .filter(b => b.getBoundingClientRect().width > 2).map(b => (b.innerText || '').trim()).filter(Boolean).slice(0, 40)""")
            try:
                dom = p.evaluate("""() => {
                  const out = [];
                  document.querySelectorAll('input, textarea, [contenteditable=true]').forEach(e => {
                    const r = e.getBoundingClientRect();
                    if (r.width < 8 || r.height < 8) return;
                    out.push([e.tagName, e.type || '', e.getAttribute('placeholder') || '', e.readOnly ? 'ro' : '',
                      !!e.closest('table,.el-table'), Math.round(r.left), Math.round(r.top), Math.round(r.width),
                      (e.parentElement ? e.parentElement.className : '').slice(0, 60)]);
                  });
                  const labs = [];
                  document.querySelectorAll('label, span, div, th').forEach(e => {
                    const own = Array.from(e.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
                    if (/waybill/i.test(own) && own.length < 30) {
                      const r = e.getBoundingClientRect();
                      labs.push([e.tagName, own, !!e.closest('table,.el-table'), Math.round(r.left), Math.round(r.top)]);
                    }
                  });
                  return {inputs: out.slice(0, 25), labels: labs.slice(0, 10)};
                }""")
            except Exception as e:
                dom = "gagal: %s" % e
            with open(DIAG, "a", encoding="utf-8") as fh:
                fh.write("%s | %s | %s\n  dialog: %s\n  tombol: %s\n  dom: %s\n" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), resi, why, self._vis_dialog_text(p), btns, dom))
            p.screenshot(path=os.path.join(DATA_DIR, "print_diagnosa.png"))
        except Exception:
            pass

    def _close_preview(self, p):
        """Tutup pratinjau/dialog yang kita buka sendiri (tombol X, lalu Escape). Tidak menekan Print."""
        for _ in range(2):
            try:
                x = p.locator(".el-dialog__headerbtn:visible, .el-message-box__headerbtn:visible").last
                if x.count():
                    x.click(timeout=1500)
                    time.sleep(0.4)
                    continue
            except Exception:
                pass
            try:
                p.keyboard.press("Escape")
            except Exception:
                pass
            time.sleep(0.3)

    def print_one(self, resi, test, factor, log, stop):
        p = getattr(self, "print_page", None)
        if p is None:
            try:
                p = self.open_print_page()
            except RuntimeError as e:
                raise PrintStop(str(e))
        return self._with_page(p, lambda: self._print_one(p, resi, test, factor, log, stop))

    def _row_checked(self, row):
        try:
            return row.first.locator(".el-checkbox.is-checked").count() > 0
        except Exception:
            return False

    JS_WB = r"""() => {
      const vis = e => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 8 &&
          getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).display !== 'none'; };
      const inTable = e => !!e.closest('table, .el-table, .vxe-table, th');
      document.querySelectorAll('[data-dadju-wb]').forEach(e => e.removeAttribute('data-dadju-wb'));
      let lab = null, best = 1e9;
      for (const e of document.querySelectorAll('label, span, div, p')) {
        if (inTable(e) || !vis(e)) continue;
        const own = Array.from(e.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
        if (!/^\*?\s*No\.?\s*Waybill\s*:?$/i.test(own)) continue;
        const r = e.getBoundingClientRect();
        if (r.top < best) { best = r.top; lab = e; }   // yang paling atas = label filter
      }
      if (!lab) return 'nolabel';
      const lr = lab.getBoundingClientRect();
      let pick = null, score = 1e9;
      for (const e of document.querySelectorAll('input, textarea, [contenteditable=true]')) {
        if (inTable(e) || !vis(e) || e.type === 'hidden' || e.type === 'checkbox') continue;
        const r = e.getBoundingClientRect();
        const dy = r.top - lr.bottom, dx = Math.abs(r.left - lr.left);
        if (r.bottom < lr.top - 4 || dy > 160 || dx > 400) continue;   // tepat di bawah atau di sebelah label
        const sc = Math.max(dy, 0) + dx * 0.5;
        if (sc < score) { score = sc; pick = e; }
      }
      if (!pick) return 'nofield';
      pick.setAttribute('data-dadju-wb', '1');
      return 'ok';
    }"""

    JS_WB_POS = r"""() => {
      const vis = e => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 8 &&
          getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).display !== 'none'; };
      const inTable = e => !!e.closest('table, .el-table, .vxe-table, th');
      let lab = null, best = 1e9;
      for (const e of document.querySelectorAll('label, span, div, p')) {
        if (inTable(e) || !vis(e)) continue;
        const own = Array.from(e.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
        if (!/^\*?\s*No\.?\s*Waybill\s*:?$/i.test(own)) continue;
        const r = e.getBoundingClientRect();
        if (r.top < best) { best = r.top; lab = e; }
      }
      if (!lab) return 'nolabel';
      const lr = lab.getBoundingClientRect();
      // tinggi baris kolom: kolom isian lain pada baris yang sama (tepat di bawah label)
      let rowTop = null;
      for (const e of document.querySelectorAll('input')) {
        if (inTable(e) || !vis(e)) continue;
        const r = e.getBoundingClientRect();
        if (r.top >= lr.bottom - 2 && r.top <= lr.bottom + 40 && r.left > lr.left + 100)
          rowTop = rowTop === null ? r.top : Math.min(rowTop, r.top);
      }
      const x = Math.round(lr.left + 60);
      const y = Math.round(rowTop !== null ? rowTop + 12 : lr.bottom + 24);
      const e = document.elementFromPoint(x, y);
      if (!e) return 'nopoint';
      if (e.closest('.el-select, .el-date-editor, .el-dropdown, select, button, .el-button')) return 'dropdown';
      return {x: x, y: y, left: Math.round(lr.left), top: Math.round(y - 12)};
    }"""

    JS_MARK_PRE = r"""() => {
      document.querySelectorAll('[data-dadju-pre]').forEach(e => e.removeAttribute('data-dadju-pre'));
      document.querySelectorAll('input, textarea, [contenteditable=true]').forEach(e => {
        const r = e.getBoundingClientRect();   // hanya yang sudah tampak sebelum klik; yang baru tampil = kotak besar
        if (r.width >= 20 && r.height >= 12 && getComputedStyle(e).visibility !== 'hidden') e.setAttribute('data-dadju-pre', '1');
      });
      return true;
    }"""

    JS_NEAR_TA = r"""(pt) => {
      document.querySelectorAll('[data-dadju-ta]').forEach(e => e.removeAttribute('data-dadju-ta'));
      let pick = null, best = 1e9;
      for (const e of document.querySelectorAll('input, textarea, [contenteditable=true]')) {
        if (e.hasAttribute('data-dadju-pre') || e.readOnly || e.disabled) continue;   // hanya yang BARU muncul
        if (e.type === 'hidden' || e.type === 'checkbox' || e.type === 'radio' || e.type === 'file') continue;
        const r = e.getBoundingClientRect();
        if (r.width < 20 || r.height < 12 || getComputedStyle(e).visibility === 'hidden') continue;
        const d = Math.abs(r.left - pt.left) + Math.abs(r.top - pt.top);
        if (r.top < pt.top - 4 || d > 500) continue;
        if (d < best) { best = d; pick = e; }
      }
      if (!pick) return false;
      pick.setAttribute('data-dadju-ta', '1');
      return true;
    }"""

    def _waybill_point(self, p):
        """(titik, alasan). Alasan: '' bila titik ada; 'nolabel' / 'dropdown' / 'nopoint' / 'error'."""
        try:
            r = p.evaluate(self.JS_WB_POS)
        except Exception as e:
            return None, "error: %s" % str(e)[:80]
        if isinstance(r, dict):
            return r, ""
        return None, str(r)

    def _find_waybill(self, p):
        """Kolom No. Waybill pada area filter (bukan judul kolom tabel): elemen isian tepat di bawah label."""
        try:
            r = p.evaluate(self.JS_WB)
        except Exception:
            r = "error"
        if r != "ok":
            return None
        return p.locator("[data-dadju-wb='1']").first

    def _set_waybill(self, p, resi):
        """No. Waybill: kolom kecil -> klik -> muncul kotak besar (maks 1000 resi, pisah spasi/Enter).
        Resi diketik di kotak besar itu. Bila kotak besar tidak muncul, dipakai cara kolom tag/biasa."""
        pt, why = self._waybill_point(p)
        if why in ("dropdown", "nopoint") or why.startswith("error"):
            self.print_diag(p, resi, "titik klik kolom No. Waybill tidak aman (%s)" % why)
            raise StepFail("Titik klik kolom No. Waybill tidak aman (%s). Lihat print_diagnosa.txt" % why)
        if pt:  # kolom No. Waybill di JMS bukan <input> standar: diklik lewat posisinya di bawah label
            try:
                p.evaluate(self.JS_MARK_PRE)
            except Exception:
                pass
            p.mouse.click(pt["x"], pt["y"])
            ta = None
            for _ in range(12):
                time.sleep(0.25)
                try:
                    if p.evaluate(self.JS_NEAR_TA, pt):
                        ta = p.locator("[data-dadju-ta='1']").first
                        break
                except Exception:
                    pass
            if ta is None:
                self.print_diag(p, resi, "kotak besar No. Waybill tidak muncul setelah kolom diklik (%s,%s)" % (pt["x"], pt["y"]))
                raise StepFail("Kotak besar No. Waybill tidak muncul setelah kolom diklik")
            ta.click(timeout=3000)
            ta.press("Control+a")
            ta.press("Delete")
            p.keyboard.type(resi, delay=25)
            time.sleep(0.3)
            try:
                got = ta.input_value(timeout=1000)
            except Exception:
                got = ""
            if resi not in got:
                self.print_diag(p, resi, "resi tidak masuk ke kotak besar No. Waybill")
                raise StepFail("Resi tidak masuk ke kotak besar No. Waybill")
            return  # langsung lanjut menekan Cari
        inp = self._find_waybill(p)
        if inp is None:
            self.print_diag(p, resi, "kolom No. Waybill tidak ditemukan (%s)" % why)
            raise PrintStop("Kolom No. Waybill tidak ditemukan. Pastikan tab Management Retur terbuka.")
        cont = inp.locator("xpath=ancestor::*[contains(@class,'el-select') or contains(@class,'el-input') "
                           "or contains(@class,'el-form-item')][1]")
        try:
            if cont.count() == 0:
                cont = inp.locator("xpath=..")
        except Exception:
            cont = inp.locator("xpath=..")

        def has():
            try:
                return resi in (cont.inner_text(timeout=600) or "") or resi in (inp.input_value(timeout=600) or "")
            except Exception:
                return False
        for _ in range(8):  # buang tag resi sebelumnya
            try:
                x = cont.locator(".el-tag__close")
                if x.count() == 0:
                    break
                x.first.click(timeout=1500)
                time.sleep(0.2)
            except Exception:
                break
        inp.click(timeout=4000)
        ta = None
        big = p.locator("textarea:visible")
        for _ in range(12):  # tunggu kotak besar muncul (maks ~3 dtk)
            time.sleep(0.25)
            try:
                if big.count() > 0:
                    ta = big.last
                    break
            except Exception:
                pass
        if ta is not None:
            ta.click(timeout=3000)
            ta.press("Control+a")
            ta.press("Delete")
            p.keyboard.type(resi, delay=25)
            time.sleep(0.3)
            try:
                got = ta.input_value(timeout=1000)
            except Exception:
                got = ""
            if resi not in got:
                self.print_diag(p, resi, "resi tidak masuk ke kotak besar No. Waybill")
                raise StepFail("Resi tidak masuk ke kotak besar No. Waybill")
            return  # langsung lanjut menekan Cari; kotak besar menutup sendiri
        # tanpa kotak besar: ketik langsung di kolom
        try:
            inp.press("Control+a")
            inp.press("Delete")
        except Exception:
            pass
        p.keyboard.type(resi, delay=25)
        time.sleep(0.4)
        if not has():
            self.print_diag(p, resi, "resi tidak masuk ke kolom No. Waybill")
            raise StepFail("Resi tidak masuk ke kolom No. Waybill")
        try:  # bila masih berupa teks biasa, Enter mengubahnya jadi tag
            if resi in (inp.input_value(timeout=600) or ""):
                p.keyboard.press("Enter")
                time.sleep(0.4)
        except Exception:
            pass
        if not has():
            self.print_diag(p, resi, "resi hilang dari kolom setelah Enter")
            raise StepFail("Resi tidak tertahan di kolom No. Waybill")

    def _print_one(self, p, resi, test, factor, log, stop):
        self.hold_popups = False
        self.popup_page = p  # penutup popup bekerja di halaman Management Retur, bukan Registrasi
        self._step = "persiapan"
        try:
            return self._print_one2(p, resi, test, factor, log, stop)
        except (PrintStop, StepFail) as e:
            if isinstance(e, StepFail):
                return PR_CHECK, "Gagal di langkah '%s': %s" % (self._step, e)
            raise
        except Exception as e:
            msg = str(e).splitlines()[0][:150]
            if "has been closed" in msg or "closed" in msg and "Target" in msg:
                raise PrintStop("Chrome atau halaman J&T tertutup. Klik 'Buka Website J&T' lalu coba lagi.")
            self.print_diag(p, resi, "galat di langkah '%s': %s" % (self._step, msg))
            return PR_CHECK, "Gagal di langkah '%s': %s" % (self._step, msg)
        finally:
            self.hold_popups = False

    JS_ROW = r"""(resi) => {
      const vis = e => { const r = e.getBoundingClientRect(); return r.width > 4 && r.height > 4 &&
          getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).display !== 'none'; };
      const own = e => Array.from(e.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
      const inTable = e => !!e.closest('table, .el-table, .vxe-table, th');
      // judul kolom 'No. Waybill' di dalam tabel = batas atas isi tabel
      let head = null;
      for (const e of document.querySelectorAll('span, div, th, p')) {
        if (!vis(e) || e.closest('.el-tag, [class*=tag]')) continue;
        if (!/^No\.?\s*Waybill$/i.test(own(e))) continue;
        const r = e.getBoundingClientRect();
        if (!head || r.top < head.getBoundingClientRect().top) head = e;
      }
      if (!head) return {err: 'noheader'};
      const hr = head.getBoundingClientRect();
      const hits = [];
      for (const e of document.querySelectorAll('span, a, div, td, p')) {
        if (!vis(e) || e.closest('.el-tag, [class*=tag]')) continue;
        const t = own(e);
        if (t !== resi) continue;
        const r = e.getBoundingClientRect();
        if (r.top <= hr.bottom) continue;
        hits.push(r);
      }
      if (!hits.length) return {n: 0};
      const rows = [];
      for (const r of hits) if (!rows.some(t => Math.abs(t.top - r.top) < 6)) rows.push(r);
      const r = rows[0];
      // kotak centang judul tabel: kolom yang sama dengan kotak centang baris
      let cx = null;
      for (const e of document.querySelectorAll('input[type=checkbox], [class*=checkbox]')) {
        const q = e.getBoundingClientRect();
        if (q.width < 6 || q.height < 6) continue;
        if (Math.abs(q.top + q.height / 2 - (hr.top + hr.height / 2)) < 30 && q.left < r.left) {
          if (cx === null || q.left < cx) cx = q.left + q.width / 2;
        }
      }
      const x = Math.round(cx !== null ? cx : r.left - 33);
      return {n: rows.length, x: x, y: Math.round(r.top + r.height / 2), left: Math.round(r.left)};
    }"""

    JS_STRUCT = r"""(pt) => {
      const e = document.elementFromPoint(pt.x, pt.y);
      if (!e) return 'tidak ada elemen di titik';
      const row = e.closest('tr, [class*=row]') || e.parentElement;
      const walk = (n, d) => {
        if (d > 4 || !n || !n.tagName) return '';
        const kids = Array.from(n.children).slice(0, 6).map(k => walk(k, d + 1)).filter(Boolean).join(',');
        return n.tagName.toLowerCase() + (n.className && typeof n.className === 'string' ? '.' + n.className.trim().split(/\s+/).slice(0, 3).join('.') : '') + (kids ? '[' + kids + ']' : '');
      };
      return {di_titik: e.tagName + '.' + String(e.className).slice(0, 80), baris: walk(row, 0).slice(0, 1500)};
    }"""

    def _print_btn_enabled(self, p):
        try:
            pb = p.locator("button:has-text('Print AWB'), .el-button:has-text('Print AWB')").first
            return bool(pb.evaluate("e => !(e.disabled || e.classList.contains('is-disabled') || "
                                    "e.getAttribute('aria-disabled') === 'true')", timeout=800))
        except Exception:
            return False

    def _check_row_by_point(self, p, info):
        """Centang baris lewat posisi (kolom yang sama dengan kotak centang judul tabel). Berhasil bila
        tombol Print AWB menjadi aktif."""
        pt = {"x": info["x"], "y": info["y"]}
        p.mouse.click(pt["x"], pt["y"])
        time.sleep(0.5)
        if self._print_btn_enabled(p):
            return True
        try:  # cara 2: klik elemen kotak centang terdekat di titik itu
            p.evaluate("""(pt) => { const e = document.elementFromPoint(pt.x, pt.y); if (!e) return;
                const c = e.closest('[class*=checkbox], label, td, .cell') || e; c.click(); }""", pt)
        except Exception:
            pass
        time.sleep(0.5)
        if self._print_btn_enabled(p):
            return True
        try:
            st = p.evaluate(self.JS_STRUCT, pt)
        except Exception as e:
            st = "gagal: %s" % e
        self.print_diag(p, "-", "kotak centang baris tidak aktif setelah diklik di (%s,%s). struktur: %s" % (pt["x"], pt["y"], st))
        return False

    JS_HIDE_TOAST = r"""() => {
      let n = 0;
      for (const e of document.querySelectorAll('div, span, p')) {
        if (e.children.length > 0 && !e.classList.contains('el-message')) continue;
        if (!/Berhasil Cetak/i.test(e.textContent || '')) continue;
        const box = e.closest('.el-message, .el-notification, [class*=toast]') || e;
        box.style.display = 'none'; n++;
      }
      return n;
    }"""

    def _hide_toast(self, p):
        """Sembunyikan notifikasi 'Berhasil Cetak' yang sudah terbaca agar tidak perlu ditunggu hilang
        dan tidak terbaca lagi sebagai bukti resi berikutnya (hanya mengubah tampilan, tidak mengklik)."""
        try:
            p.evaluate(self.JS_HIDE_TOAST)
        except Exception:
            pass

    def _toast_seen(self, p):
        try:
            return bool(p.locator("text=Berhasil Cetak").first.is_visible(timeout=120))
        except Exception:
            return False

    def _print_one2(self, p, resi, test, factor, log, stop):
        d = lambda s: time.sleep(s * factor)
        try:
            self.ensure_no_popup()
        except Exception as e:
            if type(e).__name__ == "PopupBlocked":
                raise PrintStop(str(e))
            raise
        self._step = "mengisi No. Waybill"
        self._set_waybill(p, resi)
        self._step = "menekan tombol Cari"
        self.retry(lambda: p.locator("button:has-text('Cari')").first.click(timeout=4000))
        self._step = "menunggu hasil pencarian"
        row = p.locator(".el-table__body-wrapper tbody tr").filter(has_text=resi)
        found, info, noheader = False, None, 0
        for i in range(60):
            time.sleep(0.2)
            if i % 5 == 4:
                self.dismiss_popups()
            try:
                if row.count() >= 1:
                    found = True
                    break
            except Exception:
                pass
            try:  # tabel JMS bukan komponen standar: cari tulisan resi di dalam tabel
                r = p.evaluate(self.JS_ROW, resi)
            except Exception:
                r = {}
            if r.get("err") == "noheader":
                noheader += 1
            elif r.get("n", 0) >= 1:
                found, info = True, r
                break
            elif i >= 20 and r.get("n") == 0:
                break  # tabel ada tetapi resi tidak ada ('Tidak ada data')
        if not found:
            if noheader >= 20:
                self.print_diag(p, resi, "judul tabel hasil tidak dikenali (anggap resi tidak muncul)")
            return PR_NOTFOUND, "AWB tidak muncul di tabel Management Retur"
        if info is not None and info.get("n", 0) > 1:
            return PR_CHECK, "Lebih dari satu baris untuk resi ini, tidak dicetak"
        if info is None and row.count() > 1:
            return PR_CHECK, "Lebih dari satu baris untuk resi ini, tidak dicetak"
        d(0.4)
        # centang baris
        self._step = "mencentang baris resi"
        if info is not None:
            if not self._check_row_by_point(p, info):
                return PR_CHECK, "Kotak centang baris gagal dicentang (Print AWB tetap nonaktif)"
        else:
            cb = row.first.locator(".el-checkbox").first
            self.retry(lambda: cb.click(timeout=4000))
            time.sleep(0.3)
            checked = self._row_checked(row)
            if not checked:  # coba sekali lagi pada kotak kecilnya
                try:
                    row.first.locator(".el-checkbox__inner").first.click(timeout=2000)
                except Exception:
                    pass
                time.sleep(0.3)
                checked = self._row_checked(row)
            if not checked:
                return PR_CHECK, "Kotak centang baris gagal dicentang"
        before = set(self._vis_dialog_text(p))
        # Print AWB -> jendela Windows 'Preview for Print' (CLodop), bukan bagian halaman web
        old = printwin.find_preview()
        if old:  # sisa pratinjau lama: tutup dulu
            printwin.close_window(old)
            time.sleep(0.8)
        self._hide_toast(p)  # notifikasi lama disembunyikan agar tidak salah baca
        self._step = "menekan tombol Print AWB"
        pb = p.locator("button:has-text('Print AWB'), .el-button:has-text('Print AWB')").first
        for _ in range(20):  # tombol abu-abu (nonaktif) sampai baris tercentang
            if self._print_btn_enabled(p):
                break
            time.sleep(0.3)
        else:
            self.print_diag(p, resi, "tombol Print AWB tetap nonaktif")
            return PR_CHECK, "Tombol Print AWB tetap nonaktif walau baris sudah dicentang"
        self.retry(lambda: pb.click(timeout=4000))
        self._step = "menunggu jendela Preview for Print"
        self.hold_popups = True
        t0 = time.time()
        prev = None
        while time.time() - t0 < PREVIEW_WAIT:
            time.sleep(0.3)
            if stop.is_set():
                raise PrintStop("Dihentikan.")
            prev = printwin.find_preview()
            if prev:
                break
            new = [x for x in self._vis_dialog_text(p) if x not in before]
            if any(re.search(r"clodop|plug-?in|unduh|download", x, re.I) for x in new):
                self.print_diag(p, resi, "dialog Catatan / plug-in cetak")
                try:  # tutup dengan Batal (BUKAN Unduh)
                    p.locator(".el-dialog:visible button:has-text('Batal'), .el-message-box:visible "
                              "button:has-text('Batal')").first.click(timeout=2000)
                except Exception:
                    self._close_preview(p)
                raise PrintStop("Plug-in cetak (CLodop) belum terpasang. Pasang dulu secara manual lewat "
                                "tombol Print AWB di website, lalu jalankan lagi.")
        if not prev:
            self.print_diag(p, resi, "jendela Preview for Print tidak muncul")
            return PR_CHECK, "Jendela 'Preview for Print' tidak muncul dalam %d detik" % PREVIEW_WAIT
        time.sleep(0.8)
        off = getattr(self, "print_btn_off", None)
        if test:  # uji coba: hanya mencari tombol Print, tidak menekannya
            printwin.dump_children(prev, DIAG)
            pt = printwin.find_print_button(prev)
            printwin.close_window(prev)
            time.sleep(0.6)
            if pt:
                return PR_TEST, "Pratinjau muncul. Tombol Print ditemukan otomatis (tidak ditekan)."
            if off:
                return PR_TEST, "Pratinjau muncul. Tombol Print memakai posisi kalibrasi (tidak ditekan)."
            return PR_TEST, "Pratinjau muncul, tetapi tombol Print TIDAK ditemukan otomatis. Klik 'Kalibrasi Tombol Print'."
        how = printwin.click_print_button(prev, off)
        if how is None:
            printwin.dump_children(prev, DIAG)
            printwin.close_window(prev)
            raise PrintStop("Tombol Print di pratinjau tidak ditemukan otomatis. Klik 'Kalibrasi Tombol Print' "
                            "lalu coba lagi.")
        dlg = printwin.wait_for(printwin.find_print_dialog, 10)
        if not dlg:
            printwin.dump_children(prev, DIAG)
            printwin.close_window(prev)
            return PR_CHECK, "Kotak 'Print' Windows tidak muncul setelah menekan Print (%s)" % how
        time.sleep(0.4)
        self._step = "menunggu notifikasi Berhasil Cetak"
        ok = False
        printwin.confirm_print_dialog(dlg)
        # pantau notifikasi sejak OK ditekan (notifikasi JMS hanya tampil sebentar)
        end = time.time() + 10
        while time.time() < end and not printwin.wait_for(lambda: not printwin.find_print_dialog(), 0.3, 0.1):
            ok = ok or self._toast_seen(p)
        ok = ok or self._toast_seen(p)
        time.sleep(0.3)
        ok = ok or self._toast_seen(p)
        cur = printwin.find_preview()
        if cur:
            printwin.close_window(cur)
        t1 = time.time()
        while time.time() - t1 < 6 and printwin.find_preview():
            ok = ok or self._toast_seen(p)
            time.sleep(0.15)
        # bukti keberhasilan: notifikasi 'Berhasil Cetak' di JMS (maks. ~4 dtk lagi)
        t2 = time.time()
        while not ok and time.time() - t2 < 4:
            ok = self._toast_seen(p)
            if not ok:
                time.sleep(0.2)
        if ok:
            self._hide_toast(p)
            return PR_OK, ""
        return PR_CHECK, ("Kotak Print sudah di-OK tetapi notifikasi 'Berhasil Cetak' tidak terlihat; "
                          "kemungkinan sudah tercetak, cek printer")
