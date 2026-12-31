"""Menu 4 "POD → Retur": proses dari folder foto. Logika murni (tanpa Tkinter dan tanpa Playwright).

Alur satu resi (daftar aktif di Daftar Resi + folder foto POD yang namanya sama dengan resi):
  1) foto dicari (nama sama persis, .jpg diutamakan lalu .jpeg); tidak ada -> FOTO TIDAK DITEMUKAN
  2) foto dianalisis (podvision, dengan resi dari daftar): TOLAK / TIDAK / PERIKSA
  3) TOLAK -> alasan JMS "Penerima Menolak Menerima Paket", siap didaftarkan otomatis
     TIDAK dan PERIKSA -> Daftar Periksa (admin memilih alasan; "Tidak bisa dihubungi otomatis" tetap MATI)
  4) didaftarkan satu per satu lewat bot Registrasi Retur yang sudah ada (cari resi di JMS = cek kelayakan)
  5) tabel pusat `awb` diisi BERHASIL HANYA bila bot melaporkan BERHASIL; hasil lain ditulis apa adanya
Rincian proses (keputusan bot, bukti, alasan admin, setuju atau koreksi) disimpan di tabel `m4_proses`.
"""
import datetime as dt
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import core
import i18n
import m4_logic as ML
import podvision as pv
import reasons
import registry

# keadaan proses satu resi (kolom m4_proses.state)
BARU = "BARU"                  # punya foto, belum dianalisis
SIAP = "SIAP"                  # keputusan otomatis (TOLAK), siap didaftarkan
PERIKSA = "PERIKSA"            # menunggu keputusan admin (Daftar Periksa)
ALASAN = "ALASAN"              # admin sudah memilih alasan, siap didaftarkan
BERHASIL = "BERHASIL"
FOTO_HILANG = "FOTO_HILANG"
TIDAK_BISA = "TIDAK_BISA"      # JMS: informasi paket tidak muncul
CEK_JMS = "CEK_JMS"            # hasil tidak jelas atau galat: periksa manual di JMS, jangan diulang sendiri
SUDAH_JMS = "SUDAH_JMS"        # JMS: resi sudah terdaftar retur (toast 999006084) -> selesai, bukan hasil bot ini
MENUNGGU = "MENUNGGU_SCAN"     # JMS: belum ada scan paket bermasalah (999006093) -> dicek ulang berkala
STATES = (BARU, SIAP, PERIKSA, ALASAN, BERHASIL, FOTO_HILANG, TIDAK_BISA, CEK_JMS, SUDAH_JMS, MENUNGGU)
TERMINAL_FAIL = (TIDAK_BISA, CEK_JMS)
DONE_STATES = (BERHASIL, SUDAH_JMS)   # selesai: tidak boleh didaftarkan lagi
REG_WAIT_MIN = 3                # menit menunggu bila resi sedang dikerjakan komputer lain (registry bersama)
WAIT_EVERY_MIN = 15            # menit antar cek ulang resi yang menunggu scan bermasalah
WAIT_LIMIT_H = 12              # jam; lewat ini jadi CEK_JMS (periksa manual)
RUNNABLE = (SIAP, ALASAN)      # yang boleh didaftarkan

# aturan 19 Des 2026: "Tidak bisa dihubungi otomatis" tetap MATI sampai ada bukti 299 foto tanpa salah
AUTO_TIDAK = True  # 24 Des: foto tanpa balasan ikut didaftarkan otomatis (Penerima Tidak Dapat Dihubungi); hanya foto ragu ke Daftar Periksa
DD_TOLAK = reasons.DD_MENOLAK_PAKET
DD_TIDAK = reasons.DD_TIDAK_DIHUBUNGI

# status tabel pusat `awb` untuk hasil akhir dari menu ini
AWB_STATUS = {BERHASIL: core.BERHASIL, TIDAK_BISA: core.TIDAK_BISA, FOTO_HILANG: core.FOTO_HILANG,
              CEK_JMS: core.PERIKSA, SUDAH_JMS: core.SUDAH_JMS, MENUNGGU: core.MENUNGGU_SCAN}

NOTE_NO_PHOTO = "Foto AWB .jpg/.jpeg tidak ditemukan"
NOTE_DONE = "Sudah berhasil sebelumnya"
NOTE_JMS_DONE = "Sudah terdaftar di JMS"

