from config import BIST100_TICKERS, EPOCHS, LOOKBACK_DAYS, BATCH_SIZE
from src.data_loader import DataManager
from src.model import ModelFactory
from src.database import DatabaseManager 
import numpy as np
import pandas as pd
from datetime import datetime
import concurrent.futures
import sqlite3

def run_backtest_for_stock(ticker, gun_sayisi=10):
    """
    Tek bir hisse için backtest işlemini yürütür.
    Worker process tarafından çağrılır.
    """
    manager = DataManager(lookback_days=LOOKBACK_DAYS)
    
    # Tüm veriyi çek
    full_df = manager.veri_getir_ve_islet(ticker)
    if full_df is None:
        return None
        
    if len(full_df) < (LOOKBACK_DAYS + gun_sayisi + 20):
        return None # Yetersiz veri
    
    hatalar = []
    
    # Son N gün için geriye dönük test
    for i in range(gun_sayisi, 0, -1):
        target_idx = len(full_df) - i
        
        # Geleceği görmemek için veriyi kes
        past_df = full_df.iloc[:target_idx] 
        
        gercek_fiyat = full_df['Close'].iloc[target_idx]
        
        # Hazırlık
        X, y, _, scaled_data = manager.veri_hazirla_lstm(past_df, horizon=1)
        
        if X is None or len(X) < 10:
            continue
            
        # Model Eğitimi (Early Stopping + ReduceLR ile)
        model = ModelFactory.create_lstm_model((X.shape[1], X.shape[2]))
        callbacks = ModelFactory.get_callbacks()
        
        model.fit(
            X, y, 
            batch_size=BATCH_SIZE, 
            epochs=EPOCHS, 
            verbose=0,
            callbacks=callbacks
        )
        
        # Tahmin
        num_features = X.shape[2]
        son_girdiler = scaled_data[-LOOKBACK_DAYS:].reshape(1, LOOKBACK_DAYS, num_features)
        tahmin_scaled = model.predict(son_girdiler, verbose=0)
        
        dummy = np.zeros((1, num_features))
        dummy[0, 0] = tahmin_scaled[0, 0]
        tahmin_fiyat = manager.scaler.inverse_transform(dummy)[0, 0]
        
        # Hata hesapla
        fark_yuzde = abs(tahmin_fiyat - gercek_fiyat) / gercek_fiyat * 100
        hatalar.append(fark_yuzde)
        
    if not hatalar:
        return None
        
    ortalama_hata = np.mean(hatalar)
    basari_orani = "YÜKSEK" if ortalama_hata < 3.0 else ("ORTA" if ortalama_hata < 6.0 else "DÜŞÜK")
    
    return {
        "hisse": ticker,
        "test_tarihi": datetime.now().strftime("%Y-%m-%d"),
        "test_edilen_gun_sayisi": gun_sayisi,
        "ortalama_hata_yuzde": round(ortalama_hata, 2),
        "basari_orani": basari_orani
    }

def main():
    print(f"\n--- KAPSAMLI BACKTEST BAŞLIYOR ({len(BIST100_TICKERS)} Hisse) ---\n")
    print(f"Parametreler: 50 Epoch, {LOOKBACK_DAYS} Gün Hafıza, ATR Dahil, Batch {BATCH_SIZE}")
    print(f"8 İşlemci Çekirdeği ile Test Yapılıyor... 🚀")
    
    db = DatabaseManager() # Tabloları oluşturur
    
    conn = sqlite3.connect("borsa_hafiza.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM backtest_sonuclari") # Temiz sayfa
    conn.commit()
    conn.close()

    total_tasks = len(BIST100_TICKERS)
    completed = 0
    
    # 8 Çekirdek ile Paralel Test
    with concurrent.futures.ProcessPoolExecutor(max_workers=8) as executor:
        future_to_ticker = {executor.submit(run_backtest_for_stock, ticker): ticker for ticker in BIST100_TICKERS}
        
        for future in concurrent.futures.as_completed(future_to_ticker):
            ticker = future_to_ticker[future]
            try:
                result = future.result()
                if result:
                    # Sonucu Veritabanına Yaz
                    conn = sqlite3.connect("borsa_hafiza.db")
                    cursor = conn.cursor()
                    cursor.execute('''
                        INSERT INTO backtest_sonuclari (hisse, test_tarihi, test_edilen_gun_sayisi, ortalama_hata_yuzde, basari_orani)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (
                        result['hisse'], 
                        result['test_tarihi'], 
                        result['test_edilen_gun_sayisi'], 
                        result['ortalama_hata_yuzde'], 
                        result['basari_orani']
                    ))
                    conn.commit()
                    conn.close()
                    
                    print(f"✅ {ticker}: Hata %{result['ortalama_hata_yuzde']} ({result['basari_orani']})")
                else:
                    print(f"⚠️ {ticker}: Test edilemedi (Yetersiz Veri)")
            except Exception as e:
                print(f"❌ {ticker} Hatası: {e}")
            
            completed += 1
            print(f"İlerleme: {completed}/{total_tasks}")

    print("\n✅ TÜM TESTLER TAMAMLANDI.")
    rapor_goster()

def rapor_goster():
    conn = sqlite3.connect("borsa_hafiza.db")
    
    print("\n🏆 EN İYİ 10 TAHMİN (En Düşük Hata)")
    df_best = pd.read_sql_query("SELECT * FROM backtest_sonuclari ORDER BY ortalama_hata_yuzde ASC LIMIT 10", conn)
    print(df_best[['hisse', 'ortalama_hata_yuzde', 'basari_orani']].to_string(index=False))
    
    print("\n⚠️ EN KÖTÜ 10 TAHMİN (En Yüksek Hata)")
    df_worst = pd.read_sql_query("SELECT * FROM backtest_sonuclari ORDER BY ortalama_hata_yuzde DESC LIMIT 10", conn)
    print(df_worst[['hisse', 'ortalama_hata_yuzde', 'basari_orani']].to_string(index=False))
    
    conn.close()

if __name__ == "__main__":
    main()
