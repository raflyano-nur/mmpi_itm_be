import sqlite3

# Ganti nama file sesuai database kamu
conn = sqlite3.connect('mmpi.db')

# Buat cursor
cursor = conn.cursor()

# Tampilkan semua tabel
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")

tables = cursor.fetchall()
print("Daftar tabel di database:")
for t in tables:
    print("-", t[0])

conn.close()
