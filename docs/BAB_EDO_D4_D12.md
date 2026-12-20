# Draf bab laporan bagian Edo: D4, D6, D7, D9, D12

Draf siap salin ke dokumen Word. Bukti = nama berkas di folder "SQL EDO" (Drive).
Tidak ada password, DATABASE_URL, atau kunci pada teks. Tanggal uji: 20 Desember 2026.
Bagian bertanda **(isi)** belum diuji dan tidak boleh ditulis "Lulus" (Materi 14 hlm. 20).

---

## D4. Rancangan database

**Gambaran.** Database PostgreSQL di Neon memuat 15 tabel dan 16 relasi kunci asing:
pengguna (`users`), lapangan beserta jam operasional, tarif, foto, dan fasilitas,
pemesanan (`reservasi`, `detail_pertandingan`, `reservasi_log`), pembayaran
(`pembayaran`, `pembayaran_log`, `pengaturan_pembayaran`), serta pendukung
(`notifikasi`, `log_aktivitas`). Gambar ERD dibuat otomatis dari skema aktual, bukan digambar
tangan, sehingga selalu sama dengan database.

**ERD final.** Gambar ERD ada di bagian "Bukti tangkapan layar" bab ini (diambil dari skema database aktual).

**Relasi utama.**

| Dari (banyak) | Ke (satu) | Arti |
|---|---|---|
| `reservasi.id_user` | `users` | Satu pengguna punya banyak reservasi |
| `reservasi.id_lapangan` | `lapangan` | Satu lapangan punya banyak reservasi |
| `pembayaran.id_reservasi` | `reservasi` | Pembayaran milik satu reservasi |
| `pembayaran_log.id_pembayaran` | `pembayaran` | Kejadian webhook per pembayaran |
| `jam_operasional`, `tarif_lapangan`, `lapangan_foto` | `lapangan` | Data turunan; ikut terhapus bila lapangan dihapus |

Data keuangan dan riwayat (reservasi, pembayaran, log) tidak ikut terhapus otomatis;
penghapusan induknya ditolak database.

**Aturan anti-bentrok.** Constraint `reservasi_no_schedule_overlap` (`EXCLUDE USING gist`)
melarang dua reservasi aktif (`ditahan`, `menunggu`, `dikonfirmasi`) tumpang tindih pada
lapangan yang sama. Aturan ini dijaga oleh database, bukan hanya aplikasi, sehingga dua
pengguna yang menekan tombol bersamaan tidak mungkin sama-sama berhasil. Jadwal yang
dibatalkan atau kedaluwarsa langsung bisa dipesan lagi. Bukti: `E1-E4-bentrok-pesan-ramah-dan-masa-tahan.png`.

**Status yang diizinkan (dijaga `CHECK`).**

| Objek | Nilai |
|---|---|
| Reservasi | `ditahan`, `menunggu`, `dikonfirmasi`, `dibatalkan`, `kedaluwarsa`, `selesai` |
| Pembayaran | `menunggu`, `berhasil`, `gagal`, `kedaluwarsa` |
| Peran pengguna | `admin`, `front_office`, `customer` |

**Aturan integritas lain.** Satu pembayaran aktif per reservasi (indeks unik parsial);
`kode_transaksi` unik; `event_reference` unik pada `pembayaran_log` sehingga kejadian Midtrans
yang sama tidak diproses dua kali; `hold_expires_at` wajib terisi hanya saat status `ditahan`;
jam mulai harus sebelum jam selesai; durasi dan total harga harus positif.

**Indeks.** Indeks pada kunci asing log ditambahkan (temuan T-10): query riwayat log turun
dari 91 ms menjadi 8 ms pada 394 ribu baris uji (`T-10-sesudah-indeks-query-lebih-cepat.png`),
dan sudah aktif di production (`T-10-production-1-cabang-production-query.png`,
`T-10-production-2-hasil-dua-indeks.png`).

Rujukan rinci: `docs/erd/ERD_PENJELASAN.md`.

---

## D6. Fitur dan alur (bagian Edo: pesan, tahan, batal, konsistensi data)

*Bagian pembayaran Midtrans dan laporan keuangan diisi Asep.*

**Alur pemesanan.**

