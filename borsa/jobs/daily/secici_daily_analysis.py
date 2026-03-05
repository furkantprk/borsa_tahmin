
import sys
import os
# Path ayarı: jobs/daily/ -> root
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.engine import get_reliability_scores, fetch_macro_data, analyze_stock_strategy
from src.database import DatabaseManager
import concurrent.futures
from datetime import datetime

# Standalone function for multiprocessing
def process_analysis(args):
    ticker, score, macro_data, horizon = args
    try:
        # Her işlem (process) için path'i tekrar ekle
        sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from src.engine import analyze_stock_strategy
        
        # Analizi yap
        # Analizi yap
        res = analyze_stock_strategy(ticker, score, macro_data, mc_simulations=100, target_horizons=[horizon])
        return res
    except Exception as e:
        return {"error": str(e), "Hisse": ticker}

def main():
    print(f"\n--- SEÇİCİ GÜNLÜK ANALİZ MODU ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
    
    reliability_scores = get_reliability_scores(scope="gunluk")
    macro_data = fetch_macro_data()
    
    # --- OTOMATİK FİLTRELEME ---
    # Database'den gelen skorlara göre 0.70 ve üzeri olanları seç
    selected_tickers = [ticker for ticker, score in reliability_scores.items() if score >= 0.70]
    
    print(f"kriter: Güven Skoru >= 0.70")
    print(f"Bulunan Şampiyon Hisseler: {len(selected_tickers)} Adet")
    print(f"Liste: {selected_tickers}")
    
    if not selected_tickers:
        print("UYARI: Kriteri sağlayan hisse bulunamadı! Lütfen önce Reliability Check çalıştırın.")
        return

    print("\nAnaliz Basliyor (HEDEF: YARIN)...")
    print("MOD: İZOLE İŞLEM (Contamination Protection Active) 🛡️")
    
    completed = 0
    total = len(selected_tickers)
    db_manager = DatabaseManager()
    
    from multiprocessing import Pool
    
    # Argümanları hazırla
    tasks = []
    for ticker in selected_tickers:
        score = reliability_scores.get(ticker, 0.50)
        tasks.append((ticker, score, macro_data, 1)) # 1 = Günlük Horizon

    # processes=3 ve maxtasksperchild=1 ile TAM İZOLASYON (3 İşlemci Paralel)
    with Pool(processes=1, maxtasksperchild=1) as pool:
        iterator = pool.imap(process_analysis, tasks)
        
        for res in iterator:
            completed += 1
            if res and "error" not in res:
                # Detaylı Log
                adj_return = res['Beklenen Değişim']
                raw_return = res.get('Ham AI Tahmini', 0.0)
                
                print(f"OK {res['Hisse']}: {res['Sinyal']}")
                print(f"   ► Hedef: %{adj_return} (Ham AI: %{raw_return})")
                
                if abs(adj_return - raw_return) > 0.1:
                     print(f"   ℹ️ (Momentum/Trend Etkisiyle Düzenlendi)")
                try:
                    db_manager.tahmin_kaydet(res, "tahminler_gunluk")
                except Exception as e:
                    print(f"DB Kayit Hatasi ({res['Hisse']}): {e}")
            elif res and "error" in res:
                print(f"HATA ({res['Hisse']}): {res['error']}")
            
            print(f"Ilerleme: {completed}/{total}")

    print("\n✅ SEÇİCİ GÜNLÜK ANALİZ TAMAMLANDI.")

if __name__ == "__main__":
    main()
