"""Uji poin 03 Keamanan: header, asal request, error umum, validasi input."""
import importlib

import pytest

from app.routes.auth import validate_registration


# ---------- konfigurasi debug ----------

@pytest.fixture(autouse=True)
def _restore_config():
    yield
    import app.config as config
    importlib.reload(config)


def _reload_config(monkeypatch, **env):
    import dotenv
    # Jangan baca .env lokal: uji hanya variabel yang diatur di sini.
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    for key in ("FLASK_DEBUG", "VERCEL"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    import app.config as config
    return importlib.reload(config).Config


def test_debug_off_by_default(monkeypatch):
    assert _reload_config(monkeypatch).DEBUG is False


def test_debug_on_only_when_explicit(monkeypatch):
    assert _reload_config(monkeypatch, FLASK_DEBUG="true").DEBUG is True


def test_debug_never_on_vercel(monkeypatch):
    cfg = _reload_config(monkeypatch, FLASK_DEBUG="true", VERCEL="1")
    assert cfg.DEBUG is False
    assert cfg.SESSION_COOKIE_SECURE is True


# ---------- header keamanan ----------

def test_security_headers_present(client):
    response = client.get("/auth/login")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert "Referrer-Policy" in response.headers


# ---------- asal request (CSRF ringan) ----------

def test_cross_site_post_rejected(client):
    response = client.post(
        "/auth/login",
        json={"email": "a@b.co", "password": "x"},
        headers={"Origin": "https://situs-jahat.example"},
    )
    assert response.status_code == 403
    assert response.get_json()["success"] is False


def test_null_origin_rejected(client):
    response = client.post(
        "/auth/login", json={}, headers={"Origin": "null"}
    )
    assert response.status_code == 403


def test_same_origin_post_allowed(client):
    # Lolos pemeriksaan asal; berhenti di validasi (400), bukan 403.
    response = client.post(
        "/auth/login", json={}, headers={"Origin": "http://localhost"}
    )
    assert response.status_code == 400


def test_midtrans_webhook_exempt_from_origin_check(client):
    response = client.post(
        "/midtrans/notification",
        json={},
        headers={"Origin": "https://api.midtrans.com"},
    )
    # Ditolak karena signature, bukan karena asal request.
    assert response.get_json()["message"] == "Signature tidak valid."


# ---------- error umum tanpa detail internal ----------

def test_404_json(client):
    response = client.get(
        "/tidak-ada", headers={"Accept": "application/json"}
    )
    assert response.status_code == 404
    assert response.get_json()["success"] is False


def test_500_hides_details(app, client):
    app.config["PROPAGATE_EXCEPTIONS"] = False

    @app.route("/_boom")
    def boom():
        raise RuntimeError("rahasia-internal")

    response = client.get("/_boom")
    assert response.status_code == 500
    assert b"rahasia-internal" not in response.data
    assert b"Traceback" not in response.data


# ---------- validasi registrasi (di server) ----------

@pytest.mark.parametrize("nama,email,telp,password,pesan", [
    ("", "a@b.co", None, "12345678", "wajib diisi"),
    ("Budi", "bukan-email", None, "12345678", "email"),
    ("x" * 101, "a@b.co", None, "12345678", "Nama maksimal"),
    ("Budi", "a@b.co", "12ab", "12345678", "telepon"),
    ("Budi", "a@b.co", None, "pendek", "minimal 8"),
    ("Budi", "a@b.co", None, "p" * 129, "maksimal"),
])
def test_validate_registration_rejects(nama, email, telp, password, pesan):
    assert pesan in validate_registration(nama, email, telp, password)


def test_validate_registration_accepts_valid():
    assert validate_registration(
        "Budi", "budi@contoh.id", "081234567890", "rahasia123"
    ) is None


def test_register_non_string_input_is_400_not_500(client):
    response = client.post(
        "/auth/register",
        json={"nama": 123, "email": ["x"], "password": None},
    )
    assert response.status_code == 400


def test_register_non_object_json_is_400(client):
    response = client.post("/auth/register", json=["bukan", "objek"])
    assert response.status_code == 400


def test_login_non_string_input_is_400(client):
    response = client.post(
        "/auth/login", json={"email": 5, "password": {"a": 1}}
    )
    assert response.status_code == 400
