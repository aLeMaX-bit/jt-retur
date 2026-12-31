"""Tampilan Pusat Belajar POD (v0.24.0): panel pratinjau foto di dalam aplikasi, kotak alasan admin (opsional),
layar Pusat Belajar (pengaturan, cadangan, ekspor, impor) dan layar Peninjauan. Logika ada di pod_learn.py."""
import os
import threading
import tkinter as tk
from collections import OrderedDict
from tkinter import ttk, filedialog

import pod_learn as PL
import widgets_b
from anim import AnimButton
from dlg_b import messagebox
from i18n import t


class PhotoPanel(tk.Frame):
    """Pratinjau foto di dalam aplikasi. Foto diuraikan di utas latar (OpenCV) lalu ditampilkan di utas Tk; foto berikutnya
    dimuat lebih dulu (preload). Foto asli tidak diubah. Klik gambar = buka ukuran penuh dengan aplikasi bawaan Windows."""
    W, H = 320, 430

    def __init__(self, parent, pal, fam, open_full=None):
        super().__init__(parent, bg=pal["field"], width=self.W + 12)
        self.pal, self.fam, self.open_full = pal, fam, open_full
        self.pack_propagate(False)
        self.img_lbl = tk.Label(self, bg=pal["field"], fg=pal["sub"], font=(fam, 10), text=t("pl_no_photo"), cursor="hand2",
                                wraplength=self.W)
        self.img_lbl.pack(fill="both", expand=True, padx=4, pady=(4, 2))
        self.cap = tk.Label(self, bg=pal["field"], fg=pal["sub"], font=(fam, 9), anchor="w", justify="left", wraplength=self.W)
        self.cap.pack(fill="x", padx=6, pady=(0, 4))
        self.img_lbl.bind("<Button-1>", self._click)
        self._cache = OrderedDict()          # path -> (png, w, h) atau None
        self._lock = threading.Lock()
        self._want = ""
        self._img = None
        self._busy = set()

    def _click(self, _e=None):
        if self._want and self.open_full:
            try:
                self.open_full(self._want)
            except Exception:
                pass

    def _decode(self, path):
        with self._lock:
            if path in self._cache:
                return self._cache[path]
        r = PL.preview_png(path, self.W, self.H)
        with self._lock:
            self._cache[path] = r
            while len(self._cache) > 8:
                self._cache.popitem(last=False)
        return r

    def _bg(self, path, show):
        if path in self._busy:
            return
        self._busy.add(path)

        def run():
            try:
                r = self._decode(path)
            finally:
                self._busy.discard(path)
            if show:
                try:
                    self.after(0, lambda: self._paint(path, r))
                except Exception:
                    pass
        threading.Thread(target=run, daemon=True).start()

    def show(self, path, caption=""):
        self._want = path or ""
        if not path or not os.path.isfile(path):
            self._img = None
            self.img_lbl.config(image="", text=t("pl_no_photo"))
            self.cap.config(text=caption)
            return
        self.cap.config(text=caption)
        with self._lock:
            hit = path in self._cache
            r = self._cache.get(path)
        if hit:
            self._paint(path, r)
        else:
            self.img_lbl.config(image="", text=t("pl_loading"))
            self._bg(path, True)

    def preload(self, path):
        if path and os.path.isfile(path):
            with self._lock:
                if path in self._cache:
                    return
            self._bg(path, False)

    def _paint(self, path, r):
        if path != self._want:                       # pilihan sudah pindah
            return
        if not r:
            self._img = None
            self.img_lbl.config(image="", text=t("pl_unreadable"))
            return
        try:
            self._img = tk.PhotoImage(data=r[0])
            self.img_lbl.config(image=self._img, text="")
        except Exception:
            self._img = None
            self.img_lbl.config(image="", text=t("pl_unreadable"))


