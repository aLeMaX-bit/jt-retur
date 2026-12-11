"""Mode Tahan Latar: cegah bot melambat saat Chrome di-minimize / tertutup, plus Jendela Mengambang.
Semua fungsi aman dipanggil di non-Windows (tidak melakukan apa-apa)."""
import os
import subprocess
import threading
import time

NT = os.name == "nt"
VISIBLE_ON = True  # diatur dari aplikasi (opsi 'Tahan di latar belakang')

# Halaman JMS dianggap selalu terlihat (sebagian situs menahan kerja saat tab tersembunyi).
# TIDAK dipakai untuk WhatsApp (menghindari tanda "sudah dibaca" palsu).
VISIBLE_JS = """(() => {
  try {
    Object.defineProperty(document, 'visibilityState', {get: () => 'visible', configurable: true});
    Object.defineProperty(document, 'hidden', {get: () => false, configurable: true});
    document.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);
  } catch (e) {}
})();"""


# ---------------------------------------------------------------- proses
def profile_pids(hint):
    """PID chrome.exe yang memakai profil berisi teks `hint` (Chrome pribadi tidak ikut)."""
    if not NT or not hint:
        return []
    h = hint.replace("'", "''")
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -and "
          "($_.CommandLine.IndexOf('%s', [StringComparison]::OrdinalIgnoreCase) -ge 0) } | "
          "ForEach-Object { $_.ProcessId }" % h)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           text=True, timeout=25, creationflags=0x08000000)
        return [int(x) for x in (r.stdout or "").split() if x.strip().isdigit()]
    except Exception:
        return []


def no_power_throttle(pid):
    """Minta Windows tidak membatasi CPU proses ini saat di latar belakang (Mode Efisiensi / EcoQoS)."""
    if not NT:
        return False
    import ctypes
    from ctypes import wintypes

    class STATE(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.OpenProcess(0x0200, False, int(pid))  # PROCESS_SET_INFORMATION
    if not h:
        return False
    try:
        for mask in (0x5, 0x1):  # 0x4 (abaikan resolusi timer) hanya ada di Windows 11
            st = STATE(1, mask, 0)  # StateMask 0 = matikan pembatasan
            if k.SetProcessInformation(h, 4, ctypes.byref(st), ctypes.sizeof(st)):  # ProcessPowerThrottling
                return True
        return False
    finally:
        k.CloseHandle(h)


def apply_no_throttle(hints=()):
    """Terapkan ke Dadju sendiri + Chrome milik aplikasi. Return jumlah proses yang berhasil."""
    n = 0
    pids = [os.getpid()]
    for h in hints:
        pids += profile_pids(h)
    for p in pids:
        try:
            if no_power_throttle(p):
                n += 1
        except Exception:
            pass
    return n


# ---------------------------------------------------------------- cegah tidur
class KeepAwake(threading.Thread):
    """SetThreadExecutionState berlaku per thread, jadi dipegang satu thread khusus."""

    def __init__(self):
        super().__init__(daemon=True)
        self.want = threading.Event()
        self.alive = True
        self.start()

    def run(self):
        if not NT:
            return
        import ctypes
        f = ctypes.windll.kernel32.SetThreadExecutionState
        on = False
        while self.alive:
            if self.want.is_set():
                f(0x80000000 | 0x1 | 0x2)  # ES_CONTINUOUS | SYSTEM_REQUIRED | DISPLAY_REQUIRED
                on = True
            elif on:
                f(0x80000000)  # lepas
                on = False
            time.sleep(1.0)

    def set(self, on):
        (self.want.set if on else self.want.clear)()


class BgGuard:
    """Dipanggil berkala dari aplikasi: aktif selama ada bot yang bekerja."""

    def __init__(self, hints):
        self.hints = tuple(hints)
        self.awake = KeepAwake()
        self.active = False
        self.last = 0.0
        self.busy = False

    def update(self, want):
        self.awake.set(want)
        if want and (not self.active or time.time() - self.last > 30) and not self.busy:
            self.busy = True
            self.last = time.time()
            threading.Thread(target=self._apply, daemon=True).start()
        self.active = want

    def _apply(self):
        try:
            apply_no_throttle(self.hints)
        finally:
            self.busy = False


# ---------------------------------------------------------------- jendela
def _user32():
    """user32 dengan tipe argumen yang benar (tanpa ini, handle/HWND_TOPMOST=-1 terpotong 32-bit di Windows 64-bit)."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    H = wintypes.HWND
    u.IsWindowVisible.argtypes = [H]
    u.GetWindow.argtypes, u.GetWindow.restype = [H, wintypes.UINT], H
    u.GetWindowThreadProcessId.argtypes = [H, ctypes.POINTER(wintypes.DWORD)]
    u.GetClassNameW.argtypes = [H, wintypes.LPWSTR, ctypes.c_int]
    u.GetWindowTextLengthW.argtypes = [H]
    u.ShowWindow.argtypes = [H, ctypes.c_int]
    u.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    return u


def _windows(pids):
    """Jendela Chrome tingkat atas (terlihat, tanpa pemilik) milik PID tertentu."""
    if not NT or not pids:
        return []
    import ctypes
    from ctypes import wintypes
    u = _user32()
    out = []
    pidset = set(pids)
    buf = ctypes.create_unicode_buffer(64)
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        try:
            if not u.IsWindowVisible(hwnd) or u.GetWindow(hwnd, 4):  # GW_OWNER
                return True
            p = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value not in pidset:
                return True
            u.GetClassNameW(hwnd, buf, 64)
            if buf.value == "Chrome_WidgetWin_1" and u.GetWindowTextLengthW(hwnd) > 0:
                out.append(hwnd)
        except Exception:
            pass
        return True
    u.EnumWindows(proc(cb), 0)
    return out


def _workarea():
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def float_windows(hint, on):
    """on=True: jendela kecil di pojok kanan bawah, selalu di atas. on=False: kembali normal di tengah.
    Return jumlah jendela yang diubah."""
    if not NT:
        return 0
    import ctypes
    u = _user32()
    wins = _windows(profile_pids(hint))
    x0, y0, W, H = _workarea()
    n = 0
    for hwnd in wins:
        u.ShowWindow(hwnd, 9)  # SW_RESTORE (lepas dari minimize / maksimal)
        if on:
            w, h = max(int(W * 0.5), 560), max(int(H * 0.55), 380)
            w, h = min(w, W), min(h, H)
            ok = u.SetWindowPos(hwnd, ctypes.c_void_p(-1), x0 + W - w - 8, y0 + H - h - 8, w, h, 0x0040)  # HWND_TOPMOST
        else:
            w, h = int(W * 0.85), int(H * 0.85)
            ok = u.SetWindowPos(hwnd, ctypes.c_void_p(-2), x0 + (W - w) // 2, y0 + (H - h) // 2, w, h, 0x0040)  # NOTOPMOST
        n += 1 if ok else 0
    return n
