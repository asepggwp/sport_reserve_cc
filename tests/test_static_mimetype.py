import mimetypes

import pytest

from app import create_app


@pytest.fixture
def tanpa_mime_types_sistem(monkeypatch):
    """Tiru runtime Vercel: tidak ada /etc/mime.types."""
    monkeypatch.setattr(mimetypes, "knownfiles", [])
    # Buang daftar tipe global (bisa sudah berisi .webp dari test lain).
    monkeypatch.setattr(mimetypes, "_db", None)
    mimetypes.init(files=[])
    yield
    mimetypes._db = None
    mimetypes.init()


def test_webp_tidak_dikenal_tanpa_mime_types(tanpa_mime_types_sistem):
    # Memastikan skenario uji memang meniru masalahnya.
    assert mimetypes.guess_type("gambar.webp")[0] is None


def test_gambar_webp_dikirim_sebagai_image_webp(tanpa_mime_types_sistem):
    app = create_app()
    app.config.update(TESTING=True)

    response = app.test_client().get("/static/images/login-regis.webp")

    assert response.status_code == 200
    assert response.mimetype == "image/webp"
    response.close()
