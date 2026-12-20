"""Integrasi Midtrans Snap (mode Sandbox) untuk pembayaran otomatis.

Alur: pelanggan menahan jadwal -> backend meminta token Snap ->
pelanggan membayar di popup Midtrans -> Midtrans memanggil webhook
(/midtrans/notification) -> pembayaran 'berhasil' dan reservasi
'dikonfirmasi' tanpa verifikasi manual.
"""
import base64
import hashlib
import hmac
import json
import math
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, jsonify, request, session
from psycopg.types.json import Json

from app.activity_log import catat_aktivitas
from app.database import get_db_connection
from app.rate_limit import by_user, rate_limit
from app.utils import json_body, login_required

midtrans_bp = Blueprint("midtrans", __name__, url_prefix="/midtrans")

SNAP_API = {
    False: "https://app.sandbox.midtrans.com/snap/v1/transactions",
    True: "https://app.midtrans.com/snap/v1/transactions",
}
STATUS_API = {
    False: "https://api.sandbox.midtrans.com/v2/{}/status",
    True: "https://api.midtrans.com/v2/{}/status",
}
SNAP_JS = {
    False: "https://app.sandbox.midtrans.com/snap/snap.js",
    True: "https://app.midtrans.com/snap/snap.js",
}


def _config():
    cfg = current_app.config
    return (
        cfg.get("MIDTRANS_SERVER_KEY"),
        cfg.get("MIDTRANS_CLIENT_KEY"),
        bool(cfg.get("MIDTRANS_IS_PRODUCTION")),
    )


# Pemetaan channel_pembayaran -> enabled_payments Snap.
SNAP_ENABLED_PAYMENTS = {
    "MIDTRANS_QRIS": ["other_qris"],
    "MIDTRANS_BCA_VA": ["bca_va"],
}


