"""Pemilih tanggal (kalender) dan jam untuk Menu 4 > WhatsApp. Tanpa pustaka baru: kanvas + Toplevel gaya ComboB.

Popup memakai mekanisme tutup-sendiri yang sama dengan ComboB (daftar ComboB._OPEN dan kait klik global), jadi tertutup
bila klik di luar, pindah menu, atau dialog dibuka. Isian yang diketik tetap berlaku: tombol ini hanya mengisi
variabel teksnya dengan format yang dibaca m4_wa.parse_date / parse_clock (dd/mm/yyyy dan HH:MM)."""
import calendar
import datetime as dt
import tkinter as tk
from tkinter import font as tkfont

import widgets_b
from i18n import t

COMBO = widgets_b.ComboB


def month_grid(year, month):
    """Baris-baris minggu (Senin dulu); 0 = sel kosong. Murni (diuji tanpa Tk)."""
    return calendar.Calendar(firstweekday=0).monthdayscalendar(year, month)


def shift_month(year, month, delta):
    n = year * 12 + (month - 1) + delta
    return n // 12, n % 12 + 1


def fmt_date(d):
    return d.strftime("%d/%m/%Y")


def fmt_clock(h, m):
    return "%02d:%02d" % (h, m)


def quick_range(kind, today=None):
    """Tombol cepat: 'today' / 'yesterday' / 'last7' -> (mode, tanggal1, tanggal2); mode dipetakan ke m4_wa.MODES."""
    today = today or dt.date.today()
    if kind == "today":
        return "today", today, today
    if kind == "yesterday":
        y = today - dt.timedelta(days=1)
        return "yesterday", y, y
    return "span", today - dt.timedelta(days=6), today


