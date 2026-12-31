"""Kotak pesan dan kotak isian bergaya tampilan B (pengganti tkinter.messagebox / simpledialog).
Tanda tangan fungsi sama dengan aslinya, jadi cukup mengganti import."""
import tkinter as tk

import about_dev
from anim import AnimButton, round_rect
from i18n import t

APP = None


def init(app):
    global APP
    APP = app


KINDS = {"info": ("#3b82f6", "i"), "warn": ("#f59e0b", "!"), "error": ("#ef4444", "×"), "ask": ("#8b5cf6", "?")}


def _make(title, parent):
    app = APP
    parent = parent or app
    pal, fam = app.pal(), app.font_family
    try:
        import widgets_b
        widgets_b.ComboB.close_all()
    except Exception:
        pass
    dlg = tk.Toplevel(parent)
    try:
        about_dev.set_icon(dlg)
    except Exception:
        pass
    dlg.title(title)
    dlg.configure(bg=pal["bg"])
    dlg.resizable(False, False)
    try:
        dlg.transient(parent)
    except Exception:
        pass
    return dlg, parent, pal, fam


def _place(dlg, parent):
    dlg.update_idletasks()
    try:
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - dlg.winfo_width()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - dlg.winfo_height()) // 3)
        dlg.geometry("+%d+%d" % (x, y))
    except Exception:
        pass
    try:
        dlg.attributes("-topmost", True)
        dlg.lift()
        dlg.focus_force()
        dlg.grab_set()
    except Exception:
        pass


def _icon(parent, pal, kind):
    col, glyph = KINDS[kind]
    c = tk.Canvas(parent, width=46, height=46, bg=pal["bg"], highlightthickness=0, bd=0)
    c.create_oval(1, 1, 45, 45, fill=col, outline=col)
    c.create_text(23, 23, text=glyph, fill="#ffffff", font=("Segoe UI", 22, "bold"))
    return c


def _msg_area(parent, text, pal, fam, dlg, wrap=430):
    """Teks pesan. Bila teksnya panjang dan tidak muat di layar, tingginya dibatasi dan bisa digulir
    (roda mouse atau scrollbar); tombol di bawah tetap terlihat."""
    import widgets_b
    try:
        maxh = max(160, dlg.winfo_screenheight() - 340)
    except Exception:
        maxh = 400
    host = tk.Frame(parent, bg=pal["bg"])
    cv = tk.Canvas(host, bg=pal["bg"], highlightthickness=0, bd=0, width=wrap + 4, height=10)
    lab = tk.Label(cv, text=text, bg=pal["bg"], fg=pal["fg"], font=(fam, 11), justify="left", anchor="w",
                   wraplength=wrap)
    cv.create_window((0, 0), window=lab, anchor="nw")
    cv.pack(side="left", fill="both", expand=True)
    lab.update_idletasks()
    h = lab.winfo_reqheight()
    cv.configure(height=min(h, maxh), scrollregion=(0, 0, wrap + 4, h))
    if h > maxh:
        sb = widgets_b.ScrollB(host, cv.yview, pal["bg"], width=14)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        wheel = lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
        for w in (cv, lab):
            w.bind("<MouseWheel>", wheel)
        dlg.bind("<MouseWheel>", wheel)
    return host


def _ask(kind, title, message, buttons, parent=None, cancel=None):
    """buttons: [(label, value, accent?)] urutan kiri ke kanan. Mengembalikan value tombol yang diklik."""
    dlg, parent, pal, fam = _make(title, parent)
    res = {"v": cancel}
    outer = tk.Frame(dlg, bg=pal["bg"])
    outer.pack(fill="both", expand=True, padx=24, pady=20)
    row = tk.Frame(outer, bg=pal["bg"])
    row.pack(fill="x")
    _icon(row, pal, kind).pack(side="left", anchor="n")
    _msg_area(row, str(message), pal, fam, dlg).pack(side="left", padx=(16, 0), fill="both", expand=True)
    bt = tk.Frame(outer, bg=pal["bg"])
    bt.pack(side="bottom", fill="x", pady=(22, 0))

    def done(v):
        res["v"] = v
        dlg.destroy()
    first = None
    for label, value, accent in reversed(buttons):
        b = AnimButton(bt, label, lambda v=value: done(v), pal, "accent" if accent else "normal", font=(fam, 10))
        b.pack(side="right", padx=(8, 0))
        if accent:
            first = value
    dlg.bind("<Return>", lambda e: done(first))
    dlg.bind("<Escape>", lambda e: done(cancel))
    dlg.protocol("WM_DELETE_WINDOW", lambda: done(cancel))
    _place(dlg, parent)
    dlg.wait_window()
    return res["v"]


def _ok(): return t("btn_ok")


class messagebox:
    @staticmethod
    def showinfo(title, message, **kw):
        return _ask("info", title, message, [(_ok(), "ok", True)], kw.get("parent"), "ok")

    @staticmethod
    def showwarning(title, message, **kw):
        return _ask("warn", title, message, [(_ok(), "ok", True)], kw.get("parent"), "ok")

    @staticmethod
    def showerror(title, message, **kw):
        return _ask("error", title, message, [(_ok(), "ok", True)], kw.get("parent"), "ok")

    @staticmethod
    def askyesno(title, message, **kw):
        return bool(_ask("ask", title, message, [(t("btn_no"), False, False), (t("btn_yes"), True, True)],
                         kw.get("parent"), False))

    @staticmethod
    def askokcancel(title, message, **kw):
        return bool(_ask("ask", title, message, [(t("cancel"), False, False), (_ok(), True, True)],
                         kw.get("parent"), False))

    @staticmethod
    def askyesnocancel(title, message, **kw):
        return _ask("ask", title, message, [(t("cancel"), None, False), (t("btn_no"), False, False),
                                            (t("btn_yes"), True, True)], kw.get("parent"), None)


class simpledialog:
    @staticmethod
    def askstring(title, prompt, **kw):
        import widgets_b
        dlg, parent, pal, fam = _make(title, kw.get("parent"))
        res = {"v": None}
        outer = tk.Frame(dlg, bg=pal["bg"])
        outer.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(outer, text=prompt, bg=pal["bg"], fg=pal["fg"], font=(fam, 11), justify="left", anchor="w",
                 wraplength=430).pack(fill="x")
        var = tk.StringVar(value=kw.get("initialvalue") or "")
        box, en = widgets_b.entry_b(outer, pal, (fam, 11), var, width=44)
        box.pack(fill="x", pady=(12, 0))
        if kw.get("show"):                              # kolom sandi: isi tertutup (bintang)
            try:
                en.config(show=kw["show"])
            except Exception:
                pass
        bt = tk.Frame(outer, bg=pal["bg"])
        bt.pack(fill="x", pady=(20, 0))

        def done(v):
            res["v"] = v
            dlg.destroy()
        AnimButton(bt, _ok(), lambda: done(var.get()), pal, "accent", font=(fam, 10)).pack(side="right")
        AnimButton(bt, t("cancel"), lambda: done(None), pal, "normal", font=(fam, 10)).pack(side="right", padx=8)
        dlg.bind("<Return>", lambda e: done(var.get()))
        dlg.bind("<Escape>", lambda e: done(None))
        dlg.protocol("WM_DELETE_WINDOW", lambda: done(None))
        _place(dlg, parent)
        en.focus_set()
        en.select_range(0, "end")
        dlg.wait_window()
        return res["v"]
