"""Menu Format Resi: dua mode (awalan tidak diperiksa / awalan diatur), daftar awalan, kotak contoh."""
import re
import tkinter as tk
from tkinter import ttk

import about_dev
import dlg_b
import resi as R
import widgets_b
from anim import AnimButton
from i18n import t
from ui_extra import _card, _tree

messagebox = dlg_b.messagebox


def resi_dialog(app):
    cfg = dict(R.load())
    cfg["letters"], cfg["digits"] = list(cfg["letters"]), list(cfg["digits"])
    pal, fam = app.pal(), app.font_family
    dlg = tk.Toplevel(app)
    try:
        about_dev.set_icon(dlg)
    except Exception:
        pass
    dlg.title(t("rf_title"))
    dlg.configure(bg=pal["bg"])
    dlg.transient(app)
    sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
    dw, dh = min(900, sw - 40), min(760, sh - 110)
    dlg.geometry("%dx%d+%d+%d" % (dw, dh, max(0, (sw - dw) // 2), max(0, (sh - dh) // 3)))
    dlg.minsize(min(640, dw), min(400, dh))
    bot = tk.Frame(dlg, bg=pal["bg"])
    bot.pack(side="bottom", fill="x", padx=18, pady=12)
    AnimButton(bot, t("rs_close"), dlg.destroy, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="right")
    host = tk.Frame(dlg, bg=pal["bg"])
    host.pack(side="top", fill="both", expand=True)
    cv = tk.Canvas(host, bg=pal["bg"], highlightthickness=0, bd=0)
    vs = widgets_b.ScrollB(host, cv.yview, pal["bg"])
    cv.configure(yscrollcommand=vs.set)
    vs.pack(side="right", fill="y")
    cv.pack(side="left", fill="both", expand=True)
    body = tk.Frame(cv, bg=pal["bg"])
    win = cv.create_window((0, 0), window=body, anchor="nw")
    body.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
    cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
    dlg.bind("<MouseWheel>", lambda e: None if isinstance(e.widget, (ttk.Treeview, tk.Text))
             else cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    def persist():
        R.save(cfg)

    wrap = max(400, dw - 90)
    tk.Label(body, text=t("rf_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 11), justify="left", anchor="w",
             wraplength=wrap).pack(fill="x", padx=18, pady=(14, 6))

    # ---- mode
    cm, mc = _card(body, pal, 14, True)
    cm.pack(fill="x", padx=18, pady=(6, 0))
    tk.Label(mc, text=t("rf_mode"), bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
    vmode = tk.StringVar(value=cfg["mode"])

    def mode_changed():
        cfg["mode"] = vmode.get()
        persist()
    widgets_b.radio(mc, pal, (fam, 10), t("rf_mode_free"), vmode, R.MODE_FREE, mode_changed, bg=pal["field"]).pack(anchor="w", pady=(6, 0))
    tk.Label(mc, text=t("rf_mode_free_d"), bg=pal["field"], fg=pal["sub"], font=(fam, 10), justify="left", anchor="w",
             wraplength=wrap - 30).pack(fill="x", padx=28)
    widgets_b.radio(mc, pal, (fam, 10), t("rf_mode_strict"), vmode, R.MODE_STRICT, mode_changed, bg=pal["field"]).pack(anchor="w", pady=(6, 0))
    tk.Label(mc, text=t("rf_mode_strict_d"), bg=pal["field"], fg=pal["sub"], font=(fam, 10), justify="left", anchor="w",
             wraplength=wrap - 30).pack(fill="x", padx=28)

    # ---- dua daftar awalan
    mid = tk.Frame(body, bg=pal["bg"])
    mid.pack(fill="x", padx=18, pady=(10, 0))
    mid.columnconfigure(0, weight=1, uniform="a")
    mid.columnconfigure(1, weight=1, uniform="a")

    def prefix_card(col, title, key, hint, pattern, norm):
        c, inner = _card(mid, pal, 14, True)
        c.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 6 if col == 0 else 0))
        tk.Label(inner, text=title, bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(inner, text=hint, bg=pal["field"], fg=pal["sub"], font=(fam, 9), anchor="w", justify="left",
                 wraplength=300).pack(fill="x")
        fr, tv = _tree(inner, [("p", title)], [300], 5, pal)
        fr.pack(fill="both", expand=True, pady=8)
        row = tk.Frame(inner, bg=pal["field"])
        row.pack(fill="x")
        sv = tk.StringVar()
        box, en = widgets_b.entry_b(row, pal, (fam, 11), sv, 8, bg=pal["field"])
        box.pack(side="left", padx=(0, 8))

        def fill():
            tv.delete(*tv.get_children())
            for p in cfg[key]:
                tv.insert("", "end", values=(p,))

        def add():
            v = norm(sv.get())
            if not re.fullmatch(pattern, v):
                return messagebox.showwarning(t("rf_title"), t("rf_bad_prefix"), parent=dlg)
            if v in cfg[key]:
                return
            cfg[key].append(v)
            sv.set("")
            persist()
            fill()

        def remove():
            for i in tv.selection():
                v = tv.item(i, "values")[0]
                if str(v) in cfg[key]:
                    cfg[key].remove(str(v))
            persist()
            fill()
        for txt, cmd in ((t("rf_add"), add), (t("rf_del"), remove)):
            b = AnimButton(row, txt, cmd, pal, "normal", font=(fam, 10), bg=pal["field"])
            b.pack(side="left", padx=(0, 8))
        en.bind("<Return>", lambda e: add())
        fill()
        return fill
    fill_l = prefix_card(0, t("rf_letters"), "letters", t("rf_letters_h"), r"[A-Z]{2}", lambda s: s.strip().upper())
    fill_d = prefix_card(1, t("rf_digits"), "digits", t("rf_digits_h"), r"\d{1,3}", lambda s: s.strip())

    def reset():
        if not messagebox.askyesno(t("rf_title"), t("rf_reset_ask"), parent=dlg):
            return
        d = R.default_cfg()
        cfg["letters"], cfg["digits"], cfg["mode"] = d["letters"], d["digits"], d["mode"]
        vmode.set(cfg["mode"])
        persist()
        fill_l()
        fill_d()
    rb = tk.Frame(body, bg=pal["bg"])
    rb.pack(fill="x", padx=18, pady=(8, 0))
    AnimButton(rb, t("rf_reset"), reset, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")

    # ---- kotak contoh
    ct, tc = _card(body, pal, 14, True)
    ct.pack(fill="x", padx=18, pady=(10, 14))
    tk.Label(tc, text=t("rf_test"), bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
    tk.Label(tc, text=t("rf_test_h"), bg=pal["field"], fg=pal["sub"], font=(fam, 9), anchor="w", justify="left",
             wraplength=wrap - 30).pack(fill="x")
    txt = tk.Text(tc, height=4, bg=pal["btn"], fg=pal["fg"], insertbackground=pal["fg"], relief="flat", bd=6,
                  font=(fam, 11), highlightthickness=0)
    txt.pack(fill="x", pady=6)
    fr, tv = _tree(tc, [("r", t("rf_c_resi")), ("h", t("rf_c_res")), ("k", t("rf_c_note"))], [200, 110, 420], 5, pal)
    fr.pack(fill="x", pady=(0, 8))
    sug = {}

    def run_test():
        tv.delete(*tv.get_children())
        sug.clear()
        strict = dict(cfg, mode=R.MODE_STRICT)
        seen = set()
        for raw in re.split(r"[\s,;]+", txt.get("1.0", "end")):
            n = R.normalize(raw)
            if not n or n in seen:
                continue
            seen.add(n)
            ok, why = R.check(n, strict)
            iid = tv.insert("", "end", values=(n, t("rf_ok") if ok else t("rf_bad"), "" if ok else why))
            if not ok:
                s = R.suggest_prefix(n)
                if s:
                    sug[iid] = s

    def add_suggested():
        sel = [i for i in tv.selection() if i in sug]
        if not sel:
            return messagebox.showinfo(t("rf_title"), t("rf_no_sug"), parent=dlg)
        kind, pref = sug[sel[0]]
        key = "letters" if kind == "letters" else "digits"
        if pref in cfg[key]:
            return
        if not messagebox.askyesno(t("rf_title"), t("rf_add_ask", pref), parent=dlg):
            return
        cfg[key].append(pref)
        persist()
        fill_l()
        fill_d()
        run_test()
    row = tk.Frame(tc, bg=pal["field"])
    row.pack(fill="x")
    AnimButton(row, t("rf_check"), run_test, pal, "accent", font=(fam, 10), bg=pal["field"]).pack(side="left", padx=(0, 8))
    AnimButton(row, t("rf_add_this"), add_suggested, pal, "normal", font=(fam, 10), bg=pal["field"]).pack(side="left")
