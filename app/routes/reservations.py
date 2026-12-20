from app.rate_limit import rate_limit, by_user
from datetime import date, time, datetime, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal
import secrets
from psycopg.types.json import Json

from flask import (
    Blueprint,
    render_template,
    request,
    jsonify,
    session,
    redirect,
    url_for,
    abort,
    current_app
)
from psycopg.errors import ExclusionViolation

from app import storage
from app.database import get_db_connection
from app.routes.fields import get_fields
from app.utils import json_body, login_required, login_required_page, sesi_valid

WIB = ZoneInfo("Asia/Jakarta")


def _sekarang_wib():
    """Waktu sekarang di WIB tanpa info zona, sebagai pembanding jadwal lapangan.

    Server (Vercel) berjalan di UTC; jadwal disimpan sebagai jam dinding WIB.
    """
    return datetime.now(WIB).replace(tzinfo=None)


reservations_bp = Blueprint(
    "reservations", __name__, url_prefix="/reservations"
)

# Masa bayar setelah metode dipilih. Juga menjadi expiry Snap Midtrans:
# terlalu pendek (mis. 2 menit) membuat QR/VA hangus sebelum dibayar.
HOLD_MINUTES = 10
CONFIRM_WINDOW_HOURS = 2
# Kunci slot saat diklik di halaman booking, sebelum masuk pembayaran.
SELECTION_HOLD_MINUTES = 10


def _parse_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _parse_time(value):
    try:
        return time.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _minutes(value):
    return value.hour * 60 + value.minute


def _expire_holds(cur):
    """Kedaluwarsakan hold yang habis, beserta pembayaran 'menunggu'-nya,
    dan catat ke reservasi_log.

    Reservasi yang masih 'menunggu' konfirmasi admin melewati
    CONFIRM_WINDOW_HOURS sejak dibuat juga ikut kedaluwarsa, supaya tidak
    menggantung melewati hari.
    """
    cur.execute("""
        WITH expired AS (
            UPDATE reservasi
            SET status_reservasi = 'kedaluwarsa',
                hold_expires_at = NULL
            WHERE status_reservasi = 'ditahan'
              AND hold_expires_at <= NOW()
            RETURNING id_reservasi
        ),
        expired_payments AS (
            UPDATE pembayaran
            SET status_pembayaran = 'kedaluwarsa'
            WHERE status_pembayaran = 'menunggu'
              AND id_reservasi IN (SELECT id_reservasi FROM expired)
            RETURNING id_pembayaran
        ),
        unconfirmed AS (
            UPDATE reservasi
            SET status_reservasi = 'kedaluwarsa',
                hold_expires_at = NULL
            WHERE status_reservasi = 'menunggu'
              AND dibuat_pada <= NOW() - make_interval(hours => %s)
            RETURNING id_reservasi
        ),
        unconfirmed_payments AS (
            UPDATE pembayaran
            SET status_pembayaran = 'kedaluwarsa'
            WHERE status_pembayaran = 'menunggu'
              AND id_reservasi IN (SELECT id_reservasi FROM unconfirmed)
            RETURNING id_pembayaran
        )
        INSERT INTO reservasi_log (
            id_reservasi,
            id_user,
            status_sebelumnya,
            status_sesudahnya,
            keterangan
        )
        SELECT
            id_reservasi,
            NULL::bigint,
            'ditahan',
            'kedaluwarsa',
            'Batas waktu penahanan jadwal habis.'
        FROM expired
        UNION ALL
        SELECT
            id_reservasi,
            NULL::bigint,
            'menunggu',
            'kedaluwarsa',
            'Batas waktu konfirmasi admin habis.'
        FROM unconfirmed;
    """, (CONFIRM_WINDOW_HOURS,))


def _find_field(field_id):
    return next(
        (item for item in get_fields() if item["id"] == field_id),
        None
    )


def _get_tariff(cur, field_id, tanggal, start_time, end_time):
    cur.execute("""
        SELECT harga_per_jam
        FROM tarif_lapangan
        WHERE id_lapangan = %s
          AND hari = %s
          AND jam_mulai <= %s
          AND jam_selesai >= %s
          AND berlaku_mulai <= %s
          AND (berlaku_sampai IS NULL OR berlaku_sampai >= %s)
        ORDER BY id_tarif DESC
        LIMIT 1;
    """, (
        field_id,
        tanggal.isoweekday(),
        start_time,
        end_time,
        tanggal,
        tanggal
    ))

    return cur.fetchone()


@reservations_bp.route("/create/<int:field_id>")
def create_reservation(field_id):
    if not sesi_valid():
        return redirect(url_for("auth.login_page"))

    field = _find_field(field_id)

    if field is None:
        abort(404)

    return render_template(
        "reservations/create.html",
        field=field,
        customer_name=session.get("nama", "")
    )


