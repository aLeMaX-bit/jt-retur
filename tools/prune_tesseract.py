"""Alat build (bukan bagian aplikasi): salin tesseract.exe beserta hanya DLL yang benar-benar dibutuhkannya.

Tabel impor ditelusuri berantai (termasuk delay-load). DLL yang tidak ada di folder sumber dianggap DLL sistem Windows.
Pemakaian:  python tools/prune_tesseract.py "C:\\Program Files\\Tesseract-OCR" vendor\\tesseract
Keluar dengan kode 1 bila gagal; build lalu memakai semua DLL (lebih besar tetapi pasti lengkap).
"""
import os
import shutil
import sys

import pefile


def imports(path):
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                                           pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
    out = []
    for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
        for ent in getattr(pe, attr, None) or []:
            out.append(ent.dll.decode("ascii", "ignore"))
    pe.close()
    return out


def main(src, dst):
    here = {f.lower(): f for f in os.listdir(src) if f.lower().endswith(".dll")}
    need, todo = {}, ["tesseract.exe"]
    while todo:
        cur = todo.pop()
        for name in imports(os.path.join(src, cur)):
            low = name.lower()
            if low in here and low not in need:
                need[low] = here[low]
                todo.append(here[low])
    if not need:
        print("Tidak ada DLL yang ditemukan; penelusuran dianggap gagal")
        return 1
    os.makedirs(dst, exist_ok=True)
    shutil.copy2(os.path.join(src, "tesseract.exe"), dst)
    tot = os.path.getsize(os.path.join(src, "tesseract.exe"))
    for low in sorted(need, key=lambda k: -os.path.getsize(os.path.join(src, need[k]))):
        shutil.copy2(os.path.join(src, need[low]), dst)
        tot += os.path.getsize(os.path.join(src, need[low]))
        print("  %-34s %6.1f MB" % (need[low], os.path.getsize(os.path.join(src, need[low])) / 1048576))
    allsz = sum(os.path.getsize(os.path.join(src, f)) for f in here.values())
    print("DLL dipakai: %d dari %d; %.1f MB dari %.1f MB" % (len(need), len(here), tot / 1048576, allsz / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
