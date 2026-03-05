
import sqlite3
import sys
import os
from datetime import datetime

# Path ayarı
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import SUPABASE_URL, SUPABASE_KEY
from supabase import create_client, Client

def migrate_data():
    print("--- SQLITE -> SUPABASE MIGRATION BAŞLIYOR ---")
    
    # 1. Supabase Bağlantısı
    try:
        supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
        print("✅ Supabase Bağlantısı OK")
    except Exception as e:
        print(f"❌ Supabase Bağlantı Hatası: {e}")
        return

    # 2. SQLite Bağlantısı
    db_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "borsa_hafiza.db")
    if not os.path.exists(db_file):
        print("❌ SQLite dosyası bulunamadı!")
        return
        
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    
    # --- Performance Scores Migration ---
    print("\n📦 Performance Scores Taşınıyor...")
    try:
        cursor.execute("SELECT hisse, period_type, score FROM performance_scores")
        rows = cursor.fetchall()
        
        batch = []
        for row in rows:
            batch.append({
                "hisse": row[0],
                "period_type": row[1],
                "score": row[2],
                "last_updated": datetime.now().isoformat() # Tarihi biz yollayalım (Varsayılan hatasını önlemek için)
            })
            
        if batch:
            # Chunking (Supabase limitlerine takılmamak için 100'erli gönder)
            for i in range(0, len(batch), 100):
                chunk = batch[i:i+100]
                supabase.table("performance_scores").upsert(chunk, on_conflict="hisse, period_type").execute()
                print(f"  - {len(chunk)} kayıt gönderildi...")
        else:
            print("  - Veri yok.")
            
    except Exception as e:
        print(f"⚠️ Performance Scores Hatası: {e}")
        
    # --- Tahminler Migration (Son 30 gün yeterli) ---
    tables = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
    
    for table in tables:
        print(f"\n📦 {table} Taşınıyor...")
        try:
            # Sütun isimlerini al
            cursor.execute(f"PRAGMA table_info({table})")
            columns = [info[1] for info in cursor.fetchall()]
            
            # Veriyi çek
            cursor.execute(f"SELECT * FROM {table} ORDER BY tarih DESC LIMIT 500") # Son 500 kayıt
            rows = cursor.fetchall()
            
            batch = []
            for row in rows:
                data = dict(zip(columns, row))
                # ID çakışmasını önlemek için ID'yi silebiliriz, Supabase kendisi verir
                if 'id' in data: del data['id'] 
                
                # Sütun ismi düzeltmeleri (varsa)
                # SQLite -> Supabase mapping gerekebilir eğer isimler farklıysa
                # Biz şemayı birebir aynı yaptığımız için sorun olmamalı
                
                batch.append(data)
                
            if batch:
                for i in range(0, len(batch), 100):
                    chunk = batch[i:i+100]
                    # upsert on conflict tarih,hisse
                    supabase.table(table).upsert(chunk, on_conflict="tarih, hisse").execute()
                    print(f"  - {len(chunk)} kayıt gönderildi...")
            else:
                print("  - Veri yok.")
                
        except Exception as e:
            print(f"⚠️ {table} Hatası: {e}")

    conn.close()
    print("\n✅ MIGRATION TAMAMLANDI.")

if __name__ == "__main__":
    migrate_data()