@reservations_bp.route("/availability/<int:field_id>")
@login_required
def check_availability(field_id):
    tanggal = _parse_date(request.args.get("date"))

    if tanggal is None:
        return jsonify({
            "success": False,
            "message": "Tanggal tidak valid."
        }), 400

    if tanggal < _sekarang_wib().date():
        return jsonify({
            "success": False,
            "message": "Tanggal sudah lewat."
        }), 400

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(
                "SELECT status FROM lapangan WHERE id_lapangan = %s;",
                (field_id,)
            )

            field = cur.fetchone()

            if field is None:
                return jsonify({
                    "success": False,
                    "message": "Lapangan tidak ditemukan."
                }), 404

            if field["status"] != "aktif":
                return jsonify({
                    "success": True,
                    "is_open": False,
                    "message": "Lapangan sedang tidak tersedia.",
                    "operational": None,
                    "reservations": []
                }), 200

            cur.execute("""
                SELECT jam_buka, jam_tutup
                FROM jam_operasional
                WHERE id_lapangan = %s
                  AND hari = %s
                  AND status = TRUE
                ORDER BY id_operasional
                LIMIT 1;
            """, (field_id, tanggal.isoweekday()))

            operational = cur.fetchone()

            if operational is None:
                return jsonify({
                    "success": True,
                    "is_open": False,
                    "message": "Lapangan tutup pada tanggal tersebut.",
                    "operational": None,
                    "reservations": []
                }), 200

            cur.execute("""
                SELECT jam_mulai, jam_selesai
                FROM reservasi
                WHERE id_lapangan = %s
                  AND tanggal = %s
                  AND (
                      status_reservasi IN ('menunggu', 'dikonfirmasi')
                      OR (
                          status_reservasi = 'ditahan'
                          AND hold_expires_at > NOW()
                      )
                  )
                ORDER BY jam_mulai;
            """, (field_id, tanggal))

            reservations = cur.fetchall()

    return jsonify({
        "success": True,
        "is_open": True,
        "message": "",
        "operational": {
            "open": operational["jam_buka"].strftime("%H:%M"),
            "close": operational["jam_tutup"].strftime("%H:%M")
        },
        "reservations": [
            {
                "start": item["jam_mulai"].strftime("%H:%M"),
                "end": item["jam_selesai"].strftime("%H:%M")
            }
            for item in reservations
        ]
    }), 200


# Channel pembayaran otomatis (Midtrans Snap), tidak disimpan di
# pengaturan_pembayaran. Nilai lain tetap divalidasi ke tabel.
MIDTRANS_CHANNELS = {
    "MIDTRANS_QRIS": "QRIS (Midtrans)",
    "MIDTRANS_BCA_VA": "BCA Virtual Account (Midtrans)",
}

SQL_CONFIRM_METHOD = """
    SELECT id_pengaturan, nama_ewallet, nama_pemilik, nomor_akun
    FROM pengaturan_pembayaran
    WHERE status_aktif = TRUE
      AND LOWER(nama_ewallet) = LOWER(%s)
    ORDER BY id_pengaturan
    LIMIT 1;
"""

SQL_IDEMPOTENT_HOLD = """
    SELECT
        r.id_reservasi,
        r.hold_expires_at,
        r.total_harga,
        l.nama_lapangan,
        p.kode_transaksi,
        p.channel_pembayaran,
        p.jumlah_pembayaran,
        pm.id_pengaturan,
        pm.nama_ewallet,
        pm.nama_pemilik,
        pm.nomor_akun
    FROM reservasi r
    JOIN lapangan l ON l.id_lapangan = r.id_lapangan
    LEFT JOIN LATERAL (
        SELECT kode_transaksi, channel_pembayaran, jumlah_pembayaran
        FROM pembayaran
        WHERE id_reservasi = r.id_reservasi
        ORDER BY id_pembayaran DESC
        LIMIT 1
    ) p ON TRUE
    LEFT JOIN LATERAL (
        SELECT id_pengaturan, nama_ewallet, nama_pemilik, nomor_akun
        FROM pengaturan_pembayaran
        WHERE status_aktif = TRUE
          AND LOWER(nama_ewallet) = LOWER(p.channel_pembayaran)
        ORDER BY id_pengaturan
        LIMIT 1
    ) pm ON TRUE
    WHERE r.id_user = %s
      AND r.id_lapangan = %s
      AND r.tanggal = %s
      AND r.jam_mulai = %s
      AND r.jam_selesai = %s
      AND r.status_reservasi = 'ditahan'
      AND r.hold_expires_at > NOW()
    ORDER BY r.id_reservasi DESC
    LIMIT 1;
"""


def _method_payload(method_id, ewallet, pemilik, nomor):
    return {
        "id": method_id,
        "ewallet": ewallet,
        "pemilik": pemilik,
        "nomor": nomor,
        "qr_url": (
            url_for("payments.qr_image", method_id=method_id)
            if method_id is not None else None
        )
    }



