import pytest
# Pengaman T-16: kolom di front_office.py harus sama dengan skema database.
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_nama_kolom_jam_sesuai_skema():
    kode = (ROOT / "app/routes/front_office.py").read_text(encoding="utf-8")
    skema = (ROOT / "database/schema.sql").read_text(encoding="utf-8")
    assert '"jam_selesai"' in skema
    assert not re.search(r"jam_selesi\b", kode)


# ---- Metode pembayaran booking offline (tunai / QRIS / BCA VA) ----
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal

import app.routes.front_office as fo_module


class _Kursor:
    def __init__(self, log):
        self.log = log
        self._hasil = None

    def execute(self, sql, params=None):
        self.log.append((" ".join(sql.split()), params))
        s = " ".join(sql.split())
        if "FROM users" in s:
            self._hasil = None
        elif "FROM lapangan" in s:
            self._hasil = {"id_lapangan": 1}
        elif "FROM reservasi" in s and s.startswith("SELECT jam_mulai"):
            self._hasil = None
            self._banyak = []
        elif s.startswith("INSERT INTO reservasi"):
            self._hasil = {"id_reservasi": 77}
        else:
            self._hasil = None

    def fetchone(self):
        return self._hasil

    def fetchall(self):
        return []


def _pasang(monkeypatch):
    log = []

    @contextmanager
    def fake_conn():
        class Conn:
            @contextmanager
            def cursor(self_inner):
                yield _Kursor(log)

        yield Conn()

    monkeypatch.setattr(fo_module, "get_db_connection", fake_conn)
    monkeypatch.setattr(fo_module, "_expire_holds", lambda cur: None)
    monkeypatch.setattr(
        fo_module, "_get_tariff",
        lambda *a, **k: {"harga_per_jam": Decimal("100000")},
    )
    monkeypatch.setattr(
        fo_module, "_sekarang_wib", lambda: datetime(2020, 1, 1, 0, 0)
    )
    return log


def _kirim(client, **extra):
    with client.session_transaction() as s:
        s.update(user_id=9, nama="Kasir", role="front_office")
    besok = (date.today() + timedelta(days=3)).isoformat()
    body = {
        "field_id": 1, "tanggal": besok, "start_time": "10:00",
        "end_time": "11:00", "nama": "Budi", "no_telepon": "0812",
    }
    body.update(extra)
    return client.post("/fo/offline-booking", json=body)


def test_offline_tunai_langsung_dikonfirmasi(client, monkeypatch):
    log = _pasang(monkeypatch)
    res = _kirim(client)
    assert res.status_code == 201
    assert res.get_json()["requires_payment"] is False
    insert = [p for s, p in log if s.startswith("INSERT INTO reservasi")][0]
    assert "dikonfirmasi" in insert and True in insert
    assert not any(s.startswith("INSERT INTO pembayaran") for s, _ in log)


@pytest.mark.parametrize("kanal", ["MIDTRANS_QRIS", "MIDTRANS_BCA_VA"])
def test_offline_midtrans_ditahan_dengan_pembayaran(client, monkeypatch, kanal):
    log = _pasang(monkeypatch)
    res = _kirim(client, metode=kanal)
    assert res.status_code == 201
    data = res.get_json()
    assert data["requires_payment"] is True
    assert data["reservation"]["id"] == 77
    insert = [p for s, p in log if s.startswith("INSERT INTO reservasi")][0]
    assert "ditahan" in insert and False in insert
    bayar = [p for s, p in log if s.startswith("INSERT INTO pembayaran")][0]
    assert kanal in bayar


def test_offline_metode_tidak_dikenal_ditolak(client, monkeypatch):
    _pasang(monkeypatch)
    assert _kirim(client, metode="CRYPTO").status_code == 400
