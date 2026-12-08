"""Tampilan B: menu samping gelap, kartu ringkasan berangka besar, judul halaman bersih (tanpa library tambahan)."""
import tkinter as tk

import about_dev
import core

SIDE_BG = "#12141a"
SIDE_FG = "#a9afbb"
SIDE_HOVER = "#1e222b"
GREEN = "#22c55e"
RED = "#ef4444"


class NavButton(tk.Label):
    """Item menu samping: aktif = penuh warna tab, lainnya redup. Antarmuka sama seperti TabButton."""

    def __init__(self, parent, text, command, palette, active, font=None):
        self.p = palette
        self.command = command
        self.active = active
        super().__init__(parent, text="●   " + text, anchor="w", padx=16, pady=11, cursor="hand2", bd=0,
                         font=font, bg=self._bg(False), fg=self._fg())
        self.bind("<Enter>", lambda e: self.configure(bg=self._bg(True)))
        self.bind("<Leave>", lambda e: self.configure(bg=self._bg(False)))
        self.bind("<ButtonRelease-1>", lambda e: self.command() if self.command else None)

    def _bg(self, hover):
        if self.active:
            return self.p["accent_hi"] if hover else self.p["accent"]
        return SIDE_HOVER if hover else SIDE_BG

    def _fg(self):
        return "#ffffff" if self.active else SIDE_FG


def build_sidebar(app, parent, version, font_family):
    """Kolom kiri: logo, nama, tombol tab, tautan pengembang. Mengembalikan (frame, {tab: NavButton})."""
    side = tk.Frame(parent, bg=SIDE_BG, width=214)
    side.pack(side="left", fill="y")
    side.pack_propagate(False)
    head = tk.Frame(side, bg=SIDE_BG)
    head.pack(fill="x", padx=16, pady=(18, 14))
    logo = about_dev.load_image("logo_small.png", app)
    if logo is not None:
        app._side_logo = logo.subsample(2)
        lb = tk.Label(head, image=app._side_logo, bg=SIDE_BG, cursor="hand2")
        lb.pack(anchor="w")
        lb.bind("<Button-1>", lambda e: app.about_dialog())
    tk.Label(head, text=core.APP_NAME, bg=SIDE_BG, fg="#ffffff", font=(font_family, 15, "bold")).pack(anchor="w", pady=(6, 0))
    tk.Label(head, text="by aLeMaX", bg=SIDE_BG, fg="#6b7280", font=(font_family, 9)).pack(anchor="w")
    btns = tk.Frame(side, bg=SIDE_BG)
    btns.pack(fill="x", padx=10, pady=(6, 0))
    foot = tk.Frame(side, bg=SIDE_BG)
    foot.pack(side="bottom", fill="x", padx=16, pady=14)
    dev = tk.Label(foot, text="Tentang Pengembang", bg=SIDE_BG, fg=SIDE_FG, cursor="hand2", anchor="w",
                   font=(font_family, 9, "underline"))
    dev.pack(anchor="w")
    dev.bind("<Button-1>", lambda e: app.developer_dialog())
    tk.Label(foot, text=version, bg=SIDE_BG, fg="#6b7280", font=(font_family, 9)).pack(anchor="w", pady=(4, 0))
    return side, btns


class StatCards(tk.Frame):
    """Empat kartu ringkasan: Total / berhasil / bermasalah / belum, angka besar berwarna."""

    def __init__(self, parent, pal, labels, font_family="Segoe UI"):
        super().__init__(parent, bg=pal["bg"])
        self.vals, self.caps = [], []
        colors = (pal["fg"], GREEN, RED, pal["sub"])
        for i, (cap, col) in enumerate(zip(labels, colors)):
            card = tk.Frame(self, bg=pal["btn"], highlightthickness=1, highlightbackground=pal["border"])
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            self.grid_columnconfigure(i, weight=1, uniform="card")
            c = tk.Label(card, text=cap, bg=pal["btn"], fg=pal["sub"], anchor="w", font=(font_family, 9))
            c.pack(fill="x", padx=14, pady=(10, 0))
            v = tk.Label(card, text="0", bg=pal["btn"], fg=col, anchor="w", font=(font_family, 22, "bold"))
            v.pack(fill="x", padx=14, pady=(0, 8))
            self.caps.append(c)
            self.vals.append(v)

    def set(self, *values):
        for lb, v in zip(self.vals, values):
            try:
                lb.config(text=str(v))
            except Exception:
                pass


class Flow(tk.Frame):
    """Baris tombol yang otomatis turun ke baris berikutnya bila lebar jendela sempit."""

    def __init__(self, parent, pal, gap=6):
        super().__init__(parent, bg=pal["bg"], height=30)
        self.items, self.gap, self._size = [], gap, None
        self.bind("<Configure>", lambda e: self.layout())

    def add(self, w):
        self.items.append(w)
        w.place(x=0, y=0)
        self.after_idle(self.layout)

    def layout(self):
        width = self.winfo_width()
        if width < 60 or not self.items:
            return
        x = y = rowh = 0
        for w in self.items:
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