@reservations_bp.route("/hold", methods=["POST"])
@login_required
def hold_slot():
    """Kunci slot begitu diklik di halaman booking.

    Membuat reservasi 'ditahan' tanpa pembayaran; dikonversi menjadi
    reservasi pembayaran saat konfirmasi, atau kedaluwarsa/dibatalkan
    jika pengguna pergi sebelum selesai.
    """
    data = request.get_json(silent=True) or {}

    field_id = data.get("field_id")
    tanggal = _parse_date(data.get("date"))
    start_time = _parse_time(data.get("start_time"))
    end_time = _parse_time(data.get("end_time"))

    try:
        duration = Decimal(str(data.get("duration")))
    except (ArithmeticError, ValueError):
        duration = None

    if (
        not field_id
        or tanggal is None
        or start_time is None
        or end_time is None
        or duration is None
        or duration <= 0
        or _minutes(end_time) - _minutes(start_time) != int(duration * 60)
    ):
        return jsonify({
            "success": False,
            "message": "Data jadwal tidak lengkap."
        }), 400

    if datetime.combine(tanggal, start_time) <= datetime.now():
        return jsonify({
            "success": False,
            "message": "Jadwal yang dipilih sudah lewat."
        }), 400

    user_id = session["user_id"]
    max_holds = int(current_app.config.get("MAX_ACTIVE_HOLDS", 2))

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT pg_advisory_xact_lock(%s);",
                    (user_id,)
                )

                _expire_holds(cur)

                cur.execute(SQL_IDEMPOTENT_HOLD, (
                    user_id,
                    field_id,
                    tanggal,
                    start_time,
                    end_time
                ))
                existing = cur.fetchone()

                if existing is not None:
                    return jsonify({
                        "success": True,
                        "reservation": {
                            "id": existing["id_reservasi"],
                            "hold_expires_at": (
                                existing["hold_expires_at"].isoformat()
                            ),
                        },
                    }), 200

                cur.execute("""
                    SELECT COUNT(*) AS jumlah
                    FROM reservasi
                    WHERE id_user = %s
                      AND status_reservasi = 'ditahan'
                      AND hold_expires_at > NOW();
                """, (user_id,))

                if cur.fetchone()["jumlah"] >= max_holds:
                    return jsonify({
                        "success": False,
                        "message": (
                            "Selesaikan atau tunggu pembayaran reservasi "
                            "sebelumnya. Maksimal {} jadwal ditahan."
                        ).format(max_holds)
                    }), 409

                cur.execute("""
                    SELECT status FROM lapangan WHERE id_lapangan = %s;
                """, (field_id,))
                field = cur.fetchone()

                if field is None:
                    return jsonify({
                        "success": False,
                        "message": "Lapangan tidak ditemukan."
                    }), 404

                if field["status"] != "aktif":
                    return jsonify({
                        "success": False,
                        "message": "Lapangan sedang tidak tersedia."
                    }), 409

                cur.execute("""
                    SELECT jam_buka, jam_tutup, status
                    FROM jam_operasional
                    WHERE id_lapangan = %s
                      AND hari = %s;
                """, (field_id, tanggal.isoweekday()))
                operational = cur.fetchone()

                if operational is None or not operational["status"]:
                    return jsonify({
                        "success": False,
                        "message": "Lapangan tutup pada hari tersebut."
                    }), 409

                if (
                    start_time < operational["jam_buka"]
                    or end_time > operational["jam_tutup"]
                ):
                    return jsonify({
                        "success": False,
                        "message": "Jadwal di luar jam operasional."
                    }), 409

                tariff = _get_tariff(
                    cur, field_id, tanggal, start_time, end_time
                )

                if tariff is None:
                    return jsonify({
                        "success": False,
                        "message": (
                            "Tarif lapangan untuk jadwal tersebut "
                            "belum tersedia."
                        )
                    }), 409

                price = Decimal(tariff["harga_per_jam"])
                total = price * duration

                cur.execute("""
                    INSERT INTO reservasi (
                        id_user,
                        id_lapangan,
                        tanggal,
                        jam_mulai,
                        jam_selesai,
                        durasi_jam,
                        harga_per_jam,
                        total_harga,
                        status_reservasi,
                        hold_expires_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, 'ditahan',
                        NOW() + (%s * INTERVAL '1 minute')
                    )
                    RETURNING id_reservasi, hold_expires_at;
                """, (
                    user_id,
                    field_id,
                    tanggal,
                    start_time,
                    end_time,
                    duration,
                    price,
                    total,
                    SELECTION_HOLD_MINUTES
                ))
                reservation = cur.fetchone()

                cur.execute("""
                    INSERT INTO reservasi_log (
                        id_reservasi,
                        id_user,
                        status_sebelumnya,
                        status_sesudahnya,
                        keterangan
                    )
                    VALUES (%s, %s, NULL, 'ditahan', %s);
                """, (
                    reservation["id_reservasi"],
                    user_id,
                    "Jadwal dipilih dan ditahan sementara di halaman booking."
                ))
    except ExclusionViolation:
        return jsonify({
            "success": False,
            "message": "Jadwal tersebut baru saja dipesan. Pilih waktu lain."
        }), 409

    return jsonify({
        "success": True,
        "reservation": {
            "id": reservation["id_reservasi"],
            "hold_expires_at": reservation["hold_expires_at"].isoformat()
        },
    }), 200


@reservations_bp.route("/hold/release", methods=["POST"])
@login_required
def release_slot_hold():
    """Lepas kunci slot pilihan yang belum menjadi pembayaran."""
    data = request.get_json(silent=True) or {}
    reservation_id = data.get("reservation_id") or data.get("id")
    user_id = session["user_id"]

    if not reservation_id:
        return jsonify({"success": False, "message": "ID kunci tidak ada."}), 400

    released = False

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute("""
                UPDATE reservasi
                SET status_reservasi = 'dibatalkan',
                    hold_expires_at = NULL
                WHERE id_reservasi = %s
                  AND id_user = %s
                  AND status_reservasi = 'ditahan'
                  AND NOT EXISTS (
                      SELECT 1 FROM pembayaran WHERE id_reservasi = %s
                  )
                RETURNING id_reservasi;
            """, (reservation_id, user_id, reservation_id))
            released = cur.fetchone() is not None

            if released:
                cur.execute("""
                    INSERT INTO reservasi_log (
                        id_reservasi,
                        id_user,
                        status_sebelumnya,
                        status_sesudahnya,
                        keterangan
                    )
                    VALUES (%s, %s, 'ditahan', 'dibatalkan', %s);
                """, (
                    reservation_id,
                    user_id,
                    "Kunci pilihan jadwal dilepas pengguna."
                ))

    return jsonify({"success": True, "released": released}), 200


