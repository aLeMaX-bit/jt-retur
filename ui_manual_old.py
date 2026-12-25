"""Kotak "Input Resi Manual" untuk tiga menu lama (Registrasi Retur, Download POD, Print Resi).
Sama seperti di menu ungu: tempel resi (satu per baris, atau dipisah spasi/koma/Tab), lihat hitungannya, lalu pakai.
Menu lama tetap memakai Excel seperti biasa; daftar manual hanya menggantikan Excel selama dipilih."""
import re
import tkinter as tk

import about_dev
import reasons
import resi as R
import widgets_b
from anim import AnimButton
from i18n import t

MAX_MANUAL = 1000
EXCEL_REASONS = ("Telepon tidak diangkat atau non-aktif", "Menolak pembayaran DFOD / COD")


def rows_pod(text):
    """Baris seperti R.read_pod_excel: resi, raw, valid, why, dup (daftar tanpa duplikat; aturan Menu Format Resi)."""
    rows = []
    for e in R.parse_text(text)["items"][:MAX_MANUAL]:
        raw = e["resi"]
        resi = R.normalize(raw)
        ok, why = R.check(resi)
        rows.append({"resi": resi, "raw": raw, "valid": ok, "why": why, "dup": False})
    return rows


def rows_retur(text, default_reason):
    """Baris seperti core.read_excel: awb, reason, dup. Alasan sendiri per baris: 'RESI;alasan' atau 'RESI<Tab>alasan'."""
    rows, seen = [], set()
    for line in text.splitlines():
        parts = re.split(r"[\t;|]", line, maxsplit=1)
        reason = parts[1].strip() if len(parts) > 1 and parts[1].strip() else default_reason
        for e in R.parse_text(parts[0])["items"]:
            awb = e["resi"]
            rows.append({"awb": awb, "reason": reason, "dup": awb in seen})
            seen.add(awb)
            if len(rows) >= MAX_MANUAL:
                return rows
    return rows


class ManualOld:
    """key: palet menu ('retur' | 'pod' | 'print'). with_reason: tampilkan pilihan alasan (hanya Registrasi Retur).
    on_ok(rows) dipanggil dengan daftar baris, lalu kotak ditutup."""

    def __init__(self, app, key, on_ok, with_reason=False):
        self.app, self.key, self.on_ok, self.with_reason = app, key, on_ok, with_reason
        pal, fam = app.pal(key), app.font_family
        self.pal = pal
        dlg = tk.Toplevel(app)
        self.dlg = dlg
        try:
            about_dev.set_icon(dlg)
        except Exception:
            pass
        dlg.title(t("man_title"))
        dlg.configure(bg=pal["bg"])
        dlg.transient(app)
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        dw, dh = min(820, sw - 40), min(620, sh - 110)
        dlg.geometry("%dx%d+%d+%d" % (dw, dh, max(0, (sw - dw) // 2), max(0, (sh - dh) // 3)))
        dlg.minsize(min(560, dw), min(420, dh))
        bot = tk.Frame(dlg, bg=pal["bg"])
        bot.pack(side="bottom", fill="x", padx=18, pady=12)
        AnimButton(bot, t("man_close"), self.close, pal, "normal", font=(fam, 10), bg=pal["bg"]).pack(side="right")
        AnimButton(bot, t("man_use"), self.use, pal, "accent", font=(fam, 10), bg=pal["bg"]).pack(side="right", padx=(0, 8))
        tk.Label(dlg, text=t("man_hint_retur" if with_reason else "man_hint", MAX_MANUAL), bg=pal["bg"], fg=pal["fg"],
                 font=(fam, 10), justify="left", anchor="w", wraplength=760).pack(side="top", fill="x", padx=18, pady=(14, 6))
        self.reason = None
        if with_reason:
            rf = tk.Frame(dlg, bg=pal["bg"])
            rf.pack(side="top", fill="x", padx=18, pady=(0, 6))
            tk.Label(rf, text=t("man_reason"), bg=pal["bg"], fg=pal["fg"], font=(fam, 10)).pack(side="left")
            self.reason = widgets_b.ComboB(rf, pal, (fam, 10), list(EXCEL_REASONS), width=36, bg=pal["bg"])
            self.reason.current(0)
            self.reason.pack(side="left", padx=(8, 0))
        self.lbl = tk.Label(dlg, text="", bg=pal["bg"], fg=pal["fg"], font=(fam, 10), anchor="w", justify="left", wraplength=760)
        self.lbl.pack(side="bottom", fill="x", padx=18, pady=(4, 0))
        tf = tk.Frame(dlg, bg=pal["bg"])
        tf.pack(side="top", fill="both", expand=True, padx=18)
        self.txt = tk.Text(tf, bg=pal["btn"], fg=pal["fg"], insertbackground=pal["fg"], relief="flat", bd=6, font=(fam, 11),
                           highlightthickness=0, undo=True, wrap="word")
        sb = widgets_b.ScrollB(tf, self.txt.yview, pal["bg"])
        self.txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="both", expand=True)
        self._job = None
        for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            self.txt.bind(seq, lambda e: self.later())
        self.txt.focus_set()
        self.recount()

    def later(self):
        if self._job is not None:
            try:
                self.dlg.after_cancel(self._job)
            except Exception:
                pass
        self._job = self.dlg.after(250, self.recount)

    def rows(self):
        text = self.txt.get("1.0", "end")
        if self.with_reason:
            return rows_retur(text, self.reason.get() if self.reason is not None else EXCEL_REASONS[0])
        return rows_pod(text)

    def recount(self):
        self._job = None
        try:
            rows = self.rows()
        except Exception as e:
            self.lbl.config(text=str(e)[:200])
            return None
        bad = sum(1 for r in rows if not r.get("valid", True))
        self.lbl.config(text=t("man_count", len(rows), bad))
        return rows

    def use(self):
        rows = self.rows()
        if not rows:
            self.lbl.config(text=t("man_empty"))
            return
        self.on_ok(rows)
        self.close()

    def close(self):
        try:
            self.dlg.destroy()
        except Exception:
            pass


def open_manual(app, key, on_ok, with_reason=False, holder=None):
    """Buka kotak (satu saja pada satu waktu)."""
    cur = getattr(app, "_manual_old", None)
    if cur is not None:
        try:
            if cur.dlg.winfo_exists():
                cur.dlg.lift()
                cur.dlg.focus_force()
                return cur
        except Exception:
            pass
    app._manual_old = ManualOld(app, key, on_ok, with_reason)
    return app._manual_old