class _PopBtn(tk.Canvas):
    """Tombol kecil ▾ yang membuka popup di bawah `anchor` (kotak isian di sampingnya)."""

    def __init__(self, parent, pal, font, var, anchor=None, bg=None):
        self.p, self.var, self.anchor = pal, var, anchor
        self._font = tkfont.Font(font=font)
        self._pop = None
        self._wid = None
        h = self._font.metrics("linespace") + 8
        super().__init__(parent, width=h + 8, height=h, bg=bg or pal["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonRelease-1>", lambda e: self._toggle())

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8:
            return
        widgets_b.round_rect(self, 0, 0, w - 1, h - 1, 9, fill=self.p["btn"], outline=self.p["btn"])
        self.create_text(w // 2, h // 2, text=self.glyph, fill=self.p["fg"], font=self._font)

    glyph = "\u25BE"

    def _toggle(self):
        if self._pop is not None:
            self._close()
        else:
            self._open()

    def _close(self):
        if self._wid is not None:
            try:
                self.after_cancel(self._wid)
            except Exception:
                pass
            self._wid = None
        if self._pop is not None:
            try:
                self._pop.destroy()
            except Exception:
                pass
        self._pop = None
        try:
            COMBO._OPEN.remove(self)
        except ValueError:
            pass

    def destroy(self):
        self._close()
        super().destroy()

    def _watch(self):
        self._wid = None
        if self._pop is None:
            return
        try:
            top = self.winfo_toplevel()
            gone = (not self.winfo_ismapped()) or top.state() == "iconic" \
                or (top.winfo_rootx(), top.winfo_rooty()) != self._pos0
        except Exception:
            gone = True
        if gone:
            self._close()
            return
        try:
            self._wid = self.after(250, self._watch)
        except Exception:
            self._close()

    def _open(self):
        COMBO.close_all()
        pop = tk.Toplevel(self)
        self._pop = pop
        COMBO._OPEN.append(self)
        if not COMBO._hooked:
            try:
                self.bind_all("<ButtonPress>", COMBO._press_anywhere, add="+")
                COMBO._hooked = True
            except Exception:
                pass
        try:
            top = self.winfo_toplevel()
            self._pos0 = (top.winfo_rootx(), top.winfo_rooty())
        except Exception:
            self._pos0 = (0, 0)
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        edge = tk.Frame(pop, bg=self.p["border"], padx=1, pady=1)
        edge.pack(fill="both", expand=True)
        self.body = tk.Frame(edge, bg=self.p["field"], padx=8, pady=8)
        self.body.pack(fill="both", expand=True)
        self.render()
        self.place_popup()
        pop.bind("<Escape>", lambda e: self._close())
        pop.focus_force()
        self._wid = self.after(250, self._watch)

    def place_popup(self):
        pop = self._pop
        pop.update_idletasks()
        a = self.anchor or self
        w, h = pop.winfo_reqwidth(), pop.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x, y = a.winfo_rootx(), a.winfo_rooty() + a.winfo_height() + 2
        if y + h > sh - 52:                                   # tidak muat di bawah: taruh di atas
            y = max(0, a.winfo_rooty() - h - 2)
        x = max(0, min(x, sw - w - 4))
        pop.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def render(self):
        raise NotImplementedError

    def _label(self, parent, text, cmd=None, bold=False, sel=False, w=None, fg=None):
        pal = self.p
        bg0 = pal["accent"] if sel else pal["field"]
        fnt = tkfont.Font(font=self._font)
        if bold:
            fnt.configure(weight="bold")
        lb = tk.Label(parent, text=text, font=fnt, bg=bg0, fg=(pal.get("accent_fg", "#ffffff") if sel else (fg or pal["fg"])),
                      padx=6, pady=4, width=w or 0, cursor="hand2" if cmd else "arrow")
        lb._fnt = fnt
        if cmd:
            if not sel:
                lb.bind("<Enter>", lambda e, x=lb: x.configure(bg=pal["btn"]))
                lb.bind("<Leave>", lambda e, x=lb, c=bg0: x.configure(bg=c))
            lb.bind("<ButtonRelease-1>", lambda e: cmd())
        return lb


class DatePick(_PopBtn):
    """Kalender bulanan. on_pick(date) dipanggil sesudah tanggal dipilih (mis. mengganti mode rentang)."""

    def __init__(self, parent, pal, font, var, anchor=None, bg=None, on_pick=None):
        self.on_pick = on_pick
        self.ym = None
        super().__init__(parent, pal, font, var, anchor, bg)

    def current_date(self):
        import m4_wa
        return m4_wa.parse_date(self.var.get())

    def _open(self):
        d = self.current_date() or dt.date.today()
        self.ym = (d.year, d.month)
        super()._open()

    def pick(self, d):
        self.var.set(fmt_date(d))
        cb = self.on_pick
        self._close()
        if cb:
            try:
                cb(d)
            except Exception:
                pass

    def move(self, delta):
        self.ym = shift_month(self.ym[0], self.ym[1], delta)
        self.render()
        self.place_popup()

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        y, m = self.ym
        months = t("cal_months").split("|")
        days = t("cal_days").split("|")
        head = tk.Frame(self.body, bg=self.p["field"])
        head.pack(fill="x")
        self._label(head, "\u2039", lambda: self.move(-1), bold=True, w=3).pack(side="left")
        self._label(head, "\u203A", lambda: self.move(1), bold=True, w=3).pack(side="right")
        self._label(head, "%s %d" % (months[m - 1], y), None, bold=True).pack(side="top")
        grid = tk.Frame(self.body, bg=self.p["field"])
        grid.pack(pady=(4, 2))
        for c, name in enumerate(days):
            self._label(grid, name, None, fg=self.p["sub"], w=4).grid(row=0, column=c)
        sel = self.current_date()
        today = dt.date.today()
        for r, week in enumerate(month_grid(y, m), 1):
            for c, day in enumerate(week):
                if not day:
                    continue
                d = dt.date(y, m, day)
                lb = self._label(grid, str(day), (lambda dd=d: self.pick(dd)), sel=(sel == d), w=4,
                                 bold=(d == today))
                lb.grid(row=r, column=c)
        foot = tk.Frame(self.body, bg=self.p["field"])
        foot.pack(fill="x", pady=(4, 0))
        self._label(foot, t("cal_today"), lambda: self.pick(dt.date.today()), bold=True).pack(side="left")


class TimePick(_PopBtn):
    """Pilih jam (00-23) lalu menit (kelipatan 5). Menit memilih sekaligus menutup. Ketik manual tetap bisa."""

    def __init__(self, parent, pal, font, var, anchor=None, bg=None, on_pick=None):
        self.on_pick = on_pick
        self.hm = (0, 0)
        super().__init__(parent, pal, font, var, anchor, bg)

    def _open(self):
        import m4_wa
        self.hm = m4_wa.parse_clock(self.var.get()) or (0, 0)
        super()._open()

    def set_hour(self, h):
        self.hm = (h, self.hm[1])
        self.var.set(fmt_clock(*self.hm))
        self.render()

    def set_minute(self, m):
        self.hm = (self.hm[0], m)
        self.var.set(fmt_clock(*self.hm))
        cb = self.on_pick
        self._close()
        if cb:
            try:
                cb(self.hm)
            except Exception:
                pass

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        tk.Label(self.body, text=t("cal_hour"), bg=self.p["field"], fg=self.p["sub"], font=self._font).pack(anchor="w")
        gh = tk.Frame(self.body, bg=self.p["field"])
        gh.pack()
        for h in range(24):
            self._label(gh, "%02d" % h, (lambda x=h: self.set_hour(x)), sel=(h == self.hm[0]), w=3).grid(row=h // 6, column=h % 6)
        tk.Label(self.body, text=t("cal_minute"), bg=self.p["field"], fg=self.p["sub"], font=self._font).pack(anchor="w", pady=(6, 0))
        gm = tk.Frame(self.body, bg=self.p["field"])
        gm.pack()
        for i, m in enumerate(range(0, 60, 5)):
            self._label(gm, "%02d" % m, (lambda x=m: self.set_minute(x)), sel=(m == self.hm[1]), w=3).grid(row=i // 6, column=i % 6)
