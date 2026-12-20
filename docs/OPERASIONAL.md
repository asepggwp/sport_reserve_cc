# Panduan Operasional SportReserve

Cara men-deploy, membaca log, dan memulihkan aplikasi bila terjadi masalah.
Tidak ada password atau kunci di dokumen ini: semua rahasia hanya ada di
environment variable Vercel dan `.env` lokal (tidak di-commit).

## 1. Arsitektur singkat

```
Pengguna ──HTTPS──> Vercel (Flask, index.py) ──SQL/TLS──> Neon PostgreSQL
                         │                    └─────────> Neon Object Storage (S3)
                         └──HTTPS──> Midtrans Snap (Sandbox) ──webhook──┘
GitHub asepggwp/sport_reserve_cc (branch main) ──push──> deploy otomatis Vercel
```

## 2. Deploy

| Langkah | Keterangan |
|---|---|
| Sumber kode | Repo `asepggwp/sport_reserve_cc`, branch `main` (terhubung ke project Vercel `sportreserve`) |
| Pemicu | Setiap push ke `main` membuat deployment Production baru secara otomatis |
| Entry point | `index.py` (`from run import app`); `vercel.json` menyalin `app/static` ke `public/static` |
| URL publik | https://sportreserve-taupe.vercel.app |

PR di-merge di repo upstream `zingha000/sport_reserve_cc`, tetapi Vercel
men-deploy dari fork. Setelah merge, **selalu** perbarui fork agar deploy berjalan:

```
git switch main && git pull origin main && git push fork main
```

### Environment variable wajib (Vercel → Settings → Environment Variables)

| Variabel | Fungsi |
|---|---|
| `SECRET_KEY` | Kunci sesi Flask (acak, panjang) |
| `DATABASE_URL` | Koneksi Neon ber-`-pooler`, `sslmode=require` |
| `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `S3_BUCKET` | Neon Object Storage (bukti bayar, foto, QRIS) |
| `MIDTRANS_SERVER_KEY`, `MIDTRANS_CLIENT_KEY`, `MIDTRANS_SIGNATURE_KEY` | Midtrans Snap |
| `MIDTRANS_IS_PRODUCTION` | `false` untuk Sandbox |

Daftar lengkap (tanpa nilai rahasia) ada di `.env.example`.
**Setelah menambah atau mengubah variabel, lakukan Redeploy**: nilai baru
tidak berlaku untuk deployment yang sudah berjalan.

### Checklist sebelum dan sesudah deploy

1. `pytest` lulus di lokal.
2. Migrasi SQL baru (folder `database/`) sudah dijalankan di Neon, dicoba dulu di branch Neon.
3. Setelah deploy: `GET /health` mengembalikan `{"status":"ok","database":"ok","storage":"ok"}`.
4. Coba satu alur: login, buat reservasi, lalu bayar (Sandbox).

## 2a. Kebijakan file env dan rahasia

### File mana yang boleh di-push?

| File | Di-push ke Git? | Keterangan |
|---|---|---|
| `.env.example` | **Ya** | Template: hanya nama variabel dan nilai contoh palsu |
| `.env` | **Tidak** | Rahasia lokal (database, storage, Midtrans, `SECRET_KEY`) |
| `.env.local` | **Tidak** | Hasil `vercel env pull`: berisi nilai produksi dan `VERCEL_OIDC_TOKEN` |
| `.env.cadangan`, `.env.*` lainnya | **Tidak** | Salinan cadangan tetap rahasia |
| `.vercel/` | **Tidak** | ID project/tim Vercel CLI |
| `*.pem`, `*.key` | **Tidak** | Kunci dan sertifikat |

Semua aturan di atas sudah dipasang di `.gitignore` (`.env*` diabaikan,
kecuali `!.env.example`). Cek sebelum commit:

```
git status --short                 # .env* tidak boleh muncul
git check-ignore -v .env           # harus menunjuk aturan .env* di .gitignore
git ls-files | grep -i env         # hanya boleh .env.example
```

Di komputer sendiri, batasi izin file rahasia: `chmod 600 .env .env.*`
(kecuali `.env.example`).

### Variabel mana yang rahasia?

| Variabel | Rahasia? | Tempat nilai asli |
|---|---|---|
| `SECRET_KEY` | Ya | `.env` lokal, Vercel Environment Variables |
| `DATABASE_URL`, `DATABASE_URL_DIRECT`, `TEST_DATABASE_URL` | Ya (berisi password) | `.env` lokal, Vercel (hanya `DATABASE_URL`) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Ya | `.env` lokal, Vercel |
| `MIDTRANS_SERVER_KEY`, `MIDTRANS_SIGNATURE_KEY` | Ya | `.env` lokal, Vercel |
| `MIDTRANS_CLIENT_KEY` | Tidak terlalu (dipakai di browser), tetap jangan di-commit | `.env` lokal, Vercel |
| `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `S3_BUCKET` | Tidak | Boleh contoh di `.env.example` |
| `FLASK_DEBUG`, `MIDTRANS_IS_PRODUCTION`, `DB_*`, `MAX_ACTIVE_HOLDS`, `S3_*` | Tidak | Pengaturan, boleh contoh di `.env.example` |
| `VERCEL`, `VERCEL_OIDC_TOKEN` | — / Ya | Diisi otomatis oleh Vercel, jangan ditulis manual |

Aturan dokumentasi: screenshot yang menampilkan env (file `.env`, dashboard
Vercel, Neon) **wajib memburamkan kolom nilai**; nama variabel boleh terlihat.

