import sys
from pathlib import Path
from getpass import getpass

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from werkzeug.security import generate_password_hash
from psycopg.errors import UniqueViolation
from app.database import get_db_connection

PERAN = {
    "1": ("admin", "Manager"),
    "2": ("front_office", "Front Office"),
}


def daftar():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id_user, nama, email, role, status_akun
                FROM users
                ORDER BY id_user;
                """
            )
            rows = cur.fetchall()

    print(f"{'ID':<4} {'NAMA':<22} {'EMAIL':<34} {'PERAN':<14} STATUS")
    for r in rows:
        print(
            f"{r['id_user']:<4} {r['nama'][:21]:<22} "
            f"{r['email'][:33]:<34} {r['role']:<14} {r['status_akun']}"
        )


def buat():
    print("=== BUAT AKUN STAF SPORTRESERVE ===")
    print("1. Manager (admin)")
    print("2. Front Office")
    pilihan = input("Pilih peran [1/2]: ").strip()

    if pilihan not in PERAN:
        print("Pilihan tidak valid.")
        return

    role, label = PERAN[pilihan]
    nama = input("Nama: ").strip()
    email = input("Email: ").strip().lower()
    password = getpass("Password: ")
    konfirmasi = getpass("Konfirmasi password: ")

    if not nama or not email:
        print("Nama dan email wajib diisi.")
        return

    if len(password) < 8:
        print("Password minimal 8 karakter.")
        return

    if password != konfirmasi:
        print("Konfirmasi password tidak cocok.")
        return

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (nama, email, password_hash, role)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id_user, nama, email, role;
                    """,
                    (nama, email, generate_password_hash(password), role),
                )
                akun = cur.fetchone()

        print(f"\nAkun {label} berhasil dibuat!")
        print(f"ID    : {akun['id_user']}")
        print(f"Nama  : {akun['nama']}")
        print(f"Email : {akun['email']}")
        print(f"Peran : {akun['role']}")

    except UniqueViolation:
        print("Email sudah terdaftar. Gunakan email lain.")
    except Exception as e:
        print(f"Gagal membuat akun: {e}")


if __name__ == "__main__":
    if "--list" in sys.argv:
        daftar()
    else:
        buat()
