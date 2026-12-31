"""Tab 4 POD → Retur (ungu), Tahap 2: bagian "Proses" (dari folder foto) dan "Daftar Periksa".

Isi proses: bot membaca foto POD di folder (nama foto = nomor resi), menentukan alasan retur, lalu mendaftarkannya lewat bot
Registrasi Retur yang sudah ada. Foto yang tidak bisa diputuskan sendiri masuk Daftar Periksa dan admin memilih alasannya.
Semua logika ada di m4_run.py (aturan) dan m4_ctl.py (pengendali, hidup di app.m4_state["rctl"]); berkas ini hanya tampilan.
"""
import os
from tkinter import ttk, filedialog

import m4_ctl as CTL
import m4_run as RUN
import reasons
import retry_ui
import ui_b
import uitools
import widgets_b
from anim import AnimButton
from dlg_b import messagebox
from i18n import t

try:                      # Pusat Belajar POD: tampilan opsional; bila gagal dimuat, Daftar Periksa tetap bekerja seperti biasa
    import ui_pod_learn as UPL
except Exception:         # noqa: BLE001
    UPL = None

KEY = "podretur"
SPEEDS = ("m4_w_1", "m4_w_2", "m4_w_3")

RCOLS = ("n", "resi", "dec", "reason", "state", "note")
RCOL_KEYS = ("m4r_col_no", "m4r_col_resi", "m4r_col_dec", "m4r_col_reason", "m4r_col_state", "m4r_col_note")
RCOL_W = (40, 112, 112, 200, 136, 150)          # lebar dasar; dec/reason/state dilebarkan sesuai teks (fit_cols)
RSTRETCH = {"reason": 120, "note": 100}          # kolom yang ikut melebar/menyempit mengikuti jendela (nilai = lebar minimum)
CCOLS = ("n", "resi", "dec", "sug", "pick", "why")
CCOL_KEYS = ("m4r_col_no", "m4r_col_resi", "m4r_col_dec", "m4r_ck_col_sug", "m4r_ck_col_pick", "m4r_ck_col_why")
CCOL_W = (40, 112, 112, 200, 170, 200)
CSTRETCH = {"pick": 140, "why": 130}
RFILTERS = (("m4r_f_all", None),
            ("m4r_f_todo", (RUN.BARU, RUN.SIAP, RUN.PERIKSA, RUN.ALASAN, RUN.MENUNGGU)),
            ("m4r_f_wait", (RUN.PERIKSA, RUN.ALASAN)),
            ("m4r_f_fail", (RUN.FOTO_HILANG, RUN.TIDAK_BISA, RUN.CEK_JMS)),
            ("m4r_f_ok", (RUN.BERHASIL,)))
CFILTERS = (("m4r_ck_f_all", None), ("m4r_ck_f_wait", (RUN.PERIKSA,)), ("m4r_ck_f_picked", (RUN.ALASAN,)))


def text_width(label, text):
    """Lebar teks (piksel) pada huruf label. Memakai perintah Tk "font measure" langsung, TANPA membuat objek Font:
    objek Font yang menjadi sampah bisa dibersihkan oleh penghitung sampah Python di utas lain (misalnya utas analisis
    foto), dan pembersihan itu memanggil Tcl dari utas bukan-utama sehingga utas analisis ikut menunggu."""
    return int(label.tk.call("font", "measure", label.cget("font"), text))


def fit_left(label, prefix, value):
    """Teks "prefix + value" yang muat di lebar label. Bila kepanjangan, bagian KIRI alamat dipotong ("…") supaya nama
    folder terakhir tetap terlihat (sebelumnya ujung alamat terpotong, misalnya "C:\\Users\\RU")."""
    full = prefix + value
    try:
        width = label.winfo_width() - 10
        if width < 60:
            return full
        if text_width(label, full) <= width:
            return full
        keep = value
        while keep and text_width(label, prefix + "\u2026" + keep) > width:
            keep = keep[1:]
        return prefix + "\u2026" + keep
    except Exception:
        return full


def need_width(widget, texts, pad=24):
    """Lebar kolom (piksel) yang cukup untuk teks terpanjang di `texts` pada huruf isi tabel (huruf bawaan Tk), memakai
    perintah "font measure" langsung (tanpa objek Font, lihat text_width). 0 bila tidak bisa diukur."""
    best = 0
    try:
        for x in texts:
            if x:
                best = max(best, int(widget.tk.call("font", "measure", "TkDefaultFont", x)))
    except Exception:
        return 0
    return best + pad if best else 0


