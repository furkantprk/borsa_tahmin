from config import BIST100_TICKERS, DB_NAME, LOOKBACK_DAYS, EPOCHS, BATCH_SIZE
from src.database import DatabaseManager
from src.data_loader import DataManager
from src.model import ModelFactory

import numpy as np
import time
from datetime import datetime
import pandas as pd
import sqlite3
import concurrent.futures

# Tek bir hisseyi analiz eden fonksiyon (ProcessPoolWorker tarafından çalıştırılır)
def analyze_single_stock(ticker):
    """
    Tek bir hisse senedi için veri çeker, 3 farklı senaryo (1, 5, 22 gün) için 
    tahmin yapar ve sonuçları döndürür.
    """
    results = []
    
    # Her process kendi DataManager'ını oluşturmalı
    data_manager = DataManager(lookback_days=LOOKBACK_DAYS)
    
    # 1. Veri İndirme
    df = data_manager.veri_getir_ve_islet(ticker)
    if df is None:
        return [] # Başarısız

    # Horizon ayarları: (Horizon Değeri, Tablo Adı, Açıklama, Limit Var Mı?)
    senaryolar = [
        (1, "tahminler_gunluk", "Günlük", True),
        (5, "tahminler_haftalik", "Haftalık", False),
        (22, "tahminler_aylik", "Aylık", False)
    ]

    for horizon, tablo_adi, aciklama, limit_uygula in senaryolar:
        try:
            X, y, orjinal_df, scaled_data = data_manager.veri_hazirla_lstm(df, horizon)
            
            if X is None or len(X) == 0:
                continue
            
            # Model Eğitimi (Her horizon için yeni model)
            model = ModelFactory.create_lstm_model((X.shape[1], X.shape[2]))
            
            # Callbacks (EarlyStop, ReduceLR)
            callbacks = ModelFactory.get_callbacks()
            
            model.fit(
                X, y, 
                batch_size=BATCH_SIZE, 
                epochs=EPOCHS, 
                verbose=0,
                callbacks=callbacks
            )
            
            # Tahmin Yapma
            num_features = X.shape[2]
            son_girdiler = scaled_data[-LOOKBACK_DAYS:].reshape(1, LOOKBACK_DAYS, num_features)
            tahmin_scaled = model.predict(son_girdiler, verbose=0)
            
            dummy = np.zeros((1, num_features))
            dummy[0, 0] = tahmin_scaled[0, 0]
            tahmin_fiyat = data_manager.scaler.inverse_transform(dummy)[0, 0]
            
            guncel_fiyat = orjinal_df['Close'].iloc[-1]
            
            # %10 LİMİT KONTROLÜ (Sadece Günlük İçin)
            if limit_uygula:
                max_fiyat = guncel_fiyat * 1.10
                min_fiyat = guncel_fiyat * 0.90
                if tahmin_fiyat > max_fiyat:
                    tahmin_fiyat = max_fiyat
                elif tahmin_fiyat < min_fiyat:
                    tahmin_fiyat = min_fiyat

            fark_yuzde = ((tahmin_fiyat - guncel_fiyat) / guncel_fiyat) * 100
            
            # Karar
            sinyal = "NÖTR"
            if fark_yuzde > 2.0: sinyal = "GÜÇLÜ AL"
            elif fark_yuzde > 0.5: sinyal = "AL"
            elif fark_yuzde < -2.0: sinyal = "GÜÇLÜ SAT"
            elif fark_yuzde < -0.5: sinyal = "SAT"
            
            sonuc_dict = {
                "Hisse": ticker,
                "Güncel Fiyat": f"{guncel_fiyat:.2f}",
                "AI Tahmini": f"{tahmin_fiyat:.2f}",
                "Beklenen Değişim": f"%{fark_yuzde:.2f}",
                "Sinyal": sinyal
            }
            
            results.append((tablo_adi, sonuc_dict, aciklama, fark_yuzde))
            
        except Exception as e:
            # Hata durumunda loglanabilir ama worker'ı durdurmasın
            pass
            
    return results

def main():
    start_time = time.time()
    print(f"\n--- BIST 100 PARALEL ANALİZ BAŞLIYOR ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
    print(f"Parametreler: {EPOCHS} Epoch, {BATCH_SIZE} Batch Size")
    print(f"8 İşlemci Çekirdeği ile Analiz Yapılıyor... 🚀")
    
    # Veritabanı yöneticisi (Sadece ana process yazar)
    db = DatabaseManager(DB_NAME)
    
    total_tickers = len(BIST100_TICKERS)
    completed_stocks = 0
    total_predictions = 0

    # ProcessPoolExecutor ile paralel çalıştırma
    # max_workers=8 olarak ayarlı (Kullanıcı İsteği)
    with concurrent.futures.ProcessPoolExecutor(max_workers=8) as executor:
        # Gelecek nesneleri (futures) oluştur
        future_to_ticker = {executor.submit(analyze_single_stock, ticker): ticker for ticker in BIST100_TICKERS}
        
        for future in concurrent.futures.as_completed(future_to_ticker):
            ticker = future_to_ticker[future]
            try:
                stock_results = future.result()
                
                if stock_results:
                    for tablo_adi, data, aciklama, degisim in stock_results:
                        db.tahmin_kaydet(data, tablo_adi)
                        print(f"✅ {ticker} [{aciklama}]: %{degisim:.2f}")
                        total_predictions += 1
                else:
                    print(f"❌ {ticker}: Veri alınamadı veya hesaplanamadı.")
                    
            except Exception as exc:
                print(f"❌ {ticker} analizinde hata oluştu: {exc}")
            
            completed_stocks += 1
            print(f"--- İlerleme: {completed_stocks}/{total_tickers} ---")

    duration = time.time() - start_time
    print(f"\n✅ Tarama Tamamlandı. Süre: {duration/60:.2f} dakika.")
    print(f"Toplam {total_predictions} tahmin kaydedildi.")
    
    raporla()

def raporla():
    print("\n--- 🚀 GÜNLÜK FIRSATLAR (ÖZET) ---")
    conn = sqlite3.connect(DB_NAME)
    today_date = datetime.now().strftime("%Y-%m-%d")
    
    query = f"""
        SELECT hisse, sinyal, beklenen_degisim, guncel_fiyat, ai_tahmin_fiyat 
        FROM tahminler_gunluk 
        WHERE tarih = '{today_date}' AND (sinyal = 'AL' OR sinyal = 'GÜÇLÜ AL')
        ORDER BY beklenen_degisim DESC
    """
    
    try:
        df = pd.read_sql_query(query, conn)
        if not df.empty:
            print(df.to_string(index=False))
        else:
            print("Bugün için kriterlere uyan günlük yükseliş sinyali yok.")
    except Exception as e:
        print(f"Rapor alınırken hata: {e}")
    
    conn.close()

if __name__ == "__main__":
    main()
