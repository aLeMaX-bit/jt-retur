"""Standar nomor resi J&T dan pembacaan Excel resi (tanpa Tkinter/Playwright)."""
import re
import csv
import io
import json
import os
import unicodedata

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


def cell_is_resi(txt, cfg=None):
    """Aturan 25 Des: sel A1 berisi nomor resi (apa pun keadaannya, termasuk kurang angka) -> pembacaan mulai dari A1.
    Sel A1 berisi judul/header (mis. "No. Waybill", "AWB", "Resi") -> pembacaan mulai dari A2."""
    t = _cell_text(txt)
    if not t:
        return False
    cfg = cfg or load()
    return bool(parse_text(_cell_for_parse(t, cfg), cfg)["items"])


def first_data_row(first_cell, cfg=None):
    """Nomor baris pertama yang dibaca (1 atau 2) menurut isi sel A1."""
    return 1 if cell_is_resi(first_cell, cfg) else 2


def read_pod_excel(path):
    """Excel khusus resi: HANYA kolom A. Dibaca dari A1 bila A1 berisi nomor resi; bila A1 berisi judul/header,
    dibaca mulai A2. File asli tidak diubah. Return list dict: resi (sudah dinormalkan), raw, valid, dup."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows, seen = [], set()
    for i, r in enumerate(ws.iter_rows(min_row=1, max_col=1, values_only=True), 1):
        v = r[0] if r else None
        if i == 1 and not cell_is_resi(v):
            continue                     # A1 = judul/header: mulai dari A2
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


# =====================================================================================================
# TAHAP 2 (Menu 4 POD -> Retur): empat keadaan resi, pemecah teks tempelan, pembaca daftar resi.
# Satu aturan untuk semua bagian Menu 4 (Excel, Input Resi Manual, nanti WhatsApp, foto POD, JMS, database).
# Fungsi di atas (check, find_all, read_pod_excel) TIDAK diubah; menu lama tetap memakainya.
#
# Empat keadaan (instruksi 14 Des):
#   valid          bentuknya sesuai aturan resi yang sedang dipakai (Menu Format Resi)
#   tidak_valid    bentuknya salah: terlalu panjang, awalan tidak diizinkan, mirip nomor telepon, bentuk asing
#   tidak_lengkap  mirip resi tetapi kurang angka/huruf (kemungkinan terpotong)
#   tidak_terbaca  ada karakter rusak (?, *, #, tanda hubung di dalam) atau huruf yang mirip angka (O/0, I/1, S/5 ...)
# Resi yang bukan "valid" TIDAK PERNAH diproses otomatis; ia hanya ditandai untuk diperiksa manual. Saran perbaikan
# (kolom suggest) hanya ditampilkan, tidak pernah dipakai tanpa persetujuan pengguna.
# =====================================================================================================
ST_VALID = "valid"
ST_INVALID = "tidak_valid"
ST_SHORT = "tidak_lengkap"
ST_UNREAD = "tidak_terbaca"
STATES = (ST_VALID, ST_INVALID, ST_SHORT, ST_UNREAD)
STATE_ID = {ST_VALID: "Valid", ST_INVALID: "Tidak valid", ST_SHORT: "Tidak lengkap", ST_UNREAD: "Tidak terbaca"}

WHY_ID = {
    "ok": "",
    "short_letters": "Kurang %d angka (harus 2 huruf + 10 angka)",
    "short_digits": "Kurang %d angka (harus 10 angka)",
    "short_prefix": "Huruf awalan kurang (harus 2 huruf + 10 angka)",
    "long_letters": "Kelebihan %d angka (harus 2 huruf + 10 angka)",
    "long_digits": "Kelebihan %d angka (harus 10 angka)",
    "phone_like": "Mirip nomor telepon, bukan resi",
    "prefix_letters": "Awalan huruf %s belum diizinkan",
    "prefix_digits": "Awalan angka %s belum diizinkan",
    "letters3": "Awalan huruf harus tepat 2 huruf",
    "bad_shape": "Bentuk nomor tidak dikenal",
    "junk": "Ada karakter yang tidak terbaca: %s",
    "ocr_like": "Ada huruf yang mirip angka (atau sebaliknya); mungkin %s",
}

MAX_MANUAL = 1000       # batas Input Resi Manual (instruksi 14 Des)
_MAX_ROWS = 50000       # batas baris yang dibaca dari berkas
_MAX_COLS = 30

_ZERO_WIDTH = dict.fromkeys([0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
                             0x2060, 0xFEFF, 0x00AD], None)
_DASH = "\u2010\u2011\u2012\u2013\u2014\u2015"            # macam-macam tanda hubung
# Pemisah antar resi: spasi/Enter/tab, koma, titik koma, titik dua, garis tegak, garis miring, semua jenis tanda petik,
# tanda kurung, titik tengah, tanda sama dengan, plus dan &. Tanda hubung dan titik BUKAN pemisah: "JY-2281623672"
# harus ditandai rusak, bukan dipecah menjadi "JY" dan "2281623672" (itu akan menghasilkan resi yang salah).
_SEP = re.compile("[\\s,;:|/\\\\\"'\u201c\u201d\u201e\u201f\u2018\u2019\u201a\u201b\u00ab\u00bb()\\[\\]{}<>\u2022\u00b7=+&]+")
_EDGE = " .-*_~`!\u2022\u00b7\u2026" + _DASH           # tanda yang dibuang di ujung potongan (mis. *tebal* di WhatsApp)
_OCR_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2", "G": "6"}
_OCR_TO_LETTER = {"0": "O", "1": "I", "5": "S", "8": "B", "2": "Z", "6": "G"}


def _fold(text):
    """Angka/huruf lebar penuh jadi biasa, spasi keras jadi spasi, karakter tak terlihat dibuang."""
    return unicodedata.normalize("NFKC", str(text or "")).translate(_ZERO_WIDTH)


def _edge(n):
    return n.strip(_EDGE)


def _core_re(cfg):
    return _FREE_CORE if cfg["mode"] == MODE_FREE else _strict_core(cfg)


def _shape_ok(n, cfg):
    rx = _core_re(cfg)
    return bool(rx and re.fullmatch(rx, n))


def why_id(code, args=()):
    """Alasan dalam bahasa Indonesia (untuk laporan Excel dan log). Tampilan memakai i18n dengan kode yang sama."""
    s = WHY_ID.get(code, code)
    try:
        return s % tuple(args) if args else s
    except Exception:
        return s


def describe(entry):
    """Keterangan satu entri dalam bahasa Indonesia, termasuk saran bila ada."""
    w = why_id(entry.get("code", ""), entry.get("args", ()))
    sg = entry.get("suggest") or ""
    if sg and entry.get("code") != "ocr_like":
        w = (w + ". " if w else "") + "Mungkin: " + sg
    return w


def _ocr_fix(n, cfg):
    """Resi yang sah bila beberapa huruf yang mirip angka (atau angka yang mirip huruf pada dua karakter awal)
    ditukar. Hanya untuk potongan berukuran resi yang sudah memuat sedikitnya 5 angka asli."""
    if len(n) not in (TOTAL_DIGITS, TOTAL_DIGITS + 2) or sum(c.isdigit() for c in n) < 5:
        return ""
    if len(n) == TOTAL_DIGITS + 2:
        if not any(c.isalpha() for c in n[:2]):
            return ""                    # 12 angka tanpa huruf (mis. nomor telepon) bukan resi huruf yang rusak
        head = "".join(_OCR_TO_LETTER.get(c, c) if c.isdigit() else c for c in n[:2])
        f = head + "".join(_OCR_TO_DIGIT.get(c, c) for c in n[2:])
    else:
        f = "".join(_OCR_TO_DIGIT.get(c, c) for c in n)
    return f if f != n and _shape_ok(f, cfg) else ""


def _judge_alnum(n, cfg):
    if _shape_ok(n, cfg):
        return ST_VALID, "ok", (), ""
    fix = _ocr_fix(n, cfg)
    if fix:
        return ST_UNREAD, "ocr_like", (fix,), fix
    m = re.fullmatch(r"([A-Z]+)(\d+)", n)
    if m:
        L, D = m.group(1), len(m.group(2))
        if len(L) == 2:
            if D == TOTAL_DIGITS:        # bentuk benar tetapi awalan tidak diizinkan (hanya pada mode awalan diatur)
                return ST_INVALID, "prefix_letters", (L,), ""
            if D < TOTAL_DIGITS:
                return (ST_SHORT, "short_letters", (TOTAL_DIGITS - D,), "") if D >= 4 else None
            return ST_INVALID, "long_letters", (D - TOTAL_DIGITS,), ""
        if len(L) == 1:
            if D < 8:
                return None
            if D <= TOTAL_DIGITS:
                return ST_SHORT, "short_prefix", (), ""
            return ST_INVALID, "bad_shape", (), ""
        return (ST_INVALID, "letters3", (), "") if D >= 8 else None
    if n.isdigit():
        d = len(n)
        if d < 8:
            return None                  # nomor urut, tahun, jumlah kecil: bukan calon resi
        if d < TOTAL_DIGITS:
            return ST_SHORT, "short_digits", (TOTAL_DIGITS - d,), ""
        if d == TOTAL_DIGITS:
            if n[0] == "0":
                return ST_INVALID, "phone_like", (), ""
            return ST_INVALID, "prefix_digits", (n[:2],), ""      # bentuk benar tetapi awalan angka tidak diizinkan
        if n[:1] == "0" or n[:2] == "62":
            return ST_INVALID, "phone_like", (), ""
        return ST_INVALID, "long_digits", (d - TOTAL_DIGITS,), ""
    if len(n) >= 8 and sum(c.isdigit() for c in n) >= 6:
        return ST_INVALID, "bad_shape", (), ""
    return None


def _judge(n, cfg):
    junk = re.sub(r"[A-Z0-9]", "", n)
    if not junk:
        return _judge_alnum(n, cfg)
    clean = re.sub(r"[^A-Z0-9]", "", n)
    sug = clean if _shape_ok(clean, cfg) else ""
    shown = "".join(dict.fromkeys(junk))
    if not re.sub("[.\\-" + _DASH + "]", "", junk):
        # hanya titik/tanda hubung di dalam: tanggal, harga, kata bergaris: bukan calon resi, kecuali bila setelah
        # dibersihkan menjadi resi yang sah ("JY-2281623672")
        return (ST_UNREAD, "junk", (shown,), sug) if sug else None
    if len(clean) >= 6 and sum(c.isdigit() for c in clean) >= 4:
        return ST_UNREAD, "junk", (shown,), sug
    return None


def classify(tok, cfg=None):
    """Nilai satu potongan teks sebagai resi. Return dict {resi, state, code, args, suggest}, atau None bila potongan itu
    jelas bukan calon resi (kata biasa, nomor urut, judul kolom). `resi` = potongan yang sudah dirapikan."""
    cfg = cfg or load()
    n = _edge(normalize(_fold(tok)))
    if not n:
        return None
    v = _judge(n, cfg)
    if v is None:
        return None
    state, code, args, sug = v
    return {"resi": n, "state": state, "code": code, "args": list(args), "suggest": sug}


def state_of(tok, cfg=None):
    v = classify(tok, cfg)
    return v["state"] if v else ""


def _tile(n, cfg):
    """Dua resi atau lebih yang menempel tanpa pemisah dipecah bila SELURUH potongan terdiri dari resi sah yang
    berurutan. Bila tidak, potongan dikembalikan utuh (lalu dinilai apa adanya)."""
    if len(n) < 2 * TOTAL_DIGITS or not re.fullmatch(r"[A-Z0-9]+", n):
        return [n]
    rx = _core_re(cfg)
    if not rx or not re.fullmatch("(?:%s)+" % rx, n):
        return [n]
    parts = re.findall(rx, n)
    return parts if len(parts) > 1 and "".join(parts) == n else [n]


def _rejoin(toks, cfg):
    """Awalan huruf resi yang terpisah spasi dari angkanya ("JY 2281623672") disambung kembali, tetapi hanya bila
    awalan itu terdaftar di Menu Format Resi dan hasilnya resi yang sah ("No 1328162367" tidak disambung)."""
    out, i = [], 0
    while i < len(toks):
        a = toks[i]
        if i + 1 < len(toks) and re.fullmatch(r"[A-Za-z]{2}", a) and a.upper() in cfg["letters"] \
                and re.fullmatch(r"\d+", toks[i + 1]) and _shape_ok((a + toks[i + 1]).upper(), cfg):
            out.append(a + toks[i + 1])
            i += 2
        else:
            out.append(a)
            i += 1
    return out


def parse_text(text, cfg=None):
    """Pecah teks tempelan menjadi daftar resi berurutan, tanpa duplikat (satu yang tersisa).
    Return {"items": [entri], "tokens": jumlah potongan, "ignored": jumlah potongan yang bukan resi, "dups": jumlah
    ganda yang dibuang}. Entri: {resi, raw, state, code, args, suggest, n}. n = berapa kali muncul."""
    cfg = cfg or load()
    items, seen = [], {}
    tokens = ignored = dups = 0
    for line in _fold(text).splitlines():
        toks = [e for e in (_edge(p) for p in _SEP.split(line)) if e]
        for tk in _rejoin(toks, cfg):
            tokens += 1
            for piece in _tile(normalize(tk), cfg):
                v = classify(piece, cfg)
                if v is None:
                    ignored += 1
                    continue
                if v["resi"] in seen:
                    seen[v["resi"]]["n"] += 1
                    dups += 1
                    continue
                v["raw"] = tk if piece == normalize(tk) else piece
                v["n"] = 1
                seen[v["resi"]] = v
                items.append(v)
    return {"items": items, "tokens": tokens, "ignored": ignored, "dups": dups}


def count_states(items):
    """{state: jumlah} untuk semua keadaan (nol bila tidak ada)."""
    out = dict.fromkeys(STATES, 0)
    for it in items:
        out[it["state"]] = out.get(it["state"], 0) + 1
    return out


def reclassify(resi, cfg=None):
    """Nilai ulang resi yang sudah tersimpan (aturan Format Resi bisa berubah sejak disimpan). Resi yang kini bukan
    calon resi tetap dikembalikan sebagai tidak_valid agar tidak hilang dari daftar tanpa sepengetahuan pengguna."""
    cfg = cfg or load()
    v = classify(resi, cfg)
    if v is None:
        n = normalize(_fold(resi))
        v = {"resi": n, "state": ST_INVALID, "code": "bad_shape", "args": [], "suggest": ""}
    return v


# ------------------------------------------------------------------ pembaca berkas daftar resi
def _col_letter(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell_text(v):
    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)                       # resi angka yang tersimpan sebagai angka di Excel: jangan jadi "123.0"
    return str(v).strip()


def _cell_for_parse(txt, cfg):
    """Isi satu sel dipakai utuh bila (setelah spasi dibuang) berupa SATU resi sah, mis. "JY 2281623672"."""
    if txt and not re.search(r"[\n\r,;\t]", txt):
        n = normalize(_fold(txt))
        if re.fullmatch(r"[A-Z0-9]+", n) and _shape_ok(n, cfg):
            return n
    return txt


def _from_grid(grid, cfg):
    """grid = daftar baris (daftar teks sel). Pilih kolom dengan resi sah terbanyak (seri: yang paling kiri); bila tidak
    ada satu pun, kolom yang paling banyak calon resinya; bila tetap kosong, kolom A."""
    ncol = max((len(r) for r in grid), default=0)
    best, scores = (0, 0, 0), []
    for c in range(ncol):
        ok = cand = 0
        for r in grid:
            t = r[c] if c < len(r) else ""
            if not t:
                continue
            for e in parse_text(_cell_for_parse(t, cfg), cfg)["items"]:
                cand += 1
                ok += e["state"] == ST_VALID
        scores.append((ok, cand))
        if (ok, cand) > best[:2]:
            best = (ok, cand, c)
    col = best[2]
    cells = [(r[col] if col < len(r) else "") for r in grid]
    res = parse_text("\n".join(_cell_for_parse(t, cfg) for t in cells if t), cfg)
    res["column"] = _col_letter(col) if ncol else ""
    res["rows"] = sum(1 for t in cells if t)
    res["others"] = [(_col_letter(i), s[0]) for i, s in enumerate(scores) if i != col and s[0] > 0]
    return res


def _from_column_a(grid, cfg):
    """Aturan 25 Des: hanya KOLOM A. A1 berisi resi -> mulai A1; A1 berisi judul/header -> mulai A2."""
    cells = [(r[0] if r else "") for r in grid]
    if cells and cells[0] and not cell_is_resi(cells[0], cfg):
        cells = cells[1:]
    res = parse_text("\n".join(_cell_for_parse(t, cfg) for t in cells if t), cfg)
    res["column"] = "A" if grid else ""
    res["rows"] = sum(1 for t in cells if t)
    res["others"] = []
    return res


def _read_text_file(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def read_resi_file(path, cfg=None):
    """Baca daftar resi dari Excel (.xlsx/.xlsm), .csv atau .txt. Berkas asli tidak diubah; hanya KOLOM A yang dibaca
    (A1 resi -> mulai A1; A1 judul -> mulai A2; kolom lain diabaikan). Return seperti parse_text ditambah
    {"column": huruf kolom, "sheet": nama lembar, "rows": sel terisi, "others": [(kolom, jumlah)] kolom lain berisi resi}."""
    cfg = cfg or load()
    ext = os.path.splitext(str(path))[1].lower()
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            sheets = [wb.active] + [s for s in wb.worksheets if s.title != wb.active.title]
            first = None
            for ws in sheets:
                grid = [[_cell_text(v) for v in row] for row in
                        ws.iter_rows(max_row=_MAX_ROWS, max_col=1, values_only=True)]
                res = _from_column_a(grid, cfg)
                res["sheet"] = ws.title
                if first is None:
                    first = res
                if count_states(res["items"])[ST_VALID]:
                    return res
            return first or {"items": [], "tokens": 0, "ignored": 0, "dups": 0, "column": "", "rows": 0,
                             "others": [], "sheet": ""}
        finally:
            wb.close()
    if ext == ".xls":
        raise ValueError("xls")          # format Excel lama: pemanggil menampilkan pesan agar disimpan sebagai .xlsx
    text = _read_text_file(path)
    if ext == ".csv":
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except Exception:
            dialect = csv.excel
        grid = [[_cell_text(v) for v in row[:1]] for _, row in zip(range(_MAX_ROWS), csv.reader(io.StringIO(text), dialect))]
        res = _from_column_a(grid, cfg)
        res["sheet"] = ""
        return res
    res = parse_text(text, cfg)
    res.update(column="", rows=res["tokens"], others=[], sheet="")
    return res
