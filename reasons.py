"""Pemetaan alasan retur: alasan di Excel -> pilihan dropdown JMS. Disimpan di reasons.json."""
import json
import os
import re

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "JTReturByAleMax")
PATH = os.path.join(DATA_DIR, "reasons.json")

JMS_OPTIONS = [
    "Cancel Order oleh E-commerce",
    "Penerima menolak paket karena kemasan paket rusak",
    "Double Nomor Resi (Waybill)",
    "Dangerous Goods",
    "Paket Crosslabel",
    "Penerima Menolak Pembayaran DFOD",
    "Alamat Tidak Dapat Ditemukan",
    "Pengirim Meminta Retur",
    "Penerima Menolak Pembayaran COD",
    "Penerima Tidak Dapat Dihubungi",
    "Penerima Menolak Menerima Paket",
]
DD_TIDAK_DIHUBUNGI = "Penerima Tidak Dapat Dihubungi"
DD_MENOLAK_PAKET = "Penerima Menolak Menerima Paket"

DEFAULT_PAIRS = [
    {"keyword": k, "jms": DD_TIDAK_DIHUBUNGI}
    for k in ("telepon", "telpon", "tidak diangkat", "non-aktif", "nonaktif")
] + [
    {"keyword": k, "jms": DD_MENOLAK_PAKET}
    for k in ("menolak pembayaran", "dfod")
]

MODES = ("skip", "default", "stop")


def default_cfg():
    return {"pairs": [dict(p) for p in DEFAULT_PAIRS],
            "jms_options": list(JMS_OPTIONS),
            "empty_mode": "default", "empty_jms": DD_TIDAK_DIHUBUNGI,
            "unknown_mode": "skip", "unknown_jms": DD_TIDAK_DIHUBUNGI,
            "favorites": []}


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def load(path=PATH):
    cfg = default_cfg()
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d.get("pairs"), list):
            cfg["pairs"] = [{"keyword": norm(p.get("keyword")), "jms": str(p.get("jms", "")).strip()}
                            for p in d["pairs"] if norm(p.get("keyword")) and str(p.get("jms", "")).strip()]
        if isinstance(d.get("jms_options"), list) and d["jms_options"]:
            cfg["jms_options"] = [str(x) for x in d["jms_options"]]
        if isinstance(d.get("favorites"), list):
            fav = []
            for x in d["favorites"]:
                if isinstance(x, str) and x.strip() and x not in fav:
                    fav.append(x)
            cfg["favorites"] = fav
        for k in ("empty_jms", "unknown_jms"):
            if d.get(k):
                cfg[k] = str(d[k])
        for k in ("empty_mode", "unknown_mode"):
            if d.get(k) in MODES:
                cfg[k] = d[k]
    except Exception:
        pass
    return cfg


def save(cfg, path=PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


class Favs:
    """Alasan retur favorit (tombol bintang di dropdown). Urutan = urutan klik; bisa dipindah atas/bawah.
    Disimpan di reasons.json. Bila cfg diberikan (dialog Alasan Retur) perubahan ditulis ke cfg itu juga,
    supaya tidak tertimpa saat dialog menyimpan."""

    def __init__(self, cfg=None, path=None):
        self.cfg, self.path = cfg, path

    def _c(self):
        return self.cfg if self.cfg is not None else load(self.path or PATH)

    def _save(self, c):
        save(c, self.path or PATH)

    def get(self):
        return list(self._c().get("favorites", []))

    def toggle(self, v):
        c = self._c()
        fav = list(c.get("favorites", []))
        if v in fav:
            fav.remove(v)
        else:
            fav.append(v)
        c["favorites"] = fav
        self._save(c)

    def move(self, v, delta):
        c = self._c()
        fav = list(c.get("favorites", []))
        if v in fav:
            i = fav.index(v)
            j = i + (1 if delta > 0 else -1)
            if 0 <= j < len(fav):
                fav[i], fav[j] = fav[j], fav[i]
        c["favorites"] = fav
        self._save(c)


def match(text, cfg):
    """Cari pasangan yang kata kuncinya terkandung di teks (huruf besar/kecil diabaikan).
    Return (jms, keyword, warning). Jika beberapa pilihan JMS berbeda cocok, pakai kata kunci terpanjang."""
    t = norm(text)
    hits = [p for p in cfg["pairs"] if p["keyword"] and p["keyword"] in t]
    if not hits:
        return None, None, ""
    hits.sort(key=lambda p: len(p["keyword"]), reverse=True)
    best = hits[0]
    others = sorted({h["jms"] for h in hits if h["jms"] != best["jms"]})
    warn = ""
    if others:
        warn = "Beberapa pasangan cocok (%s); dipakai '%s' (kata kunci terpanjang)" % (
            ", ".join(others + [best["jms"]]), best["keyword"])
    return best["jms"], best["keyword"], warn


def resolve(text, cfg):
    """Return dict: dropdown, remark, problem (None|'empty'|'unknown'|'empty_stop'|'unknown_stop'), warn."""
    t = (text or "").strip()
    if not t:
        m = cfg["empty_mode"]
        if m == "default" and cfg["empty_jms"]:
            return {"dropdown": cfg["empty_jms"], "remark": cfg["empty_jms"], "problem": None, "warn": ""}
        return {"dropdown": None, "remark": "", "problem": "empty" if m == "skip" else "empty_stop", "warn": ""}
    jms, _kw, warn = match(t, cfg)
    if jms:
        return {"dropdown": jms, "remark": t, "problem": None, "warn": warn}
    m = cfg["unknown_mode"]
    if m == "default" and cfg["unknown_jms"]:
        return {"dropdown": cfg["unknown_jms"], "remark": t, "problem": None, "warn": ""}
    return {"dropdown": None, "remark": t, "problem": "unknown" if m == "skip" else "unknown_stop", "warn": ""}


def export_json(cfg, path):
    save(cfg, path)


def import_json(path):
    cfg = load(path)  # memvalidasi dan melengkapi nilai yang hilang
    return cfg
