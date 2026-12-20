# Pengaman T-16: kolom di front_office.py harus sama dengan skema database.
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_nama_kolom_jam_sesuai_skema():
    kode = (ROOT / "app/routes/front_office.py").read_text(encoding="utf-8")
    skema = (ROOT / "database/schema.sql").read_text(encoding="utf-8")
    assert '"jam_selesai"' in skema
    assert not re.search(r"jam_selesi\b", kode)
