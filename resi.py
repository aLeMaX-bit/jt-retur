"""Standar nomor resi J&T dan pembacaan Excel resi (tanpa Tkinter/Playwright)."""
import re
import json
import os

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "JTReturByAleMax")
PATH = os.path.join(DATA_DIR, "resi_format.json")

MODE_FREE = "free"      # bawaan: awalan tidak diperiksa
MODE_STRICT = "strict"  # awalan diatur pengguna
DEFAULT_LETTERS = ["JY", "JX", "JD", "JO", "JZ", "JJ"]
DEFAULT_DIGITS = ["13"]
TOTAL_DIGITS = 10  # jenis huruf: 2 huruf + 10 angka; jenis angka: tepat 10 angka

_cfg = None


def default_cfg():
    return {"mode": MODE_FREE, "letters": list(DEFAULT_LETTERS), "digits": list(DEFAULT_DIGITS)}


def _clean(cfg):
    out = default_cfg()
    if cfg.get("mode") in (MODE_FREE, MODE_STRICT):
        out["mode"] = cfg["mode"]
    letters = [str(x).strip().upper() for x in cfg.get("letters", []) if re.fullmatch(r"[A-Za-z]{2}", str(x).strip())]
    digits = [str(x).strip() for x in cfg.get("digits", []) if re.fullmatch(r"\d{1,3}", str(x).strip())]
    if "letters" in cfg:
        out["letters"] = list(dict.fromkeys(letters))
    if "digits" in cfg:
        out["digits"] = list(dict.fromkeys(digits))
    return out


def load(path=None, force=False):
    """Baca pengaturan (di-cache). Berkas rusak/tidak ada -> bawaan."""
    global _cfg
    if _cfg is not None and not force and path is None:
        return _cfg
    cfg = default_cfg()
    try:
        with open(path or PATH, encoding="utf-8") as f:
            cfg = _clean(json.load(f))
    except Exception:
        pass
    if path is None:
        _cfg = cfg
    return cfg


def save(cfg, path=None):
    global _cfg
    cfg = _clean(cfg)
    os.makedirs(os.path.dirname(path or PATH), exist_ok=True)
    with open(path or PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    if path is None:
        _cfg = cfg


def set_cfg(cfg):
    """Untuk uji: pakai konfigurasi tanpa menulis berkas."""
    global _cfg
    _cfg = _clean(cfg)


def _strict_core(cfg):
    parts = []
    if cfg["letters"]:
        parts.append("(?:%s)\\d{%d}" % ("|".join(map(re.escape, cfg["letters"])), TOTAL_DIGITS))
    for d in cfg["digits"]:
        parts.append("%s\\d{%d}" % (re.escape(d), TOTAL_DIGITS - len(d)))
    return "(?:%s)" % "|".join(parts) if parts else None


# Bentuk umum (mode bawaan): 2 huruf + 10 angka, atau 10 angka yang tidak diawali 0
# (nomor telepon diawali 0 atau 62, jadi tidak ikut terbaca sebagai resi).
_FREE_CORE = r"(?:[A-Za-z]{2}\d{10}|[1-9]\d{9})"


def normalize(s):
    """Huruf besar dan buang semua spasi/pemisah baris."""
    return re.sub(r"\s+", "", str(s or "")).upper()


def check(s, cfg=None):
    """Return (ok, alasan). alasan kosong bila ok."""
    cfg = cfg or load()
    n = normalize(s)
    if not n:
        return False, "Nomor resi kosong"
    if cfg["mode"] == MODE_FREE:
        return True, ""
    core_re = _strict_core(cfg)
    if core_re and re.fullmatch(core_re, n):
        return True, ""
    m = re.fullmatch(r"([A-Z]{2})(\d*)", n)
    if m:
        if m.group(1) not in cfg["letters"]:
            return False, "Nomor resi salah: awalan huruf %s belum diizinkan" % m.group(1)
        if len(m.group(2)) != TOTAL_DIGITS:
            return False, "Nomor resi salah: harus 2 huruf + tepat %d angka" % TOTAL_DIGITS
    if n.isdigit():
        if len(n) != TOTAL_DIGITS:
            return False, "Nomor resi salah: harus tepat %d angka" % TOTAL_DIGITS
        return False, "Nomor resi salah: awalan angka %s belum diizinkan" % n[:2]
    return False, "Nomor resi salah: bentuk tidak dikenal"


def is_valid(s, cfg=None):
    return check(s, cfg)[0]


def suggest_prefix(s):
    """Dari satu contoh resi, kembalikan ('letters'|'digits', awalan) bila bentuknya 2 huruf+10 angka atau 10 angka."""
    n = normalize(s)
    m = re.fullmatch(r"([A-Z]{2})\d{%d}" % TOTAL_DIGITS, n)
    if m:
        return "letters", m.group(1)
    if re.fullmatch(r"\d{%d}" % TOTAL_DIGITS, n):
        return "digits", n[:2]
    return None


def find_re(cfg=None):
    cfg = cfg or load()
    core_re = _FREE_CORE if cfg["mode"] == MODE_FREE else _strict_core(cfg)
    if not core_re:
        return None
    return re.compile(r"(?<![A-Za-z0-9])" + core_re + r"(?![A-Za-z0-9])", re.IGNORECASE)


def find_all(text, cfg=None):
    """Semua resi di dalam teks, urutan kemunculan, tanpa duplikat."""
    rx = find_re(cfg)
    out = []
    if rx is None:
        return out
    for m in rx.finditer(text or ""):
        r = normalize(m.group(0))
        if r not in out:
            out.append(r)
    return out


def read_pod_excel(path):
    """Excel khusus resi: baca kolom A mulai sel A2 ke bawah. File asli tidak diubah.
    Return list dict: resi (sudah dinormalkan), raw, valid, dup."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows, seen = [], set()
    for r in ws.iter_rows(min_row=2, max_col=1, values_only=True):
        v = r[0] if r else None
        if v is None or not str(v).strip():
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)  # resi angka yang tersimpan sebagai angka di Excel
        raw = str(v).strip()
        resi = normalize(raw)
        ok, why = check(resi)
        rows.append({"resi": resi, "raw": raw, "valid": ok, "why": why, "dup": resi in seen})
        seen.add(resi)
    wb.close()
    return rows
