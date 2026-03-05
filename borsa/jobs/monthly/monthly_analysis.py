import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.engine import get_reliability_scores, fetch_macro_data, analyze_stock_strategy
from src.database import DatabaseManager
from config import BIST100_TICKERS
import concurrent.futures
from datetime import datetime


# Standalone function for multiprocessing
def process_analysis(args):
    ticker, score, macro_data, horizon = args
    try:
        sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from src.engine import analyze_stock_strategy
        
        res = analyze_stock_strategy(ticker, score, macro_data, mc_simulations=100, target_horizons=[horizon])
        return res
    except Exception as e:
        return {"error": str(e), "Hisse": ticker}

def main():
    print(f"\n--- AYLIK ANALİZ MODU ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
    reliability_scores = get_reliability_scores(scope="aylik")
    macro_data = fetch_macro_data()
    
    print("Analiz Basliyor (HEDEF: 1 AY)...")
    print("MOD: İZOLE İŞLEM (Contamination Protection Active) 🛡️")
    
    completed = 0
    total = len(BIST100_TICKERS)
    db_manager = DatabaseManager()
    
    from multiprocessing import Pool
    
    tasks = []
    for ticker in BIST100_TICKERS:
        score = reliability_scores.get(ticker, 0.70)
        if reliability_scores and ticker not in reliability_scores:
            score = 0.50
        tasks.append((ticker, score, macro_data, 22)) # 22 = Aylık

    with Pool(processes=1, maxtasksperchild=1) as pool:
        iterator = pool.imap(process_analysis, tasks)
        
        for res in iterator:
            completed += 1
            if res and "error" not in res:
                print(f"OK {res['Hisse']}: {res['Sinyal']} -> Getiri: %{res['Beklenen Değişim']}")
                try:
                    db_manager.tahmin_kaydet(res, "tahminler_aylik")
                except Exception as e:
                    print(f"DB Kayit Hatasi ({res['Hisse']}): {e}")
            elif res and "error" in res:
                print(f"HATA ({res['Hisse']}): {res['error']}")
            
            print(f"Ilerleme: {completed}/{total}")

    print("\n✅ AYLIK ANALİZ TAMAMLANDI.")

if __name__ == "__main__":
    main()
