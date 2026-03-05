
import sqlite3
import pandas as pd

DB_FILE = "borsa_hafiza.db"

def calculate_signal(expected_return, table_name):
    # Thresholds based on user request
    if table_name == "tahminler_gunluk":
        # Daily: SAT <= -0.50, BEKLE -0.49 to +0.49, AL >= +0.50
        if expected_return <= -0.50: return "🔴 SAT"
        elif expected_return >= 0.50: return "🟢 AL"
        else: return "⚪ NÖTR"
        
    elif table_name == "tahminler_haftalik":
        # Weekly: SAT <= -1.50, BEKLE -1.49 to +1.49, AL >= +1.50
        if expected_return <= -1.50: return "🔴 SAT"
        elif expected_return >= 1.50: return "🟢 AL"
        else: return "⚪ NÖTR"
        
    elif table_name == "tahminler_aylik":
        # Monthly: SAT <= -3.00, BEKLE -2.99 to +4.00, AL >= +4.01
        if expected_return <= -3.00: return "🔴 SAT"
        elif expected_return > 4.00: return "🟢 AL" # > 4.00 means 4.01 and above effectively
        else: return "⚪ NÖTR"
    
    return "⚪ NÖTR"

def update_signals():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    tables = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
    
    for table in tables:
        print(f"Updating {table}...")
        try:
            # Fetch all rows
            cursor.execute(f"SELECT id, beklenen_degisim FROM {table}")
            rows = cursor.fetchall()
            
            updated_count = 0
            for row_id, return_val in rows:
                new_signal = calculate_signal(float(return_val), table)
                
                cursor.execute(f"UPDATE {table} SET sinyal = ? WHERE id = ?", (new_signal, row_id))
                updated_count += 1
                
            print(f"  {updated_count} rows updated in {table}.")
            
        except Exception as e:
            print(f"  Error updating {table}: {e}")
            
    conn.commit()
    conn.close()
    print("Signal update complete.")

if __name__ == "__main__":
    update_signals()
