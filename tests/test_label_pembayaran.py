"""T-14: label status pembayaran pada reservasi yang dibatalkan pelanggan."""
import pytest

from app.routes.reservations import _decorate


def baris(status_reservasi, status_pembayaran):
    return {
        "status_reservasi": status_reservasi,
        "status_pembayaran": status_pembayaran,
        "bukti_object_key": None,
    }


@pytest.mark.parametrize("reservasi,pembayaran,label", [
    ("dibatalkan", "gagal", "Dibatalkan"),
    ("menunggu", "gagal", "Ditolak"),  # ditolak admin, reservasi masih berjalan
    ("kedaluwarsa", "kedaluwarsa", "Kedaluwarsa"),
    ("dikonfirmasi", "berhasil", "Terverifikasi"),
])
def test_label_pembayaran(reservasi, pembayaran, label):
    assert _decorate(baris(reservasi, pembayaran))["label_pembayaran"] == label
