"""T-05, T-11, T-12: isian bertipe salah ditolak 400, bukan 500."""
import pytest


def masuk(client, role):
    with client.session_transaction() as s:
        s.update(user_id=1, nama="Uji", role=role)


@pytest.mark.parametrize("isi", [[1, 2], "teks", 5, None])
def test_isi_bukan_objek_staf_400(client, isi):
    masuk(client, "admin")
    assert client.post("/admin/staff/", json=isi).status_code == 400


@pytest.mark.parametrize("isi", [[1, 2], "teks", 5])
def test_status_staf_isi_bukan_objek_400(client, isi):
    masuk(client, "admin")
    assert client.post("/admin/staff/2/status", json=isi).status_code == 400


@pytest.mark.parametrize("isi", [[1, 2], "teks"])
def test_tolak_pembayaran_isi_bukan_objek_400(client, isi):
    masuk(client, "admin")
    assert client.post("/admin/reservations/1/reject", json=isi).status_code == 400


@pytest.mark.parametrize("isi", [[1, 2], "teks"])
def test_webhook_isi_bukan_objek_403_bukan_500(client, isi):
    assert client.post("/midtrans/notification", json=isi).status_code == 403


@pytest.mark.parametrize("email", ["x@", "x@y", "a b@c.d", "@c.d"])
def test_email_staf_tidak_valid(client, email):
    masuk(client, "admin")
    r = client.post("/admin/staff/", json={"nama": "A", "email": email, "password": "12345678", "role": "front_office"})
    assert r.status_code == 400


def test_nama_staf_terlalu_panjang(client):
    masuk(client, "admin")
    r = client.post("/admin/staff/", json={"nama": "n" * 150, "email": "a@b.co", "password": "12345678", "role": "front_office"})
    assert r.status_code == 400


@pytest.mark.parametrize("kunci,nilai", [
    ("duration", "NaN"), ("duration", "Infinity"), ("duration", "1e999999"),
    ("field_id", "abc"), ("field_id", 10**30), ("field_id", [1]),
])
def test_pemesanan_tipe_salah_400(client, kunci, nilai):
    masuk(client, "customer")
    body = {"channel": "MIDTRANS_QRIS", "field_id": 1, "date": "2099-01-01",
            "start_time": "10:00", "end_time": "11:00", "duration": 1}
    body[kunci] = nilai
    assert client.post("/reservations/confirm", json=body).status_code == 400
