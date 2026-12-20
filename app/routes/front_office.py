import secrets
from datetime import datetime
from decimal import Decimal

from flask import Blueprint, abort, jsonify, render_template, request, session

from app.database import get_db_connection
from app.routes.admin import (
    DEFAULT_FILTER,
    LIST_LIMIT,
    SQL_ADMIN_SELECT,
    SQL_COUNT_BY_STATUS,
    SQL_PAYMENT_METHOD,
    SQL_RESERVATION_LOG,
    STATUS_FILTERS,
)
from app.routes.fields import get_fields
from app.routes.reservations import (
    HOLD_MINUTES,
    MIDTRANS_CHANNELS,
    _decorate,
    _expire_holds,
    _get_tariff,
    _minutes,
    _sekarang_wib,
    _parse_date,
    _parse_time,
)
from psycopg.errors import ExclusionViolation
from app.utils import roles_required, roles_required_page


front_office_bp = Blueprint("front_office", __name__, url_prefix="/fo")

SQL_TODAY_DATE = "SELECT (NOW() AT TIME ZONE 'Asia/Jakarta')::date AS hari;"

SQL_TODAY_FILTER = """
    WHERE r.tanggal = (NOW() AT TIME ZONE 'Asia/Jakarta')::date
      AND r.status_reservasi IN ('dikonfirmasi', 'selesai')
    ORDER BY r.jam_mulai, l.nama_lapangan;
"""

SQL_PENDING_FILTER = """
    WHERE r.status_reservasi = 'menunggu'
    ORDER BY r.dibuat_pada ASC
    LIMIT 5;
"""


@front_office_bp.route("/", methods=["GET"])
@roles_required_page("front_office")
def dashboard():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(SQL_COUNT_BY_STATUS)
            counts = {
                row["status_reservasi"]: row["jumlah"]
                for row in cur.fetchall()
            }

            cur.execute(SQL_TODAY_DATE)
            today_date = cur.fetchone()["hari"]

            cur.execute(SQL_ADMIN_SELECT + SQL_TODAY_FILTER)
            today = cur.fetchall()

            cur.execute(SQL_ADMIN_SELECT + SQL_PENDING_FILTER)
            pending = cur.fetchall()

    return render_template(
        "front_office/dashboard.html",
        counts=counts,
        today_date=today_date,
        today=[_decorate(row) for row in today],
        pending=[_decorate(row) for row in pending],
    )


@front_office_bp.route("/reservations", methods=["GET"])
@roles_required_page("front_office")
def reservation_list():
    valid_filters = {key for key, _ in STATUS_FILTERS}
    requested_status = request.args.get("status")

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(SQL_COUNT_BY_STATUS)
            counts = {
                row["status_reservasi"]: row["jumlah"]
                for row in cur.fetchall()
            }

            if requested_status in valid_filters:
                active_status = requested_status
            elif counts.get(DEFAULT_FILTER, 0) > 0:
                active_status = DEFAULT_FILTER
            else:
                # Pembayaran Midtrans langsung 'dikonfirmasi', sehingga
                # 'Perlu verifikasi' sering kosong; tampilkan yang sudah
                # dikonfirmasi agar halaman tidak terlihat kosong.
                active_status = "dikonfirmasi"

            query = SQL_ADMIN_SELECT
            params = ()
            if active_status != "semua":
                query += " WHERE r.status_reservasi = %s"
                params = (active_status,)
            query += " ORDER BY r.dibuat_pada DESC LIMIT {};".format(LIST_LIMIT)
            cur.execute(query, params)
            rows = cur.fetchall()

    return render_template(
        "front_office/reservations.html",
        filters=STATUS_FILTERS,
        active_status=active_status,
        counts=counts,
        total=sum(counts.values()),
        reservations=[_decorate(row) for row in rows],
        list_limit=LIST_LIMIT,
        fields=get_fields(),
    )


