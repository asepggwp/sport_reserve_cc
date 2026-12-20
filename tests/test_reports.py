import csv
import io
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal

import pytest

import app.routes.admin_reports as reports


def masuk_sebagai(client, role):
    with client.session_transaction() as s:
        s.update(user_id=1, nama="Uji", role=role)


def trx(**kw):
    row = {
        "id_reservasi": 1,
        "tanggal": date(2026, 12, 21),
        "jam_mulai": time(8, 0),
        "jam_selesai": time(9, 0),
        "total_harga": Decimal("100000"),
        "status_reservasi": "dikonfirmasi",
        "nama_lapangan": "Lapangan Futsal 3",
        "nama_pelanggan": "Budi",
        "kode_transaksi": "RSV-20261221-F22355",
        "metode_pembayaran": "MIDTRANS",
        "channel_pembayaran": "MIDTRANS_QRIS",
        "paid_wib": datetime(2026, 12, 20, 15, 43, 13),
        "diverifikasi_oleh": None,
        "order_id": "RSV-20261221-F22355-E43B",
    }
    row.update(kw)
    return row


MIDTRANS = trx()
MANUAL = trx(
    id_reservasi=2,
    total_harga=Decimal("200000"),
    nama_lapangan="Lapangan 1",
    kode_transaksi="RSV-20261124-B476F8",
    metode_pembayaran="QRIS",
    channel_pembayaran="OVO",
    paid_wib=datetime(2026, 11, 23, 14, 19, 52),
    diverifikasi_oleh="Front Office 1",
    order_id=None,
)


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._rows = []

    def execute(self, sql, params=None):
        self.db.calls.append((sql, params))
        if "FROM pembayaran_log" in sql:
            self._rows = [dict(r) for r in self.db.transactions]
        elif "GROUP BY r.status_reservasi" in sql:
            self._rows = self.db.status_rows
        elif "FROM lapangan l" in sql:
            self._rows = self.db.field_rows
        else:
            self._rows = []

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeDb:
    def __init__(self, transactions):
        self.transactions = transactions
        self.calls = []
        revenue = sum(t["total_harga"] for t in transactions)
        self.status_rows = [
            {"status_reservasi": "dikonfirmasi",
             "jumlah": len(transactions), "nilai": revenue},
            {"status_reservasi": "menunggu",
             "jumlah": 3, "nilai": Decimal("300000")},
        ]
        self.field_rows = []

    def cursor(self):
        return FakeCursor(self)


@pytest.fixture
def fake_db(monkeypatch):
    holder = {}

    def install(transactions):
        db = FakeDb(transactions)
        holder["db"] = db

        @contextmanager
        def connection():
            yield db

        monkeypatch.setattr(reports, "get_db_connection", connection)
        monkeypatch.setattr(reports, "_expire_holds", lambda cur: None)
        return db

    return install


# ---------------------------------------------------------------- helper

@pytest.mark.parametrize("row,expected", [
    (MIDTRANS, reports.JENIS_GATEWAY),
    (trx(metode_pembayaran=None, channel_pembayaran="MIDTRANS_GOPAY"),
     reports.JENIS_GATEWAY),
    (MANUAL, reports.JENIS_MANUAL),
    (trx(kode_transaksi=None, metode_pembayaran=None,
         channel_pembayaran=None), reports.JENIS_TANPA_DATA),
])
def test_payment_type(row, expected):
    assert reports.payment_type(row) == expected


@pytest.mark.parametrize("channel,expected", [
    ("MIDTRANS_QRIS", "QRIS"),
    ("MIDTRANS_BANK_TRANSFER", "BANK TRANSFER"),
    ("OVO", "OVO"),
    (None, "-"),
])
def test_channel_label(channel, expected):
    assert reports.channel_label({"channel_pembayaran": channel}) == expected


def test_verified_by():
    assert reports.verified_by(MIDTRANS) == "Otomatis (Midtrans)"
    assert reports.verified_by(MANUAL) == "Front Office 1"


