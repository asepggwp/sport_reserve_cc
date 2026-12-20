-- SportReserve: data contoh (fiktif) untuk database baru.
-- Mengisi 2 lapangan aktif beserta jam operasional dan tarif untuk
-- 7 hari, supaya halaman /fields dan pemesanan bisa langsung dicoba.
--
-- Jalankan SETELAH database/schema.sql, lewat Neon SQL Editor atau:
--   psql "$DATABASE_URL_DIRECT" -f database/seed_demo.sql
-- Aman dijalankan ulang: lapangan dengan nama yang sama tidak diduplikasi.
-- JANGAN dijalankan di database produksi yang sudah berisi data asli.

BEGIN;

INSERT INTO lapangan (nama_lapangan, deskripsi, luas_lapangan, status)
SELECT v.nama, v.deskripsi, v.luas, 'aktif'
FROM (VALUES
    ('Lapangan Demo A', 'Lapangan vinyl indoor (data contoh).', '25 x 15 m'),
    ('Lapangan Demo B', 'Lapangan rumput sintetis (data contoh).', '30 x 18 m')
) AS v(nama, deskripsi, luas)
WHERE NOT EXISTS (
    SELECT 1 FROM lapangan l WHERE l.nama_lapangan = v.nama
);

-- Jam operasional 08.00-22.00 setiap hari (1 = Senin ... 7 = Minggu).
INSERT INTO jam_operasional (id_lapangan, hari, jam_buka, jam_tutup)
SELECT l.id_lapangan, h.hari, '08:00', '22:00'
FROM lapangan l
CROSS JOIN generate_series(1, 7) AS h(hari)
WHERE l.nama_lapangan IN ('Lapangan Demo A', 'Lapangan Demo B')
ON CONFLICT (id_lapangan, hari) DO NOTHING;

-- Tarif berlaku mulai hari ini: siang lebih murah, malam lebih mahal.
INSERT INTO tarif_lapangan (
    id_lapangan, hari, jam_mulai, jam_selesai,
    harga_per_jam, berlaku_mulai
)
SELECT l.id_lapangan, h.hari, t.mulai::time, t.selesai::time,
       t.harga, (NOW() AT TIME ZONE 'Asia/Jakarta')::date
FROM lapangan l
CROSS JOIN generate_series(1, 7) AS h(hari)
CROSS JOIN (VALUES
    ('08:00', '17:00', 100000),
    ('17:00', '22:00', 150000)
) AS t(mulai, selesai, harga)
WHERE l.nama_lapangan IN ('Lapangan Demo A', 'Lapangan Demo B')
  AND NOT EXISTS (
      SELECT 1 FROM tarif_lapangan x
      WHERE x.id_lapangan = l.id_lapangan
        AND x.hari = h.hari
        AND x.jam_mulai = t.mulai::time
  );

COMMIT;

-- Cek hasil:
-- SELECT l.nama_lapangan, COUNT(t.*) AS jumlah_tarif
-- FROM lapangan l LEFT JOIN tarif_lapangan t USING (id_lapangan)
-- GROUP BY l.nama_lapangan;
