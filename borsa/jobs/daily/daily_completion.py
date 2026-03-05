
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.engine import get_reliability_scores, fetch_macro_data, analyze_stock_strategy
from src.database import DatabaseManager
from config import BIST100_TICKERS
import concurrent.futures
from datetime import datetime
import sqlite3

def get_analyzed_tickers():
    """Bugün için analizi tamamlanmış hisseleri getirir."""
    try:
        db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "borsa_hafiza.db")
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        today = datetime.now().strftime("%Y-%m-%d")
        cursor.execute("SELECT hisse FROM tahminler_gunluk WHERE tarih = ?", (today,))
        analyzed = [row[0] for row in cursor.fetchall()]
        conn.close()
        return set(analyzed)
    except Exception as e:
        print(f"DB Okuma Hatası: {e}")
        return set()

def main():
    print(f"\n--- GÜNLÜK ANALİZ TAMAMLAMA MODU ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
    
    # 1. Eksik Hisseleri Bul
    analyzed_tickers = get_analyzed_tickers()
    missing_tickers = [t for t in BIST100_TICKERS if t not in analyzed_tickers]
    
    if not missing_tickers:
        print("✅ Tüm hisseler analiz edilmiş. Eksik veri yok.")
        return

    print(f"Tespit Edilen Eksik Hisse Sayısı: {len(missing_tickers)}")
    print(f"Eksikler: {missing_tickers}")
    
    # 2. Analiz Hazırlığı
    reliability_scores = get_reliability_scores()
    macro_data = fetch_macro_data()
    db_manager = DatabaseManager()
    
    print("Eksik Analizleri Başlatılıyor...")
    complete_count = 0
    total = len(missing_tickers)

    # 3. Eksikleri Analiz Et (Seri Mod: Data Race Önleme)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future_map = {}
        for ticker in missing_tickers:
            score = reliability_scores.get(ticker, 0.70)
            if reliability_scores and ticker not in reliability_scores:
                score = 0.50
            
            # Sadece Günlük Analiz (Horizon=1)
            future = executor.submit(analyze_stock_strategy, ticker, score, macro_data, target_horizons=[1])
            future_map[future] = ticker
            
        for future in concurrent.futures.as_completed(future_map):
            try:
                res = future.result()
                if res:
                    print(f"OK {res['Hisse']}: {res['Sinyal']} -> Getiri: %{res['Beklenen Değişim']}")
                    try:
                        db_manager.tahmin_kaydet(res, "tahminler_gunluk")
                        complete_count += 1
                    except Exception as e:
                        print(f"DB Kayit Hatasi ({res['Hisse']}): {e}")
            except Exception as exc:
                print(f"HATA ({future_map[future]}): {exc}")
            
            print(f"Tamamlanan Eksik: {complete_count}/{total}")

    print("\n✅ EKSİK ANALİZLER TAMAMLANDI.")

if __name__ == "__main__":
    main()
