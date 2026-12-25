"""Halaman Tutorial: cara memakai ketiga bot, tampil di kolom kanan, warna header mengikuti bot."""
import tkinter as tk

import i18n
import tutorial_text
import uitools
import widgets_b
from anim import AnimButton
from ui_b import RoundBox

ORDER = ("retur", "pod", "print")
NAMES = {"retur": "Registrasi Retur", "pod": "Download POD", "print": "Print Resi"}
ICONS = {"retur": "📝", "pod": "💬", "print": "🖨"}

TABLE_TIPS = ("Tips tabel", [
    ("Salin sel", "Klik satu sel, atau tarik mouse untuk memblok beberapa sel, lalu tekan Ctrl+C. Hanya sel yang dipilih yang tersalin dan bisa langsung ditempel ke Excel. Klik judul kolom untuk memilih satu kolom penuh, Ctrl+A untuk memilih semua."),
    ("Atur lebar kolom", "Arahkan mouse ke garis pembatas di judul kolom sampai kursor berubah, lalu tarik ke kiri atau ke kanan seperti di Excel."),
    ("Perluas tabel", "Tombol ☰ di sebelah judul halaman menyembunyikan menu kiri. Tombol 'Sembunyikan kartu' dan 'Sembunyikan tombol' di sebelah kanan judul menggeser tabel ke atas supaya lebih luas."),
])

