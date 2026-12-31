"""Pencatat login JMS (v0.24.0). Mencatat KAPAN halaman login JMS muncul dan berapa lama sesi bertahan, juga saat bot menganggur
(mis. pagi hari). Hanya membaca keadaan halaman (apakah URL /login atau ada kolom sandi); TIDAK membaca atau menyimpan sandi,
TIDAK mengklik apa pun. Berkas: login_log.txt di Folder Data (tanpa data pelanggan)."""
import os
import threading
import time

import core

NAME = "login_log.txt"
MAX_BYTES = 512 * 1024


def path():
    return os.path.join(core.DATA_DIR, NAME)


def write(msg):
    try:
        p = path()
        if os.path.exists(p) and os.path.getsize(p) > MAX_BYTES:             # pangkas: simpan separuh terakhir
            with open(p, encoding="utf-8", errors="ignore") as fh:
                keep = fh.read()[-MAX_BYTES // 2:]
            keep = keep[keep.find("\n") + 1:]
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(keep)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("%s | %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def tail(n=60):
    try:
        with open(path(), encoding="utf-8", errors="ignore") as fh:
            return fh.read().splitlines()[-n:]
    except Exception:
        return []


def fmt_age(sec):
    sec = int(sec)
    return "%d jam %d menit" % (sec // 3600, sec % 3600 // 60) if sec >= 3600 else "%d menit" % (sec // 60)


class Watch:
    """Memeriksa keadaan halaman JMS berkala SAAT BOT MENGANGGUR dan mencatat perubahannya.
    probe() -> 'login' | 'ok' | 'none' (browser/halaman belum ada); idle() -> bool; keduanya dipasang oleh aplikasi."""
    EVERY = 60.0

    def __init__(self, probe, idle, every=None, write_fn=None):
        self.probe, self.idle = probe, idle
        self.every = every or self.EVERY
        self.write = write_fn or write
        self.state = None                # keadaan terakhir yang dicatat
        self.since = None                # waktu sesi 'ok' dimulai (terlihat pertama kali)
        self.last_login = None           # waktu halaman login terakhir terlihat
        self._stop = threading.Event()
        self._th = None

    def note_ok(self, t=None):
        """Dipanggil juga oleh bot lain bila sudah tahu sesi aktif (mis. selesai login)."""
        if self.since is None:
            self.since = t or time.time()

    def tick(self):
        """Satu pemeriksaan (dipanggil dari utas pekerja Chrome JMS). Mengembalikan keadaan."""
        try:
            st = self.probe()
        except Exception:
            st = "none"
        if st == self.state:
            return st
        now = time.time()
        if st == "login":
            age = fmt_age(now - self.since) if self.since else "tidak diketahui (aplikasi baru dibuka)"
            self.write("halaman login JMS muncul (terlihat saat bot menganggur); sesi sebelumnya bertahan sekitar %s" % age)
            self.last_login = now
            self.since = None
        elif st == "ok":
            if self.state == "login":
                self.write("login berhasil; sesi baru dimulai")
            elif self.state in (None, "none"):
                self.write("JMS terbuka dan sudah masuk (sesi mulai dipantau)")
            self.note_ok(now)
        elif st == "none" and self.state in ("ok", "login"):
            self.write("browser/halaman JMS tertutup")
            self.since = None
        self.state = st
        return st

    def status_text(self):
        """Satu baris untuk layar: keadaan terakhir dan umur sesi."""
        if self.state == "login":
            return "JMS: halaman login (sesi habis)"
        if self.state == "ok" and self.since:
            return "JMS: sesi aktif %s" % fmt_age(time.time() - self.since)
        return "JMS: -"

    def _loop(self):
        while not self._stop.wait(self.every):
            try:
                if self.idle():
                    self.tick()
            except Exception:
                pass

    def start(self):
        if self._th is None:
            self._th = threading.Thread(target=self._loop, daemon=True)
            self._th.start()

    def stop(self):
        self._stop.set()
