"""Cek versi terbaru & update lewat GitHub Releases (tanpa pustaka tambahan)."""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

API_BASE = "https://api.github.com"
UA = "JT-Retur-by-aLeMax-updater"


def parse_version(s):
    nums = re.findall(r"\d+", str(s or ""))
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def valid_repo(repo):
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", (repo or "").strip()))


def _get(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def pick_asset(assets):
    """Pembaruan otomatis mengganti EXE yang sedang berjalan, jadi yang dipilih adalah EXE portabel
    (bukan pemasang 'Setup'). Rilis lama yang hanya punya satu EXE tetap dipakai."""
    for a in assets:
        if "portable" in str(a.get("name", "")).lower():
            return a
    for a in assets:
        n = str(a.get("name", "")).lower()
        if "setup" not in n and "install" not in n:
            return a
    return assets[0] if assets else None


def fetch_latest(repo, timeout=10, api_base=API_BASE):
    """Ambil rilis terbaru. Hasil: dict(tag, notes, page, asset_name, asset_url, size, sha256)."""
    if not valid_repo(repo):
        raise ValueError("Repo harus berbentuk pemilik/nama-repo")
    data = json.loads(_get("%s/repos/%s/releases/latest" % (api_base, repo.strip()), timeout).decode("utf-8"))
    assets = [a for a in data.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")]
    asset = pick_asset(assets)
    sha = ""
    if asset:
        dg = str(asset.get("digest") or "")
        if dg.lower().startswith("sha256:"):
            sha = dg.split(":", 1)[1].strip().lower()
    return {"tag": data.get("tag_name", ""), "notes": data.get("body") or "", "page": data.get("html_url", ""),
            "asset_name": asset.get("name") if asset else "", "asset_url": asset.get("browser_download_url") if asset else "",
            "size": int(asset.get("size") or 0) if asset else 0, "sha256": sha}


def download(url, dest, progress=None, sha256="", timeout=30, allow_http_local=False, require_sha256=False):
    """Unduh ke dest (lewat file .part). progress(bytes_done, total). Verifikasi SHA-256 bila ada;
    require_sha256=True: tolak bila sidik jari tidak tersedia (file tidak boleh dipasang tanpa verifikasi)."""
    if not (url.startswith("https://") or allow_http_local):
        raise ValueError("Alamat unduhan harus HTTPS")
    if require_sha256 and not sha256:
        raise ValueError("Sidik jari SHA-256 rilis tidak tersedia; pembaruan otomatis dibatalkan")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if total and done != total:
        os.remove(part)
        raise IOError("Unduhan tidak lengkap")
    if sha256 and h.hexdigest().lower() != sha256.lower():
        os.remove(part)
        raise IOError("Pemeriksaan keamanan (SHA-256) gagal; file tidak dipasang")
    os.replace(part, dest)
    return dest


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def bat_text(target, new_file, log_file=""):
    """Skrip pengganti EXE: menunggu aplikasi tertutup, menyalin cadangan, mengganti, lalu membuka lagi."""
    lg = log_file or "%TEMP%\\dadju_update.log"
    return (
        "@echo off\r\n"
        "set \"TARGET=%s\"\r\n"
        "set \"NEW=%s\"\r\n"
        "set \"LOG=%s\"\r\n"
        "for %%%%F in (\"%%TARGET%%\") do set \"IMG=%%%%~nxF\"\r\n"
        "echo %%date%% %%time%% mulai >> \"%%LOG%%\"\r\n"
        "copy /y \"%%TARGET%%\" \"%%TARGET%%.bak\" >nul 2>&1\r\n"
        "for /l %%%%i in (1,1,60) do (\r\n"
        "  move /y \"%%NEW%%\" \"%%TARGET%%\" >nul 2>&1 && goto done\r\n"
        "  timeout /t 1 /nobreak >nul\r\n"
        ")\r\n"
        "echo %%date%% %%time%% GAGAL mengganti file (aplikasi lama masih terbuka?) >> \"%%LOG%%\"\r\n"
        ":done\r\n"
        "timeout /t 2 /nobreak >nul\r\n"
        "set \"_MEIPASS2=\"\r\n"
        "set \"PYINSTALLER_RESET_ENVIRONMENT=1\"\r\n"
        "echo %%date%% %%time%% selesai, membuka aplikasi >> \"%%LOG%%\"\r\n"
        "start \"\" \"%%TARGET%%\"\r\n"
        "timeout /t 15 /nobreak >nul\r\n"
        "tasklist /fi \"imagename eq %%IMG%%\" 2>nul | find /i \"%%IMG%%\" >nul\r\n"
        "if errorlevel 1 (\r\n"
        "  echo %%date%% %%time%% aplikasi baru tidak berjalan, memulihkan versi lama >> \"%%LOG%%\"\r\n"
        "  copy /y \"%%TARGET%%.bak\" \"%%TARGET%%\" >nul 2>&1\r\n"
        "  start \"\" \"%%TARGET%%\"\r\n"
        ")\r\n"
        "del \"%%~f0\"\r\n"
    ) % (target, new_file, lg)


def install_and_restart(new_file, data_dir):
    """Hanya untuk EXE hasil PyInstaller. Menulis skrip pengganti lalu menjalankannya terpisah.
    Perintah dibungkus cmd /d /s /c "..." agar folder pengguna ber-spasi atau memuat '&' (mis. 'KANTOR J&T')
    tidak memecah perintah."""
    target = sys.executable
    bat = os.path.join(data_dir, "pasang_update.bat")
    log = os.path.join(data_dir, "pasang_update.log")
    with open(bat, "w", encoding="utf-8", newline="") as f:
        f.write(bat_text(target, new_file, log))
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    env = {k: v for k, v in os.environ.items() if k != "_MEIPASS2" and not k.startswith("_PYI")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # EXE baru harus mengekstrak sendiri, bukan memakai folder Temp EXE lama
    subprocess.Popen('cmd.exe /d /s /c ""%s""' % bat, creationflags=flags, close_fds=True, env=env)