1. Pelanggan memilih lapangan, tanggal, dan jam. Sistem memeriksa jam operasional dan
   ketersediaan, lalu menahan jadwal selama **10 menit** (status `ditahan`) dan membuat kode
   transaksi `RSV-YYYYMMDD-XXXXXX`.
2. Pelanggan membayar (QRIS manual atau Midtrans). Status berubah menjadi `menunggu`
   (menunggu verifikasi) lalu `dikonfirmasi`.
3. Bila 10 menit habis tanpa pembayaran, status menjadi `kedaluwarsa` dan jadwal dilepas.
4. Pelanggan dapat membatalkan reservasi yang masih `ditahan` atau `menunggu`; status
   menjadi `dibatalkan` dan jadwal bisa dipesan lagi.

**Batas pemesanan.** Maksimal 2 tahan aktif per pengguna; jadwal yang sudah lewat (WIB)
ditolak; di luar jam operasional ditolak dengan pesan 409.

**Bukti konsistensi aplikasi dan database** (pasangan tangkapan layar aplikasi dan hasil SELECT):

| Tahap | Aplikasi | SELECT | Berkas |
|---|---|---|---|
| Setelah memesan | Ditahan, Menunggu | `ditahan`, `menunggu` | `E2-1-setelah-pesan-aplikasi.png`, `E2-1-setelah-pesan-select.png` |
| Setelah refresh | Data sama, hitung mundur berlanjut | tidak berubah | `E2-2-setelah-refresh-aplikasi.png`, `E2-2-setelah-refresh-select.png` |
| Setelah pembatalan | Dibatalkan | `dibatalkan`, `gagal` | `E2-3-setelah-batal-aplikasi.png`, `E2-3-setelah-batal-select.png` |
| Hold habis | Kedaluwarsa | `kedaluwarsa` | `E4-bonus-daftar-reservasi-hold-habis-kedaluwarsa.png` |

---

## D7. Keamanan (bagian Edo: audit, uji negatif, temuan dan perbaikan)

*Variabel lingkungan dan penjelasan webhook ber-signature dari sisi operasional diisi Asep;
temuan Midtrans ada di S-9.*

**Enam pemeriksaan keamanan minimum** (Materi 14 hlm. 15) dan hasilnya:

| No | Pemeriksaan | Hasil | Bukti |
|---|---|---|---|
| 1 | Password dan DATABASE_URL tidak ditulis di kode atau GitHub | Lulus. 33 commit di semua branch diperiksa: tidak ada rahasia asli, `.env` tidak pernah masuk Git, `.env.example` hanya berisi contoh | S-1 di `TEMUAN_BUG.md` |
| 2 | Koneksi database memakai TLS | Lulus. URL koneksi aplikasi berisi `sslmode=require`; server menolak koneksi tanpa TLS dengan pesan "connection is insecure (try using sslmode=require)". Dibuktikan di cabang `dev-edo`; production memakai penyedia dan pengaturan yang sama (dicatat di `OPERASIONAL.md`, nilai di Vercel tersembunyi sehingga tidak diperiksa langsung) | Uji 20 Des 2026 |
| 3 | SQL dibangun dengan parameter | Lulus. Semua query memakai parameter, tidak ada penggabungan input | S-2 |
| 4 | Semua input diperiksa ulang di server | Lulus. Uji negatif di URL publik: 51 uji, 51 lulus (termasuk booking offline kasir); perbaikan T-04, T-05, T-06, T-11, T-12 | `D9-URL-publik-...-2-43-dari-43.png` |
| 5 | Error rinci di log, pengguna mendapat pesan umum | Lulus. Mode debug dimatikan (T-02); kesalahan server hanya menampilkan "Terjadi kesalahan pada server", rincian tercatat di Runtime Logs Vercel | T-02, `OPERASIONAL.md` |
| 6 | Data fiktif dan akses administrasi dibatasi | Lulus. Seluruh akun dan data uji fiktif (`uji-neg-*@loadtest.local`) dan dihapus setelah uji; halaman dan API admin menolak pengguna lain (403) | S-3, uji R1 sampai R11 |

Bila kredensial telanjur terunggah, rotasi password dan pembersihan riwayat diperlukan; hal ini **tidak terjadi** karena S-1 tidak menemukan kebocoran.

