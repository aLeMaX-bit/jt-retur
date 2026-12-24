# Dadju v0.19.0

Satu aplikasi Windows dengan 4 menu:
- Registrasi Retur (merah): otomatisasi JMS J&T (pilih Alasan Retur, unggah foto POD, Simpan dan Tambah Baru).
- Download POD (hijau): unduh foto POD dari grup WhatsApp Web, nama file `<RESI>.jpg`.
- Print Resi (oranye): cetak resi satu per satu di Management Retur (ada mode Uji Coba).
- POD → Retur (ungu): Daftar Resi (Excel atau input manual), Proses dari folder foto, Daftar Periksa, WhatsApp (baca grup menurut waktu + Mode Standby), dan Uji Akurasi (pembaca foto POD, mesin pv-1.3). Resi tanpa foto bisa dicek di JMS lalu fotonya diunduh dari WhatsApp langsung dari Mulai Proses.

Standar resi: JY/JX/JD/JO/JZ/JJ + 10 angka, atau 13 + 8 angka. Excel resi: kolom A mulai A2.
Build otomatis lewat GitHub Actions saat ada perubahan di cabang `main` (versi diambil dari `VERSION` di app.py; rilis dan berkas .exe dibuat otomatis).
