"""Tampilan desktop J&T Retur by aLeMax (Tkinter): menu, 3 bahasa, tema terang/gelap."""
import json
import os
import queue
import sys
import threading
import time
import traceback
import webbrowser
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog

import about_dev
import dlg_b
import tutorial
import ui_b
import widgets_b
from dlg_b import messagebox
import core
import registry
import loginlog
import jms_refresh
import i18n
import uitools
import retry_ui
import updater
import keepalive
import ui_extra
import ui_pod_learn
import pod_learn
import ui_resi
import ui_pod
import ui_print
import ui_menu4
from anim import AnimButton, TabButton
from i18n import t
from core import DB, BERHASIL, GAGAL, BELUM

try:
    import automation
except Exception as e:  # playwright belum terpasang
    automation = None
    AUTO_ERR = str(e)

VERSION = "v0.24.0"
DEFAULT_REPO = "aLeMaX-bit/jt-retur"
BAD = {core.RESI_BURUK, core.PERIKSA, core.ALASAN_KOSONG, core.ALASAN_ASING, core.FOTO_HILANG, core.TIDAK_BISA, GAGAL, core.DUPLIKAT}

SPEEDS = ["auto", "slow", "medium", "fast", "fastest"]
SPEED_FACTOR = {"fastest": 0.15, "fast": 0.5, "medium": 1.0, "slow": 2.0, "auto": 1.0}
COLS = ("urut", "awb", "reason", "status", "note")
COL_KEYS = ("col_no", "col_awb", "col_reason", "col_status", "col_note")
COL_WIDTHS = (50, 130, 220, 190, 360)

STATUS_KEYS = {core.BERHASIL: "st_ok", GAGAL: "st_fail", core.DUPLIKAT: "st_dup", BELUM: "st_todo",
               core.PERIKSA: "st_check", core.ALASAN_KOSONG: "st_reason_empty", core.ALASAN_ASING: "st_reason_unknown",
               core.FOTO_HILANG: "st_photo_missing", core.TIDAK_BISA: "st_cannot", core.RESI_BURUK: "st_bad_resi",
               core.SUDAH_JMS: "st_already_jms", core.MENUNGGU_SCAN: "st_waiting_scan"}
NOTE_KEYS = {"Format resi tidak sesuai standar J&T": "note_bad_resi", "Foto AWB .jpg/.jpeg tidak ditemukan": "note_photo_missing", "AWB ganda di Excel": "note_dup",
             "Sudah berhasil sebelumnya, dilewati": "note_done"}
ABOUT_FIELDS = ["developer", "position", "email", "phone", "website", "address", "notes"]
ABOUT_PATH = os.path.join(core.DATA_DIR, "about.json")


def tr_status(s):
    return t(STATUS_KEYS[s]) if s in STATUS_KEYS else s


