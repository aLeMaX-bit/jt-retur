"""Uji LOGIKA tampilan Pusat Belajar tanpa Tk asli (Tk tiruan): memastikan kode tampilan tidak salah nama/alur, tombol memanggil
penyimpanan dengan benar. Tampilan sungguhan diuji smoke_gui.py di Windows (CI). Data sintetis."""
import os
import sys
import tempfile
import types
import time

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


class W:
    """Widget tiruan: semua metode no-op; menyimpan konfigurasi teks."""

    def __init__(self, *a, **k):
        self.kw = dict(k)
        self.children_ = []
        self.cmd = k.get("command")
        self.binds = {}
        self.after_calls = []

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return lambda *a, **k: None

    def config(self, **k):
        self.kw.update(k)
    configure = config

    def after(self, ms, fn=None, *a):
        if fn:
            fn(*a)

    def bind(self, ev, fn, *a):
        self.binds[ev] = fn

    def cget(self, k):
        return self.kw.get(k)

    def focus_get(self):
        return None


class Var:
    def __init__(self, value=None, **k):
        self.v = value

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


class Tree(W):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rows, self.sel = {}, []

    def insert(self, parent, idx, iid=None, values=(), tags=()):
        self.rows[iid] = values

    def delete(self, *ids):
        for i in ids:
            self.rows.pop(i, None)
        self.sel = [x for x in self.sel if x in self.rows]

    def get_children(self):
        return tuple(self.rows)

    def exists(self, i):
        return i in self.rows

    def selection_set(self, i):
        self.sel = [i]

    def selection(self):
        return tuple(self.sel)


class Photo:
    def __init__(self, data=None, **k):
        if not data:
            raise ValueError("kosong")
        self.n = len(data)


tk = types.ModuleType("tkinter")
for n in ("Frame", "Label", "Entry", "Checkbutton", "Toplevel"):
    setattr(tk, n, type(n, (W,), {}))
tk.StringVar = tk.BooleanVar = Var
tk.PhotoImage = Photo
ttk = types.ModuleType("tkinter.ttk")
ttk.Treeview = Tree
ttk.Label = type("Label", (W,), {})
fd = types.ModuleType("tkinter.filedialog")
state = {"open": "", "dir": ""}
fd.askopenfilename = lambda **k: state["open"]
fd.askdirectory = lambda **k: state["dir"]
tk.ttk, tk.filedialog = ttk, fd
sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.filedialog": fd})

buttons = []


class Btn(W):
    def __init__(self, parent, text, cmd, *a, **k):
        super().__init__()
        self.text, self.cmd = text, cmd
        buttons.append(self)


class Combo(W):
    def __init__(self, parent, pal, font, values=(), **k):
        super().__init__()
        self.values, self.val = list(values), ""

    def get(self):
        return self.val

    def set(self, v):
        self.val = v

    def current(self, i=None):
        if i is not None:
            self.val = self.values[i]


wb = types.ModuleType("widgets_b")
wb.ComboB = Combo
wb.entry_b = lambda parent, pal, font, var=None, width=30, bg=None: (W(), W())
an = types.ModuleType("anim")
an.AnimButton = Btn
dl = types.ModuleType("dlg_b")
ans = {"yes": True}
dl.messagebox = types.SimpleNamespace(askyesno=lambda *a, **k: ans["yes"], showinfo=lambda *a, **k: None, showwarning=lambda *a, **k: None)
sys.modules.update({"widgets_b": wb, "anim": an, "dlg_b": dl})

import cv2
import numpy as np
import hashlib
import m4_run as RUN
import pod_learn as PL
import podvision as pv
import ui_pod_learn as UPL


def press(text):
    b = [x for x in buttons if x.text == text][-1]
    b.cmd()


PH = tempfile.mkdtemp()


def mk(name, seed):
    p = os.path.join(PH, name)
    rng = np.random.RandomState(abs(hash(seed)) % (2 ** 31))
    cv2.imwrite(p, (rng.rand(300, 200, 3) * 255).astype("uint8"))
    return p


s = PL.get()
ids = [s.record("JY%d" % i, mk("JY%d.jpg" % i, "s%d" % i), d, "ev", "v1") for i, d in enumerate((pv.TOLAK, pv.TIDAK, pv.PERIKSA), 1)]


class App:
    font_family = "Arial"
    db = None

    def pal(self, *a):
        return {"bg": "#000", "fg": "#fff", "field": "#111", "sub": "#888", "btn": "#222", "accent": "#f00"}

    def make_dialog(self, title):
        return Dlg()

    def center(self, d):
        pass


class Dlg(W):
    def focus_get(self):
        return None


app = App()

# ---- PhotoPanel
pnl = UPL.PhotoPanel(W(), app.pal(), "Arial")
pnl.show(s.photo_path(s.get(ids[0])), "JY1")
for _ in range(50):
    if pnl._img is not None:
        break
    time.sleep(0.05)
