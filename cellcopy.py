"""Pilih sel / blok sel di tabel (Treeview) lalu salin hanya sel yang dipilih (siap tempel ke Excel).

Klik = satu sel, geser = blok, Shift+klik = perluas, klik judul kolom = satu kolom, Ctrl+A = semua.
Sel terpilih diberi bingkai berwarna (bukan sorotan satu baris penuh) supaya jelas apa yang disalin."""
import tkinter as tk

import uitools
from i18n import t


class CellCopy:
    def __init__(self, app, tv, log=None, sync_rows=False):
        """sync_rows=True (tabel Menu 4): baris yang tersentuh blok juga menjadi pilihan asli tabel, jadi tombol seperti
        Hapus Terpilih / Terapkan Alasan ke Terpilih tetap bekerja pada baris yang Anda blok."""
        self.app, self.tv, self.log = app, tv, log
        self.sync_rows, self._by_cols, self._auto = sync_rows, False, None
        self.sel = uitools.CellSelection()
        self.cols = list(tv["columns"])
        self._titles = {c: tv.heading(c)["text"] for c in self.cols}
        self._lines = [tk.Frame(tv, height=2, width=2, bd=0) for _ in range(4)]
        self._last = None
        self._ctx = app.mk_menu(app)
        self._ctx.add_command(label=t("copy"), command=lambda: self.copy("sel"))
        self._ctx.add_command(label=t("copy_row"), command=lambda: self.copy("rows"))
        self._ctx.add_command(label=t("copy_col"), command=lambda: self.copy("cols"))
        self._ctx.add_command(label=t("copy_all"), command=lambda: self.copy("all"))
        self._ctx.add_separator()
        self._ctx.add_command(label=t("select_all"), command=self.select_all)
        tv.bind("<Button-1>", self.on_press)
        tv.bind("<B1-Motion>", self.on_drag)
        tv.bind("<ButtonRelease-1>", self._stop_auto, add="+")
        tv.bind("<Button-3>", self.on_right)
        for seq in ("<Control-c>", "<Control-C>"):
            tv.bind(seq, lambda e: (self.copy("sel"), "break")[1])
        for seq in ("<Control-a>", "<Control-A>"):
            tv.bind(seq, lambda e: (self.select_all(), "break")[1])
        self._tick()

    # ---------- data ----------
    def _kids(self):
        return list(self.tv.get_children())

    def _rect(self):
        return self.sel.rect(len(self._kids()), len(self.cols))

    def _col_at(self, x):
        try:
            return int(str(self.tv.identify_column(x)).lstrip("#")) - 1
        except Exception:
            return None

    def _row_at(self, y):
        iid = self.tv.identify_row(y)
        return self.tv.index(iid) if iid else None

    # ---------- mouse ----------
    def on_press(self, e):
        region = self.tv.identify_region(e.x, e.y)
        self._resizing = region == "separator"
        if self._resizing:
            return None  # pelebaran kolom tetap bekerja
        self.tv.focus_set()
        shift = bool(e.state & 0x0001)
        n = len(self._kids())
        col = self._col_at(e.x)
        ok_col = col is not None and 0 <= col < len(self.cols)
        self._by_cols = region == "heading"
        if region == "heading":
            if n and ok_col:
                (self.sel.extend_cols if shift else self.sel.set_cols)(col, n)
        else:
            row = self._row_at(e.y)
            if row is not None and ok_col:
                (self.sel.extend if shift else self.sel.start)(row, col)
            elif row is None:
                self.sel.clear()
        self.paint()
        return "break"

    def on_drag(self, e):
        if getattr(self, "_resizing", False):
            return None  # sedang menggeser batas kolom
        self._ev = e
        self._drag_step()
        return "break"

    def _drag_step(self):
        """Perluas blok mengikuti mouse; bila mouse di luar tabel (atas/bawah), tabel ikut menggulir sendiri."""
        e = getattr(self, "_ev", None)
        if e is None:
            return
        h = self.tv.winfo_height()
        y = min(max(e.y, 24), max(h - 4, 25))
        if e.y < 24:
            self.tv.yview_scroll(-1, "units")
        elif e.y > h - 4:
            self.tv.yview_scroll(1, "units")
        row, col = self._row_at(y), self._col_at(min(max(e.x, 1), max(self.tv.winfo_width() - 2, 2)))
        if row is not None and col is not None and 0 <= col < len(self.cols):
            self.sel.extend(row, col)
            self.paint()
        if self._auto is not None:
            try:
                self.tv.after_cancel(self._auto)
            except Exception:
                pass
            self._auto = None
        if e.y < 24 or e.y > h - 4:
            self._auto = self.tv.after(70, self._drag_step)

    def _stop_auto(self, _e=None):
        self._ev = None
        if self._auto is not None:
            try:
                self.tv.after_cancel(self._auto)
            except Exception:
                pass
            self._auto = None

    def on_right(self, e):
        rc = self._rect()
        row, col = self._row_at(e.y), self._col_at(e.x)
        inside = rc and row is not None and col is not None and rc[0] <= row <= rc[1] and rc[2] <= col <= rc[3]
        if not inside:
            self.on_press(e)
        try:
            self._ctx.tk_popup(e.x_root, e.y_root)
        finally:
            self._ctx.grab_release()

    def select_all(self):
        n = len(self._kids())
        if n:
            self.sel.select_all(n, len(self.cols))
            self.paint()

    def clear(self):
        self.sel.clear()
        self.paint()

    # ---------- tampilan ----------
    def paint(self):
        rc = self._rect()
        try:
            if self.sync_rows and rc and not self._by_cols:
                kids = self._kids()
                self.tv.selection_set(kids[rc[0]:rc[1] + 1])
            else:
                self.tv.selection_remove(self.tv.selection())  # tanpa sorotan baris penuh
        except Exception:
            pass
        for i, c in enumerate(self.cols):
            mark = "▸ " if rc and rc[2] <= i <= rc[3] else ""
            self.tv.heading(c, text=mark + self._titles[c].replace("▸ ", ""))
        if rc is None and self.log:
            self.log(t("copy_none"))
        elif rc and self.log:
            self.log(t("sel_hint", rc[1] - rc[0] + 1, rc[3] - rc[2] + 1))
        self._last = None
        self._draw()

    def retitle(self):
        """Panggil setelah judul kolom diganti (mis. ganti bahasa)."""
        self._titles = {c: self.tv.heading(c)["text"].replace("▸ ", "") for c in self.cols}

    def _draw(self):
        rc = self._rect()
        kids = self._kids()
        try:
            color = self.app.pal()["accent"]
        except Exception:
            color = "#d71920"
        box = None
        if rc:
            r1, r2, c1, c2 = rc
            a = self.tv.bbox(kids[r1], self.cols[c1]) if r1 < len(kids) else None
            b = self.tv.bbox(kids[r2], self.cols[c2]) if r2 < len(kids) else None
            if not a:  # baris pertama di luar layar: potong di tepi atas
                a = self.tv.bbox(kids[r1], self.cols[c1])
            if a and b:
                box = (a[0], a[1], b[0] + b[2], b[1] + b[3])
        key = (box, color)
        if key == self._last:
            return
        self._last = key
        if not box:
            for f in self._lines:
                f.place_forget()
            return
        x1, y1, x2, y2 = box
        w, h = max(x2 - x1, 2), max(y2 - y1, 2)
        spec = ((x1, y1, w, 2), (x1, y2 - 2, w, 2), (x1, y1, 2, h), (x2 - 2, y1, 2, h))
        for f, (x, y, ww, hh) in zip(self._lines, spec):
            f.configure(bg=color)
            f.place(x=x, y=y, width=ww, height=hh)
            f.lift()

    def _tick(self):
        try:
            if self._rect():
                self._draw()
            self.tv.after(150, self._tick)
        except Exception:
            pass  # tabel sudah dihancurkan

    # ---------- salin ----------
    def copy(self, mode="sel"):
        kids = self._kids()
        n, m = len(kids), len(self.cols)
        rc = self._rect()
        header = [self._titles[c].replace("▸ ", "") for c in self.cols]
        use_header = None
        if mode == "all":
            rc, use_header = ((0, n - 1, 0, m - 1) if n else None), header
        elif rc is not None and mode == "rows":
            rc = (rc[0], rc[1], 0, m - 1)
        elif rc is not None and mode == "cols":
            rc = (0, n - 1, rc[2], rc[3])
            use_header = header
        if rc is None:
            if self.log:
                self.log(t("copy_none"))
            return 0
        r1, r2, c1, c2 = rc
        rows = [self.tv.item(i)["values"] for i in kids[r1:r2 + 1]]
        self.app.clipboard_clear()
        self.app.clipboard_append(uitools.make_text(rows, c1, c2, use_header))
        self.app.update()
        if self.log:
            self.log(t("copied", r2 - r1 + 1, c2 - c1 + 1))
        return r2 - r1 + 1
