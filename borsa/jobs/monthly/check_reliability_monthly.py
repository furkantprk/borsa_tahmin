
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


# Standalone function for multiprocessing
def process_ticker(ticker):
    try:
        sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from src.backtester import Backtester
        
        backtester = Backtester()
        score, details = backtester.calculate_reliability(ticker, horizon=22, periods=7)
        
        del backtester
        return ticker, score, details
    except Exception as e:
        return ticker, None, str(e)

def main():
    print("--- AYLIK GÜVEN SKORU HESAPLANIYOR (SON 7 AY) ---")
    
    results = []
    from multiprocessing import Pool
    # processes=3 (Hızlandırma: 3 İşlemci Aynı Anda)
    with Pool(processes=1, maxtasksperchild=1) as pool:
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
        print("⚠️ DİKKAT: Supabase bağlantısı yok, yerel dosyaya yazılıyor olabilir.")
    
    print("\nVeritabanına (Supabase) Kaydediliyor ve Mevcut Tahminler Güncelleniyor...")
    for ticker, score in results:
        try:
            # 1. performance_scores (aylik)
            score_data = {
                "hisse": ticker,
                "period_type": "aylik",
                "score": score,
                "last_updated": datetime.now().isoformat()
            }
            db.supabase.table("performance_scores").upsert(score_data, on_conflict="hisse, period_type").execute()
            
            # 2. tahminler_aylik son tahmin güncelle
            last_record = db.supabase.table("tahminler_aylik")\
                .select("id")\
                .eq("hisse", ticker)\
                .order("tarih", desc=True)\
                .limit(1)\
                .execute()
                
            if last_record.data:
                record_id = last_record.data[0]['id']
                db_score = round(score * 100, 1)
                
                db.supabase.table("tahminler_aylik")\
                    .update({"guven_skoru": db_score})\
                    .eq("id", record_id)\
                    .execute()
            
        except Exception as e:
            print(f"DB Hata {ticker}: {e}")
            
    print("✅ AYLIK Güven Skorları SUPABASE'e İşlendi.")

if __name__ == "__main__":
    main()
