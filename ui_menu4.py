"""Tab 4 POD → Retur (ungu). Tahap 1: panel Mode Uji Akurasi (analisis foto POD di komputer ini saja).

Seluruh keadaan disimpan di app.m4_state agar tidak hilang saat tampilan dibangun ulang (ganti tema atau bahasa).
Analisis berjalan di utas latar; hasilnya lewat antrean dan diproses di utas utama (tanpa memanggil Tk dari utas lain).
"""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog

from dlg_b import messagebox

import i18n
import m4_logic as M
import podvision as pv
import retry_ui
import ui_b
import uitools
import widgets_b
from anim import AnimButton, TabButton
from i18n import t

try:                      # bagian Daftar Resi (Tahap 2): kegagalan memuatnya tidak boleh merusak tab lain
    import ui_menu4_list
    _LIST_ERR = None
except Exception as _e_list:
    ui_menu4_list, _LIST_ERR = None, _e_list
try:                      # bagian WhatsApp (Tahap 3): terpisah dan terjaga
    import ui_menu4_wa
    _WA_ERR = None
except Exception as _e_wa:
    ui_menu4_wa, _WA_ERR = None, _e_wa
try:                      # bagian Proses dan Daftar Periksa (Tahap 2): sama, terpisah dan terjaga
    import ui_menu4_run
    _RUN_ERR = None
except Exception as _e_run:
    ui_menu4_run, _RUN_ERR = None, _e_run

KEY = "podretur"
SECTIONS = (("list", "m4s_list"), ("run", "m4s_run"), ("check", "m4s_check"), ("wa", "m4s_wa"), ("uji", "m4s_uji"))
# (jarak kiri-kanan, ukuran huruf) tombol bagian, dari yang terlonggar ke yang terketat; dipilih menurut lebar baris judul
SEC_LEVELS = ((12, 10), (8, 10), (6, 9), (5, 9), (4, 8), (3, 8), (2, 8), (2, 7), (1, 7))
# bagian tab: Daftar Resi, Proses, Daftar Periksa (Tahap 2) dan Uji Akurasi (Tahap 1)
COLS = ("urut", "file", "exp", "bot", "grade", "why", "sec")
COL_KEYS = ("m4_col_no", "m4_col_file", "m4_col_exp", "m4_col_bot", "m4_col_grade", "m4_col_why", "m4_col_sec")
COL_W = (44, 200, 100, 100, 100, 140, 55)
FILTERS = (("m4_f_all", None), ("m4_f_bad", M.SALAH), ("m4_f_chk", M.PERIKSA), ("m4_f_ok", M.BENAR))
SPEEDS = ("m4_w_1", "m4_w_2", "m4_w_3")
PUMP_MS = 150
PUMP_MAX = 60


