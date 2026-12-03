"""Kendali jendela Windows untuk Print Resi (pratinjau CLodop 'Preview for Print' dan kotak 'Print').
Hanya memakai ctypes (bawaan Python). Di sistem non-Windows semua fungsi mengembalikan 'tidak ada'."""
import os
import re
import sys
import time

IS_WIN = sys.platform.startswith("win")
if IS_WIN:
    import ctypes
    from ctypes import wintypes
    U = ctypes.windll.user32

PREVIEW_RE = re.compile(r"^\s*preview for print", re.I)
DIALOG_RE = re.compile(r"^\s*(print|cetak)\s*$", re.I)
WM_CLOSE, BM_CLICK = 0x0010, 0x00F5


def _text(h):
    n = U.GetWindowTextLengthW(h)
    buf = ctypes.create_unicode_buffer(n + 2)
    U.GetWindowTextW(h, buf, n + 2)
    return buf.value


def _cls(h):
    buf = ctypes.create_unicode_buffer(256)
    U.GetClassNameW(h, buf, 256)
    return buf.value


def rect(h):
    r = wintypes.RECT()
    U.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def top_windows():
    """[(hwnd, judul, kelas)] semua jendela tingkat atas yang terlihat."""
    out = []
    if not IS_WIN:
        return out
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        if U.IsWindowVisible(h):
            out.append((h, _text(h), _cls(h)))
        return True
    U.EnumWindows(CB(cb), 0)
    return out


def children(h):
    """[(hwnd, kelas, teks, rect)] semua kontrol anak."""
    out = []
    if not IS_WIN:
        return out
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(c, _):
        out.append((c, _cls(c), _text(c), rect(c)))
        return True
    U.EnumChildWindows(h, CB(cb), 0)
    return out


def find_preview():
    for h, t, c in top_windows():
        if PREVIEW_RE.match(t):
            return h
    return None


def find_print_dialog():
    for h, t, c in top_windows():
        if c == "#32770" and DIALOG_RE.match(t):
            return h
    return None


def wait_for(fn, secs, step=0.25):
    end = time.time() + secs
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(step)
    return None


def focus(h):
    try:
        U.ShowWindow(h, 9)  # SW_RESTORE
        U.SetForegroundWindow(h)
    except Exception:
        pass
    time.sleep(0.3)


def close_window(h):
    try:
        U.PostMessageW(h, WM_CLOSE, 0, 0)
    except Exception:
        pass


def click_point(x, y):
    U.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    U.mouse_event(0x0002, 0, 0, 0, 0)  # kiri turun
    time.sleep(0.08)
    U.mouse_event(0x0004, 0, 0, 0, 0)  # kiri naik


def press_enter():
    U.keybd_event(0x0D, 0, 0, 0)
    time.sleep(0.05)
    U.keybd_event(0x0D, 0, 2, 0)


def dump_children(h, path):
    """Catat struktur jendela (kelas/teks/posisi) agar cara pencarian tombol bisa diperbaiki. Tanpa data pribadi."""
    try:
        l, t, r, b = rect(h)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("%s | jendela '%s' kelas=%s ukuran=%dx%d\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), _text(h), _cls(h), r - l, b - t))
            for c, k, tx, rc in children(h)[:80]:
                fh.write("   anak kelas=%s teks='%s' pos=(%d,%d,%d,%d)\n" % (k, tx[:40], rc[0] - l, rc[1] - t, rc[2] - l, rc[3] - t))
    except Exception:
        pass


def find_print_button(h):
    """Cari tombol 'Print' di pratinjau lewat kontrol anak. Return titik layar (x, y) atau None."""
    for c, k, tx, rc in children(h):
        if re.match(r"^&?(print|cetak)$", tx.strip(), re.I) and rc[2] > rc[0] and rc[3] > rc[1]:
            return (rc[0] + rc[2]) // 2, (rc[1] + rc[3]) // 2
    return None


def click_print_button(h, offset=None):
    """Klik tombol Print: otomatis dulu, lalu posisi kalibrasi. Return metode ('otomatis'/'kalibrasi') atau None."""
    focus(h)
    pt = find_print_button(h)
    how = "otomatis"
    if pt is None and offset:
        l, t, _r, _b = rect(h)
        pt, how = (l + offset[0], t + offset[1]), "kalibrasi"
    if pt is None:
        return None
    click_point(*pt)
    return how


def confirm_print_dialog(dlg):
    """Tekan OK pada kotak 'Print' Windows. Tombol OK standar -> BM_CLICK; cadangan: Enter."""
    for c, k, tx, rc in children(dlg):
        if k.lower() == "button" and tx.replace("&", "").strip().lower() in ("ok", "oke", "print", "cetak"):
            U.SendMessageW(c, BM_CLICK, 0, 0)
            return True
    focus(dlg)
    press_enter()
    return True


def calibrate(seconds=8):
    """Baca posisi mouse relatif terhadap jendela pratinjau setelah hitung mundur. Return (dx, dy)."""
    h = find_preview()
    if not h:
        raise RuntimeError("Jendela 'Preview for Print' belum terbuka. Klik Print AWB di JMS dulu.")
    time.sleep(seconds)
    h = find_preview()
    if not h:
        raise RuntimeError("Jendela pratinjau tertutup sebelum kalibrasi selesai.")
    pt = wintypes.POINT()
    U.GetCursorPos(ctypes.byref(pt))
    l, t, r, b = rect(h)
    if not (l <= pt.x <= r and t <= pt.y <= b):
        raise RuntimeError("Mouse tidak berada di dalam jendela pratinjau. Ulangi kalibrasi.")
    try:
        ctypes.windll.kernel32.Beep(1000, 250)
    except Exception:
        pass
    return pt.x - l, pt.y - t
