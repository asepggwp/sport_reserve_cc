# Temuan dan Perbaikan (Praktik-8)

Pemilik: Edo. Area: Backend dan SQL, Keamanan, Bug, Waktu operasional.
Semua pengecekan dijalankan di branch Neon `dev-edo` (identik dengan production
per 20 Desember 2026), bukan di production.

## Aturan kerja

1. **Temukan**: jalankan pengecekan, jangan ubah kode atau data.
2. **Catat**: satu baris di tabel temuan, lengkap dengan cara mengulang.
3. **Nilai prioritas**: tentukan P0, P1, atau P2 sebelum memperbaiki.
4. **Perbaiki**: P0 dulu, lalu P1. P2 hanya kalau waktu tersisa.
5. **Dokumentasikan**: isi kolom commit dan bukti sesudah, lalu catat di
   `CATATAN_PENGERJAAN.md`.

Setiap langkah punya screenshot. Perbaikan tanpa pengujian ulang tidak dianggap
selesai.

## Prioritas

| Kode | Arti | Contoh | Tindakan |
|---|---|---|---|
| P0 | Kritis | Pesanan ganda, data tertimpa atau bocor, kredensial terbuka | Hentikan fitur baru, perbaiki segera |
| P1 | Penting | Pembatalan gagal, validasi lemah, fitur inti tidak jalan | Selesaikan sebelum demo |
| P2 | Penyempurna | Teks kurang rapi, tampilan tidak seragam | Jika waktu tersisa |

## Status

`Baru` → `Dinilai` → `Diperbaiki` → `Terbukti` (sudah diuji ulang) atau
`Ditunda` (disengaja tidak diperbaiki, tulis alasannya).

## Tabel temuan

Area: `SQL` Backend dan SQL, `SEC` Keamanan, `BUG` Bug fungsi, `JAM` Waktu operasional.

| ID | Area | Temuan | Lokasi | Cara mengulang | Prioritas | Status | Commit | Bukti sebelum | Bukti sesudah |
|---|---|---|---|---|---|---|---|---|---|
| T-01 | BUG | Akun yang dinonaktifkan masih bisa dipakai jika sudah login (status akun hanya dicek saat login) | `app/routes/auth.py` | Login, nonaktifkan akun dari menu Akun Staf, lanjutkan memakai sesi lama | **P1** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `0f733f1` | T-01-1-akun-dinonaktifkan-di-database.png, T-01-2-halaman-reservasi-masih-terbuka.png, T-01-3-api-notifikasi-masih-menjawab.png | T-01-4-sesudah-akun-nonaktif-ditolak.png |

| T-02 | SEC | Mode debug menyala secara bawaan: `FLASK_DEBUG` yang tidak diisi dianggap `True`. Contoh `.env.example` juga berisi `FLASK_DEBUG=True` | `app/config.py:13`, `.env.example` | Jalankan aplikasi tanpa variabel `FLASK_DEBUG` lalu cek `app.config["DEBUG"]` | **P1** | Terbukti (diperbaiki Asep, diuji ulang) | 343aa6c | T-02-sebelum-debug-bawaan-true.png | T-02-sesudah-debug-aman.png |
| T-03 | SEC | Berkas deploy (`vercel.json`, `index.py`) tidak ada di repo mana pun, jadi cara aplikasi dijalankan di server tidak bisa diperiksa dari kode | Seluruh repo (semua branch) | `git ls-tree` di semua branch mencari `vercel.json` dan `index.py` | **P2** (disetujui Edo) | Terbukti (berkas ada di `origin/main`) | e937516 | | `git ls-tree origin/main` memuat `vercel.json` dan `index.py` |
| T-04 | SEC | Pendaftaran menerima email yang bukan format email (akun dengan email `uji-bukan-email` berhasil dibuat) | `app/routes/auth.py:47-90` | `POST /auth/register` dengan email tanpa `@` dan password 8 karakter | **P1** (disetujui Edo) | Terbukti (diperbaiki Asep, diuji ulang) | 343aa6c | S-4-uji-validasi-daftar.png | S-8-uji-validasi-sesudah.png |
| T-05 | BUG | Isian bertipe salah atau isi JSON bukan objek menghasilkan 500 dengan halaman error mentah, bukan 400 | `auth.py:53,118`, `admin.py:411`, `admin_staff.py:42,85` (terbukti kasus S4 pada S-11), `reservations.py:306`, `midtrans.py:298` (webhook publik, terbukti di S-9), `rate_limit.py:75` | `POST /auth/register` dengan `nama: 123`; `POST /auth/login` dengan `email: 123` atau isi `[1,2]` | **P1** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `e1bbf4c` | S-4-uji-validasi-daftar.png | S-11-sesudah-matriks-uji-negatif-1.png, S-11-sesudah-matriks-uji-negatif-2.png |
| T-06 | BUG | Nama lebih dari 100 karakter (batas kolom) menghasilkan 500 "Terjadi kesalahan pada server", seharusnya 400 dengan alasan | `app/routes/auth.py` (pendaftaran) | `POST /auth/register` dengan nama 150 huruf | **P2** (disetujui Edo) | Terbukti (diperbaiki Asep, diuji ulang) | 343aa6c | S-4-uji-validasi-daftar.png | S-8-uji-validasi-sesudah.png |
| T-07 | BUG | Cek "jadwal sudah lewat" memakai jam server, bukan jam WIB. Jika server berzona UTC (umumnya Vercel), slot yang sudah lewat sampai 7 jam masih bisa dipesan | `app/routes/reservations.py:146` (`date.today()`) dan `:353` (`datetime.now()`) | Simulasi `TZ=UTC0 python uji_zona_waktu.py`: slot 1 jam lalu (WIB) tidak ditolak | **P1** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `6bd4065` | S-5-uji-zona-waktu.png, T-07-vercel-env-tidak-ada-TZ.png | T-07-sesudah-jadwal-lewat-ditolak-WIB.png |
| T-08 | SEC | Endpoint pembayaran Midtrans tanpa pembatas laju: `POST /midtrans/token/<id>` memanggil API Midtrans dan menulis satu baris log tiap panggilan; `GET /midtrans/status/<id>` memanggil API Midtrans hingga 3 kali per pengecekan (timeout 10 detik) | `app/routes/midtrans.py:93`, `:210` | Dibaca dari kode: tidak ada `@rate_limit`, berbeda dengan `/auth/login` dan `/reservations/confirm` | **P2** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `724b942` | | T-08-T-09-sesudah-batas-laju-dan-pembayaran-terlambat.png |
| T-09 | BUG | Pembayaran Midtrans yang masuk setelah reservasi kedaluwarsa/dibatalkan hanya dicatat ke log server dan `pembayaran_log`, tanpa pemberitahuan ke admin. Pelanggan sudah bayar tetapi tidak punya reservasi | `app/routes/midtrans.py:376-382` | Dibaca dari kode (cabang `is_paid and not can_confirm`); dimitigasi oleh masa berlaku Snap yang disamakan dengan sisa waktu tahan, jadi hanya terjadi di batas waktu | **P2** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `a82c304` | | T-08-T-09-sesudah-batas-laju-dan-pembayaran-terlambat.png |
| T-10 | SQL | Tabel `pembayaran_log` tidak punya indeks pada `id_pembayaran` (kunci asing). Query sinkron Midtrans (dipanggil tiap polling status, tiap 4 detik per pelanggan yang menunggu) memindai seluruh tabel; tabel ini bertambah tiap token dan webhook. Kunci asing lain tanpa indeks: `reservasi_log.id_reservasi` (belum diukur) | `database/schema.sql` (`pembayaran_log`), `app/routes/midtrans.py:240` | `uji_query_skala.py`: dengan 394 ribu baris log, query G = 82 ms (91 ms pada pengulangan), `Seq Scan on pembayaran_log` | **P2** (disetujui Edo) | Diperbaiki di kode, menunggu izin Acep untuk diterapkan di production | `8ef27e6` | S-10-uji-query-skala.png | T-10-sesudah-indeks-query-lebih-cepat.png |
| T-11 | BUG | Pemesanan (`POST /reservations/confirm`) menghasilkan 500 untuk durasi `"NaN"` atau `"Infinity"` dan untuk `field_id` berupa teks (`"abc"`). Seharusnya 400 | `app/routes/reservations.py:313-345` (`Decimal(str(duration))` lalu `duration <= 0`; `field_id` langsung ke query) | `uji_negatif.py` kasus V8, V9, V11 (pelanggan login) | **P2** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `e1bbf4c` | S-11-matriks-uji-negatif-1.png, S-11-matriks-uji-negatif-2.png | S-11-sesudah-matriks-uji-negatif-1.png, S-11-sesudah-matriks-uji-negatif-2.png |
| T-12 | SEC | Pembuatan akun staf oleh admin (`POST /admin/staff/`) hanya memeriksa `"@" in email`: email `uji-neg-s1@` diterima (201). Nama lebih dari 100 karakter menghasilkan 500. Tidak ada pemeriksaan panjang dan format seperti pada pendaftaran | `app/routes/admin_staff.py:50-70` | `uji_negatif.py` kasus S1, S2 (admin login) | **P2** (disetujui Edo) | Terbukti (diperbaiki, diuji ulang) | `e1bbf4c` | S-11-matriks-uji-negatif-1.png, S-11-matriks-uji-negatif-2.png | S-11-sesudah-matriks-uji-negatif-1.png, S-11-sesudah-matriks-uji-negatif-2.png |
| T-13 | BUG | Pop-up notifikasi pelanggan (contoh "Waktu pembayaran habis ... jadwalnya dilepas") muncul lagi di setiap halaman yang dibuka dan tidak bisa ditutup, selama lonceng belum dibuka | `app/static/js/notifications.js` (`toastedId` mulai 0 di tiap halaman) | Punya notifikasi belum dibaca, pindah-pindah halaman | **P2** (UX, dilaporkan Edo, langsung diperbaiki atas permintaan Edo) | Diperbaiki, diuji di browser | `b3ddc9b` | Screenshot Edo (pop-up) | T-14-sesudah-label-dibatalkan.png |
| T-14 | BUG | Reservasi yang dibatalkan pelanggan menampilkan status pembayaran "Ditolak" padahal nilai di database `gagal`; menyesatkan karena bukan ditolak admin | `app/routes/reservations.py` `STATUS_PEMBAYARAN_LABEL` (`gagal` -> "Ditolak") | Pesan reservasi, batalkan lewat Detail, lihat Status Pembayaran | **P2** (disetujui Edo) | Diperbaiki | `687076d` | `E2-3-setelah-batal-aplikasi.png` | T-14-sesudah-label-dibatalkan.png |
| T-15 | BUG | Pelanggan yang membayar lewat Midtrans tidak mendapat notifikasi "Pembayaran terverifikasi" di lonceng. Trigger di database hanya membuat notifikasi sukses untuk perubahan `menunggu` ke `dikonfirmasi` (verifikasi manual), sedangkan Midtrans mengubah `ditahan` langsung ke `dikonfirmasi`. Di production, reservasi #13 dan #19 (dibayar Midtrans, dikonfirmasi) tidak punya baris notifikasi | Fungsi `fn_notifikasi_reservasi()` dan trigger `trg_notifikasi_reservasi` di Neon (dev-edo dan production); berkas `database/notifications.sql` di repo berbeda dari yang terpasang | Bayar QRIS Midtrans sampai Dikonfirmasi, lihat lonceng | **P2** (disetujui Edo) | Diperbaiki (dev-edo dan production, 20 Des 2026) | `database/migration_notifikasi_midtrans.sql` | SELECT notifikasi untuk reservasi 13 dan 19 kosong. Sesudah: `uji_t15_notifikasi_midtrans.py` di dev-edo, webhook Midtrans membuat 1 notifikasi "Pembayaran terverifikasi" (sebelumnya 0); suite 202 lulus | Notifikasi #13 dan #19 tidak dibuat ulang (kejadian lampau) |
| T-16 | BUG | Booking offline kasir (`POST /fo/offline-booking`) selalu error 500 untuk pemesanan yang sah. Query cek bentrok dan INSERT memakai nama kolom `jam_selesi`, padahal kolomnya `jam_selesai`. Sesudah itu masih ada kesalahan kedua: `end_time - start_time` mengurangkan dua objek `time` (TypeError), jadi memperbaiki ejaan saja belum cukup | `app/routes/front_office.py` baris 222, 232, 256 dan penghitungan durasi | Masuk sebagai front office, kirim jadwal valid | **P1** (usulan; fitur utama kasir tidak bisa dipakai, risiko saat demo) | Diperbaiki | `9ab295c` | `uji_s12_booking_offline.py`: uji 4, 5, 6 gagal dengan HTTP 500 dan `UndefinedColumn: jam_selesi` | Sesudah: uji 4, 5, 6 lulus (201 dan 409); `tests/test_offline_booking.py` |
| T-17 | BUG | Pelanggan offline dicocokkan dengan `WHERE no_telepon = ... OR nama = ... LIMIT 1`. Kasir yang mengetik nama yang sama dengan akun lain (bahkan admin) membuat reservasi menempel ke akun orang itu, dan datanya muncul di riwayatnya | `front_office.py` pencocokan `user_row` | Booking offline dengan nama yang sudah dipakai akun lain | **P2** (usulan) | Diperbaiki | `a44b29e` | Terbaca dari kode; diuji setelah T-16 diperbaiki | Sesudah: uji 10 lulus, booking tidak menempel ke akun admin |
| T-18 | BUG | Tiga kelemahan kecil: (1) cek jadwal lewat memakai `datetime.now()` (UTC di Vercel), bukan WIB seperti perbaikan T-07, sehingga jadwal yang sudah lewat sampai 7 jam masih diterima; (2) nama dan nomor telepon tanpa batas panjang, 5000 huruf menyebabkan 500; (3) tabrakan jadwal pada saat bersamaan hanya ditangkap constraint database dan menjadi 500, bukan 409 | `front_office.py` | Booking offline dengan jadwal beberapa jam lalu, nama panjang, atau dua kasir bersamaan | **P2** (disetujui Edo) | Diperbaiki | `27c33af` | Uji 8 (nama panjang) menghasilkan 500; poin lain dari kode | Sesudah: nama 5000 huruf ditolak 400; jadwal memakai `_sekarang_wib`; tabrakan menjadi 409 |

