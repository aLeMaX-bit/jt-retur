Perubahan v0.23.0 (Tahap 2A: Registry resi bersama):
- Baru: Pengaturan > Status Sinkronisasi. Beberapa komputer berbagi daftar resi yang sudah diregistrasi lewat server Supabase milik Anda, sehingga resi yang sudah didaftarkan komputer lain tidak didaftarkan dua kali.
- Yang dikirim ke server hanya: nomor resi, status (BERHASIL / SUDAH TERDAFTAR DI JMS), waktu server dan ID komputer. Tidak ada foto, nama atau nomor HP.
- Sebelum mendaftar, bot menanyakan ke server: resi sudah terdaftar di komputer lain -> ditandai SUDAH TERDAFTAR DI JMS (keterangan "Sudah didaftarkan di komputer lain"); sedang dikerjakan komputer lain -> menunggu sebentar lalu dicek lagi.
- Bila internet atau server bermasalah, bot tetap jalan seperti biasa. Hasil disimpan dulu di antrean lokal dan dikirim otomatis saat server pulih. JMS tidak pernah menunggu server lebih dari 3 detik.
- Hapus otomatis resi lama di server (bawaan 30 hari, pilihan 3 sampai 365 hari), hapus manual dengan jumlah ditampilkan dulu, dan penunjuk penyimpanan server.
- Komputer didaftarkan dengan kode sekali pakai. Aplikasi tidak menyimpan kunci rahasia; token komputer disimpan terlindungi di Windows.
- Bila belum diatur atau dimatikan: tidak ada perubahan perilaku sama sekali.
- Belum terbukti di Supabase asli dan di komputer kantor; lihat panduan pemasangan di proyek.
