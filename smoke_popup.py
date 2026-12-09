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

HTML = """
<html><body>
<div id=main><button>Cari</button></div>
<script>window.clicks=[];
function pop(html){const d=document.createElement('div');d.innerHTML=html;document.body.appendChild(d.firstElementChild);}
function hook(el,label){el.addEventListener('click',()=>{window.clicks.push(label);let p=el.closest('[data-pop]');if(p)p.remove();});}
</script></body></html>
"""

CASES = {
    "el-dialog Reminder Over SLA": ("""<div data-pop class="el-dialog" style="position:fixed;top:50px;left:50px;width:400px;height:200px;background:#fff">
        <div>Reminder Over SLA</div><button class="el-button" id=b1>Detail</button><button class="el-button" id=b2>Mengerti</button></div>""",
        ["b2"], "mengerti"),
    "popup bertampilan lain (div melayang)": ("""<div data-pop style="position:fixed;z-index:2500;top:80px;left:80px;width:360px;height:160px;background:#eee">
        <div>Penjadwalan pengambilan</div><span>Ada jadwal baru</span><button id=b3>Konfirmasi</button></div>""",
        ["b3"], "konfirmasi"),
    "rating: tutup X, bukan beri nilai": ("""<div data-pop class="el-dialog" style="position:fixed;top:50px;left:50px;width:400px;height:200px;background:#fff">
        <button class="el-dialog__headerbtn" id=bx>x</button><div>Silakan beri penilaian untuk DP ini</div><button class="el-button" id=bk>Kirim</button></div>""",
        ["bx"], "x"),
}

with sync_playwright() as pw:
    try:
        ctx = pw.chromium.launch_persistent_context(core.PROFILE_DIR, channel="chrome", headless=False)
    except Exception as e:
        print("Chrome tidak tersedia, uji dilewati:", str(e)[:120])
        sys.exit(0)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    JS = automation.Worker.JS_POPUP
    for name, (html, ids, expect) in CASES.items():
        page.set_content(HTML)
        page.evaluate("h => { pop(h); document.querySelectorAll('[data-pop] button').forEach(b => hook(b, b.id)); }", html)
        got, acts = [], []
        for _ in range(4):
            r = page.evaluate(JS)
            if not r:
                break
            acts.append(r["action"])
        clicks = page.evaluate("window.clicks")
        check("popup: " + name, clicks == ids and acts[:1] == [expect], "klik=%s aksi=%s" % (clicks, acts))
    # jendela Lampiran tidak boleh disentuh
    page.set_content(HTML)
    page.evaluate("""() => { pop('<div data-pop class="el-dialog" style="position:fixed;top:50px;left:50px;width:400px;height:200px;background:#fff"><div>Foto dari paket</div><button class="el-button" id=ba>Konfirmasi</button></div>');
        document.querySelectorAll('[data-pop] button').forEach(b => hook(b, b.id)); }""")
    r = page.evaluate(JS)
    check("Lampiran tidak disentuh", r is None and page.evaluate("window.clicks") == [], str(r))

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
