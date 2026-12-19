"""Membaca alasan retur dari foto POD (tangkapan layar chat WhatsApp atau SMS).

Hasil analisis sebuah foto:
  TOLAK    penerima membalas (ada pesan di sisi kiri chat), atau foto penerima memegang paket
  TIDAK    hanya ada pesan kurir (sisi kanan), tanpa balasan: "Penerima Tidak Dapat Dihubungi"
  PERIKSA  bukti kurang atau ragu: JANGAN diregistrasi otomatis, serahkan ke pemeriksaan manual

Semua pemrosesan dilakukan di komputer ini. Tidak ada foto yang dikirim ke mana pun; potongan gambar masuk ke
Tesseract lewat pipa (stdin) dan tidak ditulis ke disk. Dasar metode, parameter, dan batasnya ada di dokumen
riset proyek (riset_deteksi_balasan_14des.md). Pada 155 foto berlabel (124 lama + 31 foto yang salah/ragu pada uji
pertama di PC pengguna) hasilnya 0 keputusan otomatis salah, tetapi ambangnya disetel pada foto yang sama, jadi
ketelitian sebenarnya HARUS diukur lewat Mode Uji Akurasi pada foto nyata pengguna.

Aturan SOP POD J&T (pv-1.2): balasan yang berada DI ATAS pesan kurir pertama untuk resi yang sama dianggap milik resi lain
dan diabaikan; bila resi tidak diberikan dan ada balasan seperti itu, hasilnya PERIKSA (balasan-resi-lain). Lapis pemeriksa
(urutan): (1) OCR seluruh foto, templat pesan kurir sebagai jangkar panel; (2) bacaan ulang kotak
calon balasan; (3) foto orang memegang paket; (4) OCR celah antar pesan kurir dan OCR terarah pada gumpalan tulisan di
pita kiri; (5) pemeriksa goresan sisi kiri sebagai jaring pengaman untuk keputusan TIDAK.

Perbaikan pv-1.3 (hanya jaring pengaman isi-di-kiri dan pengukuran waktu; keputusan TOLAK tidak disentuh):
(a) "detik per foto" kini dihitung sejak berkas dibuka (pv-1.2 melewatkan baca berkas + OCR dasar, jadi angkanya terlalu
kecil); (b) sisa kata "etik pesan" / "tik pesan" dihitung sebagai bilah ketik; (c) ikon merah kecil (pesan gagal terkirim)
tidak lagi dihitung sebagai goresan; (d) tepi kolase yang halus atau putus-putus ikut dicari (_left_edge_soft); (e) celah
dipotong di atas kotak bilah ketik (_pill_top). JANGAN mempersempit batas kanan pita kiri (_band_x1): pada panel sempit
tulisan balasan asli mulai hanya 20-40 px di kiri tulisan templat, dan percobaan mempersempitnya membuang goresan balasan
asli (foto TOLAK jadi "sepi"). Hasil di sandbox: 214 foto pengguna 181 benar, 33 periksa, 0 salah; 155 foto 128/27/0.

Modul ini tidak memakai Tkinter. OpenCV dan NumPy dimuat bila ada; bila tidak ada, bagian lain aplikasi tetap
jalan dan available() melaporkan alasannya.
"""
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time

# OpenCV dan NumPy dimuat saat pertama dipakai (bukan saat aplikasi dibuka) supaya ketiga bot lama tetap cepat dibuka.
cv2 = np = None
LIB_ERR = None
_LOADED = False
_LLOCK = threading.Lock()


def _load_libs():
    global cv2, np, LIB_ERR, _LOADED
    if _LOADED:
        return
    with _LLOCK:
        if _LOADED:
            return
        try:
            import cv2 as _cv2
            import numpy as _np
            cv2, np = _cv2, _np
            LIB_ERR = None
        except Exception as e:  # OpenCV / NumPy tidak ada
            LIB_ERR = "%s: %s" % (type(e).__name__, e)
        _LOADED = True

ENGINE_VER = "pv-1.3"
INK_T = 0.02          # ambang "sepi" pemeriksa isi-kiri (< ini = tidak ada coretan di sisi kiri)
EARLY_VOC = 45        # OCR dasar berhenti di varian pertama bila sudah >= segini kata templat terbaca (0 = matikan)
DARK_MEAN = 110       # rata-rata keabuan di bawah ini dianggap tema gelap
GATE_INK = 0.01       # OCR celah hanya dijalankan pada celah yang punya goresan >= ini (hemat waktu)
MAX_SIDE = 1800.0     # semua pembacaan dilakukan pada gambar yang sisi terpanjangnya 1800 px
CASCADE_FILE = "lbpcascade_frontalface_opencv.xml"

TOLAK, TIDAK, PERIKSA = "TOLAK", "TIDAK", "PERIKSA"


class VisionUnavailable(Exception):
    """Komponen (OpenCV, NumPy, Tesseract) tidak tersedia."""


class Cancelled(Exception):
    """Analisis dihentikan oleh pengguna."""


# ------------------------------------------------------------------ Tesseract
_PLOCK = threading.Lock()
_PATHS = None
_USE_FILE = False   # True bila pembacaan lewat stdin gagal di komputer ini dan harus lewat berkas sementara

_NOWIN = {}
if os.name == "nt":
    _si = subprocess.STARTUPINFO()
    _si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    _si.wShowWindow = 0
    _NOWIN = {"startupinfo": _si, "creationflags": 0x08000000}   # tanpa jendela konsol


def _here():
    return os.path.dirname(os.path.abspath(__file__))


def _candidates():
    env = os.environ.get("DADJU_TESSERACT")
    if env:
        yield env
    base = getattr(sys, "_MEIPASS", None)
    if base:
        yield os.path.join(base, "tesseract")
    yield os.path.join(_here(), "vendor", "tesseract")
    exe = shutil.which("tesseract")
    if exe:
        yield exe
    for pf in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if pf:
            yield os.path.join(pf, "Tesseract-OCR")


def _resolve(c):
    """c = folder atau berkas exe. Kembalikan (exe, folder_tessdata_atau_None), atau None."""
    exename = "tesseract.exe" if os.name == "nt" else "tesseract"
    if os.path.isdir(c):
        exe, base = os.path.join(c, exename), c
    else:
        exe, base = c, os.path.dirname(c)
    if not os.path.isfile(exe):
        return None
    td = os.path.join(base, "tessdata")
    if os.path.isfile(os.path.join(td, "eng.traineddata")):
        return exe, td
    if os.name != "nt":   # Linux/macOS: Tesseract sudah tahu lokasi tessdata bawaannya
        return exe, None
    return None


def tesseract_paths():
    global _PATHS
    if _PATHS:
        return _PATHS
    with _PLOCK:
        if _PATHS:
            return _PATHS
        for c in _candidates():
            r = _resolve(c)
            if r:
                _PATHS = r
                return r
    raise VisionUnavailable("Tesseract (pembaca teks) tidak ditemukan di aplikasi ini.")


def available():
    """(True, versi) bila OpenCV, NumPy, dan Tesseract siap dipakai; kalau tidak (False, alasan)."""
    _load_libs()
    if LIB_ERR:
        return False, "OpenCV/NumPy tidak tersedia (%s)" % LIB_ERR
    try:
        exe, _td = tesseract_paths()
        r = subprocess.run([exe, "--version"], capture_output=True, timeout=30, **_NOWIN)
        txt = (r.stdout or r.stderr).decode("utf-8", "replace").strip()
        return True, (txt.splitlines() or ["Tesseract"])[0]
    except VisionUnavailable as e:
        return False, str(e)
    except Exception as e:
        return False, "Tesseract tidak bisa dijalankan: %s" % e


def _need():
    _load_libs()
    if LIB_ERR:
        raise VisionUnavailable("OpenCV/NumPy tidak tersedia (%s)" % LIB_ERR)


_COLS = ("level", "page_num", "block_num", "par_num", "line_num", "word_num", "left", "top", "width", "height",
         "conf", "text")


