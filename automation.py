"""Otomatisasi halaman Registrasi Retur JMS J&T dengan Playwright (Chrome terpasang)."""
import json
import os
import re
import socket
import time
import threading
import queue
import jmsurl
import jmstoast
import core
import keepalive
import winutil
import subprocess
from core import (DATA_DIR, PROFILE_DIR, SELECTORS_PATH, BERHASIL, GAGAL, PERIKSA, TIDAK_BISA, FOTO_HILANG)

# Menunggu pemilih file muncul (ms). Diperpanjang 28 Des: komputer kantor memakai penerima WiFi eksternal (lambat); bila pemilih
# file datang setelah batas ini, Chrome membuka jendela 'Open' asli Windows yang memacetkan halaman.
CHOOSER_FIRST_MS = 15000
CHOOSER_WAIT_MS = 8000

URL = jmsurl.DEFAULT_REG        # bawaan; alamat yang dipakai bot diambil dari jmsurl.reg_url() (bisa diubah di Pengaturan)

# Selector awal berbasis teks label. Jika ada yang gagal, ubah lewat selectors.json
# di folder data (tanpa perlu build ulang). Tombol "Periksa Halaman" membantu kalibrasi.
FILL_REMARK = False  # True = isi kotak keterangan (tampilan JMS lama)

SEL = {
    "waybill": "xpath=//label[contains(.,'No. Waybill')]/following::input[1]",
    "search": "button:has-text('Cari')",
    "clear": "button:has-text('Kosongkan')",
    "alamat": "xpath=//label[contains(.,'Alamat Retur')]/following::*[self::input or self::textarea][1]",
    "reason": "xpath=(//label[contains(.,'Alasan Retur')])[1]/following::input[1]",
    # Di halaman ada DUA label "Alasan Retur": dropdown (pertama) dan kotak teks (kedua)
    "remark": "xpath=(//label[contains(.,'Alasan Retur')])[2]/following::textarea[1]",
    "remark_fallback": "textarea:not([readonly]):not([disabled])",
    "attach_click": "text=点击管理附件",
    "attach_area": "xpath=//label[contains(.,'Lampiran')]/following::*[1]",
    "attach_form_img": "xpath=//label[contains(.,'Lampiran')]/parent::*//img",
    "dialog": ".el-dialog:visible, [role='dialog']:visible",
    "attach_add_list": [".el-upload--picture-card", ".el-icon-plus", ".el-upload", "[class*='upload']"],
    "attach_thumb": "img, .el-upload-list__item",
    "attach_confirm": "button:has-text('Konfirmasi'), button:has-text('Confirm'), button:has-text('确定')",
    "save_new": "button:has-text('Simpan dan Tambah Baru')",
    "success_text": "text=Permintaan Berhasil",
    "ok_text": "text=Operasi berhasil",
}
if os.path.exists(SELECTORS_PATH):
    try:
        SEL.update(json.load(open(SELECTORS_PATH, encoding="utf-8")))
    except Exception:
        pass

# Popup yang boleh ditutup otomatis: (teks tombol)
POPUPS = ["Konfirmasi", "Mengerti"]


def kill_app_chrome():
    """Akhiri paksa proses chrome.exe milik profil aplikasi ini saja (Chrome pribadi tidak disentuh).
    Dipakai untuk 'Atur Ulang Chrome' dan saat profil terkunci oleh sisa proses. Mengembalikan jumlah proses."""
    if os.name != "nt":
        return 0
    prof = PROFILE_DIR.replace("'", "''")
    ps = ("$n = 0; Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -and "
          "($_.CommandLine.IndexOf('%s', [StringComparison]::OrdinalIgnoreCase) -ge 0) } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; Write-Output $n" % prof)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           text=True, timeout=25, creationflags=0x08000000)
        return int((r.stdout or "0").strip().splitlines()[-1])
    except Exception:
        return 0


class StopRun(Exception):
    pass


class PhotoMissing(Exception):
    pass


class PopupBlocked(StopRun):
    """Ada popup yang tidak bisa ditutup bot: berhenti SEBELUM mengisi apa pun (AWB tidak disentuh)."""


from printbot import PrintMixin
from jms_refresh import RefreshMixin


