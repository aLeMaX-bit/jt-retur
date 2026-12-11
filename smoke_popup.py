"""Uji nyata di Windows + Chrome: penutup popup, deteksi Chrome hidup, dan Atur Ulang Chrome."""
import os
import sys
import tempfile
import time

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


import core
import automation
from playwright.sync_api import sync_playwright

FORM = """
<div style="position:absolute;left:223px;top:235px"><input style="width:150px;height:24px">
 <button id=cari style="margin-left:15px;background:#c8001e;color:#fff;border:0;padding:6px 14px">%(cari)s</button></div>
<div style="position:absolute;left:1000px;top:660px">
 <button id=simpan style="background:#c8001e;color:#fff;border:0;padding:7px 14px">%(simpan)s</button>
 <button id=simpan2 style="background:#c8001e;color:#fff;border:0;padding:7px 14px">%(simpan2)s</button></div>
"""
CENTER = """
<div data-pop style="position:fixed;left:0;top:0;width:100%%;height:100%%;background:rgba(0,0,0,.5)">
 <div style="position:fixed;left:518px;top:328px;width:330px;height:151px;background:#fff;border-radius:6px">
  <div style="padding:22px 50px 0">%(title)s</div>
  <div style="padding:8px 50px;color:#999;font-size:12px">Anda memiliki 2 AWB yang PUSAT DISPATCH, harap segera ditangani!</div>
  <button id=%(id)s style="position:absolute;right:12px;bottom:12px;background:#e60012;color:#fff;border:0;padding:6px 14px;font-size:11px">%(btn)s</button>
 </div></div>"""
NOTIF = """
<div data-pop id=panel style="position:fixed;right:20px;top:130px;width:305px;background:#fff">
 <div class=card style="padding:10px;border-bottom:1px solid #ddd"><div>%(t1)s</div><div style="color:#c00;font-size:11px">[HQ] Ada nomor pelacakan untuk audit berat</div>
  <div style="text-align:right"><button id=d1 style="border:1px solid #999;color:#666;background:#fff">%(detail)s</button>
  <button id=m1 style="border:1px solid #c8001e;color:#c8001e;background:#fff;margin-left:6px">%(ok)s</button></div></div>
 <div class=card style="padding:10px"><div>%(t2)s</div><div style="color:#c00;font-size:11px">[HQ] Anda Memiliki 66 waybill yang akan</div>
  <div style="text-align:right"><button id=d2 style="border:1px solid #999;color:#666;background:#fff">%(detail)s</button>
  <button id=m2 style="border:1px solid #c8001e;color:#c8001e;background:#fff;margin-left:6px">%(ok)s</button></div></div></div>"""
BASE = ("<html><body style='margin:0;background:#f0f0f0'><script>window.clicks=[];"
        "function hook(){document.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{window.clicks.push(b.id);"
        "let p=b.closest('[data-pop]'); if(p && !b.closest('#panel')) p.remove(); else if(b.closest('.card')) b.closest('.card').remove();}));}"
        "</script>%s<script>hook()</script></body></html>")
F_ID = dict(cari="Cari", simpan="Simpan", simpan2="Simpan dan Tambah Baru")
F_ZH = dict(cari="查询", simpan="保存", simpan2="保存并新增")
F_TR = dict(cari="Pertanyaan", simpan="menyimpan", simpan2="Simpan dan tambahkan")
ATT = """<div data-pop style="position:fixed;left:400px;top:200px;width:560px;height:360px;background:#fff">
 <div>%(t)s</div><div>Klik untuk Upload</div><input type=file><button id=att style="position:absolute;right:12px;bottom:12px;background:#e60012;color:#fff;border:0;padding:6px 14px">%(b)s</button></div>"""
RATE = """<div data-pop style="position:fixed;left:518px;top:328px;width:330px;height:151px;background:#fff">
 <button id=bx class="el-dialog__headerbtn" style="position:absolute;right:6px;top:6px">x</button>
 <div>Silakan beri penilaian untuk DP ini</div><span class="el-rate">*****</span>
 <button id=bk style="position:absolute;right:12px;bottom:12px;background:#e60012;color:#fff;border:0;padding:6px 14px">Kirim</button></div>"""
