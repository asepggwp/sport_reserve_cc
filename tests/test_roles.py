"""Tes hak akses per peran: tamu, pelanggan, front office, manager."""
import pytest
from flask import Flask

from app.utils import home_for_role, roles_required


def masuk_sebagai(client, role):
    with client.session_transaction() as s:
        s.update(user_id=1, nama="Uji", role=role)


# (alamat halaman, peran yang TIDAK boleh membukanya)
HALAMAN_TERTUTUP = [
    ("/admin/dashboard", ("customer", "front_office")),
    ("/admin/reservations", ("customer", "front_office")),
    ("/admin/reservations/1", ("customer", "front_office")),
    ("/admin/staff/", ("customer", "front_office")),
    ("/admin/reports/", ("customer", "front_office")),
    ("/fo/", ("customer", "admin")),
    ("/fo/reservations", ("customer", "admin")),
    ("/fo/reservations/1", ("customer", "admin")),
]

KASUS_DITOLAK = [
    (url, role) for url, roles in HALAMAN_TERTUTUP for role in roles
]


@pytest.mark.parametrize("url,role", KASUS_DITOLAK)
def test_peran_salah_ditolak_403(client, url, role):
    masuk_sebagai(client, role)
    assert client.get(url).status_code == 403


@pytest.mark.parametrize("url", [url for url, _ in HALAMAN_TERTUTUP])
def test_tamu_dialihkan_ke_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_halaman_403_memakai_tampilan_ramah(client):
    masuk_sebagai(client, "front_office")
    response = client.get("/admin/dashboard")
    assert response.status_code == 403
    assert "Akses Ditolak" in response.get_data(as_text=True)


# ---------- API verifikasi pembayaran: manager dan front office ----------

@pytest.mark.parametrize("aksi", ["verify", "reject"])
def test_api_verifikasi_tamu_401(client, aksi):
    response = client.post("/admin/reservations/1/" + aksi)
    assert response.status_code == 401


@pytest.mark.parametrize("aksi", ["verify", "reject"])
def test_api_verifikasi_pelanggan_403(client, aksi):
    masuk_sebagai(client, "customer")
    response = client.post("/admin/reservations/1/" + aksi)
    assert response.status_code == 403


@pytest.mark.parametrize("role", ["admin", "front_office"])
def test_api_verifikasi_diizinkan_untuk_staf(client, monkeypatch, role):
    # Dummy: yang diuji hanya izin akses, bukan proses di database.
    monkeypatch.setattr(
        "app.routes.admin._review_payment",
        lambda reservation_id, approve, note=None: ("ok", 200),
    )
    masuk_sebagai(client, role)
    response = client.post("/admin/reservations/1/verify")
    assert response.status_code == 200


# ---------- API akun staf: hanya manager ----------

@pytest.mark.parametrize("role", ["customer", "front_office"])
def test_api_akun_staf_hanya_manager(client, role):
    masuk_sebagai(client, role)
    assert client.post("/admin/staff/", json={}).status_code == 403
    assert (
        client.post("/admin/staff/2/status", json={"status": "nonaktif"})
        .status_code == 403
    )


def test_manager_tidak_bisa_menonaktifkan_akun_sendiri(client):
    with client.session_transaction() as s:
        s.update(user_id=2, nama="Manager", role="admin")
    response = client.post("/admin/staff/2/status", json={"status": "nonaktif"})
    assert response.status_code == 400


# ---------- dekorator dan pengalihan ----------

def test_dekorator_roles_required():
    app = Flask(__name__)
    app.secret_key = "uji"

    @app.route("/api")
    @roles_required("admin", "front_office")
    def api():
        return "ok"

    client = app.test_client()
    assert client.get("/api").status_code == 401

    masuk_sebagai(client, "customer")
    assert client.get("/api").status_code == 403

    masuk_sebagai(client, "front_office")
    assert client.get("/api").status_code == 200


def test_home_for_role(app):
    with app.test_request_context():
        assert home_for_role("admin") == "/admin/dashboard"
        assert home_for_role("front_office") == "/fo/"
        assert home_for_role("customer") == "/"
