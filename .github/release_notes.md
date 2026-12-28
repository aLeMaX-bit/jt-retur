Perubahan v0.23.1 (Registry resi bersama: daftar otomatis):
- Komputer baru mendaftar sendiri ke server begitu aplikasi dibuka dan ada internet. Tidak perlu mengisi URL, kunci, atau kode. Nama komputer diambil dari nama komputer Windows.
- Memakai satu "kode bersama" tanpa batas waktu yang ditanam saat build (dari GitHub Secrets, tidak ada di kode repo). Kode bersama bisa ditutup atau diganti kapan saja di server; komputer yang sudah terdaftar tetap jalan.
- Bila belum ada internet, pendaftaran dicoba lagi otomatis (30 detik, 2 menit, lalu tiap 10 menit). Bila kode ditutup, aplikasi berhenti mencoba dan menampilkan galat di Status Sinkronisasi.
- Komputer yang sengaja dimatikan sinkronisasinya tidak dihidupkan lagi otomatis.
- Pendaftaran manual lewat Pengaturan > Status Sinkronisasi tetap tersedia.
- Skrip server baru: supabase/dadju_registry.sql (aman dijalankan ulang) menambah buat_kode_bersama() dan tutup_kode_bersama().
- Belum terbukti di Supabase asli dan di komputer kantor.
