# J&T Retur by aLeMax

Aplikasi desktop Windows untuk otomatisasi Registrasi Retur di JMS J&T Express.
Login ke JMS tetap manual; data disimpan lokal.

## Memakai aplikasi
Unduh `JT Retur by aLeMax.exe` dari halaman **Releases** di repo ini, lalu jalankan.
Aplikasi mengecek versi baru otomatis (Pengaturan > Pengaturan Update, isi `pemilik/nama-repo`).

## Menerbitkan versi baru (tanpa build.bat)
1. Naikkan `VERSION` di `app.py` (mis. `v0.8.3`), commit dan push.
2. Buat tag dan push: `git tag v0.8.3` lalu `git push origin v0.8.3`
   (atau di GitHub: Releases > Draft a new release > buat tag baru).
3. GitHub Actions membangun EXE di Windows dan otomatis membuat Release berisi EXE.
4. Aplikasi pengguna menampilkan "Versi baru tersedia" dan memasangnya sendiri.

Tag harus sama dengan `VERSION` di `app.py` dan lebih besar dari versi sebelumnya.
