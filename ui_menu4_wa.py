"""Menu 4 "POD → Retur", bagian "WhatsApp": baca grup menurut rentang waktu dan Mode Standby.

Bot hanya MEMBACA grup (m4_wa): tidak mengetik, tidak menekan Enter, tidak mengklik pesan. Resi yang ditemukan dimasukkan
ke Daftar Resi; pengunduhan foto dan pendaftaran dilakukan bagian Proses (cek JMS dulu, baru unduh)."""
import threading
import tkinter as tk
from tkinter import ttk

import m4_auto as AUTO
import m4_ctl as CTL
import m4_list as L
import m4_wa as W
import pickers
import resi as R
import retry_ui
import ui_b
import uitools
import widgets_b
from anim import AnimButton
from dlg_b import messagebox
from i18n import t

KEY = "podretur"
MODE_KEYS = ("m4w_r_today", "m4w_r_yesterday", "m4w_r_day", "m4w_r_span")
MODES = ("today", "yesterday", "day", "span")
DIR_KEYS = ("m4w_d_new", "m4w_d_old")
WCOLS = ("n", "when", "resi", "state")
STATE_KEYS = {W.S_NEW: "m4w_s_baru", W.S_DONE: "m4w_s_berhasil", W.S_IN_LIST: "m4w_s_ada", W.S_CHECK: "m4w_s_periksa"}
PROBLEM_KEYS = {W.NO_MAIN: "m4w_p_no_main", W.NO_MSG: "m4w_p_no_msg", W.NO_STAMP: "m4w_p_no_stamp"}
STANDBY_MS = 10000


