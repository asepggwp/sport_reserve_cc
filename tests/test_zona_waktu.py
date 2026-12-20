"""T-07: cek "jadwal sudah lewat" memakai WIB, bukan jam server."""
import time
from datetime import datetime, timedelta, timezone

import pytest

from app.routes.reservations import _sekarang_wib


@pytest.mark.parametrize("tz", ["UTC0", "America/New_York", "Asia/Jakarta"])
def test_sekarang_wib_tidak_bergantung_zona_server(monkeypatch, tz):
    monkeypatch.setenv("TZ", tz)
    time.tzset() if hasattr(time, "tzset") else None
    harapan = (datetime.now(timezone.utc) + timedelta(hours=7)).replace(tzinfo=None)
    assert abs((_sekarang_wib() - harapan).total_seconds()) < 5