class WhyBar(tk.Frame):
    """Kotak alasan admin, OPSIONAL: muncul hanya saat pilihan admin berbeda dari tebakan mesin. Boleh dilewati."""

    def __init__(self, parent, pal, fam, on_save=None):
        super().__init__(parent, bg=pal["bg"])
        self.on_save, self.fid = on_save, None
        tk.Label(self, text=t("pl_why_title"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10, "bold"), anchor="w", wraplength=320,
                 justify="left").pack(fill="x")
        self.cb = widgets_b.ComboB(self, pal, (fam, 10), [t("pl_q%d" % i) for i in range(len(PL.QUICK_REASONS))], width=34, bg=pal["bg"])
        self.cb.pack(fill="x", pady=(4, 2))
        self.var = tk.StringVar()
        box, self.en = widgets_b.entry_b(self, pal, (fam, 10), self.var, width=34)
        box.pack(fill="x", pady=(2, 4))
        row = tk.Frame(self, bg=pal["bg"])
        row.pack(fill="x")
        AnimButton(row, t("pl_why_save"), self._save, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="left")
        AnimButton(row, t("pl_why_skip"), self.hide, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)

    def show(self, fid):
        self.fid = fid
        self.var.set("")
        self.cb.set("")
        self.pack(fill="x", padx=6, pady=(4, 4))

    def hide(self):
        self.fid = None
        try:
            self.pack_forget()
        except Exception:
            pass

    def _save(self):
        s = PL.get()
        if s is not None and self.fid:
            quick = self.cb.get() if self.cb.get() in [t("pl_q%d" % i) for i in range(len(PL.QUICK_REASONS))] else ""
            s.set_why(self.fid, quick, self.var.get())
        if self.on_save:
            self.on_save()
        self.hide()


def fmt_mb(n):
    return "%.1f MB" % (n / 1048576.0) if n < (1 << 30) else "%.2f GB" % (n / float(1 << 30))


