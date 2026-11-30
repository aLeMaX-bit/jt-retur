"""Dialog tambahan v0.8.2: Alasan Retur dan Ekspor Laporan."""
import datetime as dt
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import core
import reasons
import uitools
from anim import AnimButton
from i18n import t


def _tree(parent, cols, widths, height=8):
    fr = ttk.Frame(parent)
    tv = ttk.Treeview(fr, columns=[c for c, _ in cols], show="headings", height=height, selectmode="extended")
    sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    for (c, title), w in zip(cols, widths):
        tv.heading(c, text=title)
        tv.column(c, width=w, anchor="w")
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return fr, tv


def _btn(app, parent, text, cmd, kind="normal"):
    b = AnimButton(parent, text, cmd, uitools.PALETTES[app.theme], kind, font=(app.font_family, 10))
    b.pack(side="left", padx=(0, 6))
    return b


def reasons_dialog(app):
    cfg = reasons.load()
    dlg = tk.Toplevel(app)
    dlg.title(t("rs_title"))
    dlg.configure(bg=uitools.PALETTES[app.theme]["bg"])
    dlg.transient(app)
    dlg.geometry("900x720")
    excel_items = []   # alasan unik dari Excel
    persist = lambda: reasons.save(cfg)

    ttk.Label(dlg, text=t("rs_hint"), style="Hint.TLabel", wraplength=860, justify="left").pack(
        fill="x", padx=12, pady=(10, 4))

    mid = ttk.Frame(dlg)
    mid.pack(fill="both", expand=True, padx=12)
    mid.columnconfigure(0, weight=1, uniform="a")
    mid.columnconfigure(2, weight=1, uniform="a")
    mid.rowconfigure(0, weight=1)

    left = ttk.Frame(mid)
    left.grid(row=0, column=0, sticky="nsew")
    ttk.Label(left, text=t("rs_excel_col")).pack(anchor="w")
    f1, tv_x = _tree(left, [("r", t("rs_excel_col"))], [380], 8)
    f1.pack(fill="both", expand=True, pady=4)
    lb = ttk.Frame(left)
    lb.pack(fill="x")

    center = ttk.Frame(mid)
    center.grid(row=0, column=1, padx=8)

    right = ttk.Frame(mid)
    right.grid(row=0, column=2, sticky="nsew")
    ttk.Label(right, text=t("rs_jms_col")).pack(anchor="w")
    f2, tv_j = _tree(right, [("j", t("rs_jms_col"))], [380], 8)
    f2.pack(fill="both", expand=True, pady=4)
    rb = ttk.Frame(right)
    rb.pack(fill="x")

    ttk.Label(dlg, text=t("rs_pairs")).pack(anchor="w", padx=12, pady=(8, 0))
    f3, tv_p = _tree(dlg, [("k", t("rs_kw_col")), ("j", t("rs_jms_col"))], [420, 420], 7)
    f3.pack(fill="both", expand=True, padx=12, pady=4)
    pb = ttk.Frame(dlg)
    pb.pack(fill="x", padx=12)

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

    def make_box(title, mode_key, jms_key, note=False):
        lf = ttk.LabelFrame(dlg, text=title, padding=8)
        lf.pack(fill="x", padx=12, pady=(6, 0))
        v = tk.StringVar(value=cfg[mode_key])
        vj = tk.StringVar(value=cfg[jms_key])

        def changed(*_):
            cfg[mode_key] = v.get()
            cfg[jms_key] = vj.get()
            persist()
        ttk.Radiobutton(lf, text=t("rs_m_skip"), variable=v, value="skip", command=changed).pack(anchor="w")
        row = ttk.Frame(lf)
        row.pack(anchor="w", fill="x")
        ttk.Radiobutton(row, text=t("rs_m_default"), variable=v, value="default", command=changed).pack(side="left")
        cb = ttk.Combobox(row, textvariable=vj, values=cfg["jms_options"], state="readonly", width=42)
        cb.bind("<<ComboboxSelected>>", changed)
        cb.pack(side="left", padx=6)
        combos.append(cb)
        ttk.Radiobutton(lf, text=t("rs_m_stop"), variable=v, value="stop", command=changed).pack(anchor="w")
        boxes[mode_key] = (v, vj, mode_key, jms_key)

    make_box(t("rs_empty_box"), "empty_mode", "empty_jms")
    make_box(t("rs_unknown_box"), "unknown_mode", "unknown_jms")
    ttk.Label(dlg, text=t("rs_default_note"), style="Hint.TLabel", wraplength=860, justify="left").pack(
        fill="x", padx=12, pady=(4, 0))

    def sync_modes():
        for v, vj, mk, jk in boxes.values():
            v.set(cfg[mk])
            vj.set(cfg[jk])
        refresh_combos()

    bot = ttk.Frame(dlg)
    bot.pack(fill="x", padx=12, pady=10)
    b = AnimButton(bot, t("rs_close"), dlg.destroy, uitools.PALETTES[app.theme], "accent", font=(app.font_family, 10))
    b.pack(side="right")

    fill_x()
    fill_j()
    fill_p()


