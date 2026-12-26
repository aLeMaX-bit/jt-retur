Perubahan v0.20.2:
- Kunci grup WhatsApp dihapus. Bot membaca grup yang sedang terbuka, jadi error "Grup yang terbuka ('2') berbeda dari grup sebelumnya ('3')" tidak muncul lagi. Tombol Reset Grup dan tulisan "Grup terkunci" ikut dihapus.
- Dropdown di seluruh aplikasi menampilkan paling banyak 7 baris dan bisa digulir (roda mouse atau scrollbar). Dropdown tidak lagi keluar layar: bila ruang di bawah kurang, daftar membuka ke atas.
- Dropdown alasan retur punya bintang favorit di kanan tiap baris. Alasan berbintang naik ke paling atas sesuai urutan klik, bisa dipindah atas/bawah dengan panah, dan tersimpan permanen. Tabel di Pengaturan > Alasan Retur menampilkan 7 baris.
- Kotak pesan panjang dan Tentang Pengembang menyesuaikan tinggi layar dan bisa digulir.
- Tombol Full Otomatis tidak terpotong lagi (lebar mengikuti teks). Teks status di bawah tabel dibungkus ke baris berikutnya. Isi sel tabel yang terpotong tampil penuh saat mouse diarahkan ke sel.
- Menu baru Pengaturan > Alamat Web JMS: alamat Registrasi Retur dan Print Resi bisa diubah sendiri bila J&T mengganti link (harus diawali https://, ada tombol Kembalikan ke Bawaan).
- Petunjuk dan tutorial: sebutan "Uji Coba" yang sudah dihapus dibersihkan.

Catatan jujur: semua perubahan lolos uji otomatis (Windows CI) tetapi belum dicoba di komputer kantor Anda. Full Otomatis belum pernah dicoba di WhatsApp Web dan JMS asli.
