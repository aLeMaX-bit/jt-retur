"""Widget tampilan B tambahan: scrollbar bulat, dropdown bulat, radio/centang, kotak isian.
Semuanya Canvas/Tkinter biasa (tanpa library tambahan)."""
import tkinter as tk
import tkinter.font as tkfont

import uitools
from anim import round_rect
from ui_b import RoundBox


def is_light(color):
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        return (r * 299 + g * 587 + b * 114) / 1000 > 140
    except Exception:
        return False


def thumb_colors(bg):
    """(warna normal, warna disorot) untuk gagang scrollbar di atas latar bg (cukup kontras supaya mudah terlihat)."""
    if is_light(bg):
        return uitools.lerp_hex(bg, "#000000", 0.34), uitools.lerp_hex(bg, "#000000", 0.55)
    return uitools.lerp_hex(bg, "#ffffff", 0.40), uitools.lerp_hex(bg, "#ffffff", 0.62)


def track_color(bg):
    """Warna jalur scrollbar: tipis, tetapi terlihat, supaya penggeser mudah ditemukan dan dipegang."""
    return uitools.lerp_hex(bg, "#000000" if is_light(bg) else "#ffffff", 0.07)


MIN_THUMB = 56          # panjang minimal gagang (piksel) supaya mudah dipegang walau resi ribuan


class ScrollB(tk.Canvas):
    """Scrollbar vertikal bulat. Pakai seperti ttk.Scrollbar: command=widget.yview, widget.configure(yscrollcommand=sb.set)."""

    def __init__(self, parent, command, bg, width=22):
        super().__init__(parent, width=width, height=10, bg=bg, highlightthickness=0, bd=0)
        self.command, self.lo, self.hi = command, 0.0, 1.0
        self.c1, self.c2 = thumb_colors(bg)
        self.ctrack = track_color(bg)
        self.user_t = 0.0                  # kapan terakhir pengguna menggeser (untuk 'ikuti baris' pada tabel proses)
        self._hover = self._drag = False
        self._off = 0
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        self._draw()

    def _set_hover(self, v):
        self._hover = v
        self._draw()

    def _geom(self):
        h = max(self.winfo_height(), 1)
        y1 = self.lo * h
        y2 = max(self.hi * h, y1 + MIN_THUMB)
        if y2 > h:
            y1, y2 = max(h - (y2 - y1), 0), h
        return y1, y2, h

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w < 4 or self.hi - self.lo >= 0.9999:
            return
        y1, y2, _ = self._geom()
        col = self.c2 if (self._hover or self._drag) else self.c1
        round_rect(self, 2, 1, w - 2, max(self.winfo_height(), 3) - 1, 8, fill=self.ctrack, outline=self.ctrack)
        round_rect(self, 3, int(y1) + 1, w - 3, int(y2) - 1, 8, fill=col, outline=col)

    def _press(self, e):
        import time
        self.user_t = time.time()
        y1, y2, h = self._geom()
        if y1 <= e.y <= y2:
            self._drag, self._off = True, e.y - y1
        else:
            # klik di jalur: gagang langsung pindah ke sana (lalu bisa diseret), bukan sekadar satu halaman
            self._drag, self._off = True, (y2 - y1) / 2
            self._move(e)
        self._draw()

    def _move(self, e):
        if not self._drag:
            return
        import time
        self.user_t = time.time()
        y1, y2, h = self._geom()
        span = max(h - (y2 - y1), 1)
        top = min(max(e.y - self._off, 0), span)
        self.command("moveto", (top / span) * (1.0 - (self.hi - self.lo)))

    def _release(self, e):
        self._drag = False
        self._draw()

    def watch(self, widget):
        """Roda mouse, papan ketik dan sentuhan pada widget juga dihitung sebagai 'pengguna sedang menggeser'."""
        import time

        def touch(_e=None):
            self.user_t = time.time()
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Prior>", "<Next>", "<Home>", "<End>", "<B1-Motion>"):
            widget.bind(seq, touch, add="+")

    def recent(self, secs=20.0):
        import time
        return (time.time() - self.user_t) < secs


def keep_scroll(tv, fn):
    """Jalankan fn (mengisi ulang tabel) tanpa melempar tampilan ke atas: posisi gulir dipulihkan."""
    try:
        top = tv.yview()[0]
    except Exception:
        top = 0.0
    try:
        return fn()
    finally:
        try:
            tv.update_idletasks()
            if top > 0:
                tv.yview_moveto(top)
        except Exception:
            pass


