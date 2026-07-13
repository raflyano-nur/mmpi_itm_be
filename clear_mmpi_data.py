import pyodbc
import shutil
import os

MDB_PATH = r"MMPI-2/Data.mdb"
DB_PASSWORD = "omoikane"

# --- Cek file MDB ada ---
if not os.path.exists(MDB_PATH):
    print(f"❌ File database tidak ditemukan: {MDB_PATH}")
    exit(1)

# --- Koneksi ke Access ---
try:
    conn_str = (
        r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        rf"DBQ={MDB_PATH};"
        rf"PWD={DB_PASSWORD};"
    )
    conn = pyodbc.connect(conn_str)
    cursor = conn.cursor()
    print("✅ Koneksi ke database Access berhasil")
except pyodbc.Error as e:
    print(f"❌ Gagal koneksi ke database: {e}")
    exit(1)

# --- Daftar tabel ---
tables = ["MEMBER", "SCORE1", "SCORE2", "SCORE3"]

# --- Tampilkan jumlah record sebelum hapus ---
print("📊 Jumlah record saat ini:")
table_counts = {}
for table in tables:
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        table_counts[table] = count
        print(f"  • {table}: {count}")
    except Exception as e:
        print(f"  ⚠️  Gagal membaca {table}: {e}")
        table_counts[table] = None

# --- Konfirmasi hapus ---
confirm = input("\nApakah kamu yakin ingin menghapus SEMUA data di tabel ini? (y/n): ").strip().lower()
if confirm != "y":
    print("🚫 Penghapusan dibatalkan.")
    cursor.close()
    conn.close()
    exit(0)

# --- Backup MDB dulu ---
backup_path = MDB_PATH.replace(".mdb", "_backup.mdb")
try:
    shutil.copy(MDB_PATH, backup_path)
    print(f"🗂️ Backup dibuat: {backup_path}")
except Exception as e:
    print(f"⚠️ Gagal membuat backup: {e}")
    cursor.close()
    conn.close()
    exit(1)

# --- Hapus data ---
for table in tables:
    try:
        cursor.execute(f"DELETE FROM {table}")
        print(f"🧹 Data di {table} berhasil dihapus")
    except Exception as e:
        print(f"⚠️ Gagal hapus {table}: {e}")

# --- Commit & close ---
conn.commit()
cursor.close()
conn.close()
print("\n✅ Semua data berhasil dihapus dan perubahan disimpan")