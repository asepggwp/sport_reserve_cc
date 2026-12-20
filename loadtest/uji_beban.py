"""Uji beban SportReserve tanpa dependensi tambahan (hanya pustaka standar).

Skenario:
  baca        banyak pengunjung membuka beranda dan daftar lapangan
  login       banyak login bersamaan (akun dari siapkan_akun.py)
  pesan-sama  banyak pengguna memesan jadwal yang SAMA pada saat bersamaan

Contoh (PowerShell), server uji sudah jalan di port 5001:
    $env:LOADTEST_PASSWORD = "..."
    python loadtest/uji_beban.py baca --pengguna 25 --permintaan 300
    python loadtest/uji_beban.py login --pengguna 20 --permintaan 60
    python loadtest/uji_beban.py pesan-sama --pengguna 30 --tanggal 2026-12-20

Setiap skenario diulang 3 putaran (--putaran). Keluaran: per putaran dan
gabungan (median, p95, maks, persen gagal). Hasil jelek tidak disembunyikan.

Definisi "gagal": status 5xx, timeout, atau error koneksi. Penolakan yang
memang diharapkan (429 rate limit, 409 jadwal sudah terisi) dihitung terpisah.
"""

import argparse
import http.client
import json
import os
import statistics
import sys
import threading
import time
from urllib.parse import urlparse

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class Client:
    """Satu koneksi HTTP keep-alive dengan cookie sesi sederhana."""

    def __init__(self, host, port, timeout=30):
        self.host, self.port, self.timeout = host, port, timeout
        self.conn = None
        self.cookie = None

    def _connect(self):
        self.conn = http.client.HTTPConnection(
            self.host, self.port, timeout=self.timeout
        )

    def request(self, method, path, body=None):
        """Kembalikan (status, detik, isi). Status berupa teks bila error."""
        headers = {"Accept": "application/json, text/html"}
        data = None

        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"

        if self.cookie:
            headers["Cookie"] = self.cookie

        start = time.perf_counter()

        for attempt in (1, 2):
            try:
                if self.conn is None:
                    self._connect()

                self.conn.request(method, path, body=data, headers=headers)
                response = self.conn.getresponse()
                content = response.read()
                break
            except (http.client.HTTPException, OSError) as error:
                self.conn = None

                if attempt == 2:
                    return type(error).__name__, time.perf_counter() - start, b""

        for key, value in response.getheaders():
            if key.lower() == "set-cookie" and value.startswith("session="):
                self.cookie = value.split(";", 1)[0]

        return response.status, time.perf_counter() - start, content


def persen(data, q):
    data = sorted(data)
    return data[min(int(len(data) * q), len(data) - 1)] if data else 0.0


def ringkas(hasil, durasi, diharapkan):
    """hasil: list (status, detik). diharapkan: status yang dianggap benar."""
    waktu = [detik for _, detik in hasil]
    hitung = {}

    for status, _ in hasil:
        hitung[status] = hitung.get(status, 0) + 1

    gagal = sum(
        jumlah for status, jumlah in hitung.items()
        if not isinstance(status, int) or status >= 500
        or (status not in diharapkan and status not in (409, 429))
    )

    return {
        "n": len(hasil),
        "rps": round(len(hasil) / durasi, 1) if durasi else 0,
        "p50": round(statistics.median(waktu), 3) if waktu else 0,
        "p95": round(persen(waktu, 0.95), 3),
        "maks": round(max(waktu), 3) if waktu else 0,
        "gagal_persen": round(100 * gagal / len(hasil), 1) if hasil else 0,
        "status": hitung,
    }


def jalankan_pekerja(jumlah_pengguna, total, kerja):
    """Bagi `total` permintaan ke `jumlah_pengguna` thread. kerja(i, client)."""
    hasil, kunci = [], threading.Lock()
    sisa = [total]

    def pekerja(nomor):
        client = Client(ARGS.host, ARGS.port)

        while True:
            with kunci:
                if sisa[0] <= 0:
                    return
                sisa[0] -= 1
                urutan = total - sisa[0]

            status, detik, _ = kerja(urutan, client)

            with kunci:
                hasil.append((status, detik))

    mulai = time.perf_counter()
    threads = [
        threading.Thread(target=pekerja, args=(i,))
        for i in range(jumlah_pengguna)
    ]
    [t.start() for t in threads]
    [t.join() for t in threads]

    return hasil, time.perf_counter() - mulai


def akun(index):
    return "loadtest-%02d@loadtest.local" % (index % ARGS.akun + 1)


def skenario_baca(putaran):
    def kerja(urutan, client):
        path = "/" if urutan % 2 else "/fields/"
        return client.request("GET", path)

    return jalankan_pekerja(ARGS.pengguna, ARGS.permintaan, kerja), {200}


