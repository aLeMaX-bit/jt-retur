"""Uji asap GUI di Windows (dijalankan oleh GitHub Actions): membuka aplikasi sungguhan, berpindah tab,
membuka dialog, menguji salin per sel, mengambil tangkapan layar (dicetak sebagai base64 ke log)."""
import base64, io, os, sys, tempfile, traceback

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
    a.theme = "dark"; a.build_all(); a.update(); a.show_tab("print"); a.update()
    shot(a, "gelap_print")
except Exception:
    traceback.print_exc(); FAILS.append("exception")
print("RINGKAS GAGAL=%s" % FAILS, flush=True)
os._exit(1 if FAILS else 0)
