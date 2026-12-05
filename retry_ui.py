"""Alat tampilan bersama untuk ketiga bot: dialog pilih jenis kegagalan yang diulang, dan salin tabel ke Excel."""
import tkinter as tk
from collections import Counter
from tkinter import ttk

from i18n import t


def choose_statuses(app, counts, title=None):
    """counts: {status: jumlah}. Tampilkan kotak centang per jenis kegagalan. Return daftar status terpilih
    atau None bila dibatalkan."""
    dlg = app.make_dialog(title or t("retry_title"))
    body = ttk.Frame(dlg, padding=16)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=t("retry_hint"), wraplength=380, justify="left").pack(anchor="w", pady=(0, 8))
    vars_ = {}
    for st, n in counts.items():
        v = tk.BooleanVar(value=False)
        vars_[st] = v
        ttk.Checkbutton(body, text="%s  (%d)" % (st, n), variable=v).pack(anchor="w", pady=2)
    res = {"v": None}

    def ok():
        res["v"] = [s for s, v in vars_.items() if v.get()]
        dlg.destroy()
    bt = ttk.Frame(body)
    bt.pack(fill="x", pady=(14, 0))
    ttk.Button(bt, text=t("retry_go"), style="Accent.TButton", command=ok).pack(side="right")
    ttk.Button(bt, text=t("cancel"), command=dlg.destroy).pack(side="right", padx=6)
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


def attach_copy(app, tv, log=None):
    """Ctrl+A pilih semua baris, Ctrl+C salin, klik kanan menu salin."""
    def sel_all(_e=None):
        tv.selection_set(tv.get_children())
        return "break"

    def cp(_e=None):
        copy_table(app, tv, True, log)
        return "break"
    for seq in ("<Control-a>", "<Control-A>"):
        tv.bind(seq, sel_all)
    for seq in ("<Control-c>", "<Control-C>"):
        tv.bind(seq, cp)
    menu = app.mk_menu(app)
    menu.add_command(label=t("copy"), command=lambda: copy_table(app, tv, True, log))
    menu.add_command(label=t("copy_all"), command=lambda: copy_table(app, tv, False, log))
    menu.add_separator()
    menu.add_command(label=t("select_all"), command=sel_all)

    def pop(e):
        try:
            row = tv.identify_row(e.y)
            if row and row not in tv.selection():
                tv.selection_set(row)
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()
    tv.bind("<Button-3>", pop)
