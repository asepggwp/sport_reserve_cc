"""Buat atau hapus akun uji beban (loadtest-NN@loadtest.local).

Contoh (PowerShell):
    $env:LOADTEST_PASSWORD = "isi-sendiri"
    python loadtest/siapkan_akun.py buat 30 --host-berisi <potongan-host-branch>
    python loadtest/siapkan_akun.py hapus --host-berisi <potongan-host-branch>

--host-berisi wajib: skrip berhenti kalau DATABASE_URL_DIRECT tidak
mengandung potongan itu. Isi dengan bagian host branch uji (mis. branch
dev-edo), supaya tidak sengaja menulis ke production.

`hapus` membersihkan akun uji beserta reservasi, notifikasi, dan log milik
mereka. Hanya baris milik akun loadtest-*@loadtest.local yang disentuh.
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

PATTERN = "loadtest-%@loadtest.local"


def email(index):
    return "loadtest-%02d@loadtest.local" % index


def connect(host_fragment):
    url = os.environ.get("DATABASE_URL_DIRECT") or os.environ["DATABASE_URL"]
    host = url.split("@", 1)[1].split("/", 1)[0]
    print("Database target:", host)

    if host_fragment not in host:
        sys.exit("Host tidak mengandung %r. Dibatalkan." % host_fragment)

    return psycopg.connect(url)


def buat(conn, jumlah):
    password = os.environ.get("LOADTEST_PASSWORD")

    if not password:
        sys.exit("Set env LOADTEST_PASSWORD dulu.")

    hashed = generate_password_hash(password)
    dibuat = 0

    with conn.transaction():
        for i in range(1, jumlah + 1):
            cur = conn.execute(
                """
                INSERT INTO users (nama, email, password_hash, role)
                VALUES (%s, %s, %s, 'customer')
                ON CONFLICT DO NOTHING
                """,
                ("Loadtest %02d" % i, email(i), hashed),
            )
            dibuat += cur.rowcount

    print("Akun baru dibuat: %d dari %d" % (dibuat, jumlah))


def hapus(conn):
    with conn.transaction():
        ids = [
            row[0]
            for row in conn.execute(
                "SELECT id_user FROM users WHERE email LIKE %s", (PATTERN,)
            ).fetchall()
        ]

        if not ids:
            print("Tidak ada akun uji.")
            return

        res = [
            row[0]
            for row in conn.execute(
                "SELECT id_reservasi FROM reservasi WHERE id_user = ANY(%s)",
                (ids,),
            ).fetchall()
        ]

        hasil = {}
        hasil["pembayaran_log"] = conn.execute(
            "DELETE FROM pembayaran_log WHERE id_pembayaran IN "
            "(SELECT id_pembayaran FROM pembayaran WHERE id_reservasi = ANY(%s))",
            (res,),
        ).rowcount
        hasil["pembayaran"] = conn.execute(
            "DELETE FROM pembayaran WHERE id_reservasi = ANY(%s)", (res,)
        ).rowcount
        hasil["reservasi_log"] = conn.execute(
            "DELETE FROM reservasi_log WHERE id_reservasi = ANY(%s) "
            "OR id_user = ANY(%s)",
            (res, ids),
        ).rowcount
        hasil["reservasi"] = conn.execute(
            "DELETE FROM reservasi WHERE id_reservasi = ANY(%s)", (res,)
        ).rowcount

        if conn.execute("SELECT to_regclass('log_aktivitas')").fetchone()[0]:
            hasil["log_aktivitas"] = conn.execute(
                "DELETE FROM log_aktivitas WHERE id_user = ANY(%s)", (ids,)
            ).rowcount

        hasil["users"] = conn.execute(
            "DELETE FROM users WHERE id_user = ANY(%s)", (ids,)
        ).rowcount

    print("Dihapus:", hasil)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aksi", choices=["buat", "hapus"])
    parser.add_argument("jumlah", nargs="?", type=int, default=30)
    parser.add_argument("--host-berisi", required=True)
    args = parser.parse_args()

    with connect(args.host_berisi) as conn:
        if args.aksi == "buat":
            buat(conn, args.jumlah)
        else:
            hapus(conn)


if __name__ == "__main__":
    main()
