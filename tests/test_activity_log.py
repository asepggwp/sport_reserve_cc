from datetime import datetime

import app.activity_log as activity_log
import app.routes.admin_logs as admin_logs


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.last = ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, query, params=None):
        self.last = " ".join(query.split())
        self.db.queries.append((self.last, params))

        if self.db.fail_insert and "INSERT INTO log_aktivitas" in self.last:
            raise RuntimeError("db down")

    def fetchone(self):
        return {"jumlah": self.db.total}

    def fetchall(self):
        if "SELECT DISTINCT aksi" in self.last:
            return [{"aksi": "verifikasi_pembayaran"}]

        if "SELECT DISTINCT u.id_user" in self.last:
            return [{"id_user": 5, "nama": "Admin SportReserve"}]

        return self.db.rows


class FakeConnection:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return FakeCursor(self.db)


class FakeDatabase:
    def __init__(self, rows=None, total=0):
        self.rows = rows or []
        self.total = total
        self.queries = []
        self.fail_insert = False

    def __call__(self):
        db = self

        class Context:
            def __enter__(self):
                return FakeConnection(db)

            def __exit__(self, *exc):
                return False

        return Context()


def _login_admin(client):
    with client.session_transaction() as session:
        session["user_id"] = 5
        session["role"] = "admin"
        session["nama"] = "Admin SportReserve"


def _row(index):
    return {
        "id_log": index,
        "id_user": 5,
        "role": "admin",
        "aksi": "verifikasi_pembayaran",
        "entitas": "reservasi",
        "id_entitas": 42,
        "detail": {"kode": "RSV-1"},
        "waktu_wib": datetime(2026, 12, 7, 10, 30, 0),
        "nama_user": "Admin SportReserve",
    }


def test_catat_aktivitas_menyimpan_user_dan_role_dari_session(app, monkeypatch):
    db = FakeDatabase()
    monkeypatch.setattr(activity_log, "get_db_connection", db)

    with app.test_request_context():
        from flask import session

        session["user_id"] = 5
        session["role"] = "admin"

        assert activity_log.catat_aktivitas(
            "verifikasi_pembayaran", "reservasi", 42, {"kode": "RSV-1"}
        ) is True

    query, params = db.queries[0]
    assert "INSERT INTO log_aktivitas" in query
    assert params[:5] == (5, "admin", "verifikasi_pembayaran", "reservasi", 42)


def test_catat_aktivitas_gagal_tidak_melempar_error(app, monkeypatch):
    db = FakeDatabase()
    db.fail_insert = True
    monkeypatch.setattr(activity_log, "get_db_connection", db)

    with app.test_request_context():
        assert activity_log.catat_aktivitas("login") is False


def test_catat_aktivitas_dengan_kursor_ikut_transaksi(app):
    db = FakeDatabase()
    cur = FakeCursor(db)

    with app.test_request_context():
        assert activity_log.catat_aktivitas("login", cur=cur) is True

    assert "INSERT INTO log_aktivitas" in db.queries[0][0]


def test_halaman_log_butuh_login(client):
    response = client.get("/admin/logs")

    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_halaman_log_ditolak_untuk_customer(client):
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["role"] = "customer"

    assert client.get("/admin/logs").status_code == 403


def test_halaman_log_menampilkan_data(client, monkeypatch):
    db = FakeDatabase(rows=[_row(1)], total=1)
    monkeypatch.setattr(admin_logs, "get_db_connection", db)
    _login_admin(client)

    response = client.get("/admin/logs")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "verifikasi_pembayaran" in html
    assert "07-12-2026 10:30:00" in html
    assert "1 catatan ditemukan" in html


def test_halaman_log_kosong(client, monkeypatch):
    monkeypatch.setattr(admin_logs, "get_db_connection", FakeDatabase())
    _login_admin(client)

    response = client.get("/admin/logs")

    assert response.status_code == 200
    assert "Belum ada log aktivitas" in response.get_data(as_text=True)


def test_filter_masuk_ke_query_dan_nilai_tidak_valid_diabaikan(
    client, monkeypatch
):
    db = FakeDatabase(rows=[_row(1)], total=1)
    monkeypatch.setattr(admin_logs, "get_db_connection", db)
    _login_admin(client)

    response = client.get(
        "/admin/logs?dari=2026-12-01&sampai=bukan-tanggal"
        "&user=5&aksi=verifikasi_pembayaran&page=abc"
    )

    assert response.status_code == 200
    count_query, count_params = db.queries[0]
    assert "l.id_user = %s" in count_query
    assert "l.aksi = %s" in count_query
    assert "l.waktu <" not in count_query          # tanggal "sampai" tidak valid
    assert len(count_params) == 3                   # dari, user, aksi


def test_paginasi_membatasi_halaman_dan_offset(client, monkeypatch):
    db = FakeDatabase(rows=[_row(1)], total=60)
    monkeypatch.setattr(admin_logs, "get_db_connection", db)
    _login_admin(client)

    response = client.get("/admin/logs?page=99")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Halaman 3 dari 3" in html
    select_query, select_params = db.queries[1]
    assert select_params[-2:] == [25, 50]           # LIMIT 25 OFFSET 50
