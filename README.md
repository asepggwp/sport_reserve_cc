# SportReserve

SportReserve adalah aplikasi web reservasi lapangan futsal, dikembangkan sebagai proyek mata kuliah **Komputasi Awan** (Program Studi Sistem Informasi, Universitas Widyatama), Praktik-8: Penyempurnaan Purwarupa Solusi Berbasis Cloud.

|  |  |
| --- | --- |
| **URL aktif** | https://sportreserve-taupe.vercel.app |
| **Repositori** | https://github.com/zingha000/sport_reserve_cc |
| **Status** | Purwarupa untuk demo, 21 Desember 2026 |

> Seluruh data pada aplikasi demo adalah data fiktif. Aplikasi berjalan di paket gratis, sehingga respons pertama setelah idle bisa lebih lambat (lihat [Known Issues](#6-known-issues)).

---

## 1. Ringkasan Sistem

**Masalah.** Pemesanan lapangan futsal secara manual rawan bentrok jadwal, sulit dilacak, dan pencatatan keuangannya tidak rapi. SportReserve memindahkan alur itu ke web: pelanggan memesan sendiri, pembayaran tercatat, dan pengelola mendapat rekap.

**Pengguna (tiga peran).**

| Peran | Yang dilakukan |
| --- | --- |
| Pelanggan | Melihat lapangan dan jadwal, memesan lewat wizard empat langkah, membayar, melihat atau membatalkan reservasi sendiri. |
| Front Office | Mengelola pekerjaan harian kasir: reservasi hari ini, pembayaran menunggu, rekap transaksi harian. |
| Manager | Melihat laporan keuangan (total pembayaran berhasil per hari, lapangan, metode, dan status). |

**Fitur inti (MVP).**

1. Daftar lapangan dan jadwal yang tersedia.
2. Reservasi lewat wizard empat langkah: jadwal, data, konfirmasi, pembayaran.
3. Kode transaksi dan masa tahan pembayaran 10 menit.
4. Pembayaran: transfer manual (unggah bukti, diverifikasi Front Office) dan pembayaran otomatis Midtrans Sandbox (QRIS atau BCA VA) yang langsung terkonfirmasi.
5. Cek dan pembatalan reservasi; jadwal yang dibatalkan dapat dipesan kembali.
6. Rekap Front Office dan laporan keuangan Manager.
7. Seluruh data tersimpan di PostgreSQL (Neon); bukti pembayaran di Neon Object Storage.

**Aturan integritas data.** Satu jadwal lapangan hanya boleh memiliki satu reservasi aktif. Penolakan konflik ditampilkan sebagai pesan ramah, misalnya "Jadwal sudah dipesan", bukan pesan error teknis.

---

## 2. Teknologi

| Lapisan | Teknologi |
| --- | --- |
| Bahasa dan framework | Python, Flask |
| Antarmuka | HTML, CSS, JavaScript (template Jinja di `app/templates`) |
| Database | PostgreSQL di [Neon](https://neon.com), diakses lewat Psycopg |
| Penyimpanan file | Neon Object Storage (kompatibel S3) |
| Pembayaran | QRIS manual; Midtrans Snap mode Sandbox |
| Hosting | Vercel (serverless) |
| Kontrol versi | GitHub |
| Pengujian | pytest |

---

## 3. Arsitektur

```mermaid
flowchart LR
    U["Pengguna<br/>Browser / ponsel"] -- HTTPS --> V["Vercel<br/>Flask app"]
    V -- "SQL via TLS" --> N[("Neon<br/>PostgreSQL")]
    V -- "S3 API" --> S[("Neon<br/>Object Storage")]
    V <-- "Snap token, Status API, webhook" --> M["Midtrans<br/>Sandbox"]
    G["GitHub<br/>kode & riwayat versi"] -- deploy dari main --> V
    E["Environment variables<br/>di dashboard Vercel"] -.-> V
```

**Aliran data singkat.**

1. Pengguna mengakses aplikasi lewat HTTPS ke Vercel.
2. Flask memvalidasi input di server, lalu menjalankan query SQL berparameter ke Neon. Pembuatan reservasi berjalan dalam satu transaksi.
3. Bukti pembayaran QRIS manual disimpan di Object Storage (tipe file dibatasi, maksimal 5 MB).
4. Untuk pembayaran otomatis, status reservasi diperbarui lewat webhook Midtrans (signature diverifikasi) **atau** lewat Midtrans Status API yang ditanyakan server saat halaman detail memantau status. Keduanya memakai logika yang sama: nominal dicek dan kejadian yang sama tidak diproses dua kali.
5. Saat pembayaran lunas, tabel `pembayaran`, `reservasi`, dan `reservasi_log` berubah dalam satu transaksi, lalu langsung terbaca oleh panel Front Office dan Manager.

**Tempat kredensial.** Password database, kunci storage, dan kunci Midtrans **tidak** ada di repositori. Nilainya hanya ada di file `.env` lokal (tidak di-commit) dan di *environment variables* dashboard Vercel.

### Struktur proyek

```
sport_reserve_cc/
├── app/
│   ├── models/          # akses data
│   ├── routes/          # endpoint dan halaman (termasuk midtrans.py)
│   ├── templates/       # tampilan HTML
│   ├── static/          # CSS, JS, gambar
│   ├── config.py
│   ├── database.py
│   ├── security.py      # header keamanan, cek asal request
│   ├── errors.py        # handler 404/500
│   ├── rate_limit.py
│   ├── utils.py
│   └── __init__.py
├── database/
│   ├── schema.sql       # skema tabel
│   ├── seed_demo.sql    # data contoh untuk database latihan
│   ├── create_admin.py
│   ├── reset_admin_password.py
│   ├── test_connection.py
│   └── test_flask_db.py
├── docs/                # dokumentasi pendukung (OPERASIONAL.md)
├── tests/               # tes otomatis (pytest)
├── check_storage.py     # pemeriksaan koneksi object storage
├── pytest.ini
├── requirements.txt
├── run.py               # titik masuk lokal
├── index.py             # titik masuk Vercel
├── vercel.json          # konfigurasi deploy
├── test_api.http        # contoh request manual
├── .env.example         # daftar variabel lingkungan (tanpa nilai rahasia)
├── CHANGELOG.md
└── README.md
```

---

## 4. Cara Menjalankan

### Prasyarat

- Python 3.x dan `pip`
- Akun Neon (database PostgreSQL dan Object Storage)
- Nilai variabel lingkungan dari tim (jangan minta atau kirim lewat chat umum)

### Langkah

```bash
# 1. Clone
git clone https://github.com/zingha000/sport_reserve_cc.git
cd sport_reserve_cc

# 2. Virtual environment
python3 -m venv venv
source venv/bin/activate          # Windows PowerShell: .\venv\Scripts\Activate.ps1

# 3. Dependensi
pip install -r requirements.txt

# 4. Konfigurasi
cp .env.example .env              # Windows PowerShell: Copy-Item .env.example .env
# lalu isi nilainya di .env (lihat tabel di bawah)

# 5. Database baru: jalankan isi database/schema.sql di Neon (SQL Editor atau psql)

# 6. Jalankan
python run.py
```

Aplikasi berjalan di <http://127.0.0.1:5000>.

### Variabel lingkungan

Hanya **nama dan fungsi** yang dicantumkan. Jangan pernah meng-commit `.env`.

| Variabel | Fungsi |
| --- | --- |
| `FLASK_APP` | Titik masuk Flask (`run.py`). |
| `FLASK_DEBUG` | `True` hanya untuk pengembangan lokal; matikan di produksi. |
| `SECRET_KEY` | Kunci penandatangan session. |
| `DATABASE_URL` | Koneksi Neon untuk aplikasi (host *pooled*, berakhiran `-pooler`). |
| `DATABASE_URL_DIRECT` | Koneksi langsung tanpa pooler, untuk migrasi dan skrip administratif. |
| `DB_POOL_MAX` | Jumlah maksimum koneksi pada pool. |
| `DB_LOCK_TIMEOUT` | Batas waktu menunggu lock database. |
| `DB_STATEMENT_TIMEOUT` | Batas waktu eksekusi satu query. |
| `AWS_ENDPOINT_URL_S3` | Endpoint Neon Object Storage. |
| `AWS_REGION` | Region storage. |
| `AWS_ACCESS_KEY_ID` | Access key storage. |
| `AWS_SECRET_ACCESS_KEY` | Secret key storage. |
| `S3_BUCKET` | Nama bucket untuk bukti pembayaran. |
| `MAX_ACTIVE_HOLDS` | Batas jumlah penahanan (hold) reservasi aktif per pengguna. |
| `MIDTRANS_SERVER_KEY` | Kunci server Midtrans (Sandbox). |
| `MIDTRANS_CLIENT_KEY` | Kunci klien Midtrans (Sandbox). |
| `MIDTRANS_SIGNATURE_KEY` | Kunci verifikasi signature notifikasi Midtrans. |
| `TEST_DATABASE_URL` | Koneksi database khusus pengujian (dipakai `test_concurrency`). |
| `MIDTRANS_IS_PRODUCTION` | `False` selama memakai Sandbox. |

### Deploy ke Vercel

1. Proyek Vercel `sportreserve` terhubung ke fork `asepggwp/sport_reserve_cc`; push ke branch `main` fork memicu deploy otomatis (perubahan dari upstream di-merge lewat Pull Request).
2. Daftarkan semua variabel di atas pada *Project Settings → Environment Variables*. Setelah mengubahnya, lakukan Redeploy.
3. Database produksi (branch `production` di Neon) terpisah dari database pengembangan, sehingga migrasi SQL harus dijalankan di keduanya sebelum deploy.
4. Setelah deploy, pastikan `GET /health` mengembalikan `ok`, lalu coba satu alur reservasi.

**Log dan pemulihan.** Log aplikasi ada di *Runtime Logs* Vercel; riwayat aksi staf di tabel `log_aktivitas`, notifikasi pembayaran di `pembayaran_log`. Bila deploy terbaru bermasalah, gunakan *Instant Rollback* di Vercel (paket Hobby hanya ke deployment sebelumnya) atau `git revert`. Commit `3855ab8` diberi tag `v1.0-stabil` sebagai titik kembali. Langkah lengkap ada di `docs/OPERASIONAL.md`.

### Akun uji

Akun uji memakai data fiktif. Password tidak dituliskan di repositori; minta ke tim (Asep) atau buat akun admin dengan `database/create_admin.py`.

---

## 5. Cara Menguji

### Tes otomatis

```bash
# Tes harian (mengecualikan tes concurrency)
python -m pytest -q -m "not concurrency"

# Tes bentrok dua pengguna bersamaan (dijalankan terpisah, butuh database)
python -m pytest -q -m concurrency
```

**Hasil terakhir:** 165 test lulus pada rangkaian tanpa `concurrency` (setelah PR #9, 20 Desember 2026). `test_concurrency` belum dijalankan karena butuh `TEST_DATABASE_URL` yang valid; jalankan dan catat hasilnya sebelum demo.

### Uji manual end-to-end

| No | Langkah | Hasil yang diharapkan |
| --- | --- | --- |
| 1 | Buka URL aktif | Aplikasi tampil. |
| 2 | Login sebagai pelanggan, pilih lapangan, tanggal, dan jam | Jadwal tersedia dapat dipilih. |
| 3 | Lanjutkan sampai pembayaran | Kode transaksi dan hitung mundur 10 menit tampil. |
| 4 | Bayar (QRIS Midtrans di simulator Sandbox, atau unggah bukti transfer manual) | Midtrans: status berubah sendiri menjadi Dikonfirmasi tanpa refresh. Manual: menunggu verifikasi Front Office. |
| 5 | Periksa di Neon: `SELECT` berdasarkan kode transaksi | Baris sama dengan yang tampil di aplikasi (lapangan, tanggal, jam, status). |
| 6 | Login Front Office dan Manager | Transaksi muncul di rekap harian dan laporan keuangan dengan angka yang sama. |
| 7 | Batalkan reservasi | Status berubah menjadi batal; jadwal bisa dipesan lagi. |

### Uji negatif

| Skenario | Harapan |
| --- | --- |
| Dua pengguna memesan jadwal yang sama | Satu berhasil, satu ditolak dengan pesan ramah; tanpa data ganda. |
| Data wajib kosong (tanggal atau jam) | Validasi tampil. |
| Cek kode transaksi yang tidak ada | Pesan tidak ditemukan. |
| Webhook tanpa signature atau signature salah | Ditolak, data tidak berubah. |
| POST dari situs lain (`Origin` berbeda) | Ditolak 403. |
| Registrasi dengan email tidak valid atau nilai bukan teks | Ditolak 400, bukan error 500. |
| Membuka halaman yang tidak ada | Halaman 404 umum tanpa informasi internal. |
| Pengguna Front Office mengunduh CSV laporan | Ditolak 403 (hanya Manager). |
| Webhook yang sama dikirim dua kali | Diproses sekali saja. |
| Pelanggan membuka halaman admin atau reservasi orang lain | Ditolak. |

Matriks uji lengkap beserta hasil aktual ada di dokumen laporan (bab D9). Status "lulus" hanya ditulis setelah tes benar-benar dijalankan.

---

## 6. Known Issues

Berikut keterbatasan dan keputusan teknis, bukan bug aplikasi.

- **Paket gratis.** Vercel dan Neon memakai paket gratis. Respons pertama setelah idle (cold start atau komputasi Neon yang tidur) bisa lebih lambat; aplikasi dibuka beberapa menit sebelum demo. Ada batas penggunaan yang tidak dijamin untuk produksi.
- **Midtrans hanya Sandbox.** Pembayaran otomatis memakai mode Sandbox dan simulator pembayaran, bukan uang sungguhan. Notification URL di dashboard Midtrans belum diisi, sehingga konfirmasi di produksi kemungkinan besar lewat Status API, bukan webhook.
- **Gambar QRIS contoh.** Gambar QRIS di halaman pembayaran hanyalah contoh dan tidak dapat dipindai.
- **Bukan realtime penuh.** Vercel menjalankan aplikasi sebagai serverless function. Sinkronisasi antar peran terjadi lewat satu database dan tampilan yang menyegarkan diri berkala, bukan koneksi dorong terus-menerus.
- **Fitur yang tidak terealisasi.** Fitur opsional yang tidak lulus uji sebelum pembekuan fitur dicatat di laporan (bab D12), misalnya notifikasi email, tiket PDF, dan dashboard statistik lanjutan.
- **Rollback paket Hobby.** Instant Rollback Vercel hanya bisa kembali satu deployment ke belakang; untuk versi lebih lama gunakan `git revert`.
- **Tipe file `.webp`.** Vercel mengirim `.webp` sebagai `application/octet-stream`. Browser tetap menampilkannya.
- **Tes concurrency.** `tests/test_concurrency.py` belum dijalankan pada rangkaian tes terakhir (butuh `TEST_DATABASE_URL` valid).
- **Rollback database.** Mengembalikan kode ke versi stabil tidak otomatis mengembalikan perubahan skema database. Perubahan skema diuji dahulu di branch Neon.

---

## Keamanan

- Tidak ada password, `DATABASE_URL`, atau kunci pembayaran di kode, riwayat commit, atau tangkapan layar.
- Query SQL berparameter; input divalidasi ulang di server.
- Akses dibatasi per peran; pelanggan hanya melihat reservasi miliknya.
- Unggahan dibatasi tipe file dan ukurannya (maks. 5 MB).
- Pesan error untuk pengguna bersifat umum; detail teknis hanya di log. Debug mati di produksi.
- Cookie sesi `Secure; HttpOnly; SameSite=Lax`, header keamanan di setiap respons, dan request lintas situs ditolak 403.
- Unduh CSV laporan hanya untuk Manager, dengan perlindungan CSV injection.
- Jika kredensial terlanjur ter-commit: segera rotasi password atau kunci, lalu bersihkan riwayat repositori yang terdampak ([panduan GitHub](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)).

---

## Kontribusi

| Anggota | Peran | Kontribusi |
| --- | --- | --- |
| Acep Ega | Koordinator | Audit rancangan vs realisasi, prioritas P0/P1/P2, review dan merge ke `main`, dokumen laporan akhir. |
| Edo Rizki Firnando | Backend, SQL, keamanan | Integritas data dan anti-bentrok, bukti SQL, audit keamanan server, aturan waktu operasional, ERD final. |
| Asep Ama Rosmana | DevOps dan fitur pencatatan | Deploy Vercel, variabel lingkungan, log dan uji rollback, perbaikan status pembayaran Midtrans, audit keamanan dan kerapian git, laporan per metode dan unduh CSV, kolom metode Front Office. |
| Jeni Alpinatori | Frontend dan UX | Responsif mobile, tahapan wizard, halaman error 500/404, aksesibilitas dasar. |
| Yosafat | Dokumentasi | README dan changelog. |
| Faldy Heryanto | Wireframe | Wireframe dan perbandingannya dengan tampilan akhir. |


---

## Dokumentasi terkait

- `docs/OPERASIONAL.md`: deploy, log, pemulihan, troubleshooting, kebijakan file env.
- `database/schema.sql`: skema database.
- `.env.example`: daftar variabel lingkungan.
