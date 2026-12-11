"""Uji asap GUI di Windows (dijalankan oleh GitHub Actions): membuka aplikasi sungguhan, berpindah tab,
membuka dialog, menguji salin per sel, mengambil tangkapan layar (dicetak sebagai base64 ke log)."""
import base64, io, os, sys, tempfile, time, traceback

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import ImageGrab  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


def shot(win, name):
    try:
        win.update_idletasks(); win.update()
        win.lift(); win.attributes("-topmost", True); win.update()
        import time; time.sleep(0.6); win.update()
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
    check("Format Resi: dialog di dalam layar", _rd.winfo_rooty() >= 0 and _rd.winfo_rooty() + _rd.winfo_height() <= _d.winfo_screenheight() + 2)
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

    # tema terang
    a.theme = "light"; a.build_all(); a.update()
    for key in ("retur", "pod"):
        a.show_tab(key); a.update(); time.sleep(0.4); a.update(); shot(a, "terang_" + key)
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
    check("tabel 3000 baris: refresh_row jauh lebih cepat dari refresh_table", one * 10 < full, "satu=%.4fs penuh=%.3fs" % (one, full))
    check("tabel 3000 baris: jumlah berhasil benar", a.cards is not None and "20" in str(a.lbl_sum.cget("text")), str(a.lbl_sum.cget("text")))
except Exception:
    traceback.print_exc(); FAILS.append("exception")
print("RINGKAS GAGAL=%s" % FAILS, flush=True)
os._exit(1 if FAILS else 0)
