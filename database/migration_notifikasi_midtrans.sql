-- SportReserve: notifikasi "Pembayaran terverifikasi" juga untuk pembayaran Midtrans (temuan T-15).
-- Midtrans mengubah reservasi dari 'ditahan' langsung ke 'dikonfirmasi'; fungsi lama hanya
-- menangani 'menunggu' -> 'dikonfirmasi' (verifikasi manual), sehingga lonceng pelanggan diam.
-- Hanya mengganti isi fungsi; trigger trg_notifikasi_reservasi tetap. Aman dijalankan ulang.
-- Coba dulu di cabang Neon, jangan langsung di production.

BEGIN;

CREATE OR REPLACE FUNCTION public.fn_notifikasi_reservasi()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
DECLARE
    v_kode TEXT;
BEGIN
    IF NEW.status_reservasi IS NOT DISTINCT FROM OLD.status_reservasi THEN
        RETURN NEW;
    END IF;

    SELECT kode_transaksi INTO v_kode
    FROM pembayaran
    WHERE id_reservasi = NEW.id_reservasi
    ORDER BY id_pembayaran DESC
    LIMIT 1;

    v_kode := COALESCE(v_kode, '#' || NEW.id_reservasi);

    -- 'menunggu' = verifikasi manual, 'ditahan' = Midtrans (otomatis)
    IF OLD.status_reservasi IN ('menunggu', 'ditahan')
       AND NEW.status_reservasi = 'dikonfirmasi' THEN
        INSERT INTO notifikasi (id_user, id_reservasi, jenis, judul, pesan)
        VALUES (
            NEW.id_user, NEW.id_reservasi, 'sukses',
            'Pembayaran terverifikasi',
            'Reservasi ' || v_kode || ' dikonfirmasi. E-tiket sudah bisa dibuka.'
        );

    ELSIF OLD.status_reservasi = 'menunggu'
          AND NEW.status_reservasi = 'dibatalkan' THEN
        INSERT INTO notifikasi (id_user, id_reservasi, jenis, judul, pesan)
        VALUES (
            NEW.id_user, NEW.id_reservasi, 'ditolak',
            'Pembayaran ditolak',
            'Reservasi ' || v_kode || ' dibatalkan. Buka detail untuk melihat alasannya.'
        );

    ELSIF OLD.status_reservasi = 'ditahan'
          AND NEW.status_reservasi = 'kedaluwarsa' THEN
        INSERT INTO notifikasi (id_user, id_reservasi, jenis, judul, pesan)
        VALUES (
            NEW.id_user, NEW.id_reservasi, 'info',
            'Waktu pembayaran habis',
            'Reservasi ' || v_kode || ' kedaluwarsa dan jadwalnya dilepas.'
        );
    END IF;

    RETURN NEW;
END;
$function$;

COMMIT;
