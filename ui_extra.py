"""Dialog tambahan: Alasan Retur dan Ekspor Laporan (gaya tampilan B)."""
import datetime as dt
import tkinter as tk
from tkinter import ttk, filedialog

import about_dev
import core
import jmsurl
import queue as _queue
import reasons
import registry
import threading
import uitools
import widgets_b
from anim import AnimButton
from dlg_b import messagebox, simpledialog
from i18n import t
from ui_b import RoundBox


def _tree(parent, cols, widths, height=8, pal=None):
    """Tabel dengan scrollbar bulat. pal = palet untuk warna latar scrollbar."""
    fr = tk.Frame(parent, bg=pal["field"])
    tv = ttk.Treeview(fr, columns=[c for c, _ in cols], show="headings", height=height, selectmode="extended")
    sb = widgets_b.ScrollB(fr, tv.yview, pal["field"])
    tv.configure(yscrollcommand=sb.set)
    for (c, title), w in zip(cols, widths):
        tv.heading(c, text=title, anchor="w")
        tv.column(c, width=w, anchor="w")
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return fr, tv


def _btn(app, parent, text, cmd, kind="normal"):
    pal = app.pal()
    b = AnimButton(parent, text, cmd, pal, kind, font=(app.font_family, 10), bg=pal["field"])
    b.pack(side="left", padx=(0, 8))
    return b


def _card(parent, pal, pad=14, fit=False):
    box = RoundBox(parent, pal["field"], pal["bg"], radius=18, pad=pad, fit=fit)
    return box, box.inner


def _lbl(parent, text, pal, fam, bold=False, sub=False, wrap=0, size=10):
    kw = {"wraplength": wrap} if wrap else {}
    return tk.Label(parent, text=text, bg=pal["field"] if parent.cget("bg") == pal["field"] else pal["bg"],
                    fg=pal["sub"] if sub else pal["fg"], anchor="w", justify="left",
                    font=(fam, size, "bold" if bold else "normal"), **kw)


