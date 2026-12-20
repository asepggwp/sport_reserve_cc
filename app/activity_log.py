"""Pencatat log aktivitas pengguna (tabel log_aktivitas)."""

import logging

from flask import session
from psycopg.types.json import Json

from app.database import get_db_connection

log = logging.getLogger(__name__)

SQL_INSERT_LOG = """
    INSERT INTO log_aktivitas
        (id_user, role, aksi, entitas, id_entitas, detail)
    VALUES (%s, %s, %s, %s, %s, %s);
"""


def catat_aktivitas(aksi, entitas=None, id_entitas=None, detail=None,
                    cur=None):
    """Catat satu aktivitas milik pengguna yang sedang login.

    Beri `cur` (kursor transaksi yang sedang berjalan) agar log tersimpan
    atau batal bersama aksinya. Tanpa `cur`, log ditulis lewat koneksi
    sendiri dan kegagalannya hanya dicatat ke log aplikasi, supaya aksi
    utama tidak ikut gagal karena log.
    """
    params = (
        session.get("user_id"),
        session.get("role"),
        aksi,
        entitas,
        id_entitas,
        Json(detail) if detail is not None else None,
    )

    if cur is not None:
        cur.execute(SQL_INSERT_LOG, params)
        return True

    try:
        with get_db_connection() as conn:
            with conn.cursor() as own_cur:
                own_cur.execute(SQL_INSERT_LOG, params)
        return True
    except Exception:
        log.exception("Gagal mencatat log aktivitas: %s", aksi)
        return False