DATA = {
    "retur": {
        "intro": "Bot membaca daftar AWB dari Excel, mencarinya di JMS J&T, memilih alasan retur, mengunggah foto POD, lalu menekan 'Simpan dan Tambah Baru' satu per satu.",
        "groups": [
            ("Persiapan", [
                ("Siapkan file Excel", "Kolom A berisi nomor AWB (No. Waybill) dan kolom B berisi alasan retur. Bila sel A1 berisi judul, data dibaca mulai baris 2; bila A1 sudah berisi nomor resi, data dibaca mulai baris 1. Baris kosong diabaikan dan file Excel asli tidak pernah diubah. Alasan yang dikenali: 'Telepon tidak diangkat atau non-aktif' dan 'Menolak pembayaran DFOD / COD'. Pasangan alasan bisa diatur di menu Pengaturan > Alasan Retur."),
                ("Siapkan foto POD", "Kumpulkan foto dalam satu folder. Nama file harus sama persis dengan AWB, contoh JY2281623672.jpg atau JY2281623672.jpeg. Bila ada keduanya, .jpg yang dipakai. Foto tidak diubah sama sekali."),
                ("Pilih Excel dan Pilih Folder", "Klik 'Pilih Excel' lalu 'Pilih Folder' dan tunjuk lokasinya. Lokasi terakhir diingat untuk pemakaian berikutnya."),
                ("Klik Validasi", "Aplikasi memeriksa Excel dan mencocokkan foto. Hasilnya tampil di tabel: BELUM DIPROSES (siap), FOTO TIDAK DITEMUKAN, ALASAN KOSONG, ALASAN TIDAK DIKENALI, atau DUPLIKAT. AWB yang bermasalah dilewati saat proses."),
            ]),
            ("Menjalankan bot", [
                ("Buka Website J&T", "Klik 'Buka Website J&T'. Chrome khusus aplikasi terbuka. Login ke akun J&T sendiri secara manual (aplikasi tidak pernah menyimpan username, password, atau OTP), lalu buka halaman Registrasi Retur dan biarkan terbuka."),
                ("Pilih Kecepatan", "Pilih Kecepatan di kanan atas daftar. Otomatis menyesuaikan dengan respons website; Cepat, Sedang, dan Lambat bisa dipilih bila koneksi sering tersendat."),
                ("Klik Mulai Proses", "Aplikasi menawarkan uji coba 5 AWB lebih dulu. Disarankan untuk pemakaian pertama. Lalu konfirmasi untuk mulai."),
                ("Bot bekerja", "Untuk setiap AWB bot mengisi No. Waybill, menekan Cari, memeriksa informasi paket, memilih alasan retur, mengunggah foto lewat Kelola Lampiran, lalu menekan 'Simpan dan Tambah Baru'. Status BERHASIL hanya diberikan bila notifikasi berhasil muncul dan formulir kembali kosong."),
                ("Jeda, Lanjutkan, Berhenti", "Jeda menahan proses, Lanjutkan meneruskan. Berhenti menunggu AWB yang sedang dikerjakan selesai. Matikan Bot menghentikan semua bot (Registrasi, Download POD, Print Resi)."),
            ]),
            ("Setelah selesai", [
                ("Ulangi yang Gagal", "Klik tombol ini, centang jenis kegagalan yang ingin diulang, lalu klik Ulangi. AWB yang sudah BERHASIL tidak disentuh sehingga tidak ada registrasi ganda. AWB berstatus PERLU PEMERIKSAAN mungkin sudah tersimpan di JMS: periksa dulu di JMS sebelum mengulang."),
                ("Buat Laporan", "Klik 'Buat Laporan...' (atau menu Laporan di kiri), pilih tanggal, lalu simpan. Hasilnya file Excel dengan sheet Ringkasan dan Detail AWB."),
            ]),
        ],
        "notes": ("Penting", [
            "Jangan klik atau mengetik di Chrome saat bot bekerja.",
            "Popup JMS dikenali dari tampilannya, apa pun bahasanya: popup di tengah ditutup dengan tombol merah di pojok kanan bawahnya, notifikasi di kanan atas dengan tombol Mengerti (bukan Detail), dan popup penilaian hanya dengan X. Bila popup tidak bisa ditutup, bot berhenti dengan pesan jelas dan tidak mengisi apa pun di belakangnya.",
            "Status TIDAK DAPAT REGISTRASI RETUR berarti informasi paket tidak muncul. Formulir dikosongkan dan AWB tidak disimpan. Periksa manual di menu JMS lain; bila sudah bisa, tambahkan lagi ke Excel.",
            "Bila internet putus, bot menunggu sampai 5 menit, tidak mengirim ulang AWB yang sedang diproses, dan meminta Anda memeriksanya di JMS dulu. Bot tidak menekan Simpan berulang kali bila hasil belum jelas.",
        ]),
    },
    "pod": {
        "intro": "Bot membuka grup WhatsApp POD, mencari nomor resi satu per satu di 'Cari Pesan', lalu mengunduh fotonya dan menyimpannya dengan nama <RESI>.jpg.",
        "groups": [
            ("Persiapan", [
                ("Siapkan Excel resi", "Excel khusus berisi nomor resi saja di kolom A (hanya kolom A yang dibaca). Bila A1 berisi judul, dibaca mulai A2; bila A1 berisi nomor resi, dibaca mulai A1. Nomor resi yang valid: awalan JY, JX, JD, JO, JZ, atau JJ diikuti 10 angka, atau 10 angka yang diawali 13. Selain itu ditolak sebagai RESI TIDAK VALID."),
                ("Pilih Excel Resi dan Folder Simpan", "Klik 'Pilih Excel Resi' dan 'Pilih Folder Simpan'. Folder bisa berbeda setiap kali dan lokasi terakhir diingat."),
                ("Klik Cek Excel", "Aplikasi membaca daftar resi, menandai DUPLIKAT dan resi tidak valid, serta menandai SUDAH ADA bila fotonya sudah ada di folder (tidak diunduh ulang)."),
            ]),
            ("Menjalankan bot", [
                ("Buka Chrome WhatsApp", "Klik 'Buka Chrome WhatsApp'. Login dengan scan QR, lalu buka grup POD yang dituju dan biarkan terbuka."),
                ("Periksa WhatsApp", "Klik 'Periksa WhatsApp' untuk memastikan Chrome dan grup siap. Grup dikunci otomatis saat unduhan pertama supaya tidak salah grup. Pakai 'Reset Grup' bila ingin berpindah grup."),
                ("Klik Mulai Unduh", "Pilih 'Jeda antar resi' (Cepat / Normal / Lambat), lalu klik 'Mulai Unduh'. Bot membuka panel Cari Pesan, menempel resi, membuka hasilnya, dan mengunduh foto."),
                ("Berhenti dan Matikan Bot", "Berhenti menghentikan setelah resi yang sedang dikerjakan selesai. Matikan Bot menghentikan semua bot."),
            ]),
            ("Hasil dan perbaikan", [
                ("Arti status", "DIUNDUH: foto tersimpan. SUDAH ADA: file sudah ada. PESAN TIDAK DITEMUKAN: resi tidak ada di grup atau fotonya belum diunggah. GAGAL UNDUH: unduhan gagal. RESI TIDAK VALID: format salah. DUPLIKAT: resi dobel di Excel."),
                ("Ulangi yang Gagal", "Centang jenis kegagalan yang ingin diulang. Resi berstatus DIUNDUH atau SUDAH ADA tidak diproses lagi."),
                ("Ekspor Laporan, Simpan Diagnosa", "'Ekspor Laporan' membuat file Excel hasil proses. 'Simpan Diagnosa' dan 'Simpan Diagnosa Foto' menyimpan berkas pemeriksaan bila ada masalah dan ingin dikirim ke pengembang."),
            ]),
        ],
        "notes": ("Penting", [
            "Bot tidak pernah mengklik, mengetik, atau menekan Enter di kolom pesan WhatsApp. Bot hanya mengetik di kolom pencarian.",
            "Isi chat orang lain tidak disimpan di log atau diagnosa.",
            "Jangan memakai WhatsApp Web di Chrome tersebut saat bot bekerja.",
            "Satu foto yang captionnya memuat beberapa resi akan disalin menjadi satu file per resi.",
        ]),
    },
    "print": {
        "intro": "Bot membuka halaman Management Retur di JMS, mencari resi, mencentang barisnya, lalu mencetak resinya satu per satu sesuai urutan Excel.",
        "groups": [
            ("Persiapan", [
                ("Siapkan Excel resi", "Nomor resi di kolom A (hanya kolom A yang dibaca). A1 judul: mulai A2; A1 resi: mulai A1. Resi dicetak sesuai urutan di Excel."),
                ("Siapkan printer", "Pastikan printer yang dipakai sudah terpasang dan terpilih di Windows, dan plug-in cetak CLodop di JMS sudah terpasang."),
                ("Pilih Excel Resi lalu Cek Excel", "Klik 'Pilih Excel Resi' lalu 'Cek Excel' untuk membaca daftar resi ke tabel."),
            ]),
            ("Menjalankan bot", [
                ("Buka Website J&T", "Klik 'Buka Website J&T', login manual, lalu klik 'Buka Halaman Management Retur'."),
                ("Uji Coba dulu", "Klik 'Uji Coba (tanpa cetak)'. Bot menjalankan semua langkah dan berhenti di pratinjau tanpa mencetak, sehingga aman untuk memeriksa."),
                ("Kalibrasi Tombol Print", "Bila tombol Print AWB tidak ditemukan otomatis, klik 'Kalibrasi Tombol Print' lalu ikuti petunjuknya sekali saja."),
                ("Klik Mulai Cetak", "Pilih 'Jeda antar resi', lalu klik 'Mulai Cetak'. Untuk tiap resi bot menekan Print AWB, memilih Print di jendela Windows, lalu menunggu notifikasi 'Berhasil Cetak'."),
                ("Berhenti dan Matikan Bot", "Berhenti menghentikan setelah resi yang sedang dikerjakan selesai. Matikan Bot menghentikan semua bot."),
            ]),
            ("Hasil dan perbaikan", [
                ("Arti status", "TERCETAK: berhasil. UJI COBA OK: uji coba berhasil tanpa mencetak. PERLU PEMERIKSAAN: hasil belum pasti, cek printer sebelum mengulang agar tidak tercetak dua kali. AWB TIDAK DITEMUKAN: resi tidak muncul di halaman."),
                ("Ulangi yang Gagal", "Centang jenis kegagalan yang ingin diulang. Resi TERCETAK tidak diproses lagi."),
                ("Ekspor Laporan", "Membuat file Excel hasil pencetakan."),
            ]),
        ],
        "notes": ("Penting", [
            "Jangan mengklik atau menekan tombol keyboard di JMS maupun jendela cetak saat bot bekerja.",
            "Bila status PERLU PEMERIKSAAN berbunyi 'kemungkinan sudah tercetak', periksa kertas di printer dulu.",
            "JMS mengacak urutan baris saat banyak resi dicari sekaligus, karena itu bot mencetak satu per satu.",
        ]),
    },
}


