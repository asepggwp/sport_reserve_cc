import hashlib
from contextlib import contextmanager
from decimal import Decimal

import pytest

import app.routes.midtrans as midtrans

KUNCI = "kunci-uji"
ORDER_ID = "RSV-20261221-F22355-E43B"


def notifikasi(**kw):
    data = {
        "order_id": ORDER_ID,
        "status_code": "200",
        "gross_amount": "100000.00",
        "transaction_status": "settlement",
        "transaction_id": "trx-1",
        "payment_type": "qris",
        "fraud_status": "accept",
    }
    data.update(kw)
    raw = data["order_id"] + data["status_code"] + data["gross_amount"] + KUNCI
    data.setdefault(
        "signature_key", hashlib.sha512(raw.encode("utf-8")).hexdigest()
    )
    return data


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._one = None
        self._all = []

    def execute(self, sql, params=None):
        self.db.calls.append((sql, params))
        if "FOR UPDATE OF p, r" in sql and params[0].startswith("payment_notif_test"):
            self._one = None
        elif "FOR UPDATE OF p, r" in sql:
            self._one = {
                "id_pembayaran": 5,
                "status_pembayaran": "menunggu",
                "jumlah_pembayaran": Decimal("100000"),
                "id_reservasi": 13,
                "status_reservasi": "ditahan",
            }
        elif "INSERT INTO pembayaran_log" in sql:
            self._one = {"id_log": 6}
        elif "event_reference LIKE 'snap:" in sql:
            self._all = [{"order_id": ORDER_ID}]
        else:
            self._one = None

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._all

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeDb:
    def __init__(self):
        self.calls = []

    def cursor(self):
        return FakeCursor(self)

    def params_of(self, needle):
        return [p for sql, p in self.calls if needle in sql]


@pytest.fixture
def db(monkeypatch, app):
    fake = FakeDb()

    @contextmanager
    def connection():
        yield fake

    monkeypatch.setattr(midtrans, "get_db_connection", connection)
    app.config.update(MIDTRANS_SIGNATURE_KEY=KUNCI, MIDTRANS_SERVER_KEY=KUNCI)
    return fake


def payload_log(db):
    (params,) = db.params_of("INSERT INTO pembayaran_log")
    return params[4].obj


def keterangan_log(db):
    (params,) = db.params_of("INSERT INTO reservasi_log")
    return params[2]


def test_webhook_dicatat_sebagai_webhook(app, db):
    response = app.test_client().post(
        "/midtrans/notification", json=notifikasi()
    )

    assert response.status_code == 200
    payload = payload_log(db)
    assert payload["_sumber"] == "webhook"
    assert payload["order_id"] == ORDER_ID
    assert keterangan_log(db) == "Pembayaran otomatis via Midtrans (qris, webhook)."


def test_webhook_signature_salah_tidak_menyentuh_database(app, db):
    response = app.test_client().post(
        "/midtrans/notification",
        json=notifikasi(signature_key="palsu"),
    )

    assert response.status_code == 403
    assert db.calls == []


def test_status_api_dicatat_sebagai_status_api(app, db, monkeypatch):
    data = notifikasi()
    del data["signature_key"]
    monkeypatch.setattr(
        midtrans, "_get_transaction_status",
        lambda server_key, is_production, order_id: dict(data),
    )

    with app.app_context():
        assert midtrans._sync_from_midtrans(13) is True

    assert payload_log(db)["_sumber"] == "status_api"
    assert keterangan_log(db) == (
        "Pembayaran otomatis via Midtrans (qris, Status API)."
    )


def test_payload_asli_tidak_diubah(app, db):
    data = notifikasi()
    with app.test_request_context():
        midtrans._process_event(data, midtrans.SUMBER_WEBHOOK)

    assert "_sumber" not in data


def test_notifikasi_uji_dashboard_dijawab_200_tanpa_menulis(app, db):
    # Tombol "Test notification" Midtrans mengirim order fiktif.
    response = app.test_client().post(
        "/midtrans/notification",
        json=notifikasi(order_id="payment_notif_test_G123_abc"),
    )

    assert response.status_code == 200
    assert db.params_of("INSERT") == []
    assert db.params_of(" SET ") == []
