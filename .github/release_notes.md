Perubahan v0.24.0 (rilis besar). Semua ini sudah lulus tes otomatis dengan data/halaman TIRUAN. BELUM terbukti di JMS, WhatsApp, atau Supabase asli: mohon dicoba bertahap di komputer kantor.

Tampilan:
- Menu WhatsApp: Full Otomatis jadi mode bawaan; "Mulai Standby" dan kotak "Lanjut Standby" hanya tampil di Full Otomatis.
- Tombol berwarna: Buka Website J&T merah, Buka Chrome WhatsApp hijau, Hentikan / Matikan Bot abu-abu.
- "Tahan di latar belakang" dan cek update otomatis selalu aktif; menu "Pengaturan Update" dihapus.

Baca grup WhatsApp:
- Menunggu WhatsApp memuat pesan lama hingga sekitar 5 menit; status tampil hidup tiap detik (tahap, sisa detik, pesan tertua).
- Menggulir dengan roda mouse + membawa tab WhatsApp ke depan saat macet (tidak mengklik/mengetik apa pun).
- Foto tanpa nomor resi di caption ditandai "Perlu pemeriksaan" (tidak ditebak). Jejak baca di wa_read_trace.txt (tanpa isi chat).
- Perbaikan: layar Full Otomatis kini benar-benar menerima hasil baca (sebelumnya penghubungnya terhapus saat mulai).

Registry bersama untuk SEMUA bot:
- Tab Excel dan Input Manual (mesin lama) kini juga bertanya ke server sebelum JMS (saat Validasi dan sebelum tiap resi). Sudah didaftarkan komputer lain: dilewati; sedang dikerjakan komputer lain: dilewati dan bisa dijalankan lagi. Server mati: tetap jalan seperti biasa.
- Sandi admin di server (skrip baru supabase/dadju_patch_sandi_admin.sql, Anda jalankan sendiri): melindungi ubah Hapus otomatis dan Hapus sekarang; salah sandi 5x = terkunci 10 menit. Sandi tidak disimpan di aplikasi. Sebelum skrip dijalankan, perilaku lama tetap.
- Pengaturan > Riwayat Login JMS: mencatat kapan halaman login muncul dan lama sesi, juga saat bot menganggur (login_log.txt).

Pusat Belajar POD (Pengaturan > Pusat Belajar POD):
- Menyimpan SALINAN foto + tebakan mesin + keputusan admin di komputer ini saja (tidak dikirim ke server). Foto asli tidak diubah. Bot tidak belajar sendiri.
- Daftar Periksa: pratinjau foto di dalam aplikasi, pintasan papan ketik (1, 2, Enter lalu otomatis ke baris berikutnya), kotak alasan admin (opsional, hanya bila beda dari tebakan mesin).
- Layar Peninjauan, foto kembar ditandai, cadangan harian (7) + mingguan (4), pulihkan, ekspor ZIP untuk Claude (peringatan privasi), impor data lama sebagai "Menunggu Periksa".
- Bila bagian ini rusak, registrasi retur tetap berjalan.

Segarkan JMS Berkala (Pengaturan > Segarkan JMS Berkala): OPSIONAL, bawaan MATI.
- Jam mulai, hari, interval (bawaan 30 menit); berlaku langsung. Penyegaran dilakukan di antara dua resi, bot lanjut sendiri. Sesi habis: bot dijeda sampai login manual. Popup tak dikenal: bot berhenti.
- Catatan jujur: menyegarkan halaman belum tentu memperpanjang sesi bila JMS memakai batas waktu mutlak; hasilnya tercatat di Riwayat Login JMS.

Tetap: puzzle geser JMS tidak diselesaikan bot; sandi JMS tidak dibaca/disimpan.
