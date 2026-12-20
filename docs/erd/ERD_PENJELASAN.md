# ERD final SportReserve: penjelasan relasi dan aturan penting

Gambar: [ERD_SportReserve.svg](ERD_SportReserve.svg). Dibuat otomatis dari skema aktual
Neon PostgreSQL oleh `buat_erd.py` (hanya membaca; jalankan ulang bila skema berubah).
Skema yang dibaca: 15 tabel, 16 relasi kunci asing. Cabang `dev-edo` sama dengan production.

## 1. Kelompok tabel

| Kelompok | Tabel | Fungsi |
|---|---|---|
| Pengguna | `users` | Akun dengan peran `admin` (Manager), `front_office`, `customer`; status akun `aktif` atau `nonaktif` |
| Lapangan | `lapangan`, `jam_operasional`, `tarif_lapangan`, `lapangan_foto`, `fasilitas`, `lapangan_fasilitas` | Data lapangan, jam buka per hari, tarif per hari dan jam, foto, fasilitas |
| Pemesanan | `reservasi`, `detail_pertandingan`, `reservasi_log` | Jadwal yang dipesan, detail kegiatan, riwayat perubahan status |
| Pembayaran | `pembayaran`, `pembayaran_log`, `pengaturan_pembayaran` | Transaksi, kejadian webhook (idempoten), pengaturan QRIS manual |
| Pendukung | `notifikasi`, `log_aktivitas` | Notifikasi pelanggan, jejak aktivitas admin dan staf |

## 2. Relasi (sisi banyak ke sisi induk)

| Tabel (banyak) | Kolom | Induk (satu) | Saat induk dihapus | Arti |
|---|---|---|---|---|
| `reservasi` | `id_user` | `users` | ditolak | Satu pengguna punya banyak reservasi |
| `reservasi` | `id_lapangan` | `lapangan` | ditolak | Satu lapangan punya banyak reservasi |
| `pembayaran` | `id_reservasi` | `reservasi` | ditolak | Satu reservasi punya riwayat pembayaran |
| `pembayaran` | `diverifikasi_oleh` | `users` | ditolak | Staf yang memverifikasi |
| `pembayaran_log` | `id_pembayaran` | `pembayaran` | ditolak | Kejadian webhook per pembayaran |
| `reservasi_log` | `id_reservasi` | `reservasi` | ditolak | Riwayat status reservasi |
| `reservasi_log` | `id_user` | `users` | SET NULL | Pelaku perubahan (kosong bila sistem) |
| `detail_pertandingan` | `id_reservasi` | `reservasi` | CASCADE | Satu detail per reservasi (UNIQUE) |
| `notifikasi` | `id_user`, `id_reservasi` | `users`, `reservasi` | CASCADE | Notifikasi ikut terhapus |
| `log_aktivitas` | `id_user` | `users` | SET NULL | Log tetap ada walau akun dihapus |
| `jam_operasional`, `tarif_lapangan`, `lapangan_foto` | `id_lapangan` | `lapangan` | CASCADE | Data turunan lapangan |
| `lapangan_fasilitas` | `id_lapangan`, `id_fasilitas` | `lapangan`, `fasilitas` | CASCADE | Relasi banyak ke banyak lapangan dan fasilitas |

Data keuangan dan riwayat (reservasi, pembayaran, log) sengaja **tidak** ikut terhapus
otomatis; penghapusan induknya ditolak database.

## 3. Aturan penting di database

| Aturan | Bentuk | Fungsi |
|---|---|---|
| **Anti-bentrok jadwal** | `EXCLUDE USING gist (id_lapangan WITH =, tsrange(tanggal+jam_mulai, tanggal+jam_selesai, '[)') WITH &&) WHERE status_reservasi IN ('ditahan','menunggu','dikonfirmasi')` (`reservasi_no_schedule_overlap`) | Dua reservasi aktif tidak bisa tumpang tindih di lapangan yang sama, bahkan bila dua pengguna menekan tombol bersamaan. Jadwal yang batal atau kedaluwarsa langsung bisa dipesan lagi |
| **Satu pembayaran aktif per reservasi** | Indeks unik parsial `idx_pembayaran_reservasi_aktif (id_reservasi) WHERE status_pembayaran IN ('menunggu','berhasil')` | Mencegah dua pembayaran aktif untuk satu reservasi |
| **Kode transaksi unik** | `UNIQUE (kode_transaksi)` | Satu kode, satu pembayaran |
| **Webhook tidak diproses dua kali** | `UNIQUE (event_reference)` pada `pembayaran_log` | Kejadian Midtrans yang sama hanya diterapkan sekali |
| **Status reservasi** | `CHECK status_reservasi IN (ditahan, menunggu, dikonfirmasi, dibatalkan, kedaluwarsa, selesai)` | Nilai di luar daftar ditolak |
| **Status pembayaran** | `CHECK status_pembayaran IN (menunggu, berhasil, gagal, kedaluwarsa)` | Sama |
| **Hold konsisten** | `CHECK` `hold_expires_at` wajib terisi bila status `ditahan`, wajib kosong bila bukan | Masa tahan 10 menit tidak bisa tertinggal |
| **Jam dan durasi masuk akal** | `CHECK jam_mulai < jam_selesai`, `durasi_jam = selisih jam`, `durasi_jam > 0`, `total_harga > 0`, `harga_per_jam > 0` | Data rusak ditolak walau aplikasi lolos |
| **Jam buka valid** | `CHECK jam_buka < jam_tutup`, `hari` 1 sampai 7, `UNIQUE (id_lapangan, hari)` | Satu aturan jam per lapangan per hari |
| **Tarif valid** | `CHECK harga_per_jam > 0`, `jam_mulai < jam_selesai`, `berlaku_sampai >= berlaku_mulai` | Tarif tumpang tindih dicegah di aplikasi (ditolak 409) |
| **Email unik, peran dan status akun terbatas** | `UNIQUE (email)`, `CHECK role`, `CHECK status_akun` | Satu akun per email |

## 4. Alur status

- Reservasi: `ditahan` (hold 10 menit) -> `menunggu` (bukti QRIS manual dikirim, menunggu verifikasi) atau langsung `dikonfirmasi` (Midtrans) -> `selesai`. Cabang akhir: `dibatalkan` (pelanggan), `kedaluwarsa` (hold habis).
- Pembayaran: `menunggu` -> `berhasil` | `gagal` (ditolak admin atau reservasi dibatalkan) | `kedaluwarsa`.

## 5. Indeks tambahan yang disiapkan (T-10)

`database/migration_indeks_log.sql` menambah indeks pada `pembayaran_log(id_pembayaran, id_log DESC)` dan
`reservasi_log(id_reservasi)`. Belum diterapkan di production (menunggu izin Acep). Gambar ERD di atas
dibuat dari skema sebelum indeks itu, dan indeks tidak mengubah relasi.
