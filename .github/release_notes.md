
Perubahan v0.22.0:
- Pembacaan grup WhatsApp kini memakai penanda yang terlihat di halaman: penanda tanggal ("Hari Ini", "Kemarin", nama hari, tanggal) dan jam di tiap pesan. Dipakai bila jam lengkap pesan tidak tersedia, dan hanya dipercaya selama cocok dengan jam lengkap pada pesan yang punya keduanya.
- "Selesai" hanya bila terbukti: pesan terlama yang terlihat sudah melewati awal rentang (atau semua pesan sudah termuat). Bila WhatsApp berhenti memuat, status menyebut berhenti di tanggal dan jam berapa dan bahwa rentang belum terbukti lengkap.
- Pemeriksaan celah: layar sesudah menggulir harus menyambung dengan layar sebelumnya; celah dicoba disambung lagi, dan bila gagal hasil tidak dinyatakan lengkap. Peringatan bila jam pesan tidak berurutan.
- Mode Semi Otomatis memakai aturan yang sama dengan Full Otomatis (pemulihan bertahap), dan hasilnya disimpan permanen di database: daftar resi tidak hilang saat aplikasi ditutup, dan titik bacaan terakhir (rentang, tertua/terbaru yang terbukti, lengkap atau tidak) tampil lagi saat menu dibuka. Isi chat, nomor HP dan nama tidak disimpan.
- Bot WhatsApp tetap hanya membaca (tidak mengklik, mengetik, atau menekan Enter).