class WaSection:
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.st = app.m4_state
        self.ctl = CTL.get(app)
        self.rows = self.st.setdefault("wa_rows", [])
        self.last = self.st.get("wa_last", "")
        if not self.rows:                          # hasil bacaan sebelumnya tersimpan di database: pulihkan setelah aplikasi dibuka lagi
            try:
                self.rows[:] = W.load_rows(self.app.db)
            except Exception as e:
                CTL.log_error(e, "Menu 4 WhatsApp (muat hasil)")
        self.build()
        self.ctl.attach("wa", self)
        self.fill_table()
        try:
            ls = W.last_scan(self.app.db)
            if ls and ls["start"]:
                rng = W.Range(ls["start"], ls["end"] or ls["start"])
                self.say(t("m4w_last_scan", ls["kapan"][:16], W.verdict(ls, rng)))
        except Exception:
            pass

    def title(self):
        return t("tab_podretur")

    # ------------------------------------------------------------------ tampilan
    def btn(self, text, cmd, kind="normal"):
        b = AnimButton(self._r1, text, cmd, self.app.pal(KEY), kind, font=(self.app.font_family, 10))
        self._r1.add(b)
        return b

    def group(self, label, widget_fn):
        pal = self.app.pal(KEY)
        f = tk.Frame(self._r2, bg=pal["bg"])
        ttk.Label(f, text=label).pack(side="left", padx=(0, 4))
        widget_fn(f)
        self._r2.add(f)
        return f

    def build(self):
        pg, pal, fam = self.parent, self.app.pal(KEY), self.app.font_family
        hint = ttk.Label(pg, text=t("m4w_hint"), style="Hint.TLabel", wraplength=700, justify="left", padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        self._r1 = ui_b.Flow(pg, pal)
        self._r1.pack(fill="x", padx=10, pady=(4, 2))
        self.btn(t("m4w_open"), self.open_wa, "green")
        self.btn(t("m4w_check"), self.check_wa)
        self.b_read = self.btn(t("m4w_read"), self.read, "accent")
        self.b_stop = self.btn(t("m4w_stop"), self.stop, "gray")
        self.btn(t("m4w_add"), self.add_to_list)
        self.b_standby = self.btn(t("m4w_sb_start"), self.toggle_standby)
        self._r2 = ui_b.Flow(pg, pal)
        self._r2.pack(fill="x", padx=10, pady=(6, 2))
        self.v_mode = tk.StringVar()
        self.v_d1 = tk.StringVar(value=self.st.get("wa_d1", ""))
        self.v_d2 = tk.StringVar(value=self.st.get("wa_d2", ""))
        self.v_t1 = tk.StringVar(value=self.st.get("wa_t1", "00:00"))
        self.v_t2 = tk.StringVar(value=self.st.get("wa_t2", "23:59"))

        def combo(vals, idx_key, width, default=0):
            def mk(f):
                cb = widgets_b.ComboB(f, pal, (fam, 10), [t(k) for k in vals], width=width, bg=pal["bg"])
                cb.current(min(max(int(self.st.get(idx_key, default)), 0), len(vals) - 1))
                cb.pack(side="left")
                setattr(self, idx_key, cb)
            return mk

        def entry(var, w):
            return lambda f: ttk.Entry(f, textvariable=var, width=w).pack(side="left")

        self.group(t("m4a_l_mode"), combo(("m4a_mode_semi", "m4a_mode_full"), "wa_auto", 16, default=1))   # Full Otomatis = bawaan
        self.wa_auto.bind("<<ComboboxSelected>>", lambda e: (self.st.__setitem__("wa_auto", self.wa_auto.current()), self.sync_buttons()))
        self.v_keep = tk.IntVar(value=int(self.st.get("wa_keep_sb", 1)))
        # kotak ini hanya berlaku di Full Otomatis: disembunyikan di Semi (lihat sync_buttons)
        self.g_keep = self.group("", lambda f: ttk.Checkbutton(f, text=t("m4a_keep_standby"), variable=self.v_keep).pack(side="left"))
        def entry_pick(var, w, kind, on_pick=None):
            """Kotak isian (tetap bisa diketik) + tombol ▾ pembuka kalender / pemilih jam."""
            def mk(f):
                e = ttk.Entry(f, textvariable=var, width=w)
                e.pack(side="left")
                cls = pickers.DatePick if kind == "date" else pickers.TimePick
                b = cls(f, pal, (fam, 10), var, anchor=e, bg=pal["bg"], on_pick=on_pick)
                b.pack(side="left", padx=(4, 0))
                setattr(self, "pick_%s_%s" % (kind, str(var)), b)
            return mk

        def quick(f):
            for key, kind in (("cal_q_today", "today"), ("cal_q_yesterday", "yesterday"), ("cal_q_last7", "last7")):
                AnimButton(f, t(key), lambda k=kind: self.quick_range(k), pal, "normal", font=(fam, 10)).pack(side="left", padx=(0, 4))

        self.group(t("m4w_l_range"), combo(MODE_KEYS, "wa_mode", 16))
        self.group("", quick)
        self.group(t("m4w_l_date"), entry_pick(self.v_d1, 11, "date", lambda d: self.mode_after_pick(1)))
        self.group(t("m4w_l_to"), entry_pick(self.v_d2, 11, "date", lambda d: self.mode_after_pick(2)))
        self.group(t("m4w_l_time"), entry_pick(self.v_t1, 6, "time"))
        self.group(t("m4w_l_to"), entry_pick(self.v_t2, 6, "time"))
        self.group(t("m4w_l_dir"), combo(DIR_KEYS, "wa_dir", 24))
        self.status = ttk.Label(pg, text=self.last, anchor="w", padding=(6, 2), style="Hint.TLabel")
        ui_b.wrap_status(self.status)
        self.status.pack(side="bottom", fill="x")
        self.cnt = ttk.Label(pg, text="", anchor="w", padding=(12, 0, 12, 0))
        self.cnt.pack(fill="x")
        card = ui_b.RoundBox(pg, pal["field"], pal["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=WCOLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, pal["field"])
        self.tv.configure(yscrollcommand=sb.set)
        sb.watch(self.tv)
        for c, k, w in zip(WCOLS, ("m4l_col_no", "m4w_col_when", "m4w_col_resi", "m4w_col_state"), (46, 150, 160, 240)):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, minwidth=60, anchor="w", stretch=(c == "state"))
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cc = retry_ui.attach_copy(self.app, self.tv, self.say, sync_rows=True)
        self.sync_standby_button()
        self.auto = AUTO.get(self.app)
        self.auto.on_list_changed = self.list_changed
        self.auto.on_found = self.auto_found
        self.auto.on_check = self.auto_check
        self.sync_buttons()

    def set_mode(self, mode):
        self.wa_mode.current(MODES.index(mode))

    def quick_range(self, kind):
        """Hari Ini / Kemarin / 7 Hari Terakhir: mengisi mode, tanggal, dan jam sekaligus (isian ketik tetap bisa diubah)."""
        mode, d1, d2 = pickers.quick_range(kind)
        self.set_mode(mode)
        self.v_d1.set(pickers.fmt_date(d1))
        self.v_d2.set(pickers.fmt_date(d2))
        self.v_t1.set("00:00")
        self.v_t2.set("23:59")

    def mode_after_pick(self, which):
        """Memilih tanggal di kalender: mode 'Hari ini/Kemarin' tidak memakai tanggal, jadi otomatis jadi 'Satu tanggal'
        (kalender Tanggal) atau 'Rentang tanggal' (kalender sampai)."""
        cur = MODES[self.wa_mode.current()] if 0 <= self.wa_mode.current() < len(MODES) else "day"
        if which == 2:
            self.set_mode("span")
        elif cur in ("today", "yesterday"):
            self.set_mode("day")

    def full_mode(self):
        try:
            return self.wa_auto.current() == 1
        except Exception:
            return False

    def sync_buttons(self):
        """Tombol mengikuti mode: di Full Otomatis 'Baca Grup' menjadi 'Mulai Full Otomatis', dst."""
        try:
            on = self.auto.running
            full = self.full_mode() or on
            self._r2.show(self.g_keep, full)
            self.b_read.configure(text=t("m4a_start") if full else t("m4w_read"))
            self.b_stop.configure(text=t("m4a_stop") if full else t("m4w_stop"))
            self.b_standby.configure(text=t("m4a_sb_start") if full else (t("m4w_sb_stop") if self.st.get("standby") else t("m4w_sb_start")))
            # Standby tersendiri hanya berguna di Full Otomatis; di Semi disembunyikan (kecuali sedang berjalan, supaya bisa dihentikan)
            self._r1.show(self.b_standby, full or bool(self.st.get("standby")))
        except Exception:
            pass

    def list_changed(self):
        try:
            tab = getattr(self.app, "menu4_tab", None)
            if tab is not None and getattr(tab, "list_sec", None) is not None:
                tab.list_sec.refresh_all()
        except Exception as e:
            CTL.log_error(e, "Menu 4 Full Otomatis (muat ulang daftar)")

    def auto_found(self, entries):
        self.rows[:0] = [dict(e, state=W.S_IN_LIST) for e in entries]
        self.fill_table()

    def auto_check(self, entries):
        """Foto tanpa resi di caption (Full Otomatis / Standby): ditampilkan sebagai Perlu Pemeriksaan, tidak diproses."""
        self.rows[:0] = [dict(e, state=W.S_CHECK) for e in entries]
        self.fill_table()

    def say(self, msg):
        self.last = self.st["wa_last"] = msg
        try:
            self.status.config(text=msg)
        except Exception:
            pass

    def on_show(self):
        self.fill_table()

    def on_ctl(self, kind, *a):
        if kind == "state":
            self.sync_buttons()
        if kind == "alert" and self.st.get("standby"):
            self.stop_standby(t("m4w_sb_hold"))

    def fill_table(self):
        try:
            self.tv.delete(*self.tv.get_children())
            for i, e in enumerate(self.rows, 1):
                self.tv.insert("", "end", values=(i, e["when"].strftime("%d-%m-%Y %H:%M"), e["resi"] or t("m4w_no_resi"), t(STATE_KEYS[e["state"]])))
            self.cnt.config(text=t("m4w_count", len(self.rows)))
        except Exception:
            pass

    # ------------------------------------------------------------------ WhatsApp Web
    def open_wa(self):
        import wa_pod

        def work():
            try:
                ok = wa_pod.open_chrome_wa(lambda m: self.app.after(0, lambda m=m: self.say(m)))
                self.app.after(0, lambda: self.say(t("m4w_opened") if ok is not False else t("m4w_open_fail")))
            except Exception as e:
                self.app.after(0, lambda e=e: self.say(t("m4w_err", str(e)[:160])))
        threading.Thread(target=work, daemon=True).start()

    def check_wa(self):
        import wa_pod
        if self.busy():
            messagebox.showinfo(self.title(), t("m4w_busy"), parent=self.app)
            return
        self.st["wa_busy"] = True
        self.say(t("m4w_checking"))

        def work():
            try:
                res = wa_pod.check_job(lambda m: None)
                txt = "\n".join("%s: %s" % (k, v) for k, v in res.items())
                self.app.after(0, lambda: (self.say(t("m4w_checked")), messagebox.showinfo(self.title(), txt, parent=self.app)))
            except Exception as e:
                self.app.after(0, lambda e=e: self.say(t("m4w_err", str(e)[:200])))
            finally:
                self.st["wa_busy"] = False
        threading.Thread(target=work, daemon=True).start()

    def busy(self):
        return bool(self.ctl.busy() or self.ctl.other_busy())

    # ------------------------------------------------------------------ baca grup
    def read(self):
        if self.auto.running or self.full_mode():
            self.start_full(False)
            return
        if self.busy():
            messagebox.showinfo(self.title(), t("m4w_busy"), parent=self.app)
            return
        mi, di = self.wa_mode.current(), self.wa_dir.current()
        self.st.update(wa_mode=mi, wa_dir=di, wa_d1=self.v_d1.get(), wa_d2=self.v_d2.get(), wa_t1=self.v_t1.get(), wa_t2=self.v_t2.get())
        rng, err = W.build_range(MODES[mi], self.v_d1.get(), self.v_d2.get(), self.v_t1.get(), self.v_t2.get(), newest_first=(di == 0))
        if rng is None:
            messagebox.showinfo(self.title(), t("m4w_bad_" + err), parent=self.app)
            return
        self.app.save_cfg()
        self.stop_ev = threading.Event()
        self.st["wa_busy"] = True
        self.say(t("m4w_reading", rng.text()))

        def tick(n, oldest):
            old = oldest.strftime("%d-%m %H:%M") if oldest else "-"
            self.app.after(0, lambda: self.say(t("m4w_scanning", n, old)))

        def waiting(stage, total, remaining, old):
            self.app.after(0, lambda: self.say(t("m4w_waiting", stage, total, remaining, old)))

        def work():
            try:
                res = W.scan_job(rng, self.stop_ev, lambda m: None, tick, on_wait=waiting)
                self.app.after(0, lambda: self.done(res, rng))
            except Exception as e:
                self.app.after(0, lambda e=e: self.fail(e))
            finally:
                self.st["wa_busy"] = False
        threading.Thread(target=work, daemon=True).start()

    def start_full(self, standby_only):
        """Full Otomatis: baca grup (atau hanya Standby) dan proses tiap resi sampai selesai. Semi Otomatis tidak disentuh."""
        if self.auto.running:                     # tombol yang sama = sudah berjalan
            messagebox.showinfo(self.title(), t("m4a_semi_busy_auto"), parent=self.app)
            return
        if self.busy() or self.st.get("standby"):
            messagebox.showinfo(self.title(), t("m4w_busy"), parent=self.app)
            return
        if not self.st.get("pod_folder") or not self.ctl.folder_ok():
            messagebox.showinfo(self.title(), t("m4w_sb_need_folder"), parent=self.app)
            return
        if self.app.worker is None:
            messagebox.showinfo(self.title(), t("m4a_no_jms"), parent=self.app)
            return
        rng = None
        if not standby_only:
            mi, di = self.wa_mode.current(), self.wa_dir.current()
            self.st.update(wa_mode=mi, wa_dir=di, wa_d1=self.v_d1.get(), wa_d2=self.v_d2.get(), wa_t1=self.v_t1.get(),
                           wa_t2=self.v_t2.get(), wa_keep_sb=int(self.v_keep.get()))
            rng, err = W.build_range(MODES[mi], self.v_d1.get(), self.v_d2.get(), self.v_t1.get(), self.v_t2.get(),
                                     newest_first=(di == 0))
            if rng is None:
                messagebox.showinfo(self.title(), t("m4w_bad_" + err), parent=self.app)
                return
        self.app.save_cfg()
        uitools.front(self.app)
        txt = t("m4a_ask_standby") if rng is None else t("m4a_ask_range", rng.text(), t("m4a_hint"))
        if not messagebox.askyesno(self.title(), txt, parent=self.app):
            return
        self.auto.start(rng, standby=bool(self.v_keep.get()) or rng is None)
        self.sync_buttons()
        self.say(t("m4a_started", rng.text() if rng else t("m4a_standby_only")))

    def stop(self):
        if self.auto.running:
            self.auto.stop()
            self.say(t("m4w_stopping"))
            return
        ev = getattr(self, "stop_ev", None)
        if ev is not None:
            ev.set()
        self.say(t("m4w_stopping"))

    def fail(self, e):
        CTL.log_error(e, "Menu 4 WhatsApp")
        self.say(t("m4w_err", (str(e).splitlines() or [type(e).__name__])[0][:200]))

    def done(self, res, rng):
        if res["reason"] in PROBLEMS_SET:
            self.rows[:] = []
            self.fill_table()
            self.say(t(PROBLEM_KEYS[res["reason"]]))
            return
        in_list = [it["resi"] for it in self.ctl.active().items]
        rows = W.classify(res["entries"], self.app.db, in_list)
        checks = [dict(e, state=W.S_CHECK) for e in (res.get("checks") or [])]      # foto tanpa resi: Perlu Pemeriksaan
        c = {s: sum(1 for e in rows if e["state"] == s) for s in (W.S_NEW, W.S_DONE, W.S_IN_LIST)}
        msg = t("m4w_res", len(rows), c[W.S_NEW], c[W.S_DONE], c[W.S_IN_LIST], res["in_range"], res["photos"])
        if checks:
            msg += " " + t("m4w_nocap", len(checks))
        self.rows[:] = sorted(rows + checks, key=lambda e: e["when"], reverse=bool(rng.newest_first))
        self.fill_table()
        if res["reason"] == W.STOP:
            msg = t("m4w_p_stop") + " " + msg
        prog = res.get("progress") or dict(oldest=None, complete=res["complete"], reason=res["reason"])
        msg += " " + W.verdict(prog, rng)             # 'Selesai' hanya bila terbukti; bila tidak, jelas sampai mana
        try:                                           # titik bacaan + daftar hasil disimpan permanen
            W.save_scan(self.app.db, rng, prog, "semi", len(self.rows))
            W.save_rows(self.app.db, self.rows)
        except Exception as e:
            CTL.log_error(e, "Menu 4 WhatsApp (simpan hasil)")
        self.say(msg)

    # ------------------------------------------------------------------ masukkan ke Daftar Resi
    def add_resis(self, resis, ask=True):
        """Masukkan resi ke daftar aktif (atau daftar WhatsApp baru). Mengembalikan (jumlah ditambah, nama daftar) atau None."""
        act = self.ctl.active()
        text = "\n".join(resis)
        if act.id is not None and ask:
            r = messagebox.askyesnocancel(self.title(), t("m4w_add_ask", len(resis), act.name), parent=self.app)
            if r is None:
                return None
            if not r:
                act = None
        if act is not None and act.id is not None:
            res = act.add_text(text)
            added = res["added"]
        else:
            parsed = R.parse_text(text)
            act = self.ctl.active()
            act.create(L.default_name(L.SRC_WA), parsed, L.SRC_WA)
            added = len(parsed["items"])
            self.st["list_id"] = act.id
        try:
            self.app.save_cfg()
            tab = getattr(self.app, "menu4_tab", None)
            if tab is not None and getattr(tab, "list_sec", None) is not None:
                tab.list_sec.refresh_all()
        except Exception as e:
            CTL.log_error(e, "Menu 4 WhatsApp (muat ulang daftar)")
        self.ctl.notify("refresh")
        return added, act.name

    def add_to_list(self):
        new = [e["resi"] for e in self.rows if e["state"] == W.S_NEW]
        if not new:
            self.say(t("m4w_add_none"))
            messagebox.showinfo(self.title(), t("m4w_add_none"), parent=self.app)
            return
        out = self.add_resis(new, ask=True)
        if out is None:
            return
        for e in self.rows:
            if e["state"] == W.S_NEW:
                e["state"] = W.S_IN_LIST
        self.fill_table()
        self.say(t("m4w_added", out[0], out[1]))

    # ------------------------------------------------------------------ Mode Standby
    def sync_standby_button(self):
        self.sync_buttons()

    def toggle_standby(self):
        if self.auto.running or (self.full_mode() and not self.st.get("standby")):
            self.start_full(True)
            return
        if self.st.get("standby"):
            self.stop_standby(t("m4w_sb_off"))
            return
        if self.busy():
            messagebox.showinfo(self.title(), t("m4w_busy"), parent=self.app)
            return
        if not self.st.get("pod_folder") or not self.ctl.folder_ok():
            messagebox.showinfo(self.title(), t("m4w_sb_need_folder"), parent=self.app)
            return
        uitools.front(self.app)
        if not messagebox.askyesno(self.title(), t("m4w_sb_ask"), parent=self.app):
            return
        self.sb_stop = threading.Event()
        self.st["standby"] = True
        self.st["standby_pending"] = False
        self.sync_standby_button()
        self.say(t("m4w_sb_on"))

        def on_new(entries):
            self.app.after(0, lambda: self.sb_new(entries))

        def work():
            try:
                W.standby_job(self.sb_stop, lambda m: None, on_new, paused=lambda: bool(self.ctl.busy() or self.st.get("wa_busy")))
            except Exception as e:
                self.app.after(0, lambda e=e: (CTL.log_error(e, "Menu 4 Standby"), self.stop_standby(t("m4w_err", str(e)[:160]))))
        threading.Thread(target=work, daemon=True).start()
        self.app.after(STANDBY_MS, self.sb_tick)

    def stop_standby(self, msg=""):
        ev = getattr(self, "sb_stop", None)
        if ev is not None:
            ev.set()
        self.st["standby"] = False
        self.sync_standby_button()
        if msg:
            self.say(msg)

    def sb_new(self, entries):
        if not self.st.get("standby"):
            return
        rows = W.classify(entries, self.app.db, [it["resi"] for it in self.ctl.active().items])
        new = [e["resi"] for e in rows if e["state"] == W.S_NEW]
        if not new:
            return
        try:
            self.add_resis(new, ask=False)
        except Exception as e:
            CTL.log_error(e, "Menu 4 Standby (masuk daftar)")
            return
        self.rows[:0] = [dict(e, state=W.S_IN_LIST) for e in rows if e["state"] == W.S_NEW]
        self.fill_table()
        self.st["standby_pending"] = True
        self.say(t("m4w_sb_new", len(new)))

    def sb_tick(self):
        if not self.st.get("standby"):
            return
        try:
            if self.st.get("standby_pending") and not self.busy() and self.app.worker is not None:
                self.st["standby_pending"] = False
                S = self.ctl.prepare(touch=True)
                if S[CTL.RUN.FOTO_HILANG] or S["to_analyse"] or S["to_run"]:
                    self.ctl.start(register=True, analyse=True, limit=None, fetch=True, check=True)
        except Exception as e:
            CTL.log_error(e, "Menu 4 Standby (proses)")
        self.app.after(STANDBY_MS, self.sb_tick)


PROBLEMS_SET = set(W.PROBLEMS)
