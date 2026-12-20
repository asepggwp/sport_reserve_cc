import csv
import io

from flask import Blueprint, Response, render_template, request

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

# Daftar transaksi di halaman dibatasi; ekspor CSV memuat semuanya.
TRANSACTION_LIMIT = 200

JENIS_GATEWAY = "Payment gateway (Midtrans)"
JENIS_MANUAL = "Transfer manual"
JENIS_TANPA_DATA = "Tanpa data pembayaran"

# Transaksi yang dihitung sebagai pendapatan, dengan pembayaran berhasil
# terakhir dan order ID Midtrans (untuk dicocokkan dengan dashboard Midtrans).
SQL_TRANSACTIONS = """
    SELECT
        r.id_reservasi,
        r.tanggal,
        r.jam_mulai,
        r.jam_selesai,
        r.total_harga,
        r.status_reservasi,
        l.nama_lapangan,
        u.nama AS nama_pelanggan,
        p.kode_transaksi,
        p.metode_pembayaran,
        p.channel_pembayaran,
        p.paid_at AT TIME ZONE 'Asia/Jakarta' AS paid_wib,
        v.nama AS diverifikasi_oleh,
        m.order_id
    FROM reservasi r
    JOIN lapangan l ON l.id_lapangan = r.id_lapangan
    JOIN users u ON u.id_user = r.id_user
    LEFT JOIN LATERAL (
        SELECT id_pembayaran, kode_transaksi, metode_pembayaran,
               channel_pembayaran, paid_at, diverifikasi_oleh
        FROM pembayaran
        WHERE id_reservasi = r.id_reservasi
          AND status_pembayaran = 'berhasil'
        ORDER BY id_pembayaran DESC
        LIMIT 1
    ) p ON TRUE
    LEFT JOIN users v ON v.id_user = p.diverifikasi_oleh
    LEFT JOIN LATERAL (
        SELECT payload->>'order_id' AS order_id
        FROM pembayaran_log
        WHERE id_pembayaran = p.id_pembayaran
          AND status_sesudahnya = 'berhasil'
          AND event_reference LIKE 'midtrans:%%'
        ORDER BY id_log DESC
        LIMIT 1
    ) m ON TRUE
    WHERE r.status_reservasi IN ('dikonfirmasi', 'selesai')
      AND {cond}
    ORDER BY p.paid_at DESC NULLS LAST, r.id_reservasi DESC;
"""


def _period():
    key = request.args.get("periode", DEFAULT_PERIOD)
    if key not in PERIODS:
        key = DEFAULT_PERIOD
    label, days = PERIODS[key]

    cond = "TRUE"
    params = ()
    if days is not None:
        cond = "r.tanggal >= (NOW() AT TIME ZONE 'Asia/Jakarta')::date - %s::int"
        params = (days,)
    return key, label, cond, params


def payment_type(row):
    """Kelompokkan transaksi: payment gateway, transfer manual, atau tanpa data."""
    metode = (row.get("metode_pembayaran") or "").upper()
    channel = (row.get("channel_pembayaran") or "").upper()
    if metode == "MIDTRANS" or channel.startswith("MIDTRANS_"):
        return JENIS_GATEWAY
    if not row.get("kode_transaksi"):
        return JENIS_TANPA_DATA
    return JENIS_MANUAL


def channel_label(row):
    """MIDTRANS_QRIS -> QRIS, MIDTRANS_BANK_TRANSFER -> BANK TRANSFER, OVO -> OVO."""
    channel = row.get("channel_pembayaran") or ""
    if channel.upper().startswith("MIDTRANS_"):
        channel = channel[len("MIDTRANS_"):]
    return channel.replace("_", " ").strip() or "-"


def verified_by(row):
    if payment_type(row) == JENIS_GATEWAY:
        return "Otomatis (Midtrans)"
    return row.get("diverifikasi_oleh") or "-"


def summarize_by_method(rows):
    """Jumlah dan nilai per jenis dan channel; urut dari pendapatan terbesar.

    Dihitung dari baris yang sama dengan total pendapatan, sehingga
    jumlah seluruh baris selalu sama dengan total tersebut.
    """
    groups = {}
    for row in rows:
        key = (payment_type(row), channel_label(row))
        group = groups.setdefault(
            key, {"jenis": key[0], "channel": key[1], "jumlah": 0, "nilai": 0}
        )
        group["jumlah"] += 1
        group["nilai"] += row["total_harga"] or 0

    total = sum(g["nilai"] for g in groups.values())
    result = sorted(
        groups.values(), key=lambda g: (-g["nilai"], g["jenis"], g["channel"])
    )
    for group in result:
        group["persen"] = round(group["nilai"] * 100 / total) if total else 0
    return result


def _csv_cell(value):
    """Cegah CSV/formula injection saat file dibuka di Excel/Sheets."""
    text = "" if value is None else str(value)
    # Satu karakter saja (misalnya "-") tidak bisa menjadi formula.
    if len(text) > 1 and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def transactions_csv(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([
        "Kode transaksi", "Order ID Midtrans", "Waktu bayar (WIB)",
        "Pelanggan", "Lapangan", "Tanggal main", "Jam",
        "Jenis pembayaran", "Channel", "Diverifikasi", "Jumlah (Rp)",
    ])
    for row in rows:
        paid = row.get("paid_wib")
        writer.writerow([_csv_cell(v) for v in (
            row.get("kode_transaksi"),
            row.get("order_id"),
            paid.strftime("%Y-%m-%d %H:%M:%S") if paid else "",
            row.get("nama_pelanggan"),
            row.get("nama_lapangan"),
            row["tanggal"].isoformat() if row.get("tanggal") else "",
            "{}-{}".format(
                row["jam_mulai"].strftime("%H:%M"),
                row["jam_selesai"].strftime("%H:%M"),
            ) if row.get("jam_mulai") and row.get("jam_selesai") else "",
            payment_type(row),
            channel_label(row),
            verified_by(row),
            "{:.0f}".format(row["total_harga"] or 0),
        )])
    return out.getvalue()


def _load_transactions(cur, cond, params):
    cur.execute(SQL_TRANSACTIONS.format(cond=cond), params)
    return cur.fetchall()


@admin_reports_bp.route("/", methods=["GET"])
@roles_required_page("admin")
def report():
    key, label, cond, params = _period()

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

            transactions = _load_transactions(cur, cond, params)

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

    for row in transactions:
        row["jenis"] = payment_type(row)
        row["channel_label"] = channel_label(row)
        row["verifikasi"] = verified_by(row)

    methods = summarize_by_method(transactions)
    gateway_revenue = sum(
        g["nilai"] for g in methods if g["jenis"] == JENIS_GATEWAY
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
        methods=methods,
        gateway_revenue=gateway_revenue,
        jenis_gateway=JENIS_GATEWAY,
        transactions=transactions[:TRANSACTION_LIMIT],
        transaction_total=len(transactions),
        transaction_limit=TRANSACTION_LIMIT,
    )


@admin_reports_bp.route("/transaksi.csv", methods=["GET"])
@roles_required_page("admin")
def transactions_export():
    key, _, cond, params = _period()

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            _expire_holds(cur)
            transactions = _load_transactions(cur, cond, params)

    # BOM agar Excel membaca UTF-8 dengan benar.
    data = "\ufeff" + transactions_csv(transactions)
    filename = "transaksi-sportreserve-{}.csv".format(key)
    return Response(
        data,
        mimetype="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="{}"'.format(filename),
            "Cache-Control": "no-store",
        },
    )