**Ringkasan audit.** Tabel lengkap 12 area ada di `docs/TEMUAN_BUG.md` bagian E3.

| Area | Hasil |
|---|---|
| Rahasia di repo dan riwayat Git (33 commit, semua branch) | Tidak ada rahasia asli; `.env` tidak pernah masuk Git |
| Query SQL | Semua berparameter; tidak ada celah injeksi |
| Hak akses halaman dan API | 49 pasangan route diuji tanpa login, tidak ada halaman terlindung yang terbuka; peran dijaga dan diuji (36 tes peran) |
| Webhook Midtrans | Signature palsu ditolak 403; nominal harus cocok; kejadian ganda diproses sekali |
| Validasi input | Perbaikan T-04, T-05, T-06, T-11, T-12 (500 menjadi 400) |
| Sesi akun nonaktif | Perbaikan T-01 |

**Temuan dan perbaikan (18 temuan).**

| ID | Temuan | Tingkat | Status |
|---|---|---|---|
| T-01 | Akun nonaktif masih bisa memakai sesi lama | P1 | Diperbaiki, terbukti |
| T-02 | Mode debug menyala secara bawaan | P1 | Diperbaiki (Asep) |
| T-03 | Berkas deploy tidak ada di repo | P2 | Diperbaiki (Asep) |
| T-04 | Email tak valid diterima saat daftar | P1 | Diperbaiki (Asep) |
| T-05, T-11, T-12 | Isian salah tipe atau panjang menghasilkan 500 | P1/P2 | Diperbaiki, terbukti |
| T-06 | Nama terlalu panjang menghasilkan 500 | P2 | Diperbaiki (Asep) |
| T-07 | Cek jadwal lewat memakai jam server, bukan WIB | P1 | Diperbaiki, terbukti |
| T-08 | Endpoint Midtrans tanpa pembatas laju | P2 | Diperbaiki, terbukti |
| T-09 | Pembayaran terlambat tidak terlihat admin | P2 | Diperbaiki, terbukti |
| T-10 | Log tanpa indeks | P2 | Diterapkan di production |
| T-13 | Pop-up notifikasi muncul berulang | P2 | Diperbaiki |
| T-14 | Label pembayaran "Ditolak" menyesatkan | P2 | Diperbaiki |
| T-15 | Pembayaran Midtrans tidak memicu notifikasi lonceng | P2 | Diperbaiki di production; menunggu uji bayar ulang |
| T-16 | Booking offline kasir selalu error 500 (kolom salah ketik) | P1 | Diperbaiki, terbukti di URL publik |
| T-17 | Booking offline menempel ke akun lain dengan nama sama | P2 | Diperbaiki, terbukti |
| T-18 | Booking offline: jam UTC, input tanpa batas, tabrakan menjadi 500 | P2 | Diperbaiki, terbukti |

**Uji negatif di URL publik setelah merge (20 Des 2026).** 43 uji (peran, kepemilikan, asal
request, validasi, form admin): **43 lulus, 0 temuan**
(`D9-URL-publik-sesudah-merge-matriks-uji-negatif-1.png`, `...-2-43-dari-43.png`).
Percobaan pertama, sebelum deploy diperbarui, menemukan 6 temuan lama; itu bukti uji
benar-benar mendeteksi kode lama.

**Uji kinerja sederhana (21 Des 2026).** Lima kali permintaan per halaman di URL publik, tanpa login: `/health` sekitar 2 detik, daftar lapangan sekitar 2,1 detik, beranda sekitar 3,5 detik, berkas statis sekitar 0,8 detik; semua HTTP 200 dan stabil antar percobaan. Ini observasi, bukan benchmark kapasitas (detail di S-13, `TEMUAN_BUG.md`).

**Putaran kedua (21 Des 2026), fitur booking offline kasir.** Fitur ini masuk ke `main` sesudah
uji di atas, sehingga diaudit terpisah (S-12): kontrol akses aman, tetapi pemesanan yang sah
menghasilkan error 500 (T-16). Sesudah perbaikan T-16 sampai T-18 dan deploy, uji negatif di
URL publik ditambah 8 uji booking offline: **51 uji, 51 lulus, 0 temuan**. Data uji dihapus dari
production. Catatan desain: booking tunai tidak membuat data pembayaran sehingga tidak masuk
halaman Laporan (dicatat sebagai keterbatasan di D12).

