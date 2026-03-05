import sys
import os
import pandas as pd
import numpy as np
import io
from unittest.mock import patch, MagicMock

# Unicode desteği
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Path ayarı
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.engine import analyze_stock_strategy

# --- MOCK DATA GENERATORS ---

def create_mock_stock_data(trend="FLAT"):
    dates = pd.date_range(end=pd.Timestamp.now(), periods=60)
    if trend == "UP":
        prices = np.linspace(20, 25, 60)
    elif trend == "DOWN":
        prices = np.linspace(25, 20, 60)
    else:
        prices = np.linspace(20, 20.5, 60) + np.random.normal(0, 0.1, 60)
        
    df = pd.DataFrame(index=dates)
    df['Close'] = prices
    df['Open'] = prices 
    df['High'] = prices * 1.01
    df['Low'] = prices * 0.99
    df['Volume'] = 1000000
    df['RVOL'] = 1.0
    return df

def create_mock_macro(sector_code, sector_trend="BULL"):
    dates = pd.date_range(end=pd.Timestamp.now(), periods=60)
    
    # BIST 100 (Baz)
    bist = np.linspace(100, 105, 60)
    
    # Sektör Performansı
    if sector_trend == "BULL":
        # Sektör BIST'i 2ye katlamış (+%10 vs +%5)
        sec = np.linspace(100, 115, 60) 
    elif sector_trend == "BEAR":
        # Sektör ölü (-%5)
        sec = np.linspace(100, 95, 60)
    else:
        sec = bist # Nötr
        
    df = pd.DataFrame(index=dates)
    df['XU100'] = bist
    df['USDTRY'] = 30.0
    df[sector_code] = sec
    
    return df

# --- SIMULATION RUNNER ---

def run_simulation(scenario_name, ticker, sector_code, 
                   stock_trend, sector_trend, 
                   pe_ratio, pb_ratio):
    
    print(f"\n--- SİMÜLASYON: {scenario_name} ---")
    print(f"Hisse: {ticker} ({sector_code})")
    print(f"Durum: Sektör {sector_trend}, Hisse {stock_trend}, F/K: {pe_ratio}, PD/DD: {pb_ratio}")
    
    # 1. Mock Data Setup
    mock_stock = create_mock_stock_data(stock_trend)
    mock_macro = create_mock_macro(sector_code, sector_trend)
    
    # 2. Patching External Dependencies
    with patch('src.engine.DataManager') as MockDataManager, \
         patch('src.engine.ModelFactory') as MockModelFactory, \
         patch('src.engine.yf.Ticker') as MockTicker, \
         patch('src.engine.SentimentAnalyzer') as MockSentiment:
         
        # Mock DataManager
        dm_instance = MockDataManager.return_value
        dm_instance.veri_getir_ve_islet.return_value = mock_stock
        dm_instance.veri_hazirla_lstm.return_value = (np.zeros((1, 60, 5)), np.zeros(1), None, None)
        
        # Mock ModelFactory (Nötr Tahmin Döndür - Sadece Mantığı Test Ediyoruz)
        mf_instance = MockModelFactory.return_value
        current_price = mock_stock['Close'].iloc[-1]
        # (raw_profit, pred_price, min, max, conf)
        # %1 getiri öngörsün (Hafif Pozitif)
        mf_instance.predict_price_with_uncertainty.return_value = (1.0, current_price*1.01, current_price*0.9, current_price*1.1, 0.80)
        
        # Mock Fundamentals (yf.Ticker)
        ticker_instance = MockTicker.return_value
        ticker_instance.info = {
            'trailingPE': pe_ratio,
            'priceToBook': pb_ratio,
            'sector': 'Financial Services' # Önemsiz, engine.py manuel haritaya bakıyor
        }
        
        # Mock Sentiment
        MockSentiment.get_sentiment_score.return_value = 0.5 # Hafif pozitif haber
        
        # 3. Run Analysis
        try:
            # engine.py içinde SECTOR_MAP statik. Test için uygun hisse kodunu kullanmalıyız.
            # AKBNK -> XBANK, THYAO -> XUSIN
            result = analyze_stock_strategy(ticker, 0.90, mock_macro, mc_simulations=10)
            
            if result:
                print(f"✅ Sinyal: {result['Sinyal']}")
                print(f"   AI Güveni: {result['Yapay Zeka Güveni']}")
                print(f"   Beklenen Değişim: %{result['Beklenen Değişim']}")
                print(f"   Detay: {result.get('Sinyal Detayı')}")
                
                # History loglara erişmek için (Sadece debug)
                # print(result)
            else:
                print("❌ Sonuç üretilemedi.")
                
        except Exception as e:
            print(f"HATA: {e}")
            import traceback
            traceback.print_exc()

# --- SCENARIOS ---

# Senaryo 1: "Sektör Yıldızı & Ucuz" (AKBNK)
# Sektör Rallide, F/K 4.0 (Bedava), Hisse Yükselişte
run_simulation(
    scenario_name="Banka Rallisi & Ucuz Hisse",
    ticker="AKBNK.IS",
    sector_code="XBANK",
    stock_trend="UP",
    sector_trend="BULL",
    pe_ratio=4.0,
    pb_ratio=0.8
)

# Senaryo 2: "Pahalı & Sektör Zayıf" (THYAO Örneği - Kötü senaryo)
# Sektör Düşüşte, F/K 40.0 (Pahalı), Hisse Yatay
run_simulation(
    scenario_name="Sanayi Çöküşü & Pahalı Hisse",
    ticker="THYAO.IS",
    sector_code="XUSIN",
    stock_trend="FLAT",
    sector_trend="BEAR",
    pe_ratio=40.0,
    pb_ratio=5.0
)

# Senaryo 3: "Nötr Piyasa"
run_simulation(
    scenario_name="Sakin Piyasa",
    ticker="SISE.IS",
    sector_code="XUSIN",
    stock_trend="FLAT",
    sector_trend="FLAT",
    pe_ratio=10.0,
    pb_ratio=1.5
)