COLS = ("awb", "urut", "photo", "state", "decision", "evidence", "detail", "secs", "size", "mtime", "ver",
        "reason", "by_admin", "agree", "note", "updated")


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ tabel m4_proses
def ensure_table(db):
    """Buat tabel m4_proses bila belum ada. Dipanggil sendiri oleh setiap pintu masuk modul ini (plan, load_rows,
    save_row, delete_rows) dan oleh pengendali, jadi pemanggil tidak perlu ingat membuatnya. Sekali berhasil, hasilnya
    diingat pada objek db supaya pemanggilan berikutnya tidak menulis/commit lagi."""
    if getattr(db, "_m4_proses_ok", False):
        return
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS m4_proses(
            awb TEXT PRIMARY KEY, urut INTEGER, photo TEXT, state TEXT, decision TEXT, evidence TEXT, detail TEXT,
            secs REAL, size INTEGER, mtime REAL, ver TEXT, reason TEXT, by_admin INTEGER, agree INTEGER,
            note TEXT, updated TEXT)""")
        db.c.commit()
    try:
        db._m4_proses_ok = True
    except AttributeError:
        pass


def _blank(awb, urut) -> dict[str, Any]:
    return {"awb": awb, "urut": urut, "photo": "", "state": BARU, "decision": "", "evidence": "", "detail": "",
            "secs": 0.0, "size": 0, "mtime": 0.0, "ver": "", "reason": "", "by_admin": 0, "agree": None,
            "note": "", "updated": ""}


def _row(r) -> dict[str, Any]:
    d: dict[str, Any] = dict(zip(COLS, r))
    d["by_admin"] = int(d["by_admin"] or 0)
    d["secs"] = float(d["secs"] or 0.0)
    return d


def save_row(db, it, commit=True):
    ensure_table(db)
    it["updated"] = now()
    with db.lock:
        db.c.execute("INSERT OR REPLACE INTO m4_proses(%s) VALUES(%s)" % (",".join(COLS), ",".join("?" * len(COLS))),
                     tuple(it.get(c) for c in COLS))
        if commit:
            db.c.commit()


def _awb_write(db, awb, urut, reason, status, note):
    """Sama dengan core.DB.set (satu baris tabel pusat) tetapi tanpa commit: dipakai plan() supaya ratusan resi
    ditulis dalam SATU transaksi (satu commit per resi bisa lambat di disk lambat)."""
    with db.lock:
        db.c.execute("""INSERT INTO awb(awb,urut,reason,status,note,updated) VALUES(?,?,?,?,?,?)
            ON CONFLICT(awb) DO UPDATE SET urut=excluded.urut, reason=excluded.reason,
            status=excluded.status, note=excluded.note, updated=excluded.updated""",
                     (awb, urut, reason, status, note, now()))


def load_rows(db, resis=None):
    """Baris m4_proses sebagai {awb: dict}. resis=None: semua."""
    ensure_table(db)
    with db.lock:
        cur = db.c.execute("SELECT %s FROM m4_proses" % ",".join(COLS)).fetchall()
    out = {r[0]: _row(r) for r in cur}
    if resis is not None:
        keep = set(resis)
        out = {k: v for k, v in out.items() if k in keep}
    return out


def delete_rows(db, resis):
    ensure_table(db)
    with db.lock:
        db.c.executemany("DELETE FROM m4_proses WHERE awb=?", [(r,) for r in resis])
        db.c.commit()


# ------------------------------------------------------------------ resi menunggu scan bermasalah
def ensure_wait_table(db):
    if getattr(db, "_m4_tunggu_ok", False):
        return
    with db.lock:
        db.c.execute("""CREATE TABLE IF NOT EXISTS m4_tunggu(
            awb TEXT PRIMARY KEY, first_seen TEXT, next_check TEXT, tries INTEGER, back_state TEXT, note TEXT)""")
        db.c.commit()
    try:
        db._m4_tunggu_ok = True
    except AttributeError:
        pass


def _fmt(t):
    return t.strftime("%Y-%m-%d %H:%M:%S")


def _parse(s):
    return dt.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


UPLOAD_RETRY_MIN = 2           # menit sebelum unggah foto yang gagal dicoba ulang
UPLOAD_RETRY_MAX = 3           # percobaan unggah; sesudah itu CEK_JMS (tanpa menghentikan seluruh proses)


def upload_tries(db, awb):
    """Jumlah percobaan unggah yang sudah gagal untuk resi ini (disimpan sebagai 'U<n>' di kolom note m4_tunggu)."""
    ensure_wait_table(db)
    with db.lock:
        r = db.c.execute("SELECT note FROM m4_tunggu WHERE awb=?", (awb,)).fetchone()
    try:
        return int((r[0] or "")[1:]) if r and (r[0] or "").startswith("U") else 0
    except ValueError:
        return 0


def wait_add(db, it, back_state, now_dt=None, delay_min=None, note=""):
    """Catat resi yang menunggu scan bermasalah. first_seen tetap dari catatan pertama (batas 12 jam dihitung dari sana);
    next_check = sekarang + 15 menit. back_state = keadaan yang dipulihkan saat dicek ulang (mis. FOTO_HILANG atau SIAP)."""
    ensure_wait_table(db)
    n = now_dt or dt.datetime.now()
    with db.lock:
        old = db.c.execute("SELECT first_seen, tries, back_state FROM m4_tunggu WHERE awb=?", (it["awb"],)).fetchone()
        first = old[0] if old else _fmt(n)
        tries = (old[1] if old else 0) + 1
        back = old[2] if old and old[2] else back_state
        if back in (MENUNGGU, None, ""):
            back = FOTO_HILANG
        db.c.execute("INSERT OR REPLACE INTO m4_tunggu(awb,first_seen,next_check,tries,back_state,note) VALUES(?,?,?,?,?,?)",
                     (it["awb"], first, _fmt(n + dt.timedelta(minutes=delay_min or WAIT_EVERY_MIN)), tries, back, note))
        db.c.commit()


def wait_note(db, awb):
    ensure_wait_table(db)
    with db.lock:
        r = db.c.execute("SELECT first_seen FROM m4_tunggu WHERE awb=?", (awb,)).fetchone()
    return i18n.t("m4a_wait_note", WAIT_EVERY_MIN, WAIT_LIMIT_H, (r[0] if r else now())[11:16])


def wait_remove(db, awb):
    ensure_wait_table(db)
    with db.lock:
        db.c.execute("DELETE FROM m4_tunggu WHERE awb=?", (awb,))
        db.c.commit()


def wait_has(db, awb):
    ensure_wait_table(db)
    with db.lock:
        return db.c.execute("SELECT 1 FROM m4_tunggu WHERE awb=?", (awb,)).fetchone() is not None


def wait_count(db):
    ensure_wait_table(db)
    with db.lock:
        return db.c.execute("SELECT COUNT(*) FROM m4_tunggu").fetchone()[0]


def wait_due(db, now_dt=None):
    """Resi yang waktunya dicek ulang: [(awb, back_state, expired)]. expired = sudah lewat batas 12 jam sejak pertama."""
    ensure_wait_table(db)
    n = now_dt or dt.datetime.now()
    out = []
    with db.lock:
        rows = db.c.execute("SELECT awb, first_seen, next_check, back_state FROM m4_tunggu").fetchall()
    for awb, first, nxt, back in rows:
        try:
            expired = n - _parse(first) >= dt.timedelta(hours=WAIT_LIMIT_H)
            if expired or _parse(nxt) <= n:
                out.append((awb, back or FOTO_HILANG, expired))
        except Exception:
            out.append((awb, back or FOTO_HILANG, True))
    return out


# ------------------------------------------------------------------ keputusan
def decide(decision):
    """Keputusan bot -> (keadaan, alasan_dropdown_otomatis). TIDAK dan PERIKSA menunggu admin (kecuali AUTO_TIDAK)."""
    if decision == pv.TOLAK:
        return SIAP, DD_TOLAK
    if decision == pv.TIDAK and AUTO_TIDAK:
        return SIAP, DD_TIDAK
    return PERIKSA, ""


def suggestion(decision):
    """Usulan alasan untuk Daftar Periksa (kosong bila bot tidak punya usulan)."""
    return DD_TIDAK if decision == pv.TIDAK else ""


def reason_options():
    """Sebelas pilihan alasan seperti dropdown JMS (daftar dari pengaturan Alasan Retur bila ada)."""
    try:
        opts = [o for o in reasons.load().get("jms_options", []) if o]
    except Exception:
        opts = []
    return opts or list(reasons.JMS_OPTIONS)


def _fresh(p, photo):
    """Hasil analisis lama masih berlaku: berkas, ukuran, waktu ubah, dan versi mesin sama."""
    try:
        st = os.stat(photo)
    except OSError:
        return False
    return (p["photo"] == photo and p["decision"] and int(p["size"] or 0) == st.st_size
            and abs(float(p["mtime"] or 0) - st.st_mtime) < 0.001 and p["ver"] == ML._ver())


# ------------------------------------------------------------------ rencana
def plan(db, resis, folder, touch_awb=True):
    """Susun item untuk daftar resi (urutan daftar). Aturan:
    - resi yang sudah BERHASIL di tabel pusat `awb` (menu ini atau menu lain): keadaan BERHASIL, tidak dianalisis
      dan tidak didaftar lagi;
    - foto tidak ada: FOTO TIDAK DITEMUKAN (ditulis juga ke `awb` bila folder ada); hasil analisis dan pilihan admin
      sebelumnya TIDAK dihapus, jadi folder yang salah pilih atau flashdisk yang dicabut tidak menghilangkan bukti;
    - foto ada: status "tidak ditemukan" yang lama dicabut; hasil analisis lama dibawa bila foto (nama, ukuran, waktu
      ubah) dan versi mesin sama, kalau tidak foto dianalisis ulang.
    touch_awb=False: tabel pusat `awb` tidak ditulis (dipakai saat tampilan hanya memuat ulang daftar)."""
    ensure_table(db)                                # sebelum transaksi dimulai (membuat tabel = commit)
    prev = load_rows(db, resis)
    folder_ok = bool(folder) and os.path.isdir(folder)
    items = []
    with db.lock:                                   # satu transaksi untuk semua resi
        try:
            for n, resi in enumerate(resis, 1):
                p = prev.get(resi)
                h = db.get(resi)
                done = bool(h and core.is_done(h[0]))
                done_state = SUDAH_JMS if (h and h[0] == core.SUDAH_JMS) else BERHASIL
                photo = core.find_photo(folder, resi) if folder_ok else None
                if done:
                    it = dict(p) if p else _blank(resi, n)
                    it["state"] = done_state
                    if not (p and p["state"] == done_state and p["note"]):
                        it["note"] = NOTE_DONE if done_state == BERHASIL else NOTE_JMS_DONE
                    if photo:
                        it["photo"] = photo
                elif p and p["state"] == MENUNGGU and wait_has(db, resi):
                    it = dict(p)                                          # menunggu scan bermasalah: keadaan dijaga
                    if photo:
                        it["photo"] = photo
                elif not photo:
                    it = dict(p) if p else _blank(resi, n)
                    it["state"], it["note"] = FOTO_HILANG, NOTE_NO_PHOTO
                    if touch_awb and folder_ok and not (h and h[0] == core.FOTO_HILANG and (h[1] or "") == NOTE_NO_PHOTO):
                        _awb_write(db, resi, n, "", core.FOTO_HILANG, NOTE_NO_PHOTO)
                else:
                    if touch_awb and h and h[0] == core.FOTO_HILANG:   # foto sudah ada: status "tidak ditemukan" dicabut
                        _awb_write(db, resi, n, "", core.BELUM, "")
                    if p and _fresh(p, photo):
                        it = dict(p)
                        it["photo"] = photo
                        if p["state"] in (BERHASIL, FOTO_HILANG, BARU):   # keadaan lama tidak berlaku
                            it["note"] = ""
                            if p["by_admin"] and p["reason"]:             # pakai pilihan admin
                                it["state"] = ALASAN
                            else:                                         # atau tentukan ulang dari keputusan bot
                                it["state"], it["reason"] = decide(p["decision"])
                    else:                                                 # foto baru, berubah, atau mesin lain: analisis ulang
                        it = _blank(resi, n)
                        it["photo"] = photo
                it["urut"] = n
                save_row(db, it, commit=False)
                items.append(it)
            db.c.commit()
        except BaseException:
            db.c.rollback()
            raise
    return items


def summary(items):
    c = {s: 0 for s in STATES}
    for it in items:
        c[it["state"]] = c.get(it["state"], 0) + 1
    c["total"] = len(items)
    c["to_run"] = c[SIAP] + c[ALASAN]
    c["to_analyse"] = c[BARU]
    return c


# ------------------------------------------------------------------ analisis foto (paralel)
def _fill(it, r):
    it["decision"] = r.get("decision") or pv.PERIKSA
    it["evidence"] = r.get("evidence") or ""
    it["secs"] = float(r.get("secs") or 0.0)
    extra = {k: v for k, v in r.items() if k not in ("decision", "evidence", "secs", "engine")}
    it["detail"] = json.dumps(extra, ensure_ascii=False, default=str) if extra else ""
    it["ver"] = ML._ver()
    it["state"], auto = decide(it["decision"])
    it["reason"] = auto
    it["by_admin"] = 0
    it["agree"] = None


def analyse_items(items, db, workers, stop, out, analyse=None):
    """Analisis item berkeadaan BARU memakai `workers` utas. Hasil dikirim ke antrean `out` (queue.Queue):
    ("item", item) tiap foto selesai, lalu ("end", None), atau ("fatal", pesan) bila pembaca foto tidak tersedia.
    `stop` = threading.Event. `analyse(path, cancel, resi)` bisa diganti untuk uji."""
    todo = [it for it in items if it["state"] == BARU and it["photo"]]
    analyse = analyse or (lambda path, cancel, resi: pv.analyse_file(path, cancel, resi=resi))
    fatal = []

    def one(it):
        if stop.is_set():
            return
        try:
            st = os.stat(it["photo"])
        except OSError as e:
            _fill(it, dict(decision=pv.PERIKSA, evidence="gagal-baca", secs=0.0, error=str(e)[:80]))
            it["size"], it["mtime"] = 0, 0.0
            save_row(db, it)
            out.put(("item", it))
            return
        r = analyse(it["photo"], stop.is_set, it["awb"])
        _fill(it, r)
        it["size"], it["mtime"] = st.st_size, st.st_mtime
        save_row(db, it)
        _learn_analysed(it)
        out.put(("item", it))

    def guarded(it):
        try:
            one(it)
        except pv.Cancelled:
            pass
        except pv.VisionUnavailable as e:
            fatal.append(str(e))
            stop.set()
        except Exception as e:      # satu foto bermasalah tidak boleh menghentikan semuanya
            try:
                _fill(it, dict(decision=pv.PERIKSA, evidence="gagal-baca", secs=0.0,
                               error="%s: %s" % (type(e).__name__, str(e)[:80])))
                it["size"], it["mtime"] = 0, 0.0
                save_row(db, it)
                out.put(("item", it))
            except Exception:
                pass

    try:
        with ThreadPoolExecutor(max_workers=max(1, int(workers))) as ex:
            list(ex.map(guarded, todo))
    finally:
        out.put(("fatal", fatal[0]) if fatal else ("end", None))


# ------------------------------------------------------------------ pilihan admin (Daftar Periksa) dan bukti akurasi
def pending(db):
    """Item yang menunggu admin atau sudah dipilih admin tetapi belum didaftarkan, urut menurut waktu ubah lalu resi."""
    rows = [r for r in load_rows(db).values() if r["state"] in (PERIKSA, ALASAN)]
    return sorted(rows, key=lambda r: (r["urut"] or 0, r["awb"]))


LEARN_LAST = {}          # awb -> (id_belajar, tak_cocok) dari pilihan admin terakhir (dibaca tampilan untuk kotak alasan opsional)


def _learn_analysed(it):
    """Pusat Belajar POD: simpan salinan foto + tebakan mesin. Gagal apa pun TIDAK mengganggu registrasi."""
    try:
        import pod_learn
        pod_learn.on_analysed(it)
    except Exception:
        pass


def _learn_admin(it, dropdown):
    try:
        import pod_learn
        r = pod_learn.on_admin(it["awb"], it.get("photo"), dropdown)
        if r:
            LEARN_LAST[it["awb"]] = r
        else:
            LEARN_LAST.pop(it["awb"], None)
    except Exception:
        pass


def admin_set_reason(db, awb, dropdown):
    """Admin memilih alasan untuk resi di Daftar Periksa. Dicatat sebagai bukti akurasi bila bot mengusulkan TIDAK
    (alasan sama dengan usulan = bot benar, lain = bot salah). Hanya untuk keadaan PERIKSA atau ALASAN."""
    dropdown = (dropdown or "").strip()
    rows = load_rows(db, [awb])
    it = rows.get(awb)
    if not it or it["state"] not in (PERIKSA, ALASAN) or not dropdown:
        return False
    it["reason"], it["by_admin"], it["state"] = dropdown, 1, ALASAN
    sug = suggestion(it["decision"])
    it["agree"] = (1 if dropdown == sug else 0) if sug else None
    save_row(db, it)
    _learn_admin(it, dropdown)
    return True


def admin_clear(db, awb):
    """Batalkan pilihan admin (kembali menunggu)."""
    it = load_rows(db, [awb]).get(awb)
    if not it or it["state"] != ALASAN:
        return False
    it.update(state=PERIKSA, reason="", by_admin=0, agree=None)
    save_row(db, it)
    return True


def accuracy(db):
    """Bukti akurasi dari konfirmasi admin atas usulan TIDAK: ok = usulan diterima, bad = diganti."""
    ensure_table(db)
    with db.lock:
        cur = db.c.execute("SELECT agree, COUNT(*) FROM m4_proses WHERE decision=? AND agree IS NOT NULL GROUP BY agree",
                           (pv.TIDAK,)).fetchall()
    c = {int(a): n for a, n in cur}
    ok, bad = c.get(1, 0), c.get(0, 0)
    return {"ok": ok, "bad": bad, "n": ok + bad, "need": ML.NEED_FOR_1PCT,
            "enough": bad == 0 and ok >= ML.NEED_FOR_1PCT}


def reset_failed(db, items, states=TERMINAL_FAIL):
    """'Ulangi yang Gagal': item berkeadaan gagal kembali siap didaftarkan dengan alasan yang sama dan status tabel
    pusat dikembalikan ke BELUM. Mengembalikan jumlah item. Item tanpa alasan (tidak seharusnya ada) dilewati."""
    n = 0
    for it in items:
        if it["state"] not in states or not it["reason"]:
            continue
        it["state"] = ALASAN if it["by_admin"] else SIAP
        it["note"] = ""
        save_row(db, it)
        db.set(it["awb"], it["urut"], it["reason"], core.BELUM, "")
        n += 1
    return n


# ------------------------------------------------------------------ putaran registrasi
def register_batch(items, db, env, stop, pause, on_update=None, on_progress=None, factor=1.0, auto_speed=False,
                   exc_stop=(), exc_popup=(), tr=None):
    """Daftarkan `items` (berkeadaan SIAP atau ALASAN, sudah diurutkan) satu per satu memakai bot lama.
    `env` menyediakan: online(), wait_online(log), settle_popups(secs), process(item, factor, log) -> (status, note,
    detik), log(pesan). Aturan (sama dengan bot lama): BERHASIL ditulis ke tabel pusat HANYA bila bot melaporkan
    BERHASIL; hasil tidak jelas (PERIKSA) atau galat menghentikan putaran dan tidak diulang; TIDAK DAPAT REGISTRASI
    RETUR dicatat lalu lanjut; resi yang sudah BERHASIL di tabel pusat dilewati; internet putus ditunggu.
    Mengembalikan dict(ok, tidak_bisa, cek, skipped, done, stopped) di mana `stopped` = alasan berhenti atau ''."""
    tr = tr or i18n.t
    res: dict[str, Any] = dict(ok=0, tidak_bisa=0, cek=0, skipped=0, done=0, stopped="")
    log = env.log

    def finish(it, state, note, awb_status, sync=True):
        it["state"], it["note"] = state, note
        save_row(db, it)
        db.set(it["awb"], it["urut"], it["reason"], awb_status, note, sync=sync)
        if on_update:
            on_update(it)

    def net_note(note):
        try:
            if env.online():
                return note
            log(tr("net_lost_wait"))
            back = env.wait_online(log)
        except Exception:
            return note
        return note + " | " + (tr("net_back_check") if back else tr("net_lost_check"))

    try:
        n0 = env.settle_popups(3.0)
        if n0:
            log(tr("popup_before", n0))
    except Exception:
        pass
    total = len(items)
    reg_seen: dict[str, str] = {}
    for k, it in enumerate(items, 1):
        while pause.is_set() and not stop.is_set():
            time.sleep(0.2)
        if stop.is_set():
            res["stopped"] = "stop"
            log(tr("stop_done"))
            break
        sp = getattr(env, "safe_point", None)
        blk = sp(stop.is_set) if sp else None                 # penyegaran JMS berkala (bila diminta) di antara dua resi
        if blk:
            res["stopped"] = "popup"
            log(blk)
            break
        if it["state"] not in RUNNABLE or not it["reason"]:
            continue
        h = db.get(it["awb"])
        if h and core.is_done(h[0]):                     # menu lain sudah berhasil / sudah terdaftar di JMS: jangan daftar ganda
            it["state"] = SUDAH_JMS if h[0] == core.SUDAH_JMS else BERHASIL
            it["note"] = "Sudah berhasil sebelumnya, dilewati" if it["state"] == BERHASIL else NOTE_JMS_DONE + ", dilewati"
            save_row(db, it)
            res["skipped"] += 1
            if on_update:
                on_update(it)
            continue
        rg = registry.ACTIVE
        if rg is not None and rg.active():               # registry bersama: sudah didaftarkan / sedang dikerjakan komputer lain?
            if it["awb"] not in reg_seen:
                grp = [x["awb"] for x in items[k - 1:] if x["state"] in RUNNABLE and x["reason"]
                       and x["awb"] not in reg_seen][:registry.CHUNK]
                got = rg.check(grp, claim=True)
                for a in grp:
                    reg_seen[a] = got.get(a, "")
            rs = reg_seen.get(it["awb"], "")
            if rs == "DONE":
                finish(it, SUDAH_JMS, tr("reg_note_done"), core.SUDAH_JMS, sync=False)
                res["sudah"] = res.get("sudah", 0) + 1
                if on_progress:
                    on_progress(k, total)
                continue
            if rs == "CLAIMED":
                reg_seen.pop(it["awb"], None)
                wait_add(db, it, back_state=it["state"], delay_min=REG_WAIT_MIN, note="R")
                finish(it, MENUNGGU, tr("reg_note_claimed", REG_WAIT_MIN), core.MENUNGGU_SCAN)
                res["menunggu"] = res.get("menunggu", 0) + 1
                if on_progress:
                    on_progress(k, total)
                continue
        log(tr("processing", it["awb"], k, total))
        try:
            online = env.online()
        except Exception:
            online = False
        if not online and not env.wait_online(log):
            res["stopped"] = "offline"
            log(tr("offline_stop"))
            break
        job = {"awb": it["awb"], "urut": it["urut"], "reason": it["reason"], "dropdown": it["reason"],
               "remark": "", "photo": it["photo"]}
        try:
            st, note, el = env.process(job, factor, log)
            if auto_speed:
                factor = max(0.4, min(2.0, el / 1.5))
        except exc_popup as e:                           # resi belum disentuh: keadaannya tidak diubah
            log(str(e))
            res["stopped"] = "popup"
            break
        except exc_stop as e:
            finish(it, CEK_JMS, net_note(str(e)), core.PERIKSA)
            res["cek"] += 1
            res["stopped"] = "cek"
            log(str(e))
            break
        except Exception as e:
            note = net_note("Error: %s" % (str(e).splitlines() or [type(e).__name__])[0])
            finish(it, CEK_JMS, note, core.PERIKSA)
            res["cek"] += 1
            res["stopped"] = "error"
            log(tr("stopped_err", note))
            break
        res["done"] += 1
        if st == core.BERHASIL:
            finish(it, BERHASIL, note or "", core.BERHASIL)
            res["ok"] += 1
        elif st == core.SUDAH_JMS:                       # JMS: sudah terdaftar (bukan oleh bot ini): selesai
            finish(it, SUDAH_JMS, note, core.SUDAH_JMS)
            res["sudah"] = res.get("sudah", 0) + 1
        elif st == core.MENUNGGU_SCAN:                   # belum ada scan paket bermasalah: tunggu, cek ulang berkala
            wait_add(db, it, back_state=it["state"])
            finish(it, MENUNGGU, wait_note(db, it["awb"]), core.MENUNGGU_SCAN)
            res["menunggu"] = res.get("menunggu", 0) + 1
        elif st == core.UNGGAH_ULANG:                    # unggah foto gagal SEBELUM Simpan: formulir sudah dikosongkan, coba lagi
            n_try = upload_tries(db, it["awb"]) + 1
            if n_try >= UPLOAD_RETRY_MAX:
                wait_remove(db, it["awb"])
                finish(it, CEK_JMS, tr("m4a_upload_giveup", n_try, note or ""), core.PERIKSA)
                res["cek"] += 1                          # perlu diperiksa, tetapi proses TIDAK dihentikan
            else:
                wait_add(db, it, back_state=it["state"], delay_min=UPLOAD_RETRY_MIN, note="U%d" % n_try)
                finish(it, MENUNGGU, tr("m4a_upload_retry", UPLOAD_RETRY_MIN, n_try, UPLOAD_RETRY_MAX), core.MENUNGGU_SCAN)
                res["menunggu"] = res.get("menunggu", 0) + 1
            log("%s: %s" % (it["awb"], note or ""))
        elif st == core.TIDAK_BISA:
            finish(it, TIDAK_BISA, note, core.TIDAK_BISA)
            res["tidak_bisa"] += 1
        elif st == core.FOTO_HILANG:
            finish(it, FOTO_HILANG, note, core.FOTO_HILANG)
        else:                                            # PERIKSA atau status tak dikenal: berhenti, jangan diulang
            finish(it, CEK_JMS, net_note(note or ""), core.PERIKSA)
            res["cek"] += 1
            res["stopped"] = "cek"
            log(tr("needs_check", it["awb"], note))
            if on_progress:
                on_progress(k, total)
            break
        if on_progress:
            on_progress(k, total)
    rg = registry.ACTIVE
    if rg is not None and reg_seen:                      # lepas klaim sementara untuk resi yang tidak jadi dikerjakan
        rel = []
        for a, v in reg_seen.items():
            if v == "FREE":
                h = db.get(a)
                if not (h and core.is_done(h[0])):
                    rel.append(a)
        if rel:
            rg.release(rel)
    return res


# ------------------------------------------------------------------ laporan Excel (terpisah dari Excel asli)
def export_xlsx(items, db, out_dir, name=""):
    """Laporan proses: lembar Ringkasan (jumlah per keadaan + bukti akurasi) dan Detail (satu baris per resi).
    Berkas baru di `out_dir`; tidak ada berkas asli yang diubah. Mengembalikan path berkas."""
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.create_sheet("Ringkasan", 0)
    wb.remove(wb[wb.sheetnames[-1]])      # lembar bawaan kosong dibuang
    S, A = summary(items), accuracy(db)
    ws.append(["Laporan Proses dari Folder Foto", name])
    ws.append(["Dibuat", now()])
    ws.append([])
    ws.append(["Keadaan", "Jumlah"])
    labels = {BARU: "Belum dianalisis", SIAP: "Siap didaftarkan (TOLAK)", PERIKSA: "Menunggu admin (Daftar Periksa)",
              ALASAN: "Alasan dipilih admin, siap didaftarkan", BERHASIL: "BERHASIL", FOTO_HILANG: "FOTO TIDAK DITEMUKAN",
              TIDAK_BISA: "TIDAK DAPAT REGISTRASI RETUR", CEK_JMS: "PERLU PEMERIKSAAN di JMS",
              SUDAH_JMS: "SUDAH TERDAFTAR DI JMS", MENUNGGU: "MENUNGGU SCAN BERMASALAH"}
    for st in STATES:
        ws.append([labels[st], S[st]])
    ws.append(["Total resi", S["total"]])
    ws.append([])
    ws.append(["Bukti 'Tidak bisa dihubungi' (usulan bot dikonfirmasi admin)", ""])
    ws.append(["Dikonfirmasi", A["ok"]])
    ws.append(["Dikoreksi", A["bad"]])
    ws.append(["Perlu tanpa koreksi", A["need"]])
    for c in ("A1", "A4", "B4"):
        ws[c].font = Font(bold=True)
    ws.column_dimensions["A"].width = 58
    ws.column_dimensions["B"].width = 18
    d = wb.create_sheet("Detail")
    d.append(["No", "Resi", "Foto", "Keputusan bot", "Bukti", "Alasan JMS", "Dipilih admin", "Keadaan", "Keterangan",
              "Diubah"])
    for it in items:
        d.append([it["urut"], it["awb"], os.path.basename(it["photo"] or ""), it["decision"], it["evidence"], it["reason"],
                  "ya" if it["by_admin"] else "", labels.get(it["state"], it["state"]), it["note"], it["updated"]])
    for c in d[1]:
        c.font = Font(bold=True)
    for col, w in zip("ABCDEFGHIJ", (6, 16, 24, 14, 20, 36, 14, 34, 44, 20)):
        d.column_dimensions[col].width = w
    d.freeze_panes = "A2"
    path = os.path.join(out_dir, "LAPORAN_PROSES_%s.xlsx" % dt.datetime.now().strftime("%Y-%m-%d_%H%M%S"))
    wb.save(path)
    return path
