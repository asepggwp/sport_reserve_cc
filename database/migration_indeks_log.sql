-- SportReserve: indeks untuk kunci asing tabel log (temuan T-10).
-- Aman dijalankan ulang. Coba dulu di cabang Neon, jangan langsung di production.
-- Tanpa indeks ini, pencarian log per pembayaran/reservasi membaca seluruh tabel
-- (pada 394 ribu baris log: 82-91 ms per query sinkron Midtrans).

BEGIN;

CREATE INDEX IF NOT EXISTS idx_pembayaran_log_pembayaran
    ON pembayaran_log (id_pembayaran, id_log DESC);

CREATE INDEX IF NOT EXISTS idx_reservasi_log_reservasi
    ON reservasi_log (id_reservasi);

COMMIT;
