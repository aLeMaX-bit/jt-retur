"""Konfigurasi registry yang ditanam saat build rilis (diisi dari GitHub Secrets oleh release.yml).
Di repo selalu KOSONG. Bila ketiganya terisi, komputer mendaftarkan dirinya sendiri saat aplikasi dibuka.
URL dan kunci anon/publishable memang boleh publik; yang menjaga adalah KODE bersama (bisa diganti/ditutup di server)."""
URL = ""
KEY = ""
CODE = ""