def skenario_login(putaran):
    password = os.environ["LOADTEST_PASSWORD"]

    def kerja(urutan, client):
        return client.request(
            "POST", "/auth/login", {"email": akun(urutan), "password": password}
        )

    return jalankan_pekerja(ARGS.pengguna, ARGS.permintaan, kerja), {200}


def skenario_pesan_sama(putaran):
    """Semua pengguna login dulu, lalu menembak jadwal yang sama bersamaan."""
    password = os.environ["LOADTEST_PASSWORD"]
    jumlah = ARGS.pengguna
    clients = [Client(ARGS.host, ARGS.port) for _ in range(jumlah)]

    for i, client in enumerate(clients):
        status, _, _ = client.request(
            "POST", "/auth/login", {"email": akun(i), "password": password}
        )

        if status != 200:
            sys.exit("Login akun %s gagal (status %s). Cek akun uji dan "
                     "rate limit (pakai --tanpa-ratelimit di server)." % (akun(i), status))

    # Tiap putaran memakai tanggal berbeda supaya tidak saling bentrok.
    from datetime import date, timedelta

    tanggal = (date.fromisoformat(ARGS.tanggal) + timedelta(days=putaran)).isoformat()
    badan = {
        "field_id": ARGS.lapangan, "date": tanggal, "duration": 3,
        "start_time": "10:00", "end_time": "13:00", "channel": "OVO",
    }
    pagar = threading.Barrier(jumlah)
    hasil, kunci, menang = [], threading.Lock(), []

    def tembak(client):
        pagar.wait()
        status, detik, isi = client.request("POST", "/reservations/confirm", badan)

        with kunci:
            hasil.append((status, detik))

            if status == 201:
                menang.append((client, json.loads(isi)["reservation"]["id"]))

    mulai = time.perf_counter()
    threads = [threading.Thread(target=tembak, args=(c,)) for c in clients]
    [t.start() for t in threads]
    [t.join() for t in threads]
    durasi = time.perf_counter() - mulai

    # Bersihkan: batalkan reservasi pemenang agar jadwal bebas lagi.
    for client, reservation_id in menang:
        client.request("POST", "/reservations/%d/cancel" % reservation_id)

    ringkasan = (hasil, durasi)
    ringkasan_extra = {"pemenang": len(menang), "tanggal": tanggal}
    return ringkasan, {201}, ringkasan_extra


SKENARIO = {
    "baca": skenario_baca,
    "login": skenario_login,
    "pesan-sama": skenario_pesan_sama,
}


def main():
    global ARGS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skenario", choices=SKENARIO)
    parser.add_argument("--url", default="http://127.0.0.1:5001")
    parser.add_argument("--pengguna", type=int, default=10)
    parser.add_argument("--permintaan", type=int, default=200)
    parser.add_argument("--putaran", type=int, default=3)
    parser.add_argument("--akun", type=int, default=30,
                        help="jumlah akun loadtest-NN yang ada")
    parser.add_argument("--tanggal", default="2026-12-20",
                        help="tanggal awal skenario pesan-sama")
    parser.add_argument("--lapangan", type=int, default=2)
    parser.add_argument("--izinkan-remote", action="store_true",
                        help="izinkan target selain localhost (hati-hati)")
    ARGS = parser.parse_args()

    url = urlparse(ARGS.url)
    ARGS.host, ARGS.port = url.hostname, url.port or 80

    if ARGS.host not in LOCAL_HOSTS and not ARGS.izinkan_remote:
        sys.exit("Target %s bukan localhost. Uji beban ke alamat produksi "
                 "bisa menguras paket gratis; pakai --izinkan-remote kalau "
                 "memang disengaja." % ARGS.host)

    semua_waktu, semua = [], []
    print("Skenario %s | pengguna=%d | target=%s" % (
        ARGS.skenario, ARGS.pengguna, ARGS.url))

    for putaran in range(ARGS.putaran):
        keluar = SKENARIO[ARGS.skenario](putaran)
        (hasil, durasi), diharapkan = keluar[0], keluar[1]
        extra = keluar[2] if len(keluar) > 2 else {}
        r = ringkas(hasil, durasi, diharapkan)
        r.update(extra)
        semua.append(r)
        semua_waktu.extend(hasil)
        print("  putaran %d: %s" % (putaran + 1, json.dumps(r, ensure_ascii=False)))
        time.sleep(3)

    gabungan = ringkas(semua_waktu, sum(r["n"] / r["rps"] for r in semua if r["rps"]),
                       {200, 201})
    gabungan["rps"] = round(statistics.median(r["rps"] for r in semua), 1)
    print("  GABUNGAN :", json.dumps(gabungan, ensure_ascii=False))


if __name__ == "__main__":
    main()