FORMBOX = """<div data-pop style="position:fixed;left:518px;top:328px;width:330px;height:200px;background:#fff">
 <div>Isi alasan penolakan dengan lengkap sebelum melanjutkan</div><textarea></textarea>
 <button id=bf style="position:absolute;right:12px;bottom:12px;background:#e60012;color:#fff;border:0;padding:6px 14px">Kirim</button></div>"""
DELBOX = """<div data-pop style="position:fixed;left:518px;top:328px;width:330px;height:151px;background:#fff">
 <div>Hapus data ini? Tindakan tidak dapat dibatalkan.</div>
 <button id=bd style="position:absolute;right:12px;bottom:12px;background:#e60012;color:#fff;border:0;padding:6px 14px">Hapus</button></div>"""

CASES = []
for lang, form, title, btn, t1, t2, detail, ok in [
        ("Indonesia", F_ID, "【调度】", "确认", "[Notifikasi Selisih Berat]", "[Reminder Over SLA]", "Detail", "Mengerti"),
        ("Inggris", F_ID, "【Delivery】", "Confirm", "[Weight Check Reminder]", "[Reminder Over SLA]", "Detail", "知道了"),
        ("Mandarin", F_ZH, "【调度】", "确认", "【重量稽查提醒】", "[Reminder Over SLA]", "查看", "知道了"),
        ("Mandarin>Chrome", F_TR, "[Menugaskan]", "mengonfirmasi", "[Pengingat Pemeriksaan Berat]", "[Pengingat Mengenai SLA]", "Memeriksa", "tahu"),
        ("Inggris>Chrome", F_TR, "[Menugaskan]", "mengonfirmasi", "[Pengingat Pemeriksaan Berat]", "[Pengingat Mengenai SLA]", "Detail", "tahu")]:
    CASES.append(("popup tengah (%s)" % lang, BASE % (FORM % form + CENTER % dict(title=title, id="pc", btn=btn)), ["pc"]))
    CASES.append(("notifikasi kanan atas (%s)" % lang, BASE % (FORM % form + NOTIF % dict(t1=t1, t2=t2, detail=detail, ok=ok)), ["m1", "m2"]))
CASES += [
    ("popup tengah + notifikasi bersamaan", BASE % (FORM % F_ID + CENTER % dict(title="【调度】", id="pc", btn="确认")
        + NOTIF % dict(t1="[A]", t2="[B]", detail="Detail", ok="Mengerti")), ["pc", "m1", "m2"]),
    ("Lampiran (Indonesia) tidak disentuh", BASE % (FORM % F_ID + ATT % dict(t="Manajemen Lampiran", b="Konfirmasi")), []),
    ("Lampiran (Mandarin) tidak disentuh", BASE % (FORM % F_ZH + ATT % dict(t="附件管理", b="确定")), []),
    ("penilaian: hanya tombol X", BASE % (FORM % F_ID + RATE), ["bx"]),
    ("kotak berisi isian tidak disentuh", BASE % (FORM % F_ID + FORMBOX), []),
    ("kotak Hapus tidak disentuh", BASE % (FORM % F_ID + DELBOX), []),
    ("tombol formulir (Cari/Simpan) tidak disentuh", BASE % (FORM % F_ID), []),
]