Catatan T-01: dibaca dari kode, belum dibuktikan lewat uji. Perlu diulang di
`dev-edo` sebelum dinilai.

Catatan T-02 (dinilai 20 Desember 2026):

Bukti uji (skrip `uji_t02.py`, `.env` lokal diabaikan untuk mensimulasikan server
tanpa variabel itu; tidak ada kode aplikasi yang diubah):

| Kondisi | `Config.DEBUG` | Saat ada error tak tertangani |
|---|---|---|
| `FLASK_DEBUG` tidak diisi | **True** | Exception dilempar ke server, halaman 500 buatan aplikasi tidak dipakai |
| `FLASK_DEBUG=False` | False | Aplikasi menjawab 500 dengan halaman umum, tanpa detail error |

Dampak yang terbukti: variabel yang terlewat membuat aplikasi diam-diam masuk
mode debug ("gagal terbuka"). Dampak lanjutan yang masih perlu dipastikan:
`run.py` memakai `app.run(debug=app.config["DEBUG"])`. Kalau server dijalankan
lewat `python run.py`, debugger interaktif Werkzeug (yang bisa menjalankan
perintah Python lewat browser, dilindungi PIN) ikut aktif. Repo tidak memuat
berkas deploy (tidak ada Procfile, `render.yaml`, atau `vercel.json`), jadi cara
menjalankan di server belum diketahui.

Alasan prioritas **P1**:
- Bukan kebocoran yang sedang terjadi: butuh variabel yang terlewat saat deploy.
- Tidak ada data hilang atau rahasia terbuka yang terbukti.
- Melanggar prinsip "pesan error umum untuk pengguna" bila terjadi.
- Perbaikannya kecil dan jelas: nilai bawaan dibalik menjadi aman (`False`).

Dinaikkan menjadi **P0** bila terbukti server produksi dijalankan dengan
`python run.py` tanpa `FLASK_DEBUG=False`. Pertanyaan untuk tim (Acep): cara
menjalankan aplikasi di server dan isi variabel `FLASK_DEBUG` di sana.

Tambahan (20 Desember 2026), dampak kedua yang terbukti dari kode:
`app/config.py:71` berisi `SESSION_COOKIE_SECURE = not DEBUG`. Karena `DEBUG`
bawaannya `True`, cookie sesi tidak ditandai `Secure` bila variabel terlewat,
sehingga bisa terkirim lewat koneksi tanpa HTTPS.

Jawaban dari tim (diteruskan Edo, belum terverifikasi): server memakai Vercel
(serverless lewat `index.py` dan `vercel.json`), bukan gunicorn atau
`python run.py`, dan nilai `FLASK_DEBUG` di dashboard sedang dicek. Verifikasi
kami: `vercel.json` dan `index.py` **tidak ditemukan di branch mana pun** di
repo (lihat T-03), jadi klaim itu belum bisa dibuktikan dari kode. Bila benar
serverless, jalur debugger Werkzeug lewat `run.py` tidak terpakai di server dan
risiko turun; risiko cookie tanpa `Secure` tetap ada selama `FLASK_DEBUG` tidak
diisi `false`. Yang masih ditunggu: nilai `FLASK_DEBUG` di dashboard Vercel
(cukup namanya dan nilainya, bukan rahasia lain).

Pengecekan dari luar ke aplikasi yang sudah di-deploy
(`https://sportreserve-taupe.vercel.app`, 20 Desember 2026, hanya permintaan
baca `GET`, tanpa login dan tanpa mengirim data):

| Alamat | Hasil | Arti |
|---|---|---|
| `/` | 200 HTML | Aplikasi hidup |
| `/health` | 200 JSON | Endpoint kesehatan jalan |
| `/auth/login` | 200 HTML | Halaman login tampil |
| `/console` | 404 | Konsol debugger Werkzeug **tidak terbuka** |

Header beranda: `Server: Vercel` dan `Strict-Transport-Security` aktif (HTTPS
dipaksa platform). Kesimpulan sementara: jalur debugger interaktif tidak
terbuka di server, sejalan dengan klaim serverless. Pengecekan ini **tidak bisa
membuktikan** nilai `FLASK_DEBUG` (404 yang sama muncul dengan atau tanpa mode
debug), dan flag `Secure` pada cookie sesi belum diperiksa karena cookie baru
muncul setelah login. Nilai di dashboard Vercel tetap perlu dilihat.