@reservations_bp.route("/confirm", methods=["POST"])
@rate_limit(
    "reservasi-konfirmasi", limit=10, window=60, key=by_user,
    message="Terlalu banyak permintaan reservasi. Tunggu sebentar lalu coba lagi.",
)
@login_required
def confirm_reservation():
    data = json_body()

    # Metode pembayaran wajib dipilih di langkah konfirmasi.
    channel_input = str(data.get("channel") or "").strip()

    if not channel_input:
        return jsonify({
            "success": False,
            "message": "Pilih metode pembayaran terlebih dahulu."
        }), 400

    try:
        field_id = int(data.get("field_id"))
    except (TypeError, ValueError):
        field_id = None

    if field_id is not None and not 0 < field_id < 2**31:
        field_id = None

    tanggal = _parse_date(data.get("date"))
    start_time = _parse_time(data.get("start_time"))
    end_time = _parse_time(data.get("end_time"))

    try:
        duration = Decimal(str(data.get("duration")))
    except (ArithmeticError, ValueError):
        duration = None

    # "NaN", "Infinity", dan angka raksasa dianggap tidak valid.
    if duration is not None and not (duration.is_finite() and duration <= 24):
        duration = None

    if (
        not field_id
        or tanggal is None
        or start_time is None
        or end_time is None
        or duration is None
    ):
        return jsonify({
            "success": False,
            "message": "Data reservasi tidak lengkap."
        }), 400

    if duration <= 0:
        return jsonify({
            "success": False,
            "message": "Durasi tidak valid."
        }), 400

    if _minutes(end_time) - _minutes(start_time) != int(duration * 60):
        return jsonify({
            "success": False,
            "message": "Rentang waktu tidak sesuai dengan durasi."
        }), 400

    start_at = datetime.combine(tanggal, start_time)

    if start_at <= _sekarang_wib():
        return jsonify({
            "success": False,
            "message": "Jadwal yang dipilih sudah lewat."
        }), 400

    user_id = session["user_id"]
    max_holds = int(current_app.config.get("MAX_ACTIVE_HOLDS", 2))

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Kunci level transaksi: aman untuk PgBouncer transaction mode.
                cur.execute(
                    "SELECT pg_advisory_xact_lock(%s);",
                    (user_id,)
                )

                _expire_holds(cur)

                cur.execute(SQL_IDEMPOTENT_HOLD, (
                    user_id,
                    field_id,
                    tanggal,
                    start_time,
                    end_time
                ))

                existing = cur.fetchone()

                if existing is not None:
                    if existing["kode_transaksi"] is None:
                        # Kunci pilihan dari klik slot: baru sekarang dibuatkan
                        # pembayaran dengan metode yang dipilih di konfirmasi,
                        # dan masa tahan pembayaran dimulai ulang dari sini.
                        midtrans_ch = channel_input.upper()
                        if midtrans_ch in MIDTRANS_CHANNELS:
                            method = {
                                "id_pengaturan": None,
                                "nama_ewallet": midtrans_ch,
                                "nama_pemilik": MIDTRANS_CHANNELS[midtrans_ch],
                                "nomor_akun": None,
                            }
                        else:
                            cur.execute(SQL_CONFIRM_METHOD, (channel_input,))
                            method = cur.fetchone()

                        if method is None:
                            return jsonify({
                                "success": False,
                                "message": (
                                    "Metode pembayaran tidak tersedia. "
                                    "Pilih metode lain."
                                )
                            }), 400

                        transaction_code = "RSV-{}-{}".format(
                            tanggal.strftime("%Y%m%d"),
                            secrets.token_hex(3).upper()
                        )

                        cur.execute("""
                            INSERT INTO pembayaran (
                                id_reservasi,
                                kode_transaksi,
                                metode_pembayaran,
                                channel_pembayaran,
                                jumlah_pembayaran,
                                status_pembayaran
                            )
                            VALUES (%s, %s, 'QRIS', %s, %s, 'menunggu');
                        """, (
                            existing["id_reservasi"],
                            transaction_code,
                            method["nama_ewallet"],
                            existing["total_harga"]
                        ))

                        cur.execute("""
                            UPDATE reservasi
                            SET hold_expires_at = NOW()
                                + (%s * INTERVAL '1 minute')
                            WHERE id_reservasi = %s
                            RETURNING hold_expires_at;
                        """, (
                            HOLD_MINUTES,
                            existing["id_reservasi"]
                        ))
                        existing["hold_expires_at"] = (
                            cur.fetchone()["hold_expires_at"]
                        )
                        existing["kode_transaksi"] = transaction_code
                        existing["channel_pembayaran"] = (
                            method["nama_ewallet"]
                        )
                        existing["jumlah_pembayaran"] = (
                            existing["total_harga"]
                        )

                        method_payload = _method_payload(
                            method["id_pengaturan"],
                            method["nama_ewallet"],
                            method["nama_pemilik"],
                            method["nomor_akun"]
                        )
                    else:
                        method_payload = _method_payload(
                            existing["id_pengaturan"],
                            existing["nama_ewallet"]
                            or existing["channel_pembayaran"],
                            existing["nama_pemilik"],
                            existing["nomor_akun"]
                        )

                    return jsonify({
                        "success": True,
                        "idempotent": True,
                        "message": (
                            "Reservasi berhasil ditahan selama "
                            f"{HOLD_MINUTES} menit."
                        ),
                        "reservation": {
                            "id": existing["id_reservasi"],
                            "field": existing["nama_lapangan"],
                            "date": tanggal.isoformat(),
                            "start_time": start_time.strftime("%H:%M"),
                            "end_time": end_time.strftime("%H:%M"),
                            "hold_expires_at": (
                                existing["hold_expires_at"].isoformat()
                            )
                        },
                        "payment": {
                            "transaction_code": existing["kode_transaksi"],
                            "amount": float(
                                existing["jumlah_pembayaran"]
                                or existing["total_harga"]
                            ),
                            "channel": (
                                existing["channel_pembayaran"]
                                or existing["nama_ewallet"]
                            ),
                            "method": method_payload
                        }
                    }), 200

                cur.execute("""
                    SELECT COUNT(*) AS jumlah
                    FROM reservasi
                    WHERE id_user = %s
                      AND status_reservasi = 'ditahan'
                      AND hold_expires_at > NOW();
                """, (user_id,))

                active_holds = cur.fetchone()["jumlah"]

                if active_holds >= max_holds:
                    return jsonify({
                        "success": False,
                        "message": (
                            "Selesaikan atau tunggu pembayaran reservasi "
                            "sebelumnya. Maksimal {} jadwal ditahan."
                        ).format(max_holds)
                    }), 409

                midtrans_ch = channel_input.upper()
                if midtrans_ch in MIDTRANS_CHANNELS:
                    method = {
                        "id_pengaturan": None,
                        "nama_ewallet": midtrans_ch,
                        "nama_pemilik": MIDTRANS_CHANNELS[midtrans_ch],
                        "nomor_akun": None,
                    }
                else:
                    cur.execute(SQL_CONFIRM_METHOD, (channel_input,))
                    method = cur.fetchone()

                if method is None:
                    return jsonify({
                        "success": False,
                        "message": (
                            "Metode pembayaran tidak tersedia. "
                            "Pilih metode lain."
                        )
                    }), 400

                cur.execute("""
                    SELECT status, nama_lapangan
                    FROM lapangan
                    WHERE id_lapangan = %s
                    FOR SHARE;
                """, (field_id,))

                field = cur.fetchone()

                if field is None:
                    return jsonify({
                        "success": False,
                        "message": "Lapangan tidak ditemukan."
                    }), 404

                if field["status"] != "aktif":
                    return jsonify({
                        "success": False,
                        "message": "Lapangan sedang tidak tersedia."
                    }), 409

                cur.execute("""
                    SELECT jam_buka, jam_tutup, status
                    FROM jam_operasional
                    WHERE id_lapangan = %s
                      AND hari = %s;
                """, (field_id, tanggal.isoweekday()))

                operational = cur.fetchone()

                if operational is None or not operational["status"]:
                    return jsonify({
                        "success": False,
                        "message": "Lapangan tutup pada hari tersebut."
                    }), 409

                if (
                    start_time < operational["jam_buka"]
                    or end_time > operational["jam_tutup"]
                ):
                    return jsonify({
                        "success": False,
                        "message": "Jadwal di luar jam operasional."
                    }), 409

                tariff = _get_tariff(
                    cur,
                    field_id,
                    tanggal,
                    start_time,
                    end_time
                )

                if tariff is None:
                    return jsonify({
                        "success": False,
                        "message": (
                            "Tarif lapangan untuk jadwal tersebut "
                            "belum tersedia."
                        )
                    }), 409

                price = Decimal(tariff["harga_per_jam"])
                total = price * duration

                cur.execute("""
                    INSERT INTO reservasi (
                        id_user,
                        id_lapangan,
                        tanggal,
                        jam_mulai,
                        jam_selesai,
                        durasi_jam,
                        harga_per_jam,
                        total_harga,
                        status_reservasi,
                        hold_expires_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, 'ditahan',
                        NOW() + (%s * INTERVAL '1 minute')
                    )
                    RETURNING id_reservasi, hold_expires_at;
                """, (
                    user_id,
                    field_id,
                    tanggal,
                    start_time,
                    end_time,
                    duration,
                    price,
                    total,
                    HOLD_MINUTES
                ))

                reservation = cur.fetchone()

                transaction_code = "RSV-{}-{}".format(
                    tanggal.strftime("%Y%m%d"),
                    secrets.token_hex(3).upper()
                )

                cur.execute("""
                    INSERT INTO pembayaran (
                        id_reservasi,
                        kode_transaksi,
                        metode_pembayaran,
                        channel_pembayaran,
                        jumlah_pembayaran,
                        status_pembayaran
                    )
                    VALUES (%s, %s, 'QRIS', %s, %s, 'menunggu')
                    RETURNING kode_transaksi;
                """, (
                    reservation["id_reservasi"],
                    transaction_code,
                    method["nama_ewallet"],
                    total
                ))

                payment = cur.fetchone()

                cur.execute("""
                    INSERT INTO reservasi_log (
                        id_reservasi,
                        id_user,
                        status_sebelumnya,
                        status_sesudahnya,
                        keterangan
                    )
                    VALUES (%s, %s, NULL, 'ditahan', %s);
                """, (
                    reservation["id_reservasi"],
                    user_id,
                    "Reservasi dibuat melalui halaman booking."
                ))

    except ExclusionViolation:
        return jsonify({
            "success": False,
            "message": "Jadwal tersebut sudah dipesan. Pilih waktu lain."
        }), 409

    return jsonify({
        "success": True,
        "message": f"Reservasi berhasil ditahan selama {HOLD_MINUTES} menit.",
        "reservation": {
            "id": reservation["id_reservasi"],
            "field": field["nama_lapangan"],
            "date": tanggal.isoformat(),
            "start_time": start_time.strftime("%H:%M"),
            "end_time": end_time.strftime("%H:%M"),
            "hold_expires_at": reservation["hold_expires_at"].isoformat()
        },
        "payment": {
            "transaction_code": payment["kode_transaksi"],
            "amount": float(total),
            "channel": method["nama_ewallet"],
            "method": _method_payload(
                method["id_pengaturan"],
                method["nama_ewallet"],
                method["nama_pemilik"],
                method["nomor_akun"]
            )
        }
    }), 201

