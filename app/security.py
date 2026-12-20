"""Pengamanan lapisan HTTP: header keamanan dan pemeriksaan asal request.

- Header keamanan ditambahkan ke setiap respons.
- Request yang mengubah data (POST/PUT/PATCH/DELETE) dari situs lain
  ditolak (perlindungan CSRF ringan, melengkapi cookie SameSite=Lax).
  Webhook Midtrans dikecualikan karena dipanggil server Midtrans dan
  diamankan dengan signature.
"""
import logging
from urllib.parse import urlsplit

from flask import jsonify, request

log = logging.getLogger(__name__)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
ORIGIN_EXEMPT_PATHS = {"/midtrans/notification"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def _same_origin(url):
    parts = urlsplit(url)
    return parts.netloc == request.host


def _check_origin():
    if request.method not in UNSAFE_METHODS:
        return None
    if request.path in ORIGIN_EXEMPT_PATHS:
        return None

    source = request.headers.get("Origin") or request.headers.get("Referer")

    # Tanpa Origin/Referer (klien non-browser, mis. test atau curl) tetap
    # diizinkan; browser modern selalu mengirim Origin lintas situs.
    if source is None:
        return None

    if source != "null" and _same_origin(source):
        return None

    return _reject(source)


def _reject(source):
    log.warning(
        "Request %s %s ditolak: asal %s tidak cocok dengan host %s",
        request.method, request.path, source, request.host,
    )
    return jsonify({
        "success": False,
        "message": "Permintaan ditolak karena berasal dari situs lain.",
    }), 403


def _add_headers(response):
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.is_secure:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000"
        )
    return response


def register_security(app):
    app.before_request(_check_origin)
    app.after_request(_add_headers)