Riwayat Git sudah dipindai (20 Desember 2026) untuk pola password Neon,
server key Midtrans, access key AWS, private key, dan URL database
berpassword: **tidak ada temuan**. Bila suatu saat rahasia ter-commit, lakukan
langkah di bagian 4c (rotasi dulu, lalu bersihkan riwayat).

## 3. Log dan pemantauan

| Sumber | Isi | Cara membuka |
|---|---|---|
| `GET /health` | Status database dan storage (200 ok / 503 error) | Browser atau `curl` |
| Vercel → Deployments → Build Logs | Error saat build | Dashboard Vercel |
| Vercel → Logs (Runtime) | Log aplikasi (format `waktu LEVEL [modul] pesan`), termasuk traceback error 500 | Dashboard Vercel, filter level Error |
| Tabel `log_aktivitas` | Siapa melakukan apa (admin/front office) | Menu **Log Aktivitas** (manager) |
| Tabel `pembayaran_log` | Setiap notifikasi Midtrans dan order Snap (`snap:<order_id>`) | Neon SQL Editor |
| Tabel `reservasi_log` | Riwayat perubahan status reservasi | Neon SQL Editor |

Pengguna hanya melihat pesan umum ("Terjadi kesalahan pada server"). Detail
error (traceback) hanya tercatat di Runtime Logs Vercel.

## 4. Pemulihan

### a. Deploy terbaru merusak aplikasi (rollback kode)

1. Vercel → Deployments → **Instant Rollback** ke deployment sebelumnya.
   Aplikasi kembali dalam hitungan detik tanpa build ulang.
2. Perbaiki di Git: `git revert <commit-bermasalah>` lalu push ke `main`
   (di repo `asepggwp`, sumber deploy Vercel). Hindari `git push --force` ke `main`.
3. Periksa `GET /health` dan satu alur reservasi.
4. Setelah perbaikan ter-deploy, deployment terbaru otomatis menjadi
   production kembali. Jika masih dalam mode rollback, klik **Undo Rollback**.

> **Batas paket Hobby (gratis):** Instant Rollback hanya bisa ke deployment
> production **tepat sebelumnya**; deployment yang lebih lama memerlukan paket
> Pro. Untuk kembali lebih jauh, misalnya ke tag `v1.0-stabil`:
>
> ```
> git switch main && git pull origin main
> git log --oneline --merges v1.0-stabil..HEAD   # PR yang masuk setelah versi stabil
> git revert --no-edit -m 1 <merge-terbaru>      # ulangi tiap merge, dari yang terbaru
> git diff --stat v1.0-stabil HEAD               # kosong = kode sudah sama persis
> git push fork main                             # Vercel men-deploy hasil revert
> ```
>
> `-m 1` wajib karena tiap PR masuk sebagai merge commit. Prosedur ini sudah
> diuji: me-revert `996a6d3` lalu `e9b535a` menghasilkan kode identik dengan
> `v1.0-stabil`.

> Rollback kode **tidak** mengembalikan perubahan skema database. Migrasi
> yang sudah dijalankan harus dibalik dengan SQL tersendiri.

**Riwayat uji pemulihan** (20 Desember 2026): Instant Rollback dari `996a6d3`
(PR #4) ke `e9b535a` (PR #3) membuat gambar login kembali 404 (bukti versi lama
aktif), lalu Undo Rollback mengembalikannya ke 200. `/health` tetap `ok` di
setiap tahap.

### b. Data database rusak atau terhapus

1. Neon Console → Branches → **Restore** (point-in-time) ke waktu sebelum
   kejadian, atau buat branch baru dari titik waktu tersebut untuk diperiksa dulu.
2. Jika memakai branch baru, perbarui `DATABASE_URL` di Vercel lalu Redeploy.
3. Untuk database baru/kosong: jalankan `database/schema.sql`, migrasi di
   `database/*.sql`, lalu `database/seed_demo.sql` (data contoh fiktif).

### c. Kredensial bocor

1. Rotasi segera: reset password role Neon, buat ulang access key storage,
   regenerasi Server Key Midtrans, ganti `SECRET_KEY` (semua sesi login keluar).
2. Perbarui variabel di Vercel dan `.env` lokal, lalu Redeploy.
3. Jika sempat ter-commit: hapus dari riwayat repo (panduan GitHub
   "Removing sensitive data") karena rotasi tetap wajib.

## 5. Troubleshooting

| Gejala | Urutan diagnosis |
|---|---|
| Halaman tidak terbuka | URL benar? Status deployment di Vercel, Build Logs |
| HTTP 500 | Runtime Logs Vercel (traceback), environment variable, query |
| Halaman 503 "Layanan sedang sibuk" | `/health`, status compute Neon (bisa sedang *suspend*/cold start) |
| "Pembayaran otomatis belum tersedia." | `MIDTRANS_SERVER_KEY`/`MIDTRANS_CLIENT_KEY` belum diisi di Vercel, lalu Redeploy |
| Sudah bayar tetapi status tetap "menunggu" | Halaman detail mengecek Status API Midtrans tiap 4 detik; cek Notification URL Midtrans = `https://<domain>/midtrans/notification` dan isi `pembayaran_log` |
| Daftar lapangan kosong | Database belum punya lapangan aktif dengan tarif berlaku hari ini; jalankan `database/seed_demo.sql` di database lokal/latihan |
| Lambat setelah lama tidak dipakai | Cold start Vercel dan Neon (paket gratis), bukan bug aplikasi |
