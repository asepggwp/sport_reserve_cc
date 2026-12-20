# Solusi Arsitektur untuk Lonjakan Pengunjung (RPS Tinggi)

Bahan slide nomor 5. Angka kinerja berasal dari `loadtest/README.md`
(6 Desember 2026, uji lokal). Harga dan batas paket dibaca dari situs resmi
pada 6 Desember 2026; cek ulang sebelum presentasi karena harga bisa berubah.

## 1. Masalah yang terbukti dari uji

| Temuan uji | Angka |
|---|---|
| Halaman yang membaca database mentok di pool koneksi 5 | sekitar 20 RPS, p95 3,55 s pada 50 pengguna |
| Pool koneksi dinaikkan ke 20 | sekitar 86 RPS, p95 1,02 s pada 50 pengguna |
| Login dari satu IP dengan rate limiter hidup | hanya 20 dari 180 percobaan lolos |
| Kapasitas login (hashing password) | sekitar 10 sampai 13 per detik |
| 30 pengguna memesan jadwal yang sama | 1 berhasil, 29 ditolak, 0 pesanan ganda |
| Rate limiter | disimpan di memori satu proses |

Jadi database menjaga kebenaran data dengan baik. Yang perlu diperbaiki untuk
lonjakan adalah kapasitas koneksi, rate limiter, dan cara ia mengenali pengguna.

## 2. Solusi, berurutan dari dampak terbesar

### A. Pool koneksi dan pooler Neon
- Aplikasi sudah memakai hostname `-pooler` (PgBouncer mode transaction).
  Pooler menerima sampai 10.000 koneksi klien.
- Penghambat di uji adalah `DB_POOL_MAX=5`. Menaikkannya ke 20 menaikkan
  kapasitas sekitar 4 kali lipat. Perubahan ini hanya nilai di `.env`.
- Batas atas: `max_connections` Neon bergantung ukuran compute (0,25 CU: 112,
  dengan 105 untuk aplikasi; 1 CU: 450; 2 CU: 901). Total koneksi = jumlah
  instance aplikasi dikali ukuran pool, jadi ukuran pool per instance harus
  diperkecil kalau instance bertambah.

### B. Autoscaling compute Neon
- Compute menyesuaikan ukuran (CU) mengikuti beban tanpa restart, dalam rentang
  min dan maks yang kita atur. Paket Free sampai 2 CU, Launch dan Scale sampai
  16 CU (lihat catatan ketidakpastian).
- Scale to zero: compute tidur setelah 5 menit idle dan bangun lagi pada
  permintaan berikutnya. Di paket Free ini tidak bisa dimatikan. Pada
  pengukuran tim (slide "Bukti Pengujian 3"), permintaan pertama setelah idle
  sekitar 1,6 detik, satu percobaan. Di Launch bisa dimatikan,
  di Scale bisa diatur dari 1 menit sampai selalu aktif.

### C. Rate limiter dipindah ke penyimpanan bersama
- Sekarang penghitung ada di memori satu proses (`app/rate_limit.py`). Di
  lingkungan serverless atau banyak instance, tiap instance punya hitungan
  sendiri sehingga batasnya longgar.
- Solusi: penghitung di penyimpanan bersama (tabel Postgres, atau layanan
  cache terkelola). Layanan baru butuh persetujuan tim.
- Perbaiki juga cara mengenali pengguna. Sekarang kuncinya `remote_addr`; di
  belakang proxy atau jaringan kampus, banyak pengguna terlihat satu IP dan
  berbagi jatah 20 login per menit.
- Alternatif di lapisan depan: Firewall platform (lihat bagian 4).

### D. Cache untuk data yang jarang berubah
- Daftar lapangan dan foto jarang berubah, tapi dibaca di tiap kunjungan
  beranda dan halaman lapangan. Cache dengan masa berlaku pendek mengurangi
  beban database.
- Usulan, belum diukur. Jadwal dan ketersediaan slot jangan di-cache lama.

### E. Skala keluar di sisi aplikasi
- `gunicorn` sudah ada di `requirements.txt`, jadi beberapa worker dan beberapa
  instance bisa dijalankan. Kalau di-deploy sebagai fungsi serverless, platform
  menambah instance otomatis saat lonjakan. Tempat deploy proyek ini belum
  diputuskan di dokumen yang kubaca; sesuaikan bagian ini.

## 3. Model bayar sesuai pemakaian (Neon)

Sumber: https://neon.com/pricing (diperbarui 1 Desember 2026).

| Komponen | Free | Launch | Scale |
|---|---|---|---|
| Biaya bulanan minimum | $0 | tidak ada | tidak ada |
| Compute | 100 CU-jam/bulan per project | $0,106 per CU-jam | $0,222 per CU-jam |
| Storage | 1 GB per project | $0,35 per GB-bulan | $0,35 per GB-bulan |
| Branch tambahan | 10 per project | $1,50 per branch-bulan | $1,50 per branch-bulan |
| Egress publik | 5 GB per project | 500 GB termasuk, lalu $0,09/GB | 500 GB termasuk, lalu $0,09/GB |
| Object Storage | 5 GB per project | $0,023 per GB-bulan | $0,023 per GB-bulan |