# ======================================================================
# LANGKAH 1: BUKTI PEMBAYARAN, RIWAYAT, DAN DETAIL RESERVASI
# ======================================================================

STATUS_RESERVASI_LABEL = {
    "ditahan": "Menunggu pembayaran",
    "menunggu": "Menunggu verifikasi",
    "dikonfirmasi": "Dikonfirmasi",
    "dibatalkan": "Dibatalkan",
    "kedaluwarsa": "Kedaluwarsa",
    "selesai": "Selesai",
}

STATUS_PEMBAYARAN_LABEL = {
    "berhasil": "Terverifikasi",
    "gagal": "Ditolak",
    "kedaluwarsa": "Kedaluwarsa",
}

_RESERVATION_SELECT = """
    SELECT
        r.id_reservasi,
        l.nama_lapangan,
        r.tanggal,
        r.jam_mulai,
        r.jam_selesai,
        r.durasi_jam,
        r.harga_per_jam,
        r.total_harga,
        r.status_reservasi,
        CASE
            WHEN r.hold_expires_at IS NULL THEN NULL
            ELSE GREATEST(
                0,
                EXTRACT(EPOCH FROM (r.hold_expires_at - NOW()))::int
            )
        END AS sisa_detik,
        p.kode_transaksi,
        p.status_pembayaran,
        p.bukti_object_key,
        p.catatan_admin,
        p.channel_pembayaran,
        p.diverifikasi_pada AT TIME ZONE 'Asia/Jakarta' AS diverifikasi_wib
    FROM reservasi r
    JOIN lapangan l ON l.id_lapangan = r.id_lapangan
    LEFT JOIN LATERAL (
        SELECT kode_transaksi, status_pembayaran,
               bukti_object_key, catatan_admin,
               channel_pembayaran, diverifikasi_pada
        FROM pembayaran
        WHERE id_reservasi = r.id_reservasi
        ORDER BY id_pembayaran DESC
        LIMIT 1
    ) p ON TRUE
"""