Dashboard Vercel (proyek `sportreserve`, akun Hobby, 20 Desember 2026):
halaman Environment Variables memuat 9 variabel, semuanya untuk lingkungan
Production dan ditambahkan 30 November: `MAX_ACTIVE_HOLDS`, `S3_BUCKET`,
`AWS_SECRET_ACCESS_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_REGION`,
`AWS_ENDPOINT_URL_S3`, `DATABASE_URL`, `SECRET_KEY`, dan **`FLASK_DEBUG`**.
Jadi variabelnya ada, tetapi semua bertanda gembok (sensitif) dan nilainya
tidak ditampilkan, sehingga **nilai `FLASK_DEBUG` belum terlihat**. Bukti:
`T-02-vercel-env-flask-debug-ada-nilai-tersembunyi.png`. Info lain dari
dashboard: deploy produksi dibuat 6 Desember lewat CLI (bukan Git) dari branch
`feat/gabung-log-uji`.

Cara memastikan nilainya tanpa membuka rahasia: cookie sesi mendapat flag
`Secure` hanya bila debug mati (`app/config.py:71`), jadi login lewat browser
lalu lihat cookie `session` di DevTools. Secure tercentang berarti
`FLASK_DEBUG` bernilai false.

Hasil cek cookie di aplikasi produksi (20 Desember 2026, login dengan akun
Edo sendiri, DevTools → Application → Cookies): cookie `session` bertanda
**Secure ✓**, **HttpOnly ✓**, **SameSite Lax**. Karena `SESSION_COOKIE_SECURE =
not DEBUG`, ini membuktikan `DEBUG` bernilai **False** di produksi, jadi
variabel `FLASK_DEBUG` di Vercel sudah benar. Bukti:
`T-02-cookie-session-secure-tercentang.png` (kolom Value disamarkan).

Kesimpulan prioritas: **P1** (turun dari "P0 sementara"). Produksi saat ini
aman; yang tersisa adalah nilai bawaan kode yang tidak aman, sehingga lingkungan
lain (deploy baru, preview, mesin anggota tim) yang lupa mengisi variabel akan
masuk mode debug. Cookie `session` produksi sudah memenuhi poin keamanan
"cookie aman" (Secure, HttpOnly, SameSite).

Rencana perbaikan (belum dikerjakan, menunggu persetujuan): bawaan menjadi
`False` di `app/config.py`, ubah contoh `.env.example` agar tidak menyarankan
`True` untuk server, tambah satu tes yang gagal bila bawaannya kembali `True`.

## Hasil pengecekan keamanan

### S-1. Rahasia di repo dan riwayat Git (20 Desember 2026)

Hasil: **tidak ditemukan rahasia asli.** Semua pengecekan hanya membaca dan
memakai branch `fix/praktik8-audit-edo` (dasar: 5 commit di atas `main`).
Cakupan: 33 commit di semua branch lokal dan remote.

| Cek | Cara | Hasil |
|---|---|---|
| `.env` tidak dilacak Git | `git ls-files \| grep -i '\.env'` | Hanya `.env.example` yang dilacak |
| `.env` diabaikan | `git check-ignore -v .env` | Cocok dengan `.gitignore` baris 6 |
| `.env.example` hanya berisi contoh | Baca nilai dengan password disamarkan | `username:<PASSWORD>@host...`, kunci dan bucket berupa teks contoh |
| URL database dengan password di berkas | `git grep -E 'postgres(ql)?://user:pass@'` | 3 kecocokan, semuanya data uji lokal (`test@localhost`, `127.0.0.1`) di `tests/` |
| Token Neon (`npg_...`), kunci AWS (`AKIA...`) di berkas | `git grep` pola masing-masing | Tidak ada |
| Berkas kunci (`.pem`, `.key`, `credential`, `secret`) | `git ls-files \| grep` | Tidak ada |
| Berkas `.env` atau kunci pernah ditambahkan | `git log --all --diff-filter=A --name-only` | Tidak pernah |
| Token Neon, URL database Neon dengan password, kunci AWS di riwayat | `git rev-list --all \| xargs git grep -E` | Tidak ada di commit mana pun |
| Nama host Neon tertulis di berkas | `git grep -E 'ep-...neon.tech'` | Tidak ada |
| Password bawaan di kode atau seed | Baca `app/config.py`, `database/*.py` | `SECRET_KEY` wajib diisi dan tidak punya nilai bawaan; akun admin dan staf dibuat lewat skrip dengan password yang diketik sendiri |

Batas pengecekan ini: berbasis pola teks. Rahasia dengan format tak lazim, atau
yang hanya ada di screenshot, tidak akan terdeteksi. Screenshot bukti
dikumpulkan di folder yang diabaikan Git dan perlu diperiksa manual.

Temuan dari pengecekan ini: T-02.

### S-2. SQL berparameter (20 Desember 2026)

Hasil: **tidak ditemukan SQL yang menyambung input pengguna ke teks query.**
Cakupan: 134 pemanggilan `.execute(` di `app/`, `database/`, dan `loadtest/`
(36 berkas Python). Pengecekan hanya membaca.

| Cek | Cara | Hasil |
|---|---|---|
| f-string yang memuat kata kunci SQL | `git grep -nE 'f.(SELECT\|INSERT\|UPDATE\|DELETE)' -- app` | Tidak ada |
| `.format(` atau `%` pada teks SQL | `git grep` pola SQL diikuti `.format(` atau `%` | Tidak ada di satu baris; kandidat multi-baris diperiksa manual (di bawah) |
| `execute(` yang argumennya variabel atau gabungan | `git grep -nE '\.execute\(\s*[a-z_]+\s*[,)]'` dan `.execute\([^)]*\+` | 8 tempat, semuanya ditinjau manual (di bawah) |
| Kolom urut, `LIMIT`, `OFFSET` dari input pengguna | `git grep` `request.args` di dekat `order/sort/limit/offset` | Tidak ada |

Delapan tempat yang menyusun query dinamis, ditinjau satu per satu:

| Lokasi | Bagian dinamis | Penilaian |
|---|---|---|
| `admin.py` (daftar reservasi) | `WHERE status = %s` dan `LIMIT {LIST_LIMIT}` | Status disaring daftar putih `valid_filters`; `LIST_LIMIT` konstanta 200. Aman |
| `admin.py` (dashboard) | `LIMIT {OVERVIEW_LIMIT}` | Konstanta 5. Aman |
| `admin_reports.py` | `{cond}` dari dua teks tetap | Pilihan dari daftar putih `PERIODS`; angka hari lewat `%s`. Aman |
| `admin_logs.py` | `WHERE` disusun dari klausa tetap | Tiap nilai (`tanggal`, `user`, `aksi`) lewat `%s`; `LIMIT %s OFFSET %s` juga berparameter. Aman |
| `front_office.py` | `WHERE status = %s`, `LIMIT {LIST_LIMIT}` | Sama dengan `admin.py`. Aman |
| `field_photos.py` | `SQL_FIELD_STATE + " FOR UPDATE OF l"` | Dua teks tetap. Aman |
| `admin_fields.py`, `fields.py` | `.format(today=TODAY_WIB)` | `TODAY_WIB` konstanta di kode. Aman |
| `database.py` | `sql.SQL(...).format(sql.Literal(int(...)))` | Memakai pustaka `psycopg.sql`, nilai diubah ke angka. Aman |

Batas pengecekan: pencarian pola teks dan tinjauan manual. Query yang disusun
dari fungsi lain atau konfigurasi yang tidak terlihat pola ini bisa terlewat.
Tes otomatis untuk menjaga hal ini tidak ada; bisa dipertimbangkan sebagai
perbaikan P2.

Uji langsung (aplikasi lokal tersambung ke `dev-edo`, login sebagai admin,
20 Desember 2026): tabel `log_aktivitas` diisi 6 baris contoh bertanda
`uji-praktik8` supaya hasilnya berarti.

| Langkah | Alamat | Hasil |
|---|---|---|
| 1. Tanpa filter | `/admin/logs` | 6 catatan tampil |
| 2. Filter berisi injeksi SQL | `/admin/logs?aksi=x' OR '1'='1` | 0 catatan, halaman normal, tanpa pesan error database |

Jika `aksi` ditempel ke teks query, `OR '1'='1` akan membuat langkah 2 ikut
menampilkan 6 baris. Karena hasilnya 0, masukan itu diperlakukan sebagai teks
biasa. Bukti: `S-2-cek-sql-berparameter.png`, `S-2-uji-injeksi-1-tanpa-filter.png`,
`S-2-uji-injeksi-2-filter-jahat.png`. Baris contoh bertanda `uji-praktik8`
masih ada di `dev-edo` dan dihapus setelah pengecekan selesai.

Temuan dari pengecekan ini: tidak ada.

### S-3. Hak akses halaman dan API (20 Desember 2026)

Hasil: **tidak ditemukan halaman atau API terlindung yang bisa dibuka tanpa
login.** Aplikasi lokal tersambung ke `dev-edo`; semua permintaan tanpa login
dan tanpa mengirim data berarti.

| Cek | Cara | Hasil |
|---|---|---|
| Semua route diuji tanpa login | Skrip membaca daftar route aplikasi lalu mengirim `GET`/`POST` kosong ke tiap pasangan route dan metode (49 pasangan, tidak termasuk `/auth/*`) | Halaman `/admin/*`, `/fo/*`, `/reservations/*`, `/payments/*` dialihkan ke login (302). API untuk admin, reservasi, pembayaran, notifikasi menjawab 401 |
| Route yang memang publik | Dari hasil di atas | `/`, `/fields/`, `/fields/<id>`, `/tentang`, `/health`, dan foto lapangan publik (dialihkan ke alamat bertanda tangan berumur 5 menit). Sesuai rancangan |
| Setiap route admin dan front office punya pembatas | Hitung `@route` dan pembatas peran di tiap berkas | Jumlahnya sama: `admin` 5/5, `admin_fields` 9/9, `admin_logs` 1/1, `admin_reports` 1/1, `admin_staff` 3/3, `front_office` 3/3 |
| Peran yang salah ditolak | `pytest tests/test_roles.py` (tamu, pelanggan, front office, manager) | 36 lulus |
| `/health` tidak membocorkan detail | Baca isi jawabannya | Hanya `{"database":"ok","status":"ok","storage":"ok"}` |

