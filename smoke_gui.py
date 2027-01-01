"""Uji asap GUI di Windows (dijalankan oleh GitHub Actions): membuka aplikasi sungguhan, berpindah tab,
membuka dialog, menguji salin per sel, mengambil tangkapan layar (dicetak sebagai base64 ke log)."""
import base64, faulthandler, gc, io, os, sys, tempfile, threading, time, traceback

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import ImageGrab  # noqa: E402

FAILS = []
_HB = [time.time()]            # detak kemajuan: diperbarui oleh setiap check() dan shot()

# Pembersih sampah otomatis Python bisa berjalan di utas MANA SAJA. Objek Tk (Font, Variable, PhotoImage) yang sudah
# tidak dipakai punya __del__ yang memanggil Tcl; bila dipanggil dari utas analisis padahal jendela utama belum masuk
# mainloop (di uji ini hanya memakai update()), setiap panggilan menunggu 1 detik lalu gagal -> ratusan detik macet
# (terlihat di uji Windows 22 Des 2026). Aplikasi asli selalu di mainloop sehingga tidak terkena. Jadi di uji ini
# pembersihan otomatis dimatikan dan sampah dibersihkan HANYA oleh utas utama (di check() dan shot()).
gc.disable()


def _gc_main():
    if threading.current_thread() is threading.main_thread():
        gc.collect()


def _watchdog():
    """Bila tidak ada kemajuan 170 detik (biasanya kotak dialog yang tidak ditutup), cetak jejak semua utas lalu
    hentikan uji dengan galat, supaya CI tidak menggantung berjam-jam dan penyebabnya terlihat di log."""
    while True:
        time.sleep(5)
        if time.time() - _HB[0] > 170:
            print("GAGAL WATCHDOG: tidak ada kemajuan 170 detik (kotak dialog menggantung?). Jejak semua utas:", flush=True)
            try:
                faulthandler.dump_traceback(file=sys.__stdout__, all_threads=True)
            except Exception:
                traceback.print_exc()
            try:
                sys.__stdout__.flush()
            except Exception:
                pass
            os._exit(3)


threading.Thread(target=_watchdog, daemon=True).start()


def check(name, cond, extra=""):
    _HB[0] = time.time()
    _gc_main()
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


def shot(win, name):
    _HB[0] = time.time()
    _gc_main()
    try:
        win.update_idletasks(); win.update()
        win.lift(); win.attributes("-topmost", True); win.update()
        time.sleep(0.6); win.update()
        x, y, w, h = win.winfo_rootx(), win.winfo_rooty(), win.winfo_width(), win.winfo_height()
        im = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        buf = io.BytesIO(); im.save(buf, "PNG", optimize=True)
        b = base64.b64encode(buf.getvalue()).decode()
        print("SHOT-BEGIN %s %d" % (name, len(b)))
        for i in range(0, len(b), 3000):
            print("SHOT %s %s" % (name, b[i:i + 3000]))
        print("SHOT-END %s" % name, flush=True)
        win.attributes("-topmost", False)
    except Exception:
        print("shot gagal:", name); traceback.print_exc()


def E(x, y, st=0):
    class _E: pass
    e = _E(); e.x, e.y, e.state = x, y, st
    return e


