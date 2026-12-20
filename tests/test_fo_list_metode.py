import re
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal

import pytest

import app.routes.front_office as fo_module


def masuk_sebagai(client, role):
    with client.session_transaction() as s:
        s.update(user_id=1, nama="Uji", role=role)


def reservasi(rid, kode, **kw):
    row = {
        "id_reservasi": rid,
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
        "id_pembayaran": rid,
        "kode_transaksi": kode,
        "status_pembayaran": "berhasil",
        "bukti_object_key": None,
        "catatan_admin": None,
        "channel_pembayaran": None,
        "metode_pembayaran": None,
        "diverifikasi_wib": None,
    }
    row.update(kw)
    return row


ROWS = [
    reservasi(13, "RSV-MIDTRANS-QRIS", channel_pembayaran="MIDTRANS_QRIS",
              metode_pembayaran="MIDTRANS"),
    reservasi(15, "RSV-MIDTRANS-LAMA", channel_pembayaran="OVO",
              metode_pembayaran="MIDTRANS"),
    reservasi(11, "RSV-MANUAL-OVO", channel_pembayaran="OVO",
              metode_pembayaran="QRIS"),
    reservasi(9, "RSV-TANPA-BAYAR", kode_transaksi=None,
              status_pembayaran=None, id_pembayaran=None),
]


class FakeCursor:
    def __init__(self):
        self._rows = []

    def execute(self, sql, params=None):
        if "GROUP BY status_reservasi" in sql:
            self._rows = [{"status_reservasi": "dikonfirmasi", "jumlah": 4}]
        elif "FROM reservasi r" in sql:
            self._rows = ROWS
        else:
            self._rows = []

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def daftar(monkeypatch, client):
    class Conn:
        def cursor(self):
            return FakeCursor()

    @contextmanager
    def connection():
        yield Conn()

    monkeypatch.setattr(fo_module, "get_db_connection", connection)
    monkeypatch.setattr(fo_module, "_expire_holds", lambda cur: None)
    monkeypatch.setattr(fo_module, "get_fields", lambda: [])  # halaman kini memuat daftar lapangan
    masuk_sebagai(client, "front_office")
    response = client.get("/fo/reservations?status=semua")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def sel_metode(html, rid):
    """Teks kolom Metode (kolom ke-6) pada baris reservasi rid."""
    for row in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        if "/fo/reservations/{}\"".format(rid) in row:
            cells = re.findall(r"<td>(.*?)</td>", row, re.S)
            return " ".join(re.sub(r"<[^>]+>", " ", cells[5]).split())
    raise AssertionError("baris #{} tidak ditemukan".format(rid))


def test_header_kolom_metode(daftar):
    assert re.search(r"<th>Total</th>\s*<th>Metode</th>", daftar)


@pytest.mark.parametrize("rid,expected", [
    (13, "Midtrans QRIS"),
    (15, "Midtrans OVO"),
    (11, "Transfer manual OVO"),
    (9, "-"),
])
def test_isi_kolom_metode(daftar, rid, expected):
    assert sel_metode(daftar, rid) == expected
