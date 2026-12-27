"""Tentang Aplikasi dan Tentang Pengembang (identitas aLeMaX)."""
import os
import sys
import tkinter as tk
import webbrowser
from tkinter import ttk

import core
from i18n import t

NAME = "aLeMaX"
DEV = "Ade Haryanto"
POSITION = "Founder & Software Developer"
SLOGAN = "Build Better Together"
TYPE = "Independent Software Developer"
CITY = "Kabupaten Bima, Indonesia"
SINCE = "2026"
WA_SHOW = "085339367461"
WA_INTL = "6285339367461"
EMAIL = "alemax.official@gmail.com"
COPYRIGHT = "© 2026 aLeMaX. All rights reserved."
SOCIAL = (("Facebook", "https://www.facebook.com/share/1CntAEcAVm/"),
          ("Instagram", "https://www.instagram.com/ade_4j"),
          ("GitHub", "https://github.com/aLeMaX-bit"),
          ("TikTok", "https://www.tiktok.com/@ompukus"))


def res_path(name):
    """Lokasi berkas bawaan (assets) baik saat dijalankan dari kode maupun dari EXE PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


def load_image(name, parent=None):
    try:
        return tk.PhotoImage(file=res_path(name), master=parent)
    except Exception:
        return None


def set_icon(win):
    """Pasang logo Dadju Retur di jendela (bilah judul dan bilah tugas)."""
    try:
        win.iconbitmap(res_path("dadju.ico"))
        return
    except Exception:
        pass
    img = load_image("logo_small.png", win)
    if img is not None:
        try:
            win.iconphoto(True, img)
            win._icon_ref = img
        except Exception:
            pass


def _card(parent, title, p):
    f = tk.Frame(parent, bg=p["btn"], highlightthickness=1, highlightbackground=p["border"])
    f.pack(fill="x", pady=(10, 0))
    inner = tk.Frame(f, bg=p["btn"])
    inner.pack(fill="x", padx=14, pady=10)
    tk.Label(inner, text=title.upper(), bg=p["btn"], fg=p["sub"], font=("Segoe UI", 8, "bold")).pack(anchor="w")
    return inner


def _text(parent, txt, p, bold=False, color=None, size=10, wrap=410):
    lb = tk.Label(parent, text=txt, bg=parent["bg"], fg=color or p["fg"], justify="left", anchor="w",
                  font=("Segoe UI", size, "bold" if bold else "normal"), wraplength=wrap)
    lb.pack(anchor="w", pady=(4, 0), fill="x")
    return lb


def developer_dialog(app):
    p = app.pal()
    dlg = app.make_dialog(t("dev_title"))
    set_icon(dlg)
    dlg.resizable(False, True)
    outer = tk.Frame(dlg, bg=p["bg"])
    outer.pack(fill="both", expand=True)
    try:
        _h = max(300, min(640, dlg.winfo_screenheight() - 200))   # layar pendek: tinggi mengikuti layar, isi digulir
    except Exception:
        _h = 640
    cv = tk.Canvas(outer, bg=p["bg"], highlightthickness=0, width=500, height=_h)
    import widgets_b
    sb = widgets_b.ScrollB(outer, cv.yview, p["bg"])
    cv.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    cv.pack(side="left", fill="both", expand=True)
    body = tk.Frame(cv, bg=p["bg"])
    win = cv.create_window((0, 0), window=body, anchor="nw")
    body.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
    cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
    def _wheel(e):
        # Roda mouse harus bekerja di atas label/kartu/tombol mana pun di dalam dialog, bukan hanya di atas kanvas.
        try:
            if body.winfo_reqheight() > cv.winfo_height():
                step = -1 if e.delta > 0 else 1
                cv.yview_scroll(step * 3, "units")
        except Exception:
            pass
        return "break"
    dlg.bind("<MouseWheel>", _wheel)          # semua widget anak ikut (jendela ada di bindtags tiap widget)
    cv.bind("<MouseWheel>", _wheel)
    body.bind("<MouseWheel>", _wheel)
    dlg._wheel_fn = _wheel                    # dipakai uji GUI
    pad = tk.Frame(body, bg=p["bg"])
    pad.pack(fill="both", expand=True, padx=20, pady=16)

    photo = load_image("dev_photo.png", dlg)
    if photo is not None:
        dlg._photo = photo
        tk.Label(pad, image=photo, bg=p["bg"]).pack(pady=(4, 6))
    c = lambda txt, size, bold, color: tk.Label(pad, text=txt, bg=p["bg"], fg=color,
                                                font=("Segoe UI", size, "bold" if bold else "normal")).pack()
    c(NAME, 22, True, p["accent"])
    c(DEV, 15, True, p["fg"])
    c(POSITION, 10, True, p["accent"])
    tk.Label(pad, text="“%s”" % SLOGAN, bg=p["bg"], fg=p["sub"], font=("Segoe UI", 10, "italic")).pack(pady=(4, 0))

    story = _card(pad, t("dev_story_t"), p)
    _text(story, t("dev_story"), p)
    about = _card(pad, t("dev_about_brand"), p)
    _text(about, t("dev_desc"), p)

    info = _card(pad, t("dev_info_t"), p)
    for k, v in ((t("dev_from"), CITY), (t("dev_since"), SINCE), (t("dev_type"), TYPE)):
        r = tk.Frame(info, bg=p["btn"])
        r.pack(fill="x", pady=(5, 0))
        tk.Label(r, text=k, bg=p["btn"], fg=p["sub"], font=("Segoe UI", 10)).pack(side="left")
        tk.Label(r, text=v, bg=p["btn"], fg=p["fg"], font=("Segoe UI", 10, "bold")).pack(side="right")

    ct = _card(pad, t("dev_contact"), p)
    _text(ct, "WhatsApp   " + WA_SHOW, p)
    _text(ct, "Email   " + EMAIL, p)
    row = tk.Frame(ct, bg=p["btn"])
    row.pack(fill="x", pady=(10, 0))
    ttk.Button(row, text=t("dev_wa"), style="Accent.TButton",
               command=lambda: webbrowser.open("https://wa.me/" + WA_INTL)).pack(side="left", padx=(0, 8))
    ttk.Button(row, text=t("dev_mail"), command=lambda: webbrowser.open(
        "mailto:%s?subject=%s" % (EMAIL, "Dadju Retur - Hubungi pengembang"))).pack(side="left")

    fol = _card(pad, t("dev_follow"), p)
    row = tk.Frame(fol, bg=p["btn"])
    row.pack(fill="x", pady=(8, 0))
    for name, url in SOCIAL:
        ttk.Button(row, text=name, command=lambda u=url: webbrowser.open(u)).pack(side="left", padx=(0, 6))

    tk.Label(pad, text=COPYRIGHT, bg=p["bg"], fg=p["sub"], font=("Segoe UI", 9)).pack(pady=(16, 4))
    ttk.Button(pad, text=t("close"), command=dlg.destroy).pack(anchor="e", pady=(4, 0))
    app.center(dlg)


def about_dialog(app, version):
    p = app.pal()
    dlg = app.make_dialog(t("about_title"))
    set_icon(dlg)
    body = ttk.Frame(dlg, padding=22)
    body.pack(fill="both", expand=True)
    logo = load_image("logo_small.png", dlg)
    if logo is not None:
        dlg._logo = logo
        ttk.Label(body, image=logo).pack(pady=(0, 6))
    ttk.Label(body, text=core.APP_NAME, style="Title.TLabel").pack()
    ttk.Label(body, text="%s %s" % (t("version"), version), style="Hint.TLabel").pack(pady=(0, 8))
    ttk.Label(body, text=t("about_desc"), wraplength=380, justify="center").pack(pady=(0, 10))
    ttk.Label(body, text="%s: %s" % (t("data_folder"), core.DATA_DIR), style="Hint.TLabel",
              wraplength=380, justify="left").pack(anchor="w", pady=(6, 0))
    ttk.Label(body, text=COPYRIGHT, style="Hint.TLabel").pack(anchor="w", pady=(4, 0))
    bt = ttk.Frame(body)
    bt.pack(fill="x", pady=(16, 0))
    ttk.Button(bt, text=t("close"), command=dlg.destroy).pack(side="right")
    ttk.Button(bt, text=t("dev_title"), style="Accent.TButton",
               command=lambda: (dlg.destroy(), developer_dialog(app))).pack(side="right", padx=6)
    app.center(dlg)