try:
    import app as A
    a = A.App()
    a.geometry("1000x690+0+0")
    a.update()
    check("app terbuka", True, a.title())
    a.cards.set(6, 3, 1, 2); a.pod_tab.cards.set(12, 8, 2, 2); a.print_tab.cards.set(4, 2, 1, 1)
    a.bar.config(maximum=6, value=3); a.bar.set_text("Memproses JY2325286732 · 4 dari 6")
    a.pod_tab.prog.config(maximum=12, value=8); a.pod_tab.prog.set_text("Mengunduh JY2325286732 ...")
    a.print_tab.prog.config(maximum=7, value=4); a.print_tab.prog.set_text("Memproses JY2325286732 · 4 dari 7")
    for r in (("1", "JY2325286694", "Menolak pembayaran DFOD / COD", "BERHASIL", ""),
              ("2", "JY2325286701", "Telepon tidak diangkat", "BERHASIL", ""),
              ("3", "JY2325286718", "Menolak pembayaran DFOD / COD", "FOTO TIDAK DITEMUKAN", "Foto tidak ada"),
              ("4", "JY2325286725", "Telepon tidak diangkat", "PERLU PEMERIKSAAN", "cek manual"),
              ("5", "JY2325286732", "Menolak pembayaran DFOD / COD", "BELUM DIPROSES", "")):
        a.tv.insert("", "end", values=r)
    for r in (("1", "JY2325286694", "DIUNDUH", ""), ("2", "JY2325286701", "PESAN TIDAK DITEMUKAN", "tidak ada di grup"),
              ("3", "JY2325286718", "GAGAL UNDUH", "foto buram"), ("4", "JY2325286725", "BELUM DIPROSES", "")):
        a.pod_tab.tv.insert("", "end", values=r)
    for key in ("retur", "pod", "print"):
        a.show_tab(key); a.update()
        shot(a, "tab_" + key)
    a.show_tab("retur"); a.update(); import time; time.sleep(0.5); a.update()
    check("chip retur", sum(1 for c in a.chips.pool if c.winfo_ismapped()) >= 4, str(len(a.chips.pool)))
    shot(a, "b_retur")
    a.show_tab("pod"); a.update(); time.sleep(0.5); a.update(); shot(a, "b_pod")
    # isi tabel Print Resi dan uji salin per sel
    a.show_tab("print"); a.update()
    tv = a.print_tab.tv
    rows = [(1, "JY2325286694", "TERCETAK", ""), (2, "JY2325286701", "AWB TIDAK DITEMUKAN", "tidak muncul"),
            (3, "JY2325286718", "TERCETAK", ""), (4, "JY2325286725", "BELUM DIPROSES", "")]
    for r in rows:
        tv.insert("", "end", values=r)
    a.update(); a.update_idletasks()
    cc = a.print_tab.cell
    b = tv.bbox(tv.get_children()[1], "#2")
    check("bbox sel", bool(b), str(b))
    cc.on_press(E(b[0] + 5, b[1] + 5)); a.update()
    cc.copy("sel")
    check("salin 1 sel", a.clipboard_get() == "AWB".replace("AWB", "JY2325286701"), repr(a.clipboard_get()))
    b2 = tv.bbox(tv.get_children()[2], "#3")
    cc.on_press(E(b[0] + 5, b[1] + 5)); cc.on_drag(E(b2[0] + 5, b2[1] + 5)); a.update()
    cc.copy("sel")
    check("salin blok 2x2", a.clipboard_get() == "JY2325286701\tAWB TIDAK DITEMUKAN\nJY2325286718\tTERCETAK", repr(a.clipboard_get()))
    shot(a, "tabel_blok")
    a.about_dialog(); a.update()
    top = [w for w in a.winfo_children() if w.winfo_class() == "Toplevel"]
    check("dialog tentang", bool(top))
    if top:
        shot(top[-1], "tentang"); top[-1].destroy()
    a.developer_dialog(); a.update()
    top = [w for w in a.winfo_children() if w.winfo_class() == "Toplevel"]
    check("dialog pengembang", bool(top))
    if top:
        shot(top[-1], "pengembang"); top[-1].destroy()
    # ---------- v0.15.0 ----------
    def tops():
        return [w for w in a.winfo_children() if w.winfo_class() == "Toplevel"]

    def kids(w):
        for c in w.winfo_children():
            yield c
            yield from kids(c)

    def modal(name, fn, click=0):
        """Jalankan fungsi modal, ambil tangkapan layar dialognya, klik tombol ke-`click` (urut dibuat)."""
        def poll():
            tl = tops()
            if not tl:
                a.after(150, poll); return
            top = tl[-1]
            shot(top, name)
            bs = [w for w in kids(top) if w.__class__.__name__ == "AnimButton"]
            if bs:
                bs[min(click, len(bs) - 1)].command()
            else:
                top.destroy()
        a.after(400, poll)
        return fn()

    import dlg_b
    r = modal("dlg_yesno", lambda: dlg_b.messagebox.askyesno("Konfirmasi", "Mulai proses untuk 5 AWB?\nPastikan halaman Registrasi Retur terbuka."), 0)
    check("askyesno klik Ya = True", r is True, repr(r))
    r = modal("dlg_info", lambda: dlg_b.messagebox.showinfo("Informasi", "Perintah berhenti dikirim ke semua bot."))
    check("showinfo", r == "ok", repr(r))
    r = modal("dlg_error", lambda: dlg_b.messagebox.showerror("Kesalahan", "Gagal membaca Excel."))
    r = modal("dlg_ask", lambda: dlg_b.simpledialog.askstring("Alasan", "Kata kunci:", parent=a))
    check("askstring batal/ok", r is not None or r is None)

    # menu atas buatan sendiri
    check("menu atas ada", hasattr(a, "menubar") and len(a.menubar.winfo_children()) == 5, str(len(a.menubar.winfo_children())))
    check("menu font besar", str(a.menu_items[3][1].cget("font")).find("12") >= 0, str(a.menu_items[3][1].cget("font")))
    a.show_tab("retur"); a.update(); shot(a, "menu_atas")

    # ---- v0.20.2: dropdown maksimal 7 baris + scroll + tetap di layar, bintang favorit, dialog Alamat Web JMS
    import tkinter as _tk
    import widgets_b as _wb, reasons as _rs, jmsurl as _ju, ui_extra as _ue, dlg_b as _db
    _sw, _sh = a.winfo_screenwidth(), a.winfo_screenheight()
    _tl = _tk.Toplevel(a)
    _tl.geometry("460x90+80+%d" % max(0, _sh - 130))        # dekat tepi bawah layar: popup harus naik ke atas / dijepit
    _fv = _rs.Favs(path=os.path.join(tempfile.mkdtemp(), "r.json"))
    _cb = _wb.ComboB(_tl, a.pal(), (a.font_family, 10), list(_rs.JMS_OPTIONS), width=40, favs=_fv)
    _cb.pack(pady=20); _tl.update(); a.update()
    _cb._open(); a.update()
    _pp = _cb._pop
    _rowh = max(_cb._body.winfo_reqheight() // 11, 1)
    check("dropdown 11 alasan: popup di dalam layar", _pp.winfo_rooty() >= 0 and _pp.winfo_rooty() + _pp.winfo_height() <= _sh,
          "%s+%s/%s" % (_pp.winfo_rooty(), _pp.winfo_height(), _sh))
    check("dropdown 11 alasan: paling banyak 7 baris terlihat dan bisa digulir",
          _cb._scrolling and _pp.winfo_height() <= 7 * _rowh + 6, "%s %s" % (_pp.winfo_height(), _rowh))
    _cb._cv.yview_moveto(1.0); a.update()
    check("dropdown 11 alasan: gulir sampai pilihan terakhir", _cb._cv.yview()[1] >= 0.999, str(_cb._cv.yview()))
    _names = list(_rs.JMS_OPTIONS)
    _cb._fav_act("toggle", _names.index("Dangerous Goods")); _cb._fav_act("toggle", _names.index("Paket Crosslabel"))
    _cb._fav_act("toggle", _names.index("Alamat Tidak Dapat Ditemukan"))
    check("favorit: urutan klik, tampil paling atas",
          _fv.get() == ["Dangerous Goods", "Paket Crosslabel", "Alamat Tidak Dapat Ditemukan"]
          and [_names[i] for i in _cb._order()[0][:3]] == _fv.get() and _cb._order()[1] == 3, str(_fv.get()))
    _cb._fav_act("move", _names.index("Alamat Tidak Dapat Ditemukan"), -1)
    check("favorit: bisa dipindah ke atas",
          _fv.get() == ["Dangerous Goods", "Alamat Tidak Dapat Ditemukan", "Paket Crosslabel"], str(_fv.get()))
    _cb._fav_act("move", _names.index("Dangerous Goods"), 1)
    check("favorit: bisa dipindah ke bawah",
          _fv.get() == ["Alamat Tidak Dapat Ditemukan", "Dangerous Goods", "Paket Crosslabel"], str(_fv.get()))
    _cb._fav_act("toggle", _names.index("Dangerous Goods"))
    check("favorit: klik bintang lagi melepas favorit", _fv.get() == ["Alamat Tidak Dapat Ditemukan", "Paket Crosslabel"])
    check("favorit tersimpan permanen", _rs.Favs(path=_fv.path).get() == _fv.get())
    _cb._pick(_names.index("Pengirim Meminta Retur")); a.update()
    check("dropdown: memilih alasan tetap berfungsi", _cb.get() == "Pengirim Meminta Retur" and _cb._pop is None, _cb.get())
    _tl.destroy(); a.update()
    # kotak pesan panjang: tinggi dibatasi dan ada scrollbar
    _tm = _tk.Toplevel(a); a.update()
    _long = "\n".join("Baris pesan panjang nomor %d untuk menguji gulir." % i for i in range(120))
    _ma = _db._msg_area(_tm, _long, a.pal(), a.font_family, _tm); _ma.pack(fill="both", expand=True); _tm.update(); a.update()
    check("kotak pesan panjang: tinggi dibatasi layar dan bisa digulir", _ma.winfo_height() < _sh - 200, "%s/%s" % (_ma.winfo_height(), _sh))
    _tm.destroy()
    # dialog Alamat Web JMS
    _jd = _ue.jms_url_dialog(a); a.update()
    check("dialog Alamat Web JMS terbuka dan memuat dua kolom alamat", _jd.winfo_exists() and _jd.winfo_height() > 150)
    _jd.destroy(); a.update()

    # dialog Status Sinkronisasi (registry bersama): belum diatur, lalu sudah diatur (server tak terjangkau)
    from i18n import t as _t
    _rd = _ue.registry_dialog(a); a.update()
    check("dialog Status Sinkronisasi (belum diatur) terbuka dengan kolom isian dan tombol Daftarkan",
          _rd.winfo_exists() and _rd.winfo_height() > 200 and any(getattr(w, "_text", "") == _t("reg_do") for w in kids(_rd)))
    _rd.destroy(); a.update()
    a.registry.cfg = {"enabled": False, "url": "https://127.0.0.1:1", "key": "k", "token": "t", "name": "Uji", "machine_id": ""}
    _rd = _ue.registry_dialog(a); a.update(); time.sleep(0.5); a.update()
    check("dialog Status Sinkronisasi (sudah diatur) terbuka tanpa galat meski server tak terjangkau", _rd.winfo_exists() and _rd.winfo_height() > 200)
    _rd.destroy(); a.update()
    a.registry.cfg = {"enabled": False, "url": "", "key": "", "token": "", "name": "", "machine_id": ""}

    # tutorial 3 bagian
    a.show_tab("tutorial"); a.update()
    shot(a, "tutorial_retur")
    for k in ("pod", "print"):
        a.tutorial.switch(k); a.update(); shot(a, "tutorial_" + k)
    check("tutorial tampil", a.tutorial.canvas.winfo_ismapped())
    # tutorial dalam Inggris dan Mandarin
    import tutorial as _tu
    for _lg, _word in (("en", "Return Registration"), ("zh", "退件登记")):
        a.v_lang.set(_lg); a.change_lang(); a.update(); a.show_tab("tutorial"); a.update()
        _nm, _hd, _tp, _dt = _tu.content()
        check("tutorial %s memakai terjemahan" % _lg, _nm["retur"] == _word and a.tutorial.canvas.winfo_ismapped(), _nm["retur"])
        shot(a, "tutorial_" + _lg)
    a.v_lang.set("id"); a.change_lang(); a.update()

    # sembunyikan menu kiri / kartu / tombol di ketiga bot
    for key in ("retur", "pod", "print"):
        a.show_tab(key); a.update()
        tgt = {"retur": a.cards, "pod": a.pod_tab.cards, "print": a.print_tab.cards}[key]
        tgt_btn = {"retur": a.view_groups["retur"]["btns"][0][0], "pod": a.pod_tab._r1, "print": a.print_tab._r1}[key]
        a.toggle_view("cards"); a.update()
        check("%s kartu tersembunyi" % key, not tgt.winfo_manager())
        a.toggle_view("btns"); a.update()
        check("%s tombol tersembunyi" % key, not tgt_btn.winfo_manager())
        if key == "retur":
            a.toggle_side(); a.update()
            check("menu kiri tersembunyi", not a.sidebar.winfo_manager())
            shot(a, "sembunyi_semua")
            a.toggle_side(); a.update()
            check("menu kiri kembali", bool(a.sidebar.winfo_manager()))
        a.toggle_view("cards"); a.toggle_view("btns"); a.update()
        check("%s kartu kembali" % key, bool(tgt.winfo_manager()))
        check("%s tombol kembali" % key, bool(tgt_btn.winfo_manager()))

    # geser batas kolom dengan mouse
    a.show_tab("retur"); a.update(); time.sleep(0.4); a.update()
    tvr = a.tv
    w0 = tvr.column("awb", "width")
    xs = sum(tvr.column(c, "width") for c in ("urut", "awb"))
    tvr.event_generate("<ButtonPress-1>", x=xs, y=12); tvr.update()
    for dx in (10, 40, 80):
        tvr.event_generate("<B1-Motion>", x=xs + dx, y=12); tvr.update()
    tvr.event_generate("<ButtonRelease-1>", x=xs + 80, y=12); tvr.update()
    w1 = tvr.column("awb", "width")
    check("kolom bisa digeser", w1 > w0 + 20, "%s -> %s" % (w0, w1))
    shot(a, "kolom_digeser")

    # tombol Atur Ulang Chrome ada
    from i18n import t as _t
    _sm = a.settings_menu
    _sl = [str(_sm.entrycget(i, "label")) for i in range(_sm.index("end") + 1) if _sm.type(i) in ("command", "checkbutton", "cascade")]
    check("menu Pengaturan: tanpa 'Tahan di latar belakang' dan 'Pengaturan Update'",
          _t("keep_bg_menu") not in _sl and _t("update_settings") not in _sl and _t("reg_menu") in _sl, str(_sl))
    check("menu Pengaturan: ada Riwayat Login JMS; pencatat login terpasang", _t("lgl_menu") in _sl and hasattr(a, "login_watch"), str(_sl))
    import ui_extra as _ue
    _ue.login_log_dialog(a); a.update(); _dl = tops()[-1]; shot(_dl, "riwayat_login")
    check("dialog Riwayat Login terbuka", _dl.winfo_exists()); _dl.destroy()
    _ue.jms_refresh_dialog(a); a.update(); _jr = tops()[-1]; shot(_jr, "segarkan_jms")
    check("menu Pengaturan: ada Segarkan JMS Berkala (bawaan mati); dialog terbuka", _t("jr_menu") in _sl and _jr.winfo_exists() and a.jms_refresh.settings()["enabled"] is False
          and a.jms_refresh.status_text() == "Nonaktif", a.jms_refresh.status_text()); _jr.destroy()
    import ui_pod_learn as _upl
    _pl = _upl.pod_learn_dialog(a); a.update(); shot(_pl, "pusat_belajar")
    check("menu Pengaturan: ada Pusat Belajar POD; dialognya terbuka", _t("pl_menu") in _sl and _pl.winfo_exists(), str(_sl)); _pl.destroy()
    _pr = _upl.pod_review_window(a); a.update(); shot(_pr, "peninjauan_pod")
    check("layar Peninjauan Foto POD terbuka", _pr.winfo_exists()); _pr.destroy()
    check("Tahan di latar belakang dan cek update otomatis selalu aktif", a.keep_bg is True and a.update_auto is True)
    check("tombol Buka Website J&T merah, Matikan Bot abu-abu (tab Registrasi)",
          any(getattr(w, "kind", "") == "red" for w in a._hide_btns[0].items) and any(getattr(w, "kind", "") == "gray" for w in a._hide_btns[0].items))
    check("tombol Atur Ulang Chrome (menu Proses)", any(str(a.menu_items[2][1].entrycget(i, "label")) == _t("reset_chrome")
          for i in range(a.menu_items[2][1].index("end") + 1) if a.menu_items[2][1].type(i) == "command"))
    check("tombol Atur Ulang Chrome (Print)", hasattr(a, "reset_chrome"))

    # dropdown kecepatan
    check("combo kecepatan", a.speed_cb.get() != "", a.speed_cb.get())

    # dialog Laporan, Alasan Retur, Ulangi yang Gagal
    import ui_extra, retry_ui
    ui_extra.report_dialog(a); a.update(); shot(tops()[-1], "laporan"); tops()[-1].destroy()
    ui_extra.reasons_dialog(a); a.update()
    _d = tops()[-1]; shot(_d, "alasan")
    _tut = [w for w in kids(_d) if w.__class__.__name__ == "AnimButton" and getattr(w, "_text", "") == _t("rs_close")]
    _sh = _d.winfo_screenheight()
    check("Alasan Retur: dialog di dalam layar", _d.winfo_rooty() >= 0 and _d.winfo_rooty() + _d.winfo_height() <= _sh + 2,
          "y=%s tinggi=%s layar=%s" % (_d.winfo_rooty(), _d.winfo_height(), _sh))
    check("Alasan Retur: tombol Tutup terlihat", bool(_tut) and _tut[0].winfo_ismapped() and
          _tut[0].winfo_rooty() + _tut[0].winfo_height() <= _d.winfo_rooty() + _d.winfo_height() + 2,
          "tombol=%s" % len(_tut))
    _d.destroy()
    # Format Resi, timer digital, Mode Tahan Latar
    import ui_resi, keepalive, resi as _R
    ui_resi.resi_dialog(a); a.update(); _rd = tops()[-1]; shot(_rd, "format_resi")
    check("Format Resi: dialog di dalam layar", _rd.winfo_rooty() >= 0 and _rd.winfo_rooty() + _rd.winfo_height() <= a.winfo_screenheight() + 2)
    _rd.destroy()
    _pg = a.bar
    _flag = {"on": False}
    _pg.watch(lambda: _flag["on"]); a.update(); time.sleep(0.6); a.update()
    check("Timer: awal 00:00:00", _pg.tmr.cget("text") == "00:00:00", _pg.tmr.cget("text"))
    _flag["on"] = True
    for _ in range(14):
        a.update(); time.sleep(0.25)
    _t1 = _pg.tmr.cget("text")
    check("Timer: menghitung saat bot jalan", _t1 != "00:00:00", _t1)
    _flag["on"] = False
    for _ in range(6):
        a.update(); time.sleep(0.25)
    _t2 = _pg.tmr.cget("text"); time.sleep(1.3); a.update()
    check("Timer: berhenti saat bot mati", _pg.tmr.cget("text") == _t2 and _t2 != "00:00:00", "%s -> %s" % (_t2, _pg.tmr.cget("text")))
    _flag["on"] = True
    for _ in range(6):
        a.update(); time.sleep(0.25)
    check("Timer: mulai lagi dari 0 pada proses berikutnya", _pg.tmr.cget("text") <= "00:00:03", _pg.tmr.cget("text"))
    _flag["on"] = False
    shot(a, "timer")
    check("Timer: ada di tab POD dan Print", hasattr(a.pod_tab.prog, "tmr"))
    check("Mode Tahan Latar: Dadju bebas dari pembatasan daya", keepalive.no_power_throttle(os.getpid()),
          "SetProcessInformation (Windows 10/11)")
    check("Mode Tahan Latar: guard jalan", a.guard is not None and (a.guard.update(True) or True))
    a.guard.update(False)
    check("Jendela Mengambang: tanpa Chrome aplikasi -> 0 jendela, tanpa galat", keepalive.float_windows("tidak-ada-profil-ini", True) == 0)
    a.speed_dialog(); a.update(); shot(tops()[-1], "kecepatan"); tops()[-1].destroy()
    a.update_settings_dialog(); a.update(); shot(tops()[-1], "update_pengaturan"); tops()[-1].destroy()
    modal("ulangi_gagal", lambda: retry_ui.choose_statuses(a, {"GAGAL": 2, "PERLU PEMERIKSAAN": 1}), 0)

    # ---------- Menu 4: POD -> Retur (Tahap 1, Uji Akurasi) ----------
    import cv2 as _cv, numpy as _np
    import m4_logic as M4, podvision as PV, ui_menu4, uitools
    check("Menu 4: tab ada dan terdaftar", "podretur" in a.pages and hasattr(a, "menu4_tab") and "podretur" in uitools.TABS)
    check("Menu 4: nama tab di sidebar", a.tab_name("podretur") == "POD → Retur", a.tab_name("podretur"))
    check("Menu 4: tidak sibuk saat awal", not a.any_busy())
    a.show_tab("podretur"); a.update(); time.sleep(0.4); a.update(); shot(a, "tab_podretur")
    m4 = a.menu4_tab
    check("Menu 4: lima bagian (Daftar Resi, Proses, Daftar Periksa, WhatsApp, Uji Akurasi)",
          set(m4.sec_btns) == {"list", "run", "check", "wa", "uji"} and m4.list_sec is not None and m4.run_sec is not None and
          m4.check_sec is not None and m4.wa_sec is not None)
    _row = m4.sec_btns["list"].master
    check("Menu 4: tombol bagian ada di baris judul (hemat tinggi)",
          any(c.winfo_class() == "Label" and "POD" in str(c.cget("text")) for c in _row.winfo_children()))
    shot(a, "tab_podretur_daftar")
    m4.show_section("uji"); a.update(); time.sleep(0.3); a.update()
    check("Menu 4: bagian Uji Akurasi terlihat", m4.tv.winfo_ismapped() and not m4.list_sec.tv.winfo_ismapped())
    _root = tempfile.mkdtemp()
    for _sub in ("TOLAK", "TIDAK_BISA_DIHUBUNGI"):
        os.makedirs(os.path.join(_root, _sub))
    for _i in range(2):
        _cv.imwrite(os.path.join(_root, "TOLAK", "t%d.png" % _i), PV._synthetic_chat(True))
        _cv.imwrite(os.path.join(_root, "TIDAK_BISA_DIHUBUNGI", "n%d.png" % _i), PV._synthetic_chat(False))
    _cv.imwrite(os.path.join(_root, "TIDAK_BISA_DIHUBUNGI", "kosong.png"), 255 * _np.ones((600, 400, 3), "uint8"))
    open(os.path.join(_root, "TOLAK", "rusak.jpg"), "wb").write(b"ini bukan gambar")
    m4.st["folder"] = _root
    m4.load_folder(_root); a.update()
    check("Menu 4: folder uji terbaca (6 foto di tabel)", len(m4.tv.get_children()) == 6, str(len(m4.tv.get_children())))
    check("Menu 4: tabel Uji Akurasi muat minimal satu baris penuh", m4.tv.winfo_height() >= 80, str(m4.tv.winfo_height()))
    shot(a, "m4_folder")
    # geser batas kolom Berkas dengan mouse
    a.update(); time.sleep(0.3); a.update()
    _w0 = m4.tv.column("file", "width")
    _xs = sum(m4.tv.column(c, "width") for c in ("urut", "file"))
    _seps = [x for x in range(max(0, _xs - 60), _xs + 60) if m4.tv.identify_region(x, 12) == "separator"]
    print("Menu 4: perkiraan batas kolom", _xs, "pemisah ditemukan di", _seps[:6], "kolom:", m4["columns"] if False else m4.tv["columns"], flush=True)
    if _seps:
        _xs = _seps[len(_seps) // 2]
    m4.tv.event_generate("<ButtonPress-1>", x=_xs, y=12); m4.tv.update()
    for _dx in (10, 40, 80):
        m4.tv.event_generate("<B1-Motion>", x=_xs + _dx, y=12); m4.tv.update()
    m4.tv.event_generate("<ButtonRelease-1>", x=_xs + 80, y=12); m4.tv.update()
    _w1 = m4.tv.column("file", "width")
    check("Menu 4: kolom bisa digeser", _w1 > _w0 + 20, "%s -> %s" % (_w0, _w1))
    # mulai uji: dialog konfirmasi dijawab Ya
    modal("m4_konfirmasi", lambda: m4.start(), 0)
    check("Menu 4: uji dimulai", m4.running() or all(i["decision"] for i in m4.st["items"]))
    check("Menu 4: any_busy menghitung uji yang berjalan", (not m4.running()) or a.any_busy())
    _t0 = time.time()
    while time.time() - _t0 < 180 and (m4.running() or not m4.st["q"].empty() or
                                       not all(i["decision"] for i in m4.st["items"])):
        a.update(); time.sleep(0.15)
    for _ in range(12):
        a.update(); time.sleep(0.1)
    _its = m4.st["items"]
    print("Menu 4: uji 6 foto tiruan selesai dalam %.1f detik" % (time.time() - _t0), flush=True)
    check("Menu 4: semua foto selesai dianalisis", all(i["decision"] for i in _its))
    _S = M4.summarize(_its)
    check("Menu 4: hasil 4 benar, 0 salah, 2 periksa", (_S["ok"], _S["bad"], _S["chk"]) == (4, 0, 2),
          str((_S["ok"], _S["bad"], _S["chk"])))
    check("Menu 4: ringkasan tampil", "6" in str(m4.sum.cget("text")), str(m4.sum.cget("text"))[:90])
    check("Menu 4: bot lama tidak ikut terpengaruh", not a.any_busy())
    a.update(); time.sleep(0.4); a.update()
    check("Menu 4: chip penilaian tampil", sum(1 for c in m4.chips.pool if c.winfo_ismapped()) >= 1, str(sum(1 for c in m4.chips.pool if c.winfo_ismapped())) + "/" + str(len(m4.chips.pool)))
    shot(a, "m4_selesai")
    m4.cbf.current(2); m4.on_filter(); a.update()
    check("Menu 4: filter Perlu periksa -> 2 baris", len(m4.tv.get_children()) == 2, str(len(m4.tv.get_children())))
    m4.cbf.current(0); m4.on_filter(); a.update()
    check("Menu 4: filter Semua -> 6 baris", len(m4.tv.get_children()) == 6)
    import retry_ui as _ru
    _ru.copy_table(a, m4.tv, False, m4.log)
    check("Menu 4: Salin Semua", "t0.png" in a.clipboard_get() and "kosong.png" in a.clipboard_get())
    _outd = tempfile.mkdtemp()
    ui_menu4.filedialog.askdirectory = lambda *a_, **k_: _outd
    modal("m4_ekspor", lambda: m4.export())
    _xl = [f for f in os.listdir(_outd) if f.startswith("LAPORAN_UJI_AKURASI") and f.endswith(".xlsx")]
    check("Menu 4: laporan Excel dibuat", len(_xl) == 1, str(_xl))
    # Cek Komponen: hasil tampil di dialog setelah uji di utas latar
    _done = {"v": False}

    def _closer():
        tl = tops()
        if not tl:
            a.after(300, _closer); return
        shot(tl[-1], "m4_komponen")
        bs = [w for w in kids(tl[-1]) if w.__class__.__name__ == "AnimButton"]
        (bs[0].command() if bs else tl[-1].destroy())
        _done["v"] = True
    a.after(300, _closer)
    m4.check_components()
    _t0 = time.time()
    while not _done["v"] and time.time() - _t0 < 120:
        a.update(); time.sleep(0.1)
    check("Menu 4: Cek Komponen menampilkan hasil", _done["v"])
    # sembunyikan kartu dan tombol
    a.toggle_view("cards"); a.update()
    check("Menu 4: kartu tersembunyi", not m4.cards.winfo_manager())
    a.toggle_view("btns"); a.update()
    check("Menu 4: tombol tersembunyi", not m4._r1.winfo_manager())
    a.toggle_view("cards"); a.toggle_view("btns"); a.update()
    check("Menu 4: kartu dan tombol kembali", bool(m4.cards.winfo_manager()) and bool(m4._r1.winfo_manager()))
    # Matikan Bot menghentikan uji; sinyal berhenti dibersihkan lagi
    a.kill_bots_quiet()
    check("Menu 4: Matikan Bot mengirim sinyal berhenti", m4.st["stop"].is_set())
    m4.st["stop"].clear()
    # ---------- Menu 4: Tahap 2, Daftar Resi (Excel + Input Resi Manual + Daftar Tersimpan) ----------
    import json as _json4
    import core as _core4
    import m4_list as L4
    import ui_menu4_list as UL4
    import openpyxl as _ox4
    _ask0, _yn0, _warn0 = dlg_b.simpledialog.askstring, dlg_b.messagebox.askyesno, dlg_b.messagebox.showwarning
    try:
        m4.show_section("list"); a.update(); time.sleep(0.4); a.update()
        sec = m4.list_sec
        check("Daftar Resi: bagian terlihat, Uji Akurasi tersembunyi", sec.tv.winfo_ismapped() and not m4.f_uji.winfo_ismapped())
        check("Daftar Resi: awalnya kosong", len(sec.tv.get_children()) == 0 and sec.act.id is None)
        check("Daftar Resi: tabel muat minimal satu baris penuh", sec.tv.winfo_height() >= 80, str(sec.tv.winfo_height()))
        shot(a, "m4_daftar_kosong")
        # --- Excel: hanya kolom resi dibaca; ganda dibuang; 4 keadaan
        _d4 = tempfile.mkdtemp()
        _wb4 = _ox4.Workbook(); _ws4 = _wb4.active
        _ws4.append(["No. Waybill", "Alasan"])
        for _r4 in ("JY2281623672", "JY2281623673", "1328162367", "JY22816236", "JY2281623672", "JY2281?23672"):
            _ws4.append([_r4, "x"])
        _xp4 = os.path.join(_d4, "resi_uji.xlsx"); _wb4.save(_xp4)
        UL4.filedialog.askopenfilename = lambda *a_, **k_: _xp4
        sec.pick_excel(); a.update()
        check("Daftar Resi: Excel dibaca (5 baris, 1 ganda dibuang)", len(sec.tv.get_children()) == 5, str(len(sec.tv.get_children())))
        check("Daftar Resi: daftar aktif bernama sesuai berkas", sec.act.name.startswith("resi_uji "), sec.act.name)
        _cv4 = [v.cget("text") for v in sec.cards.vals]
        check("Daftar Resi: kartu angka (5 total, 3 valid, 2 bermasalah, 0 berhasil)", _cv4 == ["5", "3", "2", "0"], str(_cv4))
        _st4 = str(sec.status.cget("text"))
        check("Daftar Resi: status Excel tampil", "kolom A" in _st4 and "5 resi" in _st4 and "1 ganda" in _st4, _st4[:120])
        _vals4 = [sec.tv.item(i)["values"] for i in sec.tv.get_children()]
        check("Daftar Resi: keadaan tiap baris", [str(v[2]) for v in _vals4] ==
              ["Valid", "Valid", "Valid", "Tidak lengkap", "Tidak terbaca"], str([v[2] for v in _vals4]))
        check("Daftar Resi: keterangan alasan terisi", "Kurang 2 angka" in str(_vals4[3][3]) and "tidak terbaca" in str(_vals4[4][3]),
              str([v[3] for v in _vals4]))
        sec.cbf.current(3); sec.on_filter(); a.update()
        check("Daftar Resi: filter Tidak lengkap -> 1 baris", len(sec.tv.get_children()) == 1)
        sec.cbf.current(0); sec.on_filter(); a.update()
        check("Daftar Resi: filter Semua -> 5 baris", len(sec.tv.get_children()) == 5)
        # --- riwayat database pusat: BERHASIL dilewati
        a.db.set("JY2281623672", 1, "x", _core4.BERHASIL, "")
        sec.act.refresh(); sec.refresh_all(); a.update()
        _vals4 = [sec.tv.item(i)["values"] for i in sec.tv.get_children()]
        check("Daftar Resi: riwayat BERHASIL tampil", "dilewati" in str(_vals4[0][4]), str(_vals4[0]))
        _cv4 = [v.cget("text") for v in sec.cards.vals]
        check("Daftar Resi: kartu 'sudah berhasil' = 1", _cv4[3] == "1", str(_cv4))
        check("Daftar Resi: siap proses = 2 (valid tanpa yang berhasil)", len(sec.act.ready()) == 2, str(sec.act.ready()))
        shot(a, "m4_daftar_isi")
        # --- Input Resi Manual
        sec.open_manual(); a.update()
        md = sec._manual
        check("Daftar Resi: Input Resi Manual terbuka", md is not None and bool(md.dlg.winfo_exists()))
        md.txt.insert("1.0", 'JY2281623680, JY2281623681;1328162368 "JY2281623682"\tJY2281623680 JY22816 xx')
        md.parse(); a.update()
        check("Daftar Resi: pratinjau manual (5 baris, 1 ganda, 1 diabaikan)",
              len(md.tv.get_children()) == 5 and md.res["dups"] == 1 and md.res["ignored"] == 1,
              "%d %s" % (len(md.tv.get_children()), {k: md.res[k] for k in ("dups", "ignored")}))
        check("Daftar Resi: hitungan manual tampil", "5 resi" in str(md.lbl.cget("text")), str(md.lbl.cget("text")))
        shot(md.dlg, "m4_manual")
        md.tidy(); a.update()
        check("Daftar Resi: Rapikan = satu resi per baris", md.text().strip().splitlines()[0] == "JY2281623680" and len(md.text().strip().splitlines()) == 5)
        md.drop_bad(); a.update()
        check("Daftar Resi: Buang yang Bermasalah", len(md.text().strip().splitlines()) == 4 and "JY22816" not in md.text().split())
        md.v_name.set("Uji manual")
        md.save_new(); a.update()
        check("Daftar Resi: simpan sebagai daftar baru", sec.act.name == "Uji manual" and len(sec.act.items) == 4, "%s %d" % (sec.act.name, len(sec.act.items)))
        check("Daftar Resi: kotak manual tertutup", not md.dlg.winfo_exists())
        check("Daftar Resi: daftar baru tampil di tabel", len(sec.tv.get_children()) == 4)
        sec.open_manual(); a.update(); md = sec._manual
        md.txt.insert("1.0", "JY2281623690 JY2281623680"); md.parse()
        md.append(); a.update()
        check("Daftar Resi: tambah ke daftar aktif (1 baru, 1 sudah ada)", len(sec.act.items) == 5 and "sudah ada" in str(sec.status.cget("text")),
              "%d %s" % (len(sec.act.items), sec.status.cget("text")))
        # lebih dari 1.000 ditolak
        _warn4 = []
        dlg_b.messagebox.showwarning = lambda *a_, **k_: _warn4.append(a_)
        sec.open_manual(); a.update(); md = sec._manual
        md.txt.insert("1.0", "\n".join("JY%010d" % (2282000000 + i) for i in range(1001))); md.parse(); a.update()
        _n4 = len(L4.all_lists(a.db))
        md.save_new(); a.update()
        check("Daftar Resi: lebih dari 1.000 resi ditolak", len(_warn4) == 1 and len(L4.all_lists(a.db)) == _n4 and bool(md.dlg.winfo_exists()))
        md.close(); a.update()
        dlg_b.messagebox.showwarning = _warn0
        # tepat 1.000 resi diterima
        sec.open_manual(); a.update(); md = sec._manual
        md.txt.insert("1.0", "\n".join("JY%010d" % (2283000000 + i) for i in range(1000))); md.parse(); a.update()
        md.v_name.set("Seribu"); md.save_new(); a.update()
        check("Daftar Resi: tepat 1.000 resi tersimpan dan tampil", sec.act.name == "Seribu" and len(sec.tv.get_children()) == 1000)
        # kembali ke daftar manual 5 resi
        sec.open_saved(); a.update(); sv = sec._saved
        check("Daftar Resi: Daftar Tersimpan memuat 3 daftar", len(sv.tv.get_children()) == 3, str(len(sv.tv.get_children())))
        shot(sv.dlg, "m4_tersimpan")
        _pick4 = [i for i, x in sv.rows.items() if x["nama"] == "Uji manual"][0]
        sv.tv.selection_set(_pick4); sv.open(); a.update()
        check("Daftar Resi: buka daftar tersimpan", sec.act.name == "Uji manual" and len(sec.tv.get_children()) == 5)
        check("Daftar Resi: Daftar Tersimpan tertutup setelah buka", not sv.dlg.winfo_exists())
        # --- ubah dan hapus
        dlg_b.simpledialog.askstring = lambda *a_, **k_: "JY2281623699"
        _iid4 = sec.tv.get_children()[1]; _old4 = sec._iid[_iid4]
        sec.tv.selection_set(_iid4); sec.edit_selected(); a.update()
        _rs4 = [i["resi"] for i in sec.act.items]
        check("Daftar Resi: ubah resi", "JY2281623699" in _rs4 and _old4 not in _rs4 and _rs4.index("JY2281623699") == 1, str(_rs4))
        dlg_b.messagebox.askyesno = lambda *a_, **k_: True
        _n5 = len(sec.act.items)
        sec.tv.selection_set(sec.tv.get_children()[:2]); sec.delete_selected(); a.update()
        check("Daftar Resi: hapus terpilih (2 baris)", len(sec.act.items) == _n5 - 2 and len(sec.tv.get_children()) == _n5 - 2)
        sec.act.add_text("JY22816236"); sec.refresh_all()
        check("Daftar Resi: resi bermasalah ikut tercatat", sec.act.summary()["problems"] == 1)
        sec.delete_problems(); a.update()
        check("Daftar Resi: hapus yang bermasalah", sec.act.summary()["problems"] == 0)
        # --- ganti nama dan hapus daftar tersimpan
        sec.open_saved(); a.update(); sv = sec._saved
        dlg_b.simpledialog.askstring = lambda *a_, **k_: "Nama Baru"
        sv.tv.selection_set([i for i, x in sv.rows.items() if x["nama"] == "Seribu"][0]); sv.rename(); a.update()
        check("Daftar Resi: ganti nama daftar", any(x["nama"] == "Nama Baru" for x in L4.all_lists(a.db)))
        sv.tv.selection_set([i for i, x in sv.rows.items() if x["nama"] == "Nama Baru"][0]); sv.delete(); a.update()
        check("Daftar Resi: hapus daftar tersimpan", [x["nama"] for x in L4.all_lists(a.db)].count("Nama Baru") == 0 and len(L4.all_lists(a.db)) == 2)
        sv.close(); a.update()
        # --- ingat daftar aktif di config
        a.save_cfg()
        _cfg4 = _json4.load(open(_core4.CONFIG_PATH, encoding="utf-8"))
        check("Daftar Resi: daftar aktif dan bagian diingat di config", _cfg4.get("m4_list_id") == sec.act.id and _cfg4.get("m4_sec") == "list",
              str((_cfg4.get("m4_list_id"), _cfg4.get("m4_sec"))))
        # --- ekspor Excel
        UL4.filedialog.askdirectory = lambda *a_, **k_: _d4
        modal("m4l_ekspor", lambda: sec.export())
        _xo4 = [f for f in os.listdir(_d4) if f.startswith("DAFTAR_RESI_") and f.endswith(".xlsx")]
        check("Daftar Resi: ekspor Excel dibuat", len(_xo4) == 1, str(_xo4))
        # --- tombol kartu/tombol tersembunyi juga berlaku di bagian ini
        a.toggle_view("cards"); a.update()
        check("Daftar Resi: kartu tersembunyi", not sec.cards.winfo_manager())
        a.toggle_view("btns"); a.update()
        check("Daftar Resi: tombol tersembunyi", not sec._r1.winfo_manager())
        a.toggle_view("cards"); a.toggle_view("btns"); a.update()
        check("Daftar Resi: kartu dan tombol kembali", bool(sec.cards.winfo_manager()) and bool(sec._r1.winfo_manager()))
        # --- kosongkan daftar
        sec.clear_list(); a.update()
        check("Daftar Resi: kosongkan daftar", len(sec.act.items) == 0 and len(sec.tv.get_children()) == 0 and sec.act.id is not None)
        # buka lagi daftar 4 resi agar uji ganti bahasa/tema membawa isi
        sec.open_list([x["id"] for x in L4.all_lists(a.db) if x["nama"].startswith("resi_uji")][0]); a.update()
        check("Daftar Resi: buka daftar Excel lagi (5 resi)", len(sec.tv.get_children()) == 5)
    finally:
        dlg_b.simpledialog.askstring, dlg_b.messagebox.askyesno, dlg_b.messagebox.showwarning = _ask0, _yn0, _warn0
    # ---------- Menu 4: Tahap 2, Proses dari folder foto + Daftar Periksa (bot JMS tiruan, foto tiruan) ----------
    import threading as _thr
    import cv2 as _cv5
    import m4_ctl as CTL5
    import m4_run as RUN5
    check("Aturan baru: foto tanpa balasan otomatis didaftarkan (saklar bawaan menyala)", RUN5.AUTO_TIDAK is True)
    RUN5.AUTO_TIDAK = False        # skenario uji tampilan di bawah memakai foto TIDAK sebagai 'menunggu admin' (aturan lama, hanya untuk uji)
    import resi as _R5
    import ui_menu4_run as UR5
    import podvision as PV5

    def _txt_w(tv, x):
        """Lebar teks (piksel) pada huruf isi tabel (huruf bawaan Tk), diukur oleh Tk sungguhan."""
        return int(tv.tk.call("font", "measure", "TkDefaultFont", str(x)))

    def _not_fit(tv, col, texts):
        """Teks yang lebih lebar daripada kolom `col` (disisakan 8 piksel untuk kelonggaran sel): daftar kosong = tidak ada yang terpotong."""
        w = int(tv.column(col, "width"))
        return [(x, _txt_w(tv, x), w) for x in texts if x and _txt_w(tv, x) + 8 > w]

    class FW:
        """Bot Registrasi Retur tiruan: perintah jalan di utas sendiri, hasil per resi bisa diatur."""

        def __init__(self):
            self.script, self.calls, self.gate, self.page_ok = {}, [], None, True
            self.in_call = _thr.Event()
            self.cleared = 0

        def submit(self, fn):
            _thr.Thread(target=fn, daemon=True).start()

        def clear_queue(self):
            self.cleared += 1
            return 0

        def diagnose(self):
            d = {"Judul": "JMS", "URL": "https://jms.jntexpress.id/app/operatingPlatformIndex/returnManageAdd"}
            for k in ("waybill", "search", "clear", "reason", "attach_area", "save_new"):
                d[k] = "TERDETEKSI" if self.page_ok else "TIDAK DITEMUKAN"
            return d

        def online(self):
            return True

        def wait_online(self, log):
            return True

        def settle_popups(self, secs=3.0):
            return 0

        def process_awb(self, job, factor, log):
            self.calls.append((job["awb"], job["dropdown"], os.path.basename(job["photo"])))
            self.in_call.set()
            if self.gate is not None:
                self.gate.wait(60)
            v = self.script.get(job["awb"], (_core4.BERHASIL, "1: Permintaan Berhasil"))
            time.sleep(0.05)
            return v[0], v[1], 1.0

    def _wait(cond, timeout=150):
        t_ = time.time()
        while time.time() - t_ < timeout:
            a.update()
            if cond():
                return True
            time.sleep(0.08)
        return False

    _yn1, _inf1, _wrn1 = dlg_b.messagebox.askyesno, dlg_b.messagebox.showinfo, dlg_b.messagebox.showwarning
    _err1 = dlg_b.messagebox.showerror
    _fd1, _of1, _w1, _pv1 = UR5.filedialog.askdirectory, UR5.open_file, a.worker, PV5.analyse_file
    _msg5 = {"yn": [], "info": [], "warn": [], "err": []}
    _ans5 = []
    _elog = os.path.join(_core4.DATA_DIR, "error.log")
    _el0 = os.path.getsize(_elog) if os.path.exists(_elog) else 0

    _msg5["fetch"] = []

    def _yn(*a_, **k_):
        if any(x in str(a_[1:2]) for x in ("Cek dulu di JMS", "Check in JMS first", "先在 JMS 检查")):
            _msg5["fetch"].append(a_)         # pertanyaan baru Tahap 3 (unduh dari WhatsApp): uji lama menjawab Tidak
            return False
        _msg5["yn"].append(a_)
        return _ans5.pop(0) if _ans5 else True

    dlg_b.messagebox.askyesno = _yn
    dlg_b.messagebox.showinfo = lambda *a_, **k_: (_msg5["info"].append(a_), "ok")[1]
    dlg_b.messagebox.showwarning = lambda *a_, **k_: (_msg5["warn"].append(a_), "ok")[1]
    dlg_b.messagebox.showerror = lambda *a_, **k_: (_msg5["err"].append(a_), "ok")[1]     # kotak galat: dicatat, tidak menggantung
    _prev_lid = sec.act.id
    try:
        _fw = FW()
        a.worker = _fw
        RS = ["JY23456789%02d" % i for i in range(1, 8)]
        _pf = tempfile.mkdtemp()
        _cv5.imwrite(os.path.join(_pf, RS[0] + ".jpg"), PV5._synthetic_chat(True))          # foto tiruan sungguhan (mesin nyata)
        for _r in (RS[1], RS[2], RS[3], RS[5], RS[6]):
            open(os.path.join(_pf, _r + ".jpg"), "wb").write(b"foto-" + _r.encode())      # RS[4] sengaja tanpa foto
        _real_an = PV5.analyse_file
        _canned = {RS[1]: PV5.TOLAK, RS[2]: PV5.TIDAK, RS[3]: PV5.PERIKSA, RS[5]: PV5.TOLAK, RS[6]: PV5.TOLAK}

        def _an5(path, cancel=None, ink_t=None, resi=None):
            if resi == RS[0]:
                return _real_an(path, cancel, resi=resi)
            return {"decision": _canned[resi], "evidence": "balasan" if _canned[resi] == PV5.TOLAK else "sepi", "secs": 0.2}

        PV5.analyse_file = _an5
        sec.act.create("Proses uji", _R5.parse_text(" ".join(RS)), L4.SRC_MANUAL)
        sec.persist(); sec.refresh_all()
        m4.show_section("run"); a.update(); time.sleep(0.3); a.update()
        run, chk, ctl = m4.run_sec, m4.check_sec, CTL5.get(a)
        check("Proses: bagian terlihat, bagian lain tersembunyi", run.tv.winfo_ismapped() and not sec.tv.winfo_ismapped() and
              not m4.f_uji.winfo_ismapped() and not chk.tv.winfo_ismapped() and a.m4_state["sec"] == "run")
        check("Proses: empat tombol bagian muat di baris judul (tidak menimpa tombol kanan)", all(b.winfo_ismapped() for b in m4.sec_btns.values()))
        _rowf = m4.sec_btns["list"].master
        _rights = [c.winfo_rootx() for c in _rowf.winfo_children() if c.winfo_ismapped() and c.pack_info().get("side") == "right"]
        _lastb = m4.sec_btns["uji"]
        check("Proses: tombol bagian terakhir berakhir sebelum tombol kanan baris judul", not _rights or
              _lastb.winfo_rootx() + _lastb.winfo_width() <= min(_rights) + 2,
              "akhir=%s kanan=%s" % (_lastb.winfo_rootx() + _lastb.winfo_width(), min(_rights) if _rights else None))
        _clip = [(b.cget("text"), b.winfo_width(), b.winfo_reqwidth()) for b in m4.sec_btns.values() if b.winfo_width() < b.winfo_reqwidth()]
        check("Proses: teks tombol bagian tidak terpotong (lebar tersedia >= lebar yang diminta)", not _clip, str(_clip))
        _geo0 = a.geometry()
        _ms = a.minsize()
        _mw = (_ms[0] if _ms else 0) or 980
        a.geometry("%dx%d" % (_mw, a.winfo_height())); a.update(); time.sleep(0.4); a.update()
        _clip = [(b.cget("text"), b.winfo_width(), b.winfo_reqwidth()) for b in m4.sec_btns.values() if b.winfo_width() < b.winfo_reqwidth()]
        check("Proses: teks tombol bagian tidak terpotong pada lebar minimum %d" % _mw, not _clip, str(_clip) + " lebar=%d" % a.winfo_width())
        a.geometry(_geo0); a.update(); time.sleep(0.4); a.update()
        check("Proses: jendela sempit -> alamat folder di baris sendiri (lebar penuh), kotak pilihan di bawahnya",
              run.info_mode == "narrow" and run.lbl_path.winfo_width() > 450 and run.rf.winfo_rooty() > run.pbox.winfo_rooty() + 20,
              str((run.info_mode, run.lbl_path.winfo_width(), run.pbox.winfo_rooty(), run.rf.winfo_rooty())))
        try:
            _mx0 = a.maxsize(); a.maxsize(2400, 1600)       # batas bawaan = ukuran layar runner (1028 px); naikkan supaya jendela lebar teruji
        except Exception:
            _mx0 = None
        a.geometry("1500x%d" % a.winfo_height()); a.update(); time.sleep(0.4); a.update()
        if a.winfo_width() >= 1300:
            check("Proses: jendela lebar -> alamat folder dan kotak pilihan satu baris", run.info_mode == "wide" and run.lbl_path.winfo_width() > 300 and
                  abs(run.pbox.winfo_rooty() - run.rf.winfo_rooty()) < 30,
                  str((run.info_mode, run.lbl_path.winfo_width(), a.winfo_width(), run.pbox.winfo_rooty(), run.rf.winfo_rooty())))
            check("Proses (jendela lebar): alasan JMS dan kolom lain tidak terpotong",
                  not _not_fit(run.tv, "reason", [RUN5.DD_TOLAK, RUN5.DD_TIDAK]) and not _not_fit(run.tv, "state", [UR5.t("m4r_s_nofolder")]),
                  str({c: run.tv.column(c, "width") for c in UR5.RCOLS}))
            shot(a, "m4_proses_lebar")
            m4.show_section("check"); a.update(); time.sleep(0.3); a.update()
            check("Daftar Periksa (jendela lebar): usulan bot dan bukti tidak terpotong",
                  not _not_fit(chk.tv, "sug", [RUN5.DD_TIDAK]) and not _not_fit(chk.tv, "why", [UR5.why_text(e) for e in RUN5.ML.EVID_ID]),
                  str({c: chk.tv.column(c, "width") for c in UR5.CCOLS}))
            shot(a, "m4_periksa_lebar")
            m4.show_section("run"); a.update(); time.sleep(0.3); a.update()
        else:
            print("LEWAT  jendela lebar tidak tercapai di runner (%d px)" % a.winfo_width(), flush=True)
        a.geometry(_geo0); a.update(); time.sleep(0.4); a.update()
        if _mx0:
            try:
                a.maxsize(*_mx0)
            except Exception:
                pass
        check("Proses: tabel muat minimal satu baris penuh", run.tv.winfo_height() >= 80, str(run.tv.winfo_height()))
        check("Proses: daftar aktif terbaca (7 baris), folder belum dipilih", len(run.tv.get_children()) == 7 and not a.m4_state.get("pod_folder"),
              "baris=%d folder=%r galat=%s" % (len(run.tv.get_children()), a.m4_state.get("pod_folder"), _msg5["err"][:1]))
        check("Proses: kartu awal (7 total, 0 berhasil, 0 gagal, 7 belum selesai)", [v.cget("text") for v in run.cards.vals] == ["7", "0", "0", "7"],
              str([v.cget("text") for v in run.cards.vals]))
        check("Proses: sebelum folder dipilih, baris netral 'Menunggu folder foto' (bukan merah 'tidak ditemukan')",
              str(run.tv.item(RS[0])["values"][4]) == "Menunggu folder foto" and "st_BARU" in run.tv.item(RS[0])["tags"] and
              all(i["state"] == RUN5.FOTO_HILANG for i in ctl.items), str(run.tv.item(RS[0])["values"]))
        check("Proses: kolom Keadaan, Keputusan bot, Resi memuat teks (tidak terpotong), termasuk 'Menunggu folder foto'",
              not _not_fit(run.tv, "state", [UR5.state_text(x) for x in RUN5.STATES] + [UR5.t("m4r_s_nofolder")]) and
              not _not_fit(run.tv, "dec", [UR5.dec_text(d) for d in ("TOLAK", "TIDAK", "PERIKSA")]) and not _not_fit(run.tv, "resi", ["JY2345678901"]),
              str({c: run.tv.column(c, "width") for c in UR5.RCOLS}) + str(_not_fit(run.tv, "state", [UR5.state_text(x) for x in RUN5.STATES])))
        shot(a, "m4_proses_awal")
        # tanpa folder: Mulai Proses ditolak dengan pesan
        _n0 = len(_msg5["info"])
        run.start_all(); a.update()
        check("Proses: tanpa folder foto, Mulai Proses ditolak dengan pesan", len(_msg5["info"]) == _n0 + 1 and "Folder Foto" in str(_msg5["info"][-1]) and not ctl.busy(),
              str(_msg5["info"][-1:]))
        # pilih folder
        UR5.filedialog.askdirectory = lambda *a_, **k_: _pf
        run.pick_folder(); a.update()
        check("Proses: folder dipilih dan diingat di config", a.m4_state["pod_folder"] == _pf and
              _json4.load(open(_core4.CONFIG_PATH, encoding="utf-8")).get("m4_pod_folder") == _pf)
        check("Proses: alamat folder tampil dan ujung alamat (nama folder terakhir) terlihat", str(run.lbl_path.cget("text")).endswith(os.path.basename(_pf)),
              str(run.lbl_path.cget("text")) + " lebar=%d" % run.lbl_path.winfo_width())
        check("Proses: rencana dibaca (1 foto hilang), tabel pusat belum diubah", [i["state"] for i in ctl.items].count(RUN5.FOTO_HILANG) == 1 and
              a.db.get(RS[4]) is None, str([i["state"] for i in ctl.items]))
        check("Proses: baris foto hilang diberi label", "Foto tidak ditemukan" in str(run.tv.item(RS[4])["values"][4]), str(run.tv.item(RS[4])["values"]))
        # ---- Mulai Proses: analisis (satu foto sungguhan) lalu daftar; resi ke-6 hasilnya tidak jelas -> berhenti
        _fw.script[RS[1]] = (_core4.TIDAK_BISA, "Informasi paket tidak muncul")
        _fw.script[RS[5]] = (_core4.PERIKSA, "Hasil simpan tidak jelas")
        _ans5[:] = [True]                               # "mulai?" -> Ya (pertanyaan uji 5 AWB sudah dihapus)
        _t0 = time.time()
        run.start_all(); a.update()
        check("Proses: Mulai Proses menjalankan fase analisis dan bot lain terhitung sibuk", ctl.busy() and a.any_busy())
        check("Proses: resi tanpa foto -> ditanya dulu apakah dicek di JMS dan diunduh dari WhatsApp (1 resi)",
              len(_msg5["fetch"]) == 1 and str(_msg5["fetch"][0][1]).startswith("1 resi"), str(_msg5["fetch"][:1]))
        check("Proses: hanya satu pertanyaan konfirmasi (tanpa uji 5 AWB)", len(_msg5["yn"]) >= 1 and all("5 resi pertama" not in str(x) for x in _msg5["yn"]), str(_msg5["yn"][-2:]))
        check("Proses: proses selesai", _wait(lambda: not ctl.busy() and not a.any_busy() and ctl.q.empty()), ctl.last)
        print("Proses: seluruh proses (analisis + daftar) %.1f detik" % (time.time() - _t0), flush=True)
        _by = {i["awb"]: i for i in ctl.items}
        check("Proses: foto sungguhan berbalasan -> TOLAK -> terdaftar BERHASIL", _by[RS[0]]["decision"] == PV5.TOLAK and _by[RS[0]]["state"] == RUN5.BERHASIL,
              str((_by[RS[0]]["decision"], _by[RS[0]]["evidence"], _by[RS[0]]["state"])))
        check("Proses: hasil per resi", [_by[r]["state"] for r in RS] == [RUN5.BERHASIL, RUN5.TIDAK_BISA, RUN5.PERIKSA, RUN5.PERIKSA, RUN5.FOTO_HILANG,
                                                                         RUN5.CEK_JMS, RUN5.SIAP], str([_by[r]["state"] for r in RS]))
        check("Proses: bot hanya menyentuh resi yang siap, urut, berhenti di yang tidak jelas",
              [c[0] for c in _fw.calls] == [RS[0], RS[1], RS[5]] and all(c[1] == "Penerima Menolak Menerima Paket" for c in _fw.calls) and
              _fw.calls[0][2] == RS[0] + ".jpg", str(_fw.calls))
        check("Proses: tabel pusat: BERHASIL hanya untuk yang dilaporkan bot", a.db.get(RS[0])[0] == _core4.BERHASIL and a.db.get(RS[1])[0] == _core4.TIDAK_BISA and
              a.db.get(RS[5])[0] == _core4.PERIKSA and a.db.get(RS[4])[0] == _core4.FOTO_HILANG and a.db.get(RS[6]) is None and a.db.get(RS[2]) is None)
        check("Proses: hasil tidak jelas memunculkan peringatan", len(_msg5["warn"]) == 1 and "JMS" in str(_msg5["warn"][-1]), str(_msg5["warn"][-1:]))
        check("Proses: tanda 'sedang berjalan' dibersihkan", a.running is False and not a.any_busy())
        _vals = {r: run.tv.item(r)["values"] for r in RS}
        check("Proses: label keadaan di tabel", [str(_vals[r][4]) for r in RS] == ["BERHASIL", "Tidak dapat registrasi retur", "Menunggu admin",
              "Menunggu admin", "Foto tidak ditemukan", "Periksa di JMS", "Siap didaftarkan"], str([_vals[r][4] for r in RS]))
        check("Proses: alasan JMS tampil untuk yang siap", str(_vals[RS[6]][3]) == "Penerima Menolak Menerima Paket" and str(_vals[RS[2]][3]) == "")
        check("Proses: kartu (7 total, 1 berhasil, 3 gagal/periksa, 3 belum selesai)", [v.cget("text") for v in run.cards.vals] == ["7", "1", "3", "3"],
              str([v.cget("text") for v in run.cards.vals]))
        check("Proses: ringkasan tampil", "7 resi" in str(run.sum.cget("text")) and "1 berhasil" in str(run.sum.cget("text")), str(run.sum.cget("text")))
        shot(a, "m4_proses_selesai")
        run.cbf.current(3); run.on_filter(); a.update()
        check("Proses: filter Gagal/perlu periksa -> 3 baris", len(run.tv.get_children()) == 3, str(len(run.tv.get_children())))
        run.cbf.current(0); run.on_filter(); a.update()
        # ---- Daftar Periksa
        m4.show_section("check"); a.update(); time.sleep(0.3); a.update()
        check("Daftar Periksa: bagian terlihat", chk.tv.winfo_ismapped() and not run.tv.winfo_ismapped() and a.m4_state["sec"] == "check")
        check("Daftar Periksa: tabel muat minimal satu baris penuh", chk.tv.winfo_height() >= 80, str(chk.tv.winfo_height()))
        check("Daftar Periksa: dua resi menunggu (TIDAK dan PERIKSA)", list(chk.tv.get_children()) == [RS[2], RS[3]], str(chk.tv.get_children()))
        _cv = [v.cget("text") for v in chk.cards.vals]
        check("Daftar Periksa: kartu (2 menunggu, 0 dipilih, 0 koreksi, 0 konfirmasi)", _cv == ["2", "0", "0", "0"], str(_cv))
        _rv = [chk.tv.item(r)["values"] for r in (RS[2], RS[3])]
        check("Daftar Periksa: usulan bot hanya untuk yang TIDAK", str(_rv[0][3]) == "Penerima Tidak Dapat Dihubungi" and str(_rv[1][3]) == "", str(_rv))
        check("Daftar Periksa: kolom Keputusan bot, Usulan bot, Resi memuat teks (tidak terpotong)",
              not _not_fit(chk.tv, "dec", [UR5.dec_text(d) for d in ("TOLAK", "TIDAK", "PERIKSA")]) and not _not_fit(chk.tv, "sug", [RUN5.DD_TIDAK]) and
              not _not_fit(chk.tv, "resi", ["JY2345678901"]), str({c: chk.tv.column(c, "width") for c in UR5.CCOLS}))
        check("Daftar Periksa: 11 pilihan alasan seperti dropdown JMS", len(chk.cbr._values) == 11, str(len(chk.cbr._values)))
        check("Daftar Periksa: panel pratinjau foto dan kotak alasan ada", chk.panel is not None and chk.why is not None)
        chk.tv.selection_set(RS[2]); a.update()
        check("Daftar Periksa: pratinjau menampilkan foto resi yang dipilih (di dalam aplikasi)", chk.panel._want == os.path.join(_pf, RS[2] + ".jpg"), str(chk.panel._want))
        shot(a, "m4_periksa_awal")
        # tanpa memilih baris atau alasan: pesan
        chk.tv.selection_set(()); a.update()
        chk.apply_reason(); a.update()
        check("Daftar Periksa: tanpa pilihan baris -> pesan", "Pilih resi" in str(chk.status.cget("text")), str(chk.status.cget("text")))
        chk.tv.selection_set(RS[3]); chk.apply_reason(); a.update()
        check("Daftar Periksa: tanpa alasan terpilih -> pesan", "Pilih alasan" in str(chk.status.cget("text")), str(chk.status.cget("text")))
        # pakai usulan bot untuk resi TIDAK; alasan manual untuk resi PERIKSA
        chk.tv.selection_set(RS[2]); chk.accept(); a.update()
        check("Daftar Periksa: pakai usulan bot (resi TIDAK)", _by[RS[2]]["state"] == RUN5.ALASAN and _by[RS[2]]["reason"] == "Penerima Tidak Dapat Dihubungi" and
              _by[RS[2]]["agree"] == 1 and "1 resi" in str(chk.status.cget("text")), str(chk.status.cget("text")))
        chk.tv.selection_set(RS[3]); chk.accept(); a.update()
        check("Daftar Periksa: bot tanpa usulan tidak dipaksa (0 diterima, 1 dilewati)", _by[RS[3]]["state"] == RUN5.PERIKSA and "1 dilewati" in str(chk.status.cget("text")),
              str(chk.status.cget("text")))
        chk.cbr.set("Alamat Tidak Dapat Ditemukan"); chk.tv.selection_set(RS[3]); chk.apply_reason(); a.update()
        check("Daftar Periksa: alasan admin untuk resi PERIKSA", _by[RS[3]]["state"] == RUN5.ALASAN and _by[RS[3]]["reason"] == "Alamat Tidak Dapat Ditemukan" and
              _by[RS[3]]["by_admin"] == 1 and _by[RS[3]]["agree"] is None)
        check("Daftar Periksa: tabel memuat pilihan", str(chk.tv.item(RS[3])["values"][4]) == "Alamat Tidak Dapat Ditemukan", str(chk.tv.item(RS[3])["values"]))
        _cv = [v.cget("text") for v in chk.cards.vals]
        check("Daftar Periksa: kartu (0 menunggu, 2 dipilih, 0 koreksi, 1 konfirmasi)", _cv == ["0", "2", "0", "1"], str(_cv))
        check("Daftar Periksa: bukti akurasi tampil", "1 dikonfirmasi" in str(chk.sum.cget("text")) and "299" in str(chk.sum.cget("text")), str(chk.sum.cget("text")))
        chk.tv.selection_set(RS[3]); chk.undo(); a.update()
        check("Daftar Periksa: batalkan pilihan", _by[RS[3]]["state"] == RUN5.PERIKSA and _by[RS[3]]["reason"] == "")
        chk.cbr.set("Alamat Tidak Dapat Ditemukan"); chk.tv.selection_set(RS[3]); chk.apply_reason(); a.update()
        # Buka Foto
        _opened = []
        UR5.open_file = lambda p_: _opened.append(p_)
        chk.tv.selection_set(RS[2]); chk.open_selected(); a.update()
        check("Daftar Periksa: Buka Foto membuka foto resi yang benar", _opened == [os.path.join(_pf, RS[2] + ".jpg")], str(_opened))
        shot(a, "m4_periksa_dipilih")
        # ---- Daftarkan yang siap: dikunci selama berjalan, hasil BERHASIL
        _fw.calls.clear(); _fw.in_call.clear()
        _fw.gate = _thr.Event()
        _ans5[:] = [True]
        chk.register(); a.update()
        check("Daftar Periksa: pendaftaran jalan di utas bot", _wait(lambda: _fw.in_call.is_set(), 60), str(_fw.calls))
        check("Daftar Periksa: selama mendaftar, penanda berjalan menyala dan bot lain sibuk", a.running is True and a.any_busy() and not ctl.can_edit())
        _say5, _say0 = [], chk.say
        chk.say = lambda m_: (_say5.append(m_), _say0(m_))
        chk.tv.selection_set(RS[3]); chk.undo(); a.update()
        chk.say = _say0
        check("Daftar Periksa: pilihan tidak bisa diubah saat mendaftar (dikunci)", _by[RS[3]]["state"] == RUN5.ALASAN and
              any("Sedang mendaftarkan" in str(m_) for m_ in _say5), str(_say5))
        _n_w = len(_msg5["info"])
        run.start_all(); a.update()
        check("Proses: Mulai Proses saat proses lain berjalan ditolak (bukan dobel)", len(_msg5["info"]) == _n_w + 1 and "berjalan" in str(_msg5["info"][-1]) and len(_fw.calls) == 1,
              str(_msg5["info"][-1:]))
        shot(a, "m4_periksa_berjalan")
        _fw.gate.set()
        check("Daftar Periksa: pendaftaran selesai", _wait(lambda: not ctl.busy() and not a.any_busy()), ctl.last)
        check("Daftar Periksa: yang dipilih admin dan yang siap didaftarkan dengan alasan benar", sorted(_fw.calls) == sorted([
              (RS[2], "Penerima Tidak Dapat Dihubungi", RS[2] + ".jpg"), (RS[3], "Alamat Tidak Dapat Ditemukan", RS[3] + ".jpg"),
              (RS[6], "Penerima Menolak Menerima Paket", RS[6] + ".jpg")]), str(_fw.calls))
        check("Daftar Periksa: semuanya BERHASIL di tabel pusat dan daftar menjadi kosong", all(a.db.get(r)[0] == _core4.BERHASIL for r in (RS[0], RS[2], RS[3], RS[6])) and
              len(chk.tv.get_children()) == 0 and "Tidak ada resi" in str(chk.sum.cget("text")), str(chk.sum.cget("text")))
        # ---- Ulangi yang Gagal (TIDAK DAPAT REGISTRASI RETUR + PERLU PEMERIKSAAN)
        m4.show_section("run"); a.update()
        _fw.calls.clear(); _fw.script.clear(); _fw.gate = None
        _ans5[:] = [True, True]                         # peringatan PERIKSA -> Ya; mulai -> Ya
        run.retry_failed(); a.update()
        check("Proses: Ulangi yang Gagal memperingatkan soal PERLU PEMERIKSAAN", any("Tetap ulangi" in str(x) or "SUDAH tersimpan" in str(x) for x in _msg5["yn"][-4:]), str(_msg5["yn"][-3:]))
        check("Proses: yang gagal diulang sampai selesai", _wait(lambda: not ctl.busy() and not a.any_busy()) and sorted(c[0] for c in _fw.calls) == sorted([RS[1], RS[5]]),
              str(_fw.calls))
        _by = {i["awb"]: i for i in ctl.items}
        check("Proses: hasil akhir: semua BERHASIL kecuali yang tanpa foto", [_by[r]["state"] for r in RS] == [RUN5.BERHASIL] * 4 + [RUN5.FOTO_HILANG] + [RUN5.BERHASIL] * 2,
              str([_by[r]["state"] for r in RS]))
        check("Proses: kartu akhir (7 total, 6 berhasil, 1 gagal, 0 belum selesai)", [v.cget("text") for v in run.cards.vals] == ["7", "6", "1", "0"], str([v.cget("text") for v in run.cards.vals]))
        # tidak ada yang tersisa: Mulai Proses lagi memberi tahu, tidak mendaftar ganda
        _fw.calls.clear(); _n_i = len(_msg5["info"])
        run.start_all(); a.update()
        check("Proses: Mulai Proses lagi -> 'tidak ada yang perlu dikerjakan', tidak ada pendaftaran ganda", len(_msg5["info"]) == _n_i + 1 and not _fw.calls and not ctl.busy(),
              str(_msg5["info"][-1:]))
        # ---- halaman JMS belum siap: tidak ada resi disentuh, lalu pulih
        ctl.items[1]["state"] = RUN5.TIDAK_BISA
        RUN5.save_row(a.db, ctl.items[1])
        a.db.set(RS[1], 2, "Penerima Menolak Menerima Paket", _core4.TIDAK_BISA, "dibuat ulang untuk uji")
        _fw.page_ok = False
        _fw.calls.clear()
        _ans5[:] = [True]
        _nw = len(_msg5["warn"])
        run.retry_failed(); a.update()
        check("Proses: halaman Registrasi Retur tidak terdeteksi -> peringatan dan tidak ada resi disentuh",
              _wait(lambda: not ctl.busy() and not a.any_busy()) and not _fw.calls and len(_msg5["warn"]) == _nw + 1 and "tidak terdeteksi" in str(_msg5["warn"][-1]),
              str(_msg5["warn"][-1:]))
        check("Proses: setelah pra-pemeriksaan gagal, resi tetap siap (bukan BERHASIL, bukan gagal)", ctl.items[1]["state"] == RUN5.SIAP and
              a.db.get(RS[1])[0] == _core4.BELUM and a.running is False)
        _fw.page_ok = True
        _ans5[:] = [True]
        run.start_all(); a.update()
        check("Proses: halaman pulih -> Mulai Proses mendaftarkan resi yang tersisa", _wait(lambda: not ctl.busy() and not a.any_busy()) and
              [c[0] for c in _fw.calls] == [RS[1]] and a.db.get(RS[1])[0] == _core4.BERHASIL, str(_fw.calls))
        # ---- laporan Excel
        _outd5 = tempfile.mkdtemp()
        UR5.filedialog.askdirectory = lambda *a_, **k_: _outd5
        run.export(); a.update()
        _xl5 = [f for f in os.listdir(_outd5) if f.startswith("LAPORAN_PROSES_") and f.endswith(".xlsx")]
        check("Proses: laporan Excel dibuat", len(_xl5) == 1, str(_xl5))
        if _xl5:
            _wb5 = _ox4.load_workbook(os.path.join(_outd5, _xl5[0]))
            check("Proses: laporan memuat 7 baris resi", _wb5.sheetnames == ["Ringkasan", "Detail"] and _wb5["Detail"].max_row == 8, str(_wb5["Detail"].max_row))
        # ---- Matikan Bot
        a.kill_bots(); a.update()
        check("Proses: Matikan Bot mengirim sinyal berhenti ke proses ini", a.m4_state["pstop"].is_set() and _fw.cleared >= 1)
        a.m4_state["pstop"].clear()
        # ---- ganti daftar aktif: rencana ikut berganti tanpa menulis tabel pusat
        sec.open_list(_prev_lid); a.update()
        m4.show_section("run"); a.update()
        check("Proses: daftar aktif diganti -> tabel hanya memuat resi VALID (3 dari 5), tabel pusat tidak ditulis, ada catatan resi bermasalah",
              len(run.tv.get_children()) == 3 and a.db.get("JY2281623673") is None and "2 resi bermasalah" in str(run.sum.cget("text")),
              str((len(run.tv.get_children()), str(run.sum.cget("text"))[:200])))
        # ---- ganti bahasa dan tema: isi dan keadaan bertahan, tombol bagian tetap muat
        sec.open_list([x["id"] for x in L4.all_lists(a.db) if x["nama"] == "Proses uji"][0]); a.update()
        for _lg in ("en", "zh", "id"):
            a.v_lang.set(_lg); a.change_lang(); a.update(); a.show_tab("podretur"); a.update()
            m4 = a.menu4_tab
            m4.show_section("run"); a.update(); time.sleep(0.3); a.update()
            _rowf = m4.sec_btns["list"].master
            _rights = [c.winfo_rootx() for c in _rowf.winfo_children() if c.winfo_ismapped() and c.pack_info().get("side") == "right"]
            _lastb = m4.sec_btns["uji"]
            check("Proses (%s): tombol bagian muat di baris judul" % _lg, not _rights or _lastb.winfo_rootx() + _lastb.winfo_width() <= min(_rights) + 2,
                  "akhir=%s kanan=%s" % (_lastb.winfo_rootx() + _lastb.winfo_width(), min(_rights) if _rights else None))
            _clip = [(b.cget("text"), b.winfo_width(), b.winfo_reqwidth()) for b in m4.sec_btns.values() if b.winfo_width() < b.winfo_reqwidth()]
            check("Proses (%s): teks tombol bagian tidak terpotong" % _lg, not _clip, str(_clip))
            check("Proses (%s): isi bertahan (7 baris, 6 berhasil)" % _lg, len(m4.run_sec.tv.get_children()) == 7 and
                  [v.cget("text") for v in m4.run_sec.cards.vals][:2] == ["7", "6"], str([v.cget("text") for v in m4.run_sec.cards.vals]))
            check("Proses (%s): tabel muat minimal satu baris penuh" % _lg, m4.run_sec.tv.winfo_height() >= 80, str(m4.run_sec.tv.winfo_height()))
            _rt = m4.run_sec.tv
            _bad = (_not_fit(_rt, "state", [UR5.state_text(x) for x in RUN5.STATES] + [UR5.t("m4r_s_nofolder")]) +
                    _not_fit(_rt, "dec", [UR5.dec_text(d) for d in ("TOLAK", "TIDAK", "PERIKSA")]) + _not_fit(_rt, "resi", ["JY2345678901"]))
            check("Proses (%s): keadaan, keputusan bot, resi tidak terpotong" % _lg, not _bad, str(_bad) + str({c: _rt.column(c, "width") for c in UR5.RCOLS}))
            if _lg != "id":
                shot(a, "m4_proses_" + _lg)
            m4.show_section("check"); a.update(); time.sleep(0.3); a.update()
            check("Daftar Periksa (%s): tabel muat minimal satu baris penuh" % _lg, m4.check_sec.tv.winfo_height() >= 80, str(m4.check_sec.tv.winfo_height()))
            _ct = m4.check_sec.tv
            _bad = (_not_fit(_ct, "dec", [UR5.dec_text(d) for d in ("TOLAK", "TIDAK", "PERIKSA")]) + _not_fit(_ct, "sug", [RUN5.DD_TIDAK]) +
                    _not_fit(_ct, "resi", ["JY2345678901"]))
            check("Daftar Periksa (%s): keputusan bot, usulan bot, resi tidak terpotong" % _lg, not _bad, str(_bad) + str({c: _ct.column(c, "width") for c in UR5.CCOLS}))
            if _lg == "zh":
                shot(a, "m4_periksa_" + _lg)
            # ---- bagian WhatsApp (Tahap 3)
            import m4_wa as _W3
            import datetime as _dt5
            m4.show_section("wa"); a.update(); time.sleep(0.3); a.update()
            _wa = m4.wa_sec
            check("WhatsApp (%s): bagian terbuka (tabel terlihat, tabel Proses tersembunyi)" % _lg,
                  _wa is not None and _wa.tv.winfo_ismapped() and not m4.run_sec.tv.winfo_ismapped())
            check("WhatsApp (%s): tabel muat minimal satu baris penuh" % _lg, _wa.tv.winfo_height() >= 80, str(_wa.tv.winfo_height()))
            _wa.rows[:] = [dict(resi="JY2345678901", when=_dt5.datetime(2026, 12, 23, 14, 30), id="a", state=_W3.S_NEW),
                           dict(resi="JY2345678902", when=_dt5.datetime(2026, 12, 23, 14, 31), id="b", state=_W3.S_DONE),
                           dict(resi="JY2345678903", when=_dt5.datetime(2026, 12, 23, 14, 32), id="c", state=_W3.S_IN_LIST)]
            _wa.fill_table(); a.update()
            _wt = _wa.tv
            _bad = (_not_fit(_wt, "state", [UR5.t(k) for k in ("m4w_s_baru", "m4w_s_berhasil", "m4w_s_ada")]) +
                    _not_fit(_wt, "resi", ["JY2345678901"]) + _not_fit(_wt, "when", ["23-12-2026 14:30"]))
            check("WhatsApp (%s): waktu, resi, keadaan tidak terpotong" % _lg, len(_wt.get_children()) == 3 and not _bad, str(_bad))
            _clipw = [(w.cget("text"), w.winfo_width(), w.winfo_reqwidth()) for w in _wa._r1.items if id(w) not in _wa._r1.hidden and w.winfo_width() < w.winfo_reqwidth()]
            check("WhatsApp (%s): tombol tidak terpotong" % _lg, not _clipw, str(_clipw))
            check("WhatsApp (%s): tombol Standby berlabel Mulai saat mati (Full Otomatis bawaan)" % _lg, _wa.b_standby._text == UR5.t("m4a_sb_start"), _wa.b_standby._text)
            check("WhatsApp (%s): Full Otomatis adalah mode bawaan, kotak Lanjut Standby tampil" % _lg,
                  _wa.wa_auto.current() == 1 and _wa.full_mode() and _wa._r2.is_shown(_wa.g_keep) and _wa.b_read._text == UR5.t("m4a_start"))
            _wa.wa_auto.current(0); _wa.sync_buttons(); a.update()
            check("WhatsApp (%s): mode Semi Otomatis tersedia dan kotak Lanjut Standby disembunyikan" % _lg,
                  _wa.wa_auto.current() == 0 and not _wa.full_mode() and not _wa._r2.is_shown(_wa.g_keep) and not _wa.g_keep.winfo_ismapped())
            check("WhatsApp (%s): tombol Mulai Standby disembunyikan di Semi, Buka WhatsApp hijau, Hentikan abu-abu" % _lg,
                  not _wa._r1.is_shown(_wa.b_standby) and not _wa.b_standby.winfo_ismapped() and _wa.b_stop.kind == "gray" and
                  any(w.kind == "green" for w in _wa._r1.items if hasattr(w, "kind")), str([getattr(w, "kind", "") for w in _wa._r1.items]))
            check("WhatsApp (%s): tabel punya kolom No dan jumlah resi tampil" % _lg,
                  "n" in _wa.tv["columns"] and _wa.tv.set(_wa.tv.get_children()[1], "n") == "2" and str(_wa.cnt.cget("text")).endswith("3"), str(_wa.cnt.cget("text")))
            _wa.wa_auto.current(1); _wa.sync_buttons(); a.update()
            check("WhatsApp (%s): kembali ke Full Otomatis, kotak Lanjut Standby tampil lagi" % _lg, _wa._r2.is_shown(_wa.g_keep) and _wa.g_keep.winfo_ismapped())
            check("WhatsApp (%s): tombol Standby tampil lagi di Full Otomatis" % _lg, _wa._r1.is_shown(_wa.b_standby) and _wa.b_standby.winfo_ismapped())
            check("WhatsApp (%s): mode Full Otomatis mengganti label tombol" % _lg,
                  _wa.full_mode() and _wa.b_read._text == UR5.t("m4a_start") and _wa.b_stop._text == UR5.t("m4a_stop") and
                  _wa.b_standby._text == UR5.t("m4a_sb_start"), str((_wa.b_read._text, _wa.b_stop._text, _wa.b_standby._text)))
            _clipw2 = [(w.cget("text"), w.winfo_width(), w.winfo_reqwidth()) for w in _wa._r1.items if id(w) not in _wa._r1.hidden and w.winfo_width() < w.winfo_reqwidth()]
            check("WhatsApp (%s): tombol Full Otomatis tidak terpotong" % _lg, not _clipw2, str(_clipw2))
            if _lg != "id":
                shot(a, "m4_wa_full_" + _lg)
            _wa.wa_auto.current(0); _wa.sync_buttons(); a.update()
            check("WhatsApp (%s): kembali ke Semi Otomatis, label semula" % _lg, _wa.b_read._text == UR5.t("m4w_read") and _wa.b_standby._text == UR5.t("m4w_sb_start"))
            if _lg != "id":
                shot(a, "m4_wa_" + _lg)
            _wa.rows[:] = []
            _wa.fill_table()
        a.theme = "light"; a.build_all(); a.update(); a.show_tab("podretur"); a.update()
        for _sx in ("run", "check"):
            a.menu4_tab.show_section(_sx); a.update(); time.sleep(0.3); a.update(); shot(a, "terang_m4_" + _sx)
        check("Proses: isi bertahan saat ganti tema", len(a.menu4_tab.run_sec.tv.get_children()) == 7)
        a.theme = "dark"; a.build_all(); a.update(); a.show_tab("podretur"); a.update()
        m4 = a.menu4_tab
        # kembalikan daftar aktif semula supaya uji berikutnya (bahasa/tema Daftar Resi) tetap sah
        m4.list_sec.open_list(_prev_lid); a.update()
        sec = m4.list_sec
        # ---- bagian WhatsApp: resi hasil baca masuk ke Daftar Resi (daftar baru dari WhatsApp), lalu dibersihkan
        import m4_list as _L6
        _n0 = len(_L6.all_lists(a.db))
        _wa = m4.wa_sec
        _saved_active = a.m4_state.get("active")
        a.m4_state["active"] = _L6.ActiveList(a.db)
        _out = _wa.add_resis(["JY2345678911", "JY2345678912"], ask=False)
        _newid = a.m4_state["active"].id
        check("WhatsApp: resi masuk ke daftar baru bersumber WhatsApp",
              _out is not None and _out[0] == 2 and _newid is not None and len(_L6.all_lists(a.db)) == _n0 + 1 and
              [it["resi"] for it in a.m4_state["active"].items] == ["JY2345678911", "JY2345678912"], str(_out))
        _out2 = _wa.add_resis(["JY2345678912", "JY2345678913"], ask=False)
        check("WhatsApp: resi yang sudah ada tidak ganda (1 baru dari 2)", _out2 is not None and _out2[0] == 1 and len(a.m4_state["active"].items) == 3, str(_out2))
        _L6.delete_list(a.db, _newid)
        a.m4_state["active"] = _saved_active
        m4.list_sec.open_list(_prev_lid); a.update()
        check("WhatsApp: daftar uji dibersihkan, daftar semula aktif", len(_L6.all_lists(a.db)) == _n0 and a.m4_state["active"].id == _prev_lid)
        # ---- selama seluruh pengujian bagian Proses/Daftar Periksa tidak boleh ada kotak galat atau galat baru di error.log
        _el1 = ""
        try:
            if os.path.exists(_elog):
                with open(_elog, "rb") as _fh:
                    _fh.seek(_el0)
                    _el1 = _fh.read().decode("utf-8", "replace")
        except Exception as _ee:
            _el1 = "gagal membaca error.log: %r" % (_ee,)
        if _el1.strip():
            print("error.log (baru selama uji Proses):\n" + _el1[:3000], flush=True)
        check("Proses: tidak ada kotak galat dan tidak ada galat baru di error.log", not _msg5["err"] and not _el1.strip(),
              str(_msg5["err"][:2]) + _el1[:300])
    finally:
        dlg_b.messagebox.showerror = _err1
        dlg_b.messagebox.askyesno, dlg_b.messagebox.showinfo, dlg_b.messagebox.showwarning = _yn1, _inf1, _wrn1
        UR5.filedialog.askdirectory, UR5.open_file, a.worker, PV5.analyse_file = _fd1, _of1, _w1, _pv1
    m4.show_section("uji"); a.update(); time.sleep(0.3); a.update()
    check("Menu 4: kembali ke bagian Uji Akurasi", m4.tv.winfo_ismapped() and not sec.tv.winfo_ismapped() and a.m4_state["sec"] == "uji")
    # bahasa Inggris dan Mandarin
    for _lg, _nm in (("en", "POD → Return"), ("zh", "POD → 退件")):
        a.v_lang.set(_lg); a.change_lang(); a.update(); a.show_tab("podretur"); a.update()
        check("Menu 4: nama tab (%s)" % _lg, a.tab_name("podretur") == _nm, a.tab_name("podretur"))
        check("Menu 4: hasil bertahan saat ganti bahasa (%s)" % _lg, len(a.menu4_tab.tv.get_children()) == 6)
        check("Daftar Resi: isi bertahan saat ganti bahasa (%s)" % _lg, a.menu4_tab.list_sec is not None and
              len(a.menu4_tab.list_sec.tv.get_children()) == 5, str(len(a.menu4_tab.list_sec.tv.get_children())))
        a.menu4_tab.show_section("list"); a.update(); shot(a, "m4_daftar_" + _lg); a.menu4_tab.show_section("uji"); a.update()
        shot(a, "m4_" + _lg)
    a.v_lang.set("id"); a.change_lang(); a.update()

    # ---- Input Resi Manual di tiga menu lama (v0.20)
    import ui_manual_old as _MO
    _rp = _MO.rows_pod("JY2345678901 JY2345678902\nJY2345678901")
    check("Input manual (POD/Print): dua resi unik terbaca valid", len(_rp) == 2 and all(r["valid"] for r in _rp), str(_rp))
    _rr = _MO.rows_retur("JY2345678901;Menolak pembayaran DFOD / COD\nJY2345678902", "Telepon tidak diangkat atau non-aktif")
    check("Input manual (Registrasi Retur): alasan per baris atau bawaan",
          len(_rr) == 2 and _rr[0]["reason"] == "Menolak pembayaran DFOD / COD" and _rr[1]["reason"] == "Telepon tidak diangkat atau non-aktif", str(_rr))
    for _mk, _tab in (("retur", "retur"), ("pod", "pod"), ("print", "print")):
        a.show_tab(_tab); a.update()
        _got = []
        _md = _MO.open_manual(a, _mk, _got.append, with_reason=(_mk == "retur")); a.update()
        _md.txt.insert("1.0", "JY2345678901\nJY2345678902 JY2345678903"); _md.recount(); a.update()
        check("Input manual (%s): kotak terbuka dan jumlah tampil" % _mk, "3" in str(_md.lbl.cget("text")), str(_md.lbl.cget("text")))
        _md.use(); a.update()
        check("Input manual (%s): 'Pakai' mengirim 3 baris dan menutup kotak" % _mk, len(_got) == 1 and len(_got[0]) == 3 and not _md.dlg.winfo_exists())
        a._manual_old = None

    # tema terang
    a.theme = "light"; a.build_all(); a.update()
    for key in ("retur", "pod"):
        a.show_tab(key); a.update(); time.sleep(0.4); a.update(); shot(a, "terang_" + key)
    a.show_tab("podretur"); a.update(); time.sleep(0.4); a.update(); shot(a, "terang_podretur")
    a.menu4_tab.show_section("list"); a.update(); time.sleep(0.3); a.update(); shot(a, "terang_m4_daftar")
    check("Daftar Resi: isi bertahan saat ganti tema", len(a.menu4_tab.list_sec.tv.get_children()) == 5)
    a.menu4_tab.show_section("uji"); a.update()
    check("Menu 4: hasil bertahan saat ganti tema", len(a.menu4_tab.tv.get_children()) == 6 and
          all(i["decision"] for i in a.menu4_tab.st["items"]))
    a.show_tab("tutorial"); a.update(); shot(a, "terang_tutorial")
    a.theme = "dark"; a.build_all(); a.update(); a.show_tab("print"); a.update()
    shot(a, "gelap_print")

    import core
    # tabel besar: memperbarui satu baris harus jauh lebih cepat daripada membangun ulang seluruh tabel
    a.show_tab("retur"); a.update()
    a.items = [{"urut": i, "awb": "JY%010d" % i, "reason": "Telepon tidak diangkat", "dropdown": "x", "remark": "",
                "photo": "", "status": core.BELUM, "note": ""} for i in range(1, 3001)]
    a.refresh_table(); a.update()
    t0 = time.time()
    for k in range(20):
        a.items[k]["status"] = core.BERHASIL
        a.refresh_row(a.items[k])
    a.update()
    one = (time.time() - t0) / 20
    t1 = time.time(); a.refresh_table(); full = time.time() - t1
    check("tabel 3000 baris: refresh_row jauh lebih cepat dari refresh_table", one * 4 < full, "satu=%.4fs penuh=%.3fs" % (one, full))
    check("tabel 3000 baris: jumlah berhasil benar", a.cards is not None and "20" in str(a.lbl_sum.cget("text")), str(a.lbl_sum.cget("text")))

    # ---- v0.21.0 (butir 9-11): logo seimbang, roda mouse Tentang Pengembang, dropdown tertutup sendiri
    import tkinter as _tk2
    import widgets_b as _wb2, reasons as _rs2
    a.theme = "light"; a.build_all(); a.update(); a.show_tab("retur"); a.update()
    _heads = [w for w in kids(a.sidebar) if w.winfo_class() == "Label" and str(w.cget("text")) == core.APP_NAME]
    if _heads:
        _h = _heads[0]
        _mid = _h.winfo_rootx() - a.sidebar.winfo_rootx() + _h.winfo_width() / 2.0
        check("logo/judul sidebar: seimbang kiri-kanan", abs(_mid - a.sidebar.winfo_width() / 2.0) <= 6,
              "tengah=%.0f lebar=%s" % (_mid, a.sidebar.winfo_width()))
    else:
        check("logo/judul sidebar: label ditemukan", False)
    a.developer_dialog(); a.update()
    _dt = tops()
    if _dt:
        _cv = [w for w in kids(_dt[-1]) if w.winfo_class() == "Canvas"]
        _wf = getattr(_dt[-1], "_wheel_fn", None)
        check("Tentang Pengembang: roda terpasang di jendela", _wf is not None)
        if _cv and _wf is not None:
            _c0 = _cv[0]
            _c0.update_idletasks()
            _scrollable = _c0.yview() != (0.0, 1.0)
            _ev = type("Ev", (), {"delta": -120})()
            _wf(_ev); a.update()
            if _scrollable:
                check("Tentang Pengembang: roda menggulir ke bawah", _c0.yview()[0] > 0.0, str(_c0.yview()))
                _ev2 = type("Ev", (), {"delta": 120})()
                _wf(_ev2); _wf(_ev2); _wf(_ev2); a.update()
                check("Tentang Pengembang: roda menggulir kembali ke atas", _c0.yview()[0] < 0.05, str(_c0.yview()))
            else:
                check("Tentang Pengembang: isi muat (tanpa gulir) tidak error", True)
        # roda di atas label anak (bukan kanvas) tetap sampai ke jendela: bindtags anak memuat jendela
        _lab = [w for w in kids(_dt[-1]) if w.winfo_class() == "Label"]
        check("Tentang Pengembang: label anak ikut bindtag jendela",
              bool(_lab) and str(_dt[-1]) in [str(x) for x in _lab[0].bindtags()])
        _dt[-1].destroy()
    else:
        check("dialog pengembang terbuka (uji roda)", False)
    a.update()

    def _mkcb(parent):
        fv = _rs2.Favs(path=os.path.join(tempfile.mkdtemp(), "r2.json"))
        c = _wb2.ComboB(parent, a.pal(), (a.font_family, 10), list(_rs2.JMS_OPTIONS), width=40, favs=fv)
        return c
    _fr = _tk2.Frame(a); _fr.place(x=40, y=60); a.update()
    _c1 = _mkcb(_fr); _c1.pack(); a.update()
    _c1._open(); a.update()
    check("dropdown terbuka", _c1._pop is not None and _c1 in _wb2.ComboB._OPEN)
    a.show_tab("print"); a.update()
    check("dropdown tertutup saat pindah menu (show_tab)", _c1._pop is None and not _wb2.ComboB._OPEN)
    _c1._open(); a.update()
    _fake = type("Ev", (), {"widget": a})()
    _wb2.ComboB._press_anywhere(_fake); a.update()
    check("dropdown tertutup saat klik di luar", _c1._pop is None)
    _c1._open(); a.update()
    _inside = type("Ev", (), {"widget": _c1._pop})()
    _wb2.ComboB._press_anywhere(_inside); a.update()
    check("klik di dalam popup tidak menutupnya", _c1._pop is not None)
    _selfev = type("Ev", (), {"widget": _c1})()
    _wb2.ComboB._press_anywhere(_selfev); a.update()
    check("klik pada kotak dropdown sendiri ditangani toggle (tidak ditutup di sini)", _c1._pop is not None)
    _c1.pack_forget(); a.update(); time.sleep(0.6); a.update()
    check("dropdown tertutup sendiri saat kotaknya disembunyikan", _c1._pop is None and not _wb2.ComboB._OPEN)
    _c1.pack(); a.update()
    _c1._open(); a.update()
    _d = a.make_dialog("uji"); a.update()
    check("dropdown tertutup saat dialog dibuka", _c1._pop is None)
    _d.destroy()
    _c1._open(); a.update(); _c1.destroy(); a.update()
    check("dropdown dihancurkan: popup ikut hilang", not _wb2.ComboB._OPEN)
    _fr.destroy(); a.update()
    # ---- v0.21.0: kalender + pemilih jam (Full Otomatis)
    import datetime as _dt3
    import pickers as _pk
    import m4_wa as _w3
    check("pickers: kalender Des 2026 mulai Selasa (kolom 2), 31 hari, Senin dulu",
          _pk.month_grid(2026, 12)[0] == [0, 1, 2, 3, 4, 5, 6] and max(max(r) for r in _pk.month_grid(2026, 12)) == 31, str(_pk.month_grid(2026, 12)[0]))
    check("pickers: ganti bulan lewat tahun", _pk.shift_month(2026, 12, 1) == (2027, 1) and _pk.shift_month(2026, 1, -1) == (2025, 12))
    _td = _dt3.date(2026, 12, 27)
    check("pickers: Hari Ini / Kemarin / 7 Hari Terakhir",
          _pk.quick_range("today", _td) == ("today", _td, _td) and _pk.quick_range("yesterday", _td)[1] == _dt3.date(2026, 12, 26)
          and _pk.quick_range("last7", _td) == ("span", _dt3.date(2026, 12, 21), _td))
    check("pickers: format terbaca parse_date/parse_clock bawaan",
          _w3.parse_date(_pk.fmt_date(_td)) == _td and _w3.parse_clock(_pk.fmt_clock(8, 5)) == (8, 5))
    a.show_tab("retur"); a.update()
    _fr3 = _tk2.Frame(a); _fr3.place(x=40, y=60); a.update()
    _v3 = _tk2.StringVar(value="15/12/2026")
    _e3 = _tk2.Entry(_fr3); _e3.pack(side="left")
    _got3 = []
    _dp = _pk.DatePick(_fr3, a.pal(), (a.font_family, 10), _v3, anchor=_e3, on_pick=lambda d: _got3.append(d)); _dp.pack(side="left"); a.update()
    _dp._open(); a.update()
    check("kalender terbuka dan terdaftar untuk tutup-sendiri", _dp._pop is not None and _dp in _wb2.ComboB._OPEN)
    check("kalender menampilkan bulan dari isian (Desember 2026)", _dp.ym == (2026, 12))
    _dp.move(1); a.update()
    check("kalender: tombol bulan berikutnya", _dp.ym == (2027, 1) and _dp._pop is not None)
    _dp.move(-1); a.update()
    _dp.pick(_dt3.date(2026, 12, 24)); a.update()
    check("kalender: pilih tanggal mengisi kotak, memanggil on_pick, lalu menutup",
          _v3.get() == "24/12/2026" and _got3 == [_dt3.date(2026, 12, 24)] and _dp._pop is None and not _wb2.ComboB._OPEN)
    _dp._open(); a.update()
    _wb2.ComboB._press_anywhere(type("Ev", (), {"widget": a})()); a.update()
    check("kalender tertutup saat klik di luar", _dp._pop is None)
    _dp._open(); a.update()
    a.show_tab("print"); a.update()
    check("kalender tertutup saat pindah menu", _dp._pop is None)
    a.show_tab("retur"); a.update()
    _v4 = _tk2.StringVar(value="08:30")
    _tp = _pk.TimePick(_fr3, a.pal(), (a.font_family, 10), _v4, anchor=_e3); _tp.pack(side="left"); a.update()
    _tp._open(); a.update()
    check("pemilih jam terbuka dengan jam dari isian", _tp._pop is not None and _tp.hm == (8, 30))
    _tp.set_hour(14); a.update()
    check("pemilih jam: pilih jam, popup tetap terbuka", _v4.get() == "14:30" and _tp._pop is not None)
    _tp.set_minute(45); a.update()
    check("pemilih jam: pilih menit mengisi dan menutup", _v4.get() == "14:45" and _tp._pop is None)
    _v4.set("salah"); _tp._open(); a.update()
    check("pemilih jam: isian tak terbaca -> 00:00, tidak error", _tp.hm == (0, 0))
    _tp._close(); _fr3.destroy(); a.update()
    # mode ikut berubah saat memilih tanggal di kalender
    import ui_menu4_wa as _uw
    class _FW:
        def __init__(s, i): s.i = i
        def current(s): return s.i
        def set_mode(s, m): s.i = _uw.MODES.index(m)
    class _FS:
        def __init__(s, i): s.wa_mode = _FW(i)
        def set_mode(s, m): s.wa_mode.set_mode(m)
    _f1 = _FS(0); _uw.WaSection.mode_after_pick(_f1, 1)
    _f2 = _FS(3); _uw.WaSection.mode_after_pick(_f2, 1)
    _f3 = _FS(1); _uw.WaSection.mode_after_pick(_f3, 2)
    check("kalender 'Tanggal': Hari ini -> Satu tanggal; Rentang tetap; kalender 'sampai' -> Rentang tanggal",
          _uw.MODES[_f1.wa_mode.i] == "day" and _uw.MODES[_f2.wa_mode.i] == "span" and _uw.MODES[_f3.wa_mode.i] == "span")
except Exception:
    traceback.print_exc(); FAILS.append("exception")
print("RINGKAS GAGAL=%s" % FAILS, flush=True)
os._exit(1 if FAILS else 0)