def fit_cols(tv, cols, base, need, caps=None):
    """Lebar awal tiap kolom: sebesar `base`, dilebarkan sampai teks terpanjang di `need[kolom]` muat (paling lebar
    `caps[kolom]`). Dulu lebar tetap sehingga "Tidak dapat registrasi retur" dan "Menunggu folder foto" terpotong."""
    caps = caps or {}
    out = []
    for c, w in zip(cols, base):
        n = need_width(tv, need.get(c, ()))
        if c in caps:
            n = min(n, caps[c])
        out.append(max(w, n))
    return out


def _cur(cb):
    """Indeks pilihan ComboB (-1 bila belum ada)."""
    v = cb.current()
    return -1 if v is None else int(v)


def state_text(st):
    return t("m4r_s_" + st)


def dec_text(d):
    return t("m4_v_" + d) if d else ""


def why_text(ev):
    if not ev:
        return ""
    s = t("m4_ev_" + ev)
    return ev if s == "m4_ev_" + ev else s


def note_text(it):
    """Keterangan tabel: catatan proses bila ada, kalau tidak bukti dari bot."""
    return it["note"] or why_text(it["evidence"])


def tag_colors(pal):
    light = ui_b.is_light(pal["field"])
    c = lambda a, b: a if light else b      # noqa: E731
    return {"st_" + RUN.BERHASIL: c("#16a34a", "#4ade80"),
            "st_" + RUN.PERIKSA: c("#b45309", "#fbbf24"),
            "st_" + RUN.ALASAN: c("#2563eb", "#7db4ff"),
            "st_" + RUN.CEK_JMS: c("#c2410c", "#fb923c"),
            "st_" + RUN.TIDAK_BISA: c("#dc2626", "#ff7b7b"),
            "st_" + RUN.FOTO_HILANG: c("#dc2626", "#ff7b7b"),
            "st_" + RUN.SUDAH_JMS: c("#0f766e", "#5eead4"),
            "st_" + RUN.MENUNGGU: c("#a16207", "#facc15"),
            "st_" + RUN.BARU: pal["sub"]}


def open_file(path):
    """Buka foto dengan aplikasi bawaan Windows (dipisah supaya mudah diganti saat uji)."""
    os.startfile(path)


# ---------------------------------------------------------------- langkah bersama (dipakai dua bagian)
def check_ready(app, ctl, say, need_worker=True):
    """Syarat sebelum Analisis atau Mulai: tidak ada bot lain, daftar resi dan folder foto ada. True bila boleh lanjut."""
    title = t("tab_podretur")

    def bad(msg):
        say(msg)
        messagebox.showinfo(title, msg, parent=app)
        return False

    if ctl.busy() or ctl.other_busy():
        return bad(t("m4r_busy"))
    if need_worker and not app.need_worker():
        return False
    if ctl.active().id is None:
        return bad(t("m4r_need_list"))
    if not ctl.resis():
        return bad(t("m4r_need_valid"))
    folder = app.m4_state.get("pod_folder", "")
    if not folder:
        return bad(t("m4r_need_folder"))
    if not ctl.folder_ok():
        return bad(t("m4r_folder_missing", folder))
    return True


def prepared_text(ctl):
    S = ctl.summary()
    found = sum(1 for it in ctl.items if it["photo"] and it["state"] != RUN.FOTO_HILANG)
    return t("m4r_prepared", S["total"], found, S[RUN.FOTO_HILANG], S[RUN.BERHASIL])


def begin_register(app, ctl, say):
    """Daftarkan semua yang siap (otomatis TOLAK dan pilihan admin) ke JMS, tanpa menganalisis foto baru."""
    if not check_ready(app, ctl, say, True):
        return
    S = ctl.prepare(touch=True)
    if not S["to_run"]:
        say(t("m4r_nothing_reg"))
        messagebox.showinfo(t("tab_podretur"), t("m4r_nothing_reg"), parent=app)
        return
    uitools.front(app)
    limit = None
    n = min(S["to_run"], limit or S["to_run"])
    if not messagebox.askyesno(t("tab_podretur"), t("m4r_confirm_reg", n), parent=app):
        return
    ctl.start(register=True, analyse=False, limit=limit)


