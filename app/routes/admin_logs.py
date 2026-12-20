from datetime import date, timedelta

from flask import Blueprint, render_template, request

from app.database import get_db_connection
from app.utils import admin_required_page


admin_logs_bp = Blueprint("admin_logs", __name__, url_prefix="/admin/logs")

PER_PAGE = 25

SQL_SELECT = """
    SELECT
        l.id_log,
        l.id_user,
        l.role,
        l.aksi,
        l.entitas,
        l.id_entitas,
        l.detail,
        l.waktu AT TIME ZONE 'Asia/Jakarta' AS waktu_wib,
        u.nama AS nama_user
    FROM log_aktivitas l
    LEFT JOIN users u ON u.id_user = l.id_user
"""

SQL_COUNT = "SELECT count(*) AS jumlah FROM log_aktivitas l"

SQL_ACTIONS = "SELECT DISTINCT aksi FROM log_aktivitas ORDER BY aksi;"

SQL_USERS = """
    SELECT DISTINCT u.id_user, u.nama
    FROM log_aktivitas l
    JOIN users u ON u.id_user = l.id_user
    ORDER BY u.nama;
"""


def _parse_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _parse_int(value):
    try:
        return int(value) if value else None
    except ValueError:
        return None


def _build_filters(args):
    """Susun klausa WHERE dari filter; hanya nilai valid yang dipakai."""
    clauses = []
    params = []

    start = _parse_date(args.get("dari"))
    end = _parse_date(args.get("sampai"))
    user_id = _parse_int(args.get("user"))
    action = (args.get("aksi") or "").strip()[:60]

    # Tanggal dibaca sebagai tanggal WIB; batas atas eksklusif (hari berikutnya).
    if start:
        clauses.append(
            "l.waktu >= (%s::date::timestamp AT TIME ZONE 'Asia/Jakarta')"
        )
        params.append(start)

    if end:
        clauses.append(
            "l.waktu < (%s::date::timestamp AT TIME ZONE 'Asia/Jakarta')"
        )
        params.append(end + timedelta(days=1))

    if user_id:
        clauses.append("l.id_user = %s")
        params.append(user_id)

    if action:
        clauses.append("l.aksi = %s")
        params.append(action)

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""

    filters = {
        "dari": start.isoformat() if start else "",
        "sampai": end.isoformat() if end else "",
        "user": user_id or "",
        "aksi": action,
    }

    return where, params, filters


@admin_logs_bp.route("", methods=["GET"])
@admin_required_page
def log_list():
    where, params, filters = _build_filters(request.args)
    page = max(_parse_int(request.args.get("page")) or 1, 1)

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SQL_COUNT + where, params)
            total = cur.fetchone()["jumlah"]

            pages = max((total + PER_PAGE - 1) // PER_PAGE, 1)
            page = min(page, pages)

            cur.execute(
                SQL_SELECT + where
                + " ORDER BY l.waktu DESC, l.id_log DESC LIMIT %s OFFSET %s;",
                params + [PER_PAGE, (page - 1) * PER_PAGE],
            )
            rows = cur.fetchall()

            cur.execute(SQL_ACTIONS)
            actions = [row["aksi"] for row in cur.fetchall()]

            cur.execute(SQL_USERS)
            users = cur.fetchall()

    # Filter aktif tanpa nomor halaman, dipakai untuk tautan paginasi.
    query = {key: value for key, value in filters.items() if value != ""}

    return render_template(
        "admin/logs.html",
        logs=rows,
        filters=filters,
        query=query,
        actions=actions,
        users=users,
        page=page,
        pages=pages,
        total=total,
        per_page=PER_PAGE,
    )
