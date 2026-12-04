from functools import wraps
from flask import session, jsonify, redirect, url_for, abort


def login_required(func):
    """Untuk endpoint API: balas JSON 401 bila belum login."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "message": "Silakan login terlebih dahulu."
            }), 401

        return func(*args, **kwargs)

    return wrapper


def login_required_page(func):
    """Untuk halaman HTML: arahkan ke halaman login bila belum login."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login_page"))

        return func(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    """Untuk endpoint API: JSON 401 bila belum login, 403 bila peran tidak diizinkan."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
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
            if "user_id" not in session:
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