# ====================================================================================================  layar Pusat Belajar
def pod_learn_dialog(app):
    s = PL.get()
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("pl_title"))
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=22, pady=18)
    tk.Label(wrap, text=t("pl_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left", anchor="w", wraplength=620).pack(fill="x", pady=(0, 10))
    if s is None:
        tk.Label(wrap, text=t("pl_unavailable"), bg=pal["bg"], fg=pal["sub"], font=(fam, 10)).pack(fill="x")
        AnimButton(wrap, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(anchor="e", pady=(14, 0))
        app.center(dlg)
        return dlg
    msg = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w", justify="left", wraplength=620)
    stat = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["fg"], font=(fam, 10), anchor="w", justify="left", wraplength=620)
    stat.pack(fill="x", pady=(0, 8))
    v_on = tk.BooleanVar(value=s.enabled())
    tk.Checkbutton(wrap, text=t("pl_on"), variable=v_on, command=lambda: (s.set_enabled(v_on.get()), refresh()), bg=pal["bg"], fg=pal["fg"],
                   selectcolor=pal["bg"], activebackground=pal["bg"], activeforeground=pal["fg"], font=(fam, 10), anchor="w").pack(fill="x")
    wr = tk.Frame(wrap, bg=pal["bg"])
    wr.pack(fill="x", pady=(6, 4))
    tk.Label(wr, text=t("pl_warn_gb"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10)).pack(side="left")
    v_gb = tk.StringVar(value=str(s.warn_gb()))
    box, _en = widgets_b.entry_b(wr, pal, (fam, 10), v_gb, width=5)
    box.pack(side="left", padx=6)

    def save_gb():
        try:
            n = int(v_gb.get().strip())
            if not 1 <= n <= 500:
                raise ValueError
        except ValueError:
            msg.config(text=t("pl_gb_bad"))
            return
        s.set_meta("warn_gb", n)
        refresh()
    AnimButton(wr, t("reg_auto_save"), save_gb, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    msg.pack(fill="x", pady=(6, 4))

    def refresh():
        st = s.stats()
        txt = t("pl_stat", st["total"], st["wait"], st["ok"], st["fix"], st["rej"], st["dup"], fmt_mb(st["bytes"]))
        if st["warn"]:
            txt += "\n" + t("pl_space_warn", s.warn_gb())
        if st["nophoto"]:
            txt += "\n" + t("pl_nophoto", st["nophoto"])
        stat.config(text=txt)

    def do_backup():
        made = s.backup_if_due()
        if not made:
            ok = s._backup_to(os.path.join(s.dir, "cadangan", "harian", "pod_%s.db" % PL.dt.date.today().strftime("%Y%m%d")))
            made = [ok]
        msg.config(text=t("pl_backup_ok", len(made), os.path.join(s.dir, "cadangan")))

    def do_restore():
        d = os.path.join(s.dir, "cadangan")
        p = filedialog.askopenfilename(parent=dlg, initialdir=d if os.path.isdir(d) else s.dir, title=t("pl_restore_pick"),
                                       filetypes=[("Cadangan POD", "*.db")])
        if not p:
            return
        if not messagebox.askyesno(t("pl_title"), t("pl_restore_ask", os.path.basename(p)), parent=dlg):
            return
        ok, info = s.restore(p)
        msg.config(text=t("pl_restore_ok", os.path.basename(info)) if ok else t("pl_restore_fail", info))
        refresh()

    def do_export():
        cap = messagebox.askyesno(t("pl_title"), t("pl_export_cap"), parent=dlg)
        out = filedialog.askdirectory(parent=dlg, title=t("pl_export_pick"))
        if not out:
            return
        if not messagebox.askyesno(t("pl_title"), t("pl_privacy"), parent=dlg):
            return
        msg.config(text=t("pl_exporting"))
        dlg.update_idletasks()
        try:
            files = s.export_zip(out, include_caption=bool(cap))
            msg.config(text=t("pl_export_ok", len(files), out))
        except Exception as e:
            msg.config(text=t("pl_export_fail", str(e)[:120]))

    def do_import():
        if not messagebox.askyesno(t("pl_title"), t("pl_import_ask"), parent=dlg):
            return
        n, sk = s.import_old(app.db)
        msg.config(text=t("pl_import_ok", n, sk))
        refresh()

    def open_dir():
        try:
            os.startfile(s.dir)
        except Exception as e:
            msg.config(text=str(e)[:120])
    r1 = tk.Frame(wrap, bg=pal["bg"])
    r1.pack(fill="x", pady=(8, 2))
    AnimButton(r1, t("pl_review"), lambda: pod_review_window(app), pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(r1, t("pl_export"), do_export, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)
    AnimButton(r1, t("pl_import"), do_import, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    r2 = tk.Frame(wrap, bg=pal["bg"])
    r2.pack(fill="x", pady=(2, 2))
    AnimButton(r2, t("pl_backup"), do_backup, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(r2, t("pl_restore"), do_restore, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)
    AnimButton(r2, t("open_data"), open_dir, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(wrap, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(anchor="e", pady=(14, 0))
    refresh()
    app.center(dlg)
    return dlg


# ====================================================================================================  layar Peninjauan
FILTERS = ((("pl_f_wait"), PL.S_WAIT), ("pl_f_fix", PL.S_FIX), ("pl_f_ok", PL.S_OK), ("pl_f_rej", PL.S_REJ), ("pl_f_all", None))


def pod_review_window(app):
    """Foto + tebakan mesin + alasan admin + Benar / Koreksi / Tolak. Panah atas/bawah pindah foto; 1 = Menolak Menerima Paket,
    2 = Tidak Dapat Dihubungi (mencatat pilihan lalu pindah ke foto berikutnya)."""
    import m4_run as RUN
    s = PL.get()
    if s is None:
        return None
    pal, fam = app.pal(), app.font_family
    dlg = app.make_dialog(t("pl_review_title"))
    try:
        dlg.resizable(True, True)
    except Exception:
        pass
    wrap = tk.Frame(dlg, bg=pal["bg"])
    wrap.pack(fill="both", expand=True, padx=14, pady=12)
    top = tk.Frame(wrap, bg=pal["bg"])
    top.pack(fill="x")
    flt = widgets_b.ComboB(top, pal, (fam, 10), [t(k) for k, _ in FILTERS], width=22, bg=pal["bg"])
    flt.current(0)
    flt.pack(side="left")
    info = tk.Label(top, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w")
    info.pack(side="left", padx=12)
    body = tk.Frame(wrap, bg=pal["bg"])
    body.pack(fill="both", expand=True, pady=(8, 0))
    panel = PhotoPanel(body, pal, fam, open_full=lambda p: os.startfile(p))
    panel.pack(side="right", fill="y", padx=(10, 0))
    cols = ("id", "resi", "mesin", "admin", "status")
    tv = ttk.Treeview(body, columns=cols, show="headings", selectmode="browse", height=16)
    for c, k, w in zip(cols, ("pl_c_id", "m4r_col_resi", "pl_c_machine", "pl_c_admin", "pl_c_status"), (50, 120, 110, 230, 110)):
        tv.heading(c, text=t(k), anchor="w")
        tv.column(c, width=w, minwidth=40, anchor="w", stretch=(c == "admin"))
    tv.pack(side="left", fill="both", expand=True)
    detail = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["fg"], font=(fam, 10), anchor="w", justify="left", wraplength=900)
    detail.pack(fill="x", pady=(8, 2))
    why = WhyBar(wrap, pal, fam, on_save=lambda: show_current())
    ar = tk.Frame(wrap, bg=pal["bg"])
    ar.pack(fill="x", pady=(4, 0))
    tk.Label(ar, text=t("pl_correct_to"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10)).pack(side="left", padx=(0, 6))
    cbr = widgets_b.ComboB(ar, pal, (fam, 10), RUN.reason_options(), width=40, bg=pal["bg"])
    cbr.pack(side="left")
    tk.Label(wrap, text=t("pl_keys"), bg=pal["bg"], fg=pal["sub"], font=(fam, 9), anchor="w", justify="left", wraplength=900).pack(fill="x", pady=(4, 0))
    msg = tk.Label(wrap, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w")
    msg.pack(fill="x", pady=(2, 0))
    cache = {}

    def cur_status():
        i = flt.get()
        labels = [t(k) for k, _ in FILTERS]
        return FILTERS[labels.index(i)][1] if i in labels else PL.S_WAIT

    def fill(select_id=None):
        tv.delete(*tv.get_children())
        cache.clear()
        for r in s.rows(cur_status(), limit=3000):
            cache[str(r["id"])] = r
            tv.insert("", "end", iid=str(r["id"]), values=(r["id"], r["awb"], r["machine"] or "-", r["admin_dd"] or "", r["status"]))
        kids = tv.get_children()
        info.config(text=t("pl_count", len(kids)))
        if kids:
            sel = str(select_id) if select_id is not None and tv.exists(str(select_id)) else kids[0]
            tv.selection_set(sel)
            tv.focus(sel)
            tv.see(sel)
        show_current()

    def cur_row():
        sel = tv.selection()
        return s.get(int(sel[0])) if sel else None

    def show_current(_e=None):
        r = cur_row()
        if not r:
            panel.show("")
            detail.config(text="")
            return
        panel.show(s.photo_path(r), "%s  |  %s" % (r["awb"], (r["sha"] or "")[:12]))
        guess = PL.machine_dd(r["machine"]) or t("pl_unsure")
        txt = t("pl_detail", r["machine"] or "-", r["evidence"] or "-", guess, r["admin_dd"] or "-", r["admin_why"] or "-", r["hint"] or "-")
        if r["dup_of"]:
            txt += "\n" + t("pl_dup", r["dup_of"])
        detail.config(text=txt)
        kids = list(tv.get_children())
        sel = tv.selection()
        if sel and sel[0] in kids and kids.index(sel[0]) + 1 < len(kids):
            nxt = s.get(int(kids[kids.index(sel[0]) + 1]))
            if nxt:
                panel.preload(s.photo_path(nxt))

    def advance(rid):
        kids = list(tv.get_children())
        nxt = None
        if str(rid) in kids and kids.index(str(rid)) + 1 < len(kids):
            nxt = kids[kids.index(str(rid)) + 1]
        fill(select_id=nxt or None)

    def decide(dd):
        r = cur_row()
        if not r or not dd:
            msg.config(text=t("pl_need_pick"))
            return
        res = s.decide(r["id"], dd)
        if res is None:
            msg.config(text=t("pl_fail"))
            return
        why.hide()
        if res[1]:
            why.show(r["id"])
        msg.config(text=t("pl_saved", dd, res[0]))
        advance(r["id"])

    def agree():
        r = cur_row()
        g = PL.machine_dd(r["machine"]) if r else ""
        if not g:
            msg.config(text=t("pl_no_guess"))
            return
        decide(g)

    def reject():
        r = cur_row()
        if r and s.reject(r["id"]):
            msg.config(text=t("pl_rejected"))
            advance(r["id"])

    def reopen():
        r = cur_row()
        if r and s.reopen(r["id"]):
            fill(select_id=r["id"])
    br = tk.Frame(wrap, bg=pal["bg"])
    br.pack(fill="x", pady=(8, 0))
    AnimButton(br, t("pl_agree"), agree, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(br, t("pl_correct"), lambda: decide(cbr.get()), pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)
    AnimButton(br, t("pl_reject"), reject, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left")
    AnimButton(br, t("pl_reopen"), reopen, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=8)
    AnimButton(br, t("rs_close"), dlg.destroy, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
    tv.bind("<<TreeviewSelect>>", show_current)
    flt.bind("<<ComboboxSelected>>", lambda e: fill())
    def key(dd):
        if isinstance(dlg.focus_get(), tk.Entry):               # sedang mengetik alasan: angka tidak boleh memutuskan
            return
        decide(dd)
    dlg.bind("1", lambda e: key(RUN.DD_TOLAK))
    dlg.bind("2", lambda e: key(RUN.DD_TIDAK))
    fill()
    tv.focus_set()
    app.center(dlg)
    return dlg
