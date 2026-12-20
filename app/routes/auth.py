import logging
import re

from flask import (
    Blueprint,
    request,
    jsonify,
    session,
    render_template,
    redirect,
    url_for
)
from werkzeug.security import generate_password_hash, check_password_hash
from app.database import get_db_connection
from app.utils import login_required, home_for_role
from app.rate_limit import rate_limit, by_ip, by_ip_and_email


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

log = logging.getLogger(__name__)

# Batas sesuai kolom tabel users (nama 100, email 150, no_telepon 20).
MAX_NAMA = 100
MAX_EMAIL = 150
MAX_PASSWORD = 128
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9]{8,15}$")


def _json_body():
    """Body JSON sebagai dict; bentuk lain dianggap kosong."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _text(data, key):
    """Nilai teks yang sudah di-trim; selain string dianggap kosong."""
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


def validate_registration(nama, email, no_telepon, password):
    """Mengembalikan pesan kesalahan, atau None bila data valid."""
    if not nama or not email or not password:
        return "Nama, email, dan password wajib diisi."
    if len(nama) > MAX_NAMA:
        return "Nama maksimal {} karakter.".format(MAX_NAMA)
    if len(email) > MAX_EMAIL or not EMAIL_RE.match(email):
        return "Format email tidak valid."
    if no_telepon and not PHONE_RE.match(no_telepon.replace(" ", "")):
        return "Nomor telepon harus 8-15 digit angka."
    if len(password) < 8:
        return "Password minimal 8 karakter."
    if len(password) > MAX_PASSWORD:
        return "Password maksimal {} karakter.".format(MAX_PASSWORD)
    return None


# ==========================================
# HALAMAN LOGIN
# ==========================================

@auth_bp.route("/login", methods=["GET"])
def login_page():
    if "user_id" in session:
        return redirect(home_for_role(session.get("role")))

    return render_template("auth/login.html")


# ==========================================
# HALAMAN REGISTRASI
# ==========================================

@auth_bp.route("/register", methods=["GET"])
def register_page():
    if "user_id" in session:
        return redirect(url_for("home"))

    return render_template("auth/register.html")


# ==========================================
# PROSES REGISTRASI
# ==========================================

@auth_bp.route("/register", methods=["POST"])
@rate_limit(
    "register", limit=10, window=3600, key=by_ip,
    message="Terlalu banyak pendaftaran dari perangkat ini. Coba lagi nanti.",
)
def register():
    data = _json_body()

    nama = _text(data, "nama")
    email = _text(data, "email").lower()
    no_telepon = _text(data, "no_telepon").replace(" ", "") or None
    password = data.get("password")
    password = password if isinstance(password, str) else ""

    error = validate_registration(nama, email, no_telepon, password)
    if error:
        return jsonify({"message": error}), 400

    password_hash = generate_password_hash(password)

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO users (
                        nama,
                        email,
                        no_telepon,
                        password_hash
                    )
                    VALUES (%s, %s, %s, %s)
                    RETURNING id_user, nama, email, role;
                """, (nama, email, no_telepon, password_hash))

                user = cur.fetchone()

        return jsonify({
            "message": "Registrasi berhasil.",
            "user": user
        }), 201

    except Exception as e:
        if "unique" in str(e).lower():
            return jsonify({
                "message": "Email sudah terdaftar."
            }), 409

        log.exception("Registrasi gagal")

        return jsonify({
            "message": "Terjadi kesalahan pada server."
        }), 500


# ==========================================
# PROSES LOGIN
# ==========================================

@auth_bp.route("/login", methods=["POST"])
@rate_limit(
    "login-ip", limit=20, window=60, key=by_ip,
    message="Terlalu banyak percobaan login dari perangkat ini. Tunggu 1 menit lalu coba lagi.",
)
@rate_limit(
    "login-akun", limit=5, window=60, key=by_ip_and_email,
    message="Terlalu banyak percobaan login untuk akun ini. Tunggu 1 menit lalu coba lagi.",
)
def login():
    data = _json_body()

    email = _text(data, "email").lower()
    password = data.get("password")
    password = password if isinstance(password, str) else ""

    if not email or not password:
        return jsonify({
            "message": "Email dan password wajib diisi."
        }), 400

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id_user, nama, email, password_hash, role
                FROM users
                WHERE email = %s AND status_akun = 'aktif';
            """, (email,))

            user = cur.fetchone()

    if not user or not check_password_hash(
        user["password_hash"], password
    ):
        return jsonify({
            "message": "Email atau password salah."
        }), 401

    session.clear()
    session["user_id"] = user["id_user"]
    session["nama"] = user["nama"]
    session["role"] = user["role"]

    return jsonify({
        "message": "Login berhasil.",
        "redirect_url": home_for_role(user["role"]),
        "user": {
            "id_user": user["id_user"],
            "nama": user["nama"],
            "email": user["email"],
            "role": user["role"]
        }
    }), 200


# ==========================================
# LOGOUT
# ==========================================

@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()

    return jsonify({
        "message": "Logout berhasil."
    }), 200


# ==========================================
# CEK SESSION
# ==========================================

@auth_bp.route("/me", methods=["GET"])
@login_required
def me():
    return jsonify({
        "message": "Session aktif.",
        "user": {
            "id_user": session["user_id"],
            "nama": session["nama"],
            "role": session["role"]
        }
    }), 200