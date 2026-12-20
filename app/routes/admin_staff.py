import psycopg
from flask import Blueprint, jsonify, render_template, request, session
from werkzeug.security import generate_password_hash

from app.activity_log import catat_aktivitas
from app.database import get_db_connection
from app.routes.auth import EMAIL_RE, MAX_EMAIL, MAX_NAMA, MAX_PASSWORD
from app.utils import json_body, roles_required, roles_required_page


admin_staff_bp = Blueprint("admin_staff", __name__, url_prefix="/admin/staff")

STAFF_ROLES = {"admin": "Manager", "front_office": "Front Office"}

SQL_LIST = """
    SELECT id_user, nama, email, role, status_akun,
           dibuat_pada AT TIME ZONE 'Asia/Jakarta' AS dibuat_wib
    FROM users
    WHERE role IN ('admin', 'front_office')
    ORDER BY role, id_user;
"""


@admin_staff_bp.route("/", methods=["GET"])
@roles_required_page("admin")
def staff_list():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SQL_LIST)
            rows = cur.fetchall()

    return render_template(
        "admin/staff.html",
        staff=rows,
        roles=STAFF_ROLES,
        me=session["user_id"],
    )


@admin_staff_bp.route("/", methods=["POST"])
@roles_required("admin")
def create_staff():
    data = json_body()

    nama = str(data.get("nama") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    role = data.get("role")

    if not nama or not email or not password:
        return jsonify({"message": "Nama, email, dan password wajib diisi."}), 400
    if len(nama) > MAX_NAMA:
        return jsonify({
            "message": "Nama maksimal {} karakter.".format(MAX_NAMA)
        }), 400
    if len(email) > MAX_EMAIL or not EMAIL_RE.match(email):
        return jsonify({"message": "Format email tidak valid."}), 400
    if role not in STAFF_ROLES:
        return jsonify({"message": "Peran tidak valid."}), 400
    if len(password) < 8:
        return jsonify({"message": "Password minimal 8 karakter."}), 400
    if len(password) > MAX_PASSWORD:
        return jsonify({
            "message": "Password maksimal {} karakter.".format(MAX_PASSWORD)
        }), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (nama, email, password_hash, role)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id_user;
                    """,
                    (nama, email, generate_password_hash(password), role),
                )
                new_id = cur.fetchone()["id_user"]
                catat_aktivitas(
                    "buat_akun_staf", "akun", new_id, {"role": role}, cur=cur
                )
    except psycopg.errors.UniqueViolation:
        return jsonify({"message": "Email sudah terdaftar."}), 409

    return jsonify({
        "message": "Akun {} berhasil dibuat.".format(STAFF_ROLES[role]),
        "id_user": new_id,
    }), 201


@admin_staff_bp.route("/<int:user_id>/status", methods=["POST"])
@roles_required("admin")
def set_status(user_id):
    data = json_body()
    status = data.get("status")

    if status not in ("aktif", "nonaktif"):
        return jsonify({"message": "Status tidak valid."}), 400
    if user_id == session["user_id"]:
        return jsonify({"message": "Anda tidak bisa mengubah status akun sendiri."}), 400

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users SET status_akun = %s
                WHERE id_user = %s AND role IN ('admin', 'front_office')
                RETURNING id_user;
                """,
                (status, user_id),
            )
            found = cur.fetchone()

            if found is not None:
                catat_aktivitas(
                    "ubah_status_akun", "akun", user_id,
                    {"status": status}, cur=cur
                )

    if found is None:
        return jsonify({"message": "Akun staf tidak ditemukan."}), 404

    return jsonify({"message": "Status akun diperbarui."}), 200