def content():
    """(nama bot, kata 'Tutorial', tips tabel, data) sesuai bahasa yang dipilih."""
    lang = getattr(i18n, "LANG", "id")
    if lang in tutorial_text.DATA:
        return (tutorial_text.NAMES[lang], tutorial_text.HEAD[lang], tutorial_text.TIPS[lang],
                tutorial_text.DATA[lang])
    return NAMES, "Tutorial", TABLE_TIPS, DATA


class TutorialPage:
    def __init__(self, app, page):
        self.app, self.page = app, page
        self.cur = "retur"
        self._wraps = []
        app.tutorial_page = self
        self.build()

    def build(self):
        app = self.app
        self.tabs = tk.Frame(self.page, bg=app.pal("tutorial")["bg"])
        self.tabs.pack(fill="x", padx=14, pady=(8, 4))
        self.body = tk.Frame(self.page, bg=app.pal("tutorial")["bg"])
        self.body.pack(fill="both", expand=True, padx=14, pady=(4, 10))
        self.render()

    def switch(self, key):
        self.cur = key
        self.render()

    def render(self):
        app, key = self.app, self.cur
        names, head_word, tips, all_data = content()
        sec = app.pal(key)           # warna bot: dipakai untuk aksen
        pal = dict(app.pal("tutorial"))   # warna dasar halaman
        pal["accent"], pal["accent_hi"] = sec["accent"], sec["accent_hi"]
        if widgets_b.is_light(pal["bg"]):
            pal["field"] = "#f1f5fb"
        pal["body"] = uitools.lerp_hex(pal["fg"], pal["field"], 0.28)
        fam = app.font_family
        for w in self.tabs.winfo_children():
            w.destroy()
        self.tabs.configure(bg=pal["bg"])
        for k in ORDER:
            b = AnimButton(self.tabs, "%s  %s" % (ICONS[k], names[k]), lambda k=k: self.switch(k), app.pal(k),
                           "accent" if k == key else "normal", font=(fam, 11, "bold"), bg=pal["bg"])
            b.pack(side="left", padx=(0, 8))
        for w in self.body.winfo_children():
            w.destroy()
        self.body.configure(bg=pal["bg"])
        self._wraps = []
        sb = widgets_b.ScrollB(self.body, None, pal["bg"], width=14)
        self.canvas = tk.Canvas(self.body, bg=pal["bg"], highlightthickness=0, bd=0, yscrollcommand=sb.set,
                                yscrollincrement=24)
        sb.command = self.canvas.yview
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=pal["bg"])
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize)
        data = all_data[key]

        def label(parent, text, bg, fg, size=10, bold=False, off=0):
            lb = tk.Label(parent, text=text, bg=bg, fg=fg, justify="left", anchor="w",
                          font=(fam, size, "bold" if bold else "normal"), wraplength=600)
            self._wraps.append((lb, off))
            return lb

        # kepala berwarna sesuai bot
        head = RoundBox(self.inner, pal["accent"], pal["bg"], radius=18, pad=18, fit=True)
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head.inner, text="%s  %s %s" % (ICONS[key], head_word, names[key]), bg=pal["accent"], fg="#ffffff",
                 anchor="w", font=(fam, 18, "bold")).pack(fill="x")
        label(head.inner, data["intro"], pal["accent"], "#ffffff", 11, False, 40).pack(fill="x", pady=(6, 0))

        n = 0
        for gtitle, steps in data["groups"]:
            card = RoundBox(self.inner, pal["field"], pal["bg"], radius=18, pad=16, fit=True)
            card.pack(fill="x", pady=(0, 10))
            tk.Label(card.inner, text=gtitle.upper(), bg=pal["field"], fg=pal["accent"], anchor="w",
                     font=(fam, 10, "bold")).pack(fill="x", pady=(0, 6))
            for title, text in steps:
                n += 1
                row = tk.Frame(card.inner, bg=pal["field"])
                row.pack(fill="x", pady=6)
                c = tk.Canvas(row, width=34, height=34, bg=pal["field"], highlightthickness=0, bd=0)
                c.create_oval(1, 1, 33, 33, fill=pal["accent"], outline=pal["accent"])
                c.create_text(17, 17, text=str(n), fill="#ffffff", font=(fam, 11, "bold"))
                c.pack(side="left", anchor="n")
                col = tk.Frame(row, bg=pal["field"])
                col.pack(side="left", fill="x", expand=True, padx=(12, 0))
                label(col, title, pal["field"], pal["fg"], 11, True, 100).pack(fill="x")
                label(col, text, pal["field"], pal["body"], 10, False, 100).pack(fill="x", pady=(2, 0))
        for title_, items in (tips, data["notes"]):
            card = RoundBox(self.inner, uitools.lerp_hex(pal["field"], pal["accent"], 0.12), pal["bg"], radius=18,
                            pad=16, fit=True)
            card.pack(fill="x", pady=(0, 10))
            bgc = uitools.lerp_hex(pal["field"], pal["accent"], 0.12)
            tk.Label(card.inner, text=title_.upper(), bg=bgc, fg=pal["accent"], anchor="w",
                     font=(fam, 10, "bold")).pack(fill="x", pady=(0, 6))
            for it in items:
                if isinstance(it, tuple):
                    label(card.inner, it[0], bgc, pal["fg"], 10, True, 60).pack(fill="x", pady=(4, 0))
                    label(card.inner, it[1], bgc, pal["body"], 10, False, 60).pack(fill="x")
                else:
                    label(card.inner, "•  " + it, bgc, pal["fg"], 10, False, 60).pack(fill="x", pady=2)
        self.canvas.yview_moveto(0)
        self.canvas.after(50, lambda: self._resize(None))
        if not getattr(app, "_tut_wheel", False):
            app._tut_wheel = True
            app.bind_all("<MouseWheel>", lambda e: app.tutorial_page.wheel(e), add="+")

    def _resize(self, e):
        try:
            w = self.canvas.winfo_width()
            self.canvas.itemconfigure(self._win, width=max(w, 200))
            for lb, off in self._wraps:
                lb.configure(wraplength=max(w - off - 40, 200))
        except Exception:
            pass

    def wheel(self, e):
        try:
            if not self.canvas.winfo_ismapped():
                return
            w = self.canvas.winfo_containing(e.x_root, e.y_root)
            if w is not None and str(w).startswith(str(self.body)):
                self.canvas.yview_scroll(-3 if e.delta > 0 else 3, "units")
        except Exception:
            pass