Batas pengecekan: uji tanpa login tidak membuktikan pemisahan antar peran yang
sudah login (mis. front office membuka halaman manager); itu diandalkan pada 36
tes otomatis. Uji antar peran dengan akun yang sudah login dilakukan pada S-11.

Bukti: `S-3-uji-akses-tanpa-login-1-awal.png` dan
`S-3-uji-akses-tanpa-login-2-akhir-total-49.png` (dua tangkapan layar yang
saling melengkapi; yang kedua memuat baris `TOTAL pasangan route+metode: 49`).

Temuan dari pengecekan ini: tidak ada.

### S-4. Validasi input di server (20 Desember 2026)

Hasil: **validasi di server lemah pada pendaftaran dan login.** Diuji lewat
aplikasi lokal (`dev-edo`). Akun uji yang terbentuk sudah dihapus lagi.

| Kasus | Masukan | Hasil | Seharusnya |
|---|---|---|---|
| A | `nama` berupa angka | 500, halaman error mentah | 400 dengan pesan |
| B | `nama` 150 karakter (batas kolom 100) | 500 "Terjadi kesalahan pada server." | 400 dengan alasan |
| C | email `uji-bukan-email` (tanpa `@`) | **201**, akun dibuat | 400 "format email tidak valid" |
| D | `POST /auth/login` dengan `email: 123` | 500 | 400 |
| E | `POST /auth/login` dengan isi `[1,2]` (bukan objek) | 500 | 400 |
| F | `POST /auth/login` dengan `{}` | 400 | 400 (benar) |

Penyebab: kode memakai `request.get_json(silent=True) or {}` lalu `data.get(...)
.strip()` tanpa memeriksa bahwa isinya objek dan nilainya teks. Pola ini ada di
7 tempat. `admin_fields.py` sudah memeriksanya dengan benar (`isinstance(...,
dict)`), jadi pola yang benar sudah ada di proyek. Pendaftaran juga tidak
memeriksa format email maupun batas panjang (`nama` 100, `email` 150,
`no_telepon` 20). Sisi baiknya: tidak ada data rusak, query tetap
berparameter, dan 500 tidak membocorkan detail error (tidak ada halaman 500
buatan, yang tampil halaman bawaan).

Endpoint yang butuh login diuji kemudian pada S-11 (pemesanan, tarif, jam operasional, akun staf).

Temuan dari pengecekan ini: T-04, T-05, T-06.

### S-5. Jam operasional dan zona waktu (20 Desember 2026)

Hasil: **aturan jam buka/tutup benar, tetapi cek "jadwal sudah lewat" salah zona waktu.**

| Cek | Cara | Hasil |
|---|---|---|
| Pesanan di luar jam ditolak | Baca `confirm_reservation` (`reservations.py:475-496`) | Benar: pesanan ditolak jika mulai < jam buka atau selesai > jam tutup (batas tepat diterima), hari tutup ditolak, lapangan nonaktif ditolak |
| Aturan di database | `database/schema.sql:172-173` | `CHECK (jam_buka < jam_tutup)` dan `hari` 1-7 sebagai pengaman kedua |
| Validasi jam di halaman admin | Baca `save_hours` (`admin_fields.py:451`) | Buka harus lebih awal dari tutup; hari ganda ditolak; lapangan aktif wajib buka minimal sehari |
| Jam tutup lewat tengah malam | Baca pesan di `save_hours` | Tidak didukung: jam tutup maksimal 23:59, jadi slot sampai 24:00 tidak bisa dipesan. Dicatat sebagai batasan rancangan, bukan bug |
| Zona waktu cek "sudah lewat" | `git grep datetime.now` | Query SQL memakai `Asia/Jakarta`, tetapi `reservations.py:146` dan `:353` memakai jam server |
| Simulasi server UTC | `uji_zona_waktu.py`, dijalankan biasa dan dengan `TZ=UTC0` | Laptop (WIB): selisih 0 jam, slot lewat ditolak. Meniru UTC: selisih 7 jam, slot 1 jam lalu **tidak** ditolak |

Batas pengecekan: zona waktu server Vercel tidak bisa dibaca langsung. Vercel
umumnya UTC, jadi T-07 kemungkinan terjadi di produksi, tetapi itu perlu
dibuktikan (mis. pesan slot yang sudah lewat di produksi atau cek log).
Uji lewat API membutuhkan akun pelanggan di `dev-edo`.

Pengecekan Vercel (20 Desember 2026): daftar Environment Variables proyek
hanya berisi 9 variabel (`MAX_ACTIVE_HOLDS`, `S3_BUCKET`, tiga `AWS_*`,
`AWS_ENDPOINT_URL_S3`, `DATABASE_URL`, `SECRET_KEY`, `FLASK_DEBUG`); tidak ada
`TZ`, jadi zona waktu tidak diatur dan memakai bawaan platform. Dashboard
tidak menampilkan zona waktu runtime, dan pencarian dokumentasi Vercel tidak
memberi pernyataan resmi. Status: **belum terbukti langsung di produksi**.
Pembuktian pasti: setelah perbaikan, bandingkan perilaku di produksi, atau
minta tim menjalankan satu cek `datetime.now()` di fungsi yang sudah terdeploy.

Temuan dari pengecekan ini: T-07.

### S-6. Uji T-01: akun nonaktif dan sesi lama (20 Desember 2026)

Hasil: **T-01 terbukti.** Akun uji (pelanggan) login di jendela InPrivate,
lalu akunnya dinonaktifkan lewat database (`status_akun = 'nonaktif'`, terlihat
di terminal). Tanpa logout, jendela itu masih bisa membuka `/reservations/`
(tampil sebagai "Uji T01 Pelanggan") dan `/notifications` menjawab
`{"items":[],"success":true,"unread":0}` (bukan 401).

Penyebab (tinjauan kode): `auth.py:133` memeriksa `status_akun = 'aktif'` hanya
saat login. `login_required` dan `roles_required` di `app/utils.py` hanya
memeriksa `user_id` dan `role` di cookie sesi, tanpa membaca ulang database.
Dampak: akun staf yang dinonaktifkan tetap bisa memakai hak aksesnya (mis.
verifikasi pembayaran) sampai cookie sesi habis atau pengguna keluar. Role
yang berubah juga tidak ikut diperbarui.

Bukti: `T-01-1-akun-dinonaktifkan-di-database.png`,
`T-01-2-halaman-reservasi-masih-terbuka.png`,
`T-01-3-api-notifikasi-masih-menjawab.png`. Akun uji sudah dihapus dari `dev-edo`.

Temuan dari pengecekan ini: T-01 (usulan P1).

### S-7. Tes konkurensi (20 Desember 2026)

Hasil: **6 dari 6 tes lulus, tidak ada temuan.** Tes memakai PostgreSQL asli
(`pytest -m concurrency`). Tes ini menolak berjalan jika `TEST_DATABASE_URL` sama
dengan `DATABASE_URL`, jadi dibuat cabang Neon terpisah `dev-edo-uji-konkurensi`
(salinan `dev-edo`). Produksi dan `dev-edo` tidak tersentuh; tes hanya menghapus
baris yang dibuatnya sendiri.

| Tes | Yang dibuktikan |
|---|---|
| `test_slot_race_exactly_one_winner` | Beberapa pemesan serentak untuk slot yang sama: tepat satu menang |
| `test_double_click_same_payload_is_idempotent` | Klik ganda dengan isi sama tidak membuat reservasi ganda |
| `test_active_hold_limit_only_allows_one` | Batas jumlah tahanan aktif per pengguna tidak bisa dilewati serentak |
| `test_expired_hold_is_replaced_by_other_user` | Tahanan kedaluwarsa bisa diambil pengguna lain |
| `test_duplicate_payment_proof_upload_keeps_one_object` | Unggah bukti bayar ganda hanya menyisakan satu berkas |
| `test_pool_pressure_has_no_500_and_recovers` | Beban koneksi tinggi tidak menghasilkan 500 dan pulih |

Bukti: `S-7-tes-konkurensi-lulus.png` (dijalankan lewat
`jalankan_konkurensi.ps1` di folder bukti). Cabang `dev-edo-uji-konkurensi` masih
ada dan dihapus atas izin Edo setelah semua pengecekan selesai.

Temuan dari pengecekan ini: tidak ada.


## Pengecekan yang direncanakan

| Area | Yang dicek | Status |
|---|---|---|
| SEC | Password atau `DATABASE_URL` di repo dan riwayat Git, isi `.env.example` | Selesai (S-1), temuan T-02 |
| SEC | SQL berparameter di semua route (tidak ada gabungan teks) | Selesai (S-2), tidak ada temuan |
| SEC | Validasi di server (bukan hanya HTML) dan pesan error umum ke pengguna | Selesai (S-4 dan S-11), temuan T-04 sampai T-06, T-11, T-12 |
| SEC | Akses admin dan staf tanpa hak (URL langsung, API) | Selesai (S-3 tanpa login, S-11 antar peran), tidak ada temuan akses |
| JAM | Pesanan di luar jam buka atau tutup ditolak | Selesai (S-5, tinjauan kode; uji lewat API butuh akun pelanggan) |
| JAM | Jam tutup melewati tengah malam, batas jam tepat | Selesai (S-5); temuan T-07 |
| SQL | Constraint anti-bentrok, transaksi, query lambat | Selesai (S-10), temuan T-10 |
| SEC | Pembayaran Midtrans baru (webhook, signature, kunci) | Selesai (S-9), temuan T-08, T-09 |
| BUG | Matriks uji negatif (jadwal terisi, data kosong, batal, kode salah) | Selesai (S-11), 43 uji, temuan T-11, T-12 |
| BUG | Tes konkurensi otomatis yang dikecualikan (`pytest -m concurrency`) | Selesai (S-7), lulus 6/6, tanpa temuan |

