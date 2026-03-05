
import sys
import os
import sqlite3

# Ensure path correct
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "borsa_hafiza.db")

def create_reliability_table():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Yeni Tablo: performance_scores
    # hisse: TEXT
    # period_type: TEXT (gunluk, haftalik, aylik)
    # score: REAL (0.0 - 1.0)
    # last_updated: DATETIME
    # PRIMARY KEY (hisse, period_type) -> Her hissenin her periyot için tek bir skoru olur.
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS performance_scores (
            hisse TEXT,
            period_type TEXT,
            score REAL,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (hisse, period_type)
        )
    """)
    
    conn.commit()
    conn.close()
    print("Table 'performance_scores' created/verified.")

if __name__ == "__main__":
    create_reliability_table()
