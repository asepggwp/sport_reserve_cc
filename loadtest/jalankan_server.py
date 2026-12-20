"""Server uji lokal untuk uji beban (BUKAN untuk produksi).

Contoh:
    python loadtest/jalankan_server.py --pool 5
    python loadtest/jalankan_server.py --pool 20 --tanpa-ratelimit

Memakai server bawaan Flask (threaded, tanpa debug dan reloader). Angka yang
keluar dari sini menggambarkan perilaku aplikasi di mesin ini, bukan kapasitas
server produksi.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--pool", type=int, default=5, help="DB_POOL_MAX")
    parser.add_argument(
        "--tanpa-ratelimit",
        action="store_true",
        help="matikan rate limiter (untuk mengukur kapasitas, bukan batasnya)",
    )
    args = parser.parse_args()

    # Harus diset sebelum aplikasi dibuat.
    os.environ["DB_POOL_MAX"] = str(args.pool)

    from app import create_app

    app = create_app()

    if args.tanpa_ratelimit:
        app.config["RATELIMIT_ENABLED"] = False

    print(
        "Server uji di port %d | pool=%d | ratelimit=%s"
        % (args.port, args.pool, "MATI" if args.tanpa_ratelimit else "hidup"),
        flush=True,
    )
    app.run(port=args.port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
