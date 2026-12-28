"""Membaca teks toast galat JMS saat 'Cari' di Registrasi Retur. Fungsi murni (tanpa Tk/Playwright) supaya mudah diuji.

Toast JMS berbentuk "<kode>:<kalimat>". Pengenal UTAMA adalah kalimatnya (kode bisa berubah di JMS); kode hanya
pengenal cadangan bila kalimatnya tidak terbaca utuh. Toast yang tidak dikenal TIDAK ditebak: jenisnya kosong."""

NO_SCAN = "NO_SCAN"              # 999006093: belum ada scan paket bermasalah -> menunggu, dicek ulang
SUDAH_REGIS = "SUDAH_REGIS"      # 999006084: sudah didaftarkan retur
SUDAH_KONFIRMASI = "SUDAH_KONFIRMASI"   # 999006120: sudah konfirmasi retur (sesudah 084, 1 menit - 24 jam)
SUDAH_TTD = "SUDAH_TTD"          # 999006122: sudah TTD retur (sesudah 120, paket diterima seller)
# Keputusan admin 28 Des: ketiganya SATU golongan "sudah pernah diregistrasi retur" -> selesai, tidak masuk daftar proses lagi.
REGISTERED = (SUDAH_REGIS, SUDAH_KONFIRMASI, SUDAH_TTD)


def registered(kind):
    return kind in REGISTERED

_PHRASES = (
    (NO_SCAN, ("tidak memiliki scan untuk paket bermasalah",)),
    (SUDAH_TTD, ("telah ttd retur",)),
    (SUDAH_KONFIRMASI, ("telah melakukan konfirmasi retur",)),
    (SUDAH_REGIS, ("telah melakukan regis retur",)),
)
_CODES = {"999006093": NO_SCAN, "999006084": SUDAH_REGIS, "999006120": SUDAH_KONFIRMASI, "999006122": SUDAH_TTD}

LABEL_REGISTERED = "Sudah pernah diregistrasi retur di JMS"
LABELS = {
    SUDAH_KONFIRMASI: LABEL_REGISTERED,
    SUDAH_TTD: LABEL_REGISTERED,
    SUDAH_REGIS: LABEL_REGISTERED,
    NO_SCAN: "Belum ada scan paket bermasalah di JMS",
}


def classify(text):
    """Jenis toast ('' bila tidak dikenal). `text` boleh berupa catatan lengkap, mis.
    'Informasi paket tidak muncul (999006084:AWB ini telah melakukan regis retur!)'."""
    low = " ".join(str(text or "").lower().split())
    if not low:
        return ""
    for kind, phrases in _PHRASES:
        if any(p in low for p in phrases):
            return kind
    for code, kind in _CODES.items():
        if code in low:
            return kind
    return ""


def code_of(text):
    """Kode 9990061xx di awal toast bila ada, kalau tidak ''. Hanya untuk keterangan."""
    import re
    m = re.search(r"\b(9990\d{5})\b", str(text or ""))
    return m.group(1) if m else ""


def note_for(kind, text):
    """Keterangan tabel yang jelas, mengandung kode/teks asli toast supaya admin bisa memeriksa."""
    base = LABELS.get(kind, "")
    c = code_of(text)
    return base + (" (%s)" % c if c and base else "")
