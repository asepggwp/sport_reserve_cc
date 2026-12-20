"""T-08: endpoint Midtrans yang memanggil API luar dibatasi lajunya."""
import pytest

from app import rate_limit as rl


@pytest.fixture(autouse=True)
def _bersih():
    rl.reset()
    yield
    rl.reset()


@pytest.mark.parametrize("metode,url,batas", [
    ("post", "/midtrans/token/1", 10),
    ("get", "/midtrans/status/1", 40),
])
def test_permintaan_berlebih_ditolak_429(app, monkeypatch, metode, url, batas):
    app.config.update(RATELIMIT_ENABLED=True, PROPAGATE_EXCEPTIONS=False)
    client = app.test_client()
    with client.session_transaction() as s:
        s.update(user_id=1, nama="Uji", role="customer")
    kirim = getattr(client, metode)
    kode = [kirim(url).status_code for _ in range(batas + 1)]
    assert kode[-1] == 429
    assert 429 not in kode[:-1]