- Compute yang tidur tidak ditagih. Tagihan di bawah $0,50 tidak ditagih.
- Kalau kuota Free habis (CU-jam atau egress), compute di-suspend sampai
  periode berikutnya atau sampai upgrade. Data tidak dihapus.

### Contoh hitungan (dari tarif di atas, bukan tagihan nyata)

| Skenario | CU-jam/bulan | Biaya compute |
|---|---|---|
| 0,25 CU aktif terus 24 jam x 30 hari | 180 | $19,08 (Launch) |
| 1 CU aktif terus 24 jam x 30 hari | 720 | $76,32 (Launch) |
| 0,25 CU, aktif 8 jam per hari | 60 | muat di kuota Free (100 CU-jam) |

Di Free, 100 CU-jam setara sekitar 400 jam compute 0,25 CU per bulan. Itu
cukup untuk demo dan beban kecil, tapi tidak untuk beban terus-menerus.

## 4. Platform aplikasi (bila memakai Vercel)

Sumber: https://vercel.com/pricing dan dokumentasi Functions (Agustus sampai
September 2026).

| Hal | Hobby | Pro |
|---|---|---|
| Harga | $0 | $20 per bulan |
| Active CPU | 4 jam/bulan termasuk | mulai $0,128 per jam |
| Memori terprovisi | 360 GB-jam/bulan termasuk | mulai $0,0106 per GB-jam |
| Invokasi | 1 juta/bulan termasuk | $0,60 per 1 juta (lihat catatan) |
| Durasi maksimum fungsi | 300 detik | 800 detik |
| Memori maksimum | 2 GB | 4 GB |
| Rate limit di Firewall | 1 juta request/bulan termasuk, aturan kustom maksimum 3 | mulai $0,50 per 1 juta, aturan kustom maksimum 40 |

- Penskalaan: fungsi bertambah otomatis mengikuti trafik (Fluid compute).
  Batas jumlah concurrent execution per paket tidak kutemukan di dokumentasi.
- Python dan Flask didukung. Ukuran bundel maksimum Python 500 MB.
- Pro punya kredit bulanan $20 dan anggaran on-demand bawaan $200 yang bisa
  diubah. Hobby dibatasi kuota dan tidak bisa membeli tambahan, jadi uji beban
  ke Hobby bisa menghabiskan kuota Active CPU dan invokasi lebih dulu.
- Perlindungan DDoS otomatis termasuk di semua paket.

## 5. Rekomendasi bertahap

1. **Sekarang, gratis:** naikkan `DB_POOL_MAX` (mis. 20) untuk satu instance,
   tetap di `-pooler`. Pasang pengenalan IP asli di belakang proxy.
2. **Naik ke bayar sesuai pemakaian (Launch):** untuk compute lebih besar dan
   scale to zero yang bisa dimatikan agar tidak ada cold start. Biaya
   mengikuti CU-jam yang benar-benar dipakai.
3. **Banyak instance:** pindahkan rate limiter ke penyimpanan bersama dan
   hitung ulang ukuran pool per instance.
4. **Lonjakan besar:** autoscaling Neon dengan rentang lebih lebar, cache, dan
   rate limit di lapisan depan.

## 6. Ketidakpastian dan hal yang perlu dicek ulang

- **Autoscaling:** dokumentasi autoscaling menyebut selisih maks dikurangi min
  tidak boleh lebih dari 8 CU, sedangkan halaman harga menyebut ukuran maksimum
  Launch dan Scale 16 CU. Keduanya bisa benar bersamaan; batas yang berlaku
  untuk konfigurasi kita perlu dikonfirmasi di konsol Neon.
- **Invokasi Vercel Pro:** halaman harga menulis $0,60 per juta, tetapi
  halaman dokumentasi harga menulis "N/A". Pakai angka halaman harga dan
  konfirmasi di dashboard.
- **Concurrency Vercel:** angka batas tidak ditemukan.
- **Halaman harga Vercel** tidak mencantumkan tanggal pembaruan.
- Pengaruh cache (bagian 2D) dan penyimpanan bersama untuk rate limiter
  (bagian 2C) belum diukur; keduanya usulan.
- Tempat deploy final belum diketahui, jadi bagian 4 bersyarat.

## 7. Usulan isi slide

1. Masalah: hasil uji (tabel bagian 1).
2. Pool koneksi: 20 menjadi 86 RPS.
3. Autoscaling dan scale to zero Neon.
4. Rate limiter bersama dan IP asli.
5. Bayar sesuai pemakaian: tarif dan contoh hitungan.
6. Rekomendasi bertahap.
