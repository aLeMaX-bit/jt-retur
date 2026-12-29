"""Tampilan B: menu samping gelap, kartu bulat, label status berbentuk pil, progress bar gradien.
Dibuat dari widget Tkinter biasa (Canvas) tanpa library tambahan."""
import time
import tkinter as tk
import tkinter.font as tkfont

import about_dev
import core
import uitools
from anim import round_rect

SIDE_BG = "#141518"
SIDE_FG = "#a9afbb"
SIDE_HOVER = "#1f2229"
GREEN = "#4ade80"
RED = "#ff7b7b"
TRACK = "#33363e"


def is_light(color):
    """True bila warna '#rrggbb' terang (tema terang)."""
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        return (r * 299 + g * 587 + b * 114) / 1000 > 140
    except Exception:
        return False


class RoundBox(tk.Canvas):
    """Kartu bulat. Isi ditaruh di self.inner. fit=True: tinggi mengikuti isi."""

    def __init__(self, parent, color, bg, radius=16, pad=12, fit=False):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, height=40)
        self.color, self.radius, self.pad, self.fit = color, radius, pad, fit
        self.inner = tk.Frame(self, bg=color)
        self._win = self.create_window(pad, pad, window=self.inner, anchor="nw")
        self.bind("<Configure>", self._redraw)
        if fit:
            self.inner.bind("<Configure>", self._fit)

    def _fit(self, e=None):
        h = self.inner.winfo_reqheight() + 2 * self.pad
        if abs(int(float(self["height"])) - h) > 1:
            self.configure(height=h)

    def _redraw(self, e=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self.delete("bgshape")
        round_rect(self, 0, 0, w - 1, h - 1, self.radius, fill=self.color, outline=self.color, tags="bgshape")
        self.tag_lower("bgshape")
        self.itemconfigure(self._win, width=max(w - 2 * self.pad, 1),
                           height=max(h - 2 * self.pad, 1) if not self.fit else self.inner.winfo_reqheight())


class NavButton(tk.Canvas):
    """Item menu samping berbentuk pil. Aktif = warna tab. Antarmuka sama seperti TabButton."""

    def __init__(self, parent, text, command, palette, active, font=None, icon=""):
        self.p, self.command, self.active = palette, command, active
        self._text = (icon + "   " if icon else "") + text
        self._font = tkfont.Font(font=font or ("Segoe UI", 11, "bold"))
        self._hover = False
        super().__init__(parent, bg=SIDE_BG, height=self._font.metrics("linespace") + 22, highlightthickness=0,
                         bd=0, cursor="hand2")
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", lambda e: self.command() if self.command else None)

    def _set_hover(self, v):
        self._hover = v
        self._draw()

    def _bg(self, hover):
        if self.active:
            return self.p["accent_hi"] if hover else self.p["accent"]
        return SIDE_HOVER if hover else SIDE_BG

    def _fg(self):
        return "#ffffff" if self.active else SIDE_FG

    def configure(self, cnf=None, **kw):  # dipanggil show_tab (bg/fg) -> cukup gambar ulang
        kw.pop("bg", None)
        kw.pop("fg", None)
        if cnf or kw:
            return super().configure(cnf, **kw)
        self._draw()

    config = configure

    def _draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        self.delete("all")
        col = self._bg(self._hover)
        if col != SIDE_BG:
            round_rect(self, 0, 0, w - 1, h - 1, 14, fill=col, outline=col)
        self.create_text(16, h // 2, text=self._text, anchor="w", fill=self._fg(), font=self._font)


def build_sidebar(app, parent, version, font_family):
    """Kolom kiri: logo, nama, menu, tautan pengembang. Mengembalikan (frame, wadah_menu)."""
    side = tk.Frame(parent, bg=SIDE_BG, width=226)
    side.pack(side="left", fill="y")
    side.pack_propagate(False)
    head = tk.Frame(side, bg=SIDE_BG)
    head.pack(fill="x", padx=18, pady=(20, 16))
    logo = about_dev.load_image("logo_small.png", app)
    if logo is not None:
        app._side_logo = logo.subsample(2)
        lb = tk.Label(head, image=app._side_logo, bg=SIDE_BG, cursor="hand2")
        lb.pack(anchor="center")          # logo dan judul dipusatkan (kiri-kanan seimbang)
        lb.bind("<Button-1>", lambda e: app.about_dialog())
    tk.Label(head, text=core.APP_NAME, bg=SIDE_BG, fg="#ffffff", font=(font_family, 16, "bold")).pack(anchor="center", pady=(6, 0))
    tk.Label(head, text="J&T by aLeMaX", bg=SIDE_BG, fg="#6b7280", font=(font_family, 9)).pack(anchor="center")
    btns = tk.Frame(side, bg=SIDE_BG)
    btns.pack(fill="x", padx=12, pady=(6, 0))
    foot = tk.Frame(side, bg=SIDE_BG)
    foot.pack(side="bottom", fill="x", padx=18, pady=14)
    dev = tk.Label(foot, text="Tentang Pengembang", bg=SIDE_BG, fg=SIDE_FG, cursor="hand2", anchor="w",
                   font=(font_family, 9, "underline"))
    dev.pack(anchor="w")
    dev.bind("<Button-1>", lambda e: app.developer_dialog())
    tk.Label(foot, text="%s · mode gelap" % version, bg=SIDE_BG, fg="#6b7280", font=(font_family, 9)).pack(anchor="w", pady=(4, 0))
    return side, btns


class StatCards(tk.Frame):
    """Empat kartu bulat: Total / berhasil / bermasalah / belum, angka besar berwarna."""

    def __init__(self, parent, pal, labels, font_family="Segoe UI"):
        super().__init__(parent, bg=pal["bg"])
        self.vals = []
        light = is_light(pal["field"])
        colors = (pal["fg"], "#16a34a" if light else GREEN, "#dc2626" if light else RED, pal["sub"])
        for i, (cap, col) in enumerate(zip(labels, colors)):
            box = RoundBox(self, pal["field"], pal["bg"], radius=18, pad=14, fit=True)
            box.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 10, 0))
            self.grid_columnconfigure(i, weight=1, uniform="card")
            tk.Label(box.inner, text=cap, bg=pal["field"], fg=pal["sub"], anchor="w",
                     font=(font_family, 10)).pack(fill="x")
            v = tk.Label(box.inner, text="0", bg=pal["field"], fg=col, anchor="w", font=(font_family, 26, "bold"))
            v.pack(fill="x")
            self.vals.append(v)

    def set(self, *values):
        for lb, v in zip(self.vals, values):
            try:
                lb.config(text=str(v))
            except Exception:
                pass


