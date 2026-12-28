
Perubahan v0.21.1:
- Jendela "Open" (Explorer) asli yang nyasar di Chrome JMS (karena jaringan lambat) sekarang ditutup otomatis oleh bot, lalu pekerjaan dilanjutkan sendiri tanpa perintah tambahan.
- Waktu tunggu pemilih file saat unggah foto diperpanjang (15 dan 8 detik) agar tidak kalah oleh jaringan lambat.
- Bila unggah foto tetap gagal (sebelum Simpan), formulir dikosongkan dan resi dicoba ulang otomatis setelah 2 menit (maksimal 3 kali). Setelah itu PERLU DIPERIKSA MANUAL, tanpa menghentikan seluruh Full Otomatis.
- Sesi JMS habis: bot mendeteksi halaman login, menjeda dengan aman, mengisi akun tersimpan Chrome dan menekan Login, lalu membunyikan peringatan + kedip taskbar agar Anda menggeser puzzle. Setelah masuk, bot membuka Registrasi Retur lagi dan lanjut sendiri. Bot TIDAK menyelesaikan puzzle dan TIDAK membaca atau menyimpan sandi.
- Waktu halaman login muncul dicatat di login_log.txt (Folder Data) untuk mengetahui lama sesi JMS.
