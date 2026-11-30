"""Logika tampilan murni (tanpa Tkinter): seleksi sel tabel, teks salinan, warna tema."""

PALETTES = {
    # Putih bersih dengan aksen biru kaca / neon
    "light": dict(bg="#ffffff", fg="#0f172a", field="#ffffff", btn="#eaf6ff", btn_active="#cdeaff",
                  head="#e3f4ff", sel="#b9e6ff", sel_fg="#073b5c", accent="#0096e6", accent_hi="#19c3ff",
                  border="#c5e0f5", sub="#64748b", glow="#00d4ff"),
    "dark": dict(bg="#0f1722", fg="#e6f1fa", field="#16212f", btn="#1b2b3d", btn_active="#25405c",
                 head="#1b2b3d", sel="#0e5a7a", sel_fg="#ffffff", accent="#13b8f0", accent_hi="#52d9ff",
                 border="#2b4258", sub="#8fa6ba", glow="#22d3ee"),
}


def lerp_hex(c1, c2, f):
    """Campur dua warna '#rrggbb'; f=0 -> c1, f=1 -> c2."""
    f = max(0.0, min(1.0, f))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * f) for x, y in zip(a, b))


def fade_steps(c1, c2, n=6):
    """Daftar warna bertahap dari c1 ke c2 (tidak termasuk c1, termasuk c2)."""
    return [lerp_hex(c1, c2, k / n) for k in range(1, n + 1)]


class CellSelection:
    """Seleksi persegi panjang sel: klik, geser, Shift+klik, klik judul kolom."""

    def __init__(self):
        self.anchor = None
        self.cursor = None

    def clear(self):
        self.anchor = self.cursor = None

    def start(self, r, c):
        self.anchor = self.cursor = (r, c)

    def extend(self, r, c):
        if self.anchor is None:
            self.start(r, c)
        else:
            self.cursor = (r, c)

    def set_cols(self, c, n_rows):
        self.anchor, self.cursor = (0, c), (n_rows - 1, c)

    def extend_cols(self, c, n_rows):
        if self.anchor is None:
            self.set_cols(c, n_rows)
        else:
            self.anchor = (0, self.anchor[1])
            self.cursor = (n_rows - 1, c)

    def select_all(self, n_rows, n_cols):
        self.anchor, self.cursor = (0, 0), (n_rows - 1, n_cols - 1)

    def rect(self, n_rows, n_cols):
        """(r1, r2, c1, c2) atau None bila belum ada pilihan."""
        if self.anchor is None or self.cursor is None or n_rows <= 0 or n_cols <= 0:
            return None
        r = [min(max(v, 0), n_rows - 1) for v in (self.anchor[0], self.cursor[0])]
        c = [min(max(v, 0), n_cols - 1) for v in (self.anchor[1], self.cursor[1])]
        return min(r), max(r), min(c), max(c)


def make_text(rows, c1, c2, header=None):
    """Teks siap tempel ke Excel: kolom dipisah TAB, baris dipisah baris baru."""
    def clean(v):
        return str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ")
    lines = []
    if header is not None:
        lines.append("\t".join(clean(h) for h in header[c1:c2 + 1]))
    for r in rows:
        lines.append("\t".join(clean(v) for v in r[c1:c2 + 1]))
    return "\n".join(lines)