class ProgressCard(tk.Frame):
    """Kartu progres: teks kegiatan + bilah gradien. Kompatibel dengan config(maximum=, value=)."""

    def __init__(self, parent, pal, font_family="Segoe UI"):
        super().__init__(parent, bg=pal["bg"])
        self.pal, self.max, self.val = pal, 1, 0
        box = RoundBox(self, pal["field"], pal["bg"], radius=18, pad=14, fit=True)
        box.pack(fill="x")
        top = tk.Frame(box.inner, bg=pal["field"])
        top.pack(fill="x")
        # timer digital: mulai saat bot jalan, berhenti saat bot mati / daftar selesai
        self.tmr = tk.Label(top, text="00:00:00", bg=uitools.lerp_hex(pal["field"], pal["bg"], 0.55), fg=pal["sub"],
                            font=("Consolas", 12, "bold"), padx=8, pady=0)
        self.tmr.pack(side="right")
        self.lbl = tk.Label(top, text="", bg=pal["field"], fg=pal["sub"], anchor="w", font=(font_family, 10))
        self.lbl.pack(side="left", fill="x", expand=True)
        self._t0 = None
        self._elapsed = 0.0
        self._watch = None
        self.bar = tk.Canvas(box.inner, height=12, bg=pal["field"], highlightthickness=0, bd=0)
        self.bar.pack(fill="x", pady=(5, 0))
        self.bar.bind("<Configure>", lambda e: self._draw())

    def config(self, **kw):
        if "maximum" in kw:
            self.max = max(float(kw["maximum"]), 1.0)
        if "value" in kw:
            self.val = float(kw["value"])
        self._draw()

    configure = config

    @staticmethod
    def fmt(sec):
        sec = int(max(sec, 0))
        return "%02d:%02d:%02d" % (sec // 3600, sec // 60 % 60, sec % 60)

    def watch(self, is_running):
        """Timer mengikuti fungsi is_running(): menghitung dari 0 saat mulai jalan, membeku saat berhenti."""
        self._watch = is_running
        self.after(300, self._tick)

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            running = bool(self._watch()) if self._watch else False
            now = time.time()
            if running and self._t0 is None:
                self._t0 = now
            elif not running and self._t0 is not None:
                self._elapsed = now - self._t0
                self._t0 = None
            sec = (now - self._t0) if self._t0 is not None else self._elapsed
            self.tmr.config(text=self.fmt(sec), fg=self.pal["accent_hi"] if self._t0 is not None else self.pal["sub"])
        except Exception:
            pass
        try:
            self.after(250, self._tick)
        except Exception:
            pass

    def set_text(self, text):
        try:
            self.lbl.config(text=text)
        except Exception:
            pass

    def _draw(self):
        w = self.bar.winfo_width()
        if w < 20:
            return
        self.bar.delete("all")
        h = 12
        track = uitools.lerp_hex(self.pal["field"], self.pal["sub"], 0.25) if is_light(self.pal["field"]) else TRACK
        round_rect(self.bar, 0, 0, w - 1, h - 1, 6, fill=track, outline=track)
        frac = max(0.0, min(1.0, self.val / self.max))
        fw = int((w - 1) * frac)
        if fw >= 8:
            c1, c2 = self.pal["accent"], self.pal["accent_hi"]
            round_rect(self.bar, 0, 0, fw, h - 1, 6, fill=c1, outline=c1)
            n = max(fw - 12, 0)
            for x in range(6, 6 + n, 2):
                self.bar.create_rectangle(x, 0, x + 2, h, fill=uitools.lerp_hex(c1, c2, (x - 6) / max(n, 1)), outline="")
            round_rect(self.bar, max(fw - 12, 0), 0, fw, h - 1, 6, fill=c2, outline=c2)


def path_box(parent, pal, font_family="Segoe UI"):
    """Kotak bulat berisi satu baris teks (nama file / folder). Mengembalikan (kotak, label)."""
    box = RoundBox(parent, pal["field"], pal["bg"], radius=14, pad=10, fit=True)
    lb = tk.Label(box.inner, text="", bg=pal["field"], fg=pal["sub"], anchor="w", font=(font_family, 10))
    lb.pack(fill="x")
    return box, lb


class Flow(tk.Frame):
    """Baris tombol yang otomatis turun ke baris berikutnya bila lebar jendela sempit."""

    def __init__(self, parent, pal, gap=8):
        super().__init__(parent, bg=pal["bg"], height=30)
        self.items, self.gap, self._size = [], gap, None
        self.hidden = set()                            # id(widget) yang sedang disembunyikan (tetap ada di daftar)
        self.bind("<Configure>", lambda e: self.layout())

    def add(self, w):
        self.items.append(w)
        w.place(x=0, y=0)
        w.bind("<Configure>", lambda e: self.after_idle(self.layout), add="+")   # ukuran tombol berubah (teks baru)
        self.after_idle(self.layout)

    def is_shown(self, w):
        return id(w) not in self.hidden

    def show(self, w, on):
        """Tampilkan/sembunyikan satu isi baris tanpa menghapusnya; sisanya otomatis merapat."""
        if on == self.is_shown(w):
            return
        if on:
            self.hidden.discard(id(w))
            w.place(x=0, y=0)
        else:
            self.hidden.add(id(w))
            w.place_forget()
        self.after_idle(self.layout)

    def layout(self):
        width = self.winfo_width()
        if width < 60 or not self.items:
            return
        x = y = rowh = 0
        for w in self.items:
            if id(w) in self.hidden:
                continue
            rw, rh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x > 0 and x + rw > width:
                x, y, rowh = 0, y + rowh + self.gap, 0
            w.place(x=x, y=y)
            x += rw + self.gap
            rowh = max(rowh, rh)
        h = y + rowh + 2
        if self._size != (width, h):
            self._size = (width, h)
            self.configure(height=h)

    def sep(self, color):
        s = tk.Frame(self, bg=color, width=2, height=24)
        self.add(s)


# ---------------------------------------------------------------- label status berbentuk pil
CHIP_GREEN = ("#173a26", "#4ade80")
CHIP_RED = ("#4a1f22", "#ff7b7b")
CHIP_YELLOW = ("#4a3a12", "#fbbf24")
CHIP_GREY = ("#33363e", "#9aa0ac")
CHIP_GREEN_L = ("#d6f5e0", "#15803d")
CHIP_RED_L = ("#fde0e0", "#b91c1c")
CHIP_YELLOW_L = ("#fdf0c8", "#a16207")
CHIP_GREY_L = ("#e5e7eb", "#4b5563")
_LIGHT_OF = {CHIP_GREEN: CHIP_GREEN_L, CHIP_RED: CHIP_RED_L, CHIP_YELLOW: CHIP_YELLOW_L, CHIP_GREY: CHIP_GREY_L}
_GOOD = ("TERCETAK", "BERHASIL", "DIUNDUH", "SUDAH ADA", "UJI COBA OK", "PRINTED", "SUCCESS", "DOWNLOADED", "OK",
         "BENAR", "CORRECT", "正确")
_BAD = ("TIDAK", "GAGAL", "DUPLIKAT", "ALASAN", "FOTO", "FAIL", "NOT FOUND", "DUPLICATE", "INVALID", "ERROR", "SALAH", "WRONG", "错误")
_WARN = ("PROSES", "PERIKSA", "PERLU", "CHECK", "PROCESSING", "STOP", "待检查")


def chip_colors(status, light=False):
    c = _chip_colors(status)
    return _LIGHT_OF[c] if light else c


def _chip_colors(status):
    s = (status or "").upper()
    if s.startswith("BELUM") or "PENDING" in s or not s:
        return CHIP_GREY
    if any(k in s for k in _BAD):
        return CHIP_RED
    if any(k in s for k in _WARN):
        return CHIP_YELLOW
    if s.startswith("BELUM") or "PENDING" in s or not s:
        return CHIP_GREY
    if any(k in s for k in _GOOD):
        return CHIP_GREEN
    return CHIP_GREY


class ChipLayer:
    """Menggambar label status berbentuk pil di atas kolom status Treeview (hanya baris yang terlihat)."""

    def __init__(self, tv, col_index, font_family="Segoe UI", on_press=None):
        self.tv, self.col, self.on_press = tv, col_index, on_press
        self.font = tkfont.Font(family=font_family, size=9, weight="bold")
        self.pool, self._sig = [], None
        self._tick()

    def _chip(self, i):
        while len(self.pool) <= i:
            c = tk.Canvas(self.tv, highlightthickness=0, bd=0, cursor="arrow")
            c.bind("<Button-1>", lambda e, cv=c: self._click(cv, e))
            self.pool.append(c)
        return self.pool[i]

    def _click(self, cv, e):
        if self.on_press:
            class _E:
                pass
            ev = _E()
            ev.x, ev.y, ev.state = cv.winfo_x() + e.x, cv.winfo_y() + e.y, e.state
            self.on_press(ev)
        return "break"

    def refresh(self):
        tv = self.tv
        cols = list(tv["columns"])
        cname = cols[self.col]
        used = 0
        try:
            if not tv.winfo_ismapped():
                return
            for iid in tv.get_children():
                bb = tv.bbox(iid, cname)
                if not bb:
                    continue
                txt = str(tv.set(iid, cname))
                if not txt:
                    continue
                bgc, fgc = chip_colors(txt, is_light(self._row_bg()))
                x, y, w, h = bb
                if y < 0:
                    continue
                cw = min(self.font.measure(txt) + 22, max(w - 6, 20))
                ch = max(h - 8, 16)
                key = (txt, cw, ch, bgc)
                c = self._chip(used)
                used += 1
                c.configure(width=cw, height=ch, bg=self._row_bg())
                if getattr(c, "_key", None) != key:
                    c._key = key
                    c.delete("all")
                    round_rect(c, 0, 0, cw - 1, ch - 1, ch // 2, fill=bgc, outline=bgc)
                    c.create_text(cw // 2, ch // 2, text=txt, fill=fgc, font=self.font)
                cy = y + (h - ch) // 2
                if cy + ch > tv.winfo_height():
                    used -= 1
                    continue
                c.place(x=x + 4, y=cy)
        except Exception:
            pass
        for c in self.pool[used:]:
            c.place_forget()

    def _row_bg(self):
        try:
            return ttk_lookup(self.tv)
        except Exception:
            return "#23252b"

    def _tick(self):
        try:
            self.refresh()
            self.tv.after(160, self._tick)
        except Exception:
            pass  # tabel sudah dihancurkan


def ttk_lookup(tv):
    from tkinter import ttk
    return ttk.Style(tv).lookup("Treeview", "background") or "#23252b"


def wrap_status(label, margin=24):
    """Teks status di bawah tabel: bila lebih panjang dari lebar jendela, dibungkus ke baris berikutnya (tidak terpotong)."""
    label.bind("<Configure>", lambda e, w=label: w.configure(wraplength=max(200, e.width - margin)), add="+")
    return label
