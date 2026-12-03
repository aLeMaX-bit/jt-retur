"""Bot Print Resi (halaman Management Retur JMS). Berjalan di thread Worker.
Langkah: isi No. Waybill -> Cari -> centang baris -> Print AWB -> (pratinjau) -> Print -> OK.
Langkah setelah 'Print AWB' BELUM pernah terlihat langsung (printer belum terpasang) -> ada mode UJI COBA
yang berhenti di pratinjau tanpa menekan Print, dan semua keadaan tak dikenal berakhir PERLU PEMERIKSAAN."""
import os
import re
import time
import datetime as dt

from core import DATA_DIR

URL_PRINT = "https://jms.jntexpress.id/app/operatingPlatformIndex/returnManage?title=Management%20Retur&moduleCode="
PR_TODO, PR_OK, PR_TEST = "BELUM DIPROSES", "TERCETAK", "UJI COBA OK"
PR_NOTFOUND, PR_CLODOP, PR_CHECK = "AWB TIDAK DITEMUKAN", "PLUG-IN CETAK BELUM ADA", "PERLU PEMERIKSAAN"
PR_BAD, PR_DUP, PR_STOP = "RESI TIDAK VALID", "DUPLIKAT", "DIHENTIKAN"

SEL_WB = ("xpath=//label[contains(.,'No. Waybill')]/following::input[1]",
          "input[placeholder*='Waybill' i]", "input[placeholder*='waybill' i]")
CLODOP_RE = re.compile(r"clodop|plug-?in|catatan|unduh", re.I)
FORM_ASK_RE = re.compile(r"apakah anda ingin mencetak formulir pengembalian", re.I)   # [Batal] [Cetak]
FORM_NOTE_RE = re.compile(r"harus mencetak formulir pengembalian", re.I)              # [OK]
PRINT_BTN_RE = re.compile(r"^\s*(print|cetak|打印)\s*$", re.I)
DIAG = os.path.join(DATA_DIR, "print_diagnosa.txt")


