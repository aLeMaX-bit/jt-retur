"""Tombol beranimasi halus: warna memudar saat disorot, kilatan singkat saat diklik."""
import tkinter as tk
import uitools


def round_rect(c, x1, y1, x2, y2, r, **kw):
    """Persegi panjang bersudut bulat di Canvas."""
    r = max(1, min(r, (x2 - x1) // 2, (y2 - y1) // 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


# Warna tetap untuk tombol bermakna: (dasar, sorot, tekan, tulisan). Sama di semua tema.
KIND_COLORS = {
    "red": ("#c62828", "#e53935", "#8e1b1b", "#ffffff"),        # buka Chrome JMS
    "green": ("#2e7d32", "#43a047", "#1b5e20", "#ffffff"),      # buka Chrome WhatsApp
    "gray": ("#6b7280", "#868d9b", "#4b5260", "#ffffff"),       # Hentikan / matikan bot
}


class AnimButton(tk.Canvas):
    """Tombol bulat. kind: 'normal' (abu gelap), 'accent' (warna tab), atau 'red' / 'green' / 'gray' (warna tetap).
    Warna memudar saat disorot."""

    def __init__(self, parent, text, command, palette, kind="normal", font=None, bg=None):
        import tkinter.font as tkfont
        self.p = palette
        self.kind = kind
        self.command = command
        self.enabled = True
        self._job = None
        self._text = text
        self._cur = self._base()
        self._font = tkfont.Font(font=font or ("Segoe UI", 10))
        w = self._font.measure(text) + 34
        h = self._font.metrics("linespace") + 16
        super().__init__(parent, width=w, height=h, bg=bg or palette["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self._draw()
        self.bind("<Enter>", lambda e: self._go(self._hover()))
        self.bind("<Leave>", lambda e: self._go(self._base()))
        self.bind("<ButtonPress-1>", lambda e: self._go(self._press(), 2))
        self.bind("<ButtonRelease-1>", self._release)

    def _draw(self):
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        round_rect(self, 0, 0, w - 1, h - 1, 11, fill=self._cur, outline=self._cur)
        self.create_text(w // 2, h // 2, text=self._text, fill=self._fg() if self.enabled else self.p["sub"], font=self._font)

    # --- warna
    def _base(self):
        if self.kind in KIND_COLORS:
            return KIND_COLORS[self.kind][0]
        return self.p["accent"] if self.kind == "accent" else self.p["btn"]

    def _hover(self):
        if self.kind in KIND_COLORS:
            return KIND_COLORS[self.kind][1]
        return self.p["accent_hi"] if self.kind == "accent" else self.p["btn_active"]

    def _press(self):
        if self.kind in KIND_COLORS:
            return KIND_COLORS[self.kind][2]
        return self.p["glow"] if self.kind == "accent" else self.p["accent_hi"]

    def _fg(self):
        if self.kind in KIND_COLORS:
            return KIND_COLORS[self.kind][3]
        return "#ffffff" if self.kind == "accent" else self.p["fg"]

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self._text = kw.pop("text")
            try:       # lebar tombol mengikuti teks baru (teks Mulai/Hentikan berganti menurut mode)
                super().configure(width=self._font.measure(self._text) + 34)
            except Exception:
                pass
            self._draw()
        if cnf or kw:
            return super().configure(cnf, **kw)

    config = configure

    # --- animasi
    def _go(self, target, steps=6):
        if not self.enabled:
            return
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
        seq = uitools.fade_steps(self._cur, target, steps)

        def tick():
            if not seq:
                self._job = None
                return
            self._cur = seq.pop(0)
            try:
                self._draw()
                self._job = self.after(16, tick)
            except Exception:
                self._job = None
        tick()

    def _release(self, e):
        if not self.enabled:
            return
        self._go(self._hover(), 4)
        try:
            inside = 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()
        except Exception:
            inside = True
        if inside and self.command:
            self.command()

    def set_enabled(self, on):
        self.enabled = on
        self.configure(cursor="hand2" if on else "arrow")
        self._draw()


class TabButton(tk.Label):
    """Tombol tab berwarna: tab aktif penuh warna, tab lain pucat dengan huruf berwarna."""

    def __init__(self, parent, text, command, palette, active, font=None):
        self.p = palette
        self.command = command
        self.active = active
        super().__init__(parent, text=text, padx=22, pady=9, cursor="hand2", bd=0, font=font,
                         bg=self._bg(False), fg=self._fg())
        self.bind("<Enter>", lambda e: self.configure(bg=self._bg(True)))
        self.bind("<Leave>", lambda e: self.configure(bg=self._bg(False)))
        self.bind("<ButtonRelease-1>", lambda e: self.command() if self.command else None)

    def _bg(self, hover):
        if self.active:
            return self.p["accent_hi"] if hover else self.p["accent"]
        return self.p["btn_active"] if hover else self.p["btn"]

    def _fg(self):
        return "#ffffff" if self.active else self.p["accent"]