@front_office_bp.route("/reservations/<int:reservation_id>", methods=["GET"])
@roles_required_page("front_office")
def reservation_detail(reservation_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(
                SQL_ADMIN_SELECT + " WHERE r.id_reservasi = %s;",
                (reservation_id,),
            )
            row = cur.fetchone()
            if row is None:
                abort(404)

            cur.execute(SQL_RESERVATION_LOG, (reservation_id,))
            logs = cur.fetchall()

            method = None
            channel = row.get("channel_pembayaran")
            if channel:
                cur.execute(SQL_PAYMENT_METHOD, (channel,))
                method = cur.fetchone()

    return render_template(
        "front_office/reservation_detail.html",
        reservation=_decorate(row),
        logs=logs,
        method=method,
    )


def _parse_offline_payload(data):
    field_id = data.get("field_id")
    tanggal = _parse_date(data.get("tanggal") or data.get("date"))
    start_time = _parse_time(data.get("start_time") or data.get("start"))
    end_time = _parse_time(data.get("end_time") or data.get("end"))
    nama = str(data.get("nama") or "").strip()
    no_telepon = str(data.get("no_telepon") or data.get("no_telepon") or "").strip()

    if not isinstance(field_id, int) or field_id is None:
        return None
    if tanggal is None or start_time is None or end_time is None:
        return None
    if end_time <= start_time:
        return None
    if not nama or not no_telepon:
        return None
    if len(nama) > 100 or len(no_telepon) > 20:  # sama dengan batas kolom users
        return None

    return field_id, tanggal, start_time, end_time, nama, no_telepon


@front_office_bp.route("/offline-booking", methods=["POST"])
@roles_required("front_office")
def offline_booking():
    """Buat booking offline oleh kasir.

    metode "tunai" (bawaan): reservasi langsung 'dikonfirmasi' tanpa
    pembayaran online. metode MIDTRANS_QRIS / MIDTRANS_BCA_VA: reservasi
    'ditahan' selama HOLD_MINUTES dengan pembayaran 'menunggu'; klien lalu
    membuka Snap lewat /midtrans/token/<id> dan webhook yang mengonfirmasi.
    """
    data = request.get_json(silent=True) or {}

    metode = str(data.get("metode") or "tunai").strip()
    if metode.lower() == "tunai":
        metode = "tunai"
    else:
        metode = metode.upper()
        if metode not in MIDTRANS_CHANNELS:
            return jsonify({
                "success": False,
                "message": "Metode pembayaran tidak valid."
            }), 400
    is_tunai = metode == "tunai"

    parsed = _parse_offline_payload(data)
    if parsed is None:
        return jsonify({
            "success": False,
            "message": "Data jadwal tidak lengkap."
        }), 400

    field_id, tanggal, start_time, end_time, nama, no_telepon = parsed

    if datetime.combine(tanggal, start_time) <= _sekarang_wib():
        return jsonify({
            "success": False,
            "message": "Jadwal yang dipilih sudah lewat."
        }), 400

    user_id = session.get("user_id")
    if user_id is None:
        return jsonify({
            "success": False,
            "message": "Silakan login terlebih dahulu."
        }), 401

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                _expire_holds(cur)

                # Pelanggan offline dicocokkan ke akun customer lewat nomor telepon saja
                # (mis. data pelanggan dari form offline); jika tidak ada,
                # tetap memakai akun front office (kasir mencatat di strada).
                cur.execute(
                    "SELECT id_user FROM users WHERE no_telepon = %s AND role = 'customer' LIMIT 1;",
                    (no_telepon,),
                )
                user_row = cur.fetchone()
                if user_row is not None:
                    user_id = user_row["id_user"]

                cur.execute(
                    "SELECT id_lapangan FROM lapangan WHERE id_lapangan = %s AND status = 'aktif';",
                    (field_id,),
                )
                if cur.fetchone() is None:
                    abort(404)

                # Jadwal tidak boleh bertabrakan dengan slot yang sudah ada.
                cur.execute("""
                    SELECT jam_mulai, jam_selesai
                    FROM reservasi
                    WHERE id_lapangan = %s
                      AND tanggal = %s
                      AND status_reservasi IN ('ditahan', 'menunggu', 'dikonfirmasi')
                      AND (status_reservasi <> 'ditahan' OR hold_expires_at > NOW())
                    ORDER BY jam_mulai;
                """, (field_id, tanggal))

                for row in cur.fetchall():
                    if row["jam_mulai"] < end_time and row["jam_selesai"] > start_time:
                        return jsonify({
                            "success": False,
                            "message": "Jadwal tersebut baru saja dipesan. Pilih waktu lain."
                        }), 409

                price_row = _get_tariff(cur, field_id, tanggal, start_time, end_time)
                if price_row is None:
                    return jsonify({
                        "success": False,
                        "message": "Tarif tidak tersedia untuk jadwal tersebut."
                    }), 400

                minutes = _minutes(end_time) - _minutes(start_time)
                duration = Decimal(minutes) / Decimal(60)
                harga_per_jam = Decimal(str(price_row["harga_per_jam"]))
                total = harga_per_jam * duration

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
                        %s, %s, %s, %s,
                        CASE WHEN %s THEN NULL
                             ELSE NOW() + (%s * INTERVAL '1 minute') END
                    )
                    RETURNING id_reservasi;
                """, (
                    user_id,
                    field_id,
                    tanggal,
                    start_time,
                    end_time,
                    duration,
                    harga_per_jam,
                    total,
                    "dikonfirmasi" if is_tunai else "ditahan",
                    is_tunai,
                    HOLD_MINUTES,
                ))

                reservation_id = cur.fetchone()["id_reservasi"]

                kode_transaksi = None
                if not is_tunai:
                    kode_transaksi = "RSV-{}-{}".format(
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
                    """, (reservation_id, kode_transaksi, metode, total))
    except ExclusionViolation:
        return jsonify({
            "success": False,
            "message": "Jadwal tersebut baru saja dipesan. Pilih waktu lain."
        }), 409

    if not is_tunai:
        return jsonify({
            "success": True,
            "message": "Booking dibuat. Selesaikan pembayaran di jendela Midtrans.",
            "requires_payment": True,
            "reservation": {
                "id": reservation_id,
                "kode_transaksi": kode_transaksi,
            },
        }), 201

    return jsonify({
        "success": True,
        "message": "Booking offline berhasil dibuat. Bayar tunai di kasir lapangan futsal.",
        "requires_payment": False,
        "reservation": {"id": reservation_id},
    }), 201