def _request_snap_token(server_key, is_production, payload):
    auth = base64.b64encode((server_key + ":").encode("utf-8")).decode()
    req = urllib.request.Request(
        SNAP_API[is_production],
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": "Basic " + auth,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_transaction_status(server_key, is_production, order_id):
    auth = base64.b64encode((server_key + ":").encode("utf-8")).decode()
    req = urllib.request.Request(
        STATUS_API[is_production].format(urllib.parse.quote(order_id)),
        headers={"Accept": "application/json",
                 "Authorization": "Basic " + auth},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _signature_valid(data, server_key):
    raw = "{}{}{}{}".format(
        data.get("order_id", ""),
        data.get("status_code", ""),
        data.get("gross_amount", ""),
        server_key,
    )
    expected = hashlib.sha512(raw.encode("utf-8")).hexdigest()
    received = str(data.get("signature_key", ""))
    return hmac.compare_digest(
        expected.encode("utf-8"), received.encode("utf-8")
    )


@midtrans_bp.route("/token/<int:reservation_id>", methods=["POST"])
@rate_limit(
    "midtrans-token", limit=10, window=300, key=by_user,
    message="Terlalu banyak permintaan pembayaran. Tunggu sebentar lalu coba lagi.",
)
@login_required
def create_token(reservation_id):
    server_key, client_key, is_production = _config()

    if not server_key or not client_key:
        return jsonify({
            "success": False,
            "message": "Pembayaran otomatis belum tersedia."
        }), 503

    user_id = session["user_id"]

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.status_reservasi, r.hold_expires_at,
                       p.id_pembayaran, p.kode_transaksi, p.jumlah_pembayaran,
                       p.channel_pembayaran,
                       u.nama, u.email
                FROM reservasi r
                JOIN pembayaran p
                  ON p.id_reservasi = r.id_reservasi
                 AND p.status_pembayaran = 'menunggu'
                JOIN users u ON u.id_user = r.id_user
                WHERE r.id_reservasi = %s AND (r.id_user = %s OR %s)
            """, (reservation_id, user_id, session.get("role") == "front_office"))
            row = cur.fetchone()

    if row is None or row["status_reservasi"] != "ditahan":
        return jsonify({
            "success": False,
            "message": "Reservasi tidak dapat dibayar."
        }), 409

    seconds_left = (
        row["hold_expires_at"] - datetime.now(timezone.utc)
    ).total_seconds()

    if seconds_left <= 0:
        return jsonify({
            "success": False,
            "message": "Waktu pembayaran sudah habis."
        }), 409

    minutes_left = max(1, math.ceil(seconds_left / 60))

    # Pakai ulang token Snap yang masih berlaku: tiap token baru membuat
    # order Midtrans baru, sehingga QR/VA dari popup sebelumnya hangus.
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT payload->>'token' AS token
                    FROM pembayaran_log
                    WHERE id_pembayaran = %s
                      AND event_reference LIKE 'snap:%%'
                      AND payload->>'token' IS NOT NULL
                      AND (payload->>'channel') IS NOT DISTINCT FROM %s
                      AND (payload->>'expires_at')::timestamptz > NOW()
                    ORDER BY id_log DESC
                    LIMIT 1
                """, (row["id_pembayaran"],
                       str(row["channel_pembayaran"] or "")))
                reuse = cur.fetchone()
        if reuse is not None:
            return jsonify({
                "success": True,
                "token": reuse["token"],
                "client_key": client_key,
                "snap_js": SNAP_JS[is_production],
            })
    except Exception as exc:  # gagal cek -> buat token baru saja
        current_app.logger.warning("Cek token Snap lama gagal: %s", exc)

    # order_id unik per percobaan; kode_transaksi = bagian sebelum suffix.
    order_id = "{}-{}".format(
        row["kode_transaksi"], secrets.token_hex(2).upper()
    )

    payload = {
        "transaction_details": {
            "order_id": order_id,
            "gross_amount": int(row["jumlah_pembayaran"]),
        },
        "customer_details": {
            "first_name": (row["nama"] or "Pelanggan")[:50],
            "email": row["email"],
        },
        "expiry": {"unit": "minutes", "duration": minutes_left},
    }

    # Channel Midtrans dari langkah 3: popup langsung ke metode itu.
    enabled = SNAP_ENABLED_PAYMENTS.get(
        str(row["channel_pembayaran"] or "").upper()
    )
    if enabled:
        payload["enabled_payments"] = enabled

    try:
        data = _request_snap_token(server_key, is_production, payload)
    except urllib.error.HTTPError as exc:
        current_app.logger.error(
            "Midtrans menolak permintaan token: %s %s",
            exc.code, exc.read().decode("utf-8", "replace")
        )
        return jsonify({
            "success": False,
            "message": "Pembayaran otomatis gagal dimulai. Coba lagi."
        }), 502
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        current_app.logger.error("Gagal menghubungi Midtrans: %s", exc)
        return jsonify({
            "success": False,
            "message": "Pembayaran otomatis gagal dimulai. Coba lagi."
        }), 502

    # Catat order_id agar status bisa ditanyakan ke Midtrans
    # bila webhook tidak sampai (lihat payment_status).
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO pembayaran_log (
                        id_pembayaran, event_reference,
                        status_sebelumnya, status_sesudahnya, payload
                    )
                    VALUES (%s, %s, 'menunggu', 'menunggu', %s)
                    ON CONFLICT (event_reference) DO NOTHING
                """, (
                    row["id_pembayaran"], "snap:" + order_id,
                    Json({
                        "order_id": order_id,
                        "token": data["token"],
                        "channel": str(row["channel_pembayaran"] or ""),
                        "expires_at": row["hold_expires_at"].isoformat(),
                    })
                ))
    except Exception as exc:  # pencatatan tidak boleh menggagalkan bayar
        current_app.logger.warning("Gagal mencatat order Snap: %s", exc)

    return jsonify({
        "success": True,
        "token": data["token"],
        "client_key": client_key,
        "snap_js": SNAP_JS[is_production],
    })


@midtrans_bp.route("/status/<int:reservation_id>", methods=["GET"])
# Halaman detail menanyakan status tiap 4 detik (15 per menit per tab).
@rate_limit(
    "midtrans-status", limit=40, window=60, key=by_user,
    message="Terlalu sering memeriksa status. Tunggu sebentar.",
)
@login_required
def payment_status(reservation_id):
    """Status terkini untuk polling halaman detail sambil menunggu webhook."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.status_reservasi,
                       (SELECT p.status_pembayaran FROM pembayaran p
                         WHERE p.id_reservasi = r.id_reservasi
                         ORDER BY p.id_pembayaran DESC LIMIT 1)
                       AS status_pembayaran
                FROM reservasi r
                WHERE r.id_reservasi = %s AND (r.id_user = %s OR %s)
            """, (reservation_id, session["user_id"],
                  session.get("role") == "front_office"))
            row = cur.fetchone()

    if row is None:
        return jsonify({"success": False, "message": "Tidak ditemukan."}), 404

    if row["status_reservasi"] == "ditahan" and _sync_from_midtrans(
        reservation_id
    ):
        row = {"status_reservasi": "dikonfirmasi",
               "status_pembayaran": "berhasil"}

    return jsonify({
        "success": True,
        "status_reservasi": row["status_reservasi"],
        "status_pembayaran": row["status_pembayaran"],
    })


def _sync_from_midtrans(reservation_id):
    """Tanya Status API Midtrans untuk order Snap reservasi ini.

    Cadangan jika webhook terlambat/tidak sampai. Data diambil langsung
    dari Midtrans dengan server key, jadi tidak perlu cek signature.
    Mengembalikan True bila pembayaran terkonfirmasi.
    """
    server_key, _, is_production = _config()
    if not server_key:
        return False

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT l.payload->>'order_id' AS order_id
                FROM pembayaran_log l
                JOIN pembayaran p ON p.id_pembayaran = l.id_pembayaran
                WHERE p.id_reservasi = %s
                  AND p.status_pembayaran = 'menunggu'
                  AND l.event_reference LIKE 'snap:%%'
                ORDER BY l.id_log DESC
                LIMIT 3
            """, (reservation_id,))
            order_ids = [r["order_id"] for r in cur.fetchall()]

    for order_id in order_ids:
        try:
            data = _get_transaction_status(
                server_key, is_production, order_id
            )
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                current_app.logger.warning(
                    "Status Midtrans %s gagal: %s", order_id, exc.code
                )
            continue
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            current_app.logger.warning("Gagal menghubungi Midtrans: %s", exc)
            return False

        if str(data.get("transaction_status")) in ("settlement", "capture"):
            _, code = _process_event(data, SUMBER_STATUS_API)
            return code == 200
    return False