def tr_note(n):
    if not n:
        return ""
    if n in NOTE_KEYS:
        return t(NOTE_KEYS[n])
    pre = "Informasi paket tidak muncul"
    if n.startswith(pre):
        return t("note_no_info") + n[len(pre):]
    return n


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        dlg_b.init(self)
        self.db = DB()
        self.registry = registry.install(self.db)        # registry bersama; diam bila belum dikonfigurasi
        core.cleanup_diagnostics()
        self.cfg = self.load_cfg()
        self.excel = self.cfg.get("excel", "")
        self.manual_rows = None                # Input Resi Manual (menu Registrasi Retur); tidak disimpan di cfg
        self.folder = self.cfg.get("folder", "")
        i18n.set_lang(self.cfg.get("lang", "id"))
        self.theme = self.cfg.get("theme", "dark") if self.cfg.get("theme") in uitools.PALETTES else "dark"
        if not self.cfg.get("ui_b"):  # tampilan B pertama kali: tema gelap bawaan
            self.theme = "dark"
            self.cfg["ui_b"] = True
        d = self.cfg.get("speed_default", "fastest")
        self.speed_default = d if d in SPEEDS else "fastest"
        self.pod_group = self.cfg.get("pod_group", "")
        self.pod_state = {"items": [], "thread": None, "stop": threading.Event(), "last": "",
                          "excel": self.cfg.get("pod_excel", ""), "folder": self.cfg.get("pod_folder", ""),
                          "jeda": float(self.cfg.get("pod_jeda", 3.0))}
        self.print_state = {"items": [], "busy": False, "stop": threading.Event(), "last": "",
                            "excel": self.cfg.get("print_excel", ""), "jeda": float(self.cfg.get("print_jeda", 1.0))}
        _m4_lid = self.cfg.get("m4_list_id", 0)
        self.m4_state = {"items": [], "thread": None, "stop": threading.Event(), "last": "", "q": queue.Queue(),
                         "folder": self.cfg.get("m4_folder", ""), "filter": 0, "gen": 0,
                         "workers": min(max(int(self.cfg.get("m4_workers", 2) or 2), 1), 3),
                         "sec": self.cfg.get("m4_sec", "list"), "list_id": _m4_lid if isinstance(_m4_lid, int) else 0,
                         "pod_folder": self.cfg.get("m4_pod_folder", ""), "pstop": threading.Event(),
                         "ppause": threading.Event(), "rctl": None}
        self.tab = self.cfg.get("tab") if self.cfg.get("tab") in uitools.TABS else "retur"
        self.last_bot_tab = self.tab
        v = self.cfg.get("view") or {}
        self.view = {k: bool(v.get(k, True)) for k in ("side", "cards", "btns")}
        self.view_groups, self.view_btns = {}, []
        self.speed_key = self.speed_default
        self.update_repo = self.cfg.get("update_repo", "") or DEFAULT_REPO
        self.update_auto = True                          # cek update otomatis selalu aktif (menu Pengaturan Update dihapus v0.24.0)
        self.update_info = None
        self.keep_bg = True                               # Tahan di latar belakang: selalu aktif (menunya dihapus v0.24.0)
        keepalive.VISIBLE_ON = self.keep_bg
        self.guard = keepalive.BgGuard((core.PROFILE_DIR, os.path.join(core.DATA_DIR, "chrome-wa")))
        self.items = []
        self.sel = uitools.CellSelection()
        self.menus = []
        self.last_status = t("ready")
        self.worker = automation.Worker() if automation else None
        if self.worker:
            self.worker.notify = self.log
            _o = self.cfg.get("print_btn_off")
            self.worker.print_btn_off = tuple(_o) if _o else None  # beri tahu di status bila popup website ditutup otomatis
        self.login_watch = loginlog.Watch(self._login_probe, self._login_idle)   # catat kapan halaman login JMS muncul (juga saat bot menganggur)
        self.login_watch.start()
        self.jms_refresh = jms_refresh.Ctl(lambda: self.cfg, self.save_cfg, lambda: self.worker)   # Segarkan JMS berkala (bawaan MATI)
        self.jms_refresh.start()
        threading.Thread(target=self._pod_learn_backup, daemon=True).start()   # cadangan harian/mingguan Pusat Belajar (diam-diam, aman)
        self.pause = threading.Event()
        self.stop = threading.Event()
        self.running = False
        self.geometry("1180x700")
        self.minsize(980, 540)
        self.build_all()
        self.after(5000, self._bg_tick)
        if self.update_auto and updater.valid_repo(self.update_repo):
            self.after(4000, lambda: self.check_update(manual=False))

    # ---------- konfigurasi ----------
    def load_cfg(self):
        try:
            return json.load(open(core.CONFIG_PATH, encoding="utf-8"))
        except Exception:
            return {}

    def save_cfg(self):
        self.cfg.update({"excel": self.excel, "folder": self.folder, "lang": i18n.LANG,
                         "theme": self.theme, "keep_bg": self.keep_bg, "speed_default": self.speed_default,
                         "update_repo": self.update_repo, "update_auto": self.update_auto,
                         "tab": self.last_bot_tab, "view": self.view, "pod_group": self.pod_group, "pod_excel": self.pod_state["excel"],
                         "pod_folder": self.pod_state["folder"], "pod_jeda": self.pod_state["jeda"],
                         "print_excel": self.print_state["excel"], "print_jeda": self.print_state["jeda"],
                         "m4_folder": self.m4_state["folder"], "m4_workers": self.m4_state["workers"],
                         "m4_sec": self.m4_state.get("sec", "list"), "m4_list_id": self.m4_state.get("list_id", 0),
                         "m4_pod_folder": self.m4_state.get("pod_folder", "")})
        try:
            json.dump(self.cfg, open(core.CONFIG_PATH, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass

    def load_about(self):
        try:
            return json.load(open(ABOUT_PATH, encoding="utf-8"))
        except Exception:
            return {}

    # ---------- tema & font ----------
    def apply_font(self):
        self.font_family = "Microsoft YaHei UI" if i18n.LANG == "zh" else "Segoe UI"
        for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
            try:
                tkfont.nametofont(n).configure(family=self.font_family, size=10)
            except Exception:
                pass

    def pal(self, tab=None):
        """Palet warna tab yang sedang aktif (merah / hijau / abu)."""
        return uitools.tab_palette(self.theme, tab or self.tab)

    def apply_theme(self):
        p = self.pal()
        try:
            st = ttk.Style(self)
            try:
                st.theme_use("clam")
            except tk.TclError:
                pass
            st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"],
                         bordercolor=p["border"], lightcolor=p["bg"], darkcolor=p["bg"], troughcolor=p["btn"])
            st.configure("TButton", background=p["btn"], foreground=p["fg"], padding=(10, 5), borderwidth=1)
            st.map("TButton", background=[("active", p["btn_active"])], foreground=[("disabled", p["sub"])])
            st.configure("Accent.TButton", background=p["accent"], foreground="#ffffff", padding=(12, 5))
            st.map("Accent.TButton", background=[("active", p["accent"])])
            st.configure("TCombobox", fieldbackground=p["field"], background=p["btn"], foreground=p["fg"],
                         arrowcolor=p["fg"])
            st.map("TCombobox", fieldbackground=[("readonly", p["field"])], foreground=[("readonly", p["fg"])],
                   selectbackground=[("readonly", p["field"])], selectforeground=[("readonly", p["fg"])])
            st.configure("Treeview", background=p["field"], fieldbackground=p["field"], foreground=p["fg"],
                         rowheight=34, borderwidth=0, bordercolor=p["field"], lightcolor=p["field"],
                         darkcolor=p["field"])
            st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
            st.map("Treeview", background=[("selected", p["sel"])], foreground=[("selected", p["sel_fg"])])
            st.configure("Treeview.Heading", background=p["head"], foreground=p["sub"], relief="flat", padding=(4, 8))
            st.map("Treeview.Heading", background=[("active", p["btn_active"])])
            st.configure("TProgressbar", background=p["accent"], troughcolor=p["btn"], bordercolor=p["border"])
            st.configure("TEntry", fieldbackground=p["field"], foreground=p["fg"])
            st.configure("TRadiobutton", background=p["bg"], foreground=p["fg"])
            st.map("TRadiobutton", background=[("active", p["bg"])])
            st.configure("Hint.TLabel", foreground=p["sub"])
            st.configure("Bar.TFrame", background=uitools.PALETTES[self.theme]["bg"])
            st.configure("Title.TLabel", font=(self.font_family, 16, "bold"))
            st.configure("Star.TButton", padding=(6, 2), font=(self.font_family, 12))
        except Exception:
            pass
        try:
            self.configure(bg=p["bg"])
            self.option_add("*TCombobox*Listbox.background", p["field"])
            self.option_add("*TCombobox*Listbox.foreground", p["fg"])
            self.option_add("*TCombobox*Listbox.selectBackground", p["sel"])
            self.option_add("*TCombobox*Listbox.selectForeground", p["sel_fg"])
        except Exception:
            pass
        for m in self.menus:
            try:
                m.configure(bg=p["field"], fg=p["fg"], activebackground=p["sel"], activeforeground=p["sel_fg"],
                            font=(self.font_family, 12))
            except Exception:
                pass

    # ---------- susunan tampilan ----------
    def build_all(self):
        """Bangun ulang seluruh tampilan (dipakai saat awal, ganti bahasa, ganti tema)."""
        for w in list(self.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        self.menus = []
        self.title("%s %s" % (core.APP_NAME, VERSION))
        about_dev.set_icon(self)
        self.apply_font()
        self.build_menu()
        self.build_tabs()
        self.show_tab(self.tab)
        self.refresh_labels()
        self.refresh_table()
        self.status.config(text=self.last_status)

    def mk_menu(self, parent):
        m = tk.Menu(parent, tearoff=0)
        self.menus.append(m)
        return m

    def build_menu(self):
        bar = None
        # Berkas
        f = self.mk_menu(bar)
        f.add_command(label=t("pick_excel"), command=self.pick_excel)
        f.add_command(label=t("pick_folder"), command=self.pick_folder)
        f.add_separator()
        f.add_command(label=t("export"), command=self.export)
        f.add_command(label=t("open_data"), command=self.open_data)
        f.add_separator()
        f.add_command(label=t("exit"), command=self.destroy)
        self.menu_items = [(t("m_file"), f)]
        # Edit
        e = self.mk_menu(bar)
        e.add_command(label=t("copy"), accelerator="Ctrl+C", command=lambda: self.copy_text("sel"))
        e.add_command(label=t("copy_row"), command=lambda: self.copy_text("rows"))
        e.add_command(label=t("copy_col"), command=lambda: self.copy_text("cols"))
        e.add_command(label=t("copy_all"), command=lambda: self.copy_text("all"))
        e.add_separator()
        e.add_command(label=t("select_all"), accelerator="Ctrl+A", command=self.select_all)
        e.add_command(label=t("clear_sel"), command=self.clear_selection)
        self.menu_items.append((t("m_edit"), e))
        # Proses
        pr = self.mk_menu(bar)
        pr.add_command(label=t("validate"), command=self.do_validate)
        pr.add_command(label=t("open_site"), command=self.open_site)
        pr.add_command(label=t("check_page"), command=self.check_page)
        pr.add_separator()
        pr.add_command(label=t("start"), command=self.start)
        pr.add_command(label=t("pause"), command=self.do_pause)
        pr.add_command(label=t("resume"), command=self.do_resume)
        pr.add_command(label=t("stop"), command=self.do_stop)
        pr.add_command(label=t("kill_bot"), command=self.kill_bots)
        pr.add_command(label=t("reset_chrome"), command=self.reset_chrome)
        self.menu_items.append((t("m_process"), pr))
        # Pengaturan
        s = self.mk_menu(bar)
        lm = self.mk_menu(s)
        self.v_lang = tk.StringVar(value=i18n.LANG)
        for code, name in i18n.LANGS:
            lm.add_radiobutton(label=name, variable=self.v_lang, value=code, command=self.change_lang)
        s.add_cascade(label=t("language"), menu=lm)
        tm = self.mk_menu(s)
        self.v_theme = tk.StringVar(value=self.theme)
        tm.add_radiobutton(label=t("theme_light"), variable=self.v_theme, value="light", command=self.change_theme)
        tm.add_radiobutton(label=t("theme_dark"), variable=self.v_theme, value="dark", command=self.change_theme)
        s.add_cascade(label=t("theme"), menu=tm)
        s.add_command(label=t("rs_menu"), command=lambda: ui_extra.reasons_dialog(self))
        s.add_command(label=t("rf_menu"), command=lambda: ui_resi.resi_dialog(self))
        s.add_command(label=t("jmsu_menu"), command=lambda: ui_extra.jms_url_dialog(self))
        s.add_command(label=t("reg_menu"), command=lambda: ui_extra.registry_dialog(self))
        s.add_command(label=t("lgl_menu"), command=lambda: ui_extra.login_log_dialog(self))
        s.add_command(label=t("jr_menu"), command=lambda: ui_extra.jms_refresh_dialog(self))
        s.add_command(label=t("pl_menu"), command=lambda: ui_pod_learn.pod_learn_dialog(self))
        s.add_command(label=t("speed_menu"), command=self.speed_dialog)
        self.v_keep = tk.BooleanVar(value=True)           # tidak ditampilkan; Tahan di latar belakang selalu aktif
        self.menu_items.append((t("m_settings"), s))
        self.settings_menu = s
        # Bantuan
        h = self.mk_menu(bar)
        self.help_menu = h
        h.add_command(label=t("update_menu_new") if self.update_info else t("check_update"),
                      command=lambda: self.check_update(manual=True))
        h.add_command(label=t("about"), command=self.about_dialog)
        h.add_command(label=t("dev_title"), command=self.developer_dialog)
        self.menu_items.append((t("m_help"), h))
        self.draw_menubar()

    def draw_menubar(self):
        """Baris menu atas buatan sendiri: gelap, huruf besar, seragam dengan sidebar."""
        bg = ui_b.SIDE_BG
        self.menubar = tk.Frame(self, bg=bg)
        self.menubar.pack(side="top", fill="x")
        for label, menu in self.menu_items:
            lb = tk.Label(self.menubar, text=label, bg=bg, fg=ui_b.SIDE_FG, padx=16, pady=8, cursor="hand2",
                          font=(self.font_family, 11))
            lb.pack(side="left")
            lb.bind("<Enter>", lambda e, w=lb: w.configure(bg=ui_b.SIDE_HOVER, fg="#ffffff"))
            lb.bind("<Leave>", lambda e, w=lb: w.configure(bg=bg, fg=ui_b.SIDE_FG))
            lb.bind("<ButtonRelease-1>", lambda e, w=lb, m=menu: self.open_menu(w, m))
        tk.Frame(self, bg="#2a2d35", height=1).pack(side="top", fill="x")

    def open_menu(self, widget, menu):
        try:
            menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            menu.grab_release()

    def popup_settings(self, widget):
        try:
            self.settings_menu.tk_popup(widget.winfo_rootx() + 20, widget.winfo_rooty() + widget.winfo_height())
        finally:
            self.settings_menu.grab_release()

    # ---------- tab ----------
    def tab_name(self, key):
        return t("tab_" + key)

    def banner(self, parent, key):
        """Judul halaman dengan garis warna bot di kiri, tombol ☰ (sembunyikan menu kiri) dan tombol sembunyikan
        kartu / tombol di kanan."""
        p = self.pal(key)
        fam = self.font_family
        row = tk.Frame(parent, bg=p["bg"])
        row.pack(fill="x", padx=14, pady=(10, 2))
        mk = lambda text, cmd: AnimButton(row, text, cmd, p, "normal", font=(fam, 10), bg=p["bg"])
        side = mk("☰", self.toggle_side)
        side.pack(side="left", padx=(0, 10))
        tk.Frame(row, bg=p["accent"], width=5).pack(side="left", fill="y")
        lb = tk.Label(row, text="  " + self.tab_name(key), anchor="w", bg=p["bg"], fg=p["fg"],
                      font=(fam, 17, "bold"))
        lb.pack(side="left", fill="x")
        if key in uitools.TABS:
            for name, text in (("btns", t("view_btns")), ("cards", t("view_cards"))):
                b = mk("▲ " + text, lambda n=name: self.toggle_view(n))
                b.pack(side="right", padx=(6, 0))
                self.view_btns.append((name, text, b))
        return lb

    def reg_hide(self, key, cards, btns, anchor):
        """Daftarkan bagian yang bisa disembunyikan di sebuah halaman bot (cards, btns = daftar widget)."""
        grp = {"cards": [], "btns": [], "anchor": anchor}
        for name, ws in (("cards", cards), ("btns", btns)):
            for w in ws:
                pk = dict(w.pack_info())
                pk.pop("in", None)
                grp[name].append((w, pk))
        self.view_groups[key] = grp

    def toggle_side(self):
        self.view["side"] = not self.view["side"]
        self.apply_view()
        self.save_cfg()

    def toggle_view(self, name):
        self.view[name] = not self.view[name]
        self.apply_view()
        self.save_cfg()

    def apply_view(self):
        try:
            if self.view["side"]:
                if not self.sidebar.winfo_manager():
                    self.sidebar.pack(side="left", fill="y", before=self.holder)
            else:
                self.sidebar.pack_forget()
        except Exception:
            pass
        for grp in self.view_groups.values():
            for name in ("cards", "btns"):
                for w, pk in grp[name]:
                    try:
                        w.pack_forget()
                    except Exception:
                        pass
            for name in ("cards", "btns"):
                if self.view[name]:
                    for w, pk in grp[name]:
                        try:
                            w.pack(before=grp["anchor"], **pk)
                        except Exception:
                            pass
        for name, text, b in self.view_btns:
            try:
                b.config(text=("▲ " if self.view[name] else "▼ ") + text)
            except Exception:
                pass

    def build_tabs(self):
        self.shell = tk.Frame(self, bg=uitools.PALETTES[self.theme]["bg"])
        self.shell.pack(fill="both", expand=True)
        self.sidebar, nav = ui_b.build_sidebar(self, self.shell, VERSION, self.font_family)
        self.tab_btns = {}
        icons = {"retur": "📝", "pod": "💬", "print": "🖨", "podretur": "⚡"}
        for key in uitools.TABS:
            b = ui_b.NavButton(nav, self.tab_name(key), lambda k=key: self.show_tab(k), self.pal(key),
                               key == self.tab, font=(self.font_family, 11, "bold"), icon=icons[key])
            b.pack(fill="x", pady=3)
            self.tab_btns[key] = b
        rep = ui_b.NavButton(nav, t("nav_report"), lambda: ui_extra.report_dialog(self), self.pal(), False,
                             font=(self.font_family, 11, "bold"), icon="📊")
        rep.pack(fill="x", pady=3)
        tut = ui_b.NavButton(nav, t("nav_tutorial"), lambda: self.show_tab("tutorial"), self.pal("tutorial"),
                             self.tab == "tutorial", font=(self.font_family, 11, "bold"), icon="📖")
        tut.pack(fill="x", pady=3)
        self.tab_btns["tutorial"] = tut
        self.holder = ttk.Frame(self.shell)
        self.holder.pack(side="left", fill="both", expand=True)
        self.pages = {k: ttk.Frame(self.holder) for k in uitools.TABS + ("tutorial",)}
        self.view_groups, self.view_btns = {}, []
        self.banner(self.pages["retur"], "retur")
        self.build_body(self.pages["retur"])
        self.banner(self.pages["pod"], "pod")
        self.pod_tab = ui_pod.PodTab(self, self.pages["pod"])
        self.banner(self.pages["print"], "print")
        self.print_tab = ui_print.PrintTab(self, self.pages["print"])
        self.banner(self.pages["podretur"], "podretur")
        self.menu4_tab = ui_menu4.Menu4Tab(self, self.pages["podretur"])
        self.banner(self.pages["tutorial"], "tutorial")
        self.tutorial = tutorial.TutorialPage(self, self.pages["tutorial"])
        self.apply_view()

    def build_soon(self, key):
        page = self.pages[key]
        self.banner(page, key)
        box = ttk.Frame(page, padding=40)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=t("tab_soon_title"), style="Title.TLabel").pack(anchor="w")
        ttk.Label(box, text=t("tab_%s_soon" % key), wraplength=640, justify="left",
                  style="Hint.TLabel").pack(anchor="w", pady=(10, 0))

    def show_tab(self, key):
        if key not in uitools.TABS and key != "tutorial":
            key = "retur"
        self.tab = key
        widgets_b.ComboB.close_all()              # dropdown yang terbuka ikut tertutup saat pindah menu
        if key in uitools.TABS:
            self.last_bot_tab = key
        for k, page in self.pages.items():
            page.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        for k, b in self.tab_btns.items():
            b.active = (k == key)
            b.configure()
        self.title("%s %s  -  %s" % (core.APP_NAME, VERSION, self.tab_name(key)))
        self.apply_theme()
        self.save_cfg()

    def build_body(self, parent):
        self.cards = ui_b.StatCards(parent, self.pal("retur"), (t("card_total"), t("card_ok"), t("card_bad"), t("card_wait")),
                                    self.font_family)
        self.cards.pack(fill="x", padx=10, pady=(6, 4))
        top = ui_b.Flow(parent, self.pal("retur"))
        top.pack(fill="x", padx=10, pady=(8, 4))
        self._hide_cards, self._hide_btns = [self.cards], [top]

        pal = self.pal("retur")

        def btn(text, cmd, style=None):
            kind = style if style in ("red", "green", "gray") else ("accent" if style else "normal")
            b = AnimButton(top, text, cmd, pal, kind, font=(self.font_family, 10))
            top.add(b)
            return b

        def sep():
            top.sep(pal["border"])

        btn(t("pick_excel"), self.pick_excel)
        btn(t("pick_folder_short"), self.pick_folder)
        btn(t("validate"), self.do_validate)
        sep()
        btn(t("open_site"), self.open_site, "red")
        sep()
        btn(t("start"), self.start, "Accent.TButton")
        btn(t("pause"), self.do_pause)
        btn(t("resume"), self.do_resume)
        btn(t("stop"), self.do_stop, "gray")
        btn(t("kill_bot"), self.kill_bots, "gray")
        btn(t("reset_chrome"), self.reset_chrome)
        btn(t("retry_btn"), self.retry_failed)
        sep()
        btn(t("rp_make"), self.export)

        info = ttk.Frame(parent, padding=(10, 2))
        info.pack(fill="x")
        self.reg_hide("retur", self._hide_cards, self._hide_btns, info)
        self.speed_cb = widgets_b.ComboB(info, self.pal("retur"), (self.font_family, 10), self.speed_labels(), width=16,
                                         bg=self.pal("retur")["bg"])
        self.speed_cb.current(SPEEDS.index(self.speed_key))
        self.speed_cb.bind("<<ComboboxSelected>>", self.on_speed_pick)
        self.speed_cb.pack(side="right")
        ttk.Label(info, text=t("speed")).pack(side="right", padx=(0, 6))
        self.float_toggle(info, "retur", "jms")
        AnimButton(info, t("man_btn"), self.manual_input, pal, "normal", font=(self.font_family, 10),
                   bg=pal["bg"]).pack(side="left", padx=(0, 8))
        pbox, self.lbl_path = ui_b.path_box(info, self.pal("retur"), self.font_family)
        pbox.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.lbl_sum = ttk.Label(parent, text="", padding=(10, 6))
        self.bar = ui_b.ProgressCard(parent, self.pal("retur"), self.font_family)
        self.bar.watch(lambda: self.running)
        self.bar.pack(fill="x", padx=10, pady=(4, 4))

        self.status = ttk.Label(parent, text="", anchor="w", padding=(6, 2), style="Hint.TLabel")
        self.status.pack(side="bottom", fill="x")
        self.lbl_sel = ttk.Label(parent, text="", style="Hint.TLabel", anchor="w", padding=(10, 2))
        self.lbl_sel.pack(side="bottom", fill="x")

        card = ui_b.RoundBox(parent, self.pal("retur")["field"], self.pal("retur")["bg"], radius=18, pad=10)
        card.pack(fill="both", expand=True, padx=10, pady=(2, 8))
        frame = card.inner
        self.tv = ttk.Treeview(frame, columns=COLS, show="headings", selectmode="extended")
        vsb = widgets_b.ScrollB(frame, self.tv.yview, self.pal("retur")["field"])
        self.tv.configure(yscrollcommand=vsb.set)
        for c, w in zip(COLS, COL_WIDTHS):
            self.tv.column(c, width=w, anchor="w")
            self.tv.heading(c, anchor="w")
        self.paint_headings()
        self.tv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.chips = ui_b.ChipLayer(self.tv, 3, self.font_family, lambda ev: self.on_press(ev))
        self.tv.bind("<Button-1>", self.on_press)
        self.tv.bind("<B1-Motion>", self.on_drag)
        self.tv.bind("<Button-3>", self.on_right_click)
        for seq in ("<Control-c>", "<Control-C>"):
            self.tv.bind(seq, lambda e: (self.copy_text("sel"), "break")[1])
        for seq in ("<Control-a>", "<Control-A>"):
            self.tv.bind(seq, lambda e: (self.select_all(), "break")[1])

        self.ctx = self.mk_menu(self)
        self.ctx.add_command(label=t("copy"), command=lambda: self.copy_text("sel"))
        self.ctx.add_command(label=t("copy_row"), command=lambda: self.copy_text("rows"))
        self.ctx.add_command(label=t("copy_col"), command=lambda: self.copy_text("cols"))
        self.ctx.add_command(label=t("copy_all"), command=lambda: self.copy_text("all"))
        self.ctx.add_separator()
        self.ctx.add_command(label=t("select_all"), command=self.select_all)

    # ---------- util UI ----------
    def log(self, msg):
        self.last_status = msg

        def _set():
            try:
                self.bar.set_text(msg)
                self.status.config(text=msg)
            except Exception:
                pass
        self.after(0, _set)

    def refresh_labels(self):
        src = t("man_label", len(self.manual_rows)) if self.manual_rows else (os.path.basename(self.excel) or "-")
        self.lbl_path.config(text=t("path_label", src, self.folder or "-"))

    def row_values(self, it):
        return (str(it["urut"]), it["awb"], it["reason"], tr_status(it["status"]), tr_note(it["note"]))

    def _update_counts(self):
        ok = bad = ready = 0
        for it in self.items:
            ok += it["status"] == BERHASIL
            bad += it["status"] in BAD or it["status"] == core.PERIKSA
            ready += it["status"] == BELUM
        self.lbl_sum.config(text=t("summary", len(self.items), ready, bad, ok))
        self.cards.set(len(self.items), ok, bad, ready)

    def refresh_table(self):
        self.tv.delete(*self.tv.get_children())
        for it in self.items:
            self.tv.insert("", "end", iid="r%d" % it["urut"], values=self.row_values(it))
        self._update_counts()
        self.paint_selection()

    def refresh_row(self, it):
        """Perbarui satu baris saja (cepat untuk ribuan AWB; posisi gulir dan pilihan sel tidak terganggu)."""
        iid = "r%d" % it["urut"]
        try:
            if not self.tv.exists(iid):
                return self.refresh_table()
            self.tv.item(iid, values=self.row_values(it))
        except Exception:
            return self.refresh_table()
        self._update_counts()

    def update_item(self, it, status, note):
        it["status"], it["note"] = status, note
        self.db.set(it["awb"], it["urut"], it["reason"], status, note)
        self.after(0, lambda: self.refresh_row(it))

    # ---------- pilihan sel & salin ----------
    def paint_headings(self, c1=None, c2=None):
        for i, (c, k) in enumerate(zip(COLS, COL_KEYS)):
            mark = "▸ " if (c1 is not None and c1 <= i <= c2) else ""
            self.tv.heading(c, text=mark + t(k))

    def paint_selection(self):
        kids = self.tv.get_children()
        rc = self.sel.rect(len(kids), len(COLS))
        try:
            self.tv.selection_remove(self.tv.selection())
        except Exception:
            pass
        if rc is None:
            self.paint_headings()
            self.lbl_sel.config(text="")
            return
        r1, r2, c1, c2 = rc
        self.tv.selection_set(list(kids[r1:r2 + 1]))
        self.paint_headings(c1, c2)
        self.lbl_sel.config(text=t("sel_hint", r2 - r1 + 1, c2 - c1 + 1))

    def _col_at(self, x):
        try:
            return int(str(self.tv.identify_column(x)).lstrip("#")) - 1
        except Exception:
            return None

    def _row_at(self, y):
        iid = self.tv.identify_row(y)
        return self.tv.index(iid) if iid else None

    def on_press(self, e):
        region = self.tv.identify_region(e.x, e.y)
        self._resizing = region == "separator"
        if self._resizing:
            return None  # biarkan pelebaran kolom bekerja
        self.tv.focus_set()
        shift = bool(e.state & 0x0001)
        n = len(self.tv.get_children())
        col = self._col_at(e.x)
        if region == "heading":
            if n and col is not None and 0 <= col < len(COLS):
                if shift:
                    self.sel.extend_cols(col, n)
                else:
                    self.sel.set_cols(col, n)
        else:
            row = self._row_at(e.y)
            if row is not None and col is not None and 0 <= col < len(COLS):
                if shift:
                    self.sel.extend(row, col)
                else:
                    self.sel.start(row, col)
            elif row is None:
                self.sel.clear()
        self.paint_selection()
        return "break"

    def on_drag(self, e):
        if getattr(self, "_resizing", False):
            return None  # sedang menggeser batas kolom
        row, col = self._row_at(e.y), self._col_at(e.x)
        if row is not None and col is not None and 0 <= col < len(COLS):
            self.sel.extend(row, col)
            self.paint_selection()
        return "break"

    def on_right_click(self, e):
        self.on_press(e)
        try:
            self.ctx.tk_popup(e.x_root, e.y_root)
        finally:
            self.ctx.grab_release()

    def select_all(self):
        n = len(self.tv.get_children())
        if n:
            self.sel.select_all(n, len(COLS))
            self.paint_selection()

    def clear_selection(self):
        self.sel.clear()
        self.paint_selection()

    def copy_text(self, mode="sel"):
        n = len(self.items)
        rc = self.sel.rect(n, len(COLS))
        header = None
        if mode == "all":
            rc, header = ((0, n - 1, 0, len(COLS) - 1) if n else None), [t(k) for k in COL_KEYS]
        elif rc is not None and mode == "rows":
            rc = (rc[0], rc[1], 0, len(COLS) - 1)
        elif rc is not None and mode == "cols":
            rc = (0, n - 1, rc[2], rc[3])
        if rc is None:
            self.log(t("copy_none"))
            return
        r1, r2, c1, c2 = rc
        rows = [self.row_values(it) for it in self.items[r1:r2 + 1]]
        self.clipboard_clear()
        self.clipboard_append(uitools.make_text(rows, c1, c2, header))
        self.update()  # agar isi papan klip tetap ada
        self.log(t("copied", r2 - r1 + 1, c2 - c1 + 1))

    # ---------- bahasa, tema, kecepatan ----------
    def change_lang(self):
        i18n.set_lang(self.v_lang.get())
        self.last_status = t("ready")
        self.save_cfg()
        self.build_all()

    def change_theme(self):
        self.theme = self.v_theme.get()
        self.save_cfg()
        self.build_all()

    def speed_labels(self):
        return [("★ " if k == self.speed_default else "") + t("sp_" + k) for k in SPEEDS]

    def on_speed_pick(self, _e=None):
        i = self.speed_cb.current()
        if 0 <= i < len(SPEEDS):
            self.speed_key = SPEEDS[i]

    def sync_speed_cb(self):
        try:
            self.speed_cb.configure(values=self.speed_labels())
            self.speed_cb.current(SPEEDS.index(self.speed_key))
        except Exception:
            pass

    def make_dialog(self, title):
        widgets_b.ComboB.close_all()              # popup dropdown tidak boleh tertinggal di bawah/atas dialog
        dlg = tk.Toplevel(self)
        dlg.title(title)
        about_dev.set_icon(dlg)
        dlg.configure(bg=self.pal()["bg"])
        dlg.transient(self)
        dlg.resizable(False, False)
        return dlg

    def center(self, dlg):
        try:
            dlg.update_idletasks()
            x = self.winfo_rootx() + max(0, (self.winfo_width() - dlg.winfo_width()) // 2)
            y = self.winfo_rooty() + max(0, (self.winfo_height() - dlg.winfo_height()) // 3)
            dlg.geometry("+%d+%d" % (x, y))
        except Exception:
            pass

    def speed_dialog(self):
        dlg = self.make_dialog(t("speed_title"))
        pal, fam = self.pal(), self.font_family
        body = tk.Frame(dlg, bg=pal["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(body, text=t("speed_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 11), wraplength=420,
                 justify="left").pack(anchor="w", pady=(0, 10))
        cur = tk.StringVar(value=self.speed_key)
        stars = {}

        def draw():
            for k, b in stars.items():
                b.config(text="★" if k == self.speed_default else "☆")

        def pick(k):
            self.speed_key = k
            self.sync_speed_cb()

        def make_default(k):
            self.speed_default = k
            self.save_cfg()
            draw()
            self.sync_speed_cb()

        for k in SPEEDS:
            row = tk.Frame(body, bg=pal["bg"])
            row.pack(fill="x", pady=2)
            widgets_b.radio(row, pal, (fam, 11), t("sp_" + k), cur, k, lambda k=k: pick(k)).pack(side="left")
            b = AnimButton(row, "☆", lambda k=k: make_default(k), pal, "normal", font=(fam, 12))
            b.pack(side="right")
            stars[k] = b
        draw()
        tk.Label(body, text=t("star_note"), bg=pal["bg"], fg=pal["sub"], font=(fam, 10)).pack(anchor="w", pady=(10, 0))
        AnimButton(body, t("close"), dlg.destroy, pal, "accent", font=(fam, 10)).pack(anchor="e", pady=(14, 0))
        self.center(dlg)

    # ---------- Tentang Aplikasi ----------
    def about_dialog(self):
        about_dev.about_dialog(self, VERSION)

    def developer_dialog(self):
        about_dev.developer_dialog(self)

    def about_edit_dialog(self):
        info = self.load_about()
        dlg = self.make_dialog(t("about_edit"))
        body = ttk.Frame(dlg, padding=18)
        body.pack(fill="both", expand=True)
        vars_ = {}
        p = self.pal()
        r = 0
        for key in ABOUT_FIELDS:
            ttk.Label(body, text=t(key) + ":").grid(row=r, column=0, sticky="nw", padx=(0, 10), pady=4)
            if key == "notes":
                w = tk.Text(body, width=44, height=4, wrap="word", bg=p["field"], fg=p["fg"],
                            insertbackground=p["fg"], relief="flat", highlightthickness=1,
                            highlightbackground=p["border"], font=(self.font_family, 10))
                w.insert("1.0", str(info.get(key, "")))
                vars_[key] = w
            else:
                v = tk.StringVar(value=str(info.get(key, "")))
                w = ttk.Entry(body, textvariable=v, width=46)
                vars_[key] = v
            w.grid(row=r, column=1, sticky="w", pady=4)
            r += 1

        def save():
            data = {}
            for key, w in vars_.items():
                data[key] = w.get("1.0", "end").strip() if key == "notes" else w.get().strip()
            try:
                json.dump(data, open(ABOUT_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            except Exception as ex:
                self.on_error(t("err_title"), ex)
                return
            dlg.destroy()
            self.log(t("saved_about"))
            self.about_dialog()

        bt = ttk.Frame(body)
        bt.grid(row=r, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(bt, text=t("cancel"), command=dlg.destroy).pack(side="right")
        ttk.Button(bt, text=t("save"), style="Accent.TButton", command=save).pack(side="right", padx=6)
        self.center(dlg)

    # ---------- update aplikasi ----------
    def check_update(self, manual=True):
        if not updater.valid_repo(self.update_repo):
            if manual:
                messagebox.showinfo(t("check_update"), t("up_no_repo"))
            return
        if manual:
            self.log(t("up_checking"))

        def job():
            try:
                info = updater.fetch_latest(self.update_repo)
                err = None
            except Exception as ex:
                info, err = None, str(ex)
            self.after(0, lambda: self.after_check(info, err, manual))
        threading.Thread(target=job, daemon=True).start()

    def after_check(self, info, err, manual):
        if err:
            if manual:
                messagebox.showerror(t("check_update"), t("up_fail", err))
            return
        newer = updater.is_newer(info["tag"], VERSION)
        self.update_info = info if newer else None
        try:
            self.help_menu.entryconfig(0, label=t("update_menu_new") if newer else t("check_update"))
        except Exception:
            pass
        if not newer:
            if manual:
                messagebox.showinfo(t("check_update"), t("up_to_date", VERSION))
            return
        self.log(t("up_avail_status", info["tag"]))
        if manual:
            self.update_dialog(info)

    def update_dialog(self, info):
        dlg = self.make_dialog(t("check_update"))
        pal, fam = self.pal(), self.font_family
        body = tk.Frame(dlg, bg=pal["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(body, text=t("up_new", info["tag"], VERSION), bg=pal["bg"], fg=pal["fg"], font=(fam, 15, "bold"),
                 wraplength=480, justify="left").pack(anchor="w")
        notes = (info.get("notes") or "").strip()
        if notes:
            tk.Label(body, text=t("up_notes"), bg=pal["bg"], fg=pal["sub"], font=(fam, 10)).pack(anchor="w", pady=(12, 2))
            tk.Label(body, text=notes[:900], bg=pal["bg"], fg=pal["fg"], font=(fam, 10), wraplength=480,
                     justify="left").pack(anchor="w")
        pb = ui_b.ProgressCard(body, pal, fam)
        pb.config(maximum=100, value=0)
        bt = tk.Frame(body, bg=pal["bg"])
        bt.pack(fill="x", pady=(18, 0))
        state = {"busy": False}

        def go():
            if self.any_busy():
                if not messagebox.askyesno(t("check_update"), t("up_busy_ask")):
                    return
                self.kill_bots_quiet()
            if not updater.is_frozen():
                messagebox.showinfo(t("check_update"), t("up_dev_mode"))
                return webbrowser.open(info.get("page") or "https://github.com/" + self.update_repo)
            if not info.get("asset_url"):
                return messagebox.showwarning(t("check_update"), t("up_no_asset"))
            if not info.get("sha256"):
                messagebox.showwarning(t("check_update"), t("up_no_sha"))
                return webbrowser.open(info.get("page") or "https://github.com/" + self.update_repo)
            state["busy"] = True
            b_ok.set_enabled(False)
            pb.pack(fill="x", pady=(14, 0), before=bt)
            dest = os.path.join(core.DATA_DIR, "update", "JT_Retur_baru.exe")

            def prog(done, total):
                pct = int(done * 100 / total) if total else 0
                self.after(0, lambda: (pb.config(value=pct), pb.set_text(t("up_downloading", pct))))

            def work():
                try:
                    updater.download(info["asset_url"], dest, prog, info.get("sha256", ""), require_sha256=True)
                    self.after(0, lambda: finish(dest, None))
                except Exception as ex:
                    msg = str(ex)
                    self.after(0, lambda: finish(None, msg))
            threading.Thread(target=work, daemon=True).start()

        def finish(path, err):
            state["busy"] = False
            if err:
                b_ok.set_enabled(True)
                return messagebox.showerror(t("check_update"), t("up_dl_fail", err))
            if messagebox.askyesno(t("check_update"), t("up_done_confirm")):
                try:
                    if self.worker:  # tutup Chrome aplikasi dulu agar profil tidak terkunci
                        ev = threading.Event()

                        def _close():
                            try:
                                self.worker.close_browser()
                            finally:
                                ev.set()
                        self.worker.submit(_close)
                        ev.wait(8)
                    updater.install_and_restart(path, core.DATA_DIR)
                except Exception as ex:
                    return self.on_error(t("err_title"), ex)
                self.destroy()
                os._exit(0)  # pastikan tidak ada thread yang menahan file EXE
            else:
                b_ok.set_enabled(True)

        ok_label = t("up_install") if updater.is_frozen() else t("up_open_page")
        b_ok = AnimButton(bt, ok_label, go, pal, "accent", font=(fam, 10))
        b_ok.pack(side="right")
        AnimButton(bt, t("up_later"), dlg.destroy, pal, "normal", font=(fam, 10)).pack(side="right", padx=8)
        self.center(dlg)

    def update_settings_dialog(self):
        dlg = self.make_dialog(t("update_settings"))
        pal, fam = self.pal(), self.font_family
        body = tk.Frame(dlg, bg=pal["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(body, text=t("update_repo"), bg=pal["bg"], fg=pal["fg"], font=(fam, 11, "bold")).pack(anchor="w")
        v_repo = tk.StringVar(value=self.update_repo)
        box, _en = widgets_b.entry_b(body, pal, (fam, 11), v_repo, width=46)
        box.pack(fill="x", pady=(6, 4))
        tk.Label(body, text=t("update_repo_hint"), bg=pal["bg"], fg=pal["sub"], font=(fam, 10), wraplength=440,
                 justify="left").pack(anchor="w")
        v_auto = tk.BooleanVar(value=self.update_auto)
        widgets_b.check(body, pal, (fam, 11), t("update_auto"), v_auto).pack(anchor="w", pady=(12, 0))

        def save():
            repo = v_repo.get().strip()
            if repo and not updater.valid_repo(repo):
                return messagebox.showwarning(t("update_settings"), t("up_bad_repo"))
            self.update_repo, self.update_auto = repo, bool(v_auto.get())
            self.save_cfg()
            dlg.destroy()
            self.log(t("up_saved"))

        bt = tk.Frame(body, bg=pal["bg"])
        bt.pack(fill="x", pady=(18, 0))
        AnimButton(bt, t("save"), save, pal, "accent", font=(fam, 10)).pack(side="right")
        AnimButton(bt, t("cancel"), dlg.destroy, pal, "normal", font=(fam, 10)).pack(side="right", padx=8)
        self.center(dlg)

    # ---------- tombol ----------
    def open_data(self):
        try:
            os.startfile(core.DATA_DIR)
        except Exception as ex:
            self.on_error(t("err_title"), ex)

    def pick_excel(self):
        p = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx *.xlsm")])
        if p:
            self.excel = p
            self.manual_rows = None            # Excel yang baru dipilih menggantikan daftar manual
            self.save_cfg()
            self.refresh_labels()

    def manual_input(self):
        import ui_manual_old
        ui_manual_old.open_manual(self, "retur", self._manual_ok, with_reason=True)

    def _manual_ok(self, rows):
        self.manual_rows, self.excel = rows, ""
        self.save_cfg()
        self.refresh_labels()
        self.log(t("man_ok", len(rows)))
        self.do_validate()

    def pick_folder(self):
        p = filedialog.askdirectory(initialdir=self.folder or None)
        if p:
            self.folder = p
            self.save_cfg()
            self.refresh_labels()

    def do_validate(self):
        if not self.excel and not self.manual_rows:
            return messagebox.showwarning(t("excel_title"), t("warn_pick_excel"))
        if not self.manual_rows and not os.path.isfile(self.excel):
            return messagebox.showwarning(t("excel_title"), t("err_excel_missing", self.excel))
        try:
            rows = self.manual_rows or core.read_excel(self.excel)
        except Exception as e:
            return messagebox.showerror(t("excel_title"), t("err_excel_read", e))
        if not rows:
            return messagebox.showwarning(t("excel_title"), t("warn_no_rows"))
        try:
            self.items = core.validate(rows, self.folder, self.db)
            try:                                              # registry bersama: sudah didaftarkan komputer lain? (tanpa klaim)
                nreg = registry.precheck_items(self.items, self.db, t("reg_note_done"))
            except Exception:
                nreg = 0
            if nreg:
                self.log(t("reg_validate_done", nreg))
            self.sel.clear()
            self.refresh_table()
        except Exception as e:
            self.on_error(t("validate_fail"), e)
            return
        n_ok = sum(1 for i in self.items if i["status"] == BELUM)
        n_bad = sum(1 for i in self.items if i["status"] in BAD)
        self.log(t("validate_done", len(self.items), n_ok, n_bad))

    def on_error(self, title, exc):
        """Tampilkan kesalahan dan simpan rinciannya di error.log (folder data)."""
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        try:
            with open(os.path.join(core.DATA_DIR, "error.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(title) + "\n" + detail + "\n")
        except Exception:
            pass
        messagebox.showerror(title, t("err_detail", type(exc).__name__, exc))

    def report_callback_exception(self, exc, val, tb):
        # Semua kesalahan tombol juga terlihat, tidak diam-diam.
        if val is not None:
            val.__traceback__ = tb
            self.on_error(t("err_title"), val)

    def need_worker(self):
        if not self.worker:
            messagebox.showerror("Playwright", t("pw_missing", AUTO_ERR))
            return False
        return True

    def open_site(self):
        if not self.need_worker():
            return

        def job():
            try:
                self.log(self.worker.open_site())
            except Exception as e:
                msg = str(e)
                self.after(0, lambda m=msg: messagebox.showerror(t("browser_title"), m))
        self.worker.submit(job)

    def check_page(self):
        if not self.need_worker():
            return

        def job():
            try:
                r = self.worker.diagnose()
                txt = "  |  ".join("%s: %s" % kv for kv in r.items())
                self.log(t("diag") + txt)
            except Exception as e:
                self.log(t("diag_fail", e))
        self.worker.submit(job)

    def do_pause(self):
        self.pause.set()
        self.log(t("paused"))

    def do_stop(self):
        """Berhenti setelah AWB yang sedang dikerjakan selesai (juga membatalkan Jeda)."""
        self.stop.set()
        self.pause.clear()
        self.log(t("stop_req"))

    def kill_bots_quiet(self):
        self.stop.set()
        self.pause.clear()
        self.pod_state["stop"].set()
        self.print_state["stop"].set()
        self.m4_state["stop"].set()
        self._kill_m4_run(False)

    def _kill_m4_run(self, queue_cleared):
        """Hentikan juga proses dari folder foto (Menu 4, Proses) bila sedang berjalan."""
        self.m4_state["pstop"].set()
        self.m4_state["ppause"].clear()
        rc = self.m4_state.get("rctl")
        if rc is not None:
            try:
                rc.on_kill(queue_cleared)
            except Exception:
                pass

    def speed_factor(self):
        return SPEED_FACTOR.get(self.speed_key, 1.0)

    def full_auto_running(self):
        """Mode Full Otomatis (Menu 4) sedang berjalan? Memakai Chrome JMS dan Chrome WhatsApp sekaligus."""
        a = self.m4_state.get("actl")
        return bool(a is not None and a.running)

    def _pod_learn_backup(self):
        try:
            s = pod_learn.get()
            if s is not None and s.enabled():
                s.backup_if_due()
        except Exception:
            pass

    def _login_idle(self):
        w = self.worker
        try:
            return bool(w and getattr(w, "ctx", None) and not self.any_busy() and w.q.empty() and not w.busy)
        except Exception:
            return False

    def _login_probe(self):
        """Dijalankan di utas pekerja Chrome JMS (Playwright harus dipakai dari utas itu). Hanya membaca keadaan halaman."""
        w = self.worker
        box, ev = {}, threading.Event()

        def job():
            try:
                box["r"] = w.login_state() if w.browser_alive() else "none"
            except Exception:
                box["r"] = "none"
            ev.set()
        w.submit(job)
        ev.wait(20)
        return box.get("r", "none")

    def any_busy(self):
        pod = self.pod_state.get("thread")
        m4 = self.m4_state.get("thread")
        return bool(self.running or (pod and pod.is_alive()) or self.print_state.get("busy") or (m4 and m4.is_alive())
                    or self.full_auto_running())

    # ---------- Mode Tahan Latar / Jendela Mengambang ----------
    def toggle_keep(self):
        self.keep_bg = bool(self.v_keep.get())
        keepalive.VISIBLE_ON = self.keep_bg
        self.save_cfg()
        self.log(t("keep_bg_on") if self.keep_bg else t("keep_bg_off"))

    def _bg_tick(self):
        try:
            self.guard.update(bool(self.keep_bg and self.any_busy()))
        except Exception:
            pass
        self.after(5000, self._bg_tick)

    def float_toggle(self, parent, palkey, which, side="right"):
        """Satu tombol: Jendela Mengambang <-> Jendela Normal (diletakkan di baris Kecepatan agar tabel tidak terdesak)."""
        pal = self.pal(palkey)
        st = {"on": False}

        def go():
            st["on"] = not st["on"]
            b._text = t("fl_off") if st["on"] else t("fl_on")
            b._draw()
            self.float_chrome(which, st["on"])
        b = AnimButton(parent, t("fl_on"), go, pal, "normal", font=(self.font_family, 10), bg=pal["bg"])
        b.pack(side=side, padx=(0, 10))
        return b

    def float_chrome(self, which, on):
        hint = core.PROFILE_DIR if which == "jms" else os.path.join(core.DATA_DIR, "chrome-wa")

        def job():
            n = keepalive.float_windows(hint, on)
            self.log(t("fl_done_on" if on else "fl_done_off") if n else t("fl_none"))
        threading.Thread(target=job, daemon=True).start()

    def reset_chrome(self):
        """Atur Ulang Chrome: hentikan bot, buang antrean, akhiri Chrome aplikasi yang macet/tertinggal."""
        if not self.need_worker():
            return
        if not messagebox.askyesno(t("reset_chrome"), t("reset_chrome_ask")):
            return
        self.kill_bots_quiet()
        self.worker.clear_queue()

        def job():
            n = automation.kill_app_chrome()
            self.worker.clear_queue()
            self.worker.submit(self.worker._stop_pw)
            self.log(t("reset_chrome_done", n))
            self.after(0, lambda: messagebox.showinfo(t("reset_chrome"), t("reset_chrome_done", n)))
        threading.Thread(target=job, daemon=True).start()

    def kill_bots(self):
        """Matikan semua bot: perintah berhenti ke Registrasi, Download POD, dan Print."""
        if self.worker:
            self.worker.clear_queue()
        self.stop.set()
        self.pause.clear()
        self.pod_state["stop"].set()
        self.print_state["stop"].set()
        self.m4_state["stop"].set()
        self._kill_m4_run(True)
        self.log(t("kill_done"))
        try:
            messagebox.showinfo(t("kill_bot"), t("kill_done"))
        except Exception:
            pass

    def do_resume(self):
        self.pause.clear()
        self.log(t("resumed"))

    RETRY = (core.GAGAL, core.PERIKSA, core.TIDAK_BISA)

    def retry_failed(self):
        if self.running:
            return messagebox.showinfo(t("process_title"), t("pod_running"))
        counts = retry_ui.count_failed(self.items, self.RETRY)
        if not counts:
            return messagebox.showinfo(t("process_title"), t("retry_none"))
        sel = retry_ui.choose_statuses(self, counts)
        if not sel:
            return
        if core.PERIKSA in sel and not messagebox.askyesno(t("retry_title"), t("retry_periksa_warn")):
            return
        self.only_awb = {i["awb"] for i in self.items if i["status"] in sel}
        for i in self.items:
            if i["awb"] in self.only_awb:
                i["status"], i["note"] = BELUM, ""
                self.db.set(i["awb"], i["urut"], i["reason"], BELUM, "")
        self.refresh_table()
        self.start()

    def start(self):
        if not self.need_worker():
            return
        if self.running:                                  # jalur JMS dipegang bot lain: beri tahu, jangan diam saja
            messagebox.showinfo(t("process_title"), t("m4a_busy_other") if self.full_auto_running() else t("lane_busy_reg"))
            return
        if self.print_state.get("busy"):
            messagebox.showinfo(t("process_title"), t("lane_busy_print"))
            return
        if not self.items:
            self.do_validate()
        todo = [i for i in self.items if i["status"] == BELUM]
        only = getattr(self, "only_awb", None)
        if only:
            todo = [i for i in todo if i["awb"] in only]
        self.only_awb = None
        if not todo:
            return messagebox.showinfo(t("process_title"), t("no_todo"))
        n = len(todo)
        if not messagebox.askyesno(t("ask_confirm_title"), t("ask_confirm", n)):
            return
        self.running = True
        self.stop.clear()
        self.pause.clear()
        self.bar.config(maximum=n, value=0)
        self.worker.submit(lambda: self.run_batch(todo[:n]))

    def _net_note(self, note):
        """Bila internet terputus saat AWB ini diproses: tunggu pemulihan (maks. 5 menit), jangan kirim ulang,
        dan beri keterangan jelas supaya pengguna memeriksa status AWB di JMS sebelum mengulang."""
        try:
            if self.worker.online():
                return note
            self.log(t("net_lost_wait"))
            back = self.worker.wait_online(self.log)
        except Exception:
            return note
        return note + " | " + (t("net_back_check") if back else t("net_lost_check"))

    def run_batch(self, todo):
        factor = SPEED_FACTOR.get(self.speed_key, 1.0)
        gate = registry.Gate(claim=True)
        try:
            try:
                n0 = self.worker.settle_popups(3.0)
                if n0:
                    self.log(t("popup_before", n0))
            except Exception:
                pass
            for k, it in enumerate(todo, 1):
                while self.pause.is_set() and not self.stop.is_set():
                    time.sleep(0.5)
                if self.stop.is_set():
                    self.log(t("stop_done"))
                    break
                _sp = getattr(self.worker, "safe_point", None)
                blk = _sp(self.stop.is_set) if _sp else None        # penyegaran JMS berkala (bila diminta) di antara dua resi
                if blk:
                    self.log(blk)
                    break
                sk = gate.screen(it, todo[k:], self.db, t)           # registry bersama + status lokal, SEBELUM menyentuh JMS
                if sk is not None:
                    self.after(0, lambda i=it: self.refresh_row(i))
                    if sk[2]:
                        self.log(t(sk[2], it["awb"]))
                    self.after(0, lambda v=k: self.bar.config(value=v))
                    continue
                self.log(t("processing", it["awb"], k, len(todo)))
                if not self.worker.online() and not self.worker.wait_online(self.log):
                    self.log(t("offline_stop"))
                    break
                try:
                    st, note, el = self.worker.process_awb(it, factor, self.log)
                    if st == core.UNGGAH_ULANG:          # menu lama tidak punya antrean ulang: tetap berhenti untuk diperiksa
                        st = core.PERIKSA
                    if self.speed_key == "auto":
                        factor = max(0.4, min(2.0, el / 1.5))
                except automation.PopupBlocked as e:
                    self.log(str(e))  # AWB belum disentuh: statusnya tidak diubah
                    self.after(0, lambda m=str(e): messagebox.showwarning(t("process_title"), m))
                    break
                except automation.StopRun as e:
                    self.update_item(it, core.PERIKSA, self._net_note(str(e)))
                    self.log(str(e))
                    break
                except Exception as e:
                    st, note = (core.PERIKSA, self._net_note("Error: %s" % str(e).splitlines()[0]))
                    self.update_item(it, st, note)
                    self.log(t("stopped_err", note))
                    break
                if st == core.PERIKSA:
                    note = self._net_note(note)
                self.update_item(it, st, note)
                self.after(0, lambda v=k: self.bar.config(value=v))
                if st == core.PERIKSA:
                    self.log(t("needs_check", it["awb"], note))
                    break
        finally:
            try:
                gate.release_unused(self.db)                # lepas klaim resi yang tidak jadi dikerjakan
            except Exception:
                pass
            self.running = False
            self.log(t("batch_done"))

    def export(self):
        ui_extra.report_dialog(self)


def _selftest_vision(outfile):
    """Uji paket tanpa tampilan: pembaca foto (OpenCV + Tesseract) di dalam .exe. Hasil ditulis ke berkas."""
    import podvision
    try:
        ok, rep = podvision.selftest()
    except Exception as e:
        ok, rep = False, ["%s: %s" % (type(e).__name__, e)]
    with open(outfile, "w", encoding="utf-8") as fh:
        fh.write("\n".join(rep) + "\nHASIL: %s\n" % ("LOLOS" if ok else "GAGAL"))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest-vision":
        sys.exit(_selftest_vision(sys.argv[2]))
    App().mainloop()
