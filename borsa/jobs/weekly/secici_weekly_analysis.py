
import sys
import os
# Path ayarı: jobs/weekly/ -> root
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
        
        # Analizi yap (MC Simulations = 50)
        res = analyze_stock_strategy(ticker, score, macro_data, mc_simulations=100, target_horizons=[horizon])
        return res
    except Exception as e:
        return {"error": str(e), "Hisse": ticker}

def main():
    print(f"\n--- SEÇİCİ HAFTALIK ANALİZ MODU ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
    
    # 1. Haftalık Skorları Çek
    reliability_scores = get_reliability_scores(scope="haftalik")
    macro_data = fetch_macro_data()
    
    # --- OTOMATİK FİLTRELEME ---
    # Kriter: Haftalık Skoru 0.69 ve üzeri olanlar (Kullanıcı İsteği)
    selected_tickers = [ticker for ticker, score in reliability_scores.items() if score >= 0.69]
    
    print(f"Kriter: Güven Skoru >= 0.69 (Haftalık)")
    print(f"Bulunan Şampiyon Hisseler: {len(selected_tickers)} Adet")
    print(f"Liste: {selected_tickers}")
    
    if not selected_tickers:
        print("UYARI: Kriteri sağlayan hisse bulunamadı! Lütfen önce Weekly Reliability Check çalıştırın.")
        return

    print("\nAnaliz Basliyor (HEDEF: 1 HAFTA SONRASI)...")
    print("MOD: İZOLE İŞLEM (Contamination Protection Active) 🛡️")
    
    completed = 0
    total = len(selected_tickers)
    db_manager = DatabaseManager()
    
    from multiprocessing import Pool
    
    # Argümanları hazırla
    tasks = []
    for ticker in selected_tickers:
        score = reliability_scores.get(ticker, 0.50)
        tasks.append((ticker, score, macro_data, 5)) # 5 = Haftalık Horizon

    # processes=3 ve maxtasksperchild=1 ile TAM İZOLASYON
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
                    # Haftalık Sonuçlar Tablosuna Kayıt
                    db_manager.tahmin_kaydet(res, "tahminler_haftalik")
                except Exception as e:
                    print(f"DB Kayit Hatasi ({res['Hisse']}): {e}")
            elif res and "error" in res:
                print(f"HATA ({res['Hisse']}): {res['error']}")
            
            print(f"Ilerleme: {completed}/{total}")

    print("\n✅ SEÇİCİ HAFTALIK ANALİZ TAMAMLANDI.")

if __name__ == "__main__":
    main()