## Aturan screenshot

- Simpan di folder bukti di luar repo (jangan di-commit).
- Nama berkas: `<ID>-<sebelum|sesudah>-<keterangan>.png`, mis.
  `T-01-sebelum-sesi-nonaktif.png`.
- Tutup password, `DATABASE_URL`, dan token sebelum dipotret.


### S-8. Sinkron dengan `main` terbaru (20 Desember 2026)

Setelah `git fetch`, `origin/main` lebih maju 18 commit dari cabang ini (PR #2
sampai #6 oleh Asep dan Acep: Midtrans, keamanan, deploy Vercel, dokumen
operasional). Cabang `fix/praktik8-audit-edo` dimajukan ke `origin/main`
(`git merge --ff-only`, tanpa konflik; tidak ada commit lokal yang hilang).

Setiap temuan dicocokkan lagi dengan kode terbaru, bukan hanya dari diff:

| ID | Hasil di kode terbaru | Cara mengecek |
|---|---|---|
| T-02 | Teratasi. `Config.DEBUG` = False dengan variabel kosong maupun `false`; dengan `VERCEL=1` dan `FLASK_DEBUG=true` tetap False; respons 500 tanpa detail error | `uji_t02.py` kedua mode, plus uji `VERCEL=1` |
| T-03 | Teratasi. `vercel.json` dan `index.py` ada di `origin/main` | `git show origin/main:vercel.json` |
| T-04 | Teratasi. Email tanpa `@` -> 400 "Format email tidak valid." | `uji_validasi_sesudah.py` |
| T-06 | Teratasi. Nama 150 huruf -> 400 "Nama maksimal 100 karakter." | `uji_validasi_sesudah.py` |
| T-05 | Sebagian. Daftar dan login -> 400 untuk tipe salah dan isi bukan objek. Pola `request.get_json(silent=True) or {}` masih ada di `admin.py:411`, `admin_staff.py:42,85`, `reservations.py:313`, `midtrans.py:298` | `git grep` pada `origin/main`; uji endpoint itu butuh login |
| T-01 | Belum. `app/utils.py` tidak berubah, status akun tidak dicek ulang setelah login | Baca kode |
| T-07 | Belum. `reservations.py:146` (`date.today()`) dan `:360` (`datetime.now()`) tidak berubah | `git grep` pada `origin/main` |

Suite tes pada kode terbaru: 124 lulus, 6 dilewati (konkurensi, butuh database
uji), 1 gagal: `test_real_pool_closed_port_fails_within_budget`, tes batas waktu
koneksi yang sudah dikenal tidak stabil sebelum update ini.

Hal baru dari `main`: pembayaran Midtrans (`app/routes/midtrans.py`, ±430 baris,
webhook ber-signature). Sudah diperiksa pada S-9.

Sisa yang perlu diperbaiki di cabang ini: **T-01 (P1), T-07 (P1), sisa T-05 (P1)**.


### S-9. Keamanan pembayaran Midtrans (20 Desember 2026)

Kode: `app/routes/midtrans.py` (±430 baris), `app/security.py`. Pembayaran
otomatis memakai Snap (QRIS dan BCA VA, mode Sandbox). Dibaca seluruhnya,
lalu webhook diuji dengan `uji_midtrans_webhook.py` (test client, kunci uji
lokal, query hanya SELECT ke `dev-edo`; tidak memakai kunci Midtrans asli).

Yang sudah benar:

| Cek | Hasil |
|---|---|
| Webhook tanpa signature atau signature salah | 403 "Signature tidak valid." |
| Kunci belum dikonfigurasi | Ditolak (403), tidak pernah menerima semua (gagal aman) |
| Signature milik status lain (`status_code` 201) dipakai ulang | 403 |
| Signature benar, pesanan tidak ada | 404 "Order tidak dikenal." |
| Origin situs lain ke webhook | Webhook sengaja dikecualikan dari cek Origin (server Midtrans); yang melindungi adalah signature, hasilnya 403 |
| Perbandingan signature | `hmac.compare_digest` (tahan serangan waktu) |
| Nominal | Harus sama persis dengan `jumlah_pembayaran`; tidak cocok -> 400, tidak dikonfirmasi |
| Hanya status `menunggu` dan reservasi `ditahan`/`menunggu` yang bisa dikonfirmasi | Ya (`can_confirm`) |
| Event ganda | Idempoten lewat `pembayaran_log.event_reference` |
| Kunci | Hanya dari environment variable; `.env.example` berisi placeholder |
| Token dan status Snap | Hanya pemilik reservasi (`id_user`), wajib login |
| Tarif ke Midtrans | Diambil dari database, bukan dari input pelanggan |
| Query | Semua berparameter `%s` |

Temuan baru:

- **T-05 (diperluas):** webhook publik `POST /midtrans/notification` dengan isi JSON
  `[1,2]` memunculkan `AttributeError` (500). Terbukti di uji nomor 6.
- **T-08 (usulan P2):** tidak ada pembatas laju pada token dan status.
  Pelanggan login bisa membanjiri API Midtrans dan menulis log tanpa batas;
  polling status tiap 4 detik juga memanggil Midtrans hingga 3 kali per
  permintaan.
- **T-09 (usulan P2):** pembayaran yang masuk terlambat tidak memicu apa pun
  selain log. Risikonya kecil karena masa berlaku Snap disamakan dengan sisa
  tahan, tetapi di batas waktu uang bisa terambil tanpa reservasi.

Catatan konfigurasi: ada dua variabel terpisah, `MIDTRANS_SERVER_KEY` dan
`MIDTRANS_SIGNATURE_KEY`. Rumus signature Midtrans memakai server key, jadi isi
keduanya harus sama. Jika berbeda, semua webhook asli ditolak (aman, tetapi
pembayaran hanya terkonfirmasi lewat polling). Belum bisa diperiksa karena nilai
di Vercel tersembunyi.

Batas pengecekan: alur sungguhan (bayar di popup Sandbox, webhook asli) tidak
dijalankan karena butuh kunci Sandbox dan akun uji. Keputusan nomor 5 di atas
menunjukkan jalur sampai ke database berfungsi.

Temuan dari pengecekan ini: T-08, T-09, dan perluasan T-05.


### S-10. Constraint, indeks, query lambat, dan transaksi (20 Desember 2026)

Hasil: **integritas data kuat; satu celah indeks (T-10).**

**Constraint dan indeks** (`uji_constraint_indeks.py`, hanya baca, `dev-edo`):

| Aturan | Dijaga database oleh |
|---|---|
| Tidak ada dua reservasi aktif tumpang tindih di lapangan yang sama | `EXCLUDE USING gist` `reservasi_no_schedule_overlap` (status ditahan, menunggu, dikonfirmasi). Terbukti saat uji skala: baris tiruan yang bentrok ditolak `ExclusionViolation` |
| Satu reservasi tidak punya dua pembayaran aktif | indeks unik parsial `idx_pembayaran_reservasi_aktif` |
| Notifikasi pembayaran tidak diproses dua kali | `pembayaran_log_event_reference_key` (unik) |
| Kode transaksi dan email unik | `pembayaran_kode_transaksi_key`, `users_email_key` |
| Jam dan durasi masuk akal | `jam_mulai < jam_selesai`, `durasi_jam` = selisih jam, harga dan total > 0 |
| Status reservasi dan hold konsisten | `reservasi_check2`: status `ditahan` wajib punya `hold_expires_at`, status lain wajib kosong |
| Jam operasional, tarif, peran, status akun | CHECK pada tiap tabel (hari 1 sampai 7, buka < tutup, daftar nilai yang diizinkan) |
| Hapus berantai yang aman | Data turunan lapangan `ON DELETE CASCADE`; riwayat reservasi dan pembayaran tidak ikut terhapus bila pengguna dihapus (ditolak) |

Catatan (bukan temuan): `lapangan.nama_lapangan` tidak unik, dan total harga tidak
dipaksa sama dengan harga x durasi oleh database (dihitung aplikasi);
`log_aktivitas` tidak punya batas penyimpanan.

**Query lambat** (`uji_query_skala.py`): 131.406 reservasi, 131.406 pembayaran,
394.202 log dibuat dalam satu transaksi di cabang uji `dev-edo-uji-konkurensi`,
diukur dengan `EXPLAIN ANALYZE`, lalu di-ROLLBACK (terbukti: baris kembali ke 6).

| Query | Waktu | Catatan |
|---|---|---|
| A. ketersediaan slot | 0,05 ms | indeks |
| B. jadwal hari ini (front office) | 0,08 ms | indeks |
| C. laporan 30 hari | 0,97 ms | indeks |
| D. laporan semua waktu | 37 ms | pindai penuh; wajar untuk agregasi seluruh tabel |
| E. antrean menunggu | 0,04 ms | indeks |
| F. riwayat satu pengguna | 42 sampai 52 ms | pindai penuh hanya karena satu pengguna memiliki semua 131 ribu baris data uji; bukan temuan |
| **G. sinkron Midtrans (log per reservasi)** | **82 ms (91 ms pada pengulangan)** | **pindai penuh `pembayaran_log`: T-10** |
| H. cari pembayaran by kode (webhook) | 0,05 ms | indeks |
| I. login by email | 0,05 ms | indeks |

