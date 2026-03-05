
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sqlite3

def migrate_db():
    db_name = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "borsa_hafiza.db")
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()
    
    tables = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
    columns_to_add = [
        ("alt_sinir", "REAL"),
        ("ust_sinir", "REAL"),
        ("guven_skoru", "REAL"),
        ("ai_guven", "REAL"),
        ("alim_fiyati", "REAL"),
        ("risk_getiri", "REAL")
    ]
    
    for table in tables:
        print(f"Checking table: {table}")
        for col_name, col_type in columns_to_add:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
                print(f"  Added column: {col_name}")
            except sqlite3.OperationalError as e:
                if "duplicate column" in str(e).lower():
                    print(f"  Column {col_name} already exists.")
                else:
                    print(f"  Error adding {col_name}: {e}")

    conn.commit()
    conn.close()
    print("Migration complete.")

if __name__ == "__main__":
    migrate_db()
