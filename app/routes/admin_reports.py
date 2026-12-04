from flask import Blueprint, render_template, request

from app.database import get_db_connection
from app.routes.reservations import _expire_holds
from app.utils import roles_required_page


admin_reports_bp = Blueprint(
    "admin_reports", __name__, url_prefix="/admin/reports"
)

# kunci -> (label, jumlah hari; None = semua)
PERIODS = {
    "7": ("7 hari terakhir", 7),
    "30": ("30 hari terakhir", 30),
    "semua": ("Semua", None),
}
DEFAULT_PERIOD = "30"

STATUS_LABEL = {
    "ditahan": "Menunggu pembayaran",
    "menunggu": "Menunggu verifikasi",
    "dikonfirmasi": "Dikonfirmasi",
    "selesai": "Selesai",
    "dibatalkan": "Dibatalkan",
    "kedaluwarsa": "Kedaluwarsa",
}
REVENUE_STATUSES = ("dikonfirmasi", "selesai")


@admin_reports_bp.route("/", methods=["GET"])
@roles_required_page("admin")
def report():
    key = request.args.get("periode", DEFAULT_PERIOD)
    if key not in PERIODS:
        key = DEFAULT_PERIOD
    label, days = PERIODS[key]

    cond = "TRUE"
    params = ()
    if days is not None:
        cond = "r.tanggal >= (NOW() AT TIME ZONE 'Asia/Jakarta')::date - %s::int"
        params = (days,)

    sql_status = """
        SELECT r.status_reservasi, COUNT(*) AS jumlah,
               COALESCE(SUM(r.total_harga), 0) AS nilai
        FROM reservasi r
        WHERE {cond}
        GROUP BY r.status_reservasi;
    """.format(cond=cond)

    sql_field = """
        SELECT l.nama_lapangan,
               COUNT(r.id_reservasi) FILTER (
                   WHERE r.status_reservasi IN ('dikonfirmasi', 'selesai')
               ) AS jumlah,
               COALESCE(SUM(r.total_harga) FILTER (
                   WHERE r.status_reservasi IN ('dikonfirmasi', 'selesai')
               ), 0) AS pendapatan
        FROM lapangan l
        LEFT JOIN reservasi r
               ON r.id_lapangan = l.id_lapangan AND {cond}
        GROUP BY l.id_lapangan, l.nama_lapangan
        ORDER BY pendapatan DESC, l.nama_lapangan;
    """.format(cond=cond)

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)

            cur.execute(sql_status, params)
            status_rows = cur.fetchall()

            cur.execute(sql_field, params)
            field_rows = cur.fetchall()

    by_status = {row["status_reservasi"]: row for row in status_rows}
    total = sum(row["jumlah"] for row in status_rows)
    confirmed = sum(
        by_status[s]["jumlah"] for s in REVENUE_STATUSES if s in by_status
    )
    revenue = sum(
        by_status[s]["nilai"] for s in REVENUE_STATUSES if s in by_status
    )
    lost = sum(
        by_status[s]["jumlah"]
        for s in ("dibatalkan", "kedaluwarsa")
        if s in by_status
    )

    return render_template(
        "admin/reports.html",
        periods=[(k, v[0]) for k, v in PERIODS.items()],
        active_period=key,
        period_label=label,
        total=total,
        confirmed=confirmed,
        revenue=revenue,
        lost=lost,
        status_rows=[
            (STATUS_LABEL.get(s, s), s, by_status[s]["jumlah"])
            for s in STATUS_LABEL
            if s in by_status
        ],
        fields=field_rows,
    )