# ---------------------------------------------------------------- laporan
def report_dialog(app):
    dlg = app.make_dialog(t("rp_title"))
    pad = ttk.Frame(dlg, padding=14)
    pad.pack(fill="both", expand=True)

    today = dt.date.today()
    cnt = dict(core.report_dates(app.db))
    day = lambda d: d.strftime("%Y-%m-%d")

    mode = tk.StringVar(value="today")
    only_excel = tk.BooleanVar(value=bool(app.items))
    hide_belum = tk.BooleanVar(value=True)
    lbl = ttk.Label(pad, text="", style="Hint.TLabel")

    ttk.Label(pad, text=t("rp_when")).pack(anchor="w")

    def selected_dates():
        if mode.get() == "all":
            return None
        if mode.get() == "today":
            return {day(today)}
        if mode.get() == "yesterday":
            return {day(today - dt.timedelta(days=1))}
        return {lst_dates[i] for i in lb.curselection()}

    def awb_filter():
        if not only_excel.get():
            return None
        if app.items:
            return {it["awb"] for it in app.items}
        try:
            return {r["awb"] for r in core.read_excel(app.excel)} if app.excel else set()
        except Exception:
            return set()

    def preview(*_):
        rows = core.select_rows(app.db, selected_dates(), awb_filter(), hide_belum.get())
        lbl.config(text=t("rp_preview", len(rows)))
        return rows

    for key, label in (("today", t("rp_today")), ("yesterday", t("rp_yesterday"))):
        d = today if key == "today" else today - dt.timedelta(days=1)
        ttk.Radiobutton(pad, text=t("rp_count", label, cnt.get(day(d), 0)), variable=mode, value=key,
                        command=preview).pack(anchor="w")
    ttk.Radiobutton(pad, text=t("rp_pick"), variable=mode, value="pick", command=preview).pack(anchor="w")
    lst_dates = [d for d, _ in core.report_dates(app.db)]
    lb = tk.Listbox(pad, selectmode="extended", height=6, exportselection=False)
    for d in lst_dates:
        lb.insert("end", t("rp_count", d, cnt[d]))
    lb.pack(fill="x", padx=22, pady=(2, 4))
    lb.bind("<<ListboxSelect>>", lambda e: (mode.set("pick"), preview()))
    ttk.Radiobutton(pad, text=t("rp_all"), variable=mode, value="all", command=preview).pack(anchor="w")
    ttk.Separator(pad).pack(fill="x", pady=8)
    ttk.Checkbutton(pad, text=t("rp_only_excel"), variable=only_excel, command=preview).pack(anchor="w")
    ttk.Checkbutton(pad, text=t("rp_hide_belum"), variable=hide_belum, command=preview).pack(anchor="w")
    lbl.pack(anchor="w", pady=(8, 8))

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

    row = ttk.Frame(pad)
    row.pack(fill="x")
    pal = uitools.PALETTES[app.theme]
    AnimButton(row, t("rp_make"), make, pal, "accent", font=(app.font_family, 10)).pack(side="left")
    AnimButton(row, t("rs_close"), dlg.destroy, pal, "normal", font=(app.font_family, 10)).pack(side="left", padx=8)
    preview()
    app.center(dlg)
