import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3

DB_NAME = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "borsa_hafiza.db")

def add_column_if_not_exists(cursor, table, column, definition):
    try:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        print(f"OK: {table} tablosuna '{column}' eklendi.")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print(f"INFO: {table} tablosunda '{column}' zaten var.")
        else:
            print(f"HATA ({table}): {e}")

def update_schema():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    tables = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
    
    # Eklenecek yeni sütunlar ve tipleri
    new_columns = {
        "alt_sinir": "REAL DEFAULT 0",
        "ust_sinir": "REAL DEFAULT 0",
        "guven_skoru": "REAL DEFAULT 0",
        "ai_guven": "REAL DEFAULT 0",
        "alim_fiyati": "REAL DEFAULT 0",
        "risk_getiri": "REAL DEFAULT 0"
    }
    
    for table in tables:
        print(f"--- {table} Guncelleniyor ---")
        for col, definition in new_columns.items():
            add_column_if_not_exists(cursor, table, col, definition)
        
    conn.commit()
    conn.close()
    print("\nISLEM TAMAM: Veritabani semasi guncellendi!")

if __name__ == "__main__":
    update_schema()