check("PhotoPanel: foto diuraikan di latar lalu ditampilkan (PNG)", pnl._img is not None and pnl._img.n > 100)
pnl.show("")
check("PhotoPanel: tanpa foto -> teks pengganti", pnl._img is None and pnl.img_lbl.kw.get("text"))
p2 = s.photo_path(s.get(ids[1]))
pnl.preload(p2)
time.sleep(0.4)
check("PhotoPanel: preload mengisi cache (pindah baris instan)", p2 in pnl._cache)
t0 = time.time()
pnl.show(p2)
check("PhotoPanel: foto yang sudah dimuat langsung tampil", pnl._img is not None and time.time() - t0 < 0.2)
badp = os.path.join(PH, "rusak.jpg")
open(badp, "wb").write(b"bukan gambar")
pnl.show(badp)
time.sleep(0.4)
check("PhotoPanel: foto rusak -> pesan 'tidak terbaca', tidak crash", pnl._img is None and "tidak terbaca" in str(pnl.img_lbl.kw.get("text")).lower())
for i in range(12):                                   # cache dibatasi
    pnl._decode(mk("c%d.jpg" % i, "c%d" % i))
check("PhotoPanel: cache dibatasi 8 foto", len(pnl._cache) <= 8)

# ---- WhyBar
saved = []
wbar = UPL.WhyBar(W(), app.pal(), "Arial", on_save=lambda: saved.append(1))
wbar.show(ids[1])
wbar.cb.set(PL.QUICK_REASONS[0] and UPL.t("pl_q1"))
wbar.var.set("tulisan kecil")
wbar._save()
check("WhyBar: alasan (pilihan cepat + teks) tersimpan di baris yang benar", "foto buram" in (s.get(ids[1])["admin_why"] or "") and "tulisan kecil" in s.get(ids[1])["admin_why"] and saved)
wbar.show(ids[2])
wbar.hide()
check("WhyBar: dilewati -> tidak menyimpan apa pun", not s.get(ids[2])["admin_why"])

# ---- layar Peninjauan
rv = UPL.pod_review_window(app)
tvs = [x for x in W.__subclasses__()]
check("Peninjauan: dibuka tanpa galat", rv is not None)
press(UPL.t("pl_agree"))                             # baris pertama (id terbaru = JY3, mesin ragu) -> tak ada yang disetujui
check("Peninjauan: 'Benar' pada foto yang mesin ragu -> tidak menyimpan", s.get(ids[2])["status"] == PL.S_WAIT)
rv.binds  # noqa
keyfn = None
for _ in (0,):
    pass
check("Peninjauan: pintasan 1 dan 2 terpasang", "1" in rv.binds and "2" in rv.binds)
rv.binds["1"](None)                                  # JY3 -> Menolak Menerima Paket
r3 = s.get(ids[2])
check("Pintasan 1: mencatat alasan, status DIKOREKSI (mesin ragu)", r3["admin_dd"] == RUN.DD_TOLAK and r3["status"] == PL.S_FIX, str(r3["status"]))
press(UPL.t("pl_agree"))                             # sekarang baris JY2 (mesin TIDAK) -> setuju
r2 = s.get(ids[1])
check("Benar (setuju mesin): admin_dd = alasan mesin, status BENAR", r2["admin_dd"] == RUN.DD_TIDAK and r2["status"] == PL.S_OK, str((r2["admin_dd"], r2["status"])))
press(UPL.t("pl_reject"))                            # JY1 ditolak
check("Tolak Foto: status DITOLAK", s.get(ids[0])["status"] == PL.S_REJ)

# ---- layar Pusat Belajar
d = UPL.pod_learn_dialog(app)
check("Pusat Belajar: dibuka", d is not None)
press(UPL.t("pl_backup"))
check("Cadangkan Sekarang: berkas cadangan dibuat", len(s.list_backups()) >= 1)
state["dir"] = tempfile.mkdtemp()
ans["yes"] = False
press(UPL.t("pl_export"))
check("Ekspor: privasi ditolak -> tidak ada berkas dibuat", os.listdir(state["dir"]) == [])
ans["yes"] = True
press(UPL.t("pl_export"))
check("Ekspor: dengan persetujuan -> ZIP dibuat", any(f.endswith(".zip") for f in os.listdir(state["dir"])))
bk = s.list_backups()[0]
state["open"] = bk
press(UPL.t("pl_restore"))
check("Pulihkan lewat tombol: berjalan (cadangan pengaman dibuat)", any(f.startswith("pra_pulih") for f in os.listdir(os.path.join(s.dir, "cadangan"))))
print("RINGKAS GAGAL=%s" % FAILS)
sys.exit(1 if FAILS else 0)