def test_summary_total_sama_dengan_pendapatan():
    rows = [MIDTRANS, MANUAL, trx(id_reservasi=3)]
    summary = reports.summarize_by_method(rows)

    assert sum(g["nilai"] for g in summary) == Decimal("400000")
    assert sum(g["jumlah"] for g in summary) == 3
    midtrans = next(g for g in summary if g["jenis"] == reports.JENIS_GATEWAY)
    assert (midtrans["channel"], midtrans["jumlah"]) == ("QRIS", 2)
    assert midtrans["nilai"] == Decimal("200000")
    assert midtrans["persen"] == 50


def test_summary_kosong():
    assert reports.summarize_by_method([]) == []


def test_csv_mencegah_formula_injection():
    jahat = trx(nama_pelanggan="=HYPERLINK(\"http://x\")",
                nama_lapangan="+1+1", kode_transaksi="@SUM(A1)")
    data = list(csv.reader(io.StringIO(reports.transactions_csv([jahat]))))

    row = data[1]
    assert row[3].startswith("'=")
    assert row[4].startswith("'+")
    assert row[0].startswith("'@")


def test_csv_tanda_strip_tunggal_tidak_diubah():
    kosong = trx(metode_pembayaran=None, channel_pembayaran=None,
                 diverifikasi_oleh=None, kode_transaksi="RSV-X")
    row = list(csv.reader(io.StringIO(reports.transactions_csv([kosong]))))[1]
    assert row[8:10] == ["-", "-"]


# ---------------------------------------------------------------- halaman

def test_laporan_menampilkan_metode_dan_transaksi(client, fake_db):
    fake_db([MIDTRANS, MANUAL])
    masuk_sebagai(client, "admin")

    response = client.get("/admin/reports/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Pendapatan per Metode Pembayaran" in html
    assert reports.JENIS_GATEWAY in html
    assert reports.JENIS_MANUAL in html
    assert "Rp300.000" in html
    assert "Rp100.000 lewat Midtrans" in html
    assert "RSV-20261221-F22355-E43B" in html
    assert "Otomatis (Midtrans)" in html
    assert "Front Office 1" in html
    assert "/admin/reports/transaksi.csv?periode=30" in html


def test_laporan_tanpa_transaksi(client, fake_db):
    fake_db([])
    masuk_sebagai(client, "admin")

    html = client.get("/admin/reports/?periode=7").get_data(as_text=True)

    assert "Belum ada transaksi pada periode ini." in html
    assert "Belum ada pendapatan pada periode ini." in html


def test_periode_tidak_dikenal_kembali_ke_30_hari(client, fake_db):
    db = fake_db([MIDTRANS])
    masuk_sebagai(client, "admin")

    client.get("/admin/reports/transaksi.csv?periode=99;DROP")

    sql, params = db.calls[-1]
    assert params == (30,)
    assert "DROP" not in sql


def test_unduh_csv(client, fake_db):
    db = fake_db([MIDTRANS, MANUAL])
    masuk_sebagai(client, "admin")

    response = client.get("/admin/reports/transaksi.csv?periode=semua")

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "transaksi-sportreserve-semua.csv" in (
        response.headers["Content-Disposition"]
    )
    assert response.headers["Cache-Control"] == "no-store"
    assert db.calls[-1][1] == ()

    text = response.get_data(as_text=True).lstrip("\ufeff")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][0] == "Kode transaksi"
    assert rows[1][:3] == [
        "RSV-20261221-F22355", "RSV-20261221-F22355-E43B",
        "2026-12-20 15:43:13",
    ]
    assert rows[1][7:] == [
        reports.JENIS_GATEWAY, "QRIS", "Otomatis (Midtrans)", "100000",
    ]
    assert rows[2][1] == ""
    assert rows[2][9] == "Front Office 1"


@pytest.mark.parametrize("role", ["customer", "front_office"])
def test_csv_hanya_untuk_manager(client, role):
    masuk_sebagai(client, role)
    assert client.get("/admin/reports/transaksi.csv").status_code == 403


def test_csv_tamu_dialihkan_ke_login(client):
    response = client.get("/admin/reports/transaksi.csv")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
