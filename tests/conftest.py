import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test:test@localhost/test?sslmode=disable",
)

import pytest

from app import create_app


@pytest.fixture
def app():
    application = create_app()
    application.config.update(
        TESTING=True,
        SECRET_KEY="test-secret-key",
        DATABASE_URL="postgresql://test:test@localhost/test?sslmode=disable",
    )
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def akun_aktif_palsu(request, monkeypatch):
    """Tes tanpa database: akun dianggap aktif, perannya sama dengan sesi.

    Tes yang menguji pengecekan akun sungguhan memakai marker `akun_asli`.
    """
    if request.node.get_closest_marker("akun_asli"):
        return

    from flask import session

    monkeypatch.setattr(
        "app.utils.cari_akun",
        lambda user_id: {"role": session.get("role"), "status_akun": "aktif"},
    )