**Batas pengecekan.** Berbasis pola teks dan uji otomatis; alur pembayaran Sandbox sungguhan
dan unggah ke storage tidak termasuk (lihat D12).

---

## D9. Pengujian (bagian Edo)

**Tes otomatis.** `python -m pytest -q -m "not concurrency"`: **202 lulus** pada branch
yang digabung ke `main` (20 Des 2026). Tes pengaman ditambahkan untuk T-01, T-07, T-08,
T-11/T-12, dan T-14. Tes konkurensi (dua pengguna serentak) dijalankan terpisah pada
database uji, bukan production.

**Matriks uji** (format T01 sampai T10; kolom hasil hanya terisi bila sudah diuji):

| ID | Skenario | Hasil aktual | Status | Bukti |
|---|---|---|---|---|
| T01 | Jadwal valid dan kosong | Reservasi dibuat, kode `RSV-20261221-627369` diterima, status ditahan | Lulus (uji lokal ke database uji) | `E2-1-setelah-pesan-aplikasi.png` |
| T02 | Jadwal bentrok | Satu berhasil, satu ditolak dengan pesan "Jadwal sudah dipesan"; tanpa data ganda | Lulus (uji lokal) | `E1-E4-bentrok-pesan-ramah-dan-masa-tahan.png` |
| T03 | Data wajib kosong | Isi kosong, tanpa metode, durasi tidak valid: HTTP 400 | Lulus (URL publik) | `D9-URL-publik-...-1.png` (V1 sampai V7) |
| T04 | Pembatalan | Dibatalkan (database `dibatalkan`); jadwal yang sama langsung bisa dipesan lagi (201), tanpa data ganda | Lulus (uji lokal ke database uji) | `E2-3-setelah-batal-aplikasi.png`, `E2-3-setelah-batal-select.png`, `T04-batal-lalu-pesan-ulang-lulus.png` |
| T05 | Kode transaksi salah | Tidak ada fitur pencarian kode transaksi. Sebagai gantinya, reservasi dengan ID yang tidak ada ditolak HTTP 404 (V10), dan reservasi milik orang lain juga 404 (O1 sampai O4), di URL publik | Lulus (setara; fitur pencarian tidak ada) | `D9-URL-publik-sesudah-merge-matriks-uji-negatif-1.png`, `...-2-43-dari-43.png` |
| T06 | Webhook signature palsu | HTTP 403 "Signature tidak valid"; tanpa perubahan data. Diuji lokal dan di URL publik (20 Des 2026) | Lulus | S-9 di `TEMUAN_BUG.md` (lokal); uji URL publik tercatat di log sesi |
| T07 | Pembayaran otomatis berhasil (Sandbox) | Reservasi #19 (RSV-20261224-078E17, Rp100.000) dibayar QRIS di simulator Sandbox pada situs Vercel: token Snap 21:08:45, webhook pending 21:08:50, webhook settlement 21:09:16 (HTTP 200, signature SHA-512 valid); pembayaran berhasil, reservasi Dikonfirmasi. Vercel Logs tidak memuat panggilan Status API, jadi konfirmasi murni dari webhook (31 detik dari token sampai lunas). Sebelumnya #13 juga lulus. **Notifikasi lonceng tidak terkirim** saat uji ini (temuan T-15), sudah diperbaiki di production sesudahnya dan menunggu uji bayar ulang | Lulus untuk pembayaran dan konfirmasi; notifikasi menunggu uji ulang | Dokumentasi Midtrans Asep (revisi 20 Des v3), bagian alur bukti Sandbox, Gambar 2 dan 5a; SELECT production |
| T08 | Webhook kejadian sama dua kali | Kiriman ke-1: reservasi `dikonfirmasi`, pembayaran `berhasil`. Kiriman ke-2: HTTP 200 "Notifikasi sudah diproses"; baris `pembayaran_log` tetap 1, status tidak berubah | Lulus (uji lokal, kunci uji) | `T08-webhook-ganda-diproses-sekali.png` |
| T09 | Akses lintas peran | Pelanggan dan staf ditolak 403; pelanggan B tidak bisa melihat atau membatalkan reservasi A (404); kontrol sah 200 | Lulus (URL publik) | `D9-URL-publik-...-1.png`, `...-2-43-dari-43.png` |
| T10 | Laporan keuangan cocok dengan database | Halaman Laporan di URL publik (periode 30 hari terakhir, memuat seluruh 12 reservasi) menampilkan pendapatan Rp400.000 dari 3 reservasi berhasil; per lapangan 200.000 + 100.000 + 100.000 = 400.000; per status 4 + 3 + 2 + 3 = 12. SELECT di Neon production: 3 baris, total 400000.00. Dashboard admin juga menunjukkan angka yang sama. Semua sama | Lulus | `T10-production-1-cabang-production-query.png`, `T10-production-2-select-3-transaksi-400000.png`, `T10-production-3-dashboard-publik-3-dikonfirmasi-Rp400000.png`, `T10-production-4-laporan-publik-1-pendapatan-Rp400000.png`, `T10-production-5-laporan-publik-2-per-lapangan-dan-status.png` |