# ====================================================================================================
class RunSection:
    """Bagian "Proses": pilih folder foto, analisis, daftarkan ke JMS, pantau hasil per resi."""

    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.st = app.m4_state
        self.ctl = CTL.get(app)
        self.build()
        self.ctl.attach("run", self)
        self.refresh_all()

    def title(self):
        return t("tab_podretur")

    # ------------------------------------------------------------------ tampilan
    def btn(self, text, cmd, kind="normal"):
        b = AnimButton(self._r1, text, cmd, self.app.pal(KEY), kind, font=(self.app.font_family, 10))
        self._r1.add(b)
        return b

    def build(self):
        pg, pal, fam = self.parent, self.app.pal(KEY), self.app.font_family
        self.cards = ui_b.StatCards(pg, pal, (t("m4r_c_total"), t("m4r_c_ok"), t("m4r_c_bad"), t("m4r_c_todo")), fam)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        hint = ttk.Label(pg, text=t("m4r_hint"), style="Hint.TLabel", wraplength=700, justify="left",
                         padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        self._hint = hint
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        r1 = ui_b.Flow(pg, pal)
        r1.pack(fill="x", padx=10, pady=(4, 2))
        self._r1 = r1
        self.btn(t("m4r_pick"), self.pick_folder)
        self.btn(t("m4r_analyse"), self.start_analysis)
        self.btn(t("m4r_start"), self.start_all, "accent")
        self.btn(t("m4r_pause"), self.pause)
        self.btn(t("m4r_resume"), self.resume)
        self.btn(t("m4r_stop"), self.stop, "gray")
        self.btn(t("kill_bot"), self.app.kill_bots, "gray")
        self.btn(t("m4r_retry"), self.retry_failed)
        self.btn(t("open_site"), self.app.open_site, "red")
        self.btn(t("m4r_export"), self.export)
        self.btn(t("copy_all_btn"), lambda: retry_ui.copy_table(self.app, self.tv, False, self.say))
        self.btn(t("open_data"), self.app.open_data)
        info = ttk.Frame(pg, padding=(10, 4, 10, 0))
        info.pack(fill="x")
        self.app.reg_hide(KEY + "_run", [self.cards], [self._hint, self._r1], info)
        self.rf = ttk.Frame(info)                       # kotak pilihan (Tampilkan, Kecepatan analisis)
        self.cbw = widgets_b.ComboB(self.rf, pal, (fam, 10), [t(k) for k in SPEEDS], width=22, bg=pal["bg"])
        self.cbw.current(min(max(int(self.st.get("workers", 2)) - 1, 0), len(SPEEDS) - 1))
        self.cbw.bind("<<ComboboxSelected>>", self.on_workers)
        self.cbw.pack(side="right")
        ttk.Label(self.rf, text=t("m4_w_label")).pack(side="right", padx=(10, 6))
        self.cbf = widgets_b.ComboB(self.rf, pal, (fam, 10), [t(k) for k, _ in RFILTERS], width=18, bg=pal["bg"])
        self.cbf.current(min(max(int(self.st.get("run_filter", 0)), 0), len(RFILTERS) - 1))
        self.cbf.bind("<<ComboboxSelected>>", self.on_filter)
        self.cbf.pack(side="right")
        ttk.Label(self.rf, text=t("m4_flt")).pack(side="right", padx=(10, 6))
        self.pbox, self.lbl_path = ui_b.path_box(info, pal, fam)
        self.info, self.info_mode = info, None
        info.bind("<Configure>", lambda e: self.layout_info())
        self.layout_info()
        self.lbl_path.bind("<Configure>", lambda e: self.show_path())
        self.prog = ui_b.ProgressCard(pg, pal, fam)
        self.prog.pack(fill="x", padx=10, pady=(4, 2))
        self.prog.watch(self.ctl.busy)
        self.prog.set_text(self.ctl.last)
        self.prog.config(maximum=max(self.ctl.prog[1], 1), value=self.ctl.prog[0])
        self.sum = ttk.Label(pg, text="", justify="left", wraplength=700, padding=(12, 2, 12, 4))
        self.sum.pack(fill="x")
        self.sum.bind("<Configure>", lambda e, w=self.sum: w.configure(wraplength=max(300, e.width - 28)))
        self.status = ttk.Label(pg, text=self.ctl.last, anchor="w", padding=(6, 2), style="Hint.TLabel")
        ui_b.wrap_status(self.status)
        self.status.pack(side="bottom", fill="x")
        card = ui_b.RoundBox(pg, pal["field"], pal["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=RCOLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, pal["field"])
        self.tv.configure(yscrollcommand=sb.set)
        sb.watch(self.tv)
        self.sb = sb
        need = {"dec": [dec_text(d) for d in ("TOLAK", "TIDAK", "PERIKSA")] + [t("m4r_col_dec")],
                "reason": [RUN.DD_TOLAK, RUN.DD_TIDAK, t("m4r_col_reason")],
                "state": [state_text(x) for x in RUN.STATES] + [t("m4r_s_nofolder"), t("m4r_col_state")]}
        for c, k, w in zip(RCOLS, RCOL_KEYS, fit_cols(self.tv, RCOLS, RCOL_W, need, {"dec": 190, "reason": 280, "state": 240})):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, minwidth=RSTRETCH.get(c, 40), anchor="w", stretch=(c in RSTRETCH))
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for tag, col in tag_colors(pal).items():
            self.tv.tag_configure(tag, foreground=col)
        self.cc = retry_ui.attach_copy(self.app, self.tv, self.say, sync_rows=True)

    # ------------------------------------------------------------------ data
    def say(self, msg):
        self.ctl.last = msg
        try:
            self.status.config(text=msg)
            self.prog.set_text(msg)
        except Exception:
            pass

    def on_ctl(self, kind, *a):
        """Kabar dari pengendali (selalu di utas utama)."""
        if kind == "say":
            self.status.config(text=a[0])
            self.prog.set_text(a[0])
        elif kind == "prog":
            self.prog.config(maximum=max(a[1], 1), value=a[0])
        elif kind == "item":
            self.update_row(a[0])
            self.refresh_summary()
        elif kind == "refresh":
            self.refresh_all()
        elif kind == "alert":
            uitools.front(self.app)
            messagebox.showwarning(self.title(), a[0], parent=self.app)

    def nofolder(self, it):
        """Folder foto belum dipilih (atau sudah tidak ada): "foto tidak ditemukan" belum berarti apa-apa, jadi layar awal
        tidak ditampilkan merah semua. Hanya tampilan; keadaan di pengendali dan database tidak diubah."""
        return it["state"] == RUN.FOTO_HILANG and not self.ctl.folder_ok()

    def shown(self, it):
        return RUN.BARU if self.nofolder(it) else it["state"]

    def row(self, it):
        if self.nofolder(it):
            return (it["urut"], it["awb"], dec_text(it["decision"]), it["reason"], t("m4r_s_nofolder"), t("m4r_need_folder"))
        return (it["urut"], it["awb"], dec_text(it["decision"]), it["reason"], state_text(it["state"]), note_text(it))

    def flt(self):
        i = _cur(self.cbf)
        return RFILTERS[i][1] if 0 <= i < len(RFILTERS) else None

    def on_filter(self, _e=None):
        i = _cur(self.cbf)
        if 0 <= i < len(RFILTERS):
            self.st["run_filter"] = i
            self.refresh_table()

    def on_workers(self, _e=None):
        i = _cur(self.cbw)
        if 0 <= i < len(SPEEDS):
            self.st["workers"] = i + 1
            self.app.save_cfg()

    def layout_info(self):
        """Jendela lebar: alamat folder dan kotak pilihan dalam SATU baris. Jendela sempit: alamat di baris sendiri (penuh)
        dan kotak pilihan di bawahnya, supaya alamat tidak menyusut sampai tinggal beberapa huruf (terlihat di CI Windows)."""
        try:
            self.info.update_idletasks()
            mode = "narrow" if self.info.winfo_width() < self.rf.winfo_reqwidth() + 340 else "wide"
            if mode == self.info_mode:
                return
            self.info_mode = mode
            self.pbox.pack_forget()
            self.rf.pack_forget()
            if mode == "narrow":
                self.pbox.pack(side="top", fill="x")
                self.rf.pack(side="top", anchor="e", pady=(6, 0))
            else:
                self.rf.pack(side="right")
                self.pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))
        except Exception as e:
            CTL.log_error(e, "Menu 4 Proses (tata letak)")

    def show_path(self):
        txt = fit_left(self.lbl_path, t("m4r_path", ""), self.st.get("pod_folder") or "-")
        if str(self.lbl_path.cget("text")) != txt:
            self.lbl_path.config(text=txt)

    def refresh_all(self):
        self.show_path()
        self.refresh_table()

    def refresh_table(self):
        flt = self.flt()
        _top = self.tv.yview()[0]
        self.tv.delete(*self.tv.get_children())
        for it in self.ctl.items:
            if flt and self.shown(it) not in flt:
                continue
            self.tv.insert("", "end", iid=it["awb"], values=self.row(it), tags=("st_" + self.shown(it),))
        self.tv.update_idletasks()
        self.tv.yview_moveto(_top)
        self.refresh_summary()

    def update_row(self, it):
        try:
            if self.tv.exists(it["awb"]):
                self.tv.item(it["awb"], values=self.row(it), tags=("st_" + self.shown(it),))
                if not self.sb.recent():           # pengguna sedang menggeser sendiri: jangan ditarik kembali
                    self.tv.see(it["awb"])
        except Exception:
            pass

    def refresh_summary(self):
        S = RUN.summary([dict(it, state=self.shown(it)) for it in self.ctl.items])
        bad = S[RUN.TIDAK_BISA] + S[RUN.CEK_JMS] + S[RUN.FOTO_HILANG]
        todo = S[RUN.BARU] + S[RUN.SIAP] + S[RUN.PERIKSA] + S[RUN.ALASAN]
        self.cards.set(S["total"], S[RUN.BERHASIL], bad, todo)
        skipped = self.ctl.skipped()
        note = ("  ·  " + t("m4r_skipped", skipped)) if skipped else ""
        if not S["total"]:
            self.sum.config(text=t("m4r_none") + note)
            return
        self.sum.config(text=t("m4r_sum", S["total"], S[RUN.BERHASIL], S["to_run"], S[RUN.PERIKSA], S[RUN.BARU],
                               S[RUN.TIDAK_BISA] + S[RUN.CEK_JMS], S[RUN.FOTO_HILANG]) + note)

    def on_show(self):
        """Bagian ini ditampilkan: muat ulang rencana bila daftar atau folder berubah (tabel pusat tidak ditulis)."""
        if not self.ctl.busy() and (self.ctl.stale() or not self.ctl.items):
            try:
                self.ctl.prepare(touch=False)
            except Exception as e:
                CTL.log_error(e)
        self.refresh_all()

    # ------------------------------------------------------------------ aksi
    def pick_folder(self):
        if self.ctl.busy():
            messagebox.showinfo(self.title(), t("m4r_busy"), parent=self.app)
            return
        f = filedialog.askdirectory()
        if not f:
            return
        self.st["pod_folder"] = f
        self.app.save_cfg()
        try:
            self.ctl.prepare(touch=False)
        except Exception as e:
            CTL.log_error(e)
            self.app.on_error(self.title(), e)
            return
        self.refresh_all()
        self.say(prepared_text(self.ctl))

    def _prepare_for_start(self, need_worker):
        if not check_ready(self.app, self.ctl, self.say, need_worker):
            return None
        try:
            S = self.ctl.prepare(touch=True)
        except Exception as e:
            CTL.log_error(e)
            self.app.on_error(self.title(), e)
            return None
        self.refresh_all()
        return S

    def start_analysis(self):
        """Hanya menganalisis foto (belum menyentuh JMS). Hasilnya bisa dilihat dan diputuskan di Daftar Periksa."""
        S = self._prepare_for_start(False)
        if S is None:
            return
        if not S["to_analyse"]:
            self.say(t("m4r_nothing_an"))
            messagebox.showinfo(self.title(), t("m4r_nothing_an"), parent=self.app)
            return
        uitools.front(self.app)
        if not messagebox.askyesno(self.title(), t("m4r_confirm_an", S["to_analyse"]), parent=self.app):
            return
        self.ctl.start(register=False, analyse=True)

    def start_all(self):
        """Mulai Proses: (bila diminta) cek JMS + unduh foto dari WhatsApp untuk resi tanpa foto, analisis foto, lalu daftarkan
        yang siap ke JMS."""
        S = self._prepare_for_start(True)
        if S is None:
            return
        n_miss = S[RUN.FOTO_HILANG] if self.ctl.folder_ok() else 0
        fetch = False
        if n_miss:
            uitools.front(self.app)
            fetch = messagebox.askyesno(self.title(), t("m4w_ask_fetch", n_miss), parent=self.app)
        if not fetch and not S["to_analyse"] and not S["to_run"]:
            self.say(t("m4r_nothing"))
            messagebox.showinfo(self.title(), t("m4r_nothing"), parent=self.app)
            return
        uitools.front(self.app)
        limit = None
        if fetch:
            ok = messagebox.askyesno(self.title(), t("m4w_chk_start", min(n_miss, limit or n_miss)) + "\n\n" + t("m4r_confirm_start", S["to_analyse"] + min(n_miss, limit or n_miss)), parent=self.app)
        elif S["to_analyse"]:
            ok = messagebox.askyesno(self.title(), t("m4r_confirm_start", S["to_analyse"]), parent=self.app)
        else:
            ok = messagebox.askyesno(self.title(), t("m4r_confirm_reg", min(S["to_run"], limit or S["to_run"])), parent=self.app)
        if not ok:
            return
        self.ctl.start(register=True, analyse=True, limit=limit, fetch=fetch, check=True)

    def pause(self):
        self.ctl.pause()
        self.say(t("m4r_paused"))

    def resume(self):
        self.ctl.resume()
        self.say(t("m4r_resumed"))

    def stop(self):
        self.ctl.stop()
        self.say(t("m4r_stop_req"))

    def retry_failed(self):
        if self.ctl.busy() or self.ctl.other_busy():
            messagebox.showinfo(self.title(), t("m4r_busy"), parent=self.app)
            return
        failed = self.ctl.failed()
        if not failed:
            self.say(t("m4r_retry_none"))
            messagebox.showinfo(t("retry_title"), t("m4r_retry_none"), parent=self.app)
            return
        if any(it["state"] == RUN.CEK_JMS for it in failed):
            uitools.front(self.app)
            if not messagebox.askyesno(t("retry_title"), t("retry_periksa_warn"), parent=self.app):
                return
        n = self.ctl.reset_failed()
        self.say(t("m4r_retry_ok", n))
        begin_register(self.app, self.ctl, self.say)

    def export(self):
        if not self.ctl.items:
            messagebox.showinfo(t("report_title"), t("m4r_export_none"), parent=self.app)
            return
        out = filedialog.askdirectory(title=t("export_title"))
        if not out:
            return
        try:
            p = RUN.export_xlsx(self.ctl.items, self.app.db, out, self.ctl.active().name)
        except Exception as e:
            self.app.on_error(t("report_title"), e)
            return
        messagebox.showinfo(t("report_title"), t("m4_export_ok", p), parent=self.app)