def _log_error(exc):
    """Catat galat bagian Daftar Resi di error.log (folder data), tanpa kotak pesan."""
    try:
        import traceback
        import core
        with open(os.path.join(core.DATA_DIR, "error.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "Menu 4 Daftar Resi\n" +
                    "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)) + "\n")
    except Exception:
        pass


def dec_text(d):
    return t("m4_v_" + d) if d else ""


def grade_text(g, done):
    return t("m4_g_" + g) if (done and g) else t("m4_g_wait")


def why_text(ev):
    return t("m4_ev_" + ev) if ev else ""


class Menu4Tab:
    def __init__(self, app, page):
        self.app, self.page = app, page
        self.st = app.m4_state
        self.st["gen"] = self.st.get("gen", 0) + 1
        self.gen = self.st["gen"]
        try:
            M.ensure_table(app.db)
        except Exception:
            pass
        self.build_sections()
        self.build()
        self.build_list_section()
        self.build_run_sections()
        self.show_section(self.st.get("sec", "list"), save=False)
        if self.st["folder"] and not self.st["items"]:
            self.load_folder(self.st["folder"], quiet=True)
        self.refresh_all()
        if self.running() or not self.st["q"].empty():
            self.app.after(PUMP_MS, self._pump, self.gen)

    # ---------------------------------------------------------------- bagian tab (Daftar Resi | Uji Akurasi)
    def _banner_row(self):
        """Baris judul halaman (☰, judul, Kartu, Tombol) yang dibuat app.banner() tepat sebelum tab ini."""
        try:
            for w in self.page.winfo_children():
                if isinstance(w, tk.Frame) and any(isinstance(c, tk.Label) for c in w.winfo_children()):
                    return w
        except Exception:
            pass
        return None

    def build_sections(self):
        """Dua bagian dalam satu tab ungu. Panel Uji Akurasi lama dipasang apa adanya di bingkai f_uji.
        Tombol pemilih bagian dipasang di baris judul (hemat tinggi: tabel Uji Akurasi tidak jadi lebih pendek)."""
        pal, fam = self.app.pal(KEY), self.app.font_family
        row = self._banner_row()
        if row is not None:
            host, first_pad, pady = row, (18, 0), 5
        else:   # cadangan: baris sendiri di atas isi tab
            host, first_pad, pady = tk.Frame(self.page, bg=pal["bg"]), (0, 0), 9
            host.pack(fill="x", padx=10, pady=(6, 0))
        self.sec_btns = {}
        for i, (key, tk_) in enumerate(SECTIONS):
            b = TabButton(host, t(tk_), lambda k=key: self.show_section(k), pal, False, font=(fam, 10, "bold"))
            b.configure(padx=12, pady=pady)
            b.pack(side="left", padx=first_pad if i == 0 else (4, 0))
            self.sec_btns[key] = b
        self._sec_host, self._sec_fit_w, self._sec_busy = host, None, False
        host.bind("<Configure>", self._on_sec_host, add="+")
        host.after_idle(self.fit_sections)
        self.f_list = ttk.Frame(self.page)
        self.f_run = ttk.Frame(self.page)
        self.f_check = ttk.Frame(self.page)
        self.f_wa = ttk.Frame(self.page)
        self.f_uji = ttk.Frame(self.page)

    def _on_sec_host(self, e):
        if e.width != self._sec_fit_w:
            self.app.after_idle(self.fit_sections)

    def fit_sections(self):
        """Pilih jarak dan ukuran huruf terlonggar yang membuat semua tombol bagian muat di baris judul. Tanpa ini tombol
        terakhir (Uji Akurasi) terpotong pada jendela sempit (terlihat di tangkapan layar CI Windows)."""
        host, btns = getattr(self, "_sec_host", None), list(getattr(self, "sec_btns", {}).values())
        if host is None or not btns or self._sec_busy:
            return
        self._sec_busy = True
        try:
            fam = self.app.font_family
            for padx, size in SEC_LEVELS:
                for b in btns:
                    b.configure(padx=padx, font=(fam, size, "bold"))
                host.update_idletasks()
                rights = [w.winfo_x() for w in host.winfo_children()
                          if w not in btns and w.winfo_manager() == "pack" and w.pack_info().get("side") == "right"]
                limit = min(rights) if rights else host.winfo_width()
                need = sum(b.winfo_reqwidth() for b in btns) + 4 * (len(btns) - 1)
                if btns[0].winfo_x() + need <= limit - 4:
                    break
            self._sec_fit_w = host.winfo_width()
        except Exception as e:
            _log_error(e)
        finally:
            self._sec_busy = False

    def build_list_section(self):
        """Bagian Daftar Resi. Bila gagal dibangun, hanya bagian ini yang kosong; tab lain dan Uji Akurasi tetap jalan."""
        self.list_sec = None
        try:
            if ui_menu4_list is None:
                raise _LIST_ERR or RuntimeError("ui_menu4_list")
            self.list_sec = ui_menu4_list.ListSection(self.app, self.f_list)
        except Exception as e:
            _log_error(e)
            for w in self.f_list.winfo_children():
                w.destroy()
            ttk.Label(self.f_list, text=t("m4l_error", "%s: %s" % (type(e).__name__, str(e)[:160])),
                      wraplength=700, justify="left", padding=16).pack(fill="x")

    def build_run_sections(self):
        """Bagian Proses dan Daftar Periksa. Masing-masing dijaga: bila gagal dibangun, hanya bagian itu yang kosong."""
        self.run_sec = self.check_sec = None
        for name, frame, cls, key in (("run_sec", self.f_run, "RunSection", "m4r_error"),
                                      ("check_sec", self.f_check, "CheckSection", "m4r_error_ck")):
            try:
                if ui_menu4_run is None:
                    raise _RUN_ERR or RuntimeError("ui_menu4_run")
                setattr(self, name, getattr(ui_menu4_run, cls)(self.app, frame))
            except Exception as e:
                _log_error(e)
                for w in frame.winfo_children():
                    w.destroy()
                ttk.Label(frame, text=t(key, "%s: %s" % (type(e).__name__, str(e)[:160])),
                          wraplength=700, justify="left", padding=16).pack(fill="x")
        self.wa_sec = None
        try:
            if ui_menu4_wa is None:
                raise _WA_ERR or RuntimeError("ui_menu4_wa")
            self.wa_sec = ui_menu4_wa.WaSection(self.app, self.f_wa)
        except Exception as e:
            _log_error(e)
            for w in self.f_wa.winfo_children():
                w.destroy()
            ttk.Label(self.f_wa, text=t("m4w_error", "%s: %s" % (type(e).__name__, str(e)[:160])),
                      wraplength=700, justify="left", padding=16).pack(fill="x")

    def show_section(self, sec, save=True):
        if sec not in dict(SECTIONS):
            sec = "list"
        self.st["sec"] = sec
        widgets_b.ComboB.close_all()              # dropdown terbuka ikut tertutup saat pindah bagian
        for k, b in self.sec_btns.items():
            b.active = (k == sec)
            b.configure(bg=b._bg(False), fg=b._fg())
        frames = {"list": self.f_list, "run": self.f_run, "check": self.f_check, "wa": self.f_wa, "uji": self.f_uji}
        for f in frames.values():
            f.pack_forget()
        frames[sec].pack(fill="both", expand=True)
        if sec == "list" and getattr(self, "list_sec", None) is not None:
            try:
                self.list_sec.refresh_all()        # resi baru dari bagian WhatsApp / Standby
            except Exception as e:
                _log_error(e)
        sub = {"run": self.run_sec, "check": self.check_sec, "wa": self.wa_sec}.get(sec)
        if sub is not None:
            try:
                sub.on_show()
            except Exception as e:
                _log_error(e)
        if save:
            self.app.save_cfg()

    # ---------------------------------------------------------------- tampilan
    def btn(self, parent, text, cmd, kind="normal"):
        b = AnimButton(parent, text, cmd, self.app.pal(KEY), kind, font=(self.app.font_family, 10))
        if hasattr(parent, "add"):
            parent.add(b)
        else:
            b.pack(side="left", padx=(0, 6), pady=2)
        return b

    def build(self):
        pg, pal, fam = self.f_uji, self.app.pal(KEY), self.app.font_family
        self.cards = ui_b.StatCards(pg, pal, (t("m4_c_total"), t("m4_c_ok"), t("m4_c_bad"), t("m4_c_chk")), fam)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        hint = ttk.Label(pg, text=t("m4_hint"), style="Hint.TLabel", wraplength=700, justify="left",
                         padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        self._hint = hint
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        r1 = ui_b.Flow(pg, pal)
        r1.pack(fill="x", padx=10, pady=(4, 2))
        self._r1 = r1
        self.btn(r1, t("m4_pick"), self.pick_folder)
        self.btn(r1, t("m4_start"), self.start, "accent")
        self.btn(r1, t("m4_stop"), self.stop, "gray")
        self.btn(r1, t("kill_bot"), self.app.kill_bots, "gray")
        self.btn(r1, t("m4_clear"), self.clear)
        self.btn(r1, t("m4_export"), self.export)
        self.btn(r1, t("copy_all_btn"), lambda: retry_ui.copy_table(self.app, self.tv, False, self.log))
        self.btn(r1, t("m4_check"), self.check_components)
        self.btn(r1, t("open_data"), self.app.open_data)
        info = ttk.Frame(pg, padding=(10, 4, 10, 0))
        info.pack(fill="x")
        self.app.reg_hide(KEY, [self.cards], [self._hint, self._r1], info)
        self.cbw = widgets_b.ComboB(info, pal, (fam, 10), [t(k) for k in SPEEDS], width=22, bg=pal["bg"])
        self.cbw.current(min(max(int(self.st["workers"]) - 1, 0), len(SPEEDS) - 1))
        self.cbw.bind("<<ComboboxSelected>>", self.on_workers)
        self.cbw.pack(side="right")
        ttk.Label(info, text=t("m4_w_label")).pack(side="right", padx=(10, 6))
        self.cbf = widgets_b.ComboB(info, pal, (fam, 10), [t(k) for k, _ in FILTERS], width=16, bg=pal["bg"])
        self.cbf.current(min(max(int(self.st.get("filter", 0)), 0), len(FILTERS) - 1))
        self.cbf.bind("<<ComboboxSelected>>", self.on_filter)
        self.cbf.pack(side="right")
        ttk.Label(info, text=t("m4_flt")).pack(side="right", padx=(10, 6))
        pbox, self.lbl_path = ui_b.path_box(info, pal, fam)
        pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.prog = ui_b.ProgressCard(pg, pal, fam)
        self.prog.pack(fill="x", padx=10, pady=(4, 2))
        self.prog.watch(self.running)
        self.prog.set_text(self.st.get("last", ""))
        self.sum = ttk.Label(pg, text="", justify="left", wraplength=700, padding=(12, 2, 12, 4))
        self.sum.pack(fill="x")
        self.sum.bind("<Configure>", lambda e, w=self.sum: w.configure(wraplength=max(300, e.width - 28)))
        self.status = ttk.Label(pg, text=self.st.get("last", ""), anchor="w", padding=(6, 2), style="Hint.TLabel")
        ui_b.wrap_status(self.status)
        self.status.pack(side="bottom", fill="x")
        card = ui_b.RoundBox(pg, pal["field"], pal["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=COLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, pal["field"])
        self.tv.configure(yscrollcommand=sb.set)
        for c, k, w in zip(COLS, COL_KEYS, COL_W):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, anchor="w")
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cell = retry_ui.attach_copy(self.app, self.tv, self.log)
        self.chips = ui_b.ChipLayer(self.tv, 4, fam, self.cell.on_press)

    # ------------------------------------------------------------------- data
    def running(self):
        th = self.st.get("thread")
        return bool(th and th.is_alive())

    def log(self, msg):
        self.st["last"] = msg

        def _set():
            try:
                self.prog.set_text(msg)
                self.status.config(text=msg)
            except Exception:
                pass
        self.app.after(0, _set)

    def row(self, it):
        done = bool(it["decision"])
        return (it["n"], it["name"], dec_text(it["label"]), dec_text(it["decision"]),
                grade_text(it["grade"], done), why_text(it["evidence"]), ("%.1f" % it["secs"]) if done else "")

    def refresh_all(self):
        self.lbl_path.config(text=t("m4_path", self.st["folder"] or "-"))
        self.refresh_table()

    def refresh_table(self):
        flt = FILTERS[min(max(int(self.st.get("filter", 0)), 0), len(FILTERS) - 1)][1]
        self.tv.delete(*self.tv.get_children())
        for it in self.st["items"]:
            if flt and (not it["decision"] or it["grade"] != flt):
                continue
            self.tv.insert("", "end", iid="m%d" % it["n"], values=self.row(it))
        self.refresh_summary()

    def refresh_summary(self):
        S = M.summarize(self.st["items"])
        self.cards.set(S["total"], S["ok"], S["bad"], S["chk"])
        self.prog.config(maximum=max(S["total"], 1), value=S["done"])
        if not S["done"]:
            self.sum.config(text=t("m4_sum_none"))
            return
        use_comma = i18n.LANG == "id"
        lines = [t("m4_sum_head", S["done"], S["total"], ("%.1f" % S["avg"]).replace(".", ",") if use_comma
                   else "%.1f" % S["avg"])]
        for lab in (M.TOLAK, M.TIDAK):
            c = S["cls"][lab]
            if c["done"]:
                lines.append(t("m4_sum_cls", dec_text(lab), c["done"], c["ok"], c["bad"], c["chk"],
                               M.pct(c["ub"], use_comma) if c["ub"] is not None else "-"))
        lines.append(t("m4_sum_need", M.NEED_FOR_1PCT))
        self.sum.config(text="\n".join(lines))

    def update_item(self, it):
        try:
            iid = "m%d" % it["n"]
            if self.tv.exists(iid):
                self.tv.item(iid, values=self.row(it))
                self.tv.see(iid)
        except Exception:
            pass

    # ------------------------------------------------------------------ aksi
    def title(self):
        return t("tab_podretur")

    def on_workers(self, _e=None):
        i = self.cbw.current()
        if 0 <= i < len(SPEEDS):
            self.st["workers"] = i + 1
            self.app.save_cfg()

    def on_filter(self, _e=None):
        i = self.cbf.current()
        if 0 <= i < len(FILTERS):
            self.st["filter"] = i
            self.refresh_table()

    def pick_folder(self):
        if self.running():
            messagebox.showinfo(self.title(), t("m4_running"))
            return
        f = filedialog.askdirectory()
        if f:
            self.st["folder"] = f
            self.app.save_cfg()
            self.load_folder(f)

    def load_folder(self, folder, quiet=False):
        """Baca isi folder uji dan isi hasil lama dari database (tanpa menganalisis ulang)."""
        if self.running():
            return
        try:
            items, info = M.scan(folder)
            for n, it in enumerate(items, 1):
                it["n"] = n
            cached = M.load_cached(self.app.db, items) if items else 0
        except Exception as e:
            self.app.on_error(self.title(), e)
            return
        self.st["items"], self.st["info"] = items, info
        self.refresh_all()
        if quiet:
            return
        if not items:
            messagebox.showinfo(self.title(), t("m4_scan_none"))
        else:
            self.log(t("m4_scan_ok", info["counts"][M.TOLAK], info["counts"][M.TIDAK], cached))

    def start(self):
        if self.running():
            messagebox.showinfo(self.title(), t("m4_running"))
            return
        if not self.st["folder"]:
            messagebox.showinfo(self.title(), t("m4_need_folder"))
            return
        self.load_folder(self.st["folder"], quiet=True)     # foto baru di folder ikut terbaca; hasil lama dipertahankan
        if not self.st["items"]:
            messagebox.showinfo(self.title(), t("m4_scan_none"))
            return
        todo = [it for it in self.st["items"] if not it["decision"]]
        if not todo:
            messagebox.showinfo(self.title(), t("m4_nothing"))
            return
        uitools.front(self.app)
        if not messagebox.askyesno(self.title(), t("m4_confirm", len(todo)), parent=self.app):
            return
        stop = self.st["stop"]
        stop.clear()
        q = queue.Queue()
        self.st["q"] = q
        workers = M.worker_count(self.st["workers"])
        th = threading.Thread(target=M.run_batch, args=(self.st["items"], self.app.db, workers, stop, q), daemon=True)
        self.st["thread"] = th
        self.st["t0"] = time.time()
        th.start()
        self.log(t("m4_progress", 0, len(todo), ""))
        self.app.after(PUMP_MS, self._pump, self.gen)

    def stop(self):
        self.st["stop"].set()

    def _pump(self, gen):
        """Dipanggil berkala di utas utama selama uji berjalan; menyerap hasil dari antrean."""
        if gen != self.st.get("gen"):
            return                       # tampilan sudah dibangun ulang; pompa milik tampilan baru yang melanjutkan
        q, end, n = self.st["q"], None, 0
        try:
            while n < PUMP_MAX:
                kind, val = q.get_nowait()
                if kind == "item":
                    self.update_item(val)
                    n += 1
                    done = sum(1 for x in self.st["items"] if x["decision"])
                    self.log(t("m4_progress", done, len(self.st["items"]), val["name"]))
                else:
                    end = (kind, val)
                    break
        except queue.Empty:
            pass
        if n:
            self.refresh_summary()
        if end:
            self.finish(*end)
        elif self.running() or not q.empty():
            self.app.after(PUMP_MS, self._pump, gen)
        else:
            self.finish("end", None)      # utas selesai tanpa pesan akhir (tidak seharusnya terjadi)

    def finish(self, kind, msg):
        done = sum(1 for x in self.st["items"] if x["decision"])
        total = len(self.st["items"])
        self.refresh_table()
        if kind == "fatal":
            self.log(t("m4_fatal", msg))
            messagebox.showerror(self.title(), t("m4_fatal", msg)[:600])
        elif self.st["stop"].is_set():
            self.log(t("m4_stopped", done, total))
        else:
            self.log(t("m4_done", done))

    def clear(self):
        if self.running():
            messagebox.showinfo(self.title(), t("m4_running"))
            return
        if not self.st["items"]:
            return
        if not messagebox.askyesno(self.title(), t("m4_clear_ask"), parent=self.app):
            return
        try:
            M.cache_clear(self.app.db, [it["path"] for it in self.st["items"]])
        except Exception as e:
            self.app.on_error(self.title(), e)
            return
        self.load_folder(self.st["folder"], quiet=True)
        self.log("")

    def export(self):
        if not any(it["decision"] for it in self.st["items"]):
            messagebox.showinfo(t("report_title"), t("m4_export_none"))
            return
        out = filedialog.askdirectory(title=t("export_title"))
        if not out:
            return
        try:
            p = M.export_xlsx(self.st["items"], M.summarize(self.st["items"]), out, self.st["folder"])
        except Exception as e:
            self.app.on_error(t("report_title"), e)
            return
        messagebox.showinfo(t("report_title"), t("m4_export_ok", p))

    def check_components(self):
        self.log(t("m4_comp_run"))
        rq = queue.Queue()

        def work():
            try:
                ok, rep = pv.selftest()
            except Exception as e:
                ok, rep = False, ["%s: %s" % (type(e).__name__, e)]
            rq.put((ok, "\n".join(rep)))

        def poll():
            try:
                ok, txt = rq.get_nowait()
            except queue.Empty:
                self.app.after(200, poll)
                return
            (messagebox.showinfo if ok else messagebox.showerror)(t("m4_comp_title"), txt)
        threading.Thread(target=work, daemon=True).start()
        self.app.after(200, poll)
