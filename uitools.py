"""Logika tampilan murni (tanpa Tkinter): seleksi sel tabel, teks salinan, warna tema."""

PALETTES = {
    # Putih bersih dengan aksen biru kaca / neon
    "light": dict(bg="#ffffff", fg="#0f172a", field="#ffffff", btn="#eaf6ff", btn_active="#cdeaff",
                  head="#e3f4ff", sel="#b9e6ff", sel_fg="#073b5c", accent="#0096e6", accent_hi="#19c3ff",
                  border="#c5e0f5", sub="#64748b", glow="#00d4ff"),
    "dark": dict(bg="#1a1b1f", fg="#e8e8ea", field="#23252b", btn="#2f323a", btn_active="#3a3e48",
                 head="#23252b", sel="#4a2326", sel_fg="#ffffff", accent="#ff4d4f", accent_hi="#ff6b6d",
                 border="#2f323a", sub="#8b8f99", glow="#ff7b7b"),
}


TABS = ("retur", "pod", "print", "podretur")

# Warna per tab (isi seluruh tab ikut berwarna): merah = Registrasi Retur, hijau = Download POD, oranye = Print Resi,
# ungu magenta = POD → Retur (menu 4). Warna ungu cukup diubah di sini (dua baris: terang dan gelap).
TAB_COLORS = {
    "light": {
        "retur": dict(bg="#fff4f4", btn="#ffe3e3", btn_active="#ffc9c9", head="#ffd6d6", sel="#ffb3b3",
                      sel_fg="#5b0a0a", accent="#d71920", accent_hi="#ef4444", border="#f3b9b9", glow="#ff5a5f"),
        "pod": dict(bg="#f1fbf3", btn="#dcf5e2", btn_active="#bfeccb", head="#cdf0d7", sel="#a8e6bb",
                    sel_fg="#0a3d1c", accent="#128c4a", accent_hi="#25d366", border="#b5e3c4", glow="#25d366"),
        "print": dict(bg="#fff8f1", btn="#ffe9d6", btn_active="#ffd7b5", head="#ffe0c4", sel="#ffc999",
                      sel_fg="#5a2a00", accent="#ea6a0a", accent_hi="#ff8a3d", border="#f5cfae", glow="#ff9a55"),
        "podretur": dict(bg="#fdf4ff", btn="#fae8ff", btn_active="#f5d0fe", head="#f3d9fb", sel="#f0abfc",
                         sel_fg="#4a044e", accent="#a21caf", accent_hi="#c026d3", border="#e9b8f5", glow="#d946ef"),
        "tutorial": dict(accent="#2563eb", accent_hi="#3b82f6", glow="#60a5fa"),
    },
    "dark": {
        "retur": dict(bg="#1a1b1f", btn="#2f323a", btn_active="#3a3e48", head="#23252b", sel="#4a2326",
                      sel_fg="#ffffff", accent="#ff4d4f", accent_hi="#ff6b6d", border="#2f323a", glow="#ff7b7b"),
        "pod": dict(bg="#1a1b1f", btn="#2f323a", btn_active="#3a3e48", head="#23252b", sel="#1c4a31",
                    sel_fg="#ffffff", accent="#22b45e", accent_hi="#25d366", border="#2f323a", glow="#4ade80"),
        "print": dict(bg="#1a1b1f", btn="#2f323a", btn_active="#3a3e48", head="#23252b", sel="#4a3320",
                      sel_fg="#ffffff", accent="#ff8a3d", accent_hi="#ffa05f", border="#2f323a", glow="#ffb37a"),
        "podretur": dict(bg="#1a1b1f", btn="#2f323a", btn_active="#3a3e48", head="#23252b", sel="#4a1d52",
                         sel_fg="#ffffff", accent="#c026d3", accent_hi="#d946ef", border="#2f323a", glow="#e879f9"),
        "tutorial": dict(accent="#3b82f6", accent_hi="#60a5fa", glow="#93c5fd"),
    },
}


def tab_palette(theme, tab):
    """Palet tema (terang/gelap) yang warnanya diganti sesuai tab aktif."""
    p = dict(PALETTES.get(theme, PALETTES["light"]))
    p.update(TAB_COLORS.get(theme, TAB_COLORS["light"]).get(tab, {}))
    return p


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


def front(app):
    """Bawa jendela Dadju ke depan agar kotak konfirmasi tidak tersembunyi di belakang Chrome."""
    try:
        app.deiconify()
        app.lift()
        app.attributes("-topmost", True)
        app.update()
        app.attributes("-topmost", False)
        app.focus_force()
    except Exception:
        pass