# ====================================================================================================
class CheckSection:
    """Bagian "Daftar Periksa": foto yang tidak bisa diputuskan sendiri oleh bot; admin memilih alasan seperti di JMS."""

    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.st = app.m4_state
        self.ctl = CTL.get(app)
        self.build()
        self.ctl.attach("check", self)
        self.refresh_all()

    def title(self):
        return t("tab_podretur")

    def btn(self, text, cmd, kind="normal"):
        b = AnimButton(self._r1, text, cmd, self.app.pal(KEY), kind, font=(self.app.font_family, 10))
        self._r1.add(b)
        return b

    def build(self):
        pg, pal, fam = self.parent, self.app.pal(KEY), self.app.font_family
        self.cards = ui_b.StatCards(pg, pal, (t("m4r_ck_c_wait"), t("m4r_ck_c_picked"), t("m4r_ck_c_bad"),
                                              t("m4r_ck_c_ok")), fam)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        hint = ttk.Label(pg, text=t("m4r_ck_hint"), style="Hint.TLabel", wraplength=700, justify="left",
                         padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        self._hint = hint
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        r1 = ui_b.Flow(pg, pal)
        r1.pack(fill="x", padx=10, pady=(4, 2))
        self._r1 = r1
        self.btn(t("m4r_ck_apply"), self.apply_reason, "accent")
        self.btn(t("m4r_ck_accept"), self.accept)
        self.btn(t("m4r_ck_undo"), self.undo)
        self.btn(t("m4r_ck_open"), self.open_selected)
        self.btn(t("m4r_ck_register"), self.register, "accent")
        self.btn(t("copy_all_btn"), lambda: retry_ui.copy_table(self.app, self.tv, False, self.say))
        info = ttk.Frame(pg, padding=(10, 4, 10, 0))
        info.pack(fill="x")
        self.app.reg_hide(KEY + "_check", [self.cards], [self._hint, self._r1], info)
        self.cbf = widgets_b.ComboB(info, pal, (fam, 10), [t(k) for k, _ in CFILTERS], width=16, bg=pal["bg"])
        self.cbf.current(min(max(int(self.st.get("check_filter", 0)), 0), len(CFILTERS) - 1))
        self.cbf.bind("<<ComboboxSelected>>", self.on_filter)
        self.cbf.pack(side="right")
        ttk.Label(info, text=t("m4_flt")).pack(side="right", padx=(10, 6))
        pbox, self.lbl_list = ui_b.path_box(info, pal, fam)
        pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))
        rr = ttk.Frame(pg, padding=(10, 6, 10, 0))
        rr.pack(fill="x")
        ttk.Label(rr, text=t("m4r_ck_reason")).pack(side="left", padx=(0, 8))
        self.cbr = widgets_b.ComboB(rr, pal, (fam, 10), RUN.reason_options(), width=46, bg=pal["bg"], favs=reasons.Favs())
        self.cbr.pack(side="left")
        if UPL is not None:
            ttk.Label(pg, text=t("pl_keys_ck"), style="Hint.TLabel", wraplength=700, justify="left", padding=(12, 2, 12, 0)).pack(fill="x")
        self.sum = ttk.Label(pg, text="", justify="left", wraplength=700, padding=(12, 4, 12, 4))
        self.sum.pack(fill="x")
        self.sum.bind("<Configure>", lambda e, w=self.sum: w.configure(wraplength=max(300, e.width - 28)))
        self.status = ttk.Label(pg, text=self.ctl.last, anchor="w", padding=(6, 2), style="Hint.TLabel")
        ui_b.wrap_status(self.status)
        self.status.pack(side="bottom", fill="x")
        card = ui_b.RoundBox(pg, pal["field"], pal["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=CCOLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, pal["field"])
        self.tv.configure(yscrollcommand=sb.set)
        sb.watch(self.tv)
        self.sb = sb
        need = {"dec": [dec_text(d) for d in ("TOLAK", "TIDAK", "PERIKSA")] + [t("m4r_col_dec")],
                "sug": [RUN.DD_TIDAK, t("m4r_ck_col_sug")],
                "why": [why_text(e) for e in RUN.ML.EVID_ID] + [t("m4r_ck_col_why")]}
        for c, k, w in zip(CCOLS, CCOL_KEYS, fit_cols(self.tv, CCOLS, CCOL_W, need, {"dec": 190, "sug": 280, "why": 300})):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, minwidth=CSTRETCH.get(c, 40), anchor="w", stretch=(c in CSTRETCH))
        self.panel = self.why = None
        if UPL is not None:                                  # pratinjau foto di dalam aplikasi + kotak alasan opsional
            try:
                self.panel = UPL.PhotoPanel(fr, pal, fam, open_full=open_file)
                self.panel.pack(side="right", fill="y", padx=(8, 0))
                self.why = UPL.WhyBar(pg, pal, fam)
            except Exception as e:                           # noqa: BLE001
                CTL.log_error(e, "Pratinjau foto")
                self.panel = self.why = None
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for tag, col in tag_colors(pal).items():
            self.tv.tag_configure(tag, foreground=col)
        self.tv.bind("<Double-1>", self._dbl)
        if self.panel is not None:
            self.tv.bind("<<TreeviewSelect>>", self._on_sel)
            self.tv.bind("1", lambda e: self._key(RUN.DD_TOLAK))
            self.tv.bind("2", lambda e: self._key(RUN.DD_TIDAK))
            self.tv.bind("<Return>", lambda e: self._key(self.cbr.get()))
        self.cc = retry_ui.attach_copy(self.app, self.tv, self.say, sync_rows=True)

    # ------------------------------------------------------------------ data
    def say(self, msg):
        self.ctl.last = msg
        try:
            self.status.config(text=msg)
        except Exception:
            pass

    def on_ctl(self, kind, *a):
        if kind == "say":
            self.status.config(text=a[0])
        elif kind in ("refresh", "item"):
            if kind == "item":
                self.update_row(a[0])
                self.refresh_summary()
            else:
                self.refresh_all()

    def row(self, it):
        return (it["urut"], it["awb"], dec_text(it["decision"]), RUN.suggestion(it["decision"]),
                it["reason"] if it["by_admin"] else "", why_text(it["evidence"]))

    def flt(self):
        i = _cur(self.cbf)
        return CFILTERS[i][1] if 0 <= i < len(CFILTERS) else None

    def on_filter(self, _e=None):
        i = _cur(self.cbf)
        if 0 <= i < len(CFILTERS):
            self.st["check_filter"] = i
            self.refresh_table()

    def refresh_all(self):
        act = self.ctl.active()
        self.lbl_list.config(text=t("m4r_ck_list", act.name) if act.id is not None else t("m4l_none"))
        self.refresh_table()

    def refresh_table(self):
        flt = self.flt()
        _top = self.tv.yview()[0]
        self.tv.delete(*self.tv.get_children())
        for it in self.ctl.checks():
            if flt and it["state"] not in flt:
                continue
            self.tv.insert("", "end", iid=it["awb"], values=self.row(it), tags=("st_" + it["state"],))
        self.tv.update_idletasks()
        self.tv.yview_moveto(_top)
        self.refresh_summary()

    def update_row(self, it):
        try:
            if it["state"] not in (RUN.PERIKSA, RUN.ALASAN):
                if self.tv.exists(it["awb"]):
                    self.tv.delete(it["awb"])
            elif self.tv.exists(it["awb"]):
                self.tv.item(it["awb"], values=self.row(it), tags=("st_" + it["state"],))
        except Exception:
            pass

    def refresh_summary(self):
        rows = self.ctl.checks()
        wait = sum(1 for it in rows if it["state"] == RUN.PERIKSA)
        picked = sum(1 for it in rows if it["state"] == RUN.ALASAN)
        try:
            A = RUN.accuracy(self.app.db)
        except Exception:
            A = {"ok": 0, "bad": 0, "need": 299}
        self.cards.set(wait, picked, A["bad"], A["ok"])
        txt = t("m4r_ck_evid", A["ok"], A["bad"], A["need"])
        self.sum.config(text=(t("m4r_ck_none") + "\n" + txt) if not rows else txt)

    def on_show(self):
        if not self.ctl.busy() and (self.ctl.stale() or not self.ctl.items):
            try:
                self.ctl.prepare(touch=False)
            except Exception as e:
                CTL.log_error(e)
        self.refresh_all()

    def sel_awbs(self):
        return [i for i in self.tv.selection() if self.tv.exists(i)]

    # ------------------------------------------------------------------ aksi
    def _can_edit(self):
        if not self.ctl.can_edit():
            self.say(t("m4r_ck_locked"))
            return False
        return True

    def apply_reason(self):
        if not self._can_edit():
            return
        sel = self.sel_awbs()
        if not sel:
            self.say(t("m4r_ck_need_sel"))
            return
        dd = self.cbr.get()
        if not dd:
            self.say(t("m4r_ck_need_reason"))
            return
        self._pick(sel, dd)

    # ------------------------------------------------------------------ pratinjau dan pintasan (Pusat Belajar POD)
    def _photo_of(self, awb):
        it = next((x for x in self.ctl.items if x["awb"] == awb), None)
        return (it or {}).get("photo") or ""

    def _on_sel(self, _e=None):
        sel = self.sel_awbs()
        if not sel or self.panel is None:
            return
        self.panel.show(self._photo_of(sel[0]), sel[0])
        kids = list(self.tv.get_children())
        if sel[-1] in kids and kids.index(sel[-1]) + 1 < len(kids):
            self.panel.preload(self._photo_of(kids[kids.index(sel[-1]) + 1]))

    def _next_awb(self, awb):
        kids = list(self.tv.get_children())
        return kids[kids.index(awb) + 1] if awb in kids and kids.index(awb) + 1 < len(kids) else None

    def _pick(self, sel, dd):
        """Terapkan alasan, lalu pindah ke baris berikutnya (selesai tanpa mouse). Kotak alasan admin hanya muncul bila
        pilihan berbeda dari tebakan mesin dan boleh dilewati."""
        nxt = self._next_awb(sel[-1])
        n = self.ctl.apply_reason(sel, dd)
        self.say(t("m4r_ck_applied", n, dd))
        try:
            r = RUN.LEARN_LAST.get(sel[-1])
            if self.why is not None:
                if r and r[1]:
                    self.why.show(r[0])
                else:
                    self.why.hide()
            if nxt and self.tv.exists(nxt):
                self.tv.selection_set(nxt)
                self.tv.focus(nxt)
                self.tv.see(nxt)
        except Exception as e:                               # noqa: BLE001
            CTL.log_error(e, "Pintasan Daftar Periksa")

    def _key(self, dd):
        sel = self.sel_awbs()
        if dd and sel and self._can_edit():
            self._pick(sel, dd)
        return "break"

    def accept(self):
        if not self._can_edit():
            return
        sel = self.sel_awbs()
        if not sel:
            self.say(t("m4r_ck_need_sel"))
            return
        ok, skip = self.ctl.accept_suggestion(sel)
        self.say(t("m4r_ck_accepted", ok, skip))

    def undo(self):
        if not self._can_edit():
            return
        sel = self.sel_awbs()
        if not sel:
            self.say(t("m4r_ck_need_sel"))
            return
        self.say(t("m4r_ck_undone", self.ctl.undo_reason(sel)))

    def _open(self, awb):
        it = next((x for x in self.ctl.items if x["awb"] == awb), None)
        if not it or not it["photo"]:
            return
        try:
            open_file(it["photo"])
        except Exception as e:
            self.say(t("m4r_ck_open_fail", str(e)[:120]))

    def open_selected(self):
        sel = self.sel_awbs()
        if not sel:
            self.say(t("m4r_ck_need_sel"))
            return
        self._open(sel[0])

    def _dbl(self, e):
        iid = self.tv.identify_row(e.y)
        if iid:
            self._open(iid)

    def register(self):
        begin_register(self.app, self.ctl, self.say)
