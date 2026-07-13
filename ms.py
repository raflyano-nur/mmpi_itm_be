import pyodbc

db_path = r"C:\Program Files (x86)\MMPI-2\Data.mdb"

password = "omoikane"

conn_str = (
    r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
    rf"DBQ={db_path};"
    rf"PWD={password};"
)


try:
    conn = pyodbc.connect(conn_str)
    cursor = conn.cursor()
    print("Koneksi berhasil!")

    # Contoh lihat tabel
    for row in cursor.tables(tableType='TABLE'):
        print("Tabel:", row.table_name)

except Exception as e:
    print("Koneksi gagal:", e)

finally:
    if 'conn' in locals():
        conn.close()