class Worker(RefreshMixin, PrintMixin, threading.Thread):
    """Playwright sync harus dipakai di satu thread; semua perintah lewat antrean."""

    def __init__(self):
        super().__init__(daemon=True)
        self.q = queue.Queue()
        self.pw = self.ctx = self.page = None
        self.popups_closed = 0
        self._handled = None
        self.print_page = None
        self.refresh_req = threading.Event()   # penyegaran JMS berkala diminta (jms_refresh.py); dijalankan di titik aman
        self.refresh_cb = None
        self.notify = None  # fungsi(teks) untuk memberi tahu aplikasi bila popup ditutup
        self.busy = False   # True selama worker mengerjakan perintah (dipakai penjaga jendela pemilih file)
        self.dlg_watch = winutil.start_dialog_watch(lambda: self.busy, on_close=self._native_closed,
                                                    log_path=os.path.join(DATA_DIR, "upload_trace.txt"))
        self.start()

    def _native_closed(self, title):
        msg = "Jendela pemilih file asli (%s) tertutup otomatis; pekerjaan dilanjutkan." % (title or "Open")
        if self.notify:
            try:
                self.notify(msg)
            except Exception:
                pass

    def run(self):
        while True:
            fn = self.q.get()
            if fn is None:
                break
            self.busy = True
            try:
                fn()
            except Exception as e:  # noqa
                print("worker error:", e)
            finally:
                self.busy = False

    def submit(self, fn):
        self.q.put(fn)

    def clear_queue(self):
        """Buang perintah yang masih mengantre (mis. 'Buka Website' yang tertahan di belakang pekerjaan lain)."""
        n = 0
        with self.q.mutex:
            n = len(self.q.queue)
            self.q.queue.clear()
        return n

    # ---- browser ----
    def _stop_pw(self):
        """Hentikan Playwright lama. WAJIB sebelum memulai yang baru di thread ini; bila tidak, muncul galat
        'Playwright Sync API inside the asyncio loop'."""
        try:
            if self.ctx:
                self.ctx.close()
        except Exception:
            pass
        try:
            if self.pw:
                self.pw.stop()
        except Exception:
            pass
        self.ctx = self.page = self.pw = None
        self._handled = None
        self.print_page = None
        self._hpages = []

    def open_site(self):
        from playwright.sync_api import sync_playwright
        if self.ctx:
            if self.browser_alive():
                try:
                    live = [p for p in self.ctx.pages if not p.is_closed()]
                    self.page = live[0]
                    self.page.bring_to_front()
                    self.page.goto(jmsurl.reg_url())
                    return "Browser sudah terbuka, halaman dimuat ulang."
                except Exception:
                    pass
            self._stop_pw()  # Chrome ditutup manual: bersihkan sisa Playwright sebelum membuka lagi
        elif self.pw:
            self._stop_pw()
        os.makedirs(PROFILE_DIR, exist_ok=True)
        self.pw = sync_playwright().start()

        def launch():
            try:
                return self.pw.chromium.launch_persistent_context(
                    PROFILE_DIR, channel="chrome", headless=False, no_viewport=True,
                    chromium_sandbox=True)
            except Exception as e1:
                if "existing browser session" in str(e1) or "already in use" in str(e1):
                    raise
                return self.pw.chromium.launch_persistent_context(
                    PROFILE_DIR, channel="chrome", headless=False, no_viewport=True)
        try:
            try:
                self.ctx = launch()
            except Exception as e0:
                if "existing browser session" in str(e0) or "already in use" in str(e0):
                    # sisa Chrome aplikasi yang tertinggal mengunci profil: akhiri lalu coba sekali lagi
                    if kill_app_chrome():
                        time.sleep(2.0)
                        self.ctx = launch()
                    else:
                        raise
                else:
                    raise
        except Exception as e:
            msg = str(e)
            self._stop_pw()  # jangan tinggalkan Playwright setengah jalan (penyebab galat asyncio)
            if "existing browser session" in msg or "already in use" in msg:
                raise RuntimeError("Profil Chrome aplikasi masih dipakai. Klik 'Atur Ulang Chrome', lalu coba lagi.")
            raise RuntimeError("Chrome tidak dapat dibuka: " + msg.splitlines()[0])
        if keepalive.VISIBLE_ON:
            try:
                self.ctx.add_init_script(keepalive.VISIBLE_JS)
            except Exception:
                pass
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.goto(jmsurl.reg_url())
        return "Website dibuka. Silakan login manual, lalu buka halaman Registrasi Retur."

    def close_browser(self):
        """Tutup Chrome aplikasi (dipakai sebelum update agar profil tidak terkunci)."""
        try:
            if self.ctx:
                self.ctx.close()
        except Exception:
            pass
        try:
            if self.pw:
                self.pw.stop()
        except Exception:
            pass
        self.ctx = self.page = self.pw = None
        self._handled = None
        self.print_page = None
        self._hpages = []

    def diagnose(self):
        p = self._page()
        res = {"Judul": p.title(), "URL": p.url}
        for k in ["waybill", "search", "clear", "reason", "remark", "attach_area", "save_new"]:
            try:
                res[k] = "TERDETEKSI" if p.locator(SEL[k]).first.is_visible(timeout=1500) else "TIDAK TERLIHAT"
            except Exception:
                res[k] = "TIDAK DITEMUKAN"
        return res

    # ---- login JMS (sesi habis) ----
    def login_state(self):
        """'login' bila JMS menampilkan halaman login (sesi habis), selain itu 'ok'."""
        p = self._page()
        url = (p.url or "").lower()
        if "/login" in url:
            return "login"
        try:
            if "returnmanage" not in url and p.locator("input[type=password]:visible").count():
                return "login"
        except Exception:
            pass
        return "ok"

    def assist_login(self):
        """Bantu login: klik kolom ID (Chrome menampilkan akun tersimpan), pilih akun dengan ArrowDown+Enter, lalu klik
        Login. Sandi TIDAK dibaca (hanya panjang isi kolom sandi diperiksa) dan TIDAK disimpan. Puzzle geser TIDAK
        diselesaikan bot: pengguna yang menggesernya. Mengembalikan 'clicked' (Login sudah ditekan) atau 'manual'."""
        p = self._page()
        try:
            idf = p.locator("input:visible:not([type=password]):not([type=hidden]):not([type=checkbox]):not([type=radio])").first
            idf.click(timeout=4000)
            time.sleep(0.9)

            def pw_len():
                try:
                    return int(p.evaluate("() => { const e = document.querySelector('input[type=password]'); return e ? e.value.length : 0; }") or 0)
                except Exception:
                    return 0
            if pw_len() == 0:
                p.keyboard.press("ArrowDown")
                time.sleep(0.4)
                p.keyboard.press("Enter")
                time.sleep(0.9)
            # Chrome bisa menyembunyikan sandi terisi-otomatis dari skrip sampai ada klik: tetap tekan Login.
            btn = p.locator("button:visible").filter(has_text=re.compile(r"^\s*(login|masuk|log in|登录)\s*$", re.I)).first
            if btn.count():
                btn.click(timeout=4000)
            else:
                p.locator("input[type=password]:visible").first.press("Enter")
            time.sleep(0.8)
            return "clicked"
        except Exception:
            return "manual"

    def goto_register(self):
        """Buka lagi halaman Registrasi Retur (dipakai sesudah login ulang)."""
        p = self._page()
        p.goto(jmsurl.reg_url())

    def _page(self):
        if not self.page:
            raise RuntimeError("Browser belum dibuka.")
        if self._handled is not self.page:
            self.install_popup_handler()
        return self.page

    def install_popup_handler(self):
        """Pasang penutup popup OTOMATIS pada Playwright: setiap klik/isi yang terhalang popup
        akan lebih dulu menutup popup itu (Playwright >= 1.42). Bila tidak tersedia, cukup
        pemeriksaan manual di dismiss_popups()."""
        p = self.page
        self._handled = p
        try:
            loc = p.locator(".el-message-box:visible, .el-notification:visible, .el-dialog:visible, "
                            "[role=alertdialog]:visible").filter(has_not_text=self.ATTACH_RE).first
            p.add_locator_handler(loc, lambda _l: self.dismiss_popups(), no_wait_after=True)
        except Exception:
            pass

    # ---- util ----
    def online(self):
        try:
            socket.create_connection(("jms.jntexpress.id", 443), timeout=4).close()
            return True
        except OSError:
            return False

    def wait_online(self, log, max_wait=300):
        t0 = time.time()
        while time.time() - t0 < max_wait:
            if self.online():
                return True
            log("Internet terputus, menunggu pemulihan...")
            time.sleep(5)
        return False

    # Popup JMS yang menghalangi klik (Penjadwalan, Reminder Over SLA, penilaian DP, pickup, dll).
    # Jendela Attachment Management (附件管理) TIDAK pernah disentuh. Tidak pernah menekan
    # Simpan / Detail / memberi rating.
    JS_POPUP = """(dry) => {
        // Mengenali popup dari TAMPILAN (bentuk, letak, warna), bukan dari teks, karena JMS bisa tampil
        // Mandarin / Inggris / Indonesia / hasil terjemahan Chrome. dry=true: hanya memeriksa, tidak mengklik.
        const W = innerWidth, H = innerHeight;
        const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
            return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
        const rgb = c => { const m = /rgba?\\(([^)]+)\\)/.exec(c || ''); if (!m) return null;
            const p = m[1].split(',').map(x => parseFloat(x)); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
        const red = c => !!c && c.a > 0.5 && c.r >= 150 && c.g <= 110 && c.b <= 110 && c.r - c.g >= 80;
        const txt = el => (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
        const BTN = 'button, .el-button, [role=button], a.btn';
        const go = (b, action, text) => { if (!dry) b.click(); return {action: action, text: text.slice(0, 160)}; };
        const DEL = /hapus|delete|remove|删除|移除/i;
        const RATE = /nilai|penilaian|rating|bintang|peringkat|评价|评分|打分/i;
        const XSEL = '.el-dialog__headerbtn, .el-message-box__headerbtn, .el-notification__closeBtn, [aria-label=Close], [aria-label=close], .el-icon-close, [class*=close]';
        const btns = Array.from(document.querySelectorAll(BTN)).filter(vis);

        // 1) Popup di tengah: kotak berisi kalimat + tombol MERAH PENUH di pojok kanan bawah kotak.
        for (const b of btns) {
            if (!red(rgb(getComputedStyle(b).backgroundColor))) continue;
            const br = b.getBoundingClientRect();
            let box = null, a = b.parentElement;
            for (let k = 0; a && k < 8; a = a.parentElement, k++) {
                const r = a.getBoundingClientRect();
                if (r.width >= 250 && r.width <= 720 && r.height >= 110 && r.height <= 560 && vis(a)) box = a;
                else if (box && (r.width > 720 || r.height > 560)) break;
            }
            if (!box) continue;
            const r = box.getBoundingClientRect();
            if (Math.abs((r.left + r.right) / 2 - W / 2) > W * 0.22 || Math.abs((r.top + r.bottom) / 2 - H / 2) > H * 0.3) continue;
            if (br.right < r.right - r.width * 0.4 || br.bottom < r.bottom - r.height * 0.5) continue;
            // bukan popup pemberitahuan: jendela Lampiran/unggah, atau kotak yang berisi isian/formulir
            if (box.querySelector('input[type=file], .el-upload, [class*=upload], input:not([type=hidden]), textarea, select')) continue;
            if (/附件|Foto dari paket|Klik untuk Upload|Attachment/i.test(txt(box))) continue;
            const full = txt(box);
            if (full.replace(txt(b), '').trim().length < 8) continue;   // harus ada kalimat
            if (DEL.test(full)) continue;
            if (box.querySelector('.el-rate, [class*=rate], [class*=star]') || RATE.test(full)) {
                const x = Array.from(box.querySelectorAll(XSEL)).filter(vis)[0];
                if (x) return go(x, 'x', full);
                return {action: 'none', text: full.slice(0, 160)};   // penilaian tanpa X: jangan menekan tombol merah
            }
            return go(b, 'tombol merah', full);
        }

        // 2) Notifikasi pojok kanan atas: kartu berisi 2+ tombol; yang PALING KANAN dan berbingkai merah = Mengerti.
        const cand = [];
        for (const b of btns) {
            const r = b.getBoundingClientRect();
            if (r.top > 320 || r.left < W * 0.6) continue;
            const s = getComputedStyle(b);
            const outline = (red(rgb(s.borderTopColor)) && parseFloat(s.borderTopWidth) >= 1) || red(rgb(s.color));
            if (!outline || red(rgb(s.backgroundColor))) continue;
            let card = null, a = b.parentElement;
            for (let k = 0; a && k < 6; a = a.parentElement, k++) {
                if (a.getBoundingClientRect().width > 480) break;
                const ib = Array.from(a.querySelectorAll(BTN)).filter(vis);
                if (ib.length >= 2) { card = {a: a, ib: ib}; break; }
            }
            if (!card) continue;
            const right = x => x.getBoundingClientRect().right;
            const rm = card.ib.reduce((m, x) => right(x) > right(m) ? x : m);
            if (rm !== b) continue;
            cand.push({b: b, top: r.top, text: txt(card.a)});
        }
        if (cand.length) { cand.sort((x, y) => x.top - y.top); return go(cand[0].b, 'mengerti', cand[0].text); }

        // 3) Komponen dialog standar (Element UI). Hanya teks tombol yang jelas; X sebagai cadangan.
        const skip = /附件|Foto dari paket|Klik untuk Upload|Attachment/i;
        let c = Array.from(document.querySelectorAll(
            '.el-message-box, .el-dialog, .el-notification, [role=dialog], [role=alertdialog]'))
            .filter(vis).filter(el => !skip.test(txt(el)) && !el.querySelector('input[type=file], .el-upload'));
        c = c.filter(a => !c.some(b => b !== a && b.contains(a)));
        const norm = b => txt(b).toLowerCase();
        const LABS = ['mengerti', 'konfirmasi', 'mengonfirmasi', 'confirm', 'got it', '确认', '确定', '知道了', '我知道了'];
        for (const el of c.reverse()) {
            const text = txt(el);
            const bs = Array.from(el.querySelectorAll(BTN)).filter(vis);
            const rating = RATE.test(text);
            if (!rating) {
                for (const lab of LABS) {
                    const b = bs.find(x => norm(x) === lab);
                    if (b) return go(b, lab, text);
                }
            }
            const x = Array.from(el.querySelectorAll(XSEL)).filter(vis)[0];
            if (x) return go(x, 'x', text);
            return {action: 'none', text: text.slice(0, 160)};
        }
        return null;
    }"""

    def settle_popups(self, secs=3.0):
        """Tunggu sebentar dan tutup popup yang muncul terlambat sebelum bot mengisi apa pun.
        Selesai bila 1 detik berturut-turut tidak ada popup, atau waktu habis."""
        t0, quiet, total = time.time(), time.time(), 0
        while time.time() - t0 < secs:
            n = self.dismiss_popups()
            total += n
            if n:
                quiet = time.time()
            elif time.time() - quiet >= 1.0:
                break
            time.sleep(0.25)
        return total

    def popup_info(self):
        """Popup yang masih tampak (tanpa mengklik): dict {action, text} atau None."""
        p = getattr(self, "popup_page", None) or self._page()
        try:
            return p.evaluate(self.JS_POPUP, True)
        except Exception:
            return None

    def ensure_no_popup(self, secs=8.0):
        """Pastikan tidak ada popup di depan halaman SEBELUM mengisi apa pun. Bila popup tetap ada, berhenti
        dengan pesan jelas (jangan mengisi di belakang popup)."""
        self.settle_popups(2.0)
        t0 = time.time()
        r = self.popup_info()
        while r and time.time() - t0 < secs:
            self.dismiss_popups()
            time.sleep(0.4)
            r = self.popup_info()
        if r:
            raise PopupBlocked("Ada popup JMS yang tidak bisa ditutup bot: %s. Tutup popup itu secara manual, "
                               "lalu tekan Mulai lagi." % (r.get("text") or "")[:90])

    def _popup_note(self, r):
        act = r.get("action")
        if act in ("none", "GAGAL ditutup"):
            msg = "PERINGATAN: ada popup yang belum bisa ditutup bot, tutup manual: %s" % (r.get("text") or "")[:90]
        elif act == "x":
            msg = "Popup ditutup dengan tombol X: %s" % (r.get("text") or "")[:90]
        else:
            msg = "Popup ditutup dengan tombol '%s': %s" % (act, (r.get("text") or "")[:90])
        self.popups_closed += 1
        try:
            with open(os.path.join(DATA_DIR, "popup_log.txt"), "a", encoding="utf-8") as fh:
                fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        except Exception:
            pass
        if self.notify:
            try:
                self.notify(msg)
            except Exception:
                pass

    def dismiss_popups(self, max_n=6):
        """Tutup popup yang menghalangi (Konfirmasi / Mengerti / Tutup / X). Mengembalikan jumlah yang ditutup."""
        if getattr(self, "hold_popups", False):  # pratinjau cetak sedang terbuka: jangan ditutup
            return 0
        p = getattr(self, "popup_page", None) or self._page()  # tab Print punya halamannya sendiri
        n, last = 0, None
        for _ in range(max_n):
            try:
                r = p.evaluate(self.JS_POPUP)
            except Exception:
                break
            if not r:
                break
            if r.get("action") == "none":
                try:
                    p.keyboard.press("Escape")
                except Exception:
                    pass
            if last == r.get("text") and n >= 2:  # popup yang sama tidak mau tertutup
                self._popup_note({"action": "GAGAL ditutup", "text": r.get("text")})
                break
            last = r.get("text")
            n += 1
            self._popup_note(r)
            time.sleep(0.35)
        return n

    def retry(self, fn, tries=3):
        """Jalankan aksi; bila gagal (mis. klik terhalang popup), tutup popup lalu ulangi."""
        for k in range(tries):
            try:
                return fn()
            except StopRun:
                raise
            except Exception:
                if k == tries - 1:
                    raise
                self.dismiss_popups()
                time.sleep(0.3)

    ATTACH_RE = re.compile("附件|Foto dari paket|Klik untuk Upload|Attachment")

    def attach_dlg(self):
        """Jendela Attachment Management saja (bukan popup lain yang kebetulan muncul)."""
        return self._page().locator(SEL["dialog"]).filter(has_text=self.ATTACH_RE).last

    def attach_count(self):
        return self._page().locator(SEL["dialog"]).filter(has_text=self.ATTACH_RE).count()

    def mark_toasts(self):
        try:
            self._page().evaluate("document.querySelectorAll('.el-message').forEach(e => e.setAttribute('data-old','1'))")
        except Exception:
            pass

    def error_toast(self):
        """Teks toast gagal/peringatan BARU (bukan sukses), atau '' jika tidak ada."""
        try:
            loc = self._page().locator(".el-message:not([data-old]):not(.el-message--success)")
            for i in range(loc.count()):
                if loc.nth(i).is_visible():
                    return " ".join(loc.nth(i).inner_text().split())[:120]
        except Exception:
            pass
        return ""

    def has_info(self):
        try:
            return bool(self._page().locator(SEL["alamat"]).first.input_value().strip())
        except Exception:
            return False

    def form_empty(self):
        try:
            return self._page().locator(SEL["waybill"]).first.input_value() == ""
        except Exception:
            return False

    def clear_form(self):
        p = self._page()
        p.locator(SEL["clear"]).first.click()
        time.sleep(0.3)

    def recover_after_upload_fail(self):
        """Setelah unggah foto gagal: tutup jendela pemilih file asli yang mungkin nyasar, tutup Attachment Management,
        kosongkan formulir. Bila formulir tidak bisa dikosongkan, hentikan (StopRun)."""
        try:
            if self.dlg_watch:
                self.dlg_watch.check_once(force=True)
        except Exception:
            pass
        time.sleep(0.8)
        self.close_dialog()
        self.clear_form()
        if not self.form_empty():
            raise StopRun("Formulir tidak bisa dikosongkan setelah unggah gagal, hentikan dan periksa manual.")

    # ---- satu AWB ----
    def process_awb(self, item, factor, log):
        p = self._page()
        d = lambda s: time.sleep(s * factor)
        awb = item["awb"]
        self.ensure_no_popup()

        wb = p.locator(SEL["waybill"]).first
        self.retry(lambda: wb.fill(awb, timeout=4000))
        self.dismiss_popups()  # isi kolom tetap berhasil walau ada popup di depan; pastikan popup tertutup
        self.mark_toasts()  # toast lama tidak boleh dianggap hasil pencarian ini
        t0 = time.time()
        self.retry(lambda: p.locator(SEL["search"]).first.click(timeout=4000))
        found, why = False, ""
        for i in range(int(12 / 0.2)):
            time.sleep(0.2)
            if i % 5 == 4:
                self.dismiss_popups()
            if self.has_info():
                found = True
                break
            why = self.error_toast()
            if why:
                time.sleep(0.4)  # beri jeda singkat: info bisa saja tetap terisi
                found = self.has_info()
                break
        elapsed = time.time() - t0
        if not found:
            self.clear_form()
            if not self.form_empty():
                raise StopRun("Formulir tidak bisa dikosongkan, hentikan dan periksa manual.")
            kind = jmstoast.classify(why)
            if jmstoast.registered(kind):             # 084/120/122: sudah pernah diregistrasi retur di JMS -> selesai
                return core.SUDAH_JMS, jmstoast.note_for(kind, why), elapsed
            if kind == jmstoast.NO_SCAN:              # belum ada scan paket bermasalah: tunggu, cek ulang berkala
                return core.MENUNGGU_SCAN, jmstoast.note_for(kind, why), elapsed
            if kind:                                  # jenis toast lain yang dikenal
                return TIDAK_BISA, jmstoast.note_for(kind, why), elapsed
            note = "Informasi paket tidak muncul" + (" (%s)" % why if why else "")
            return TIDAK_BISA, note, elapsed

        # alasan retur
        self.retry(lambda: p.locator(SEL["reason"]).first.click(timeout=4000))
        try:
            p.locator(".el-select-dropdown:visible .el-select-dropdown__item").first.wait_for(
                state="visible", timeout=3000)
        except Exception:
            d(0.5)
        opt = p.locator(".el-select-dropdown:visible .el-select-dropdown__item").filter(
            has_text=item["dropdown"])
        opt = opt.filter(has_text=item["dropdown"])
        exact = None
        for i in range(opt.count()):
            if opt.nth(i).inner_text().strip() == item["dropdown"]:
                exact = opt.nth(i)
                break
        if exact is None:
            return PERIKSA, "Pilihan '%s' tidak ditemukan di dropdown" % item["dropdown"], elapsed
        self.retry(lambda: exact.click(timeout=4000))
        time.sleep(0.1)

        # keterangan: teks asli dari Excel
        # Tampilan JMS baru (Des 2026): kolom keterangan kedua sudah tidak ada -> hanya memilih dropdown.
        if FILL_REMARK and not self.fill_remark(item.get("remark") or item["reason"]):
            return PERIKSA, "Kotak teks Alasan Retur tidak dapat diisi", elapsed

        # lampiran
        try:
            ok, note = self.upload(item["photo"], d)
        except PhotoMissing:
            # Foto AWB tidak ada: keluar dari jendela lampiran, tekan Kosongkan, lanjut AWB berikutnya
            self.close_dialog()
            self.clear_form()
            if not self.form_empty():
                raise StopRun("Formulir tidak bisa dikosongkan, hentikan dan periksa manual.")
            return FOTO_HILANG, "Foto AWB .jpg/.jpeg tidak ditemukan", elapsed
        if not ok:
            # Gagal SEBELUM Simpan (belum ada retur tersimpan): pulihkan halaman lalu minta dicoba ulang otomatis.
            self.recover_after_upload_fail()
            return core.UNGGAH_ULANG, note, elapsed

        # simpan SEKALI saja
        self.dismiss_popups()
        self.retry(lambda: p.locator(SEL["save_new"]).first.click(timeout=4000))
        success = False
        for i in range(75):
            time.sleep(0.2)
            try:
                if p.locator(SEL["success_text"]).first.is_visible(timeout=200):
                    success = True
            except Exception:
                pass
            if success and self.form_empty():
                self.dismiss_popups()
                return BERHASIL, "", elapsed
            # popup pickup dsb. dapat muncul setelah simpan
            if i % 5 == 4:
                self.dismiss_popups()
        if self.form_empty() and success:
            return BERHASIL, "", elapsed
        return PERIKSA, "Hasil simpan belum jelas (notifikasi/formulir). Tidak disimpan ulang.", elapsed

    def fetch_reason_options(self):
        """Buka dropdown Alasan Retur di halaman, baca semua pilihan, lalu tutup (tidak memilih apa pun)."""
        p = self._page()
        self.dismiss_popups()
        self.retry(lambda: p.locator(SEL["reason"]).first.click(timeout=4000))
        item = p.locator(".el-select-dropdown:visible .el-select-dropdown__item")
        item.first.wait_for(state="visible", timeout=4000)
        time.sleep(0.4)
        out = []
        for i in range(item.count()):
            tx = item.nth(i).inner_text().strip()
            if tx and tx not in out:
                out.append(tx)
        try:
            p.keyboard.press("Escape")
        except Exception:
            pass
        return out

    def fill_remark(self, text):
        """Isi kotak teks alasan (teks asli Excel) lalu pastikan isinya benar-benar masuk."""
        p = self._page()
        for key in ("remark", "remark_fallback"):
            try:
                box = p.locator(SEL[key]).last if key == "remark_fallback" else p.locator(SEL[key]).first
                box.wait_for(state="visible", timeout=3000)
                box.fill("")
                box.fill(text)
                if box.input_value().strip() == text.strip():
                    return True
            except Exception:
                continue
        return False

    def dump_debug(self, tag="upload"):
        """Simpan screenshot + HTML jendela terbuka ke Folder Data untuk diagnosis."""
        try:
            p = self._page()
            p.screenshot(path=os.path.join(DATA_DIR, "debug_%s.png" % tag))
            html = ""
            dl = p.locator(SEL["dialog"])
            if dl.count():
                html = dl.last.evaluate("e => e.outerHTML")
            else:
                html = p.locator(SEL["attach_area"]).first.evaluate("e => e.parentElement.outerHTML")
            open(os.path.join(DATA_DIR, "debug_%s.html" % tag), "w", encoding="utf-8").write(html[:60000])
            try:
                lamp = p.evaluate("""() => { const l = Array.from(document.querySelectorAll('label, .el-form-item__label'))
                    .find(e => /lampiran/i.test(e.textContent || '')); const it = l && (l.closest('.el-form-item') || l.parentElement);
                    return it ? it.outerHTML : ''; }""")
                open(os.path.join(DATA_DIR, "debug_lampiran.html"), "w", encoding="utf-8").write(lamp[:20000])
            except Exception:
                pass
        except Exception:
            pass

    JS_SRCS = "els => els.map(e => e.currentSrc || e.src || '')"

    def wait_new(self, get, before, timeout):
        """True jika muncul gambar (src) yang belum ada di daftar 'before'."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if any(s and s not in before for s in get()):
                    return True
            except Exception:
                pass
            time.sleep(0.4)
        return False

    JS_FORM_SIG = """e => {
        const f = e.closest('.el-form-item') || e.parentElement.parentElement;
        const imgs = Array.from(f.querySelectorAll('img')).map(i => i.currentSrc || i.src);
        const bgs = Array.from(f.querySelectorAll('[style*="background-image"]')).map(x => x.getAttribute('style'));
        return JSON.stringify([imgs, bgs, f.innerText]);
    }"""
    JS_DLG_COUNT = """e => e.querySelectorAll('img, .el-upload-list__item, [style*="background-image"]').length"""

    def form_sig(self):
        """Tanda pengenal isi kotak Lampiran di formulir (berubah jika foto baru terpasang)."""
        try:
            return self._page().locator("xpath=//label[contains(.,'Lampiran')]").first.evaluate(self.JS_FORM_SIG)
        except Exception:
            return ""

    def close_dialog(self):
        """Tutup jendela Attachment Management (tombol X, cadangan tombol Escape)."""
        p = self._page()
        try:
            self.dismiss_popups()
            if self.attach_count():
                btn = self.attach_dlg().locator(".el-dialog__headerbtn, .el-dialog__close, [aria-label='Close']")
                if btn.count():
                    btn.first.click(timeout=2000)
                else:
                    p.keyboard.press("Escape")
                time.sleep(0.6)
                if self.attach_count():
                    p.keyboard.press("Escape")
                    time.sleep(0.5)
        except Exception:
            pass

    # Hitung gambar DI BAWAH judul "附件上传" (bagian upload). Foto lama ("Foto dari paket
    # bermasalah", bisa puluhan) ada di ATAS judul itu, jadi tidak mengganggu hitungan.
    JS_TILE = """() => {
        const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
            return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none' && r.bottom > 0 && r.top < innerHeight; };
        const caps = Array.from(document.querySelectorAll('body *')).filter(x =>
            x.children.length === 0 && /^\\s*klik untuk upload\\s*$/i.test(x.textContent || '') && vis(x));
        if (!caps.length) return null;
        const cap = caps[caps.length - 1];
        let tile = null;
        for (let p = cap.parentElement, k = 0; p && k < 4 && !tile; p = p.parentElement, k++) {
            const c = Array.from(p.querySelectorAll('*')).filter(x => x !== cap && !x.contains(cap) && vis(x) &&
                (getComputedStyle(x).borderStyle.indexOf('dashed') >= 0 || /plus|upload/i.test(x.className && x.className.toString())));
            if (c.length) tile = c[0];
        }
        const r = (tile || cap).getBoundingClientRect();
        const cr = cap.getBoundingClientRect();
        const x = r.left + r.width / 2;
        const y = tile ? r.top + r.height / 2 : cr.top - 30;
        return {x: x, y: y, tile: !!tile, caps: caps.length};
    }"""
    JS_UP_INFO = """e => {
        const f = Array.from(e.querySelectorAll('input[type=file]')).map(i => 'accept=' + i.accept + ' multiple=' + i.multiple +
            ' disabled=' + i.disabled + ' parent=' + (i.parentElement ? (i.parentElement.className || i.parentElement.tagName) : ''));
        const m = Array.from(document.querySelectorAll('.el-message, .el-loading-mask')).map(x => (x.className + ':' + (x.innerText || '').trim()).slice(0, 80));
        return 'inputs=[' + f.join(' | ') + '] overlay=[' + m.join(' | ') + ']';
    }"""
    JS_LAMPIRAN = """() => {
        const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
            return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none'; };
        const labs = Array.from(document.querySelectorAll('label, .el-form-item__label, span, div')).filter(e =>
            e.children.length === 0 && /^\\s*\\*?\\s*lampiran\\s*:?\\s*$/i.test(e.textContent || '') && vis(e));
        if (!labs.length) return null;
        const lab = labs[0];
        const item = lab.closest('.el-form-item') || lab.parentElement;
        const all = Array.from(item.querySelectorAll('*')).filter(x => x !== lab && !x.contains(lab) && vis(x));
        const box = all.find(x => getComputedStyle(x).borderStyle.indexOf('dashed') >= 0) ||
                    all.find(x => /upload|attach|folder|file|lampiran/i.test((x.className && x.className.toString()) || '')) ||
                    all.find(x => ['IMG', 'svg', 'I'].includes(x.tagName));
        const target = box || item.querySelector('.el-form-item__content') || item;
        target.scrollIntoView({block: 'center'});
        const r = target.getBoundingClientRect();
        return {x: r.left + r.width / 2, y: r.top + Math.min(r.height / 2, 45), found: !!box};
    }"""
    JS_DLG_SRCS = """e => {
        const out = [];
        e.querySelectorAll('img').forEach(i => { if (i.currentSrc || i.src) out.push(i.currentSrc || i.src); });
        e.querySelectorAll('[style*="background-image"]').forEach(x => out.push(x.style.backgroundImage));
        e.querySelectorAll('.el-upload-list__item').forEach((x, k) => out.push('item:' + k + ':' + (x.className || '')));
        return out;
    }"""
    JS_UP_COUNT = """e => {
        const h = Array.from(e.querySelectorAll('*')).find(x => x.children.length === 0 && /附件上传/.test(x.textContent || ''));
        if (!h) return -1;
        return Array.from(e.querySelectorAll('img')).filter(i => (h.compareDocumentPosition(i) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0).length;
    }"""
    # Jendela lampiran bisa sangat panjang: gulir semua wadah yang bisa digulir ke bawah.
    JS_SCROLL_BOTTOM = """e => {
        const go = x => { if (x.scrollHeight > x.clientHeight + 5) x.scrollTop = x.scrollHeight; };
        Array.from(e.querySelectorAll('*')).forEach(go);
        let a = e;
        while (a) { go(a); a = a.parentElement; }
    }"""

    # Status pemuatan jendela: jumlah gambar, gambar yang belum selesai dimuat, dan apakah
    # ada lapisan loading yang terlihat. Gambar "lazy" dipaksa dimuat sekarang.
    JS_DLG_STATE = """e => {
        const imgs = Array.from(e.querySelectorAll('img'));
        imgs.forEach(i => { if (i.loading === 'lazy') i.loading = 'eager'; });
        const pending = imgs.filter(i => !i.complete).length;
        const mask = Array.from(e.querySelectorAll('.el-loading-mask')).some(m => m.offsetParent !== null);
        return [imgs.length, pending, mask];
    }"""
    # Gambar di bawah judul "附件上传" yang belum selesai dimuat (thumbnail foto baru).
    JS_UP_PENDING = """e => {
        const h = Array.from(e.querySelectorAll('*')).find(x => x.children.length === 0 && /附件上传/.test(x.textContent || ''));
        if (!h) return 0;
        return Array.from(e.querySelectorAll('img')).filter(i => (h.compareDocumentPosition(i) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 && !i.complete).length;
    }"""

    def wait_dialog_ready(self, dlg, timeout=25):
        """Tunggu semua foto di jendela lampiran selesai dimuat (stabil >= 1 detik).
        Mengunggah saat foto masih loading membuat J&T menolak ('Upload Gagal')."""
        t0, ok = time.time(), 0
        while time.time() - t0 < timeout:
            self.dismiss_popups()
            try:
                n, pending, mask = dlg.evaluate(self.JS_DLG_STATE)
            except Exception:
                n, pending, mask = 0, 1, False
            ok = ok + 1 if (pending == 0 and not mask) else 0
            if ok >= 5:
                return True
            time.sleep(0.2)
        return False

    def upload(self, photo, d):
        p = self._page()
        if not photo or not os.path.isfile(photo):
            raise PhotoMissing()
        try:
            sig_before = self.form_sig()
            # 1) buka Attachment Management (附件管理). Teks tombol bisa Mandarin ATAU Indonesia
            #    ("Klik untuk mengelola lampiran"), jadi dicoba beberapa cara bergantian.
            opened = False
            otrace = []

            def open_by_text():
                rx = re.compile(r"点击管理附件|管理附件|mengelola lampiran|kelola lampiran", re.I)
                p.get_by_text(rx).first.click(timeout=2500)

            def open_by_sel(key):
                return lambda: p.locator(SEL[key]).first.click(timeout=2500)

            def open_by_mouse():
                r = p.evaluate(self.JS_LAMPIRAN)
                if not r:
                    raise RuntimeError("kotak Lampiran tidak terlihat")
                p.mouse.click(r["x"], r["y"])

            openers = [("teks_tombol", open_by_text), ("attach_click", open_by_sel("attach_click")),
                       ("attach_area", open_by_sel("attach_area")), ("mouse_kotak_lampiran", open_by_mouse)]
            for _attempt in range(3):
                self.dismiss_popups()  # popup (mis. Penjadwalan) membuat klik apa pun tidak bisa
                for name, fn in openers:
                    try:
                        fn()
                        self.attach_dlg().wait_for(state="visible", timeout=3500)
                        opened = True
                        otrace.append("buka via %s: OK" % name)
                        break
                    except Exception as ex:
                        otrace.append("buka via %s: gagal (%s)" % (name, str(ex).splitlines()[0][:70]))
                        self.dismiss_popups()
                if opened:
                    break
            if not opened:
                try:
                    with open(os.path.join(DATA_DIR, "upload_trace.txt"), "a", encoding="utf-8") as fh:
                        fh.write("%s | %s | JENDELA TIDAK TERBUKA\n  %s\n" % (
                            time.strftime("%H:%M:%S"), os.path.basename(photo), "\n  ".join(otrace)))
                except Exception:
                    pass
                raise RuntimeError("Jendela Attachment Management tidak terbuka (%s)" % otrace[-1])
            dlg = self.attach_dlg()

            # 2) TUNGGU dulu semua foto lama selesai dimuat, baru ambil acuan.
            # (Acuan yang diambil saat foto lama masih loading membuat bot mengira foto lama
            #  yang baru muncul sebagai foto baru, lalu menekan Konfirmasi tanpa mengunggah.)
            self.wait_dialog_ready(dlg)
            stable, last = 0, None
            for _ in range(40):  # jumlah gambar harus stabil minimal 1,5 detik
                try:
                    cur = dlg.evaluate(self.JS_DLG_SRCS)
                except Exception:
                    cur = None
                stable = stable + 1 if (cur is not None and last is not None and len(cur) == len(last)) else 0
                last = cur
                if stable >= 6:
                    break
                time.sleep(0.25)
            self.wait_dialog_ready(dlg)
            base_set = set(dlg.evaluate(self.JS_DLG_SRCS) or [])
            base = 0

            def counter():
                """Jumlah gambar/thumbnail BARU (alamat gambar belum ada saat acuan diambil)."""
                return len([s for s in (dlg.evaluate(self.JS_DLG_SRCS) or []) if s not in base_set])

            last_toast = [""]

            def new_thumb(wait_s):
                """True = thumbnail baru muncul; 'fail' = toast gagal; False = tidak muncul."""
                for _i in range(int(wait_s / 0.2)):
                    time.sleep(0.2)
                    if _i % 5 == 4:
                        self.dismiss_popups()
                    try:
                        if counter() > base:
                            return True
                    except Exception:
                        pass
                    t = self.error_toast().lower()
                    if t and ("gagal" in t or "失败" in t or "fail" in t or "error" in t):
                        last_toast[0] = t
                        return "fail"
                return False

            # Tunggu jendela selesai memuat foto-foto lama sebelum mengunggah.
            self.wait_dialog_ready(dlg)

            # 3) pilih foto. Cara 1: input file tersembunyi (tidak perlu digulir/terlihat).
            # Cara 2-4: klik tombol upload (digulir dulu ke bawah) lalu isi pemilih file.
            dlg.evaluate(self.JS_SCROLL_BOTTOM)

            def via_input():
                fi = dlg.locator("input[type=file]").first
                fi.wait_for(state="attached", timeout=1500)
                fi.set_input_files(photo)

            def via_chooser(get_loc):
                dlg.evaluate(self.JS_SCROLL_BOTTOM)
                loc = get_loc()
                try:
                    loc.scroll_into_view_if_needed(timeout=2000)
                except Exception:
                    pass
                with p.expect_file_chooser(timeout=CHOOSER_WAIT_MS) as fc:
                    loc.click(timeout=3000)
                fc.value.set_files(photo)

            trace = []

            def via_ancestor(level):
                """Klik induk (level ke atas) dari tulisan 'Klik untuk Upload' (kotak '+' biasanya induknya)."""
                dlg.evaluate(self.JS_SCROLL_BOTTOM)
                cap = dlg.locator("text=Klik untuk Upload").first
                loc = cap.locator("xpath=" + "/".join([".."] * level))
                with p.expect_file_chooser(timeout=CHOOSER_WAIT_MS) as fc:
                    loc.click(timeout=3000)
                fc.value.set_files(photo)

            def via_mouse():
                """Klik mouse ASLI tepat di tengah kotak '+' (dicari di seluruh halaman yang terlihat)."""
                last = None
                for _ in range(3):
                    dlg.evaluate(self.JS_SCROLL_BOTTOM)
                    time.sleep(0.3)
                    last = p.evaluate(self.JS_TILE)
                    if last:
                        break
                if not last:
                    raise RuntimeError("kotak '+' tidak terlihat di halaman")
                trace.append("   kotak '+' di (%d,%d) tile=%s kandidat=%d" % (last["x"], last["y"], last["tile"], last["caps"]))
                with p.expect_file_chooser(timeout=CHOOSER_FIRST_MS) as fc:
                    p.mouse.click(last["x"], last["y"])
                fc.value.set_files(photo)

            named = [("mouse_asli_kotak_plus", via_mouse),
                     ("input_file", via_input),
                     ("klik_tulisan", lambda: via_chooser(lambda: dlg.locator("text=Klik untuk Upload").first)),
                     ("induk1", lambda: via_ancestor(1)),
                     ("induk2", lambda: via_ancestor(2)),
                     ("induk3", lambda: via_ancestor(3)),
                     ("img_terakhir", lambda: via_chooser(lambda: dlg.locator("img").last))]
            for sel in (SEL.get("attach_add_list") or []):
                named.append(("sel:" + sel, lambda s=sel: via_chooser(lambda: dlg.locator(s).first)))
            appeared = False
            for _round in range(3):
                self.mark_toasts()
                res, performed = False, 0
                for name, fn in named:
                    try:
                        fn()
                    except Exception as e:
                        trace.append("r%d %s: tidak bisa (%s)" % (_round + 1, name, str(e).splitlines()[0][:80]))
                        try:                             # pemilih file bisa datang terlambat (jaringan lambat): foto bisa saja sudah masuk
                            if counter() > base:
                                trace.append("r%d %s: thumbnail ternyata muncul (terlambat)" % (_round + 1, name))
                                res, performed = True, performed + 1
                                break
                        except Exception:
                            pass
                        continue
                    performed += 1
                    res = new_thumb(15)
                    trace.append("r%d %s: file terkirim -> %s %s" % (_round + 1, name, res, ("[toast: %s]" % last_toast[0]) if res == "fail" else ""))
                    if res is True or res == "fail":
                        break
                    if performed >= 2:  # dua cara sudah mengirim file tanpa hasil: jangan menumpuk unggahan
                        break
                if res is True:
                    appeared = True
                    break
                if res == "fail":  # 'Upload Gagal': tunggu jendela selesai memuat, lalu coba lagi
                    self.wait_dialog_ready(dlg)
                    time.sleep(0.5)
                    continue
                break
            try:
                trace.append("info: " + dlg.evaluate(self.JS_UP_INFO))
            except Exception as e:
                trace.append("info gagal: %s" % str(e).splitlines()[0][:60])
            try:
                with open(os.path.join(DATA_DIR, "upload_trace.txt"), "a", encoding="utf-8") as fh:
                    fh.write("%s | %s | thumbBase=%s now=%s\n  %s\n" % (
                        time.strftime("%H:%M:%S"), os.path.basename(photo), base, counter(),
                        "\n  ".join(trace)))
            except Exception:
                pass
            if not appeared:
                self.dump_debug()
                raise RuntimeError("thumbnail foto baru tidak muncul (%s)" % ("; ".join(trace[-3:]) or "tidak ada cara yang bisa dijalankan"))

            # 4) Konfirmasi (tombol ada di bawah jendela: gulir dulu).
            # Tunggu dulu thumbnail foto baru selesai dimuat (jangan menekan saat masih loading).
            t_load = time.time()
            while time.time() - t_load < 10:
                self.dismiss_popups()
                try:
                    if dlg.evaluate(self.JS_UP_PENDING) == 0:
                        break
                except Exception:
                    break
                time.sleep(0.2)
            d(0.5)
            dlg.evaluate(self.JS_SCROLL_BOTTOM)
            btn = dlg.locator(SEL["attach_confirm"]).first
            try:
                btn.scroll_into_view_if_needed(timeout=2000)
            except Exception:
                pass
            for _try in range(3):
                try:
                    btn.click(timeout=5000)
                    break
                except Exception:
                    if _try == 2:
                        raise
                    self.dismiss_popups()
                    dlg.evaluate(self.JS_SCROLL_BOTTOM)

            # 5) jendela tertutup (ada proses "处理中,请稍候..." beberapa detik)
            for _i in range(120):
                time.sleep(0.25)
                if _i % 4 == 3:
                    self.dismiss_popups()
                if self.attach_count() == 0:
                    break
            else:
                raise RuntimeError("Jendela Attachment Management tidak tertutup setelah Konfirmasi")

            # 6) bukti WAJIB: isi kotak Lampiran di formulir berubah (foto terpasang).
            # Notifikasi 'Operasi berhasil' saja tidak cukup (muncul juga tanpa foto baru).
            for _i in range(60):
                time.sleep(0.25)
                if _i % 4 == 3:
                    self.dismiss_popups()
                if self.form_sig() != sig_before:
                    return True, ""
            self.dump_debug()
            return False, "Foto belum terpasang di kotak Lampiran formulir. Lihat debug_upload.png di Folder Data"
        except Exception as e:
            self.dump_debug()
            return False, "Unggah foto gagal: %s. Lihat debug_upload.png di Folder Data" % str(e).splitlines()[0]