class ComboB(tk.Canvas):
    """Dropdown bulat (pengganti ttk.Combobox). Mendukung current(), get(), set(), configure(values=),
    textvariable, dan event <<ComboboxSelected>>."""

    def __init__(self, parent, pal, font, values=(), width=16, textvariable=None, bg=None):
        self.p = pal
        self._font = tkfont.Font(font=font)
        self._values = list(values)
        self._index = -1
        self._var = textvariable
        self._pop = None
        w = self._font.measure("0") * width + 44
        h = self._font.metrics("linespace") + 14
        super().__init__(parent, width=w, height=h, bg=bg or pal["bg"], highlightthickness=0, bd=0, cursor="hand2")
        if textvariable is not None:
            v = textvariable.get()
            if v in self._values:
                self._index = self._values.index(v)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonRelease-1>", lambda e: self._toggle())

    def _draw(self, hover=False):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8:
            return
        round_rect(self, 0, 0, w - 1, h - 1, 11, fill=self.p["btn"], outline=self.p["btn"])
        self.create_text(14, h // 2, text=self.get(), anchor="w", fill=self.p["fg"], font=self._font)
        self.create_text(w - 16, h // 2, text="▾", fill=self.p["sub"], font=self._font)

    def get(self):
        if 0 <= self._index < len(self._values):
            return str(self._values[self._index])
        return self._var.get() if self._var is not None else ""

    def current(self, index=None):
        if index is None:
            return self._index
        self._index = int(index)
        if self._var is not None and 0 <= self._index < len(self._values):
            self._var.set(self._values[self._index])
        self._draw()

    def set(self, value):
        self._index = self._values.index(value) if value in self._values else -1
        if self._var is not None:
            self._var.set(value)
        self._draw()

    def configure(self, cnf=None, **kw):
        if "values" in kw:
            self._values = list(kw.pop("values"))
            if self._var is not None and self._var.get() in self._values:
                self._index = self._values.index(self._var.get())
            self._index = min(self._index, len(self._values) - 1)
            self._draw()
        kw.pop("state", None)
        kw.pop("textvariable", None)
        if cnf or kw:
            return super().configure(cnf, **kw)

    config = configure

    def _toggle(self):
        if self._pop is not None:
            self._close()
        else:
            self._open()

    def _close(self):
        if self._pop is not None:
            try:
                self._pop.destroy()
            except Exception:
                pass
        self._pop = None

    def _open(self):
        if not self._values:
            return
        pop = tk.Toplevel(self)
        self._pop = pop
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        edge = tk.Frame(pop, bg=self.p["border"], padx=1, pady=1)
        edge.pack(fill="both", expand=True)
        body = tk.Frame(edge, bg=self.p["field"])
        body.pack(fill="both", expand=True)
        rows = []
        for i, v in enumerate(self._values):
            sel = i == self._index
            lb = tk.Label(body, text=str(v), anchor="w", padx=14, pady=7, font=self._font,
                          bg=self.p["btn_active"] if sel else self.p["field"], fg=self.p["fg"], cursor="hand2")
            lb.pack(fill="x")
            lb.bind("<Enter>", lambda e, w=lb: w.configure(bg=self.p["btn"]))
            lb.bind("<Leave>", lambda e, w=lb, s=sel: w.configure(bg=self.p["btn_active"] if s else self.p["field"]))
            lb.bind("<ButtonRelease-1>", lambda e, k=i: self._pick(k))
            rows.append(lb)
        pop.update_idletasks()
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 2
        w = max(self.winfo_width(), pop.winfo_reqwidth())
        pop.geometry("%dx%d+%d+%d" % (w, pop.winfo_reqheight(), x, y))
        pop.bind("<Escape>", lambda e: self._close())
        pop.bind("<FocusOut>", lambda e: self.after(120, self._lost_focus))
        pop.focus_force()

    def _lost_focus(self):
        try:
            if self._pop is not None and self.focus_displayof() is None:
                self._close()
        except Exception:
            self._close()

    def _pick(self, i):
        self._close()
        self.current(i)
        self.event_generate("<<ComboboxSelected>>")


class ToggleB(tk.Canvas):
    """Radio atau kotak centang bulat dengan teks. kind: 'radio' / 'check'."""

    def __init__(self, parent, pal, font, text, variable, value=None, command=None, kind="radio", bg=None):
        self.p, self.var, self.value, self.command, self.kind = pal, variable, value, command, kind
        self._font = tkfont.Font(font=font)
        self._text = text
        w = self._font.measure(text) + 40
        h = self._font.metrics("linespace") + 12
        super().__init__(parent, width=w, height=h, bg=bg or pal["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self._tr = variable.trace_add("write", lambda *a: self._safe_draw())
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonRelease-1>", self._click)

    def _safe_draw(self):
        try:
            self._draw()
        except Exception:
            pass

    def _on(self):
        v = self.var.get()
        return bool(v) if self.kind == "check" else v == self.value

    def _draw(self):
        self.delete("all")
        h = self.winfo_height()
        if h < 8:
            return
        on, s = self._on(), 18
        y = (h - s) // 2
        col = self.p["accent"] if on else self.p["btn"]
        edge = self.p["accent"] if on else self.p["sub"]
        if self.kind == "radio":
            self.create_oval(2, y, 2 + s, y + s, fill=col, outline=edge, width=2)
            if on:
                self.create_oval(2 + 6, y + 6, 2 + s - 6, y + s - 6, fill="#ffffff", outline="#ffffff")
        else:
            round_rect(self, 2, y, 2 + s, y + s, 6, fill=col, outline=edge, width=2)
            if on:
                self.create_line(2 + 5, y + 9, 2 + 8, y + 13, 2 + 14, y + 5, fill="#ffffff", width=2)
        self.create_text(2 + s + 10, h // 2, text=self._text, anchor="w", fill=self.p["fg"], font=self._font)

    def _click(self, e):
        if self.kind == "check":
            self.var.set(not self.var.get())
        else:
            self.var.set(self.value)
        if self.command:
            self.command()


def radio(parent, pal, font, text, variable, value, command=None, bg=None):
    return ToggleB(parent, pal, font, text, variable, value, command, "radio", bg)


def check(parent, pal, font, text, variable, command=None, bg=None):
    return ToggleB(parent, pal, font, text, variable, None, command, "check", bg)


def entry_b(parent, pal, font, textvariable=None, width=30, bg=None):
    """Kotak isian bulat. Mengembalikan (kotak, entry)."""
    box = RoundBox(parent, pal["btn"], bg or pal["bg"], radius=12, pad=8, fit=True)
    en = tk.Entry(box.inner, textvariable=textvariable, width=width, relief="flat", bd=0, font=font,
                  bg=pal["btn"], fg=pal["fg"], insertbackground=pal["fg"], highlightthickness=0)
    en.pack(fill="x")
    return box, en
