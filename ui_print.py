"""Tab Print Resi (abu-abu): tampilan dan penghubung ke bot cetak (printbot)."""
import os
import time
import threading
import tkinter as tk
from tkinter import ttk, filedialog

from dlg_b import messagebox

import resi as R
import ui_manual_old as MO
import printbot as PB
import printwin
import ui_b
import widgets_b
import uitools
import retry_ui
from anim import AnimButton
from i18n import t

COLS = ("urut", "resi", "status", "note")
COL_KEYS = ("pod_col_no", "pod_col_resi", "pod_col_status", "pod_col_note")
PACES = [("pod_pace_fast", 0.6), ("pod_pace_normal", 1.0), ("pod_pace_slow", 2.0)]


class PrintTab:
    """Keadaan disimpan di app.print_state agar tidak hilang saat tampilan dibangun ulang."""

    def __init__(self, app, page):
        self.app, self.page = app, page
        self.st = app.print_state
        self.build()
        self.refresh_all()

    def btn(self, parent, text, cmd, kind="normal"):
        b = AnimButton(parent, text, cmd, self.app.pal("print"), kind, font=(self.app.font_family, 10))
        if hasattr(parent, "add"):
            parent.add(b)
        else:
            b.pack(side="left", padx=(0, 6), pady=2)
        return b

    def build(self):
        pg = self.page
        self.cards = ui_b.StatCards(pg, self.app.pal("print"), (t("card_total"), t("card_printed"), t("card_bad"), t("card_wait")),
                                    self.app.font_family)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        hint = ttk.Label(pg, text=t("prt_hint"), style="Hint.TLabel", wraplength=700, justify="left",
                         padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        self._hint = hint
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        r1 = ui_b.Flow(pg, self.app.pal("print"))
        r1.pack(fill="x", padx=10, pady=(4, 2))
        self._r1 = r1
        self.btn(r1, t("pod_pick_excel"), self.pick_excel)
        self.btn(r1, t("man_btn"), self.manual_input)
        self.btn(r1, t("pod_check_excel"), self.load_plan)
        self.btn(r1, t("prt_open_site"), self.open_site, "red")
        self.btn(r1, t("prt_open_page"), self.open_page)
        r2 = r1
        self.btn(r2, t("prt_calib"), self.calibrate)
        self.btn(r2, t("prt_start"), lambda: self.start(False), "accent")
        self.btn(r2, t("pod_stop"), self.stop, "gray")
        self.btn(r2, t("kill_bot"), self.app.kill_bots, "gray")
        self.btn(r2, t("reset_chrome"), self.app.reset_chrome)
        self.btn(r2, t("retry_btn"), self.retry_failed)
        self.btn(r2, t("pod_export"), self.export)
        self.btn(r2, t("copy_all_btn"), lambda: retry_ui.copy_table(self.app, self.tv, False, self.log))
        info = ttk.Frame(pg, padding=(10, 4, 10, 0))
        info.pack(fill="x")
        self.reg_hide_now(info)
        self.cb = widgets_b.ComboB(info, self.app.pal("print"), (self.app.font_family, 10), [t(k) for k, _ in PACES],
                                   width=16, bg=self.app.pal("print")["bg"])
        self.cb.current(self.pace_index())
        self.cb.bind("<<ComboboxSelected>>", self.on_pace)
        self.cb.pack(side="right")
        ttk.Label(info, text=t("pod_pace")).pack(side="right", padx=(0, 6))
        self.cb_order = widgets_b.ComboB(info, self.app.pal("print"), (self.app.font_family, 10),
                                         [t("prt_order_orig"), t("prt_order_rev")], width=16, bg=self.app.pal("print")["bg"])
        self.cb_order.current(1 if self.st.get("reverse") else 0)
        self.cb_order.bind("<<ComboboxSelected>>", self.on_order)
        self.cb_order.pack(side="right", padx=(0, 12))
        ttk.Label(info, text=t("prt_order")).pack(side="right", padx=(0, 6))
        self.app.float_toggle(info, "print", "jms")
        pbox, self.lbl_path = ui_b.path_box(info, self.app.pal("print"), self.app.font_family)
        pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.lbl_sum = ttk.Label(pg, text="", padding=(10, 6))
        self.prog = ui_b.ProgressCard(pg, self.app.pal("print"), self.app.font_family)
        self.prog.pack(fill="x", padx=10, pady=(4, 4))
        self.prog.watch(self.running)
        self.prog.set_text(self.st.get("last", ""))
        self.status = ttk.Label(pg, text=self.st.get("last", ""), anchor="w", padding=(6, 2), style="Hint.TLabel")
        self.status.pack(side="bottom", fill="x")
        card = ui_b.RoundBox(pg, self.app.pal("print")["field"], self.app.pal("print")["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=COLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, self.app.pal("print")["field"])
        self.tv.configure(yscrollcommand=sb.set)
        for c, k, w in zip(COLS, COL_KEYS, (50, 170, 210, 460)):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, anchor="w")
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cell = retry_ui.attach_copy(self.app, self.tv, self.log)
        self.chips = ui_b.ChipLayer(self.tv, 2, self.app.font_family, self.cell.on_press)

    def reg_hide_now(self, anchor):
        self.app.reg_hide("print", [self.cards], [self._hint, self._r1], anchor)

    # ------------------------------------------------------------------ data
    def pace_index(self):
        j = self.st["jeda"]
        return min(range(len(PACES)), key=lambda i: abs(PACES[i][1] - j))

    def on_pace(self, _e=None):
        i = self.cb.current()
        if 0 <= i < len(PACES):
            self.st["jeda"] = PACES[i][1]
            self.app.save_cfg()

    def on_order(self, _e=None):
        """Urutan Asli / Balik Urutan. Tidak disimpan ke pengaturan: tiap aplikasi dibuka kembali ke Urutan Asli."""
        self.st["reverse"] = (self.cb_order.current() == 1)
        self.refresh_table()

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
        self.lbl_path.config(text=t("prt_path", src))
        self.refresh_table()

    def refresh_table(self):
        self.tv.delete(*self.tv.get_children())
        for it in PB.print_order(self.st["items"], self.st.get("reverse", False)):   # tabel = urutan cetak sebenarnya
            self.tv.insert("", "end", iid="r%d" % it["urut"], values=(it["urut"], it["resi"], it["status"], it["note"]))
        self.refresh_summary()

    def refresh_summary(self):
        items = self.st["items"]
        c = lambda *ss: sum(1 for x in items if x["status"] in ss)
        self.lbl_sum.config(text=t("prt_summary", len(items), c(PB.PR_OK), c(PB.PR_TEST),
                                   c(PB.PR_NOTFOUND, PB.PR_CHECK, PB.PR_CLODOP), c(PB.PR_BAD, PB.PR_DUP),
                                   c(PB.PR_TODO)))
        self.prog.config(maximum=max(len(items), 1), value=len(items) - c(PB.PR_TODO))
        self.cards.set(len(items), c(PB.PR_OK), c(PB.PR_NOTFOUND, PB.PR_CHECK, PB.PR_CLODOP, PB.PR_BAD, PB.PR_DUP),
                       c(PB.PR_TODO))

    def update_item(self, it):
        try:
            iid = "r%d" % it["urut"]
            if self.tv.exists(iid):
                self.tv.item(iid, values=(it["urut"], it["resi"], it["status"], it["note"]))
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
        MO.open_manual(self.app, "print", self._manual_ok)

    def _manual_ok(self, rows):
        self.st["manual"], self.st["excel"] = rows, ""
        self.app.save_cfg()
        self.log(t("man_ok", len(rows)))
        self.refresh_all()
        self.load_plan()

    def load_plan(self):
        if not self.st["excel"] and not self.st.get("manual"):
            messagebox.showinfo("Print Resi", t("pod_need_excel"))
            return False
        try:
            rows = self.st.get("manual") or R.read_pod_excel(self.st["excel"])
        except Exception as e:
            messagebox.showerror("Print Resi", t("pod_excel_fail", e))
            return False
        if not rows:
            messagebox.showinfo("Print Resi", t("pod_excel_empty"))
            return False
        PB.init_db(self.app.db)
        self.st["items"] = PB.build_plan(rows, PB.db_printed(self.app.db))
        self.log(t("prt_excel_ok", len(self.st["items"])))
        self.refresh_table()
        return True

    def running(self):
        return bool(self.st.get("busy"))

    def _need_worker(self):
        if not self.app.worker:
            messagebox.showerror("Print Resi", t("prt_no_worker"))
            return None
        return self.app.worker

    def _err(self, msg):
        self.log("ERROR: %s" % msg[:200])
        self.app.after(0, lambda m=msg: messagebox.showerror("Print Resi", m[:600]))

    def open_site(self):
        """Buka Chrome J&T (bila belum ada). Bila Chrome sudah terbuka, langsung ke Management Retur."""
        w = self._need_worker()
        if not w:
            return

        def job():
            try:
                if w.browser_alive():
                    w.open_print_page()
                    self.log(t("prt_page_ok"))
                else:
                    w.open_site()
                    self.log(t("prt_site_login"))
                    self.app.after(0, lambda: messagebox.showinfo("Print Resi", t("prt_site_login")))
            except Exception as e:
                self._err(str(e) or type(e).__name__)
        w.submit(job)
        self.log(t("prt_opening"))

    def open_page(self):
        w = self._need_worker()
        if not w:
            return

        def job():
            try:
                w.open_print_page()
                self.log(t("prt_page_ok"))
            except Exception as e:
                self._err(str(e) or type(e).__name__)
        w.submit(job)
        self.log(t("prt_opening"))

    RETRY = (PB.PR_CHECK, PB.PR_NOTFOUND, PB.PR_CLODOP, PB.PR_STOP)

    def retry_failed(self):
        if self.running():
            messagebox.showinfo("Print Resi", t("pod_running"))
            return
        counts = retry_ui.count_failed(self.st["items"], self.RETRY)
        if not counts:
            messagebox.showinfo("Print Resi", t("retry_none"))
            return
        sel = retry_ui.choose_statuses(self.app, counts)
        if not sel:
            return
        self.st["only"] = {x["resi"] for x in self.st["items"] if x["status"] in sel}
        self.start(False, retry=True)

    def start(self, test, retry=False):
        # Full Otomatis TIDAK menghalangi Print Resi: saat menganggur ia mengalah dan Print dikerjakan di Chrome JMS yang sama.
        if self.app.running and not self.app.full_auto_running():
            messagebox.showinfo("Print Resi", t("lane_busy_reg"))     # Registrasi Retur lama memegang jalur JMS
            return
        if self.running():
            messagebox.showinfo("Print Resi", t("pod_running"))
            return
        if not self._need_worker():
            return
        if not retry:
            self.st["only"] = None
            if not self.load_plan():
                return
        if retry:
            only = self.st.get("only") or ()
            todo = [x for x in self.st["items"] if x["resi"] in only and x["status"] in self.RETRY]
        else:
            todo = [x for x in self.st["items"] if x["status"] in (PB.PR_TODO, PB.PR_TEST)]
        if not todo:
            messagebox.showinfo("Print Resi", t("pod_nothing"))
            return
        todo = PB.print_order(todo, self.st.get("reverse", False))      # sesudah validasi: hanya urutan kerja yang dibalik
        if test:
            todo = todo[:3]
        uitools.front(self.app)
        if not messagebox.askyesno("Print Resi", t("prt_confirm_test" if test else "prt_confirm", len(todo)),
                                   parent=self.app):
            self.st["only"] = None
            return
        if retry:
            for it in todo:
                it["status"], it["note"] = PB.PR_TODO, ""
            self.refresh_table()
        stop = self.st["stop"]
        stop.clear()
        app, w, factor = self.app, self.app.worker, self.st["jeda"]
        off = app.cfg.get("print_btn_off")
        w.print_btn_off = tuple(off) if off else None

        def finish():
            self.st["busy"] = False
            app.after(0, lambda: (self.refresh_all(), self.log(t("prt_done"))))

        def job():
            fails = 0
            try:
                for it in todo:
                    if stop.is_set():
                        break
                    _sp = getattr(w, "safe_point", None)
                    blk = _sp(stop.is_set) if _sp else None        # penyegaran JMS berkala (bila diminta) di antara dua resi
                    if blk:
                        self.log(blk)
                        break
                    if not w.online() and not w.wait_online(self.log):
                        break
                    self.log(t("prt_working", it["resi"]))
                    try:
                        st, note = w.print_one(it["resi"], test, factor, self.log, stop)
                    except PB.PrintStop as e:
                        self.log("STOP: %s" % e)
                        app.after(0, lambda m=str(e): messagebox.showwarning("Print Resi", m))
                        break
                    except Exception as e:
                        st, note = PB.PR_CHECK, str(e).splitlines()[0][:150]
                    it["status"], it["note"] = st, note
                    fails = fails + 1 if note.startswith("Gagal di langkah") else 0
                    if st != PB.PR_TEST:  # uji coba tidak dicatat sebagai tercetak
                        PB.db_set(app.db, it["resi"], it["urut"], st, note)
                    app.after(0, lambda x=it: self.update_item(x))
                    if fails >= 2:  # kegagalan sama berulang: hentikan, jangan menandai banyak resi
                        m = t("prt_fail_stop", note)
                        self.log("STOP: %s" % note)
                        app.after(0, lambda m=m: messagebox.showwarning("Print Resi", m))
                        break
                    time.sleep(0.3 * factor)
            except Exception as e:
                self._err(str(e) or type(e).__name__)
            finally:
                finish()
        self.st["busy"] = True
        w.submit(job)

    def stop(self):
        self.st["stop"].set()

    def calibrate(self):
        if not messagebox.askokcancel("Print Resi", t("prt_calib_ask")):
            return
        app = self.app

        def work():
            try:
                dx, dy = printwin.calibrate(8)
                app.cfg["print_btn_off"] = [int(dx), int(dy)]
                if app.worker:
                    app.worker.print_btn_off = (int(dx), int(dy))
                app.save_cfg()
                self.log(t("prt_calib_ok"))
                app.after(0, lambda: messagebox.showinfo("Print Resi", t("prt_calib_ok")))
            except Exception as e:
                m = str(e)
                self.log("ERROR: %s" % m[:200])
                app.after(0, lambda m=m: messagebox.showerror("Print Resi", m))
        threading.Thread(target=work, daemon=True).start()

    def export(self):
        if not self.st["items"]:
            messagebox.showinfo("Print Resi", t("pod_excel_empty"))
            return
        out = filedialog.askdirectory(title=t("export_title"))
        if not out:
            return
        try:
            p = PB.export_report(self.st["items"], out)
        except Exception as e:
            self.app.on_error(t("report_title"), e)
            return
        messagebox.showinfo(t("report_title"), t("pod_report_ok", p))
