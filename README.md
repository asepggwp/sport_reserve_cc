# SportReserve

SportReserve adalah aplikasi web reservasi lapangan futsal, dikembangkan sebagai proyek mata kuliah **Komputasi Awan** (Program Studi Sistem Informasi, Universitas Widyatama).
|  |  |
| --- | --- |
| **URL aktif** | https://sportreserve-taupe.vercel.app |
| **Repositori** | https://github.com/zingha000/sport_reserve_cc (upstream); deploy Vercel bersumber dari fork `asepggwp/sport_reserve_cc` |
| **Status** | Purwarupa untuk demo, 21 Desember 2026 |

> Seluruh data pada aplikasi demo adalah data fiktif. Pembayaran memakai Midtrans **Sandbox** (bukan uang sungguhan). Aplikasi berjalan di paket gratis, sehingga respons pertama setelah idle bisa lebih lambat (lihat [Known Issues](#6-known-issues)).

---

## 1. Ringkasan Sistem

**Masalah.** Pemesanan lapangan futsal secara manual rawan bentrok jadwal, sulit dilacak, dan pencatatan keuangannya tidak rapi. SportReserve memindahkan alur itu ke web: pelanggan memesan sendiri, pembayaran tercatat, dan pengelola mendapat rekap.

**Pengguna (tiga peran).**

| Peran | Yang dilakukan |
| --- | --- |
| Pelanggan (`customer`) | Melihat lapangan dan jadwal, memesan, membayar, melihat atau membatalkan reservasi sendiri, menerima notifikasi. |
| Front Office (`front_office`) | Mengelola pekerjaan harian: daftar reservasi, verifikasi pembayaran manual, rekap per status. |
| Manager/Admin (`admin`) | Dashboard dan laporan keuangan (per lapangan, per metode, per status, daftar transaksi, unduh CSV), kelola lapangan, akun staf, dan log aktivitas. |

**Fitur inti (MVP).**

1. Daftar lapangan dan jadwal yang tersedia, dengan jam operasional per lapangan (zona waktu WIB).
2. Pemesanan dengan kode transaksi `RSV-YYYYMMDD-XXXXXX` dan **masa tahan jadwal 10 menit**.
3. Pembayaran: transfer manual (unggah bukti, diverifikasi Front Office) dan **Midtrans Sandbox** (QRIS atau BCA VA) yang terkonfirmasi otomatis.
4. Pembatalan reservasi yang masih ditahan atau menunggu verifikasi; jadwal langsung bisa dipesan lagi.
5. Notifikasi lonceng untuk pelanggan.
6. Rekap Front Office dan laporan keuangan Manager.
7. Seluruh data di PostgreSQL (Neon); bukti pembayaran dan foto di Neon Object Storage.

**Aturan integritas data.** Satu lapangan tidak boleh memiliki dua reservasi aktif yang jadwalnya tumpang tindih. Aturan ini dijaga **oleh database** (constraint `EXCLUDE USING gist`), bukan hanya oleh aplikasi, sehingga dua pengguna yang menekan tombol bersamaan tidak mungkin sama-sama berhasil. Konflik ditampilkan sebagai pesan ramah, misalnya "Jadwal sudah dipesan".

Batas pemesanan: maksimal 2 tahanan aktif per pengguna, jadwal yang sudah lewat (WIB) ditolak, dan pemesanan di luar jam operasional ditolak (409).

---

## 2. Teknologi

| Lapisan | Teknologi |
| --- | --- |
| Bahasa dan framework | Python, Flask |
| Antarmuka | HTML, CSS, JavaScript (template Jinja di `app/templates`) |
| Database | PostgreSQL di [Neon](https://neon.com), diakses lewat Psycopg |
| Penyimpanan file | Neon Object Storage (kompatibel S3) |
| Pembayaran | Transfer manual; Midtrans Snap mode Sandbox |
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
2. Flask memvalidasi input di server, lalu menjalankan query SQL berparameter ke Neon. Pemesanan berjalan dalam satu transaksi dan diperiksa ulang oleh constraint database.
3. Bukti pembayaran manual disimpan di Object Storage (tipe file dibatasi, maksimal 5 MB).
4. Untuk pembayaran Midtrans, status reservasi diperbarui lewat **webhook** (signature SHA-512 diverifikasi) atau lewat **Status API** yang ditanyakan server saat halaman detail memantau status. Keduanya memakai logika yang sama: nominal dicek dan kejadian yang sama tidak diproses dua kali. Sumber konfirmasi dicatat di `pembayaran_log` (`_sumber`: `webhook` atau `status_api`).
5. Saat lunas, tabel `pembayaran`, `reservasi`, dan `reservasi_log` berubah dalam satu transaksi, lalu langsung terbaca oleh panel Front Office dan Manager.

**Tempat kredensial.** Password database, kunci storage, dan kunci Midtrans **tidak** ada di repositori. Nilainya hanya ada di file `.env` lokal (tidak di-commit) dan di *environment variables* dashboard Vercel.

### Database

PostgreSQL di Neon memuat **15 tabel dan 16 relasi kunci asing**, dikelompokkan menjadi: pengguna (`users`), lapangan (beserta jam operasional, tarif, foto, fasilitas), pemesanan (`reservasi`, `detail_pertandingan`, `reservasi_log`), pembayaran (`pembayaran`, `pembayaran_log`, `pengaturan_pembayaran`), dan pendukung (`notifikasi`, `log_aktivitas`). ERD final dibuat otomatis dari skema aktual; penjelasannya di [`docs/erd/ERD_PENJELASAN.md`](docs/erd/ERD_PENJELASAN.md).

Aturan integritas yang dijaga database:

- Constraint `reservasi_no_schedule_overlap` melarang dua reservasi aktif (`ditahan`, `menunggu`, `dikonfirmasi`) tumpang tindih pada lapangan yang sama.
- Status dibatasi `CHECK`: reservasi (`ditahan`, `menunggu`, `dikonfirmasi`, `dibatalkan`, `kedaluwarsa`, `selesai`), pembayaran (`menunggu`, `berhasil`, `gagal`, `kedaluwarsa`), peran (`admin`, `front_office`, `customer`).
- Satu pembayaran aktif per reservasi (indeks unik parsial); `kode_transaksi` unik.
- `event_reference` unik pada `pembayaran_log`, sehingga kejadian Midtrans yang sama tidak diproses dua kali.
- `hold_expires_at` wajib terisi hanya saat status `ditahan`; jam mulai harus sebelum jam selesai; durasi dan total harga harus positif.
- Data keuangan dan riwayat tidak ikut terhapus otomatis; penghapusan induknya ditolak database.

### Struktur proyek

```
sport_reserve_cc/
├── app/
│   ├── models/          # akses data
│   ├── routes/          # endpoint dan halaman (auth, reservations, midtrans, admin, front_office, ...)
│   ├── templates/       # tampilan HTML
│   ├── static/          # CSS, JS, gambar
│   ├── config.py
│   ├── database.py
│   ├── security.py      # header keamanan, cek asal request
│   ├── errors.py        # handler 404/500
│   ├── rate_limit.py    # pembatas laju
│   ├── utils.py
│   └── __init__.py
├── database/
│   ├── schema.sql       # skema tabel
│   ├── seed_demo.sql    # data contoh untuk database latihan
│   ├── migration_notifikasi_midtrans.sql
│   ├── create_admin.py
│   ├── reset_admin_password.py
│   ├── test_connection.py
│   └── test_flask_db.py
├── docs/
│   ├── OPERASIONAL.md   # deploy, log, pemulihan, kebijakan env
│   ├── TEMUAN_BUG.md    # temuan audit T-01 s.d. T-15 dan pengecekan S-1 s.d. S-11
│   └── erd/             # ERD final dan penjelasannya
├── tests/               # tes otomatis (pytest)
├── check_storage.py     # pemeriksaan koneksi object storage
├── pytest.ini
├── requirements.txt
├── run.py               # titik masuk lokal
├── index.py             # titik masuk Vercel
├── vercel.json          # konfigurasi deploy
├── test_api.http        # contoh request manual
├── .env.example         # daftar variabel lingkungan (tanpa nilai rahasia)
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

# 5. Database baru: jalankan database/schema.sql di Neon (SQL Editor atau psql),
#    lalu migrasi di folder database/ dan, untuk data contoh, database/seed_demo.sql

# 6. Jalankan
python run.py
```

Aplikasi berjalan di <http://127.0.0.1:5000>. Gunakan database latihan (branch Neon terpisah), bukan database production.

### Variabel lingkungan

Hanya **nama dan fungsi** yang dicantumkan. Jangan pernah meng-commit `.env`.

| Variabel | Fungsi |
| --- | --- |
| `FLASK_APP` | Titik masuk Flask (`run.py`). |
| `FLASK_DEBUG` | `true` hanya untuk pengembangan lokal. Bawaan mati; selalu mati di Vercel. |
| `SECRET_KEY` | Kunci penandatangan session (wajib, tanpa nilai bawaan). |
| `DATABASE_URL` | Koneksi Neon untuk aplikasi (host *pooled*, berakhiran `-pooler`, `sslmode=require`). |
| `DATABASE_URL_DIRECT` | Koneksi langsung tanpa pooler, untuk migrasi dan skrip administratif. |
| `TEST_DATABASE_URL` | Koneksi database khusus pengujian (tes `concurrency` menolak berjalan bila sama dengan `DATABASE_URL`). |
| `DB_POOL_MAX` | Jumlah maksimum koneksi pada pool. |
| `DB_LOCK_TIMEOUT` | Batas waktu menunggu lock database. |
| `DB_STATEMENT_TIMEOUT` | Batas waktu eksekusi satu query. |
| `AWS_ENDPOINT_URL_S3` | Endpoint Neon Object Storage. |
| `AWS_REGION` | Region storage. |
| `AWS_ACCESS_KEY_ID` | Access key storage. |
| `AWS_SECRET_ACCESS_KEY` | Secret key storage. |
| `S3_BUCKET` | Nama bucket untuk bukti pembayaran dan foto. |
| `MAX_ACTIVE_HOLDS` | Batas jumlah tahanan (hold) aktif per pengguna. |
| `MIDTRANS_SERVER_KEY` | Kunci server Midtrans (Sandbox). |
| `MIDTRANS_CLIENT_KEY` | Kunci klien Midtrans (Sandbox). |
| `MIDTRANS_SIGNATURE_KEY` | Kunci verifikasi signature notifikasi Midtrans. |
| `MIDTRANS_IS_PRODUCTION` | Harus `false` selama memakai Sandbox. |

### Deploy ke Vercel

1. Proyek Vercel `sportreserve` terhubung ke fork `asepggwp/sport_reserve_cc`; push ke branch `main` fork memicu deploy otomatis (perubahan dari upstream di-merge lewat Pull Request).
2. Daftarkan semua variabel di atas pada *Project Settings → Environment Variables*. Setelah mengubahnya, lakukan Redeploy.
3. Database production (branch `production` di Neon) terpisah dari database pengembangan, sehingga migrasi SQL harus dijalankan di keduanya sebelum deploy.
4. Di dashboard Midtrans Sandbox, **Notification URL** diisi `https://sportreserve-taupe.vercel.app/midtrans/notification`.
5. Setelah deploy, pastikan `GET /health` mengembalikan `ok`, lalu coba satu alur reservasi.

**Log dan pemulihan.** Log aplikasi ada di *Runtime Logs* Vercel; riwayat aksi staf di tabel `log_aktivitas`, kejadian pembayaran di `pembayaran_log`, perubahan status reservasi di `reservasi_log`. Bila deploy terbaru bermasalah, gunakan *Instant Rollback* di Vercel (paket Hobby hanya ke deployment sebelumnya; sudah diuji dan terbukti berjalan) atau `git revert`. Commit `3855ab8` diberi tag `v1.0-stabil` sebagai titik kembali. Langkah lengkap ada di [`docs/OPERASIONAL.md`](docs/OPERASIONAL.md).

### Akun uji

Akun uji memakai data fiktif. Password tidak dituliskan di repositori; minta ke tim (Asep) atau buat akun admin dengan `database/create_admin.py`.

---

## 5. Cara Menguji

### Tes otomatis

```bash
# Tes harian (mengecualikan tes concurrency)
python -m pytest -q -m "not concurrency"

# Tes dua pengguna bersamaan; wajib memakai database uji terpisah (TEST_DATABASE_URL)
python -m pytest -q -m concurrency
```

**Hasil terakhir (20 Desember 2026):**

- Rangkaian utama: **209 test lulus** pada `main` (commit `dfc3959`). Di cabang audit keamanan Edo: 202 lulus sebelum PR berikutnya.
- Tes `concurrency`: **6 dari 6 lulus** pada cabang Neon terpisah `dev-edo-uji-konkurensi` (salinan database pengembangan; production tidak tersentuh). Cakupan: satu pemenang untuk slot yang sama, klik ganda idempoten, batas tahanan aktif, tahanan kedaluwarsa bisa diambil pengguna lain, unggah bukti ganda hanya menyisakan satu berkas, dan beban koneksi tinggi tanpa 500.

### Uji negatif di URL publik

Skrip uji negatif dijalankan ke URL publik setelah merge: **43 uji, 43 lulus, 0 temuan** (peran, kepemilikan data, asal request, validasi, dan form admin). Percobaan pertama sebelum deploy diperbarui menemukan 6 temuan lama, yang menunjukkan uji ini benar-benar mendeteksi kode lama.

### Matriks uji (20 Desember 2026)

| ID | Skenario | Hasil aktual | Status |
| --- | --- | --- | --- |
| T01 | Jadwal valid dan kosong | Reservasi dibuat, kode diterima, status `ditahan` | Lulus (lokal, database uji) |
| T02 | Jadwal bentrok | Satu berhasil, satu ditolak "Jadwal sudah dipesan"; tanpa data ganda | Lulus (lokal) |
| T03 | Data wajib kosong atau durasi tidak valid | HTTP 400 | Lulus (URL publik) |
| T04 | Pembatalan | Status `dibatalkan`; jadwal sama langsung bisa dipesan lagi (201) | Lulus (lokal, database uji) |
| T05 | Kode/ID reservasi salah | Reservasi tidak ada atau milik orang lain: 404. Fitur pencarian kode transaksi memang tidak ada | Lulus (setara) |
| T06 | Webhook signature palsu | HTTP 403 "Signature tidak valid"; data tidak berubah | Lulus (lokal dan URL publik) |
| T07 | Pembayaran Midtrans Sandbox berhasil | Reservasi #19 dibayar QRIS: token 21:08:45, settlement 21:09:16 (webhook, signature valid); status Dikonfirmasi, 31 detik dari token sampai lunas | Lulus untuk pembayaran dan konfirmasi; **notifikasi lonceng menunggu uji bayar ulang** |
| T08 | Webhook kejadian sama dua kali | Kiriman kedua dijawab 200 "Notifikasi sudah diproses"; log tetap 1 baris | Lulus (lokal) |
| T09 | Akses lintas peran | Pelanggan dan staf ditolak 403; pelanggan B tidak bisa melihat atau membatalkan reservasi A (404) | Lulus (URL publik) |
| T10 | Laporan keuangan cocok dengan database | Laporan menampilkan Rp400.000 dari 3 reservasi berhasil; `SELECT` di Neon production: 3 baris, total 400000.00 | Lulus |

Uji negatif tambahan: `Origin`/`Referer` asing ditolak 403; durasi `NaN`/`Infinity` atau id lapangan berupa teks ditolak 400; reservasi di luar jam operasional ditolak 409; akun staf dengan email tidak valid atau nama 150 huruf ditolak 400; Front Office mengunduh CSV laporan ditolak 403.

### Uji manual end-to-end

| No | Langkah | Hasil yang diharapkan |
| --- | --- | --- |
| 1 | Buka URL aktif | Aplikasi tampil. |
| 2 | Login sebagai pelanggan, pilih lapangan, tanggal, dan jam | Jadwal tersedia dapat dipilih; reservasi `ditahan` dengan hitung mundur 10 menit. |
| 3 | Coba pesan jadwal yang sama dari akun lain | Ditolak dengan pesan ramah. |
| 4 | Bayar QRIS Midtrans di simulator Sandbox | Status berubah sendiri menjadi Dikonfirmasi tanpa refresh; lonceng berbunyi. |
| 5 | Periksa di Neon: `SELECT` berdasarkan kode transaksi | Baris sama dengan yang tampil di aplikasi (kode, jadwal, status). |
| 6 | Login Front Office dan Manager | Transaksi muncul di rekap dan laporan dengan angka yang sama; transaksi Midtrans tidak masuk antrean verifikasi manual. |
| 7 | Batalkan reservasi lain | Status `dibatalkan`; jadwal bisa dipesan lagi. |

Status "lulus" hanya ditulis setelah tes benar-benar dijalankan. Matriks lengkap beserta bukti tangkapan layar ada di dokumen laporan (bab D9) dan di [`docs/TEMUAN_BUG.md`](docs/TEMUAN_BUG.md).

---

## 6. Known Issues

Berikut keterbatasan dan keputusan teknis, bukan bug aplikasi.

- **Paket gratis.** Vercel dan Neon memakai paket gratis. Respons pertama setelah idle (cold start atau komputasi Neon yang tidur) bisa lebih lambat; aplikasi dibuka beberapa menit sebelum demo. Instant Rollback Vercel Hobby hanya bisa kembali satu deployment; untuk versi lebih lama gunakan `git revert`.
- **Midtrans hanya Sandbox.** Tidak ada uang sungguhan yang bergerak. Nilai kunci Midtrans di Vercel bertanda *Sensitive* sehingga tidak bisa dibandingkan langsung; bila berbeda dengan pengaturan Sandbox, webhook asli ditolak (aman) dan konfirmasi hanya lewat Status API.
- **Notifikasi lonceng pembayaran Midtrans.** Notifikasi tidak terkirim pada uji bayar reservasi #19 (temuan T-15). Perbaikan sudah dipasang di production (`database/migration_notifikasi_midtrans.sql`), tetapi uji bayar ulangnya belum dilakukan.
- **Tidak ada pencarian kode transaksi.** Pelanggan melihat reservasinya dari daftar reservasi sendiri; belum ada kolom cek berdasarkan kode booking.
- **Refund otomatis tidak ada.** Pembayaran yang masuk setelah reservasi kedaluwarsa atau dibatalkan hanya dicatat dan diberitahukan ke admin untuk ditangani manual (T-09).
- **Hold dilepas saat ada permintaan**, bukan oleh job terjadwal. Status `kedaluwarsa` baru tampil setelah akses berikutnya. Saran: Vercel Cron.
- **Pembatas laju per instance.** Disimpan di memori, sehingga pada Vercel serverless batas bisa terlewati bila beban terbagi ke banyak instance. Saran: penyimpanan bersama (mis. Redis).
- **Jam tutup maksimal 23:59.** Jadwal tidak bisa melewati tengah malam; pecah menjadi dua jadwal.
- **Jalur unggah ke storage** tidak tercakup uji otomatis karena bucket dipakai bersama tim.
- **Gambar QRIS contoh.** Gambar QRIS pada pembayaran manual hanyalah contoh dan tidak dapat dipindai.
- **Fitur opsional belum ada:** notifikasi email, tiket PDF, dan dashboard statistik lanjutan. `<sesuaikan dengan keputusan tim setelah pembekuan fitur>`
- **Rollback database.** Mengembalikan kode ke versi stabil tidak otomatis mengembalikan perubahan skema database.

---

## Keamanan

Audit enam pemeriksaan keamanan minimum Materi 14 menghasilkan **15 temuan (T-01 sampai T-15)**, semuanya dicatat, diprioritaskan (P1/P2), diperbaiki, dan diuji ulang; rinciannya di [`docs/TEMUAN_BUG.md`](docs/TEMUAN_BUG.md).

- Tidak ada password, `DATABASE_URL`, atau kunci pembayaran di kode, riwayat commit (33 commit di semua branch diperiksa), atau tangkapan layar. `.env*` diabaikan git; hanya `.env.example` yang dilacak.
- Koneksi database memakai TLS (`sslmode=require`); server menolak koneksi tanpa TLS.
- Semua query SQL berparameter (134 pemanggilan `.execute(` ditinjau, termasuk uji injeksi langsung); input divalidasi ulang di server.
- Akses dibatasi per peran: 49 pasangan route diuji tanpa login (tidak ada halaman terlindung yang terbuka), 36 tes peran, dan sesi akun yang dinonaktifkan kini ditolak (T-01).
- Debug mati secara bawaan dan selalu mati di Vercel; cookie sesi `Secure; HttpOnly; SameSite=Lax`; header keamanan di setiap respons; request lintas situs ditolak 403.
- Webhook Midtrans ber-signature; nominal harus cocok; kejadian ganda diproses sekali; endpoint pembayaran dibatasi laju.
- Cek "jadwal sudah lewat" memakai zona waktu WIB, bukan jam server (T-07).
- Pesan error untuk pengguna bersifat umum; detail teknis hanya di log.
- Unggahan dibatasi tipe file dan ukurannya (maks. 5 MB); unduh CSV hanya untuk Manager, dengan perlindungan CSV injection.
- Jika kredensial terlanjur ter-commit: segera rotasi password atau kunci, lalu bersihkan riwayat repositori yang terdampak ([panduan GitHub](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)).

---

## Kontribusi

| Anggota | Peran | Kontribusi |
| --- | --- | --- |
| Acep Ega | Koordinator | Audit rancangan vs realisasi, prioritas P0/P1/P2, review dan merge ke `main`, dokumen laporan akhir. |
| Edo Rizki Firnando | Backend, SQL, keamanan | Audit keamanan (S-1 s.d. S-11) dan 15 temuan T-01 s.d. T-15; perbaikan sesi akun nonaktif, validasi input, zona waktu WIB, pembatas laju, pembayaran terlambat, dan notifikasi Midtrans; indeks `pembayaran_log` (91 ms menjadi 8 ms); uji negatif 43 skenario; tes konkurensi; ERD final dan bukti SQL. |
| Asep Ama Rosmana | DevOps dan fitur pencatatan | Deploy Vercel, variabel lingkungan, log dan uji rollback, perbaikan status pembayaran Midtrans (Status API, penanda sumber, webhook), pengaturan keamanan dan kerapian git, laporan per metode dan unduh CSV, kolom metode Front Office. |
| Jeni Alpinatori | Frontend dan UX | Responsif mobile, tahapan pemesanan, halaman error 500/404, aksesibilitas dasar. |
| Yosafat | Dokumentasi | README. |
| Faldy Heryanto | Wireframe | Wireframe dan perbandingannya dengan tampilan akhir. |


---

## Dokumentasi terkait

- [`docs/OPERASIONAL.md`](docs/OPERASIONAL.md): deploy, log, pemulihan, troubleshooting, kebijakan file env.
- [`docs/TEMUAN_BUG.md`](docs/TEMUAN_BUG.md): temuan audit dan pengecekan keamanan.
- [`docs/erd/ERD_PENJELASAN.md`](docs/erd/ERD_PENJELASAN.md): ERD final.
- `database/schema.sql`: skema database.
- `.env.example`: daftar variabel lingkungan.