@reservations_bp.app_template_filter("rupiah")
def rupiah(value):
    return "Rp" + "{:,.0f}".format(value or 0).replace(",", ".")


@reservations_bp.app_errorhandler(413)
def file_too_large(error):
    return jsonify({
        "success": False,
        "message": "Ukuran file melebihi batas 5 MB."
    }), 413


def _decorate(row):
    """Tambahkan label dan kelas CSS status untuk template."""
    item = dict(row)

    status = item["status_reservasi"]
    payment_status = item["status_pembayaran"]
    has_proof = bool(item["bukti_object_key"])

    item["has_proof"] = has_proof
    item["label_reservasi"] = STATUS_RESERVASI_LABEL.get(status, status)

    # Pembayaran lewat Midtrans tidak memakai bukti transfer.
    channel = item.get("channel_pembayaran") or ""
    metode = (item.get("metode_pembayaran") or "").upper()
    item["is_midtrans"] = (
        channel.upper().startswith("MIDTRANS_") or metode == "MIDTRANS"
    )
    if channel.upper().startswith("MIDTRANS_"):
        channel = channel[len("MIDTRANS_"):]
    item["midtrans_channel"] = (
        channel.replace("_", " ") or "Midtrans"
    ) if item["is_midtrans"] else ""

    if payment_status is None:
        item["label_pembayaran"] = "-"
        item["kelas_pembayaran"] = ""
    elif payment_status == "menunggu":
        # Pada tahap ini 'menunggu' berarti belum dibayar atau
        # bukti sudah dikirim dan menunggu verifikasi admin.
        if has_proof:
            item["label_pembayaran"] = "Menunggu verifikasi"
            item["kelas_pembayaran"] = "menunggu"
        else:
            item["label_pembayaran"] = "Belum dibayar"
            item["kelas_pembayaran"] = "ditahan"
    else:
        item["label_pembayaran"] = STATUS_PEMBAYARAN_LABEL.get(
            payment_status, payment_status
        )
        item["kelas_pembayaran"] = payment_status

        # Pelanggan yang membatalkan sendiri bukan "ditolak" oleh admin.
        if payment_status == "gagal" and status == "dibatalkan":
            item["label_pembayaran"] = "Dibatalkan"

    return item


@reservations_bp.route("/")
@login_required_page
def list_reservations():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(
                _RESERVATION_SELECT
                + " WHERE r.id_user = %s"
                + " ORDER BY r.dibuat_pada DESC;",
                (session["user_id"],)
            )

            rows = cur.fetchall()

    return render_template(
        "reservations/index.html",
        reservations=[_decorate(row) for row in rows]
    )