**Transaksi** (tinjauan kode): `get_db_connection` melakukan commit bila normal dan
rollback bila ada exception (`database.py:371`). Pembaruan yang berantai memakai kunci
baris (`FOR UPDATE`) pada verifikasi dan penolakan pembayaran, pemesanan,
foto lapangan, dan webhook Midtrans; pemesanan memakai kunci penasihat per
pengguna. Panggilan ke Midtrans dilakukan di luar transaksi. `catat_aktivitas`
menerima kursor transaksi supaya log ikut batal bila aksinya batal. Tidak ada
temuan. Tes konkurensi (S-7) membuktikan perilakunya di PostgreSQL asli.

Temuan dari pengecekan ini: T-10.


### S-11. Matriks uji negatif (20 Desember 2026)

Hasil: **43 uji, 37 lulus, 6 temuan** (menjadi T-11, T-12, dan penguatan T-05).
Dijalankan otomatis oleh `uji_negatif.py` terhadap aplikasi lokal yang tersambung ke
`dev-edo`, dengan 4 akun uji (pelanggan A, pelanggan B, staf front office, admin) dan
satu reservasi milik pelanggan A. Semua data uji dihapus setelah selesai.

| Kelompok | Uji | Hasil |
|---|---|---|
| Peran (R1-R11) | Pelanggan membuka halaman admin, front office, log; membuat lapangan dan akun staf lewat API; staf membuka halaman admin, membuat lapangan, mengubah status akun admin | Semua ditolak 403. Kontrol: staf ke `/fo/` dan admin ke dashboard berhasil 200 |
| Kepemilikan (O1-O5) | Pelanggan B melihat, membatalkan, melihat bukti bayar, dan mengecek status pembayaran reservasi pelanggan A | Semua 404; pelanggan A tetap bisa membuka miliknya (200) |
| Asal request (C1-C2) | POST dengan Origin atau Referer situs lain memakai cookie sah | Ditolak 403 |
| Validasi pemesanan (V1-V12) | Isi kosong, tanpa metode, durasi bukan angka atau negatif, rentang tidak cocok, tanggal lewat, format tanggal salah, lapangan tidak ada, di luar jam operasional | 400, 404, atau 409 sesuai harapan |
| Validasi pemesanan, gagal | Durasi `"NaN"`, durasi `"Infinity"`, `field_id` `"abc"` | **500** (V8, V9, V11) -> T-11 |
| Validasi form admin (F1-F8, S3, S5) | Nama lapangan kosong atau 300 huruf, tarif negatif, jam mulai > selesai, jam `25:99`, lapangan tidak ada, status tidak dikenal, peran `customer`, nonaktifkan akun sendiri | 400 atau 404 sesuai harapan |
| Validasi akun staf, gagal | Email `x@` diterima 201 (S1); nama 150 huruf 500 (S2); isi bukan objek 500 (S4) | -> T-12 dan T-05 |

Dampak data: pada kasus V8, V9, V11 tidak ada reservasi yang terbentuk (diperiksa
di database); hanya status 500. Pada S1 akun staf `uji-neg-s1@` benar-benar
terbentuk lalu dihapus saat pembersihan.

Catatan run ulang: pada pengulangan cepat, kasus V3 sampai V8 menjawab **429** (pembatas laju `/reservations/confirm`: 10 permintaan per menit) dan S1 menjawab 409 (akun uji dari run pertama masih ada). Itu bukan temuan; justru membuktikan pembatas laju bekerja (`S-11-bonus-batas-laju-429-pada-run-ulang.png`). Bukti utama diambil dari run bersih.

Tidak diuji: unggah bukti bayar dan foto lapangan, karena penyimpanan objek
(S3/Neon Storage) dipakai bersama dan file yang lolos validasi akan tersimpan
sungguhan. Hanya dibaca dari kode: kepemilikan sudah diperiksa pada
`payment-proof`, tipe file belum diuji.

Temuan dari pengecekan ini: T-11, T-12, penguatan T-05.

### S-12. Booking offline kasir, fitur baru dari `main` (21 Desember 2026)

Fitur: kasir front office membuat reservasi untuk pelanggan yang datang langsung (`POST /fo/offline-booking`, status langsung `dikonfirmasi`). Fitur ini masuk ke `main` sesudah uji negatif 43/43, sehingga diuji terpisah di cabang `dev-edo` dengan data fiktif yang dihapus lagi.

| Uji | Hasil |
|---|---|
| Tanpa login ditolak | Lulus |
| Pelanggan biasa ditolak (403) | Lulus |
| Data tidak lengkap ditolak (400) | Lulus |
| Jam tidak valid dan tanggal kemarin ditolak (400) | Lulus |
| Pemesanan sah oleh front office | Gagal (500, T-16); **lulus (201)** sesudah perbaikan |
| Jadwal sama dipesan dua kali | Gagal (500); **lulus (409)** sesudah perbaikan |
| Nama 5000 huruf | Gagal (500, T-18); **lulus (400)** sesudah perbaikan |
| Nama sama dengan akun admin tidak membuat booking menempel ke akun itu | Gagal (T-17); **lulus** sesudah perbaikan |

Hasil sebelum perbaikan: 5 dari 9 lulus; sesudah T-16 sampai T-18: 10 dari 10 lulus. Kontrol akses aman sejak awal; fungsi utama rusak karena kesalahan ketik nama kolom. Catatan desain: booking tunai tidak membuat baris `pembayaran`, sehingga tidak masuk halaman Laporan (pendapatan hanya dari pembayaran berhasil); ini dicatat sebagai keterbatasan di D12.

### S-13. Uji kinerja sederhana (21 Desember 2026, pukul 00:59 WIB)

Metode ringan sesuai Materi 14 hlm. 23: lima kali permintaan per halaman ke URL publik dari komputer Edo (Indonesia), tanpa login, tanpa beban besar. Ini observasi, bukan benchmark kapasitas.

| Halaman | HTTP | Waktu respons (lima percobaan) |
|---|---|---|
| `/health` | 200 | 1,84 sampai 2,32 detik (rata-rata sekitar 1,96) |
| `/` (beranda) | 200 | 3,46 sampai 3,60 detik (rata-rata sekitar 3,52) |
| `/fields/` (daftar lapangan) | 200 | 2,06 sampai 2,11 detik (rata-rata sekitar 2,09) |
| `/static/css/style.css` | 200 | 0,65 sampai 1,01 detik (rata-rata sekitar 0,81) |

Hasil stabil antar percobaan dan semua HTTP 200. Berkas statis sekitar 0,8 detik menunjukkan sebagian waktu berasal dari jarak jaringan; halaman yang membaca database lebih lambat (2 sampai 3,5 detik) karena fungsi serverless dan Neon gratis. Kondisi awal: layanan sudah aktif (bukan idle panjang). Catatan untuk demo: buka aplikasi beberapa menit sebelum mulai agar tidak terkena cold start, dan jangan menyebut angka ini sebagai kapasitas.

## Bukti tugas Acep (E1 sampai E7)

### E1. Anti data ganda dan pesan ramah

- Tes konkurensi `pytest -m concurrency` sudah dijalankan sekali: 6 dari 6 lulus (S-7, `S-7-tes-konkurensi-lulus.png`).
- Uji dua pelanggan pada jadwal yang sama (`uji_e1_e4.py`, `dev-edo`): pelanggan A berhasil (201), pelanggan B ditolak 409 dengan pesan **"Jadwal tersebut sudah dipesan. Pilih waktu lain."**, dan database hanya memuat 1 reservasi aktif untuk jadwal itu.
- Aturan database di baliknya: exclusion constraint `reservasi_no_schedule_overlap` (gist) untuk status ditahan, menunggu, dan dikonfirmasi.
- Bukti: `E1-E4-bentrok-pesan-ramah-dan-masa-tahan.png`.

### E4. Aturan waktu operasional

- **Jam buka lapangan:** diatur per hari di `jam_operasional`; pemesanan di luar jam ditolak 409 (kasus V12, S-11). Jam tutup maksimal 23:59 adalah batas rancangan.
- **Durasi:** harus angka berhingga, lebih dari 0, paling lama 24 jam, dan rentang jam harus sama dengan durasi (kasus V3 sampai V9, S-11; diperkuat T-11).
- **Jadwal lewat:** dibandingkan dengan jam WIB, bukan jam server (T-07).
- **Masa tahan 10 menit:** `HOLD_MINUTES = 10`. Reservasi baru berstatus `ditahan` dengan `hold_expires_at` tepat 10 menit setelah dibuat. Saat ada pemesanan baru, `_expire_holds` mengubah hold yang habis menjadi `kedaluwarsa` (pembayaran `menunggu` ikut `kedaluwarsa`) dan jadwal terlepas. Setiap pelanggan dibatasi `MAX_ACTIVE_HOLDS` (2) hold aktif.
- Bukti: `uji_e1_e4.py`, masa tahan `0:10:00`, setelah habis pelanggan B berhasil memesan jadwal yang sama; status A `kedaluwarsa`, B `ditahan` (`E1-E4-bentrok-pesan-ramah-dan-masa-tahan.png`).
- Keterbatasan: tidak ada penjadwal latar. Hold yang habis dilepas saat ada permintaan ketersediaan atau pemesanan berikutnya, karena keduanya memanggil `_expire_holds` lebih dulu.

