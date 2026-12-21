from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal

import pytest

import app.routes.admin as admin_module
import app.routes.front_office as fo_module
from app.routes.reservations import _decorate

TEKS_BELUM_UNGGAH = "Pelanggan belum mengunggah bukti pembayaran."
TEKS_FO_TANPA_TRANSAKSI = "Tidak ada transaksi Midtrans untuk reservasi ini."


def masuk_sebagai(client, role):
    with client.session_transaction() as s:
        s.update(user_id=1, nama="Uji", role=role)


def reservasi(**kw):
    row = {
        "id_reservasi": 13,
        "nama_lapangan": "Lapangan Futsal 3",
        "nama_pelanggan": "Budi",
        "email": "budi@example.com",
        "no_telepon": "0812",
        "tanggal": date(2026, 12, 21),
        "jam_mulai": time(8, 0),
        "jam_selesai": time(9, 0),
        "durasi_jam": 1,
        "harga_per_jam": Decimal("100000"),
        "total_harga": Decimal("100000"),
        "status_reservasi": "dikonfirmasi",
        "dibuat_wib": datetime(2026, 12, 20, 15, 35),
        "id_pembayaran": 5,
        "kode_transaksi": "RSV-20261221-F22355",
        "status_pembayaran": "berhasil",
        "bukti_object_key": None,
        "catatan_admin": None,
        "channel_pembayaran": "MIDTRANS_QRIS",
        "metode_pembayaran": None,
        "diverifikasi_wib": None,
    }
    row.update(kw)
    return row


MANUAL = dict(channel_pembayaran="OVO", status_reservasi="menunggu",
              status_pembayaran="menunggu")


# ---------------------------------------------------------------- _decorate

@pytest.mark.parametrize("channel,is_midtrans,label", [
    ("MIDTRANS_QRIS", True, "QRIS"),
    ("MIDTRANS_BANK_TRANSFER", True, "BANK TRANSFER"),
    ("midtrans_gopay", True, "gopay"),
    ("OVO", False, ""),
    (None, False, ""),
])
def test_decorate_menandai_midtrans(channel, is_midtrans, label):
    item = _decorate(reservasi(channel_pembayaran=channel))
    assert item["is_midtrans"] is is_midtrans
    assert item["midtrans_channel"] == label


def test_decorate_metode_midtrans_dengan_channel_lama():
    # Channel tercatat OVO, tetapi pembayaran masuk lewat Midtrans.
    item = _decorate(reservasi(channel_pembayaran="OVO",
                               metode_pembayaran="MIDTRANS"))
    assert item["is_midtrans"] is True
    assert item["midtrans_channel"] == "OVO"


def test_decorate_tanpa_kolom_channel():
    row = reservasi()
    del row["channel_pembayaran"]
    assert _decorate(row)["is_midtrans"] is False


# ---------------------------------------------------------------- halaman

class FakeCursor:
    def __init__(self, row):
        self.row = row
        self._result = None

    def execute(self, sql, params=None):
        if "FROM reservasi_log" in sql:
            self._result = []
        elif "FROM pengaturan_pembayaran" in sql:
            self._result = None
        elif "FROM reservasi r" in sql:
            self._result = self.row
        else:
            self._result = None

    def fetchone(self):
        return self._result

    def fetchall(self):
        return self._result or []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def detail(monkeypatch, client):
    def open_page(role, url, row):
        class Conn:
            def cursor(self):
                return FakeCursor(row)

        @contextmanager
        def connection():
            yield Conn()

        for module in (fo_module, admin_module):
            monkeypatch.setattr(module, "get_db_connection", connection)
            monkeypatch.setattr(module, "_expire_holds", lambda cur: None)
        masuk_sebagai(client, role)
        response = client.get(url)
        assert response.status_code == 200
        return response.get_data(as_text=True)

    return open_page


HALAMAN = [
    ("front_office", "/fo/reservations/13"),
    ("admin", "/admin/reservations/13"),
]


@pytest.mark.parametrize("role,url", HALAMAN)
def test_midtrans_lunas_tidak_minta_bukti(detail, role, url):
    html = detail(role, url, reservasi())

    assert TEKS_BELUM_UNGGAH not in html
    assert "Pembayaran Midtrans" in html
    assert "Dibayar otomatis lewat Midtrans (QRIS)" in html


@pytest.mark.parametrize("role,url", HALAMAN)
def test_midtrans_belum_dibayar(detail, role, url):
    html = detail(role, url, reservasi(
        status_reservasi="ditahan", status_pembayaran="menunggu",
    ))

    assert TEKS_BELUM_UNGGAH not in html
    assert "status berubah otomatis" in html


@pytest.mark.parametrize("role,url", HALAMAN)
def test_midtrans_gagal(detail, role, url):
    html = detail(role, url, reservasi(
        status_reservasi="dibatalkan", status_pembayaran="gagal",
    ))

    assert TEKS_BELUM_UNGGAH not in html
    assert "tidak selesai" in html


@pytest.mark.parametrize("role,url", HALAMAN)
def test_manual_tanpa_bukti_tetap_seperti_semula(detail, role, url):
    html = detail(role, url, reservasi(**MANUAL))

    teks = TEKS_FO_TANPA_TRANSAKSI if role == "front_office" else TEKS_BELUM_UNGGAH
    assert teks in html
    assert "Pembayaran Midtrans" not in html