with sync_playwright() as pw:
    try:
        ctx = pw.chromium.launch_persistent_context(core.PROFILE_DIR, channel="chrome", headless=False)
    except Exception as e:
        print("Chrome tidak tersedia, uji dilewati:", str(e)[:120])
        sys.exit(0)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_viewport_size({"width": 1366, "height": 768})
    JS = automation.Worker.JS_POPUP
    for name, html, want in CASES:
        page.set_content(html)
        acts = []
        for _ in range(8):
            r = page.evaluate(JS)
            if not r:
                break
            acts.append(r["action"])
            if r["action"] == "none":
                break
        clicks = page.evaluate("window.clicks")
        check("popup: " + name, clicks == want, "klik=%s aksi=%s" % (clicks, acts))
    # mode kering (dry) tidak boleh mengklik
    page.set_content(BASE % (FORM % F_ID + CENTER % dict(title="【调度】", id="pc", btn="确认")))
    r = page.evaluate(JS, True)
    check("mode periksa tidak mengklik", bool(r) and page.evaluate("window.clicks") == [], str(r))

    # ---- v0.17.0: Mode Tahan Latar + Jendela Mengambang di Chrome asli ----
    import ctypes
    import keepalive
    from ctypes import wintypes
    u = ctypes.windll.user32
    pids = keepalive.profile_pids(core.PROFILE_DIR)
    check("keepalive: PID Chrome aplikasi ditemukan", len(pids) >= 1, str(pids[:3]))
    check("keepalive: bebas pembatasan daya untuk Chrome aplikasi", any(keepalive.no_power_throttle(p) for p in pids))
    wins = keepalive._windows(pids)
    check("keepalive: jendela Chrome aplikasi ditemukan", len(wins) >= 1, str(len(wins)))
    n = keepalive.float_windows(core.PROFILE_DIR, True)
    print('INFO  float_windows mengubah %s jendela' % n, flush=True)
    time.sleep(0.8)
    r = wintypes.RECT()
    if wins:
        u.GetWindowRect(wins[0], ctypes.byref(r))
        topmost = bool(u.GetWindowLongW(wins[0], -20) & 0x8)
        _, _, W, H = keepalive._workarea()
        check("Jendela Mengambang: selalu di atas", topmost)
        check("Jendela Mengambang: lebih kecil dari layar", (r.right - r.left) <= W * 0.6 + 4 and (r.bottom - r.top) <= H * 0.65 + 4,
              "%dx%d dari %dx%d" % (r.right - r.left, r.bottom - r.top, W, H))
        keepalive.float_windows(core.PROFILE_DIR, False)
        time.sleep(0.8)
        check("Jendela Normal: tidak lagi di atas", not (u.GetWindowLongW(wins[0], -20) & 0x8))
    # halaman dianggap terlihat walau jendela di-minimize (bandingkan tanpa dan dengan skrip)
    if wins:
        page.goto("data:text/html,<p>a</p>")
        u.ShowWindow(wins[0], 6)  # SW_MINIMIZE
        time.sleep(1.2)
        raw = page.evaluate("document.visibilityState")
        u.ShowWindow(wins[0], 9)
        time.sleep(0.6)
        ctx.add_init_script(keepalive.VISIBLE_JS)
        page.goto("data:text/html,<p>b</p>")
        u.ShowWindow(wins[0], 6)
        time.sleep(1.2)
        vis = page.evaluate("document.visibilityState")
        print("INFO  visibilityState saat minimize: tanpa skrip=%s, dengan skrip=%s" % (raw, vis), flush=True)
        check("Halaman tetap 'visible' saat Chrome di-minimize (skrip init)", vis == "visible", "tanpa=%s dengan=%s" % (raw, vis))
        u.ShowWindow(wins[0], 9)

    # Chrome hidup / mati
    w = automation.Worker()
    w.ctx = ctx
    check("browser_alive saat Chrome hidup", w.browser_alive() is True)
    n = automation.kill_app_chrome()
    check("kill_app_chrome mengakhiri proses", n >= 1, "jumlah=%s" % n)
    time.sleep(1.5)
    check("browser_alive setelah Chrome diakhiri = False", w.browser_alive() is False)
    w.ctx = None
    # sesudah itu, Chrome bisa dibuka lagi dengan profil yang sama
    try:
        ctx2 = pw.chromium.launch_persistent_context(core.PROFILE_DIR, channel="chrome", headless=False)
        check("Chrome dapat dibuka lagi setelah diatur ulang", True)
        ctx2.close()
    except Exception as e:
        check("Chrome dapat dibuka lagi setelah diatur ulang", False, str(e)[:150])

print("RINGKAS GAGAL=%s" % FAILS, flush=True)
sys.exit(1 if FAILS else 0)
