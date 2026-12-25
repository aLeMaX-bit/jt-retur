"""Tab Download POD (hijau): tampilan dan penghubung ke bot WhatsApp (wa_pod)."""
import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog

from dlg_b import messagebox

import core
import resi as R
import ui_b
import widgets_b
import uitools
import retry_ui
import ui_manual_old as MO
import wa_pod
from anim import AnimButton
from i18n import t

STATUS_KEYS = {wa_pod.ST_TODO: "pst_todo", wa_pod.ST_OK: "pst_ok", wa_pod.ST_EXIST: "pst_exist",
               wa_pod.ST_NOTFOUND: "pst_notfound", wa_pod.ST_FAIL: "pst_fail", wa_pod.ST_BAD: "pst_bad",
               wa_pod.ST_DUP: "pst_dup"}
PACES = [("pod_pace_fast", 1.5), ("pod_pace_normal", 3.0), ("pod_pace_slow", 6.0)]
COLS = ("urut", "resi", "status", "note")
COL_KEYS = ("pod_col_no", "pod_col_resi", "pod_col_status", "pod_col_note")


def tr_status(s):
    return t(STATUS_KEYS[s]) if s in STATUS_KEYS else s


class PodTab:
    """Seluruh keadaan disimpan di app.pod_state agar tidak hilang saat tampilan dibangun ulang."""

    def __init__(self, app, page):
        self.app, self.page = app, page
        self.st = app.pod_state
        self.build()
        self.refresh_all()

    # ---------------------------------------------------------------- tampilan
    def btn(self, parent, text, cmd, kind="normal"):
        b = AnimButton(parent, text, cmd, self.app.pal("pod"), kind, font=(self.app.font_family, 10))
        if hasattr(parent, "add"):
            parent.add(b)
        else:
            b.pack(side="left", padx=(0, 6), pady=2)
        return b

    def build(self):
        pg = self.page
        self.cards = ui_b.StatCards(pg, self.app.pal("pod"), (t("card_total"), t("card_downloaded"), t("card_bad"), t("card_wait")),
                                    self.app.font_family)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        hint = ttk.Label(pg, text=t("pod_hint"), style="Hint.TLabel", wraplength=700, justify="left",
                         padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        self._hint = hint
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        r1 = ui_b.Flow(pg, self.app.pal("pod"))
        r1.pack(fill="x", padx=10, pady=(4, 2))
        self._r1 = r1
        self.btn(r1, t("pod_pick_excel"), self.pick_excel)
        self.btn(r1, t("man_btn"), self.manual_input)
        self.btn(r1, t("pod_pick_folder"), self.pick_folder)
        self.btn(r1, t("pod_check_excel"), self.load_plan)
        r2 = r1
        self.btn(r2, t("pod_open_chrome"), self.open_chrome)
        self.btn(r2, t("pod_check_wa"), self.check_wa)
        self.btn(r2, t("pod_start"), self.start, "accent")
        self.btn(r2, t("pod_stop"), self.stop)
        self.btn(r2, t("kill_bot"), self.app.kill_bots)
        self.btn(r2, t("retry_btn"), self.retry_failed)
        self.btn(r2, t("pod_export"), self.export)
        self.btn(r2, t("copy_all_btn"), lambda: retry_ui.copy_table(self.app, self.tv, False, self.log))
        self.btn(r2, t("pod_diag"), self.diag)
        self.btn(r2, t("pod_foto_diag"), self.foto_diag)
        info = ttk.Frame(pg, padding=(10, 4, 10, 0))
        info.pack(fill="x")
        self.reg_hide_now(info)
        self.cb = widgets_b.ComboB(info, self.app.pal("pod"), (self.app.font_family, 10), [t(k) for k, _ in PACES],
                                   width=16, bg=self.app.pal("pod")["bg"])
        self.cb.current(self.pace_index())
        self.cb.bind("<<ComboboxSelected>>", self.on_pace)
        self.cb.pack(side="right")
        ttk.Label(info, text=t("pod_pace")).pack(side="right", padx=(0, 6))
        self.app.float_toggle(info, "pod", "wa")
        pbox, self.lbl_path = ui_b.path_box(info, self.app.pal("pod"), self.app.font_family)
        pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))
        pp = self.app.pal("pod")
        g = tk.Frame(pg, bg=pp["bg"])
        g.pack(fill="x", padx=10, pady=(6, 0))
        self.lbl_group = tk.Label(g, text="", bg=pp["bg"], fg=pp["sub"], font=(self.app.font_family, 10))
        self.lbl_group.pack(side="left")
        self.btn(g, t("pod_reset_group"), self.reset_group)
        g.winfo_children()[-1].pack_configure(padx=(12, 0))
        self.lbl_sum = ttk.Label(pg, text="", padding=(10, 6))
        self.prog = ui_b.ProgressCard(pg, self.app.pal("pod"), self.app.font_family)
        self.prog.pack(fill="x", padx=10, pady=(4, 4))
        self.prog.watch(self.running)
        self.prog.set_text(self.st.get("last", ""))
        self.status = ttk.Label(pg, text=self.st.get("last", ""), anchor="w", padding=(6, 2), style="Hint.TLabel")
        self.status.pack(side="bottom", fill="x")
        card = ui_b.RoundBox(pg, self.app.pal("pod")["field"], self.app.pal("pod")["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=COLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, self.app.pal("pod")["field"])
        self.tv.configure(yscrollcommand=sb.set)
        for c, k, w in zip(COLS, COL_KEYS, (50, 170, 210, 460)):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, anchor="w")
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cell = retry_ui.attach_copy(self.app, self.tv, self.log)
        self.chips = ui_b.ChipLayer(self.tv, 2, self.app.font_family, self.cell.on_press)

    def reg_hide_now(self, anchor):
        self.app.reg_hide("pod", [self.cards], [self._hint, self._r1], anchor)

    # ------------------------------------------------------------------- data
    def pace_index(self):
        j = self.st["jeda"]
        return min(range(len(PACES)), key=lambda i: abs(PACES[i][1] - j))

    def on_pace(self, _e=None):
        i = self.cb.current()
        if 0 <= i < len(PACES):
            self.st["jeda"] = PACES[i][1]
            self.app.save_cfg()

    def log(self, msg):
        self.st["last"] = msg

        def _set():
            try:
                self.prog.set_text(msg)
                self.status.config(text=msg)
            except Exception:
                pass
        self.app.after(0, _set)

    def refresh_all(self):
        src = t("man_label", len(self.st["manual"])) if self.st.get("manual") else (os.path.basename(self.st["excel"]) or "-")
        self.lbl_path.config(text=t("pod_path", src, self.st["folder"] or "-"))
        g = self.app.pod_group
        self.lbl_group.config(text=t("pod_group_label", g) if g else t("pod_group_none"))
        self.refresh_table()

    def refresh_table(self):
        self.tv.delete(*self.tv.get_children())
        for it in self.st["items"]:
            self.tv.insert("", "end", iid="r%d" % it["urut"],
                           values=(it["urut"], it["resi"], tr_status(it["status"]), it["note"]))
        self.refresh_summary()

    def refresh_summary(self):
        items = self.st["items"]
        c = lambda s: sum(1 for x in items if x["status"] == s)
        self.lbl_sum.config(text=t("pod_summary", len(items), c(wa_pod.ST_OK), c(wa_pod.ST_EXIST),
                                   c(wa_pod.ST_NOTFOUND), c(wa_pod.ST_FAIL), c(wa_pod.ST_BAD), c(wa_pod.ST_TODO)))
        self.prog.config(maximum=max(len(items), 1), value=len(items) - c(wa_pod.ST_TODO))
        self.cards.set(len(items), c(wa_pod.ST_OK) + c(wa_pod.ST_EXIST),
                       c(wa_pod.ST_NOTFOUND) + c(wa_pod.ST_FAIL) + c(wa_pod.ST_BAD), c(wa_pod.ST_TODO))

    def update_item(self, it):
        try:
            iid = "r%d" % it["urut"]
            if self.tv.exists(iid):
                self.tv.item(iid, values=(it["urut"], it["resi"], tr_status(it["status"]), it["note"]))
                self.tv.see(iid)
        except Exception:
            pass
        self.refresh_summary()

    # ------------------------------------------------------------------ aksi
    def pick_excel(self):
        f = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx *.xlsm")])
        if f:
            self.st["excel"] = f
            self.st["manual"] = None           # Excel yang baru dipilih menggantikan daftar manual
            self.app.save_cfg()
            self.refresh_all()

    def manual_input(self):
        MO.open_manual(self.app, "pod", self._manual_ok)

    def _manual_ok(self, rows):
        self.st["manual"], self.st["excel"] = rows, ""
        self.app.save_cfg()
        self.log(t("man_ok", len(rows)))
        self.refresh_all()
        self.load_plan()

    def pick_folder(self):
        f = filedialog.askdirectory()
        if f:
            self.st["folder"] = f
            self.app.save_cfg()
            self.refresh_all()

    def load_plan(self):
        if not self.st["excel"] and not self.st.get("manual"):
            messagebox.showinfo("Download POD", t("pod_need_excel"))
            return False
        try:
            rows = self.st.get("manual") or R.read_pod_excel(self.st["excel"])
        except Exception as e:
            messagebox.showerror("Download POD", t("pod_excel_fail", e))
            return False
        if not rows:
            messagebox.showinfo("Download POD", t("pod_excel_empty"))
            return False
        items = wa_pod.build_plan(rows, self.st["folder"])
        wa_pod.init_db(self.app.db)
        for it in items:
            wa_pod.db_set(self.app.db, it["resi"], it["urut"], it["status"], it["note"])
        self.st["items"] = items
        c = lambda s: sum(1 for x in items if x["status"] == s)
        ok = len(items) - c(wa_pod.ST_BAD) - c(wa_pod.ST_DUP)
        self.log(t("pod_excel_ok", len(items), ok, c(wa_pod.ST_BAD), c(wa_pod.ST_DUP), c(wa_pod.ST_EXIST)))
        self.refresh_table()
        return True

    def running(self):
        th = self.st.get("thread")
        return bool(th and th.is_alive())

    def bg(self, fn):
        th = threading.Thread(target=fn, daemon=True)
        th.start()
        return th

    def open_chrome(self):
        self.log(t("pod_chrome_opening"))

        def work():
            try:
                ok = wa_pod.open_chrome_wa(self.log)
                if ok:
                    self.log(t("pod_chrome_ready"))
            except Exception as e:
                msg = str(e)
                self.log("ERROR: %s" % msg[:200])
                self.app.after(0, lambda m=msg: messagebox.showerror("Download POD", m[:600]))
        self.bg(work)

    def check_wa(self):
        def work():
            try:
                res = wa_pod.check_job(self.log)
                txt = "\n".join("%s: %s" % kv for kv in res.items())
                self.app.after(0, lambda: messagebox.showinfo(t("pod_check_title"), txt))
            except Exception as e:
                msg = str(e)
                self.app.after(0, lambda m=msg: messagebox.showerror(t("pod_check_title"), t("pod_check_fail", m)))
        self.bg(work)

    def diag(self):
        def work():
            try:
                path = wa_pod.diag_job(self.log)
                self.app.after(0, lambda: messagebox.showinfo("Download POD", t("pod_diag_ok", path)))
            except Exception as e:
                msg = str(e)
                self.app.after(0, lambda m=msg: messagebox.showerror("Download POD", t("pod_check_fail", m)))
        self.bg(work)

    def foto_diag(self):
        ans = messagebox.askyesnocancel("Download POD", t("pod_foto_ask"))
        if ans is None:
            return
        label = "jelas" if ans else "loading"

        def work():
            try:
                path, n, data = wa_pod.foto_diag_job(self.log, label)
                if isinstance(data, dict) and data.get("error"):
                    raise RuntimeError(data["error"])
                self.app.after(0, lambda: messagebox.showinfo("Download POD", t("pod_foto_ok", path, n)))
            except Exception as e:
                msg = str(e)
                self.app.after(0, lambda m=msg: messagebox.showerror("Download POD", t("pod_check_fail", m)))
        self.bg(work)

    def reset_group(self):
        self.app.pod_group = ""
        self.app.save_cfg()
        self.refresh_all()
        self.log(t("pod_group_reset"))

    RETRY = (wa_pod.ST_FAIL, wa_pod.ST_NOTFOUND, wa_pod.ST_STOP)

    def retry_failed(self):
        if self.running():
            messagebox.showinfo("Download POD", t("pod_running"))
            return
        counts = retry_ui.count_failed(self.st["items"], self.RETRY)
        if not counts:
            messagebox.showinfo("Download POD", t("retry_none"))
            return
        sel = retry_ui.choose_statuses(self.app, counts)
        if not sel:
            return
        self.st["only"] = {x["resi"] for x in self.st["items"] if x["status"] in sel}
        self.start(retry=True)

    def start(self, retry=False):
        if self.app.full_auto_running():
            messagebox.showinfo("Download POD", t("m4a_busy_other"))
            return
        if self.running():
            messagebox.showinfo("Download POD", t("pod_running"))
            return
        if not self.st["folder"]:
            messagebox.showinfo("Download POD", t("pod_need_folder"))
            return
        if not retry:
            self.st["only"] = None
            if not self.load_plan():
                return
        only = self.st.get("only") if retry else None
        if retry:
            todo = [x for x in self.st["items"] if x["resi"] in (only or ()) and x["status"] in self.RETRY]
        else:
            todo = [x for x in self.st["items"] if x["status"] == wa_pod.ST_TODO]
        if not todo:
            messagebox.showinfo("Download POD", t("pod_nothing"))
            return
        uitools.front(self.app)
        if not messagebox.askyesno("Download POD", t("pod_confirm", len(todo)), parent=self.app):
            self.st["only"] = None
            return
        if retry:  # siapkan ulang hanya resi terpilih
            for it in todo:
                it["status"], it["note"] = wa_pod.ST_TODO, ""
                wa_pod.db_set(self.app.db, it["resi"], it["urut"], it["status"], it["note"])
            self.refresh_table()
        stop = self.st["stop"]
        stop.clear()
        cfg = {"folder": self.st["folder"], "jeda": self.st["jeda"], "group": self.app.pod_group,
               "on_group": self.set_group}
        app = self.app

        def on_item(it):
            wa_pod.db_set(app.db, it["resi"], it["urut"], it["status"], it["note"])
            app.after(0, lambda: self.update_item(it))

        def work():
            try:
                wa_pod.run_job(cfg, todo if retry else self.st["items"], on_item, self.log, stop)
            except Exception as e:
                m = str(e).strip() or type(e).__name__
                self.log("ERROR: %s" % m[:300])
                app.after(0, lambda m=m: messagebox.showerror("Download POD", m[:600]))
            finally:
                app.after(0, lambda: (self.refresh_all(), self.log(t("pod_done"))))
        self.st["thread"] = self.bg(work)

    def set_group(self, name):
        self.app.pod_group = name
        self.app.save_cfg()

    def stop(self):
        self.st["stop"].set()

    def export(self):
        if not self.st["items"]:
            messagebox.showinfo("Download POD", t("pod_excel_empty"))
            return
        out = filedialog.askdirectory(title=t("export_title"))
        if not out:
            return
        try:
            p = wa_pod.export_report(self.st["items"], out)
        except Exception as e:
            self.app.on_error(t("report_title"), e)
            return
        messagebox.showinfo(t("report_title"), t("pod_report_ok", p))
