# Uji Lonjakan (RPS) SportReserve

Skrip memakai pustaka standar Python saja. Tidak ada dependensi baru dan
`requirements.txt` tidak berubah.

## Aturan keamanan

- Uji hanya ke `localhost` atau branch Neon uji (mis. `dev-edo`), bukan
  production, karena paket gratis bisa terkuras.
- `uji_beban.py` menolak target selain localhost kecuali `--izinkan-remote`.
- `siapkan_akun.py` menolak jalan kalau host database tidak mengandung
  `--host-berisi`, supaya tidak sengaja menulis ke production.
- Akun uji (`loadtest-NN@loadtest.local`) dihapus lagi setelah uji.

## Cara menjalankan (PowerShell)

```powershell
# 1. Akun uji (isi password bebas lewat env, jangan di-commit)
$env:LOADTEST_PASSWORD = "isi-sendiri"
python loadtest/siapkan_akun.py buat 30 --host-berisi <potongan-host-branch>

# 2. Server uji (terminal terpisah)
python loadtest/jalankan_server.py --pool 5
python loadtest/jalankan_server.py --pool 5 --tanpa-ratelimit   # untuk skenario login/pesan

# 3. Skenario
python loadtest/uji_beban.py baca --pengguna 25 --permintaan 300
python loadtest/uji_beban.py login --pengguna 20 --permintaan 60
python loadtest/uji_beban.py pesan-sama --pengguna 30 --tanggal 2026-12-20

# 4. Bersihkan
python loadtest/siapkan_akun.py hapus --host-berisi <potongan-host-branch>
```

Setiap skenario diulang 3 putaran. "Gagal" berarti status 5xx, timeout, atau
error koneksi. Penolakan yang memang diharapkan (429 rate limit, 409 jadwal
sudah terisi) dihitung terpisah.

## Hasil (6 Desember 2026)

Lingkungan: server bawaan Flask (threaded, tanpa debug) dan alat uji di laptop
yang sama, database branch Neon `dev-edo`, DB_POOL_MAX=5 kecuali disebut lain.
Ini bukan kapasitas server produksi. Tiap baris adalah gabungan 3 putaran.

### 1. Pengunjung membuka beranda dan daftar lapangan (300 permintaan/putaran)

| Pengguna bersamaan | Pool | RPS (median) | p50 | p95 | Maks | Gagal |
|---|---|---|---|---|---|---|
| 10 | 5 | 22,1 | 0,51 s | 0,62 s | 1,15 s | 0% |
| 25 | 5 | 21,0 | 1,28 s | 2,22 s | 4,21 s | 0% |
| 50 | 5 | 20,1 | 2,50 s | **3,55 s** | **5,96 s** | 0% |
| 50 | 20 | 85,7 | 0,60 s | 1,02 s | 1,75 s | 0% |

Kapasitas halaman yang membaca database mendatar di sekitar 20 RPS pada pool 5.
Di atas itu permintaan mengantre, bukan gagal, sehingga p95 pada 50 pengguna
melewati 3 detik. Pool 20 menaikkan kapasitas sekitar 4 kali lipat.

### 2. Login bersamaan

| Kondisi | Pengguna | Hasil |
|---|---|---|
| Rate limiter hidup | 20 | Dari 180 percobaan hanya **20 (11%) lolos**, 160 ditolak 429 |
| Rate limiter mati | 10 | 10,1 RPS, p50 0,84 s, p95 1,78 s, maks 2,42 s, gagal 0% |
| Rate limiter mati | 30 | 13,0 RPS, p50 2,01 s, p95 3,63 s, maks 4,65 s, gagal 0% |

Login lambat karena hashing password memakai CPU. Batas login per IP adalah
20 per menit.

### 3. Banyak pengguna memesan jadwal yang sama (30 pengguna, 3 putaran)

| Putaran | Berhasil (201) | Ditolak (409) | Gagal (5xx) | p95 |
|---|---|---|---|---|
| 1 | 1 | 29 | 0 | 3,20 s |
| 2 | 1 | 29 | 0 | 3,75 s |
| 3 | 1 | 29 | 0 | 1,93 s |

Tepat satu pesanan per jadwal pada setiap putaran, tanpa pesanan ganda. Hasil
ini dicek langsung di database setelah uji: tidak ada reservasi aktif yang
bentrok.

## Temuan

1. **Pool koneksi database adalah penghambat utama** untuk halaman yang
   membaca database (butuh sekitar 0,2 detik per permintaan). Naik dari pool 5
   ke 20 menaikkan kapasitas dari sekitar 20 ke sekitar 86 RPS.
2. **Rate limiter ada di memori satu proses** (`app/rate_limit.py`). Di
   lingkungan serverless atau banyak instance, tiap instance punya hitungan
   sendiri, sehingga batasnya tidak berlaku serempak. Untuk lebih dari satu
   instance, penghitung perlu dipindah ke penyimpanan bersama.
3. **Rate limiter menghitung per alamat IP** (`request.remote_addr`). Semua
   pengguna di balik satu IP (jaringan kampus, NAT, atau proxy tanpa
   penerusan IP asli) berbagi jatah 20 login per menit. Dalam uji ini, dari
   satu IP hanya 20 dari 180 login yang lolos.
4. **Integritas jadwal terjaga di bawah beban.** Constraint anti-bentrok di
   database menjamin satu pemenang tanpa pesanan ganda, walau 30 permintaan
   datang bersamaan.

## Batasan uji ini

- Server dan alat uji berbagi satu laptop, jadi angka dibatasi CPU laptop.
- Server bawaan Flask, bukan server produksi (mis. gunicorn).
- Beban per tingkat kecil (300 permintaan, 3 putaran) dan durasi singkat.
- Cold start Neon tidak diukur di sini.
- Skenario "banyak orang memesan jadwal berbeda" belum ada.
