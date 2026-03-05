import sys
import os
import pandas as pd
import io

# Unicode desteği
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Path ayarı
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engine import analyze_stock_strategy, fetch_macro_data

print("\n=== BRSAN Analiz Dedektifi ===\n")

from unittest.mock import patch, MagicMock
from datetime import datetime

print("\n=== BRSAN Analiz Dedektifi (Breakout Test) ===\n")

# Mock Dataframe oluştur (Breakout Senaryosu)
# Fiyat: 20 günlük zirveyi kıran bir kapanış
# RVOL: 4.0 (Patlama)
dates = pd.date_range(end=datetime.now(), periods=250)
data = {
    'Open': [100] * 249 + [105],
    'High': [102] * 249 + [110], # Eski zirve 102, yeni zirve 110!
    'Low': [98] * 250,
    'Close': [100] * 249 + [108], # Kapanış (108) > Eski Zirve (102)
    'Volume': [1000] * 249 + [5000], # Hacim 5x
    'RVOL': [1.0] * 249 + [4.0] # RVOL 4.0
}
df_mock = pd.DataFrame(data, index=dates)

# Teknik İndikatörleri Hesapla (LSTM için gerekli)
import pandas_ta as ta
df_mock.ta.sma(length=50, append=True)
df_mock.ta.sma(length=200, append=True)
df_mock.ta.rsi(length=14, append=True)
df_mock.ta.macd(append=True)
df_mock.ta.bbands(length=20, append=True) # Bollinger Bands Ekle

# Sütun adlarını düzelt (pandas_ta varsayılan adları farklı olabilir)
# BBands genelde BBL_20_2.0, BBM_20_2.0, BBU_20_2.0 döner
df_mock.rename(columns={
    'SMA_50': 'SMA_50', 
    'SMA_200': 'SMA_200', 
    'RSI_14': 'RSI', 
    'MACD_12_26_9': 'MACD', 
    'MACDs_12_26_9': 'MACD_Signal',
    'BBU_20_2.0': 'UPPER_BB',
    'BBL_20_2.0': 'LOWER_BB'
}, inplace=True)

# Debug: Kolon isimlerini kontrol et
print("Mevcut Kolonlar:", df_mock.columns.tolist())

# Eğer rename çalışmadıysa manuel map etmeyi dene
if 'UPPER_BB' not in df_mock.columns:
    cols = df_mock.columns
    bbu = [c for c in cols if c.startswith('BBU')][0]
    bbl = [c for c in cols if c.startswith('BBL')][0]
    df_mock.rename(columns={bbu: 'UPPER_BB', bbl: 'LOWER_BB'}, inplace=True)

# Eksik sütunları doldur (Previous values)
df_mock['SMA_50_Prev'] = df_mock['SMA_50'].shift(1)
df_mock['SMA_200_Prev'] = df_mock['SMA_200'].shift(1)
df_mock = df_mock.bfill().fillna(0) # Deprecated method fix

# Engine içindeki DataManager'ı mockla
with patch('src.data_loader.DataManager.veri_getir_ve_islet') as mock_method:
    mock_method.return_value = df_mock
    
    # BRSAN için analiz
    try:
        macro_data = fetch_macro_data()
        
        ticker = "BRSAN.IS"
        print(f"{ticker} analiz ediliyor (MOCK DATA)...")
        
        # Güven skoru 0.82
        res = analyze_stock_strategy(ticker, 0.82, macro_data, mc_simulations=10)
        
        if res:
            print(f"\nSonuç: {res['Sinyal']}")
            print(f"Risk Puanlı Getiri: %{res['Risk Puanlı Getiri']}")
            
            print("\n--- ANALİZ GÜNLÜĞÜ ---")
            logs = res.get('Analiz Günlüğü', [])
            for log in logs:
                print(f"- {log}")
                
            if any("BREAKOUT" in log for log in logs):
                print("\n✅ TEST BAŞARILI: Breakout tespit edildi ve boost uygulandı!")
            else:
                print("\n❌ TEST BAŞARISIZ: Breakout tespit edilmedi.")
                
        else:
            print("Sonuç dönmedi.")

    except Exception as e:
        print(f"Hata: {e}")
        import traceback
        traceback.print_exc()