def _parse_tsv(s):
    """TSV Tesseract -> kamus berisi daftar (bentuknya sama dengan pytesseract.image_to_data DICT:
    kolom angka dijadikan int(float(x)), jadi 'conf' dibulatkan ke bawah)."""
    rows = [r.split("\t") for r in s.strip("\r\n").splitlines()]
    out = {k: [] for k in _COLS}
    for r in rows[1:]:
        if len(r) < 12:
            r = r + [""] * (12 - len(r))
        for k, v in zip(_COLS, r[:12]):
            if k == "text":
                out[k].append(v)
            else:
                try:
                    out[k].append(int(float(v)))
                except ValueError:
                    out[k].append(v)
    return out


def _tess_run(cmd, env, data):
    return subprocess.run(cmd, input=data, capture_output=True, timeout=120, env=env, **_NOWIN)


def _tess_tsv(gray, cancel=None, psm=11):
    """Jalankan Tesseract pada gambar abu-abu; kembalikan kamus TSV. Gambar dikirim lewat stdin (tanpa berkas)."""
    global _USE_FILE
    if cancel is not None and cancel():
        raise Cancelled()
    exe, td = tesseract_paths()
    ok, buf = cv2.imencode(".png", np.ascontiguousarray(gray))
    if not ok:
        raise RuntimeError("gagal menyiapkan gambar untuk Tesseract")
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    tail = ["--psm", str(psm), "-l", "eng"]
    if td:
        tail += ["--tessdata-dir", td]
        env["TESSDATA_PREFIX"] = td
    tail.append("tsv")
    data = buf.tobytes()
    if not _USE_FILE:
        r = _tess_run([exe, "stdin", "stdout"] + tail, env, data)
        out = r.stdout.decode("utf-8", "replace")
        if r.returncode == 0 and out.strip():
            return _parse_tsv(out)
        _USE_FILE = True   # stdin tidak jalan di komputer ini: pakai berkas sementara (dihapus segera)
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".png", prefix="dv_")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        r = _tess_run([exe, tmp, "stdout"] + tail, env, None)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    out = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0 or not out.strip():
        raise RuntimeError("Tesseract gagal (kode %s): %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[-200:]))
    return _parse_tsv(out)


# ------------------------------------------------------------------ kosakata dan penyaring teks
VOC = set("""halo kak kakak saya dari j&t jat express mau konfirmasi paket cod dengan nomor resi ke alamat totalnya mohon
konfirmasinya ya apakah benar pesanan ini milik terima kasih kami akan melakukan proses delivery waybill anda di mohon
kesediaannya untuk memastikan memesan barang senilai rp bima kab nusa tenggara barat bolo jalan jl lintas rt rw desa
dusun kec kecamatan kabupaten nusa tenggara""".split())
IGN = re.compile(r"(?i)^(\d{1,2}[.:]\d{2}|anda|hari|ini|kemarin|senin|selasa|rabu|kamis|jumat|sabtu|minggu|kirim|foto\??|pesan|ketik|diedit|dikirim|\W+|\d+|v|vv|w|x|ok|oke)$")
BAR = re.compile(r"(?i)(ketik\s*pesan|pesan\s*teks|masukkan\s*pesan|^\W*pesan\s*$)")
UI = re.compile(r"(?i)^\W*(suara|video|simpan|cari|telusuri|notifikasi|visibilitas media|enkripsi|kunci obrolan|obrolan terbatas|terjemahkan pesan|pesan sementara|pesan tersimpan|edit kontak|nama depan|nama belakang|telepon|panggil|kirim sms|buat kontak baru|tambah ke kontak.*|tambahkan.*|batal|undang ke whatsapp|status saya|sering dihubungi|obrolan terbaru|kontak saya|panggilan video|blokir|baru|sudah ada|kontak tak dikenal|perincian|selesai|kontak baru|nonaktif|tema chat|tunda chat|hanya kirim.*|kelola penyimpanan|rekaman panggilan|daftar panggilan|bersihkan|flash call|whatsapp business|mengirim dengan|ubah|pesan|sibukk?)\W*$")
KW = re.compile(r"(?i)(notifikasi|enkripsi|terenkripsi|telepon|panggil|kontak|blokir|cari|simpan|suara|video|visibilitas|obrolan|pesan|kirim|batal|undang|status|whatsapp|sms|waybill|express|konfirmasi|paket cod|halo kak|terima kasih)")
BARF = re.compile(r"(?i)(ketik|masukkan|message|pesan teks)")
BARS = re.compile(r"(?i)^\W*\w{0,3}\W*pe[sz]a?[a-z]?n\W*$")
STATUS = re.compile(r"(?i)(telkomsel|indosat|ooredoo|smartfren|\bby\.?u\b|\blte\b|volte|wifi|\b[45]g\b|wib/wita|\bwib\b|\bwita\b)")
CARRIER = re.compile(r"(?i)(telkomsel|indosat|ooredoo|smartfren|rcs)")


def _is_bar_text(t):
    t = t.strip()
    return bool(BARS.match(t) or BARF.search(t))


# Kosakata bilah ketik pesan (WhatsApp, Google Messages, dll.), termasuk potongan hasil baca yang rusak ("pesa").
_BARCORE = {"pesan", "pesa", "pesn", "esan", "teks", "ketik", "masukkan", "message"}
_BARWORDS = {"pesan", "pesa", "pesn", "esan", "teks", "ketik", "masukkan", "message", "telkomsel", "indosat", "ooredoo",
             "smartfren", "rcs", "sms", "mms", "axis", "byu",
             "etik", "tik", "keti", "ketk", "ktik"}   # "Ketik pesan" yang huruf depannya hilang pada bacaan OCR


def _barlike(t):
    """True bila SEMUA kata bermakna (>= 3 huruf) pada baris adalah kosakata bilah ketik pesan. Baris seperti
    "@ _Telkomsel + Pesan teks" atau "@ pesa" adalah bilah input, bukan balasan penerima."""
    toks = [re.sub(r"[^a-z]", "", w) for w in t.lower().split()]
    toks = [w for w in toks if len(w) >= 3]
    return bool(toks) and all(w in _BARWORDS for w in toks) and any(w in _BARCORE for w in toks)


# Pemberitahuan sistem WhatsApp/SMS di tengah chat (bukan balasan penerima).
NOTICE = re.compile(r"(?i)(timer|diperbarui|dinonaktifkan|diaktifkan|hilang dari|kecuali disimpan|bisnis ini|layanan yang aman|"
                    r"ketuk untuk|selengkapnya|pesan sementara|gagal mengirim|\bsim\s?[12]\b)")


def _median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return 0.0
    return float(v[n // 2]) if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def _decoy(lines, b, W, H):
    """Baris "Pesan" yang sebenarnya label tombol/menu di layar info kontak, riwayat panggilan, atau daftar kontak
    (bukan bilah ketik pesan sebuah layar chat). Layar menu = banyak label pendek dan hampir tidak ada baris panjang."""
    weak = re.sub(r"[^a-z]", "", b["text"].lower()) in ("pesan", "pesa", "pesn")
    if weak and b["y0"] < 0.55 * H:   # label tombol di bagian atas/tengah layar
        return True
    cb = (b["x0"] + b["x1"]) / 2.0
    near = [l for l in lines if l is not b and not _is_tpl(l) and abs((l["x0"] + l["x1"]) / 2.0 - cb) < 0.17 * W]
    longl = sum(1 for l in near if l["n"] >= 5 and not UI.match(l["text"].strip()) and not KW.search(l["text"]))
    ui = sum(1 for l in near if UI.match(l["text"].strip()) or KW.search(l["text"]))
    return weak and ui >= 2 and longl <= 2


def _text_ht(tl, ht):
    """Tinggi teks sebenarnya. Kotak baris OCR sering lebih tinggi dari teksnya (dua baris tergabung); jarak antar baris
    berurutan lebih dapat dipercaya."""
    ds = sorted(b["y0"] - a["y0"] for a, b in zip(tl, tl[1:]) if 0 < b["y0"] - a["y0"] < 1.7 * ht)
    if len(ds) >= 2:
        return float(min(ht, 1.15 * ds[len(ds) // 2]))
    return float(ht)


# ------------------------------------------------------------------ lapis 1: OCR dasar (templat kurir sebagai jangkar)
def _score(d):
    voc = sum(1 for t in d["text"] if re.sub(r"[^\w&]", "", str(t)).lower() in VOC)
    words = sum(1 for t, c in zip(d["text"], d["conf"]) if str(t).strip() and float(c) >= 35)
    return (voc, words)


def _scale(img):
    h, w = img.shape[:2]
    sc = MAX_SIDE / max(h, w)
    if sc < 1:
        return cv2.resize(img, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA)
    if sc > 1.15:
        return cv2.resize(img, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_CUBIC)
    return img


def _getlines(img, cancel=None):
    """Baca seluruh baris teks pada gambar (sudah diskalakan). Memakai varian citra yang paling banyak mengenali
    kata templat kurir; bila templat sedikit terbaca, coba juga saluran warna (teks putih di gelembung berwarna)."""
    g0 = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    R, B = img[:, :, 2], img[:, :, 0]
    adapt = cv2.adaptiveThreshold(g0, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 41, 12)
    dark = float(g0.mean()) < DARK_MEAN   # tema gelap: teks terang di latar gelap, varian terbalik biasanya terbaik
    first = [255 - g0, g0, adapt] if dark else [g0, 255 - g0, adapt]
    extra = [R, 255 - R, B, 255 - B]
    best = None
    for g in first:
        d = _tess_tsv(g, cancel)
        s = _score(d)
        if best is None or s > best[0]:
            best = (s, d)
        if EARLY_VOC and best[0][0] >= EARLY_VOC:   # templat kurir sudah terbaca banyak: varian lain tidak perlu
            break
    if best[0][0] < 8:
        for g in extra:
            d = _tess_tsv(g, cancel)
            s = _score(d)
            if s > best[0]:
                best = (s, d)
    d = best[1]
    L = {}
    for i, t in enumerate(d["text"]):
        try:
            c = int(float(d["conf"][i]))
        except (TypeError, ValueError):
            continue
        t = str(t).strip()
        if c < 35 or not t:
            continue
        k = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        L.setdefault(k, []).append(dict(t=t, x=d["left"][i], y=d["top"][i], w=d["width"][i], h=d["height"][i]))
    lines = []
    for ws in L.values():
        ws.sort(key=lambda z: z["x"])
        x0 = min(z["x"] for z in ws)
        x1 = max(z["x"] + z["w"] for z in ws)
        y0 = min(z["y"] for z in ws)
        y1 = max(z["y"] + z["h"] for z in ws)
        toks = [re.sub(r"[\d_]", "", re.sub(r"[^\w&]", "", z["t"])).lower() for z in ws]
        voc = sum(1 for t in toks if t in VOC)
        lines.append(dict(x0=x0, x1=x1, y0=y0, y1=y1, n=len(ws), voc=voc, text=" ".join(z["t"] for z in ws), toks=toks))
    return img.shape[1], img.shape[0], lines


def _is_tpl(l):
    return l["n"] >= 3 and l["voc"] / max(1, l["n"]) >= 0.5


def _cand_ok(l):
    if UI.match(l["text"].strip()):
        return False
    if re.search(r"(?i)(^\W*log\b|log panggilan|panggilan suara|panggilan video|tidak dijawab|tidak terjawab|sudah dihapus)", l["text"]):
        return False
    if all(IGN.match(t) or not t for t in l["toks"]):
        return False
    if re.search(r"(?i)ketik|pesan\s*$", l["text"]):
        return False
    if _barlike(l["text"]) or NOTICE.search(l["text"]):   # bilah ketik pesan atau pemberitahuan sistem, bukan balasan
        return False
    if sum(len(re.sub(r"[^A-Za-z]", "", t)) for t in l["toks"]) < 4:
        return False
    if l["voc"] / max(1, l["n"]) >= 0.5:
        return False
    return True


def _analyse_lines(W, H, lines):
    tpl = [l for l in lines if _is_tpl(l)]
    long_ = [l for l in tpl if (l["x1"] - l["x0"]) > 0.12 * W]
    panels = []
    for l in sorted(long_, key=lambda z: z["x0"]):
        for p in panels:
            ov = min(p["x1"], l["x1"]) - max(p["x0"], l["x0"])
            if ov > 0.4 * min(p["x1"] - p["x0"], l["x1"] - l["x0"]):
                p["ls"].append(l)
                p["x0"] = min(p["x0"], l["x0"])
                p["x1"] = max(p["x1"], l["x1"])
                break
        else:
            panels.append(dict(x0=l["x0"], x1=l["x1"], ls=[l]))
    found = []
    bars_all = [l for l in lines if BAR.search(l["text"]) or _barlike(l["text"])]
    for p in panels:
        xs = sorted(l["x0"] for l in p["ls"])
        ref = xs[len(xs) // 2]
        y_top = min(l["y0"] for l in p["ls"])
        y_last = max(l["y1"] for l in p["ls"])
        bl = [l for l in bars_all if l["y0"] > y_last - 5 and l["x1"] > p["x0"] - 0.05 * W and l["x0"] < p["x1"]]
        bars = [l["y0"] for l in bl]
        y_end = min(bars) if bars else y_last + 0.10 * H
        left_bound = (min(l["x0"] for l in bl) - 0.06 * W) if bl else None
        wid = p["x1"] - p["x0"]
        marg = 0.06 * wid
        # gelembung kurir = rentang vertikal baris templat; balasan penerima tidak mungkin berada DI DALAM gelembung kurir
        tl = sorted(_tpl_lines(lines, p), key=lambda z: z["y0"])
        ht = _text_ht(tl, _median([z["y1"] - z["y0"] for z in tl]) if tl else 22.0)
        bub = []
        for z in tl:
            if bub and z["y0"] - bub[-1][1] < 2.4 * ht:
                bub[-1][1] = max(bub[-1][1], z["y1"])
            else:
                bub.append([z["y0"], z["y1"]])
        cands = []
        for l in lines:
            if l["y0"] < y_top - 5 or l["y0"] > y_end - (0.6 * ht if bars else 0.0):   # baris bilah itu sendiri bukan kandidat
                continue
            lb = left_bound if left_bound is not None else p["x0"] - 0.25 * wid
            if l["x0"] < lb or l["x1"] > p["x1"] + 0.03 * W:   # hanya di dalam lebar panelnya sendiri
                continue
            if l["x0"] >= ref - marg:
                continue
            if not _cand_ok(l):
                continue
            yc = (l["y0"] + l["y1"]) / 2.0
            if any(a - 0.3 * ht <= yc <= b + 0.3 * ht for a, b in bub):   # di dalam gelembung kurir: salah baca templat
                continue
            cands.append(l)
        found.append(dict(kind="tpl", ref=ref, x0=p["x0"], x1=p["x1"], ntpl=len(p["ls"]), cands=cands,
                          hasbar=bool(bl), y_top=y_top, y_end=y_end, ht=ht, barids=[id(z) for z in bl], bub=bub))
    # layar chat TANPA templat kurir: dikenali dari bilah input ("Ketik pesan" / "Pesan teks" / "Masukkan pesan")
    for b in bars_all:
        strong = [f for f in found if f["kind"] == "tpl" and (f["ntpl"] >= 5 or (f["ntpl"] >= 3 and f["hasbar"]))]
        if any(f["x0"] - 0.05 * W <= b["x0"] <= f["x1"] or id(b) in f["barids"] for f in strong):
            continue
        if _decoy(lines, b, W, H):
            continue   # label tombol "Pesan" di layar kontak / riwayat panggilan, bukan layar chat
        bx = b["x0"]
        marks = [l for l in lines if l["y1"] < b["y0"] and abs(l["x0"] - bx) < 0.30 * W
                 and re.search(r"(?i)(hari ini|terenkripsi|end-to-end|kemarin|timer|sementara)", l["text"])]
        if not marks:
            found.append(dict(kind="unk", ref=bx, x0=bx, x1=bx, ntpl=0, cands=[]))   # bilah input tanpa panel dikenal
            continue
        y_top = min(l["y1"] for l in marks)
        cands = []
        for l in lines:
            if l["y0"] <= y_top or l["y0"] >= b["y0"]:
                continue
            if l["x0"] > bx + 0.01 * W or l["x0"] < bx - 0.08 * W:   # pesan masuk rata kiri
                continue
            if not _cand_ok(l):
                continue
            if re.search(r"(?i)(log panggilan|panggilan suara|panggilan video|tidak dijawab|tidak terjawab|dihapus|terenkripsi|end-to-end|selengkapnya|timer|sementara|hilang dari|obrolan|nomor telepon|bukan kontak|grup yang sama|alat keamanan|blokir|tambah|disimpan|membaca|mendengar|membagikan|orang di)", l["text"]):
                continue
            cands.append(l)
        found.append(dict(kind="bar", ref=bx, x0=bx, x1=bx, ntpl=0, cands=cands, nmarks=len(marks)))
    return found


_RESI_RE = re.compile(r"[J1I][A-Z¥Y][0-9OIl]{9,10}")


def _resi_tokens(text):
    """Nomor resi (dua huruf + sepuluh angka) di dalam teks OCR; dikembalikan sebagai string sepuluh angka."""
    t = re.sub(r"[^A-Za-z0-9¥]", "", text or "").upper()
    out = set()
    for m in _RESI_RE.findall(t):
        d = m[2:].replace("O", "0").replace("I", "1").replace("L", "1")
        if len(d) == 10 and d.isdigit():
            out.add(d)
        elif len(d) == 9 and d.isdigit():
            out.add(d)
    return out


def _same_resi(a, b):
    if len(a) != len(b):
        return False
    return sum(1 for x, y in zip(a, b) if x != y) <= 2


def _scope(found, lines, W, resi=None):
    """Tetapkan lingkup resi pada tiap panel kurir: balasan hanya dihitung bila berada DI BAWAH pesan kurir pertama
    yang memuat resi POD (resi dari keterangan foto bila diberikan; bila tidak, resi yang ada di pesan kurir
    TERAKHIR). Balasan di atasnya milik resi lain (SOP POD: satu POD = satu resi). Kembalikan True bila ada panel
    yang dipersempit."""
    target_given = None
    if resi:
        r = re.sub(r"\D", "", str(resi))[-10:]
        target_given = {r} if len(r) >= 9 else None
    any_scoped = False
    for f in found:
        f.pop("y_min", None)
        if f["kind"] != "tpl" or not (f["ntpl"] >= 5 or (f["ntpl"] >= 3 and f["hasbar"])):
            continue
        bub, ht = f.get("bub") or [], f["ht"]
        if len(bub) < 2:
            continue
        bw = f["x1"] - f["x0"]
        sets = []
        for a, b in bub:
            toks = set()
            for l in lines:
                if l["y0"] >= a - 0.4 * ht and l["y1"] <= b + 0.4 * ht and l["x0"] >= f["ref"] - 0.10 * bw \
                        and l["x1"] <= f["x1"] + 0.05 * W:
                    toks |= _resi_tokens(l["text"])
            sets.append(toks)
        if target_given:
            target = target_given
        else:   # tanpa resi: resi di pesan terakhir ditambah resi yang diulang di >= 2 pesan (kurir menghubungi berkali-kali)
            cnt = {}
            for st in sets:
                for t in st:
                    cnt[t] = sum(1 for z in sets if any(_same_resi(t, u) for u in z))
            target = set(sets[-1]) | {t for t, c in cnt.items() if c >= 2}
        if not target:
            continue
        start = None
        for k, st in enumerate(sets):
            if any(_same_resi(t, u) for t in st for u in target):
                start = k
                break
        if start is None or start == 0:
            continue
        f["y_min"] = bub[start][0] - 0.9 * ht
        any_scoped = True
    return any_scoped


def _strong(found):
    return [p for p in found if p["kind"] == "tpl" and (p["ntpl"] >= 5 or (p["ntpl"] >= 3 and p["hasbar"]))]


def _confirm_cands(img, found, cancel):
    """Calon balasan dari OCR dasar dibaca ulang pada kotaknya sendiri (diperbesar, 3 varian citra). Sah bila >= 2 varian
    membaca teks yang lolos aturan balasan. Mencegah satu salah baca tunggal (ikon, bilah ketik, sisa templat) menjadi
    keputusan TOLAK."""
    for f in found:
        if not f["cands"]:
            continue
        for c in sorted(f["cands"], key=lambda z: -(z["x1"] - z["x0"]))[:3]:
            ht = max(18.0, min(60.0, float(c["y1"] - c["y0"])))
            rd = _read_strip(img, max(0, c["x0"] - 2 * ht), min(img.shape[1], c["x1"] + 2 * ht),
                             c["y0"] - 0.3 * ht, c["y1"] + 0.3 * ht, ht, cancel, confmin=45)
            vs = set()
            for r in rd:
                if abs((r["y0"] + r["y1"]) / 2 - (c["y0"] + c["y1"]) / 2) > 1.2 * ht:
                    continue
                if _barlike(r["text"]) or NOTICE.search(r["text"]) or not _cand_ok2(r, short_conf=70):
                    continue
                vs.add(r["var"])
            if len(vs) >= 2:
                return True
    return False


def _decide0(found):
    good = [f for f in found if (f["kind"] == "tpl" and (f["ntpl"] >= 5 or (f["ntpl"] >= 3 and f["hasbar"]))) or f["kind"] == "bar"]
    if any(f["cands"] for f in good):
        return "TOLAK"    # ada balasan penerima pada panel yang dikenali
    if not good or any(f["kind"] == "unk" for f in found):
        return "?"        # bukti kurang, atau ada layar chat yang tidak dikenali
    if not any(f["kind"] == "tpl" for f in good):
        return "?"
    return "TIDAK"


# ------------------------------------------------------------------ lapis 2: OCR "celah" antar pesan kurir
def _tpl_lines(lines, p):
    return [l for l in lines if _is_tpl(l) and l["x0"] >= p["x0"] - 8 and l["x1"] <= p["x1"] + 8]


def _gaps(lines, p, H, y_cap=None):
    """Baris-baris kosong di luar gelembung templat kurir (tempat balasan penerima mungkin berada)."""
    tl = sorted(_tpl_lines(lines, p), key=lambda l: l["y0"])
    ht = _text_ht(tl, float(np.median([l["y1"] - l["y0"] for l in tl]))) if tl else 22.0
    bubs = []
    for l in tl:
        if bubs and l["y0"] - bubs[-1][1] < 2.4 * ht:
            bubs[-1][1] = max(bubs[-1][1], l["y1"])
        else:
            bubs.append([l["y0"], l["y1"]])
    if not bubs:
        return ht, []
    occ = [(a - 0.9 * ht, b + 1.9 * ht) for a, b in bubs]
    gp = []
    prev = bubs[0][1] + 1.9 * ht
    for k in range(1, len(bubs)):
        a = occ[k][0]
        if a - prev > 1.6 * ht:
            gp.append((prev, a))
        prev = occ[k][1]
    y_end = p["y_end"] if p["hasbar"] else float(H)
    if y_cap is not None:
        y_end = min(y_end, float(y_cap) - 0.2 * ht)
    if y_end - prev > 0.6 * ht:   # celah terakhir (di atas bilah ketik) boleh pendek: balasan sering tepat di situ
        gp.append((prev, y_end))
    ym = p.get("y_min")
    if ym is not None:   # lingkup resi: balasan di atas pesan kurir pertama untuk resi ini milik resi lain
        gp = [(max(a, ym), b) for a, b in gp if b - max(a, ym) > 0.6 * ht]
    return ht, gp


def _strips(a, b, ht):
    h = 3.6 * ht
    step = 1.8 * ht
    if b - a <= h:
        return [(a, b)]
    out = []
    y = a
    while y < b:
        out.append((y, min(b, y + h)))
        if y + h >= b:
            break
        y += step
    return out


def _variants(roi):
    g = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    cl = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4)).apply(g)
    return [("g", g), ("inv", 255 - g), ("cl", cl)]


def _read_strip(img, x0, x1, y0, y1, ht, cancel, confmin=50):
    roi = img[int(y0):int(y1), int(x0):int(x1)]
    if roi.shape[0] < 10 or roi.shape[1] < 30:
        return []
    up = 2.0 if ht < 30 else 1.5
    roi = cv2.resize(roi, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    out = []
    for name, g in _variants(roi):
        d = _tess_tsv(g, cancel)
        L = {}
        for k, t in enumerate(d["text"]):
            try:
                c = float(d["conf"][k])
            except (TypeError, ValueError):
                continue
            t = str(t).strip()
            if not t or c < confmin:
                continue
            key = (d["block_num"][k], d["par_num"][k], d["line_num"][k])
            L.setdefault(key, []).append((t, d["left"][k], d["top"][k], d["width"][k], d["height"][k], c))
        for ws in L.values():
            ws.sort(key=lambda z: z[1])
            xa = min(z[1] for z in ws)
            xb = max(z[1] + z[3] for z in ws)
            ya = min(z[2] for z in ws)
            yb = max(z[2] + z[4] for z in ws)
            out.append(dict(text=" ".join(z[0] for z in ws), x0=x0 + xa / up, x1=x0 + xb / up, y0=y0 + ya / up,
                            y1=y0 + yb / up, n=len(ws), conf=min(z[5] for z in ws), var=name))
    return out


def _grad(img, k_dil=3):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    k = np.ones((k_dil, k_dil), np.uint8)
    gr = cv2.dilate(g, k).astype(np.int16) - cv2.erode(g, k).astype(np.int16)
    # merah / merah muda jenuh: ikon "pesan gagal terkirim" dan garis pemisah kolase, bukan tulisan penerima
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hh, ss, vv = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = (((hh < 12) | (hh > 160)) & (ss > 110) & (vv > 90)).astype(np.uint8)
    # ikon "pesan gagal terkirim" sering pucat (garis tipis, jenuh rendah): komponen merah KECIL (seukuran ikon) juga dibuang.
    # Komponen besar (foto orang, bingkai) tidak ikut, jadi balasan berupa foto tetap terhitung.
    soft = (((hh < 12) | (hh > 160)) & (ss > 60) & (vv > 120)).astype(np.uint8)
    if soft.any():
        n, lab, stt, _c = cv2.connectedComponentsWithStats(soft)
        lim = 0.05 * max(img.shape[:2])
        small = [i for i in range(1, n) if stt[i, 2] <= lim and stt[i, 3] <= lim]
        if small:
            red = red | np.isin(lab, small).astype(np.uint8)
    if red.any():
        red = cv2.dilate(red, np.ones((5, 5), np.uint8))
        gr[red > 0] = 0
    return gr


def _left_edge(gray, x_lo, x_hi, y0, y1):
    """Tepi kiri panel chat: kolom yang berupa garis tegak lurus hampir setinggi panel (pemisah kolase, tepi
    tangkapan layar tetangga). Kembalikan x tepat di kanan garis itu, atau None."""
    x_lo, x_hi, y0, y1 = max(3, int(x_lo)), int(x_hi), max(0, int(y0)), min(gray.shape[0], int(y1))
    if x_hi - x_lo < 6 or y1 - y0 < 100:
        return None
    g = cv2.GaussianBlur(gray[y0:y1], (3, 3), 0).astype(np.int16)
    d = np.abs(g[:, x_lo + 2:x_hi + 2] - g[:, x_lo - 2:x_hi - 2])
    frac = (d > 28).mean(axis=0)
    xs = np.where(frac >= 0.80)[0]
    if len(xs) == 0:
        return None
    return x_lo + int(xs.max()) + 3


def _left_edge_soft(gray, x_lo, x_hi, y0, y1):
    """Tepi kiri panel yang halus: lompatan warna latar (putih -> krem, hitam -> abu tua) yang konsisten pada hampir
    seluruh tinggi panel walau kontrasnya kecil atau garisnya putus-putus. Balasan penerima hanya setinggi beberapa
    baris, jadi tidak pernah memenuhi syarat 80% tinggi. Kembalikan x tepat di kanan tepi, atau None."""
    x_lo, x_hi, y0, y1 = max(12, int(x_lo)), int(x_hi), max(0, int(y0)), min(gray.shape[0], int(y1))
    if x_hi - x_lo < 12 or y1 - y0 < 120 or x_hi + 12 > gray.shape[1]:
        return None
    g = cv2.GaussianBlur(gray[y0:y1], (5, 5), 0).astype(np.float32)
    cs = np.cumsum(np.pad(g, ((0, 0), (1, 0))), axis=1)
    xs = np.arange(x_lo, x_hi)
    right = (cs[:, xs + 10] - cs[:, xs + 2]) / 8.0
    left = (cs[:, xs - 2] - cs[:, xs - 10]) / 8.0
    d = right - left
    med = np.median(d, axis=0)
    sg = np.sign(med)
    frac = ((d * sg) >= 4.0).mean(axis=0)
    ok = (np.abs(med) >= 5.0) & (frac >= 0.80)
    if not ok.any():
        return None
    k = int(np.argmax(np.where(ok, frac + 0.001 * np.abs(med), -1.0)))
    j = k
    for t in range(k + 1, min(len(xs), k + 25)):   # garis tipis: terdeteksi di kedua sisinya, ambil sisi kanan
        if ok[t]:
            j = t
    return int(xs[j]) + 8   # sisakan jarak: garis putus-putus/kabur melebar beberapa piksel di kanan tepinya


def _pill_top(img, bline, ht):
    """Tepi atas kotak bilah input (lengkung 'pil') yang berada di atas teks bilah. Diukur dari warna isi kotak naik
    sampai warna berubah. Kembalikan y, atau None bila tidak jelas."""
    H, W = img.shape[:2]
    x = int((bline["x0"] + bline["x1"]) / 2)
    y0 = int(bline["y0"])
    if y0 - 4 < 0 or x < 3 or x + 3 > W:
        return None
    col = img[:, x - 2:x + 3].astype(np.float32).mean(axis=1)
    ref = col[y0 - 3]
    for y in range(y0 - 3, max(0, y0 - int(3.5 * ht)), -1):
        if float(np.linalg.norm(col[y] - ref)) > 18.0:
            return y
    return None


def _band_x1(ref, bw, ht, x0):
    """Tepi kanan pita kiri (tetap ref - 6% lebar gelembung). Pada panel sempit teks balasan penerima justru dimulai
    hanya 20-40 piksel di kiri teks templat, jadi pita TIDAK boleh dipersempit untuk menghindari garis tepi gelembung
    (dicoba di pv-1.3: ink foto TOLAK jatuh dari 0,06 menjadi 0,003)."""
    return max(ref - 0.06 * bw, x0 + 0.10 * bw)


def _bar_top(gray, xa, xb, y_start, ht):
    """Tepi atas bilah ketik di dasar panel yang teksnya tak terbaca/terpotong: lompatan abu-abu median baris yang
    diikuti daerah rata sampai dasar. Kembalikan y atau None."""
    H = gray.shape[0]
    y_start = max(0, int(y_start))
    xa, xb = max(0, int(xa)), min(gray.shape[1], int(xb))
    if H - y_start < 2.0 * ht or xb - xa < 60:
        return None
    m = np.median(gray[y_start:, xa:xb], axis=1).astype(np.float32)
    k = 3
    for y in range(k, len(m) - 2 * k):
        if abs(float(m[y + k:y + 2 * k].mean()) - float(m[y - k:y].mean())) >= 10:
            below = m[y + k:len(m) - 2]
            if len(below) >= 4 and float(below.max() - below.min()) <= 9 and len(below) <= 7.0 * ht:
                return y_start + y
    return None


def _band_ink(grad, a, b, x0, x1, ht, thr=40):
    """Kepadatan goresan terbesar (jendela setinggi ~2,5 baris) di pita [x0,x1] pada baris a..b."""
    a, b, x0, x1 = max(0, int(a)), min(grad.shape[0], int(b)), max(0, int(x0)), min(grad.shape[1], int(x1))
    if b - a < 0.6 * ht or x1 - x0 < 10:
        return 0.0
    rows = (grad[a:b, x0:x1] > thr).mean(axis=1)
    w = int(2.5 * ht)
    if len(rows) >= w:
        return float(max(rows[j:j + w].mean() for j in range(0, len(rows) - w + 1, 3)))
    return float(rows.mean())


def _gap_raw(img, lines, found, W, H, cancel, gate=GATE_INK):
    out = []
    grad = _grad(img)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    for p in _strong(found):
        bw = p["x1"] - p["x0"]
        ht0, gp0 = _gaps(lines, p, H)
        ye_ = p["y_end"] if p["hasbar"] else H
        xe = _left_edge(gray, p["ref"] - 0.55 * bw, p["ref"] - 0.12 * bw, p["y_top"], ye_)
        if xe is None:
            xe = _left_edge_soft(gray, p["ref"] - 0.55 * bw, p["ref"] - 0.12 * bw, p["y_top"], ye_)
        if xe is not None and p["ref"] - xe < 0.10 * bw:
            xe = None   # tepi terlalu dekat ke gelembung: tidak ada ruang untuk balasan, jangan percaya
        yb = None
        if gp0 and not p["hasbar"] and gp0[-1][1] >= float(H) - 1:
            yb = _bar_top(gray, (xe or (p["ref"] - 0.30 * bw)), p["x1"], gp0[-1][0], ht0)
        ht, gp = _gaps(lines, p, H, yb)
        xl = max(0, p["ref"] - 0.40 * bw, xe or 0)
        xr = min(W, p["ref"] + 0.25 * bw)
        bx0 = max(p["ref"] - 0.30 * bw, xe or 0)
        bx1 = _band_x1(p["ref"], bw, ht, bx0)
        yend = p["y_end"] if p["hasbar"] else None
        ycut = None
        if yend is not None:
            bl_ = [l for l in lines if abs(l["y0"] - yend) < 1.0 and l["x1"] > p["x0"] - 0.05 * W and l["x0"] < p["x1"]]
            pt_ = _pill_top(img, bl_[0], ht) if bl_ else None
            ycut = (pt_ - 0.3 * ht) if pt_ is not None else (yend - 1.5 * ht)
        glines = []
        for gi, (a, b) in enumerate(gp):
            if b - a < 0.6 * ht:
                continue
            bb = b - 0.2 * ht if ycut is None else min(b - 0.2 * ht, ycut)
            if gate and _band_ink(grad, a + 0.2 * ht, bb, bx0, bx1, ht) < gate:
                continue   # celah ini bersih di sisi kiri: tidak ada yang perlu dibaca
            for (sa, sb) in _strips(a, b, ht):
                for c in _read_strip(img, xl, xr, sa, sb, ht, cancel):
                    c["gap"] = gi
                    glines.append(c)
        out.append(dict(ref=p["ref"], x0=p["x0"], x1=p["x1"], bw=bw, ht=ht, gaps=gp, lines=glines,
                        hasbar=p["hasbar"], y_top=p["y_top"], xe=xe, ybar=yb, yend=yend, ycut=ycut))
    return out


def _cand_ok2(c, short_conf=85):
    t = c["text"]
    if _is_bar_text(t) or STATUS.search(t) or _barlike(t) or NOTICE.search(t):
        return False
    toks = [re.sub(r"[\d_]", "", re.sub(r"[^\w&]", "", w)).lower() for w in t.split()]
    toks = [w for w in toks if w]
    letters = sum(len(re.sub(r"[^A-Za-z]", "", w)) for w in toks)
    if UI.match(t.strip()):
        return False
    if re.search(r"(?i)(log panggilan|panggilan suara|panggilan video|tidak dijawab|tidak terjawab|telepon suara|dihapus|terenkripsi|end-to-end|hari ini|kemarin|sementara)", t):
        return False
    if letters < 2:
        return False
    if letters < 4 and c["conf"] < short_conf:
        return False
    alnum = sum(ch.isalnum() for ch in t)
    if alnum < 0.6 * len(t.replace(" ", "")):
        return False
    if not re.search(r"[aeiouAEIOU]", t):
        return False
    voc = sum(1 for w in toks if w in VOC)
    if voc / max(1, len(toks)) >= 0.5:
        return False
    return True


def _gap_groups(raw, conf_min=50, lo=0.30, hi=0.06):
    G = []
    for p in raw:
        bars = [c["y0"] for c in p["lines"] if _is_bar_text(c["text"]) and c["conf"] >= 40]
        bar_y = min(bars) if bars else None
        for c in p["lines"]:
            if c["conf"] < conf_min:
                continue
            off = (p["ref"] - c["x0"]) / p["bw"]
            if not (hi <= off <= lo):
                continue
            if bar_y is not None and c["y0"] >= bar_y - 0.3 * p["ht"]:
                continue
            if not _cand_ok2(c, short_conf=80):
                continue
            yc = (c["y0"] + c["y1"]) / 2
            for g in G:
                if abs(g["yc"] - yc) < 0.9 * p["ht"] and abs(g["off"] - off) < 0.12:
                    g["vars"].add(c["var"])
                    if c["conf"] > g["conf"]:
                        g["conf"] = c["conf"]
                        g["text"] = c["text"]
                    break
            else:
                G.append(dict(yc=yc, off=off, vars={c["var"]}, conf=c["conf"], text=c["text"]))
    return G


def _blobs(grad, raw, H, W):
    """Gumpalan goresan berbentuk teks (kata/baris yang menyatu) di pita kiri pada baris celah."""
    out = []
    for p in raw:
        bw, ht, ref = p["bw"], p["ht"], p["ref"]
        x0 = int(max(0, ref - 0.32 * bw, p.get("xe") or 0))
        x1 = int(ref - 0.03 * bw)
        by = _bar_cut(p)
        yc = p.get("ycut")
        for (a, b) in p["gaps"]:
            a = int(max(0, a + 0.1 * ht))
            b = int(min(b, H) - 0.1 * ht)
            if by is not None:
                b = min(b, int(by - 0.5 * ht))
            if yc is not None:
                b = min(b, int(yc))
            if b - a < 0.6 * ht or x1 - x0 < 10:
                continue
            m = (grad[a:b, x0:x1] > 40).astype(np.uint8) * 255
            k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, int(1.2 * ht)), max(3, int(0.35 * ht))))
            cl = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
            n, _lab, st, _c = cv2.connectedComponentsWithStats(cl)
            for i in range(1, n):
                x, y, w, h, ar = (int(v) for v in st[i])
                dens = float((m[y:y + h, x:x + w] > 0).mean())
                if h < 0.5 * ht or w < 1.0 * ht or h > 6.0 * ht or dens < 0.30:
                    continue
                out.append(dict(x=x0 + x, y=a + y, w=w, h=h, area=ar, ht=ht, x1p=p["x1"]))
    out.sort(key=lambda z: -z["area"])
    return out


def _clean_reply(d):
    """Teks hasil baca -> (teks tanpa jam/angka, keyakinan terendah) atau None."""
    ws = []
    for t, c in zip(d["text"], d["conf"]):
        t = str(t).strip()
        try:
            c = float(c)
        except (TypeError, ValueError):
            continue
        if not t or c < 0:
            continue
        if len(re.sub(r"[^A-Za-z]", "", t)) < 2:   # jam, angka, tanda baca, ikon
            continue
        ws.append((t, c))
    if not ws:
        return None
    return " ".join(w for w, _c in ws), min(c for _w, c in ws)


def _blob_reply(img, raw, H, W, cancel):
    """Balasan penerima ditemukan bila sebuah gumpalan di pita kiri dibaca sebagai kata yang sah oleh >= 3 dari 4 varian
    citra (abu-abu, terbalik, Otsu, Otsu terbalik). Gumpalan dibaca sendirian (dipotong ketat), jadi jauh lebih andal
    daripada membaca seluruh celah. Hanya dijalankan pada celah yang punya goresan."""
    grad = _grad(img)
    for b in _blobs(grad, raw, H, W)[:3]:
        ht = b["ht"]
        x0 = int(max(0, b["x"] - 0.6 * ht))
        x1 = int(min(W, b["x"] + b["w"] + 6 * ht, b["x1p"] + 0.03 * W))
        y0 = int(max(0, b["y"] - 0.5 * ht))
        y1 = int(min(H, b["y"] + b["h"] + 0.5 * ht))
        roi = img[y0:y1, x0:x1]
        if roi.shape[0] < 8 or roi.shape[1] < 20:
            continue
        up = 3.0 if ht < 40 else 2.0
        roi = cv2.resize(roi, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
        g = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        _t, ot = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        psm = 7 if b["h"] <= 1.8 * ht else 6
        ok = 0
        for v in (g, 255 - g, ot, 255 - ot):
            v = cv2.copyMakeBorder(v, 12, 12, 12, 12, cv2.BORDER_REPLICATE)
            r = _clean_reply(_tess_tsv(v, cancel, psm=psm))
            if r and r[1] >= 45 and _cand_ok2(dict(text=r[0], conf=r[1]), short_conf=60) \
                    and sum(len(re.sub(r"[^A-Za-z]", "", w)) for w in r[0].split()) >= 3:
                ok += 1
        if ok >= 3:
            return True
    return False


def _gap_valid(raw, min_vars=3, min_plain=2, min_conf=75):
    """Calon balasan sah hanya bila ketiga varian citra sepakat dan keyakinannya cukup."""
    return [g for g in _gap_groups(raw)
            if len(g["vars"]) >= min_vars and len(g["vars"] & {"g", "inv", "cl"}) >= min_plain and g["conf"] >= min_conf]


# ------------------------------------------------------------------ lapis 3: pemeriksa isi-kiri (jaring pengaman)
def _bar_cut(p):
    ys = [c["y0"] for c in p["lines"]
          if c["conf"] >= 40 and (_is_bar_text(c["text"]) or CARRIER.search(c["text"])) and c["y0"] > p["y_top"]]
    return min(ys) if ys else None


def _ink(img, raw, H, k_dil=3, thr=40, band=(0.30, 0.06)):
    """Kepadatan goresan di pita kiri teks templat, hanya pada baris celah dan di atas bilah input. Nilai kecil
    (< INK_T) = tidak ada apa-apa di sisi kiri."""
    grad = _grad(img, k_dil)
    best = 0.0
    for p in raw:
        bw = p["bw"]
        x0 = int(max(0, p["ref"] - band[0] * bw, p.get("xe") or 0))
        x1 = int(_band_x1(p["ref"], bw, p["ht"], x0))
        by = _bar_cut(p)
        yc = p.get("ycut")
        for (a, b) in p["gaps"]:
            a = int(a + 0.2 * p["ht"])
            b = int(min(b, H) - 0.2 * p["ht"])
            if by is not None:
                b = min(b, int(by - 0.8 * p["ht"]))
            if yc is not None:   # tepi atas kotak bilah input (lengkung, ikon emoji/plus) tidak dihitung sebagai coretan
                b = min(b, int(yc))
            if b - a < 0.6 * p["ht"] or x1 - x0 < 10:
                continue
            best = max(best, _band_ink(grad, a, b, x0, x1, p["ht"], thr))
    return best


# ------------------------------------------------------------------ lapis 4: foto penerima memegang paket
_FACE = {"ready": False, "kind": None, "obj": None}


def _load_cascade(path):
    try:
        with open(path, "rb") as fh:
            xml = fh.read().decode("utf-8", "replace")
        fs = cv2.FileStorage(xml, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)   # tahan nama folder non-ASCII
        c = cv2.CascadeClassifier()
        if c.read(fs.getFirstTopLevelNode()) and not c.empty():
            return c
    except Exception:
        pass
    try:
        c = cv2.CascadeClassifier(path)
        if not c.empty():
            return c
    except Exception:
        pass
    return None


def _face_detector():
    if _FACE["ready"]:
        return _FACE
    with _PLOCK:
        if _FACE["ready"]:
            return _FACE
        _FACE["ready"] = True
        base = getattr(sys, "_MEIPASS", _here())
        for p in (os.path.join(base, "assets", CASCADE_FILE), os.path.join(_here(), "assets", CASCADE_FILE)):
            if os.path.isfile(p):
                c = _load_cascade(p)
                if c is not None:
                    _FACE.update(kind="cv2", obj=c)
                    return _FACE
        try:   # hanya untuk uji di luar aplikasi (scikit-image tidak dibundel)
            from skimage import data as skdata
            from skimage.feature import Cascade
            _FACE.update(kind="skimage", obj=Cascade(skdata.lbp_frontal_face_cascade_filename()))
        except Exception:
            pass
        return _FACE


def _person(orig, lines):
    h, w = orig.shape[:2]
    s = 480.0 / max(h, w)
    sm = cv2.resize(orig, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY)
    nface = 0
    det = _face_detector()
    try:
        if det["kind"] == "cv2":
            fs = det["obj"].detectMultiScale(g, scaleFactor=1.2, minNeighbors=4, minSize=(24, 24), maxSize=(300, 300))
            nface = sum(1 for (_x, _y, fw, _fh) in fs if fw >= 0.10 * max(g.shape))
        elif det["kind"] == "skimage":
            fs = det["obj"].detect_multi_scale(img=g, scale_factor=1.2, step_ratio=1, min_size=(24, 24),
                                               max_size=(300, 300))
            nface = sum(1 for f in fs if f["width"] >= 0.10 * max(g.shape))
    except Exception:
        nface = 0
    ycc = cv2.cvtColor(sm, cv2.COLOR_BGR2YCrCb)
    Y, Cr, Cb = ycc[..., 0], ycc[..., 1], ycc[..., 2]
    m = ((Cr >= 135) & (Cr <= 172) & (Cb >= 85) & (Cb <= 125) & (Y > 50)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, _lab, st, _ = cv2.connectedComponentsWithStats(m)
    bigb = max([st[k, cv2.CC_STAT_AREA] for k in range(1, n)], default=0) / m.size
    ui = sum(1 for l in lines if KW.search(l["text"]))
    return dict(face=int(nface), skin=float(m.mean()), skinblob=float(bigb), ui=int(ui), face_kind=det["kind"])


def _person_ok(p, skin_t=0.06, blob_t=0.03):
    return p["ui"] <= 1 and (p["face"] >= 1 or (p["skin"] >= skin_t and p["skinblob"] >= blob_t))


# ------------------------------------------------------------------ keputusan
def _result(decision, evidence, t0, **extra):
    r = dict(decision=decision, evidence=evidence, secs=round(time.time() - t0, 2), engine=ENGINE_VER)
    r.update(extra)
    return r


def _analyse_core(img, orig, W, H, lines, cancel, ink_t, resi, use_scope, t0=None):
    t0 = t0 or time.time()
    found = _analyse_lines(W, H, lines)
    scoped = _scope(found, lines, W, resi) if use_scope else False
    if scoped:
        for f in found:
            ym = f.get("y_min")
            if ym is not None:
                f["cands"] = [c for c in f["cands"] if (c["y0"] + c["y1"]) / 2.0 >= ym]
    d0 = _decide0(found)
    strong = _strong(found)
    info = dict(panels=len(strong))
    if scoped:
        info["lingkup"] = 1
    doubt = False
    if d0 == "TOLAK":
        if _confirm_cands(img, found, cancel):
            return _result(TOLAK, "balasan", t0, **info), scoped
        doubt = True   # OCR dasar melihat sesuatu di kiri tetapi bacaan ulang tidak sepakat: jangan putuskan sendiri
        for f in found:
            f["cands"] = []
        d0 = _decide0(found)
    pers = _person(orig, lines)
    if _person_ok(pers):
        return _result(TOLAK, "orang", t0, face=pers["face"], skin=round(pers["skin"], 3), **info), scoped
    raw = _gap_raw(img, lines, found, W, H, cancel) if strong else []
    if raw and (_blob_reply(img, raw, H, W, cancel) or _gap_valid(raw)):
        return _result(TOLAK, "celah", t0, **info), scoped
    if d0 == "TIDAK" or (doubt and d0 != "?"):
        ink = _ink(img, raw, H) if raw else None
        if ink is not None and ink < ink_t and not doubt:
            return _result(TIDAK, "sepi", t0, ink=round(ink, 4), **info), scoped
        return _result(PERIKSA, "isi-di-kiri", t0, ink=None if ink is None else round(ink, 4), **info), scoped
    return _result(PERIKSA, "panel-tak-dikenal", t0, **info), scoped


def analyse_image(orig, cancel=None, ink_t=INK_T, resi=None):
    """orig: gambar BGR (numpy). resi: nomor resi POD (dari keterangan foto) bila diketahui. Urutan keputusan:
    TOLAK bila OCR dasar menemukan balasan penerima ("balasan"); atau foto orang memegang paket ("orang"); atau OCR
    celah menemukan balasan ("celah"). TIDAK hanya bila panel kurir kuat dikenali, semua lapis sepi, dan isi-kiri
    < ink_t ("sepi"). Selain itu PERIKSA ("isi-di-kiri" atau "panel-tak-dikenal").
    Lingkup resi (SOP POD): balasan di atas pesan kurir pertama untuk resi POD diabaikan. Tanpa resi, hasil yang
    berubah dari TOLAK menjadi TIDAK karena lingkup ini tidak diputuskan sendiri ("balasan-resi-lain")."""
    _need()
    t0 = time.time()
    img = _scale(orig)
    W, H, lines = _getlines(img, cancel)
    res, scoped = _analyse_core(img, orig, W, H, lines, cancel, ink_t, resi, True, t0)
    if scoped and not resi and res["decision"] == TIDAK:
        res0, _ = _analyse_core(img, orig, W, H, lines, cancel, ink_t, None, False, t0)
        if res0["decision"] == TOLAK and res0["evidence"] in ("balasan", "celah"):
            return _result(PERIKSA, "balasan-resi-lain", t0, panels=res.get("panels"))
    return res


def analyse_file(path, cancel=None, ink_t=INK_T, resi=None):
    """Analisis satu berkas foto. Tidak pernah melempar kesalahan bacaan: foto rusak atau Tesseract gagal pada
    foto itu dilaporkan sebagai PERIKSA/"gagal-baca". Yang dilempar hanya VisionUnavailable dan Cancelled."""
    _need()
    t0 = time.time()
    try:
        orig = read_image(path)
    except (VisionUnavailable, Cancelled):
        raise
    except Exception as e:
        return _result(PERIKSA, "gagal-baca", t0, error="gambar tidak terbaca: %s" % e)
    try:
        r = analyse_image(orig, cancel, ink_t, resi)
        r["secs"] = round(time.time() - t0, 2)   # seluruh waktu: baca berkas + OCR + keputusan
        return r
    except (VisionUnavailable, Cancelled):
        raise
    except Exception as e:
        return _result(PERIKSA, "gagal-baca", t0, error="%s: %s" % (type(e).__name__, e))


def read_image(path):
    _need()
    data = np.fromfile(path, dtype=np.uint8)   # tahan nama folder non-ASCII di Windows
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        raise ValueError("bukan gambar yang bisa dibaca")
    return img


# ------------------------------------------------------------------ statistik untuk Mode Uji Akurasi
def upper_bound(k, n, conf=0.95):
    """Batas atas laju salah (k salah dari n). k=0: 1-(1-conf)^(1/n) (rumus tepat; ~3/n). k>0: batas atas Wilson."""
    if n <= 0:
        return 1.0
    if k <= 0:
        return 1.0 - (1.0 - conf) ** (1.0 / n)
    z = 1.6448536269514722 if abs(conf - 0.95) < 1e-9 else 1.959963984540054
    p = k / n
    den = 1 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return min(1.0, (centre + half) / den)


# ------------------------------------------------------------------ swa-uji (dipakai CI dan tombol Cek Komponen)
def _synthetic_chat(reply):
    """Gambar chat tiruan (hanya OpenCV): pesan kurir di kanan (hijau), balasan opsional di kiri, bilah input."""
    _need()
    W, Hh = 1200, 1600
    img = np.full((Hh, W, 3), (200, 230, 240), np.uint8)
    font = cv2.FONT_HERSHEY_SIMPLEX
    tpl = ["Halo Kak, saya dari J&T Express.", "Mau konfirmasi paket COD dengan nomor resi",
           "JY2345678901 ke alamat Bima, Nusa Tenggara Barat.", "Totalnya Rp 150000, mohon konfirmasinya ya.",
           "Apakah benar pesanan ini milik Kakak?", "Terima kasih"]
    x0, y = 170, 160
    cv2.rectangle(img, (x0 - 20, y - 45), (W - 40, y + 60 * len(tpl) - 20), (120, 210, 150), -1)
    for ln in tpl:
        cv2.putText(img, ln, (x0, y), font, 1.0, (20, 20, 20), 2, cv2.LINE_AA)
        y += 60
    if reply:
        y += 70
        cv2.rectangle(img, (40, y - 55), (330, y + 25), (255, 255, 255), -1)
        cv2.putText(img, "Retur aja dulu", (60, y), font, 1.0, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.rectangle(img, (0, Hh - 130), (W, Hh), (255, 255, 255), -1)
    cv2.putText(img, "Ketik pesan", (120, Hh - 60), font, 1.0, (120, 120, 120), 2, cv2.LINE_AA)
    return img


def component_info():
    """Baris informasi komponen (versi, lokasi Tesseract, pendeteksi wajah) untuk Cek Komponen dan uji paket."""
    out = ["mesin: %s (INK_T %s)" % (ENGINE_VER, INK_T)]
    _load_libs()
    if LIB_ERR:
        out.append("OpenCV/NumPy: TIDAK ADA (%s)" % LIB_ERR)
        return out
    out.append("OpenCV %s, NumPy %s, Python %s%s" % (cv2.__version__, np.__version__, platform.python_version(),
                                                    " (paket)" if getattr(sys, "frozen", False) else ""))
    try:
        exe, td = tesseract_paths()
        out.append("Tesseract: %s | data: %s" % (exe, td or "(bawaan)"))
    except VisionUnavailable as e:
        out.append("Tesseract: TIDAK ADA (%s)" % e)
    kind = _face_detector()["kind"]
    out.append("pendeteksi wajah: %s" % ({"cv2": "aktif (OpenCV LBP)", "skimage": "aktif (scikit-image, hanya uji)"}.get(
        kind, "TIDAK AKTIF, hanya deteksi kulit dipakai untuk foto orang")))
    return out


def selftest():
    """Uji cepat komponen. Kembalikan (lolos, daftar_baris_laporan)."""
    rep, ok = [], True
    av, info = available()
    rep.append("komponen: %s (%s)" % ("OK" if av else "GAGAL", info))
    if not av:
        return False, rep + component_info()
    rep.extend(component_info())
    try:
        _w, _h, ls = _getlines(_scale(_synthetic_chat(True)))
        ntpl = sum(1 for l in ls if _is_tpl(l))
        hit = ntpl >= 3
        rep.append("baca teks tiruan: %s (%d baris templat)" % ("OK" if hit else "GAGAL", ntpl))
        ok &= hit
    except Exception as e:
        rep.append("baca teks tiruan: GAGAL (%s)" % e)
        return False, rep
    for reply, want in ((True, TOLAK), (False, TIDAK)):
        try:
            r = analyse_image(_synthetic_chat(reply))
            good = r["decision"] == want
            rep.append("foto tiruan %s -> %s/%s (%s): %s" % ("dengan balasan" if reply else "tanpa balasan",
                                                          r["decision"], r["evidence"], r["secs"], "OK" if good else "GAGAL"))
            ok &= good
        except Exception as e:
            rep.append("foto tiruan: GAGAL (%s)" % e)
            ok = False
    return ok, rep