@midtrans_bp.route("/notification", methods=["POST"])
def notification():
    """Webhook Midtrans. Tanpa login: keamanan lewat signature_key."""
    sig_key = current_app.config.get("MIDTRANS_SIGNATURE_KEY")
    data = json_body()

    if not sig_key or not _signature_valid(data, sig_key):
        current_app.logger.warning(
            "Notifikasi Midtrans ditolak: signature tidak valid."
        )
        return jsonify({
            "success": False, "message": "Signature tidak valid."
        }), 403

    return _process_event(data, SUMBER_WEBHOOK)


# Dicatat di payload pembayaran_log agar jalur konfirmasi bisa diaudit.
SUMBER_WEBHOOK = "webhook"
SUMBER_STATUS_API = "status_api"


def _process_event(data, sumber):
    """Terapkan status transaksi Midtrans ke pembayaran & reservasi.

    Dipakai webhook (setelah signature valid) dan _sync_from_midtrans.
    `sumber` (webhook / status_api) disimpan sebagai `_sumber` di payload.
    """
    order_id = str(data.get("order_id", ""))
    transaction_status = str(data.get("transaction_status", ""))
    fraud_status = str(data.get("fraud_status", "accept"))
    payment_type = str(data.get("payment_type", ""))
    transaction_id = str(data.get("transaction_id", "")) or order_id
    kode_transaksi = order_id.rsplit("-", 1)[0]

    try:
        gross_amount = Decimal(str(data.get("gross_amount", "")))
    except InvalidOperation:
        return jsonify({
            "success": False, "message": "Nominal tidak valid."
        }), 400

    is_paid = transaction_status == "settlement" or (
        transaction_status == "capture" and fraud_status == "accept"
    )
    event_reference = "midtrans:{}:{}".format(
        transaction_id, transaction_status
    )

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT p.id_pembayaran, p.status_pembayaran,
                       p.jumlah_pembayaran,
                       r.id_reservasi, r.status_reservasi
                FROM pembayaran p
                JOIN reservasi r ON r.id_reservasi = p.id_reservasi
                WHERE p.kode_transaksi = %s
                FOR UPDATE OF p, r
            """, (kode_transaksi,))
            row = cur.fetchone()

            if row is None:
                # Jawab 200 agar Midtrans tidak menganggap URL gagal (tombol
                # "Test notification" mengirim order fiktif) dan tidak
                # mengulang kirim. Tidak ada data yang diubah.
                current_app.logger.warning(
                    "Notifikasi Midtrans untuk order tidak dikenal: %s",
                    order_id,
                )
                return jsonify({
                    "success": True,
                    "message": "Order tidak dikenal, diabaikan."
                }), 200

            payment_before = row["status_pembayaran"]
            reservation_before = row["status_reservasi"]
            amount_ok = gross_amount == row["jumlah_pembayaran"]

            can_confirm = (
                is_paid
                and amount_ok
                and payment_before == "menunggu"
                and reservation_before in ("ditahan", "menunggu")
            )
            payment_after = "berhasil" if can_confirm else payment_before

            # Idempoten: event yang sama hanya diproses satu kali.
            cur.execute("""
                INSERT INTO pembayaran_log (
                    id_pembayaran, event_reference,
                    status_sebelumnya, status_sesudahnya, payload
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (event_reference) DO NOTHING
                RETURNING id_log
            """, (
                row["id_pembayaran"], event_reference,
                payment_before, payment_after, Json({**data, "_sumber": sumber})
            ))

            if cur.fetchone() is None:
                return jsonify({
                    "success": True,
                    "message": "Notifikasi sudah diproses."
                }), 200

            if is_paid and not amount_ok:
                current_app.logger.error(
                    "Nominal Midtrans tidak cocok untuk %s", kode_transaksi
                )
                return jsonify({
                    "success": False, "message": "Nominal tidak cocok."
                }), 400

            if is_paid and not can_confirm:
                current_app.logger.warning(
                    "Pembayaran %s masuk, tetapi status reservasi '%s' "
                    "dan pembayaran '%s' tidak dapat dikonfirmasi otomatis.",
                    kode_transaksi, reservation_before, payment_before
                )

                # Uang sudah masuk tetapi reservasi kedaluwarsa atau batal:
                # catat di log aktivitas agar admin menindaklanjuti (refund).
                if payment_before == "menunggu":
                    catat_aktivitas(
                        "pembayaran_terlambat", "reservasi",
                        row["id_reservasi"],
                        {
                            "kode_transaksi": kode_transaksi,
                            "status_reservasi": reservation_before,
                            "nominal": str(gross_amount),
                        },
                        cur=cur,
                    )

                return jsonify({"success": True}), 200

            if can_confirm:
                cur.execute("""
                    UPDATE pembayaran
                    SET status_pembayaran = 'berhasil',
                        metode_pembayaran = 'MIDTRANS',
                        paid_at = NOW()
                    WHERE id_pembayaran = %s
                """, (row["id_pembayaran"],))

                cur.execute("""
                    UPDATE reservasi
                    SET status_reservasi = 'dikonfirmasi',
                        hold_expires_at = NULL
                    WHERE id_reservasi = %s
                """, (row["id_reservasi"],))

                cur.execute("""
                    INSERT INTO reservasi_log (
                        id_reservasi, id_user,
                        status_sebelumnya, status_sesudahnya, keterangan
                    )
                    VALUES (%s, NULL, %s, 'dikonfirmasi', %s)
                """, (
                    row["id_reservasi"],
                    reservation_before,
                    "Pembayaran otomatis via Midtrans ({}, {}).".format(
                        payment_type or "-",
                        "webhook" if sumber == SUMBER_WEBHOOK
                        else "Status API",
                    )
                ))

    return jsonify({"success": True}), 200
