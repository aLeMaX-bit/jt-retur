"""Alat khusus Windows tanpa pustaka tambahan (ctypes): penutup otomatis jendela pemilih file asli yang nyasar di Chrome JMS,
dan peringatan (bunyi + kedip ikon taskbar). Di sistem selain Windows semuanya diam (tidak melakukan apa-apa).

Penutup jendela pemilih file: bot memakai pencegat pemilih file milik Playwright, jadi jendela pemilih file ASLI tidak
seharusnya muncul. Bila jaringan lambat dan pemilih file baru muncul setelah pencegat habis, jendela asli itu tertinggal dan
memacetkan Chrome. Penjaga ini menutupnya (setara tombol Batal) hanya bila SEMUA syarat terpenuhi:
  - bot sedang bekerja di JMS (penjaga dihidupkan oleh pemanggil lewat `guard_fn`),
  - jendela itu kotak dialog Windows (#32770) berjudul pemilih file,
  - pemiliknya jendela Chrome yang judulnya memuat "JMS",
  - sudah terbuka lebih lama dari masa tenggang (bawaan 3 detik).
Jendela Chrome WhatsApp / Chrome pribadi tidak disentuh."""
import os
import sys
import threading
import time

WM_CLOSE = 0x0010
BM_CLICK = 0x00F5
GW_OWNER = 4
TITLE_KEYS = ("open", "buka", "upload", "unggah", "pilih", "select", "choose", "file", "berkas")
CANCEL_TEXTS = ("cancel", "batal")


def is_file_dialog(cls, title, owner_title):
    """Murni (diuji di mana saja): apakah ini jendela pemilih file asli milik Chrome JMS?"""
    if cls != "#32770":
        return False
    if "jms" not in (owner_title or "").lower():
        return False
    tl = (title or "").lower()
    return any(k in tl for k in TITLE_KEYS)


class Win32Backend:
    """Akses jendela Windows lewat ctypes. Hanya dipakai di Windows."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt = ctypes, wintypes
        self.u = ctypes.windll.user32
        self.proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self.u.GetWindow.restype = wintypes.HWND

    def _text(self, hwnd):
        buf = self.ct.create_unicode_buffer(256)
        self.u.GetWindowTextW(hwnd, buf, 255)
        return buf.value

    def _cls(self, hwnd):
        buf = self.ct.create_unicode_buffer(128)
        self.u.GetClassNameW(hwnd, buf, 127)
        return buf.value

    def enum(self):
        """Daftar jendela dialog terlihat: [dict(hwnd, cls, title, owner_title)]."""
        out = []

        def cb(hwnd, _lp):
            try:
                if self.u.IsWindowVisible(hwnd):
                    cls = self._cls(hwnd)
                    if cls == "#32770":
                        owner = self.u.GetWindow(hwnd, GW_OWNER)
                        out.append(dict(hwnd=int(hwnd), cls=cls, title=self._text(hwnd),
                                        owner_title=self._text(owner) if owner else ""))
            except Exception:
                pass
            return True
        self.u.EnumWindows(self.proc(cb), 0)
        return out

    def close(self, hwnd):
        self.u.PostMessageW(hwnd, WM_CLOSE, 0, 0)

    def exists(self, hwnd):
        return bool(self.u.IsWindow(hwnd) and self.u.IsWindowVisible(hwnd))

    def click_cancel(self, hwnd):
        """Cadangan: tekan tombol Batal/Cancel di dalam dialog."""
        found = []

        def cb(ch, _lp):
            try:
                if self._cls(ch) == "Button" and self._text(ch).replace("&", "").strip().lower() in CANCEL_TEXTS:
                    found.append(ch)
            except Exception:
                pass
            return True
        self.u.EnumChildWindows(hwnd, self.proc(cb), 0)
        for ch in found:
            self.u.SendMessageW(ch, BM_CLICK, 0, 0)
        return bool(found)


class DialogWatch(threading.Thread):
    """Benang pengawas. `guard_fn()` -> True bila bot sedang bekerja di JMS (jendela boleh ditutup).
    `on_close(teks)` dipanggil sesudah jendela ditutup. `backend` dapat diganti untuk pengujian."""

    def __init__(self, guard_fn, on_close=None, backend=None, grace=3.0, poll=0.5, log_path=None, clock=time.time):
        super().__init__(daemon=True)
        self.guard_fn, self.on_close, self.grace, self.poll = guard_fn, on_close, grace, poll
        self.backend = backend
        self.log_path = log_path
        self.clock = clock
        self.first = {}              # hwnd -> waktu pertama terlihat
        self.tried = {}              # hwnd -> waktu penutupan pertama dicoba
        self.closed = 0
        self.stop_ev = threading.Event()

    def _log(self, msg):
        if not self.log_path:
            return
        try:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write("%s | %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
        except Exception:
            pass

    def check_once(self, force=False):
        """Satu putaran pemeriksaan. force=True: abaikan masa tenggang dan penjaga (dipakai saat pemulihan sesudah unggah
        gagal). Mengembalikan jumlah jendela yang ditutup pada putaran ini."""
        if self.backend is None:
            return 0
        now = self.clock()
        if not force and not self.guard_fn():
            self.first.clear()
            self.tried.clear()
            return 0
        try:
            dlgs = [d for d in self.backend.enum() if is_file_dialog(d["cls"], d["title"], d["owner_title"])]
        except Exception:
            return 0
        live = {d["hwnd"] for d in dlgs}
        for h in list(self.first):
            if h not in live:
                self.first.pop(h, None)
                self.tried.pop(h, None)
        n = 0
        for d in dlgs:
            h = d["hwnd"]
            t0 = self.first.setdefault(h, now)
            if not force and now - t0 < self.grace:
                continue
            if h not in self.tried:
                self.tried[h] = now
                try:
                    self.backend.close(h)
                except Exception:
                    pass
                self.closed += 1
                n += 1
                self._log("jendela pemilih file asli ditutup (%s)" % d["title"])
                if self.on_close:
                    try:
                        self.on_close(d["title"])
                    except Exception:
                        pass
            elif now - self.tried[h] >= 2.0:                 # masih ada: tekan tombol Batal
                try:
                    self.backend.click_cancel(h)
                except Exception:
                    pass
                self.tried[h] = now
        return n

    def run(self):
        while not self.stop_ev.is_set():
            try:
                self.check_once()
            except Exception:
                pass
            self.stop_ev.wait(self.poll)


def start_dialog_watch(guard_fn, on_close=None, log_path=None):
    """Hidupkan penjaga bila di Windows; di tempat lain mengembalikan penjaga diam (tanpa backend)."""
    w = DialogWatch(guard_fn, on_close=on_close, log_path=log_path)
    if sys.platform == "win32":
        try:
            w.backend = Win32Backend()
        except Exception:
            w.backend = None
    w.start()
    return w


# ------------------------------------------------------------------ peringatan
def _beep_job(n):
    try:
        import winsound
        for _ in range(n):
            winsound.Beep(1200, 250)
            time.sleep(0.15)
    except Exception:
        pass


def alert(widget=None, beeps=3):
    """Bunyi (di benang terpisah) dan kedipkan ikon taskbar jendela aplikasi. Diam di selain Windows."""
    if sys.platform != "win32":
        return
    threading.Thread(target=_beep_job, args=(beeps,), daemon=True).start()
    try:
        import ctypes
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
        hwnd = ctypes.windll.user32.GetParent(widget.winfo_id()) or widget.winfo_id()
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x0000000F, 6, 0)     # kedip taskbar + jendela
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass
