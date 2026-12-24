"""Tab 4 POD → Retur (ungu), Tahap 2: bagian "Daftar Resi".

Isi daftar dari Excel (hanya kolom resi) atau lewat Input Resi Manual (tempel sampai 1.000 resi). Tiap resi dinilai dengan
aturan resi global (resi.py): valid, tidak valid, tidak lengkap, tidak terbaca. Daftar tersimpan otomatis di database lokal
(m4_list.py) dan dapat dibuka lagi tanpa unggah ulang. Bagian ini TIDAK menyentuh Uji Akurasi maupun tab lama.

Keadaan daftar aktif disimpan di app.m4_state["active"] agar tidak hilang saat tampilan dibangun ulang (ganti tema/bahasa).
"""
import datetime as dt
import os
import tkinter as tk
from tkinter import ttk, filedialog

import about_dev
import m4_list as L
import resi as R
import retry_ui
import ui_b
import widgets_b
from anim import AnimButton
from dlg_b import messagebox, simpledialog
from i18n import t
from ui_extra import _card, _tree

KEY = "podretur"
COLS = ("n", "resi", "state", "why", "hist")
COL_KEYS = ("m4l_col_no", "m4l_col_resi", "m4l_col_state", "m4l_col_why", "m4l_col_hist")
COL_W = (46, 140, 100, 250, 175)     # jumlah 711: muat di jendela terkecil; kolom Keterangan melebar bila ada ruang
FILTERS = (L.F_ALL,) + R.STATES + (L.F_DONE,)
FILTER_KEYS = ("m4l_f_all", "m4l_s_valid", "m4l_s_tidak_valid", "m4l_s_tidak_lengkap", "m4l_s_tidak_terbaca", "m4l_f_done")
SHOW_MAX = L.MAX_MANUAL + 1      # tabel pratinjau Input Resi Manual cukup sampai di atas batas


def state_text(st):
    return t("m4l_s_" + st)


def why_text(it):
    """Keterangan satu resi dalam bahasa yang dipilih (kode alasan dari resi.py), termasuk saran perbaikan."""
    code, s = it.get("code", ""), ""
    if code and code != "ok":
        s = t("m4w_" + code, *it.get("args", ()))
    sg = it.get("suggest") or ""
    if sg and code != "ocr_like":
        s = (s + ". " if s else "") + t("m4l_maybe", sg)
    return s


def hist_text(status):
    if not status:
        return ""
    s = t("m4l_h_" + status)
    return status if s == "m4l_h_" + status else s


def tag_colors(pal):
    light = ui_b.is_light(pal["field"])
    return {"st_" + R.ST_INVALID: "#dc2626" if light else "#ff7b7b",
            "st_" + R.ST_SHORT: "#b45309" if light else "#fbbf24",
            "st_" + R.ST_UNREAD: "#7c3aed" if light else "#c4b5fd",
            "done": pal["sub"]}


def log_error(exc):
    """Catat galat di error.log (folder data) tanpa menampilkan kotak pesan."""
    import time
    import traceback
    import core
    try:
        with open(os.path.join(core.DATA_DIR, "error.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "Menu 4 Daftar Resi\n" +
                    "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)) + "\n")
    except Exception:
        pass


def fill_tree(tv, rows, tags=None):
    tv.delete(*tv.get_children())
    for i, r in enumerate(rows):
        tv.insert("", "end", values=r, tags=((tags[i],) if tags else ()))


# ====================================================================================================
class ListSection:
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        self.st = app.m4_state
        if self.st.get("active") is None:
            self.st["active"] = L.ActiveList(app.db, self.st.get("list_id") or None)
        self.act = self.st["active"]
        self._iid = {}
        self._manual = None
        self._saved = None
        self.build()
        self.refresh_all()

    # ------------------------------------------------------------------ tampilan
    def btn(self, text, cmd, kind="normal"):
        b = AnimButton(self._r1, text, cmd, self.app.pal(KEY), kind, font=(self.app.font_family, 10))
        self._r1.add(b)
        return b

    def build(self):
        pg, pal, fam = self.parent, self.app.pal(KEY), self.app.font_family
        self.cards = ui_b.StatCards(pg, pal, (t("m4l_c_total"), t("m4l_c_valid"), t("m4l_c_bad"), t("m4l_c_done")), fam)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        hint = ttk.Label(pg, text=t("m4l_hint"), style="Hint.TLabel", wraplength=700, justify="left",
                         padding=(10, 8, 10, 2))
        hint.pack(fill="x")
        self._hint = hint
        hint.bind("<Configure>", lambda e, w=hint: w.configure(wraplength=max(300, e.width - 24)))
        r1 = ui_b.Flow(pg, pal)
        r1.pack(fill="x", padx=10, pady=(4, 2))
        self._r1 = r1
        self.btn(t("m4l_excel"), self.pick_excel, "accent")
        self.btn(t("m4l_manual"), self.open_manual, "accent")
        self.btn(t("m4l_saved"), self.open_saved)
        self.btn(t("m4l_edit"), self.edit_selected)
        self.btn(t("m4l_del"), self.delete_selected)
        self.btn(t("m4l_delbad"), self.delete_problems)
        self.btn(t("m4l_clear"), self.clear_list)
        self.btn(t("m4l_export"), self.export)
        self.btn(t("copy_all_btn"), lambda: retry_ui.copy_table(self.app, self.tv, False, self.say))
        self.btn(t("open_data"), self.app.open_data)
        info = ttk.Frame(pg, padding=(10, 4, 10, 0))
        info.pack(fill="x")
        self.app.reg_hide(KEY + "_list", [self.cards], [self._hint, self._r1], info)
        self.cbf = widgets_b.ComboB(info, pal, (fam, 10), [t(k) for k in FILTER_KEYS], width=18, bg=pal["bg"])
        self.cbf.current(min(max(int(self.st.get("list_filter", 0)), 0), len(FILTERS) - 1))
        self.cbf.bind("<<ComboboxSelected>>", self.on_filter)
        self.cbf.pack(side="right")
        ttk.Label(info, text=t("m4_flt")).pack(side="right", padx=(10, 6))
        pbox, self.lbl_active = ui_b.path_box(info, pal, fam)
        pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.sum = ttk.Label(pg, text="", justify="left", wraplength=700, padding=(12, 4, 12, 4))
        self.sum.pack(fill="x")
        self.sum.bind("<Configure>", lambda e, w=self.sum: w.configure(wraplength=max(300, e.width - 28)))
        self.status = ttk.Label(pg, text=self.st.get("list_msg", ""), anchor="w", padding=(6, 2), style="Hint.TLabel")
        self.status.pack(side="bottom", fill="x")
        card = ui_b.RoundBox(pg, pal["field"], pal["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        fr = card.inner
        self.tv = ttk.Treeview(fr, columns=COLS, show="headings", selectmode="extended")
        sb = widgets_b.ScrollB(fr, self.tv.yview, pal["field"])
        self.tv.configure(yscrollcommand=sb.set)
        for c, k, w in zip(COLS, COL_KEYS, COL_W):
            self.tv.heading(c, text=t(k), anchor="w")
            self.tv.column(c, width=w, minwidth=40, anchor="w", stretch=(c == "why"))
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for tag, col in tag_colors(pal).items():
            self.tv.tag_configure(tag, foreground=col)
        self.tv.bind("<Delete>", lambda e: (self.delete_selected(), "break")[1])
        self.tv.bind("<Double-1>", self._dbl)
        for seq in ("<Control-c>", "<Control-C>"):
            self.tv.bind(seq, lambda e: (retry_ui.copy_table(self.app, self.tv, True, self.say), "break")[1])
        for seq in ("<Control-a>", "<Control-A>"):
            self.tv.bind(seq, lambda e: (self.tv.selection_set(self.tv.get_children()), "break")[1])

    # ------------------------------------------------------------------ data
    def say(self, msg):
        self.st["list_msg"] = msg
        try:
            self.status.config(text=msg)
        except Exception:
            pass

    def persist(self):
        self.st["list_id"] = self.act.id or 0
        self.app.save_cfg()

    def flt(self):
        return FILTERS[min(max(self.cbf.current(), 0), len(FILTERS) - 1)] if self.cbf.current() >= 0 else L.F_ALL

    def on_filter(self, _e=None):
        i = self.cbf.current()
        if 0 <= i < len(FILTERS):
            self.st["list_filter"] = i
            self.refresh_table()

    def refresh_all(self):
        self.refresh_table()

    def refresh_table(self):
        rows = self.act.rows(self.flt())
        self.tv.delete(*self.tv.get_children())
        self._iid = {}
        for r in rows:
            iid = "r%d" % r["urut"]
            self._iid[iid] = r["resi"]
            tag = "done" if r["hist"] == L.DONE else "st_" + r["state"]
            self.tv.insert("", "end", iid=iid, tags=(tag,),
                           values=(r["n"], r["resi"], state_text(r["state"]), why_text(r), hist_text(r["hist"])))
        self.refresh_summary()

    def refresh_summary(self):
        S = self.act.summary()
        self.cards.set(S["total"], S["valid"], S["problems"], S["done"])
        if self.act.id is None:
            self.lbl_active.config(text=t("m4l_none"))
            self.sum.config(text="")
            return
        self.lbl_active.config(text=t("m4l_active", self.act.name, S["total"]))
        self.sum.config(text=t("m4l_sum", S["ready"], S["problems"], S["tidak_valid"], S["tidak_lengkap"],
                               S["tidak_terbaca"], S["done"]))

    def sel_resis(self):
        return [self._iid[i] for i in self.tv.selection() if i in self._iid]

    def _dbl(self, e):
        if self.tv.identify_region(e.x, e.y) == "cell":
            self.edit_selected()

    def need_list(self):
        if self.act.id is None:
            self.say(t("m4l_need_list"))
            return True
        return False

    # ------------------------------------------------------------------ Excel / CSV / TXT
    def pick_excel(self):
        p = filedialog.askopenfilename(title=t("m4l_pick_title"),
                                       filetypes=[(t("m4l_ft"), "*.xlsx *.xlsm *.csv *.txt"), (t("m4l_ft_all"), "*.*")])
        if not p:
            return
        try:
            res = R.read_resi_file(p)
        except ValueError as e:
            self.say(t("m4l_xls") if str(e) == "xls" else t("m4l_read_err", str(e)[:120]))
            return
        except Exception as e:
            self.say(t("m4l_read_err", "%s: %s" % (type(e).__name__, str(e)[:120])))
            return
        if not res["items"]:
            self.say(t("m4l_none_found"))
            return
        base = os.path.splitext(os.path.basename(p))[0]
        name = "%s %s" % (base, dt.datetime.now().strftime("%d-%m %H:%M"))
        self.create_from_parsed(name, res, L.SRC_EXCEL, file=True)

    def create_from_parsed(self, name, parsed, source, file=False):
        c = R.count_states(parsed["items"])
        try:
            self.act.create(name, parsed, source)
        except Exception as e:
            log_error(e)
            self.app.on_error(t("m4s_list"), e)
            return
        self.persist()
        self.refresh_all()
        n, ok = len(parsed["items"]), c[R.ST_VALID]
        if file:
            msg = t("m4l_file_ok", parsed.get("column") or "-", n, ok, n - ok, parsed["dups"], self.act.name)
            if parsed.get("others"):
                msg += t("m4l_others", ", ".join("%s (%d)" % o for o in parsed["others"]), parsed.get("column") or "-")
        else:
            msg = t("m4l_manual_ok", n, self.act.name, ok, n - ok, parsed["dups"])
        self.say(msg)

    # ------------------------------------------------------------------ Input Resi Manual
    def open_manual(self):
        if self._manual is not None:
            try:
                if self._manual.dlg.winfo_exists():
                    self._manual.dlg.lift()
                    self._manual.dlg.focus_force()
                    return
            except Exception:
                pass
        self._manual = ManualDialog(self)

    def append_text(self, text):
        try:
            res = self.act.add_text(text)
        except Exception as e:
            log_error(e)
            self.app.on_error(t("m4s_list"), e)
            return
        self.refresh_all()
        self.say(t("m4l_add_ok", res["added"], res["existed"]))

    # ------------------------------------------------------------------ daftar tersimpan
    def open_saved(self):
        if self._saved is not None:
            try:
                if self._saved.dlg.winfo_exists():
                    self._saved.dlg.lift()
                    self._saved.dlg.focus_force()
                    return
            except Exception:
                pass
        self._saved = SavedDialog(self)

    def open_list(self, lid):
        if self.act.open(lid):
            self.persist()
            self.refresh_all()
            self.say(t("m4l_sv_opened", self.act.name, len(self.act.items)))
            return True
        return False

    # ------------------------------------------------------------------ mengelola isi
    def edit_selected(self):
        if self.need_list():
            return
        sel = self.sel_resis()
        if len(sel) != 1:
            self.say(t("m4l_need_one") if sel else t("m4l_need_sel"))
            return
        old = sel[0]
        new = simpledialog.askstring(t("m4l_edit_title"), t("m4l_edit_prompt", old), initialvalue=old, parent=self.app)
        if new is None or new.strip() == "" or R.normalize(new) == R.normalize(old):
            return
        res = self.act.edit(old, new)
        self.refresh_all()
        if not res["ok"]:
            self.say(t("m4l_edit_fail"))
            return
        msg = t("m4l_edit_merged", res["resi"]) if res["merged"] else t("m4l_edit_ok", res["resi"])
        if res["added"]:
            msg += t("m4l_edit_extra", res["added"])
        self.say(msg)

    def delete_selected(self):
        if self.need_list():
            return
        sel = self.sel_resis()
        if not sel:
            self.say(t("m4l_need_sel"))
            return
        if not messagebox.askyesno(t("m4s_list"), t("m4l_del_ask", len(sel)), parent=self.app):
            return
        n = self.act.remove(sel)
        self.refresh_all()
        self.say(t("m4l_deleted", n))

    def delete_problems(self):
        if self.need_list():
            return
        n = self.act.summary()["problems"]
        if not n:
            self.say(t("m4l_delbad_none"))
            return
        if not messagebox.askyesno(t("m4s_list"), t("m4l_delbad_ask", n), parent=self.app):
            return
        n = self.act.remove_problems()
        self.refresh_all()
        self.say(t("m4l_deleted", n))

    def clear_list(self):
        if self.need_list():
            return
        n = len(self.act.items)
        if not n:
            return
        if not messagebox.askyesno(t("m4s_list"), t("m4l_clear_ask", self.act.name, n), parent=self.app):
            return
        n = self.act.clear()
        self.refresh_all()
        self.say(t("m4l_deleted", n))

    def export(self):
        if not self.act.items:
            self.say(t("m4l_export_none"))
            return
        out = filedialog.askdirectory(title=t("export_title"))
        if not out:
            return
        try:
            p = L.export_xlsx(self.act.items, self.act.hist, out, self.act.name)
        except Exception as e:
            self.app.on_error(t("report_title"), e)
            return
        messagebox.showinfo(t("report_title"), t("m4l_export_ok", p), parent=self.app)


# ====================================================================================================
def _current_section(app, fallback):
    cur = getattr(getattr(app, "menu4_tab", None), "list_sec", None)
    return cur if cur is not None else fallback


def _toplevel(app, title, width, height, minw=640, minh=420):
    pal = app.pal(KEY)
    dlg = tk.Toplevel(app)
    try:
        about_dev.set_icon(dlg)
    except Exception:
        pass
    dlg.title(title)
    dlg.configure(bg=pal["bg"])
    dlg.transient(app)
    sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
    dw, dh = min(width, sw - 40), min(height, sh - 110)
    dlg.geometry("%dx%d+%d+%d" % (dw, dh, max(0, (sw - dw) // 2), max(0, (sh - dh) // 3)))
    dlg.minsize(min(minw, dw), min(minh, dh))
    return dlg, pal


class ManualDialog:
    """Kotak Input Resi Manual: tempel sampai 1.000 resi, lihat hasil pemeriksaan di tabel, lalu simpan."""

    def __init__(self, sec):
        self._sec, self._app = sec, sec.app
        app = sec.app
        fam = app.font_family
        dlg, pal = _toplevel(app, t("m4l_man_title"), 920, 760)
        self.dlg, self.pal = dlg, pal
        self.res, self._job = None, None
        # bawah: nama daftar + tombol (selalu terlihat)
        bot = tk.Frame(dlg, bg=pal["bg"])
        bot.pack(side="bottom", fill="x", padx=18, pady=12)
        row_b = tk.Frame(bot, bg=pal["bg"])
        row_b.pack(side="bottom", fill="x", pady=(8, 0))
        AnimButton(row_b, t("m4l_man_close"), self.close, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
        AnimButton(row_b, t("m4l_man_append"), self.append, pal, "normal", font=(fam, 10),
                   bg=pal["bg"]).pack(side="right", padx=(0, 8))
        AnimButton(row_b, t("m4l_man_save"), self.save_new, pal, "accent", font=(fam, 10),
                   bg=pal["bg"]).pack(side="right", padx=(0, 8))
        row_n = tk.Frame(bot, bg=pal["bg"])
        row_n.pack(side="bottom", fill="x")
        tk.Label(row_n, text=t("m4l_man_name"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10)).pack(side="left")
        self.v_name = tk.StringVar(value="")
        box, self.en_name = widgets_b.entry_b(row_n, pal, (fam, 11), self.v_name, 34, bg=pal["bg"])
        box.pack(side="left", padx=(8, 0))
        # atas: petunjuk, kotak teks, tombol bantu, hitungan
        tk.Label(dlg, text=t("m4l_man_hint", R.MAX_MANUAL), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left",
                 anchor="w", wraplength=860).pack(side="top", fill="x", padx=18, pady=(14, 6))
        tf = tk.Frame(dlg, bg=pal["bg"])
        tf.pack(side="top", fill="x", padx=18)
        self.txt = tk.Text(tf, height=7, bg=pal["btn"], fg=pal["fg"], insertbackground=pal["fg"], relief="flat", bd=6,
                           font=(fam, 11), highlightthickness=0, undo=True, wrap="word")
        tsb = widgets_b.ScrollB(tf, self.txt.yview, pal["bg"])
        self.txt.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="x", expand=True)
        tools = tk.Frame(dlg, bg=pal["bg"])
        tools.pack(side="top", fill="x", padx=18, pady=(8, 4))
        for key, cmd in (("m4l_man_paste", self.paste_clip), ("m4l_man_tidy", self.tidy),
                         ("m4l_man_dropbad", self.drop_bad), ("m4l_man_clearbox", self.clear_box)):
            AnimButton(tools, t(key), cmd, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="left", padx=(0, 8))
        self.lbl = tk.Label(dlg, text=t("m4l_man_empty"), bg=pal["bg"], fg=pal["sub"], font=(fam, 10), justify="left",
                            anchor="w", wraplength=860)
        self.lbl.pack(side="top", fill="x", padx=18, pady=(2, 4))
        card, inner = _card(dlg, pal, 10)
        card.pack(side="top", fill="both", expand=True, padx=18, pady=(0, 4))
        fr, self.tv = _tree(inner, [("n", t("m4l_col_no")), ("resi", t("m4l_col_resi")), ("state", t("m4l_col_state")),
                                    ("why", t("m4l_col_why"))], [50, 190, 130, 440], 8, pal)
        fr.pack(fill="both", expand=True)
        for tag, col in tag_colors(pal).items():
            self.tv.tag_configure(tag, foreground=col)
        self.txt.bind("<<Modified>>", self._modified)
        dlg.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.txt.focus_set()
        except Exception:
            pass

    @property
    def sec(self):
        """Bagian Daftar Resi yang sedang aktif (tampilan bisa dibangun ulang saat ganti tema/bahasa)."""
        return _current_section(self._app, self._sec)

    # ---- membaca teks
    def _modified(self, _e=None):
        try:
            if not self.txt.edit_modified():
                return
            self.txt.edit_modified(False)
        except tk.TclError:
            return
        self.schedule()

    def schedule(self, delay=250):
        try:
            if self._job:
                self.dlg.after_cancel(self._job)
            self._job = self.dlg.after(delay, self.parse)
        except Exception:
            pass

    def text(self):
        return self.txt.get("1.0", "end")

    def parse(self):
        """Baca ulang isi kotak, isi tabel pratinjau dan hitungan. Dipanggil juga langsung oleh uji."""
        self._job = None
        res = R.parse_text(self.text())
        self.res = res
        items = res["items"]
        c = R.count_states(items)
        self.tv.delete(*self.tv.get_children())
        for n, e in enumerate(items[:SHOW_MAX], 1):
            self.tv.insert("", "end", tags=("st_" + e["state"],),
                           values=(n, e["resi"], state_text(e["state"]), why_text(e)))
        if not items:
            self.lbl.config(text=t("m4l_man_empty"), fg=self.pal["sub"])
        elif len(items) > R.MAX_MANUAL:
            self.lbl.config(text=t("m4l_man_over", len(items), R.MAX_MANUAL), fg="#dc2626")
        else:
            self.lbl.config(text=t("m4l_man_count", len(items), c[R.ST_VALID], len(items) - c[R.ST_VALID], res["dups"],
                                   res["ignored"]), fg=self.pal["fg"])

    def _fresh(self):
        """Hasil baca yang pasti sesuai isi kotak saat ini (tanpa menunggu jeda)."""
        if self._job:
            try:
                self.dlg.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self.parse()
        return self.res

    # ---- tombol bantu
    def _set_text(self, s):
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", s)
        self.parse()

    def paste_clip(self):
        try:
            s = self.sec.app.clipboard_get()
        except tk.TclError:
            s = ""
        if not str(s).strip():
            self.lbl.config(text=t("m4l_man_clip_err"), fg="#dc2626")
            return
        cur = self.text().rstrip("\n")
        self._set_text((cur + "\n" if cur.strip() else "") + str(s))

    def tidy(self):
        res = self._fresh()
        if res["items"]:
            self._set_text("\n".join(e["resi"] for e in res["items"]))

    def drop_bad(self):
        res = self._fresh()
        self._set_text("\n".join(e["resi"] for e in res["items"] if e["state"] == R.ST_VALID))

    def clear_box(self):
        self._set_text("")

    # ---- menyimpan
    def _check(self):
        res = self._fresh()
        if not res["items"]:
            messagebox.showinfo(t("m4l_man_title"), t("m4l_man_empty"), parent=self.dlg)
            return None
        if len(res["items"]) > R.MAX_MANUAL:
            messagebox.showwarning(t("m4l_man_title"), t("m4l_man_over", len(res["items"]), R.MAX_MANUAL),
                                   parent=self.dlg)
            return None
        return res

    def save_new(self):
        res = self._check()
        if res is None:
            return
        name = self.v_name.get().strip() or L.default_name(L.SRC_MANUAL)
        self.close()
        self.sec.create_from_parsed(name, res, L.SRC_MANUAL)

    def append(self):
        if self.sec.act.id is None:
            messagebox.showinfo(t("m4l_man_title"), t("m4l_need_list"), parent=self.dlg)
            return
        res = self._check()
        if res is None:
            return
        text = self.text()
        self.close()
        self.sec.append_text(text)

    def close(self):
        try:
            if self._job:
                self.dlg.after_cancel(self._job)
        except Exception:
            pass
        self._job = None
        try:
            self.dlg.destroy()
        except Exception:
            pass


class SavedDialog:
    """Daftar Tersimpan: semua daftar yang pernah dibuat; buka lagi, ganti nama, atau hapus."""

    def __init__(self, sec):
        self._sec, self._app = sec, sec.app
        app = sec.app
        fam = app.font_family
        dlg, pal = _toplevel(app, t("m4l_sv_title"), 880, 560, minw=620, minh=380)
        self.dlg, self.pal = dlg, pal
        bot = tk.Frame(dlg, bg=pal["bg"])
        bot.pack(side="bottom", fill="x", padx=18, pady=12)
        AnimButton(bot, t("m4l_man_close"), self.close, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
        AnimButton(bot, t("m4l_sv_delete"), self.delete, pal, "normal", font=(fam, 10),
                   bg=pal["bg"]).pack(side="right", padx=(0, 8))
        AnimButton(bot, t("m4l_sv_rename"), self.rename, pal, "normal", font=(fam, 10),
                   bg=pal["bg"]).pack(side="right", padx=(0, 8))
        AnimButton(bot, t("m4l_sv_open"), self.open, pal, "accent", font=(fam, 10),
                   bg=pal["bg"]).pack(side="right", padx=(0, 8))
        tk.Label(dlg, text=t("m4l_sv_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10), justify="left", anchor="w",
                 wraplength=820).pack(side="top", fill="x", padx=18, pady=(14, 6))
        self.lbl = tk.Label(dlg, text="", bg=pal["bg"], fg=pal["sub"], font=(fam, 10), anchor="w")
        self.lbl.pack(side="bottom", fill="x", padx=18)
        card, inner = _card(dlg, pal, 10)
        card.pack(side="top", fill="both", expand=True, padx=18, pady=(0, 6))
        fr, self.tv = _tree(inner, [("nama", t("m4l_sv_c_name")), ("src", t("m4l_sv_c_src")), ("n", t("m4l_sv_c_n")),
                                    ("ok", t("m4l_sv_c_ok")), ("mod", t("m4l_sv_c_mod"))], [320, 90, 70, 70, 150], 10, pal)
        fr.pack(fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.open() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        dlg.protocol("WM_DELETE_WINDOW", self.close)
        self.fill()

    @property
    def sec(self):
        return _current_section(self._app, self._sec)

    def fill(self):
        self.rows = {}
        self.tv.delete(*self.tv.get_children())
        lists = L.all_lists(self.sec.app.db)
        for x in lists:
            iid = "l%d" % x["id"]
            self.rows[iid] = x
            src = {L.SRC_EXCEL: t("m4l_sv_src_excel"), L.SRC_WA: t("m4w_src_wa")}.get(x["sumber"], t("m4l_sv_src_manual"))
            mark = "▶ " if x["id"] == self.sec.act.id else ""
            self.tv.insert("", "end", iid=iid, values=(mark + x["nama"], src, x["n"], x["n_valid"], x["diubah"][:16]))
        self.lbl.config(text="" if lists else t("m4l_sv_none"))

    def current(self):
        sel = [i for i in self.tv.selection() if i in self.rows]
        if not sel:
            self.lbl.config(text=t("m4l_sv_pick"))
            return None
        return self.rows[sel[0]]

    def open(self):
        x = self.current()
        if x is None:
            return
        if self.sec.open_list(x["id"]):
            self.close()

    def rename(self):
        x = self.current()
        if x is None:
            return
        new = simpledialog.askstring(t("m4l_sv_title"), t("m4l_sv_rename_prompt"), initialvalue=x["nama"], parent=self.dlg)
        if new is None or not new.strip():
            return
        L.rename_list(self.sec.app.db, x["id"], new)
        if x["id"] == self.sec.act.id:
            self.sec.act.name = new.strip()
            self.sec.refresh_summary()
        self.fill()

    def delete(self):
        x = self.current()
        if x is None:
            return
        if not messagebox.askyesno(t("m4l_sv_title"), t("m4l_sv_del_ask", x["nama"], x["n"]), parent=self.dlg):
            return
        if x["id"] == self.sec.act.id:
            self.sec.act.delete()
            self.sec.persist()
            self.sec.refresh_all()
        else:
            L.delete_list(self.sec.app.db, x["id"])
        self.fill()

    def close(self):
        try:
            self.dlg.destroy()
        except Exception:
            pass
