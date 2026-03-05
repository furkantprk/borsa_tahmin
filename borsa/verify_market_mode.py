import sys
import os
import pandas as pd
import numpy as np
import io

# Unicode desteği için stdout ayarı
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Path ayarı
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engine import analyze_stock_strategy

# Mock Data Generator
def create_mock_macro(trend="BULL"):
    dates = pd.date_range(end=pd.Timestamp.now(), periods=100)
    if trend == "BULL":
        # Yükselen trend (SMA50 < Fiyat)
        prices = np.linspace(100, 150, 100)
    else:
        # Düşen trend (SMA50 > Fiyat)
        prices = np.linspace(150, 100, 100)
        
    df = pd.DataFrame(index=dates)
    df['XU100'] = prices
    return df

print("\n=== Market Mode & Stop-Loss Testi ===\n")

# 1. BULL MARKET TEST
print("--- Senaryo 1: BOĞA PİYASASI ---")
print("Beklenti: Eşik değer düşmeli (0.40), AL sinyali kolaylaşmalı.")
bull_macro = create_mock_macro("BULL")

# Mock ticker verisi lazım ama analyze_stock_strategy yfinance kullanıyor.
# Bu yüzden gerçek bir ticker kullanacağız ve macro data'yı manipüle edeceğiz.
# THYAO.IS (Güçlü hisse)
try:
    res_bull = analyze_stock_strategy("THYAO.IS", 0.90, bull_macro, mc_simulations=10)
    print(f"Sinyal: {res_bull['Sinyal']}")
    print(f"Stop-Loss: {res_bull.get('Stop-Loss')}")
    print(f"Detay: {res_bull.get('Sinyal Detayı')}")
    
    if "BULL" in res_bull.get('Sinyal Detayı', ""):
        print("✅ Market Mode: BULL algılandı.")
    else:
        print("❌ Market Mode HATALI.")
        
except Exception as e:
    print(f"Test Hatası: {e}")

print("\n--- Senaryo 2: AYI PİYASASI ---")
print("Beklenti: Eşik değer artmalı (0.70), SAT veya NÖTR olmalı.")
bear_macro = create_mock_macro("BEAR")

try:
    res_bear = analyze_stock_strategy("THYAO.IS", 0.90, bear_macro, mc_simulations=10)
    print(f"Sinyal: {res_bear['Sinyal']}")
    print(f"Stop-Loss: {res_bear.get('Stop-Loss')}")
    print(f"Detay: {res_bear.get('Sinyal Detayı')}")
    
    if "BEAR" in res_bear.get('Sinyal Detayı', ""):
        print("✅ Market Mode: BEAR algılandı.")
    else:
        print("❌ Market Mode HATALI.")

except Exception as e:
    print(f"Test Hatası: {e}")
