# Dadju

Aplikasi desktop Windows (satu .exe) dengan tiga tab:
- **Registrasi Retur** (merah): otomatisasi Registrasi Retur di JMS J&T Express.
- **Download POD** (hijau): sedang disiapkan.
- **Print Resi** (abu-abu): sedang disiapkan.

Unduh `Dadju.exe` dari halaman **Releases**. Aplikasi mengecek versi baru otomatis.

## Menerbitkan versi baru
1. Naikkan `VERSION` di `app.py`, commit.
2. Buat Release baru dengan tag yang sama (mis. `v0.9.0`). GitHub Actions membangun EXE dan menempelkannya di Release.