def reasons_dialog(app):
    cfg = reasons.load()
    pal, fam = app.pal(), app.font_family
    dlg = tk.Toplevel(app)
    try:
        about_dev.set_icon(dlg)
    except Exception:
        pass
    dlg.title(t("rs_title"))
    dlg.configure(bg=pal["bg"])
    dlg.transient(app)
    sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
    dw, dh = min(1000, sw - 40), min(820, sh - 110)
    dlg.geometry("%dx%d+%d+%d" % (dw, dh, max(0, (sw - dw) // 2), max(0, (sh - dh) // 3)))
    dlg.minsize(min(640, dw), min(400, dh))
    # Tombol Tutup selalu terlihat di bawah; isi dialog dapat digulir bila layar pendek (mis. 1366x768).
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
    dlg.bind("<MouseWheel>", lambda e: None if isinstance(e.widget, ttk.Treeview)
             else cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
    excel_items = []   # alasan unik dari Excel
    persist = lambda: reasons.save(cfg)

    tk.Label(body, text=t("rs_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 11), justify="left", anchor="w",
             wraplength=max(400, dw - 80)).pack(fill="x", padx=18, pady=(14, 6))

    mid = tk.Frame(body, bg=pal["bg"])
    mid.pack(fill="both", expand=True, padx=18)
    mid.columnconfigure(0, weight=1, uniform="a")
    mid.columnconfigure(2, weight=1, uniform="a")
    mid.rowconfigure(0, weight=1)

    cl, left = _card(mid, pal, 14, True)
    cl.grid(row=0, column=0, sticky="nsew")
    tk.Label(left, text=t("rs_excel_col"), bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
    f1, tv_x = _tree(left, [("r", t("rs_excel_col"))], [380], 7, pal)
    f1.pack(fill="both", expand=True, pady=8)
    lb = tk.Frame(left, bg=pal["field"])
    lb.pack(fill="x")

    center = tk.Frame(mid, bg=pal["bg"])
    center.grid(row=0, column=1, padx=10)

    cr, right = _card(mid, pal, 14, True)
    cr.grid(row=0, column=2, sticky="nsew")
    tk.Label(right, text=t("rs_jms_col"), bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
    f2, tv_j = _tree(right, [("j", t("rs_jms_col"))], [380], 7, pal)
    f2.pack(fill="both", expand=True, pady=8)
    rb = tk.Frame(right, bg=pal["field"])
    rb.pack(fill="x")

    cp, pairc = _card(body, pal, 14, True)
    cp.pack(fill="both", expand=True, padx=18, pady=(10, 0))
    tk.Label(pairc, text=t("rs_pairs"), bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
    f3, tv_p = _tree(pairc, [("k", t("rs_kw_col")), ("j", t("rs_jms_col"))], [420, 420], 3, pal)
    f3.pack(fill="both", expand=True, pady=8)
    pb = tk.Frame(pairc, bg=pal["field"])
    pb.pack(fill="x")

    # ---- tabel
    def fill_x():
        tv_x.delete(*tv_x.get_children())
        for s in excel_items:
            tv_x.insert("", "end", values=(s,))

    def fill_j():
        tv_j.delete(*tv_j.get_children())
        for s in cfg["jms_options"]:
            tv_j.insert("", "end", values=(s,))

    def fill_p():
        tv_p.delete(*tv_p.get_children())
        for i, p in enumerate(cfg["pairs"]):
            tv_p.insert("", "end", iid="p%d" % i, values=(p["keyword"], p["jms"]))

    def sel_val(tv):
        s = tv.selection()
        return tv.item(s[0], "values") if s else None

    def put_pair(kw, jms):
        kw = reasons.norm(kw)
        if not kw or not jms:
            return
        for p in cfg["pairs"]:
            if p["keyword"] == kw:
                if p["jms"] == jms:
                    return
                if not messagebox.askyesno(t("rs_title"), t("rs_dup_warn", kw, p["jms"]), parent=dlg):
                    return
                p["jms"] = jms
                persist()
                fill_p()
                return
        cfg["pairs"].append({"keyword": kw, "jms": jms})
        persist()
        fill_p()

    # ---- aksi kiri
    def detect():
        if not app.excel:
            messagebox.showinfo(t("rs_title"), t("rs_no_excel"), parent=dlg)
            return
        try:
            rows = core.read_excel(app.excel)
        except Exception as e:
            app.on_error(t("rs_title"), e)
            return
        seen = []
        for r in rows:
            s = (r["reason"] or "").strip()
            if s and s not in seen:
                seen.append(s)
        excel_items[:] = seen
        fill_x()
        app.log(t("rs_detected", len(seen)))

    def paste():
        try:
            raw = dlg.clipboard_get()
        except Exception:
            return
        for line in raw.splitlines():
            s = line.split("\t")[0].strip()
            if s and s not in excel_items:
                excel_items.append(s)
        fill_x()

    def pair():
        x, j = sel_val(tv_x), sel_val(tv_j)
        if not x or not j:
            messagebox.showinfo(t("rs_title"), t("rs_need_both"), parent=dlg)
            return
        put_pair(x[0], j[0])

    # ---- aksi kanan
    def fetch():
        if not app.worker:
            messagebox.showinfo(t("rs_title"), t("rs_fetch_need"), parent=dlg)
            return
        app.log(t("rs_fetching"))

        def job():
            try:
                opts = app.worker.fetch_reason_options()
            except Exception as e:
                msg = str(e)
                app.after(0, lambda m=msg: messagebox.showerror(t("rs_title"), t("rs_fetch_fail", m), parent=dlg))
                return

            def apply():
                if opts:
                    cfg["jms_options"] = opts
                    persist()
                    fill_j()
                    refresh_combos()
                app.log(t("rs_fetched", len(opts)))
            app.after(0, apply)
        app.worker.submit(job)

    def add_jms():
        s = simpledialog.askstring(t("rs_title"), t("rs_jms_col") + ":", parent=dlg)
        if s and s.strip() and s.strip() not in cfg["jms_options"]:
            cfg["jms_options"].append(s.strip())
            persist()
            fill_j()
            refresh_combos()

    # ---- aksi bawah
    def add_pair():
        kw = simpledialog.askstring(t("rs_title"), t("rs_kw_prompt"), parent=dlg)
        j = sel_val(tv_j)
        if not kw:
            return
        if not j:
            messagebox.showinfo(t("rs_title"), t("rs_need_both"), parent=dlg)
            return
        put_pair(kw, j[0])

    def edit_pair():
        s = tv_p.selection()
        if not s:
            return
        idx = int(s[0][1:])
        p = cfg["pairs"][idx]
        kw = simpledialog.askstring(t("rs_title"), t("rs_kw_prompt"), initialvalue=p["keyword"], parent=dlg)
        if kw and reasons.norm(kw):
            p["keyword"] = reasons.norm(kw)
        j = sel_val(tv_j)
        if j:
            p["jms"] = j[0]
        persist()
        fill_p()

    def del_pair():
        s = tv_p.selection()
        if not s or not messagebox.askyesno(t("rs_title"), t("rs_del_confirm"), parent=dlg):
            return
        for i in sorted((int(x[1:]) for x in s), reverse=True):
            del cfg["pairs"][i]
        persist()
        fill_p()

    def do_import():
        path = filedialog.askopenfilename(parent=dlg, filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            new = reasons.import_json(path)
        except Exception as e:
            messagebox.showerror(t("rs_title"), t("rs_import_fail", e), parent=dlg)
            return
        cfg.clear()
        cfg.update(new)
        persist()
        fill_j()
        fill_p()
        sync_modes()
        messagebox.showinfo(t("rs_title"), t("rs_import_ok", len(cfg["pairs"])), parent=dlg)

    def do_export():
        path = filedialog.asksaveasfilename(parent=dlg, defaultextension=".json", initialfile="alasan_retur.json",
                                            filetypes=[("JSON", "*.json")])
        if path:
            reasons.export_json(cfg, path)
            messagebox.showinfo(t("rs_title"), t("rs_export_ok", path), parent=dlg)

    _btn(app, lb, t("rs_detect"), detect)
    _btn(app, lb, t("rs_paste"), paste)
    _btn(app, center, t("rs_pair"), pair, "accent")
    _btn(app, rb, t("rs_fetch"), fetch)
    _btn(app, rb, t("rs_add"), add_jms)
    _btn(app, pb, t("rs_add"), add_pair)
    _btn(app, pb, t("rs_edit"), edit_pair)
    _btn(app, pb, t("rs_delete"), del_pair)
    _btn(app, pb, t("rs_import"), do_import)
    _btn(app, pb, t("rs_export"), do_export)

    # ---- pengaturan kosong / tidak dikenali
    boxes = {}
    combos = []

    def refresh_combos():
        for c in combos:
            c.configure(values=cfg["jms_options"])
            c._draw()

    def make_box(title, mode_key, jms_key, note=False):
        card, lf = _card(body, pal, 12, True)
        card.pack(fill="x", padx=18, pady=(10, 0))
        tk.Label(lf, text=title, bg=pal["field"], fg=pal["fg"], font=(fam, 11, "bold"), anchor="w").pack(fill="x")
        v = tk.StringVar(value=cfg[mode_key])
        vj = tk.StringVar(value=cfg[jms_key])

        def changed(*_):
            cfg[mode_key] = v.get()
            cfg[jms_key] = vj.get()
            persist()
        r = lambda parent, text, val: widgets_b.radio(parent, pal, (fam, 10), text, v, val, changed, bg=pal["field"])
        r(lf, t("rs_m_skip"), "skip").pack(anchor="w")
        row = tk.Frame(lf, bg=pal["field"])
        row.pack(anchor="w", fill="x")
        r(row, t("rs_m_default"), "default").pack(side="left")
        cb = widgets_b.ComboB(row, pal, (fam, 10), cfg["jms_options"], width=42, textvariable=vj, bg=pal["field"],
                              favs=reasons.Favs(cfg))
        cb.bind("<<ComboboxSelected>>", changed)
        cb.pack(side="left", padx=8, pady=2)
        combos.append(cb)
        r(lf, t("rs_m_stop"), "stop").pack(anchor="w")
        boxes[mode_key] = (v, vj, mode_key, jms_key)

    make_box(t("rs_empty_box"), "empty_mode", "empty_jms")
    make_box(t("rs_unknown_box"), "unknown_mode", "unknown_jms")
    tk.Label(body, text=t("rs_default_note"), bg=pal["bg"], fg=pal["sub"], font=(fam, 10), justify="left", anchor="w",
             wraplength=max(400, dw - 80)).pack(fill="x", padx=18, pady=(8, 12))

    def sync_modes():
        for v, vj, mk, jk in boxes.values():
            v.set(cfg[mk])
            vj.set(cfg[jk])
        refresh_combos()

    fill_x()
    fill_j()
    fill_p()


# ---------------------------------------------------------------- laporan
def report_dialog(app):
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("rp_title"))
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Frame(wrap, bg=pal["bg"], width=520, height=1).pack()

    today = dt.date.today()
    cnt = dict(core.report_dates(app.db))
    day = lambda d: d.strftime("%Y-%m-%d")

    mode = tk.StringVar(value="today")
    only_excel = tk.BooleanVar(value=bool(app.items))
    hide_belum = tk.BooleanVar(value=True)
    lst_dates = [d for d, _ in core.report_dates(app.db)]

    # judul
    head = tk.Frame(wrap, bg=pal["bg"])
    head.pack(fill="x", pady=(0, 12))
    tk.Frame(head, bg=pal["accent"], width=5).pack(side="left", fill="y")
    tk.Label(head, text="  " + t("rp_title"), bg=pal["bg"], fg=pal["fg"], font=(fam, 17, "bold")).pack(side="left")

    # kartu 1: kapan
    c1, in1 = _card(wrap, pal, 16, True)
    c1.pack(fill="x")
    tk.Label(in1, text=t("rp_when").upper(), bg=pal["field"], fg=pal["accent"], font=(fam, 10, "bold"),
             anchor="w").pack(fill="x", pady=(0, 6))

    def selected_dates():
        if mode.get() == "all":
            return None
        if mode.get() == "today":
            return {day(today)}
        if mode.get() == "yesterday":
            return {day(today - dt.timedelta(days=1))}
        return {lst_dates[int(i)] for i in tv.selection()}

    def awb_filter():
        if not only_excel.get():
            return None
        if app.items:
            return {it["awb"] for it in app.items}
        try:
            return {r["awb"] for r in core.read_excel(app.excel)} if app.excel else set()
        except Exception:
            return set()

    big = {}

    def preview(*_):
        rows = core.select_rows(app.db, selected_dates(), awb_filter(), hide_belum.get())
        big["lbl"].config(text=str(len(rows)))
        return rows

    R = lambda parent, text, val: widgets_b.radio(parent, pal, (fam, 11), text, mode, val, preview, bg=pal["field"])
    for key, label in (("today", t("rp_today")), ("yesterday", t("rp_yesterday"))):
        d = today if key == "today" else today - dt.timedelta(days=1)
        R(in1, t("rp_count", label, cnt.get(day(d), 0)), key).pack(anchor="w")
    R(in1, t("rp_pick"), "pick").pack(anchor="w")
    box = tk.Frame(in1, bg=pal["field"])
    box.pack(fill="x", padx=(28, 0), pady=(2, 4))
    tv = ttk.Treeview(box, columns=("d",), show="tree", height=3, selectmode="extended")
    tv.column("#0", width=300, anchor="w")
    sb = widgets_b.ScrollB(box, tv.yview, pal["field"])
    tv.configure(yscrollcommand=sb.set)
    for i, d in enumerate(lst_dates):
        tv.insert("", "end", iid=str(i), text=t("rp_count", d, cnt[d]))
    tv.pack(side="left", fill="x", expand=True)
    sb.pack(side="right", fill="y")
    tv.bind("<<TreeviewSelect>>", lambda e: (mode.set("pick"), preview()))
    R(in1, t("rp_all"), "all").pack(anchor="w")

    # kartu 2: isi laporan
    c2, in2 = _card(wrap, pal, 16, True)
    c2.pack(fill="x", pady=(10, 0))
    C = lambda text, var: widgets_b.check(in2, pal, (fam, 11), text, var, preview, bg=pal["field"])
    C(t("rp_only_excel"), only_excel).pack(anchor="w")
    C(t("rp_hide_belum"), hide_belum).pack(anchor="w")

    def make():
        rows = preview()
        if not rows:
            messagebox.showinfo(t("rp_title"), t("rp_none"), parent=dlg)
            return
        out = filedialog.askdirectory(title=t("export_title"), parent=dlg)
        if not out:
            return
        try:
            p = core.export_report(app.db, out, selected_dates(), awb_filter(), hide_belum.get())
        except Exception as e:
            app.on_error(t("report_title"), e)
            return
        messagebox.showinfo(t("report_title"), t("report_saved", p), parent=dlg)
        dlg.destroy()

    row = tk.Frame(wrap, bg=pal["bg"])
    row.pack(fill="x", pady=(14, 0))
    tk.Label(row, text="AWB", bg=pal["bg"], fg=pal["sub"], font=(fam, 11)).pack(side="right")
    big["lbl"] = tk.Label(row, text="0", bg=pal["bg"], fg=pal["accent"], font=(fam, 24, "bold"))
    big["lbl"].pack(side="right", padx=(0, 6))
    tk.Label(row, text=t("rp_big").split("(")[0].strip(), bg=pal["bg"], fg=pal["sub"], font=(fam, 11)).pack(side="right", padx=(0, 10))
    AnimButton(row, t("rp_make"), make, pal, "accent", font=(fam, 11, "bold"), bg=pal["bg"]).pack(side="left")
    AnimButton(row, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 11), bg=pal["bg"]).pack(side="left", padx=10)
    preview()
    app.center(dlg)


# ---------------------------------------------------------------- alamat web JMS
def jms_url_dialog(app):
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("jmsu_title"))
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(wrap, text=t("jmsu_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left", anchor="w",
             wraplength=620).pack(fill="x", pady=(0, 12))
    cur = jmsurl.load()
    vars_ = {"reg": tk.StringVar(value=cur["reg"]), "print": tk.StringVar(value=cur["print"])}
    defaults = {"reg": jmsurl.DEFAULT_REG, "print": jmsurl.DEFAULT_PRINT}
    for key, lab in (("reg", "jmsu_reg"), ("print", "jmsu_print")):
        tk.Label(wrap, text=t(lab), bg=pal["bg"], fg=pal["fg"], font=(fam, 10, "bold"), anchor="w").pack(fill="x", pady=(6, 3))
        box, _en = widgets_b.entry_b(wrap, pal, (fam, 10), vars_[key], width=80)
        box.pack(fill="x")
    msg = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w")
    msg.pack(fill="x", pady=(10, 0))

    def save():
        res = {}
        names = {"reg": t("jmsu_reg_short"), "print": t("jmsu_print_short")}
        for key in ("reg", "print"):
            v = vars_[key].get().strip()
            ok, why, known = jmsurl.check(v)
            if not ok:
                messagebox.showwarning(t("jmsu_title"), t("jmsu_bad_" + why, names[key]), parent=dlg)
                return
            if not known and not messagebox.askyesno(t("jmsu_title"), t("jmsu_warn_host", names[key]), parent=dlg):
                return
            res[key] = v
        jmsurl.save(res)
        msg.config(text=t("jmsu_saved"))

    def restore():
        for key in ("reg", "print"):
            vars_[key].set(defaults[key])
        jmsurl.save(dict(defaults))
        msg.config(text=t("jmsu_saved"))

    bt = tk.Frame(wrap, bg=pal["bg"])
    bt.pack(fill="x", pady=(16, 0))
    AnimButton(bt, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
    AnimButton(bt, t("jmsu_save"), save, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="right", padx=(0, 8))
    AnimButton(bt, t("jmsu_default"), restore, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    app.center(dlg)
    return dlg


# ---------------------------------------------------------------- Riwayat Login JMS
def login_log_dialog(app):
    import loginlog
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("lgl_title"))
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(wrap, text=t("lgl_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left", anchor="w",
             wraplength=620).pack(fill="x", pady=(0, 8))
    st = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10, "bold"), anchor="w")
    st.pack(fill="x", pady=(0, 6))
    fr = tk.Frame(wrap, bg=pal["bg"])
    fr.pack(fill="both", expand=True)
    txt = tk.Text(fr, width=84, height=16, bg=pal["field"], fg=pal["fg"], font=("Consolas", 10), wrap="none", relief="flat")
    sb = tk.Scrollbar(fr, command=txt.yview)
    txt.config(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    txt.pack(side="left", fill="both", expand=True)

    def fill():
        lw = getattr(app, "login_watch", None)
        st.config(text=lw.status_text() if lw else "")
        lines = loginlog.tail(200)
        txt.config(state="normal")
        txt.delete("1.0", "end")
        txt.insert("end", "\n".join(lines) if lines else t("lgl_empty"))
        txt.see("end")
        txt.config(state="disabled")

    def copy():
        app.clipboard_clear()
        app.clipboard_append("\n".join(loginlog.tail(200)))
    bt = tk.Frame(wrap, bg=pal["bg"])
    bt.pack(fill="x", pady=(12, 0))
    AnimButton(bt, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
    AnimButton(bt, t("lgl_copy"), copy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right", padx=8)
    AnimButton(bt, t("reg_refresh"), fill, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    fill()
    app.center(dlg)
    return dlg


# ---------------------------------------------------------------- Segarkan JMS Berkala
def jms_refresh_dialog(app):
    import jms_refresh as JR
    ctl = app.jms_refresh
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("jr_title"))
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(wrap, text=t("jr_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left", anchor="w", wraplength=560).pack(fill="x", pady=(0, 10))
    s = ctl.settings()
    v_on = tk.BooleanVar(value=s["enabled"])
    tk.Checkbutton(wrap, text=t("jr_enable"), variable=v_on, bg=pal["bg"], fg=pal["fg"], selectcolor=pal["bg"], activebackground=pal["bg"],
                   activeforeground=pal["fg"], font=(fam, 10, "bold"), anchor="w").pack(fill="x")
    r1 = tk.Frame(wrap, bg=pal["bg"])
    r1.pack(fill="x", pady=(8, 2))
    tk.Label(r1, text=t("jr_start"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10)).pack(side="left")
    v_start = tk.StringVar(value=s["start"])
    b1, _e1 = widgets_b.entry_b(r1, pal, (fam, 10), v_start, width=7)
    b1.pack(side="left", padx=(6, 18))
    tk.Label(r1, text=t("jr_interval"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10)).pack(side="left")
    v_int = tk.StringVar(value=str(s["interval"]))
    b2, _e2 = widgets_b.entry_b(r1, pal, (fam, 10), v_int, width=5)
    b2.pack(side="left", padx=(6, 0))
    tk.Label(wrap, text=t("jr_days"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), anchor="w").pack(fill="x", pady=(8, 0))
    r2 = tk.Frame(wrap, bg=pal["bg"])
    r2.pack(fill="x")
    v_days = [tk.BooleanVar(value=bool(s["days"][i])) for i in range(7)]
    for i in range(7):
        tk.Checkbutton(r2, text=t("jr_day%d" % i), variable=v_days[i], bg=pal["bg"], fg=pal["fg"], selectcolor=pal["bg"],
                       activebackground=pal["bg"], activeforeground=pal["fg"], font=(fam, 10)).pack(side="left", padx=(0, 6))
    r3 = tk.Frame(wrap, bg=pal["bg"])
    r3.pack(fill="x", pady=(4, 0))

    def setdays(vals):
        for v, x in zip(v_days, vals):
            v.set(bool(x))
    AnimButton(r3, t("jr_weekdays"), lambda: setdays([1, 1, 1, 1, 1, 0, 0]), pal, "normal", font=(fam, 9), bg=pal["bg"]).pack(side="left")
    AnimButton(r3, t("jr_everyday"), lambda: setdays([1] * 7), pal, "normal", font=(fam, 9), bg=pal["bg"]).pack(side="left", padx=8)
    msg = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w", justify="left", wraplength=560)
    st = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["fg"], font=(fam, 10, "bold"), anchor="w", justify="left", wraplength=560)
    st.pack(fill="x", pady=(12, 2))
    msg.pack(fill="x")

    def save():
        if JR.parse_hhmm(v_start.get()) is None:
            msg.config(text=t("jr_bad_time"))
            return
        try:
            n = int(v_int.get().strip())
            if not JR.MIN_INTERVAL <= n <= JR.MAX_INTERVAL:
                raise ValueError
        except ValueError:
            msg.config(text=t("jr_bad_interval", JR.MIN_INTERVAL, JR.MAX_INTERVAL))
            return
        days = [1 if v.get() else 0 for v in v_days]
        if v_on.get() and not any(days):
            msg.config(text=t("jr_no_day"))
            return
        h = JR.parse_hhmm(v_start.get())
        ctl.update(enabled=bool(v_on.get()), start="%02d:%02d" % (h // 60, h % 60), interval=n, days=days)
        msg.config(text=t("jr_saved"))
        tick()

    def now_test():
        if not ctl.settings()["enabled"] and not messagebox.askyesno(t("jr_title"), t("jr_now_ask"), parent=dlg):
            return
        ok = ctl.start_refresh(manual=True)
        msg.config(text=t("jr_now_started") if ok else t("jr_now_busy"))

    def tick():
        try:
            st.config(text=t("jr_status", ctl.status_text()))
            dlg.after(1000, tick)
        except Exception:
            pass
    bt = tk.Frame(wrap, bg=pal["bg"])
    bt.pack(fill="x", pady=(12, 0))
    AnimButton(bt, t("jr_save"), save, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(bt, t("jr_now"), now_test, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)
    AnimButton(bt, t("lgl_menu").rstrip("."), lambda: login_log_dialog(app), pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(bt, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
    tick()
    app.center(dlg)
    return dlg


# ---------------------------------------------------------------- Status Sinkronisasi (registry bersama)
_REG_ERR = {"config": "reg_err_config", "kode": "reg_err_kode", "key": "reg_err_key", "net": "reg_err_net",
            "auth": "reg_err_auth", "sandi": "reg_err_sandi", "sandi_lock": "reg_err_sandi_lock"}


def reg_error_text(kind, extra=""):
    k = _REG_ERR.get(kind)
    return t(k) if k else t("reg_err_other", extra or kind)


def registry_dialog(app):
    reg = app.registry
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("reg_title"))
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(wrap, text=t("reg_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left", anchor="w",
             wraplength=620).pack(fill="x", pady=(0, 10))
    msg = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w", justify="left", wraplength=620)
    q = _queue.Queue()

    def say(text):
        msg.config(text=text)

    def poll():                                          # hasil utas latar diterima di utas Tk
        try:
            while True:
                q.get_nowait()()
        except _queue.Empty:
            pass
        try:
            if dlg.winfo_exists():
                dlg.after(200, poll)
        except Exception:
            pass

    def bg(work, done):
        def run():
            try:
                r = work()
                q.put(lambda: done(r, None))
            except Exception as e:                       # noqa: BLE001
                q.put(lambda: done(None, e))
        threading.Thread(target=run, daemon=True).start()

    body = tk.Frame(wrap, bg=pal["bg"])
    body.pack(fill="x")

    def clear():
        for w in body.winfo_children():
            w.destroy()

    def field(label, var, show=""):
        tk.Label(body, text=label, bg=pal["bg"], fg=pal["fg"], font=(fam, 10, "bold"), anchor="w").pack(fill="x", pady=(6, 3))
        box, _en = widgets_b.entry_b(body, pal, (fam, 10), var, width=70)
        box.pack(fill="x")

    def build_setup():
        clear()
        if registry.embedded():
            tk.Label(body, text=t("reg_auto_wait") + ("\n" + t("reg_st_err", reg.last_error[:120]) if reg.last_error else ""),
                     bg=pal["bg"], fg=pal["fg"], font=(fam, 10, "bold"), anchor="w", justify="left", wraplength=620).pack(fill="x")
            AnimButton(body, t("reg_refresh"), lambda: (build_status() if reg.configured() else build_setup()), pal, "normal",
                       font=(fam, 10), bg=pal["bg"]).pack(anchor="w", pady=(6, 8))
        tk.Label(body, text=t("reg_st_off"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), anchor="w").pack(fill="x")
        v = {k: tk.StringVar() for k in ("url", "key", "code", "name")}
        field(t("reg_url"), v["url"])
        field(t("reg_key"), v["key"])
        field(t("reg_code"), v["code"])
        field(t("reg_name"), v["name"])

        def go():
            args = [v[k].get() for k in ("url", "key", "code", "name")]
            say("...")

            def finished(r, e):
                if e is not None:
                    say(reg_error_text("other", str(e)))
                elif r is not None:
                    say(reg_error_text(r))
                else:
                    reg.backfill(30)
                    build_status()
                    say(t("reg_done_ok"))
            bg(lambda: reg.register(*args), finished)
        AnimButton(body, t("reg_do"), go, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(anchor="w", pady=(12, 0))

    def build_status():
        clear()
        st = reg.local_status()
        lines = [t("reg_st_this", st["name"] or "-"), t("reg_st_pending", st["pending"]),
                 t("reg_st_last", st["last_sync"] or t("reg_st_never"))]
        if st["breaker"]:
            lines.append(t("reg_st_pause"))
        if st["error"]:
            lines.append(t("reg_st_err", st["error"][:120]))
        tk.Label(body, text="\n".join(lines), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), anchor="w", justify="left").pack(fill="x")
        v_on = tk.BooleanVar(value=st["enabled"])
        tk.Checkbutton(body, text=t("reg_on"), variable=v_on, command=lambda: (reg.set_enabled(v_on.get()), build_status()),
                       bg=pal["bg"], fg=pal["fg"], selectcolor=pal["bg"], activebackground=pal["bg"], activeforeground=pal["fg"],
                       font=(fam, 10), anchor="w").pack(fill="x", pady=(8, 4))
        sv = tk.Label(body, text="...", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w", justify="left", wraplength=620)
        sv.pack(fill="x", pady=(4, 8))
        days = tk.StringVar(value="30")
        auto = tk.BooleanVar(value=True)

        def got_status(r, e):
            if not sv.winfo_exists():
                return
            if e is not None or not r:
                sv.config(text=t("reg_sv_fail", reg.last_error[:100] or "-"))
                return
            sv.config(text=t("reg_sv", r.get("done_count", 0), r.get("claim_count", 0), r.get("conflict_count", 0),
                             r.get("machines", 0), r.get("db_mb", "?"), r.get("limit_mb", "?")))
            auto.set(bool(r.get("auto_enabled", True)))
            days.set(str(r.get("auto_days", 30)))

        def refresh():
            bg(reg.server_status, got_status)
        if st["configured"]:
            refresh()
        tk.Label(body, text=t("reg_auto"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10, "bold"), anchor="w").pack(fill="x", pady=(6, 3))
        row = tk.Frame(body, bg=pal["bg"])
        row.pack(fill="x")
        tk.Checkbutton(row, variable=auto, bg=pal["bg"], selectcolor=pal["bg"], activebackground=pal["bg"]).pack(side="left")
        box, _en = widgets_b.entry_b(row, pal, (fam, 10), days, width=8)
        box.pack(side="left")

        def with_sandi(action):
            """Server memakai sandi admin? Bila ya, minta sandi (tidak disimpan di aplikasi, hanya dikirim sekali)."""
            def asked(need, e):
                if e is not None:
                    say(reg_error_text(getattr(e, "kind", "other"), str(e)))
                    return
                if not need:
                    action(None)
                    return
                pw = simpledialog.askstring(t("reg_title"), t("reg_sandi_ask"), parent=dlg, show="*")
                if pw is None:
                    return
                if not pw.strip():
                    say(t("reg_err_sandi"))
                    return
                action(pw)
            bg(reg.sandi_required, asked)

        def save_auto():
            try:
                d = int(days.get().strip())
                if not 3 <= d <= 365:
                    raise ValueError
            except ValueError:
                say(t("reg_days_bad"))
                return
            en_, dd_ = auto.get(), d

            def do(sandi):
                bg(lambda: reg.set_auto(en_, dd_, sandi), lambda r, e: say(t("reg_auto_saved") if e is None else reg_error_text(getattr(e, "kind", "other"), str(e))))
            with_sandi(do)
        AnimButton(row, t("reg_auto_save"), save_auto, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)

        def delete_old():
            try:
                d = max(3, int(days.get().strip()))
            except ValueError:
                say(t("reg_days_bad"))
                return

            def counted(n, e):
                if e is not None:
                    say(reg_error_text(getattr(e, "kind", "other"), str(e)))
                    return
                if not n:
                    say(t("reg_del_none"))
                    return
                if messagebox.askyesno(t("reg_title"), t("reg_del_ask", d, n), parent=dlg):
                    def do(sandi):
                        bg(lambda: reg.delete_old(d, sandi), lambda r, e2: (say(t("reg_deleted", r)) if e2 is None
                                                                         else say(reg_error_text(getattr(e2, "kind", "other"), str(e2)))) or refresh())
                    with_sandi(do)
            bg(lambda: reg.count_old(d), counted)

        def push_old():
            say(t("reg_pushed", reg.backfill(30)))
            build_status()
        br = tk.Frame(body, bg=pal["bg"])
        br.pack(fill="x", pady=(12, 0))
        AnimButton(br, t("reg_refresh"), lambda: (build_status()), pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
        AnimButton(br, t("reg_push_old"), push_old, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)
        AnimButton(br, t("reg_del"), delete_old, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")

    msg.pack(fill="x", pady=(10, 0))
    bt = tk.Frame(wrap, bg=pal["bg"])
    bt.pack(fill="x", pady=(16, 0))
    AnimButton(bt, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
    (build_status if reg.configured() else build_setup)()
    poll()
    app.center(dlg)
    return dlg
