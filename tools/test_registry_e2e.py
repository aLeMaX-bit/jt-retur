"""Uji MANUAL: klien registry.py <-> skrip SQL asli di Postgres lokal (lewat pengantar HTTP kecil yang memanggil psql
sebagai peran `anon`). Membuktikan nama parameter dan bentuk balasan cocok dengan supabase/dadju_registry.sql.
   python tools/test_registry_e2e.py <socket> <port>      (bukan Supabase asli; tidak dijalankan di CI)"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = sys.argv[1], sys.argv[2]
DB = "dadju_e2e"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, ROOT)
FAILS = []


def psql(sql, db=DB, role=None):
    cmd = ["psql", "-h", HOST, "-p", PORT, "-U", "postgres", "-At", "-q", "-d", db, "-v", "ON_ERROR_STOP=1", "-c",
           (("set role %s; " % role) if role else "") + sql]
    return subprocess.run(cmd, capture_output=True, text=True)


def check(name, cond, extra=""):
    print(("OK   " if cond else "GAGAL"), name, extra, flush=True)
    if not cond:
        FAILS.append(name)


psql("drop database if exists %s" % DB, "postgres")
psql("create database %s" % DB, "postgres")
psql("create role anon nologin; create role authenticated nologin;")
psql("create schema extensions; create extension pgcrypto with schema extensions;")
r = subprocess.run(["psql", "-h", HOST, "-p", PORT, "-U", "postgres", "-q", "-d", DB, "-v", "ON_ERROR_STOP=1", "-f",
                    os.path.join(ROOT, "supabase", "dadju_registry.sql")], capture_output=True, text=True)
check("Skrip SQL terpasang", r.returncode == 0, r.stderr[-200:])
KEY = "sb_publishable_x"


def lit(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return "$q$%s$q$::jsonb" % json.dumps(v)
    if isinstance(v, list):
        return "array[%s]::text[]" % ",".join(lit(x) for x in v) if v else "array[]::text[]"
    if isinstance(v, str):
        assert "$q$" not in v
        return "$q$%s$q$" % v
    return "$q$%s$q$::jsonb" % json.dumps(v)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        fn = self.path.rsplit("/", 1)[-1]
        args = ", ".join("%s => %s" % (k, lit(v)) for k, v in body.items())
        out = psql("select to_json(public.%s(%s))" % (fn, args), role="anon")
        if out.returncode:
            m = re.search(r"ERROR:\s+(\S+)", out.stderr)
            code, obj = 400, {"message": m.group(1) if m else out.stderr[:100]}
        else:
            code, obj = 200, json.loads(out.stdout.strip() or "null")
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:%d" % httpd.server_address[1]

import core
import registry as R
R.check_url = lambda u: (u or "").strip().rstrip("/")

code = psql("select dadju.buat_kode()").stdout.strip()
check("Kode dibuat di server", len(code) >= 8, code)


def mk(name):
    db = core.DB(os.path.join(tempfile.mkdtemp(), "x.db"))
    return db, R.Registry(db)


dbA, A = mk("A")
dbB, B = mk("B")
check("Daftar komputer A dengan kode asli", A.register(URL, KEY, code, "Kantor 1") is None and A.cfg["token"])
check("Kode yang sama ditolak", B.register(URL, KEY, code, "Kantor 2") == "kode")
code2 = psql("select dadju.buat_kode()").stdout.strip()
check("Daftar komputer B", B.register(URL, KEY, code2, "Kantor 2") is None)
R.ACTIVE = A
x = "JY9000000001"
check("A: FREE lalu B: CLAIMED", A.check([x]) == {x: "FREE"} and B.check([x]) == {x: "CLAIMED"})
dbA.set(x, 1, "r", core.BERHASIL, "ok")
check("A kirim antrean ke server asli", A.sync_once() == 1)
check("B: DONE", B.check([x]) == {x: "DONE"})
y = "JY9000000002"
dbB.set(y, 1, "r", core.SUDAH_JMS, "s")
R.ACTIVE = B
dbB.set(y, 1, "r", core.SUDAH_JMS, "s")
check("B kirim SUDAH JMS; A: DONE", B.sync_once() == 1 and A.check([y], claim=False) == {y: "DONE"})
st = A.server_status()
check("Status dari server asli", st["done_count"] == 2 and st["machines"] == 2 and st["limit_mb"] == 500, str(st))
check("Hitung dan hapus (resi baru tidak terhapus)", A.count_old(3) == 0 and A.delete_old(3) == 0)
A.set_auto(True, 14)
check("Hapus otomatis diubah di server", A.server_status()["auto_days"] == 14)
try:
    A.delete_old(1)
    ok = False
except R.RegError as e:
    ok = e.kind == "umur"
check("Hapus < 3 hari ditolak", ok)
z = "JY9000000003"
A.check([z])
A.release([z])
check("Lepas klaim: B bisa klaim", B.check([z]) == {z: "FREE"})
psql("select dadju.cabut_komputer(id) from dadju.machines where name='Kantor 2'")
check("Komputer dicabut -> auth", B.check(["JY9000000004"]) == {} and B.last_error.startswith("auth"), B.last_error)
check("bersih_jika_perlu terpanggil tanpa galat", A._call("dadju_bersih_jika_perlu", {}) is not None)
httpd.shutdown()
print("\nGAGAL:" if FAILS else "\nSEMUA OK", FAILS or "")
sys.exit(1 if FAILS else 0)
