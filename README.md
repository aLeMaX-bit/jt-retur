# Dadju v0.20.0

Satu aplikasi Windows dengan 4 menu:
- Registrasi Retur (merah): otomatisasi JMS J&T (pilih Alasan Retur, unggah foto POD, Simpan dan Tambah Baru).
- Download POD (hijau): unduh foto POD dari grup WhatsApp Web, nama file `<RESI>.jpg`.
- Print Resi (oranye): cetak resi satu per satu di Management Retur (jeda ke resi berikutnya setelah gagal: 10 detik).
- POD → Retur (ungu): Daftar Resi (Excel atau input manual; tiga menu lama juga punya Input Resi Manual), Proses dari folder foto, Daftar Periksa, WhatsApp (baca grup menurut waktu + Mode Standby), dan Uji Akurasi (pembaca foto POD, mesin pv-1.3). Bagian WhatsApp punya dua mode: Semi Otomatis (Baca Grup → Masukkan ke Daftar Resi → Mulai Proses) dan Full Otomatis (tiap resi yang ditemukan langsung dicek di JMS, diunduh, dianalisis, dan didaftarkan; bisa lanjut Standby). Resi tanpa foto bisa dicek di JMS lalu fotonya diunduh dari WhatsApp langsung dari Mulai Proses.

Standar resi: JY/JX/JD/JO/JZ/JJ + 10 angka, atau 13 + 8 angka. Excel: hanya kolom A dibaca (Registrasi Retur: kolom A dan B); A1 berisi resi → mulai A1, A1 berisi judul → mulai A2.
Build otomatis lewat GitHub Actions saat ada perubahan di cabang `main` (versi diambil dari `VERSION` di app.py; rilis dan berkas .exe dibuat otomatis).
