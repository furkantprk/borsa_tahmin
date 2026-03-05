import sys
import os
import pandas as pd
import numpy as np
import io

# Unicode desteği
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Path ayarı
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engine import analyze_stock_strategy

# Mock Data Generator
def create_mock_macro_with_sectors(sector_trend="BULL"):
    dates = pd.date_range(end=pd.Timestamp.now(), periods=50)
    
    # BIST 100 Yatay/Hafif Artı
    bist_prices = np.linspace(100, 102, 50)
    
    # Sektör (XBANK)
    if sector_trend == "BULL":
        # Sektör Rallide (+%10)
        sector_prices = np.linspace(100, 110, 50)
    else:
        # Sektör Zayıf
        sector_prices = np.linspace(100, 95, 50)
        
    df = pd.DataFrame(index=dates)
    df['XU100'] = bist_prices
    df['XBANK'] = sector_prices
    
    return df

print("\n=== Phase 3: Sector Analysis Verification ===\n")

from unittest.mock import patch, MagicMock

# Mock Stock Data Generator
def create_mock_stock_data():
    dates = pd.date_range(end=pd.Timestamp.now(), periods=100)
    prices = np.linspace(20, 22, 100)
    df = pd.DataFrame(index=dates)
    df['Close'] = prices
    df['Open'] = prices * 0.99
    df['High'] = prices * 1.01
    df['Low'] = prices * 0.98
    df['Volume'] = 1000000
    df['RVOL'] = 1.0
    return df

print("\n=== Phase 3: Sector Analysis Verification ===\n")

print("--- Senaryo 1: BANKACILIK RALLİSİ (XBANK > BIST) ---")
print("Beklenti: AKBNK.IS için 'Sektör Rallisi' mesajı ve +%1.5 Boost.")

mock_macro = create_mock_macro_with_sectors("BULL")
mock_stock = create_mock_stock_data()

# Mocking DataManager inside engine.py
with patch('src.engine.DataManager') as MockDataManager:
    # Setup mock instance
    instance = MockDataManager.return_value
    instance.veri_getir_ve_islet.return_value = mock_stock
    # Mock prepare method too since it is called
    instance.veri_hazirla_lstm.return_value = (np.zeros((1, 60, 5)), np.zeros(1), None, None)
    
    # Mock ModelFactory to avoid LSTM prediction errors
    with patch('src.engine.ModelFactory') as MockModelFactory:
        model_instance = MockModelFactory.return_value
        # return: (raw, price, min, max, conf)
        model_instance.predict_price_with_uncertainty.return_value = (0, 22.5, 21.0, 24.0, 0.85)

        try:
            res = analyze_stock_strategy("AKBNK.IS", 0.90, mock_macro, mc_simulations=10)
            
            if res:
                print(f"Hisse: {res['Hisse']}")
                print(f"Sinyal Detayı: {res.get('Sinyal Detayı')}")
                print(f"Risk Puanlı Getiri: {res.get('Risk Puanlı Getiri')}")
                
                if "Sektör Boost" in str(res): # String içinde arama
                     pass 
                     
                # Loglara direkt erişemesek de Sinyal Detayı'na bakalım
                # engine.py'de Sinyal Detayı = market_mode_msg.
                # Sektör mesajı history_log'da.
                # Ama Beklenen Değişim (Risk Puanlı Getiri) artmış olmalı.
                # Ham getiri: (22.5 - 22.0)/22.0 = %2.27
                # Boost (+1.5) ile %3.77 olmalı.
            else:
                print("Sonuç Dönmedi.")
                
        except Exception as e:
            print(f"Test Hatası: {e}")
            import traceback
            traceback.print_exc()

print("\n--- Senaryo 2: SEKTÖR ZAYIF ---")
print("Beklenti: Ceza puanı veya nötr.")
mock_macro_bear = create_mock_macro_with_sectors("BEAR")

with patch('src.engine.DataManager') as MockDataManager:
    instance = MockDataManager.return_value
    instance.veri_getir_ve_islet.return_value = mock_stock
    instance.veri_hazirla_lstm.return_value = (np.zeros((1, 60, 5)), np.zeros(1), None, None)
    
    with patch('src.engine.ModelFactory') as MockModelFactory:
        model_instance = MockModelFactory.return_value
        model_instance.predict_price_with_uncertainty.return_value = (0, 22.5, 21.0, 24.0, 0.85)

        try:
            res = analyze_stock_strategy("AKBNK.IS", 0.90, mock_macro_bear, mc_simulations=10)
            print(f"Sinyal Detayı (Bear): {res.get('Sinyal Detayı')}")
            print(f"Risk Puanlı Getiri (Bear): {res.get('Risk Puanlı Getiri')}")
        except Exception as e:
            print(f"Test Hatası: {e}")

print("\n--- Senaryo 3: TRAILING STOP (YÜKSELİŞ TRENDİ) ---")
print("Beklenti: Trailing Stop, normal Stop-Loss'tan daha yukarıda (fiyata yakın) olmalı.")

# Yükseliş Trendi Mock Data
mock_uptrend = create_mock_stock_data()
# Fiyatlar 20 -> 22. Son fiyat 22.
# SMA200 < 22 olmalı (Data 100 gün, linear artış, ortalama ~21 olur)

with patch('src.engine.DataManager') as MockDataManager:
    instance = MockDataManager.return_value
    instance.veri_getir_ve_islet.return_value = mock_uptrend
    instance.veri_hazirla_lstm.return_value = (np.zeros((1, 60, 5)), np.zeros(1), None, None)
    
    with patch('src.engine.ModelFactory') as MockModelFactory:
        model_instance = MockModelFactory.return_value
        model_instance.predict_price_with_uncertainty.return_value = (0, 23.0, 22.0, 24.0, 0.90)

        try:
            res = analyze_stock_strategy("AKBNK.IS", 0.90, mock_macro, mc_simulations=10)
            if res:
                sl = res.get('Stop-Loss')
                ts = res.get('Trailing Stop') # Bu key'i return dict'e eklememiz lazım engine.py'de!
                
                sl = res.get('Stop-Loss')
                ts = res.get('Trailing Stop')
                print(f"Fiyat: 22.0  (Mock Uptrend)")
                print(f"Stop-Loss: {sl}")
                print(f"Trailing Stop: {ts}")
                
                if ts > sl:
                    print("✅ BAŞARILI: Trailing Stop, normal Stop-Loss'tan daha yukarıda (kârı koruyor).")
                else:
                    print("❌ HATA: Trailing Stop beklenen gibi değil.")

        except Exception as e:
            print(f"Test Hatası: {e}")
