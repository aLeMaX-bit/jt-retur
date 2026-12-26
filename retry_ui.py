"""Alat tampilan bersama untuk ketiga bot: dialog pilih jenis kegagalan yang diulang, dan salin tabel ke Excel."""
import tkinter as tk
from collections import Counter
from tkinter import ttk

from i18n import t


def choose_statuses(app, counts, title=None):
    """counts: {status: jumlah}. Tampilkan kotak centang per jenis kegagalan. Return daftar status terpilih
    atau None bila dibatalkan."""
    import widgets_b
    from anim import AnimButton
    dlg = app.make_dialog(title or t("retry_title"))
    pal, fam = app.pal(), app.font_family
    body = tk.Frame(dlg, bg=pal["bg"])
    body.pack(fill="both", expand=True, padx=24, pady=20)
    tk.Label(body, text=t("retry_hint"), bg=pal["bg"], fg=pal["fg"], font=(fam, 11), wraplength=420,
             justify="left").pack(anchor="w", pady=(0, 10))
    vars_ = {}
    for st, n in counts.items():
        v = tk.BooleanVar(value=False)
        vars_[st] = v
        widgets_b.check(body, pal, (fam, 11), "%s  (%d)" % (st, n), v).pack(anchor="w", pady=2)
    res = {"v": None}

    def ok():
        res["v"] = [s for s, v in vars_.items() if v.get()]
        dlg.destroy()
    bt = tk.Frame(body, bg=pal["bg"])
    bt.pack(fill="x", pady=(18, 0))
    AnimButton(bt, t("retry_go"), ok, pal, "accent", font=(fam, 10)).pack(side="right")
    AnimButton(bt, t("cancel"), dlg.destroy, pal, "normal", font=(fam, 10)).pack(side="right", padx=8)
    app.center(dlg)
    dlg.grab_set()
    dlg.wait_window()
    return res["v"] or None


def count_failed(items, retry_statuses):
    c = Counter(it["status"] for it in items if it["status"] in retry_statuses)
    return {s: c[s] for s in retry_statuses if c.get(s)}


def _rows(tv, selected_only):
    ids = tv.selection() if selected_only else ()
    if not ids:
        ids = tv.get_children()
    cols = tv["columns"]
    header = [tv.heading(c)["text"].replace("▸ ", "") for c in cols]
    return header, [tv.item(i)["values"] for i in ids]


def copy_table(app, tv, selected_only=True, log=None):
    """Salin baris tabel (semua kolom, dengan judul) ke papan klip; ditempel ke Excel langsung jadi sel."""
    import uitools
    header, rows = _rows(tv, selected_only)
    if not rows:
        if log:
            log(t("copy_none"))
        return 0
    text = uitools.make_text(rows, 0, len(header) - 1, header)
    app.clipboard_clear()
    app.clipboard_append(text)
    app.update()
    if log:
        log(t("copied", len(rows), len(header)))
    return len(rows)


def attach_copy(app, tv, log=None, sync_rows=False):
    """Pilih sel / blok sel lalu Ctrl+C menyalin hanya sel terpilih (lihat cellcopy.CellCopy)."""
    from cellcopy import CellCopy
    try:
        from celltip import CellTip
        CellTip(app, tv)          # isi sel yang terpotong tampil lengkap saat mouse diarahkan
    except Exception:
        pass
    return CellCopy(app, tv, log, sync_rows)
