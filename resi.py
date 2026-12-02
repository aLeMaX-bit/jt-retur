"""Standar nomor resi J&T dan pembacaan Excel resi (tanpa Tkinter/Playwright)."""
import re

PREFIXES = ("JY", "JX", "JD", "JO", "JZ", "JJ")
# Jenis 1-6: awalan huruf + tepat 10 angka. Jenis 7: tepat 10 angka, diawali 13.
VALID_RE = re.compile(r"^(?:(?:JY|JX|JD|JO|JZ|JJ)\d{10}|13\d{8})$")
# Untuk mencari resi di dalam teks (caption): tidak boleh bagian dari huruf/angka yang lebih panjang.
FIND_RE = re.compile(r"(?<![A-Za-z0-9])(?:(?:JY|JX|JD|JO|JZ|JJ)\d{10}|13\d{8})(?![A-Za-z0-9])", re.IGNORECASE)


def normalize(s):
    """Huruf besar dan buang semua spasi/pemisah baris."""
    return re.sub(r"\s+", "", str(s or "")).upper()


def is_valid(s):
    return bool(VALID_RE.match(normalize(s)))


def find_all(text):
    """Semua resi valid di dalam teks, urutan kemunculan, tanpa duplikat."""
    out = []
    for m in FIND_RE.finditer(text or ""):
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
        rows.append({"resi": resi, "raw": raw, "valid": is_valid(resi), "dup": resi in seen})
        seen.add(resi)
    wb.close()
    return rows
