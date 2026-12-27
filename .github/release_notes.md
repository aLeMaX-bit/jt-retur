Perubahan v0.21.0:
- Toast JMS saat Cari dikenali: "sudah terdaftar" menjadi status SUDAH TERDAFTAR DI JMS (dilewati); "belum ada scan paket bermasalah" menjadi MENUNGGU SCAN BERMASALAH (dicek ulang tiap 15 menit, maksimal 12 jam, lalu PERLU DIPERIKSA MANUAL); "sudah konfirmasi" dan "sudah TTD" menjadi TIDAK DAPAT REGISTRASI RETUR dengan keterangan jelas.
- Print Resi tidak lagi diblokir saat Full Otomatis menyala: Full Otomatis mengalah saat menganggur. Registrasi Retur lama dan Print memberi pesan jelas bila jalur JMS dipakai bot lain.
- Lebih cepat: Standby tiap 5 detik, unduh foto mulai setelah 2 resi atau 20 detik, pemeriksaan halaman JMS dipakai ulang.
- Rentang WhatsApp: kalender dan pemilih jam, tombol Hari Ini / Kemarin / 7 Hari Terakhir (isian ketik tetap bisa).
- Print Resi: pilihan Urutan Asli / Balik Urutan.
- Pembacaan WhatsApp tidak berhenti diam-diam di tengah: ada pemulihan bertahap (sekitar 3 menit) dan pesan jelas bila WhatsApp tidak memuat pesan lama.
- Logo sidebar di tengah, roda mouse di Tentang Pengembang, dan dropdown tertutup sendiri saat klik di luar atau pindah menu.
