"""Alamat web JMS untuk dua bot (Registrasi Retur dan Print Resi). Bisa diubah dari Pengaturan > Alamat Web JMS
bila J&T mengganti link; disimpan di jms_urls.json."""
import json
import os
from urllib.parse import urlparse

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "JTReturByAleMax")
PATH = os.path.join(DATA_DIR, "jms_urls.json")

DEFAULT_REG = "https://jms.jntexpress.id/app/operatingPlatformIndex/returnManageAdd"
DEFAULT_PRINT = "https://jms.jntexpress.id/app/operatingPlatformIndex/returnManage?title=Management%20Retur&moduleCode="
KNOWN_HOST = "jms.jntexpress.id"


def check(url):
    """(ok, pesan_kode, host_dikenal). ok bila diawali https:// dan punya nama situs.
    pesan_kode: '' / 'empty' / 'scheme' / 'host'."""
    u = (url or "").strip()
    if not u:
        return False, "empty", False
    if " " in u or not u.lower().startswith("https://"):
        return False, "scheme", False
    host = (urlparse(u).hostname or "").lower()
    if not host or "." not in host:
        return False, "host", False
    return True, "", host == KNOWN_HOST


def load(path=None):
    out = {"reg": DEFAULT_REG, "print": DEFAULT_PRINT}
    try:
        with open(path or PATH, encoding="utf-8") as f:
            d = json.load(f)
        for k in ("reg", "print"):
            v = str(d.get(k, "")).strip()
            if v and check(v)[0]:
                out[k] = v
    except Exception:
        pass
    return out


def save(d, path=None):
    p = path or PATH
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"reg": d.get("reg", DEFAULT_REG), "print": d.get("print", DEFAULT_PRINT)}, f, ensure_ascii=False, indent=2)


def reg_url():
    return load()["reg"]


def print_url():
    return load()["print"]


def is_print_page(url):
    """Apakah url adalah halaman Management Retur (alamat yang disimpan, atau aturan lama bila tidak cocok)."""
    u = url or ""
    try:
        want = urlparse(print_url()).path.rstrip("/").lower()
        got = urlparse(u).path.rstrip("/").lower()
        if want and got == want:
            return True
    except Exception:
        pass
    return "returnManage" in u and "returnManageAdd" not in u