**Uji negatif tambahan (di luar T01 sampai T10).** Origin atau Referer asing ditolak 403;
durasi `NaN`, `Infinity`, atau id lapangan berupa teks ditolak 400; reservasi di luar jam
operasional ditolak 409; pembuatan akun staf dengan email tak valid atau nama 150 huruf ditolak 400.

**Uji kinerja ringan.** Query sinkron riwayat pembayaran: 91 ms menjadi 8 ms setelah indeks
T-10 (rencana eksekusi memakai indeks, bukan pindai penuh).

**Bukti SQL.** Query SELECT hanya-baca pada E2; tidak berisi rahasia.

---

## D12. Keterbatasan dan fitur tidak terealisasi (bagian Edo; Asep melengkapi)

| Fitur atau hal | Alasan | Dampak | Saran |
|---|---|---|---|
| Pembatas laju terpusat | Memori per instance; Vercel serverless tidak berbagi memori | Batas bisa terlewati bila beban dibagi ke banyak instance | Penyimpanan bersama (mis. Redis) |
| Refund otomatis | Di luar cakupan; hanya dicatat di log aktivitas (T-09) | Pembayaran terlambat diurus admin manual | Integrasi refund Midtrans |
| Penjadwal latar untuk hold | Hold dilepas saat ada permintaan, bukan oleh job terjadwal | Status `kedaluwarsa` baru tampil setelah akses berikutnya | Vercel Cron |
| Uji unggah foto dan bukti ke storage | Storage dipakai bersama tim, tidak diuji agar data tim tidak terganggu | Jalur unggah tidak tercakup uji otomatis | Uji di bucket terpisah |
| Pembayaran Sandbox | Mode Sandbox, bukan transaksi uang nyata | Tidak ada uang sungguhan yang bergerak | Ganti ke mode produksi setelah verifikasi akun |
| Booking tunai kasir tidak masuk Laporan | Booking offline berstatus dikonfirmasi tanpa baris pembayaran; laporan menghitung pembayaran berhasil | Pendapatan tunai tidak tampil di halaman Laporan | Catat pembayaran tunai saat booking offline |
| Respons halaman 2 sampai 3,5 detik | Fungsi serverless Vercel Hobby dan Neon gratis; jarak jaringan dari Indonesia | Halaman yang membaca database terasa lambat; cold start setelah idle bisa lebih lambat | Buka aplikasi sebelum demo; pindah ke paket atau region lebih dekat bila dipakai sungguhan |
| Jam tutup maksimal 23:59 | Batas desain tipe `time` | Jadwal tidak bisa melewati tengah malam | Pecah menjadi dua jadwal |
| Batas paket gratis | Vercel Hobby: rollback terbatas; Neon: kuota gratis | Pemulihan dan skala terbatas | Naik paket bila dipakai sungguhan |
| Kesamaan kunci Midtrans dan mode produksi | Nilai bertanda Sensitive, tidak bisa diperiksa dari dashboard | Bila kunci berbeda, webhook asli ditolak (aman, konfirmasi hanya lewat polling) | Asep pastikan nilainya sama dan `MIDTRANS_IS_PRODUCTION=false` |

Rujukan: `docs/TEMUAN_BUG.md` bagian E7.
