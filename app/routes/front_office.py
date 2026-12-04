from flask import Blueprint, abort, render_template, request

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
from app.routes.reservations import _decorate, _expire_holds
from app.utils import roles_required_page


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
    active_status = request.args.get("status", DEFAULT_FILTER)
    if active_status not in valid_filters:
        active_status = DEFAULT_FILTER

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(SQL_COUNT_BY_STATUS)
            counts = {
                row["status_reservasi"]: row["jumlah"]
                for row in cur.fetchall()
            }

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
