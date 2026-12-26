"""Petunjuk (tooltip) isi sel tabel yang terpotong: arahkan mouse ke sel, isi lengkapnya tampil di kotak kecil."""
import tkinter as tk
from tkinter import ttk


class CellTip:
    DELAY = 450

    def __init__(self, app, tv):
        self.app, self.tv = app, tv
        self.tip = None
        self.job = None
        self.last = None
        tv.bind("<Motion>", self._motion, add="+")
        for ev in ("<Leave>", "<ButtonPress>", "<MouseWheel>", "<Key>"):
            tv.bind(ev, self._hide, add="+")

    def _hide(self, e=None):
        if self.job is not None:
            try:
                self.tv.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None
        if e is not None and e.type != tk.EventType.Motion:
            self.last = None

    def _motion(self, e):
        try:
            key = (self.tv.identify_row(e.y), self.tv.identify_column(e.x))
        except Exception:
            return
        if key == self.last:
            return
        self._hide()
        self.last = key
        if not key[0] or not key[1]:
            return
        self.job = self.tv.after(self.DELAY, lambda: self._show(key, e.x_root, e.y_root))

    def text_of(self, key):
        row, col = key
        cols = list(self.tv["columns"])
        c = cols[int(col[1:]) - 1]
        return c, str(self.tv.set(row, c))

    def clipped(self, c, text):
        try:
            font = ttk.Style(self.tv).lookup("Treeview", "font") or "TkDefaultFont"
            w = int(self.tv.tk.call("font", "measure", font, text))
            return w + 18 > int(self.tv.column(c, "width"))
        except Exception:
            return False

    def _show(self, key, x, y):
        self.job = None
        try:
            c, text = self.text_of(key)
        except Exception:
            return
        if not text.strip() or not self.clipped(c, text):
            return
        try:
            pal = self.app.pal()
            tip = tk.Toplevel(self.tv)
            tip.overrideredirect(True)
            tip.attributes("-topmost", True)
            box = tk.Frame(tip, bg=pal["border"], padx=1, pady=1)
            box.pack()
            tk.Label(box, text=text, bg=pal["field"], fg=pal["fg"], justify="left", wraplength=520,
                     padx=10, pady=6, font=(self.app.font_family, 10)).pack()
            sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
            tip.update_idletasks()
            w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
            tip.geometry("+%d+%d" % (max(0, min(x + 14, sw - w - 4)), max(0, min(y + 18, sh - h - 4))))
            self.tip = tip
        except Exception:
            self.tip = None