class PrintStop(Exception):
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
            st, note = PR_BAD, "Format resi tidak sesuai standar J&T (dibaca: '%s')" % r["raw"]
        elif r["dup"]:
            st, note = PR_DUP, "Resi ganda di Excel"
        elif r["resi"] in printed:
            st, note = PR_OK, "Sudah tercetak sebelumnya, tidak dicetak ulang"
        items.append({"urut": i, "resi": r["resi"], "status": st, "note": note})
    return items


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

    def open_print_page(self):
        """Pakai tab Management Retur yang sudah terbuka; bila belum ada, buka tab baru."""
        if not self.ctx:
            raise RuntimeError("Browser belum dibuka. Klik 'Buka Website J&T' di tab Registrasi Retur, lalu login.")
        pg = None
        for p in self.ctx.pages:
            u = p.url or ""
            if "returnManage" in u and "returnManageAdd" not in u:
                pg = p
                break
        if pg is None:
            pg = self.ctx.new_page()
            pg.goto(URL_PRINT)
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
            with open(DIAG, "a", encoding="utf-8") as fh:
                fh.write("%s | %s | %s\n  dialog: %s\n  tombol: %s\n" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), resi, why, self._vis_dialog_text(p), btns))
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
            p = self.open_print_page()
        return self._with_page(p, lambda: self._print_one(p, resi, test, factor, log, stop))

    def _print_one(self, p, resi, test, factor, log, stop):
        self.hold_popups = False
        try:
            return self._print_one2(p, resi, test, factor, log, stop)
        finally:
            self.hold_popups = False

    def _print_one2(self, p, resi, test, factor, log, stop):
        d = lambda s: time.sleep(s * factor)
        self.dismiss_popups()
        wb = None
        for s in SEL_WB:
            loc = p.locator(s).first
            try:
                if loc.is_visible(timeout=1500):
                    wb = loc
                    break
            except Exception:
                continue
        if wb is None:
            self.print_diag(p, resi, "kolom No. Waybill tidak ditemukan")
            raise PrintStop("Kolom No. Waybill tidak ditemukan. Pastikan tab Management Retur terbuka.")
        self.retry(lambda: wb.fill(resi, timeout=4000))
        self.retry(lambda: p.locator("button:has-text('Cari')").first.click(timeout=4000))
        row = p.locator(".el-table__body-wrapper tbody tr").filter(has_text=resi)
        found = False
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
        if not found:
            return PR_NOTFOUND, "AWB tidak muncul di tabel Management Retur"
        if row.count() > 1:
            return PR_CHECK, "Lebih dari satu baris untuk resi ini, tidak dicetak"
        d(0.4)
        # centang baris
        cb = row.first.locator(".el-checkbox").first
        self.retry(lambda: cb.click(timeout=4000))
        time.sleep(0.2)
        try:
            checked = row.first.locator(".el-checkbox.is-checked").count() > 0
        except Exception:
            checked = False
        if not checked:
            return PR_CHECK, "Kotak centang baris gagal dicentang"
        before = set(self._vis_dialog_text(p))
        # Print AWB
        pb = p.locator("button:has-text('Print AWB'), .el-button:has-text('Print AWB')").first
        self.retry(lambda: pb.click(timeout=4000))
        self.hold_popups = True  # dialog/pratinjau setelah ini adalah bagian prosedur, bukan popup pengganggu
        # Urutan yang terlihat di popup_log (29 Nov): Catatan "Apakah Anda ingin mencetak formulir
        # pengembalian?" [Batal][Cetak] -> Catatan "...harus mencetak formulir pengembalian!" [OK]
        # -> (plug-in CLodop bila belum ada) -> pratinjau dengan tombol Print.
        t0 = time.time()
        asked = False
        while time.time() - t0 < 25:
            time.sleep(0.3)
            if stop.is_set():
                raise PrintStop("Dihentikan.")
            texts = self._vis_dialog_text(p)
            new = [x for x in texts if x not in before]
            ask = [x for x in new if FORM_ASK_RE.search(x)]
            if ask and not asked:
                asked = True
                if test:  # uji coba: jangan mencetak -> Batal
                    try:
                        p.locator(".el-message-box:visible button, .el-dialog:visible button").filter(
                            has_text=re.compile(r"^\s*Batal\s*$")).first.click(timeout=2000)
                    except Exception:
                        self._close_preview(p)
                    return PR_TEST, "Dialog 'mencetak formulir pengembalian?' muncul; uji coba memilih Batal"
                try:
                    p.locator(".el-message-box:visible button, .el-dialog:visible button").filter(
                        has_text=re.compile(r"^\s*Cetak\s*$")).first.click(timeout=3000)
                except Exception:
                    self.print_diag(p, resi, "tombol Cetak pada dialog formulir tidak bisa diklik")
                    return PR_CHECK, "Tombol Cetak pada dialog formulir pengembalian tidak bisa diklik"
                time.sleep(0.5)
                continue
            if any(FORM_NOTE_RE.search(x) for x in new):
                try:
                    p.locator(".el-message-box:visible button, .el-dialog:visible button").filter(
                        has_text=re.compile(r"^\s*(OK|Oke|Ok)\s*$")).first.click(timeout=2000)
                except Exception:
                    pass
                time.sleep(0.5)
                continue
            if any(re.search(r"clodop|plug-?in|unduh|download", x, re.I) for x in new):
                self.print_diag(p, resi, "dialog Catatan / plug-in cetak")
                try:  # tutup dengan Batal (BUKAN Unduh)
                    p.locator(".el-dialog:visible button:has-text('Batal'), .el-message-box:visible "
                              "button:has-text('Batal')").first.click(timeout=2000)
                except Exception:
                    self._close_preview(p)
                raise PrintStop("Plug-in cetak (CLodop) belum terpasang. Pasang dulu secara manual lewat "
                                "tombol Print AWB di website, lalu jalankan lagi.")
            # tombol Print pratinjau (bukan tombol Cetak milik dialog formulir)
            if not any(FORM_ASK_RE.search(x) for x in texts) and self._print_button(p) is not None:
                break
        btn = self._print_button(p)
        if btn is None:
            self.print_diag(p, resi, "pratinjau tidak dikenali")
            self._close_preview(p)
            return PR_CHECK, "Pratinjau cetak tidak terdeteksi (lihat print_diagnosa.txt)"
        if test:
            self._close_preview(p)
            return PR_TEST, "Pratinjau muncul, tombol Print tidak ditekan (uji coba)"
        d(0.4)
        self.retry(lambda: btn.click(timeout=4000), tries=2)
        # tekan OK bila muncul konfirmasi; sukses bila dialog hilang
        t0 = time.time()
        ok_clicked = False
        while time.time() - t0 < 15:
            time.sleep(0.3)
            try:
                okb = p.locator(".el-message-box:visible button, .el-dialog:visible button").filter(
                    has_text=re.compile(r"^\s*(OK|Oke|Ok)\s*$"))
                if okb.count():
                    okb.first.click(timeout=2000)
                    ok_clicked = True
                    time.sleep(0.5)
            except Exception:
                pass
            if self._print_button(p) is None and not [x for x in self._vis_dialog_text(p) if x not in before]:
                break
        if self._print_button(p) is not None:
            self.print_diag(p, resi, "pratinjau masih terbuka setelah Print")
            return PR_CHECK, "Pratinjau masih terbuka setelah Print, periksa printer/hasil cetak"
        return PR_OK, "" if ok_clicked else "Dikirim ke printer (tanpa dialog OK)"