### E2. Konsistensi data: layar aplikasi dan SELECT di Neon

Query yang dipakai (hanya baca, tanpa rahasia; skrip `bukti_select.py`, cabang `dev-edo`):

```sql
SELECT p.kode_transaksi, l.nama_lapangan, r.tanggal, r.jam_mulai, r.jam_selesai,
       r.status_reservasi, p.status_pembayaran
FROM pembayaran p
JOIN reservasi r ON r.id_reservasi = p.id_reservasi
JOIN lapangan l ON l.id_lapangan = r.id_lapangan
WHERE p.kode_transaksi = :kode;
```

| Tahap | Aplikasi | SELECT | Bukti |
|---|---|---|---|
| 1. Setelah memesan (`RSV-20261221-627369`) | Ditahan, Menunggu, Lapangan 1 gor cikutra, 21 Des 2026, 08:00-09:00, Rp100.000, hitung mundur 09:44 | ditahan, menunggu, baris sama | `E2-1-setelah-pesan-aplikasi.png`, `E2-1-setelah-pesan-select.png` |
| 2. Setelah refresh (F5) | Data sama, hitung mundur berlanjut (00:34), tidak mengulang | ditahan, menunggu, tidak berubah | `E2-2-setelah-refresh-aplikasi.png`, `E2-2-setelah-refresh-select.png` |
| 3. Setelah pembatalan (`RSV-20261221-0EB7F6`, 09:00-10:00) | Sebelum: Ditahan/Menunggu (`E2-3-sebelum-batal-aplikasi-RSV-0EB7F6.png`). Sesudah: Dibatalkan, pembayaran "Ditolak" (lihat T-14) | dibatalkan, gagal | `E2-3-setelah-batal-aplikasi.png`, `E2-3-setelah-batal-select.png` |
| Hold habis (E4) | Daftar Reservasi: 08:00-09:00 berstatus Kedaluwarsa | kedaluwarsa, kedaluwarsa (diperiksa) | `E4-bonus-daftar-reservasi-hold-habis-kedaluwarsa.png` |

Catatan: kata "Ditolak" di layar adalah label untuk nilai `gagal` (T-14, kini diperbaiki menjadi "Dibatalkan" untuk pembatalan pelanggan). Angka dan jadwal sama di layar dan database pada semua tahap.

### E3. Audit keamanan server: ringkasan

Sumber rinci: bagian S-1 sampai S-11. Tingkat: P0 mendesak, P1 tinggi, P2 sedang. Status Terbukti = sudah diuji ulang sesudah perbaikan.

| No | Area yang diperiksa | Temuan | Tingkat | Status | Bukti |
|---|---|---|---|---|---|
| 1 | Rahasia di repo dan riwayat Git (S-1) | Tidak ada rahasia asli | - | Aman | S-1 |
| 2 | Mode debug (S-1, T-02) | `FLASK_DEBUG` bawaan menyala | P1 | Terbukti (Asep) | `uji_t02.py` |
| 3 | Berkas deploy (T-03) | Tidak ada di repo | P2 | Terbukti (Asep) | S-8 |
| 4 | Akses tanpa login dan antar peran (S-3) | Tidak ada halaman terlindung yang terbuka; 49 pasangan route diuji, 36 tes peran lulus | - | Aman | S-3 |
| 5 | Sesi akun nonaktif (T-01) | Akun yang dinonaktifkan masih bisa dipakai | P1 | Terbukti | `T-01-4-sesudah-akun-nonaktif-ditolak.png` |
| 6 | Validasi input (S-4: T-04, T-05, T-06, T-11, T-12) | Email tak valid diterima, isian salah tipe/panjang menghasilkan 500 | P1 dan P2 | Terbukti | `S-11-sesudah-matriks-uji-negatif-1/-2.png` (43/43 lulus) |
| 7 | Query SQL (S-2) | Semua berparameter, tidak ada celah injeksi | - | Aman | S-2 |
| 8 | Jam dan zona waktu (T-07) | Cek jadwal lewat memakai jam server | P1 | Terbukti | `T-07-sesudah-jadwal-lewat-ditolak-WIB.png` |
| 9 | Pembayaran Midtrans (S-9) | Signature, nominal, idempoten benar; tanpa pembatas laju (T-08); pembayaran terlambat tak terlihat admin (T-09) | P2 | Terbukti | `T-08-T-09-sesudah-batas-laju-dan-pembayaran-terlambat.png` |
| 10 | Constraint dan indeks (S-10, T-10) | Indeks log belum ada; anti-bentrok dan constraint lain sudah benar | P2 | Diterapkan di production | `T-10-sesudah-indeks-query-lebih-cepat.png` |
| 11 | Konkurensi (S-7) | Dua pengguna serentak: satu berhasil, satu ditolak | - | Aman | S-7, `E1-E4-bentrok-pesan-ramah-dan-masa-tahan.png` |
| 12 | Tampilan: pop-up notifikasi dan label pembayaran (T-13, T-14) | Pop-up berulang; label "Ditolak" menyesatkan | P2 | Diperbaiki | `T-14-sesudah-label-dibatalkan.png` |
| 13 | Batas pengecekan | Alur Midtrans sungguhan, unggah ke storage, dan URL publik belum diuji | - | Lihat E7 | - |

### E7. Fitur tidak terealisasi dan keterbatasan (draf Edo, Asep melengkapi)

| Fitur / hal | Alasan | Dampak | Saran |
|---|---|---|---|
| Pembatas laju (rate limit) terpusat | Disimpan di memori per instance; Vercel serverless tidak berbagi memori | Batas bisa terlewati bila beban dibagi ke banyak instance | Pakai penyimpanan bersama (mis. Redis) |
| Pengembalian dana otomatis (T-09) | Di luar cakupan; hanya dicatat di log aktivitas | Pembayaran terlambat harus diurus admin manual | Integrasi refund Midtrans |
| Penjadwal latar untuk hold kedaluwarsa | Hold dilepas saat ada permintaan (`_expire_holds`), bukan oleh job terjadwal | Status kedaluwarsa baru tampil setelah ada akses berikutnya | Cron/Vercel Cron |
| Indeks log (T-10): selesai, tidak lagi keterbatasan | Sudah diterapkan di production | Query riwayat log lebih lambat saat data besar | Terapkan `migration_indeks_log.sql` setelah dicoba di Neon branch |
| Uji unggah foto/bukti ke storage | Storage S3 dipakai bersama, tidak diuji agar data tim tidak terganggu | Jalur unggah tidak tercakup uji otomatis | Uji di bucket terpisah |
| Zona waktu production belum dibuktikan | Perbaikan T-07 memakai WIB eksplisit sehingga tidak bergantung server | Tidak ada. Daftar variabel Vercel (13 buah) tidak memuat `TZ`, jadi zona waktu bawaan Vercel (UTC) berlaku; T-07 sudah memakai WIB eksplisit | Tidak perlu tindakan (`E7-vercel-daftar-variabel-lingkungan.png`) |
| Kunci Midtrans: SERVER_KEY dan SIGNATURE_KEY | Belum dikonfirmasi apakah dua nilai itu dipisah di Vercel | Bila berbeda, webhook asli ditolak (aman, tetapi konfirmasi hanya lewat polling status) | Nilai bertanda Sensitive sehingga tidak bisa dibandingkan dari dashboard; Asep pastikan isi keduanya sama, dan `MIDTRANS_IS_PRODUCTION` bernilai `false` (Sandbox) untuk demo |
| Jam tutup maksimal 23:59 | Batas desain kolom `time` | Tidak bisa jadwal melewati tengah malam | Pecah dua jadwal bila diperlukan |

### Uji negatif ulang di URL publik, sesudah merge (20 Desember 2026)

- URL: `https://sportreserve-taupe.vercel.app`, kode dari PR #10 (merge `049c098`), akun uji fiktif `uji-neg-*`, skrip `uji_negatif_publik.py`.
- Percobaan pertama (sebelum fork diperbarui, deploy masih kode lama): 43 uji, 37 lulus, 6 temuan (V8, V9, V11, S1, S2, S4), persis temuan yang sudah diperbaiki. Penyebab: Vercel men-deploy dari fork, dan fork belum diperbarui.
- Setelah fork diperbarui (Asep) dan deploy Ready: **43 uji, 43 lulus, 0 temuan** (`D9-URL-publik-sesudah-merge-matriks-uji-negatif-1.png`, `...-2-43-dari-43.png`).
- Pembersihan production: seluruh akun, reservasi, dan pembayaran uji dihapus (users 7, lapangan 3 kembali seperti semula; satu reservasi tambahan milik pelanggan sungguhan bukan dari uji).
- Indeks T-10 sudah aktif di production sebelum uji ini.

## Changelog perbaikan (E5)

Branch `fix/praktik8-audit-edo`, satu bug satu commit (kecuali T-05/T-11/T-12 yang satu pola di berkas yang sama). Semua lulus `pytest -m "not concurrency"` (162 tes).

