"""Uji v0.24 Tahap 4: pencatat login JMS (loginlog.py). Tanpa jaringan/browser; keadaan halaman ditiru."""
import os
import sys
import tempfile
import time

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import loginlog

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


seq = ["none", "ok", "ok", "login", "login", "ok", "none"]
log = []
state = {"i": 0, "idle": True}


def probe():
    r = seq[min(state["i"], len(seq) - 1)]
    state["i"] += 1
    return r


w = loginlog.Watch(probe, lambda: state["idle"], every=0.05, write_fn=lambda m: log.append(m))
w.tick()
check("Browser belum ada: tidak mencatat apa pun", log == [] and w.state == "none")
w.tick()
check("Sesi 'ok' pertama: dicatat sekali, umur mulai dihitung", len(log) == 1 and "sudah masuk" in log[0] and w.since is not None, str(log))
w.tick()
check("Keadaan sama: tidak mencatat ulang", len(log) == 1)
w.since -= 2 * 3600 + 5 * 60                                # sesi sudah 2 jam 5 menit
w.tick()
check("Halaman login muncul: dicatat dengan umur sesi", len(log) == 2 and "halaman login" in log[1] and "2 jam 5 menit" in log[1], str(log[-1]))
w.tick()
check("Login tetap tampil: tidak dicatat ulang", len(log) == 2)
w.tick()
check("Login berhasil: dicatat, sesi baru dimulai", len(log) == 3 and "login berhasil" in log[2] and w.since is not None, str(log[-1]))
w.tick()
check("Browser ditutup: dicatat", len(log) == 4 and "tertutup" in log[3], str(log[-1]))
check("Teks status untuk layar", w.status_text().startswith("JMS:"))

# utas latar: hanya memeriksa saat bot menganggur
state.update(i=1, idle=False)
log2 = []
w2 = loginlog.Watch(probe, lambda: state["idle"], every=0.05, write_fn=lambda m: log2.append(m))
w2.start()
time.sleep(0.4)
check("Bot sibuk: pencatat TIDAK memeriksa halaman", state["i"] == 1 and log2 == [], str(state["i"]))
state["idle"] = True
time.sleep(0.5)
w2.stop()
check("Bot menganggur: pencatat memeriksa dan mencatat", state["i"] > 1 and len(log2) >= 1, str(log2))

# berkas
loginlog.write("uji tulis")
check("Berkas login_log.txt ditulis di Folder Data", os.path.exists(os.path.join(core.DATA_DIR, "login_log.txt")) and loginlog.tail(5)[-1].endswith("uji tulis"))
for _ in range(2000):
    loginlog.write("x" * 300)
check("Berkas dipangkas (tidak membengkak)", os.path.getsize(loginlog.path()) <= loginlog.MAX_BYTES + 4096, str(os.path.getsize(loginlog.path())))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), encoding="utf-8").read()
check("app.py: pencatat dipasang dan menu Riwayat Login ada", "loginlog.Watch(" in src and "login_log_dialog" in src and "w.login_state()" in src)
print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