@reservations_bp.route("/<int:reservation_id>")
@login_required_page
def reservation_detail(reservation_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(
                _RESERVATION_SELECT
                + " WHERE r.id_reservasi = %s AND r.id_user = %s;",
                (reservation_id, session["user_id"])
            )

            row = cur.fetchone()

    if row is None:
        abort(404)

    return render_template(
        "reservations/detail.html",
        reservation=_decorate(row)
    )


SQL_ACTIVE_CHANNEL = """
    SELECT nama_ewallet
    FROM pengaturan_pembayaran
    WHERE status_aktif = TRUE
      AND LOWER(nama_ewallet) = LOWER(%s)
    ORDER BY id_pengaturan
    LIMIT 1;
"""

SQL_LOCK_OWN_RESERVATION = """
    SELECT status_reservasi
    FROM reservasi
    WHERE id_reservasi = %s
      AND id_user = %s
    FOR UPDATE;
"""

SQL_CANCEL_RESERVATION = """
    UPDATE reservasi
    SET status_reservasi = 'dibatalkan',
        hold_expires_at = NULL
    WHERE id_reservasi = %s;
"""

SQL_LOCK_OPEN_PAYMENT = """
    SELECT id_pembayaran
    FROM pembayaran
    WHERE id_reservasi = %s
      AND status_pembayaran = 'menunggu'
    ORDER BY id_pembayaran DESC
    LIMIT 1
    FOR UPDATE;
"""

CANCELLABLE_STATUSES = ("ditahan", "menunggu")


@reservations_bp.route("/<int:reservation_id>/cancel", methods=["POST"])
@rate_limit(
    "batal-reservasi", limit=10, window=60, key=by_user,
    message="Terlalu banyak permintaan pembatalan. Tunggu 1 menit lalu coba lagi.",
)
@login_required
def cancel_reservation(reservation_id):
    """Pelanggan membatalkan reservasinya sendiri.

    Hanya status 'ditahan' dan 'menunggu' yang bisa dibatalkan.
    Jadwal otomatis lepas karena constraint anti-bentrok hanya berlaku
    untuk status ditahan, menunggu, dan dikonfirmasi.
    """
    user_id = session["user_id"]

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(SQL_LOCK_OWN_RESERVATION, (reservation_id, user_id))
            row = cur.fetchone()

            if row is None:
                return jsonify({
                    "success": False,
                    "message": "Reservasi tidak ditemukan."
                }), 404

            previous = row["status_reservasi"]

            if previous not in CANCELLABLE_STATUSES:
                return jsonify({
                    "success": False,
                    "message": "Reservasi dengan status ini tidak bisa dibatalkan."
                }), 409

                        # Tandai pembatalan oleh pelanggan supaya trigger notifikasi
            # tidak mengirim pesan "Pembayaran ditolak".
            cur.execute(
                "SELECT set_config('app.dibatalkan_oleh', 'pelanggan', true);"
            )

            cur.execute(SQL_CANCEL_RESERVATION, (reservation_id,))

            cur.execute("""
                INSERT INTO reservasi_log (
                    id_reservasi, id_user,
                    status_sebelumnya, status_sesudahnya, keterangan
                )
                VALUES (%s, %s, %s, 'dibatalkan', %s);
            """, (
                reservation_id,
                user_id,
                previous,
                "Dibatalkan oleh pelanggan."
            ))

            cur.execute(SQL_LOCK_OPEN_PAYMENT, (reservation_id,))
            payment = cur.fetchone()

            if payment is not None:
                cur.execute("""
                    UPDATE pembayaran
                    SET status_pembayaran = 'gagal'
                    WHERE id_pembayaran = %s;
                """, (payment["id_pembayaran"],))

                cur.execute("""
                    INSERT INTO pembayaran_log (
                        id_pembayaran, status_sebelumnya,
                        status_sesudahnya, payload
                    )
                    VALUES (%s, 'menunggu', 'gagal', %s);
                """, (
                    payment["id_pembayaran"],
                    Json({
                        "user_id": user_id,
                        "catatan": "Dibatalkan oleh pelanggan."
                    })
                ))

    return jsonify({
        "success": True,
        "message": "Reservasi berhasil dibatalkan.",
        "reservation": {"id": reservation_id, "status": "dibatalkan"}
    }), 200

@reservations_bp.route("/<int:reservation_id>/payment", methods=["POST"])
@rate_limit(
    "bukti-bayar", limit=10, window=60, key=by_user,
    message="Terlalu banyak unggahan bukti pembayaran. Tunggu 1 menit lalu coba lagi.",
)
@login_required
def upload_payment_proof(reservation_id):
    uploaded = request.files.get("proof")

    if uploaded is None or not uploaded.filename:
        return jsonify({
            "success": False,
            "message": "Pilih file bukti pembayaran terlebih dahulu."
        }), 400

    data = uploaded.read()

    if not data:
        return jsonify({
            "success": False,
            "message": "File kosong."
        }), 400

    # Tipe file ditentukan dari isi file, bukan dari nama atau header.
    mime_type = storage.detect_image_type(data)

    if mime_type is None:
        return jsonify({
            "success": False,
            "message": "Format file harus JPG, PNG, atau WebP."
        }), 400

    channel = (request.form.get("channel") or "").strip() or None
    user_id = session["user_id"]
    saved_key = None

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute("""
                SELECT status_reservasi
                FROM reservasi
                WHERE id_reservasi = %s
                  AND id_user = %s;
            """, (reservation_id, user_id))

            reservation = cur.fetchone()

            if reservation is None:
                return jsonify({
                    "success": False,
                    "message": "Reservasi tidak ditemukan."
                }), 404

            status = reservation["status_reservasi"]

            if status == "kedaluwarsa":
                return jsonify({
                    "success": False,
                    "message": (
                        "Waktu pembayaran telah habis. "
                        "Jadwal tidak lagi ditahan."
                    )
                }), 409

            if status != "ditahan":
                return jsonify({
                    "success": False,
                    "message": (
                        "Bukti pembayaran sudah dikirim atau "
                        "reservasi tidak dapat dibayar lagi."
                    )
                }), 409

            cur.execute("""
                SELECT id_pembayaran, channel_pembayaran, bukti_object_key
                FROM pembayaran
                WHERE id_reservasi = %s
                  AND status_pembayaran = 'menunggu'
                ORDER BY id_pembayaran DESC
                LIMIT 1;
            """, (reservation_id,))

            payment = cur.fetchone()

            if payment is None:
                return jsonify({
                    "success": False,
                    "message": "Data pembayaran tidak ditemukan."
                }), 409

            if payment["bukti_object_key"]:
                return jsonify({
                    "success": False,
                    "message": (
                        "Bukti pembayaran sudah dikirim atau "
                        "reservasi tidak dapat dibayar lagi."
                    )
                }), 409

            if payment["channel_pembayaran"]:
                channel = payment["channel_pembayaran"]

            elif channel is not None:
                cur.execute(SQL_ACTIVE_CHANNEL, (channel,))
                method = cur.fetchone()

                if method is None:
                    return jsonify({
                        "success": False,
                        "message": "Metode pembayaran tidak valid."
                    }), 400

                channel = method["nama_ewallet"]

    try:
        saved_key = storage.save_payment_proof(data, mime_type)
    except storage.StorageError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 503

    failure = None

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                _expire_holds(cur)

                cur.execute("""
                    SELECT status_reservasi,
                           (
                               hold_expires_at IS NOT NULL
                               AND hold_expires_at > NOW()
                           ) AS hold_active
                    FROM reservasi
                    WHERE id_reservasi = %s
                      AND id_user = %s
                    FOR UPDATE;
                """, (reservation_id, user_id))

                reservation = cur.fetchone()

                if reservation is None:
                    failure = (
                        "Bukti pembayaran sudah dikirim atau "
                        "reservasi tidak dapat dibayar lagi."
                    )
                elif reservation["status_reservasi"] == "kedaluwarsa":
                    failure = (
                        "Waktu pembayaran telah habis. "
                        "Jadwal tidak lagi ditahan."
                    )
                elif reservation["status_reservasi"] != "ditahan":
                    failure = (
                        "Bukti pembayaran sudah dikirim atau "
                        "reservasi tidak dapat dibayar lagi."
                    )
                elif not reservation["hold_active"]:
                    failure = (
                        "Waktu pembayaran telah habis. "
                        "Jadwal tidak lagi ditahan."
                    )
                else:
                    cur.execute("""
                        SELECT id_pembayaran,
                               status_pembayaran,
                               channel_pembayaran,
                               bukti_object_key
                        FROM pembayaran
                        WHERE id_reservasi = %s
                        ORDER BY id_pembayaran DESC
                        LIMIT 1
                        FOR UPDATE;
                    """, (reservation_id,))

                    payment = cur.fetchone()

                    if payment is None:
                        failure = "Data pembayaran tidak ditemukan."
                    elif (
                        payment["status_pembayaran"] != "menunggu"
                        or payment["bukti_object_key"]
                    ):
                        failure = (
                            "Bukti pembayaran sudah dikirim atau "
                            "reservasi tidak dapat dibayar lagi."
                        )
                    else:
                        if payment["channel_pembayaran"]:
                            channel = payment["channel_pembayaran"]

                        cur.execute("""
                            UPDATE pembayaran
                            SET bukti_object_key = %s,
                                channel_pembayaran = %s
                            WHERE id_pembayaran = %s;
                        """, (saved_key, channel, payment["id_pembayaran"]))

                        cur.execute("""
                            UPDATE reservasi
                            SET status_reservasi = 'menunggu',
                                hold_expires_at = NULL
                            WHERE id_reservasi = %s;
                        """, (reservation_id,))

                        cur.execute("""
                            INSERT INTO reservasi_log (
                                id_reservasi,
                                id_user,
                                status_sebelumnya,
                                status_sesudahnya,
                                keterangan
                            )
                            VALUES (%s, %s, 'ditahan', 'menunggu', %s);
                        """, (
                            reservation_id,
                            user_id,
                            "Bukti pembayaran diunggah oleh pelanggan."
                        ))

    except Exception:
        storage.delete(saved_key)
        raise

    if failure is not None:
        storage.delete(saved_key)
        return jsonify({
            "success": False,
            "message": failure
        }), 409

    return jsonify({
        "success": True,
        "message": (
            "Bukti pembayaran berhasil dikirim. "
            "Menunggu verifikasi admin."
        ),
        "reservation": {
            "id": reservation_id,
            "status": "menunggu"
        }
    }), 200


@reservations_bp.route("/<int:reservation_id>/payment-proof")
@login_required_page
def payment_proof(reservation_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.id_user, p.bukti_object_key
                FROM reservasi r
                JOIN pembayaran p ON p.id_reservasi = r.id_reservasi
                WHERE r.id_reservasi = %s
                  AND p.bukti_object_key IS NOT NULL
                ORDER BY p.id_pembayaran DESC
                LIMIT 1;
            """, (reservation_id,))

            row = cur.fetchone()

    if row is None:
        abort(404)

    is_owner = row["id_user"] == session["user_id"]
    is_staff = session.get("role") in ("admin", "front_office")

    # 404 (bukan 403) agar keberadaan reservasi orang lain tidak bocor.
    if not (is_owner or is_staff):
        abort(404)

    key = row["bukti_object_key"]

    try:
        url = storage.presigned_url(key)
    except storage.StorageError:
        abort(503)

    # File dibaca langsung dari cloud lewat URL sementara (5 menit).
    response = redirect(url, code=302)
    response.headers["Cache-Control"] = "private, no-store"

    return response
