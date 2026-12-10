# Dadju v0.10.1

Satu aplikasi Windows dengan 3 tab:
- Registrasi Retur (merah): otomatisasi JMS J&T (pilih Alasan Retur, unggah foto POD, Simpan dan Tambah Baru).
- Download POD (hijau): unduh foto POD dari grup WhatsApp Web, nama file `<RESI>.jpg`.
- Print Resi (abu-abu): cetak resi satu per satu di Management Retur (ada mode Uji Coba).

Standar resi: JY/JX/JD/JO/JZ/JJ + 10 angka, atau 13 + 8 angka. Excel resi: kolom A mulai A2.
Build otomatis lewat GitHub Actions saat tag `v*` dibuat (.github/workflows/release.yml).