| Commit | Bug | Prioritas | Ringkasan |
|---|---|---|---|
| `0f733f1` | T-01 | P1 | Status akun dicek tiap permintaan; akun nonaktif langsung keluar |
| `6bd4065` | T-07 | P1 | Cek jadwal lewat memakai WIB |
| `e1bbf4c` | T-05, T-11, T-12 | P1/P2 | Isian salah tipe atau panjang ditolak 400, bukan 500 |
| `724b942` | T-08 | P2 | Pembatas laju pada token dan status Midtrans |
| `a82c304` | T-09 | P2 | Pembayaran terlambat tercatat di log aktivitas admin |
| `8ef27e6` | T-10 | P2 | Migrasi indeks log (sudah di production) |
| `b3ddc9b` | T-13 | P2 | Pop-up notifikasi tidak muncul ulang, bisa ditutup |
| `687076d` | T-14 | P2 | Label pembayaran "Dibatalkan" untuk pembatalan pelanggan |

T-02, T-03, T-04, T-06 diperbaiki oleh Asep di `main`.


**Putaran kedua (21 Desember 2026, sesudah merge PR #12 dan deploy Vercel terbaru):** ditambah 8 uji booking offline kasir (B1 sampai B8: pelanggan ditolak 403, booking sah 201, jadwal ganda 409, nama 5000 huruf 400, telepon 100 digit 400, jam 25:00 400, tanggal kemarin 400, id lapangan teks 400). Hasil: **51 uji, 51 lulus, 0 temuan**. Satu hasil `ERR` sesaat pada O4 di putaran pertama (gangguan koneksi) lulus saat diulang (404 untuk bukan pemilik). Data uji di production dihapus; pengguna 7 dan lapangan 3 kembali ke awal. Bukti: `S-12-hasil-uji-negatif-URL-publik-51-dari-51.txt`.
### T-10: penerapan di production (20 Desember 2026)

- Skema `dev-edo` dibandingkan dengan production lewat Neon: diff kosong.
- Sebelum: indeks belum ada; `pembayaran_log` 5 baris, `reservasi_log` 22 baris.
- Dijalankan: dua `CREATE INDEX IF NOT EXISTS` dalam satu transaksi (isi `database/migration_indeks_log.sql`), atas arahan Edo setelah dikonfirmasi aman ke Acep.
- Sesudah: kedua indeks (`idx_pembayaran_log_pembayaran`, `idx_reservasi_log_reservasi`) terdaftar di production (`T-10-production-1-cabang-production-query.png`, `T-10-production-2-hasil-dua-indeks.png`). Tidak ada data yang berubah. Pembatalan bila perlu: `DROP INDEX`.

## Log perbaikan

### T-01 (commit `0f733f1`)

- Sebab: status akun hanya dicek saat login; dekorator di `app/utils.py` hanya melihat cookie sesi.
- Perbaikan: fungsi `sesi_valid()` membaca `role` dan `status_akun` dari tabel `users` (satu baris, lewat kunci utama) di setiap permintaan yang memakai dekorator login atau peran, serta halaman `/reservations/create`. Akun nonaktif atau terhapus: sesi dibersihkan, API menjawab 401, halaman dialihkan ke login. Perubahan peran langsung berlaku.
- Tes pengaman: `tests/test_akun_nonaktif.py` (6 tes). Suite: 131 lulus.
- Bukti sesudah: `uji_t01_sesudah.py` di `dev-edo`, pelanggan dan front office nonaktif -> halaman 302, notifikasi 401 (`T-01-4-sesudah-akun-nonaktif-ditolak.png`). Front office kini teruji juga.
- Biaya: satu query ringan per permintaan terautentikasi.

Isi satu entri per perbaikan setelah status `Terbukti`.

| ID | Tanggal | Apa yang diubah | Cara menguji ulang | Hasil |
|---|---|---|---|---|

### T-07 (commit `6bd4065`)

- Sebab: `reservations.py` membandingkan jadwal dengan `date.today()` dan `datetime.now()` (jam server). Server Vercel diduga UTC, jadi selisih 7 jam dari WIB.
- Perbaikan: fungsi `_sekarang_wib()` (`datetime.now(ZoneInfo("Asia/Jakarta"))`) dipakai di dua tempat. Bagian aplikasi lain sudah memakai WIB; hanya ini yang tertinggal.
- Tes pengaman: `tests/test_zona_waktu.py` (3 tes). Suite: 134 lulus.
- Bukti: `uji_zona_waktu_sesudah.py` dengan `TZ=UTC0`, slot 17:00-18:00 WIB saat 18:20 WIB. Kode lama: tidak ditolak (lanjut ke pencarian lapangan, 404; dijalankan Claude saat verifikasi). Kode baru: 400 "Jadwal yang dipilih sudah lewat." (`T-07-sesudah-jadwal-lewat-ditolak-WIB.png`).
- Catatan: zona waktu runtime Vercel tetap tidak terbukti langsung; perbaikan ini membuat hasil sama apa pun zona servernya.

### T-05, T-11, T-12 (commit `e1bbf4c`)

- Sebab: pola `request.get_json(silent=True) or {}` meloloskan isi bukan objek (list, teks, angka) sehingga `.get` gagal dan menjadi 500. Pemesanan memakai `Decimal("NaN")` dan `field_id` tanpa validasi tipe. Akun staf hanya memeriksa `"@" in email` tanpa batas panjang.
- Perbaikan: `json_body()` di `app/utils.py` dipakai di admin, staf (2 tempat), pemesanan, dan webhook Midtrans. Pemesanan: durasi harus berhingga dan paling lama 24 jam, `field_id` harus bilangan bulat 1 sampai 2^31-1. Akun staf: email memakai pola dan batas yang sama dengan pendaftaran, nama maksimal 100, password maksimal 128.
- Dijadikan satu commit karena pola dan berkasnya sama.
- Tes pengaman: `tests/test_validasi_tipe.py` (22 tes; 19 gagal di kode lama). Suite: 156 lulus.
- Bukti sesudah: matriks uji negatif ulang di `dev-edo`, 43 dari 43 lulus, 0 temuan (`S-11-sesudah-matriks-uji-negatif-1.png`, `-2.png`).

### T-08 (commit `724b942`)

- Sebab: `POST /midtrans/token/<id>` dan `GET /midtrans/status/<id>` memanggil API Midtrans tanpa batas laju.
- Perbaikan: `@rate_limit` per pengguna: token 10 per 5 menit, status 40 per menit (polling halaman detail tiap 4 detik = 15 per menit per tab).
- Tes pengaman: `tests/test_batas_laju_midtrans.py`. Bukti: `uji_t08.py`, permintaan ke-41 (status) dan ke-11 (token) ditolak 429.
- Keterbatasan (D12): penghitung di memori tiap instance; di Vercel serverless batas berlaku per instance, bukan global.

### T-09 (commit `a82c304`)

- Sebab: pembayaran yang masuk setelah reservasi batal atau kedaluwarsa hanya ditulis ke log aplikasi, admin tidak tahu ada uang masuk yang perlu dikembalikan.
- Perbaikan: cabang itu sekarang menulis `pembayaran_terlambat` ke `log_aktivitas` (kode transaksi, nominal, status reservasi), hanya saat pembayaran masih `menunggu`. Lonceng notifikasi hanya untuk pelanggan, jadi Log Aktivitas admin dipilih. Idempoten karena kejadian yang sama tidak diproses dua kali.
- Bukti: `uji_t09.py` (webhook bertanda tangan untuk reservasi dibatalkan: HTTP 200 dua kali, 1 baris log, pembayaran tetap `menunggu`).
- Keterbatasan: tidak ada refund otomatis; admin menindaklanjuti manual.

### T-10 (commit `8ef27e6`, migrasi sudah diterapkan di production)

- Sebab: kunci asing `pembayaran_log.id_pembayaran` dan `reservasi_log.id_reservasi` tidak punya indeks.
- Perbaikan: `database/migration_indeks_log.sql` (dua indeks, `IF NOT EXISTS`). Perubahan skema, jadi **diterapkan di production hanya dengan izin Acep**, dicoba dulu di branch Neon.
- Bukti (cabang uji, 394 ribu baris log, di dalam transaksi yang di-ROLLBACK): query sinkron Midtrans sekitar 91 ms (membaca seluruh tabel log) menjadi sekitar 8 ms (memakai indeks), kira-kira 11 kali lebih cepat (screenshot `T-10-sesudah-indeks-query-lebih-cepat.png`; pengukuran lain 112 ke 14 ms). `uji_t10_indeks.py`.

### T-13 (commit `b3ddc9b`)

- Sebab: `toastedId` dimulai dari 0 di setiap pemuatan halaman, jadi notifikasi belum dibaca yang terbaru dimunculkan lagi sebagai pop-up di tiap halaman, dan pop-up tidak punya tombol tutup.
- Perbaikan: ID terakhir yang sudah dimunculkan disimpan di `localStorage` (`sr_notif_toasted`) sehingga satu notifikasi hanya tampil sekali per browser; ditambah tombol tutup (×). Badge angka dan daftar di lonceng tidak berubah: tetap menyala sampai lonceng dibuka.
- Uji di browser (aplikasi lokal, akun demo): pop-up tampil sekali di Beranda dengan tombol ×; setelah pindah ke halaman Lapangan pop-up tidak muncul lagi, badge tetap 2.
- Tidak ada tes otomatis (belum ada infrastruktur tes JavaScript di proyek); diuji manual.

### T-14 (commit `687076d`)

- Sebab: peta label memetakan `gagal` ke "Ditolak" untuk semua kasus, termasuk pembatalan oleh pelanggan.
- Perbaikan: pada `_decorate`, `gagal` dengan reservasi `dibatalkan` ditampilkan "Dibatalkan". Penolakan admin (reservasi tidak dibatalkan) tetap "Ditolak".
- Tes pengaman: `tests/test_label_pembayaran.py`. Suite: 162 lulus.
