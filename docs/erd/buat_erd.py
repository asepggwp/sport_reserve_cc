"""Buat ERD SportReserve (SVG) langsung dari skema database.

Pakai: python docs/erd/buat_erd.py   (membaca DATABASE_URL dari .env, hanya SELECT)
Hasil: docs/erd/ERD_SportReserve.svg
"""
import html, os, sys
import psycopg
from dotenv import load_dotenv

load_dotenv(".env")
URL = os.environ.get("DATABASE_URL_DIRECT") or os.environ["DATABASE_URL"]

# Susunan kolom gambar (kiri ke kanan), tiap tabel ditumpuk ke bawah.
KOLOM = [
    ["users", "log_aktivitas", "notifikasi", "reservasi_log"],
    ["reservasi", "pembayaran", "pembayaran_log", "pengaturan_pembayaran"],
    ["lapangan", "detail_pertandingan"],
    ["jam_operasional", "tarif_lapangan", "lapangan_foto", "lapangan_fasilitas"],
    ["fasilitas"],
]
CATATAN = {
    "reservasi": ["Anti-bentrok: EXCLUDE gist (lapangan + rentang waktu)", "untuk status ditahan, menunggu, dikonfirmasi"],
    "pembayaran": ["Satu pembayaran aktif per reservasi (indeks unik parsial)"],
    "pembayaran_log": ["event_reference UNIQUE: kejadian sama tak diproses dua kali"],
    "users": ["role: admin | front_office | customer", "status_akun: aktif | nonaktif"],
}
W, GAP_X, GAP_Y, ROW, HEAD, X0, Y0 = 330, 120, 36, 18, 30, 70, 70

def ambil():
    with psycopg.connect(URL, connect_timeout=20) as c:
        kolom, pk, fk = {}, {}, []
        for t, n, tipe, wajib in c.execute("""select table_name, column_name, data_type, is_nullable
            from information_schema.columns where table_schema='public' order by table_name, ordinal_position"""):
            kolom.setdefault(t, []).append((n, tipe, wajib == "NO"))
        for t, n in c.execute("""select tc.table_name, kcu.column_name from information_schema.table_constraints tc
            join information_schema.key_column_usage kcu using (constraint_name, table_schema)
            where tc.table_schema='public' and tc.constraint_type='PRIMARY KEY'"""):
            pk.setdefault(t, set()).add(n)
        for ct, cc, pt, pc, hapus in c.execute("""select cl.relname, a.attname, pl.relname, pa.attname, con.confdeltype
            from pg_constraint con join pg_class cl on cl.oid=con.conrelid join pg_class pl on pl.oid=con.confrelid
            join pg_attribute a on a.attrelid=con.conrelid and a.attnum=con.conkey[1]
            join pg_attribute pa on pa.attrelid=con.confrelid and pa.attnum=con.confkey[1]
            where con.contype='f' and con.connamespace='public'::regnamespace"""):
            fk.append((ct, cc, pt, pc, hapus))
    return kolom, pk, fk

def singkat(t):
    return {"character varying": "varchar", "timestamp with time zone": "timestamptz", "timestamp without time zone": "timestamp",
            "bigint": "bigint", "boolean": "bool", "numeric": "numeric", "time without time zone": "time"}.get(t, t)

