"""T-01: akun yang dinonaktifkan atau dihapus tidak boleh lanjut memakai sesi lama."""
import pytest

pytestmark = pytest.mark.akun_asli


def masuk(client, role="customer"):
    with client.session_transaction() as s:
        s.update(user_id=7, nama="Uji", role=role)


def akun(monkeypatch, hasil):
    monkeypatch.setattr("app.utils.cari_akun", lambda user_id: hasil)


def test_akun_aktif_tetap_valid(app, monkeypatch):
    from app.utils import sesi_valid

    akun(monkeypatch, {"role": "front_office", "status_akun": "aktif"})
    with app.test_request_context():
        from flask import session

        session.update(user_id=7, role="front_office")
        assert sesi_valid() is True


@pytest.mark.parametrize("url", ["/notifications", "/reservations/"])
def test_akun_nonaktif_ditolak(client, monkeypatch, url):
    akun(monkeypatch, {"role": "customer", "status_akun": "nonaktif"})
    masuk(client)
    response = client.get(url)
    assert response.status_code in (401, 302)
    with client.session_transaction() as s:
        assert "user_id" not in s


def test_akun_dihapus_ditolak(client, monkeypatch):
    akun(monkeypatch, None)
    masuk(client, "admin")
    assert client.get("/admin/dashboard").status_code == 302


def test_staf_nonaktif_ditolak_di_api(client, monkeypatch):
    akun(monkeypatch, {"role": "admin", "status_akun": "nonaktif"})
    masuk(client, "admin")
    assert client.post("/admin/staff/", json={}).status_code == 401


def test_peran_diambil_dari_database(client, monkeypatch):
    akun(monkeypatch, {"role": "customer", "status_akun": "aktif"})
    masuk(client, "admin")  # sesi lama bilang admin, database bilang customer
    assert client.get("/admin/dashboard").status_code == 403
