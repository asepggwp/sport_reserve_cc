from functools import wraps
from flask import session, jsonify, redirect, url_for, abort, request

from app.database import get_db_connection


def cari_akun(user_id):
    """Ambil peran dan status akun terbaru dari database (satu baris)."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT role, status_akun FROM users WHERE id_user = %s;",
                (user_id,),
            )
            return cur.fetchone()


def json_body():
    """Body JSON sebagai dict; bentuk lain (list, teks, kosong) dianggap kosong."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def sesi_valid():
    """True bila sesi punya akun yang masih ada dan aktif.

    Dicek ke database di setiap permintaan, jadi akun yang dinonaktifkan atau
    dihapus langsung kehilangan akses, dan perubahan peran langsung berlaku.
    """
    user_id = session.get("user_id")

    if user_id is None:
        return False

    akun = cari_akun(user_id)

    if akun is None or akun["status_akun"] != "aktif":
        session.clear()
        return False

    if session.get("role") != akun["role"]:
        session["role"] = akun["role"]

    return True


def login_required(func):
    """Untuk endpoint API: balas JSON 401 bila belum login."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not sesi_valid():
            return jsonify({
                "message": "Silakan login terlebih dahulu."
            }), 401

        return func(*args, **kwargs)

    return wrapper


def login_required_page(func):
    """Untuk halaman HTML: arahkan ke halaman login bila belum login."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not sesi_valid():
            return redirect(url_for("auth.login_page"))

        return func(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    """Untuk endpoint API: JSON 401 bila belum login, 403 bila peran tidak diizinkan."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not sesi_valid():
                return jsonify({
                    "message": "Silakan login terlebih dahulu."
                }), 401

            if session.get("role") not in roles:
                return jsonify({
                    "message": "Anda tidak memiliki akses untuk fitur ini."
                }), 403

            return func(*args, **kwargs)

        return wrapper

    return decorator


def roles_required_page(*roles):
    """Untuk halaman HTML: ke login bila belum login, 403 bila peran tidak diizinkan."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not sesi_valid():
                return redirect(url_for("auth.login_page"))

            if session.get("role") not in roles:
                abort(403)

            return func(*args, **kwargs)

        return wrapper

    return decorator


def admin_required(func):
    """Hanya manager (peran 'admin'). Dipertahankan agar kode lama tidak berubah."""
    return roles_required("admin")(func)


def admin_required_page(func):
    """Halaman khusus manager (peran 'admin')."""
    return roles_required_page("admin")(func)


def home_for_role(role):
    """Halaman awal setelah login, sesuai peran."""
    from flask import url_for

    if role == "admin":
        return url_for("admin.dashboard")
    if role == "front_office":
        return url_for("front_office.dashboard")
    return url_for("home")
