
import sys
import os
import sqlite3
import concurrent.futures
from datetime import datetime

# Ensure path correct
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.backtester import Backtester
from config import BIST100_TICKERS

DB_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "borsa_hafiza.db")


# Standalone function for multiprocessing (must be top-level)
def process_ticker(ticker):
    try:
        # Create fresh instance for every single ticker
        # This, combined with multiprocessing maxtasksperchild=1, guarantees pure memory
        sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from src.backtester import Backtester
        
        backtester = Backtester()
        score, details = backtester.calculate_reliability(ticker, horizon=1, periods=22)
        
        del backtester
        return ticker, score, details
    except Exception as e:
        return ticker, None, str(e)

def main():
    print("--- GÜNLÜK GÜVEN SKORU HESAPLANIYOR (SON 22 GÜN) ---")
    
    results = []
    
    # Multiprocessing Pool kullanıyoruz
    # maxtasksperchild=1: Her bir hisseden sonra işlemciyi KOMPLE kapatıp yeniden açar.
    # Bu sayede RAM asla şişmez (Memory Leak kesin çözüm).
    
    from multiprocessing import Pool
    
    # Windows'ta multiprocessing için if __name__ == '__main__' bloğu zaten var, sorun yok.
    # processes=3 (3 İşlemci Paralel, Hızlı Mod)
    with Pool(processes=1, maxtasksperchild=1) as pool:
        # Sonuçları al
        # map_async veya imap kullanılabilir
        iterator = pool.imap(process_ticker, BIST100_TICKERS)
        
        total = len(BIST100_TICKERS)
        for i, res in enumerate(iterator):
            ticker, score, details = res
            if score is not None:
                results.append((ticker, score))
                print(f"[{i+1}/{total}] {ticker}: {score} (Detay: {details})")
            else:
                print(f"[{i+1}/{total}] HATA {ticker}: {details}")

    # DB Kayıt (Supabase)
    from src.database import DatabaseManager
    db = DatabaseManager()
    
    if not db.use_supabase:
        print("⚠️ DİKKAT: Supabase bağlantısı yok, yerel dosyaya yazılıyor olabilir ama dashboard'da görünmez.")
        # Fallback to local is already handled by DatabaseManager generic methods, 
        # but here we need specific logic. For now, we assume Supabase is the primary target.
    
    print("\nVeritabanına (Supabase) Kaydediliyor ve Mevcut Tahminler Güncelleniyor...")
    
    for ticker, score in results:
        try:
            # 1. performance_scores tablosunu güncelle
            # Supabase'de 'hisse' ve 'period_type' kolonları üzerinde unique constraint olmalı
            score_data = {
                "hisse": ticker,
                "period_type": "gunluk",
                "score": score,
                "last_updated": datetime.now().isoformat()
            }
            db.supabase.table("performance_scores").upsert(score_data, on_conflict="hisse, period_type").execute()
            
            # 2. tahminler_gunluk tablosundaki SON tahmini de güncelle
            # En son tarihi bulmamız lazım, ya da doğrudan o hissenin en son kaydını update ederiz.
            # Supabase'de order by tarih desc limit 1 ile update yapmak tricky olabilir.
            # Önce son kaydı çekeceğiz:
            
            last_record = db.supabase.table("tahminler_gunluk")\
                .select("id")\
                .eq("hisse", ticker)\
                .order("tarih", desc=True)\
                .limit(1)\
                .execute()
                
            if last_record.data:
                record_id = last_record.data[0]['id']
                db_score = round(score * 100, 1)
                
                db.supabase.table("tahminler_gunluk")\
                    .update({"guven_skoru": db_score})\
                    .eq("id", record_id)\
                    .execute()
            
        except Exception as e:
            print(f"DB Hata {ticker}: {e}")
            
    print("✅ GÜNLÜK Güven Skorları SUPABASE'e İşlendi.")

if __name__ == "__main__":
    main()
