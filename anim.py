"""Tombol beranimasi halus: warna memudar saat disorot, kilatan singkat saat diklik."""
import tkinter as tk
import uitools


class AnimButton(tk.Label):
    """Tombol datar. kind: 'normal' (biru muda) atau 'accent' (biru neon)."""

    def __init__(self, parent, text, command, palette, kind="normal", font=None):
        self.p = palette
        self.kind = kind
        self.command = command
        self.enabled = True
        self._job = None
        self._cur = self._base()
        super().__init__(parent, text=text, bg=self._cur, fg=self._fg(), padx=14, pady=6,
                         cursor="hand2", bd=0, highlightthickness=1,
                         highlightbackground=self._edge(), font=font)
        self.bind("<Enter>", lambda e: self._go(self._hover()))
        self.bind("<Leave>", lambda e: self._go(self._base()))
        self.bind("<ButtonPress-1>", lambda e: self._go(self._press(), 2))
        self.bind("<ButtonRelease-1>", self._release)

    # --- warna
    def _base(self):
        return self.p["accent"] if self.kind == "accent" else self.p["btn"]

    def _hover(self):
        return self.p["accent_hi"] if self.kind == "accent" else self.p["btn_active"]

    def _press(self):
        return self.p["glow"] if self.kind == "accent" else self.p["accent_hi"]

    def _fg(self):
        return "#ffffff" if self.kind == "accent" else self.p["fg"]

    def _edge(self):
        return self.p["glow"] if self.kind == "accent" else self.p["border"]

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
                self.configure(bg=self._cur)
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
        self.configure(fg=self._fg() if on else self.p["sub"], cursor="hand2" if on else "arrow")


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