def main():
    kolom, pk, fk = ambil()
    fkset = {(t, c) for t, c, *_ in fk}
    pos = {}
    tinggi_maks = 0
    for i, tabel_kol in enumerate(KOLOM):
        y = Y0
        for t in tabel_kol:
            n_cat = len(CATATAN.get(t, []))
            h = HEAD + ROW * len(kolom[t]) + (8 + 13 * n_cat if n_cat else 0) + 6
            pos[t] = (X0 + i * (W + GAP_X), y, h)
            y += h + GAP_Y
        tinggi_maks = max(tinggi_maks, y)
    lebar = X0 * 2 + len(KOLOM) * W + (len(KOLOM) - 1) * GAP_X
    tinggi = tinggi_maks + 40
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="Segoe UI, Arial, sans-serif">' % (lebar, tinggi, lebar, tinggi),
         '<rect width="100%" height="100%" fill="#ffffff"/>',
         '<text x="%d" y="34" font-size="22" font-weight="700" fill="#14372f">ERD SportReserve (skema aktual Neon PostgreSQL)</text>' % X0,
         '<text x="%d" y="54" font-size="12" fill="#555">PK = kunci utama, FK = kunci asing. Garis: sisi "N" (banyak) ke sisi "1" (induk). CASCADE = ikut terhapus, SET NULL = diisi kosong.</text>' % X0]

    def baris_y(t, kol):
        x, y, _ = pos[t]
        idx = [n for n, *_ in kolom[t]].index(kol)
        return y + HEAD + idx * ROW + ROW / 2

    garis = []
    jalur = {}  # tiap relasi di celah yang sama dapat jalur sendiri

    def nomor(kunci):
        jalur[kunci] = jalur.get(kunci, -1) + 1
        return jalur[kunci]

    kolom_of = {t: i for i, ks in enumerate(KOLOM) for t in ks}
    for ct, cc, pt, pc, hapus in sorted(fk, key=lambda r: (kolom_of[r[0]], baris_y(r[0], r[1]))):
        cx, cy, _ = pos[ct]; px, py, ph = pos[pt]
        y1, y2 = baris_y(ct, cc), baris_y(pt, pc)
        ket = {"c": "CASCADE", "n": "SET NULL"}.get(hapus, "")
        if cx == px:  # satu kolom: sambung lewat sisi kiri
            xa = cx - 14 - 10 * nomor(("sama", cx))
            d = "M%d,%d H%d V%d H%d" % (cx, y1, xa, y2, px)
            garis.append((d, cx - 12, y1 - 4, "N", px - 12, y2 - 4, "1", ket, xa, (y1 + y2) / 2))
        elif cx < px:
            xs, xe = cx + W, px
            xm = xs + 16 + 11 * nomor(("kanan", cx, px))
            d = "M%d,%d H%d V%d H%d" % (xs, y1, xm, y2, xe)
            garis.append((d, xs + 4, y1 - 4, "N", xe - 12, y2 - 4, "1", ket, xm, (y1 + y2) / 2))
        else:
            xs, xe = cx, px + W
            xm = xs - 16 - 11 * nomor(("kiri", cx, px))
            d = "M%d,%d H%d V%d H%d" % (xs, y1, xm, y2, xe)
            garis.append((d, xs - 12, y1 - 4, "N", xe + 4, y2 - 4, "1", ket, xm, (y1 + y2) / 2))
    for d, nx, ny, nl, px_, py_, pl, ket, kx, ky in garis:
        o.append('<path d="%s" fill="none" stroke="#6b7280" stroke-width="1.4"/>' % d)
        o.append('<text x="%d" y="%d" font-size="11" font-weight="700" fill="#b45309">%s</text>' % (nx, ny, nl))
        o.append('<text x="%d" y="%d" font-size="11" font-weight="700" fill="#15803d">%s</text>' % (px_, py_, pl))
    for t, (x, y, h) in pos.items():
        o.append('<rect x="%d" y="%d" width="%d" height="%d" rx="6" fill="#ffffff" stroke="#14372f" stroke-width="1.5"/>' % (x, y, W, h))
        o.append('<rect x="%d" y="%d" width="%d" height="%d" rx="6" fill="#14372f"/>' % (x, y, W, HEAD))
        o.append('<text x="%d" y="%d" font-size="14" font-weight="700" fill="#ffffff">%s</text>' % (x + 10, y + 20, t))
        for i, (n, tipe, wajib) in enumerate(kolom[t]):
            ry = y + HEAD + i * ROW + 13
            tanda = "PK" if n in pk.get(t, ()) else ("FK" if (t, n) in fkset else "")
            warna = "#b45309" if tanda == "PK" else "#1d4ed8"
            if tanda:
                o.append('<text x="%d" y="%d" font-size="10" font-weight="700" fill="%s">%s</text>' % (x + 8, ry, warna, tanda))
            o.append('<text x="%d" y="%d" font-size="12" fill="#111827">%s</text>' % (x + 34, ry, html.escape(n)))
            o.append('<text x="%d" y="%d" font-size="11" fill="#6b7280" text-anchor="end">%s%s</text>' % (x + W - 8, ry, singkat(tipe), "" if not wajib or tanda == "PK" else " *"))
        cy = y + HEAD + ROW * len(kolom[t]) + 14
        for k, teks in enumerate(CATATAN.get(t, [])):
            o.append('<text x="%d" y="%d" font-size="10.5" font-style="italic" fill="#b45309">%s</text>' % (x + 8, cy + k * 13, html.escape(teks)))
    o.append('<text x="%d" y="%d" font-size="11" fill="#555">* = wajib diisi (NOT NULL)</text>' % (X0, tinggi - 12))
    o.append("</svg>")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ERD_SportReserve.svg")
    open(out, "w", encoding="utf-8").write("\n".join(o))
    print("tabel:", len(pos), "| relasi:", len(fk), "->", out)

main()
