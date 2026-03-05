import yfinance as yf
import pandas as pd
import numpy as np
import pandas_ta as ta
import sqlite3
import time
import requests
from datetime import datetime
from sklearn.preprocessing import MinMaxScaler
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout
import os

# TensorFlow uyarılarını temizle
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'

class BistTraderAI:
    def __init__(self, tickers, lookback_days=60, db_name="borsa_hafiza.db"):
        self.tickers = tickers
        self.lookback = lookback_days
        self.db_name = db_name
        self.scaler = MinMaxScaler(feature_range=(0, 1))
        self.veritabani_kur()

    def veritabani_kur(self):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tahminler (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tarih TEXT,
                hisse TEXT,
                guncel_fiyat REAL,
                ai_tahmin_fiyat REAL,
                beklenen_degisim REAL,
                sinyal TEXT,
                kayit_zamani TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
        conn.close()

    def tahmin_kaydet(self, veri):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        sql = '''INSERT INTO tahminler (tarih, hisse, guncel_fiyat, ai_tahmin_fiyat, beklenen_degisim, sinyal)
                 VALUES (?, ?, ?, ?, ?, ?)'''
        cursor.execute(sql, (
            datetime.now().strftime("%Y-%m-%d"),
            veri['Hisse'],
            float(veri['Güncel Fiyat']),
            float(veri['AI Tahmini (Yarın)']),
            float(veri['Beklenen Değişim'].replace('%','')),
            veri['Sinyal']
        ))
        conn.commit()
        conn.close()

    def veri_getir_ve_islet(self, ticker):
        try:
            # 1. Veri İndirme
            df = yf.download(ticker, period="2y", interval="1d", progress=False, auto_adjust=True)
            
            # MultiIndex Temizliği
            if isinstance(df.columns, pd.MultiIndex):
                try: df.columns = df.columns.droplevel(1) 
                except: pass

            # Sütun İsim Kontrolü
            if 'Close' not in df.columns:
                if 'Adj Close' in df.columns:
                    df = df.rename(columns={'Adj Close': 'Close'})
                elif len(df.columns) > 0:
                    df['Close'] = df.iloc[:, 0] # İlk sütunu Close kabul et
                else:
                    return None

            if df.empty or len(df) < 100: return None

            # --- FEATURE ENGINEERING (AKILLI SÜTUN SEÇİMİ) ---
            
            # 1. RSI
            df['RSI'] = ta.rsi(df['Close'], length=14)
            
            # 2. MACD
            macd = ta.macd(df['Close'])
            if macd is not None:
                # MACD sütununu dinamik bul (Genelde 'MACD' ile başlar)
                macd_col = [c for c in macd.columns if c.startswith('MACD') and not c.startswith('MACDh') and not c.startswith('MACDs')]
                if macd_col:
                    df['MACD'] = macd[macd_col[0]]
                else:
                    return None # MACD hesaplanamadı
            else: return None
                
            # 3. Bollinger Bands (HATA BURADAYDI - DÜZELTİLDİ)
            bb = ta.bbands(df['Close'], length=20)
            if bb is not None:
                # 'BBU' (Bollinger Band Upper) ile başlayan sütunu bul
                upper_col = [c for c in bb.columns if c.startswith('BBU')]
                if upper_col:
                    df['UPPER_BB'] = bb[upper_col[0]]
                else:
                    return None # Üst bant bulunamadı
            else: return None
            
            # 4. OBV
            if 'Volume' in df.columns:
                df['OBV'] = ta.obv(df['Close'], df['Volume'])
            else:
                df['OBV'] = 0
            
            df.dropna(inplace=True)
            
            if len(df) < 65: return None
            return df
            
        except Exception as e:
            # print(f"HATA ({ticker}): {e}") # Hata detayını görmek istersen aç
            return None

    def veri_hazirla_lstm(self, df):
        features = ['Close', 'RSI', 'MACD', 'UPPER_BB', 'OBV']
        
        # Sütun kontrolü
        if not all(col in df.columns for col in features):
            return None, None, None, None
            
        data = df[features].values
        scaled_data = self.scaler.fit_transform(data)
        
        X, y = [], []
        for i in range(self.lookback, len(scaled_data)):
            X.append(scaled_data[i-self.lookback:i])
            y.append(scaled_data[i, 0])
            
        return np.array(X), np.array(y), df, scaled_data

    def model_olustur(self, input_shape):
        model = Sequential()
        model.add(LSTM(50, return_sequences=False, input_shape=input_shape))
        model.add(Dropout(0.2))
        model.add(Dense(16))
        model.add(Dense(1))
        model.compile(optimizer='adam', loss='mean_squared_error')
        return model

    def piyasayi_tara_ve_kaydet(self):
        print(f"\n--- BIST 100 ANALİZİ BAŞLIYOR ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
        basarili_sayisi = 0
        
        for i, ticker in enumerate(self.tickers):
            print(f"[{i+1}/{len(self.tickers)}] {ticker}...", end=" ")
            
            try:
                df = self.veri_getir_ve_islet(ticker)
                
                if df is None:
                    print("❌ (Veri/İndikatör Hatası)")
                    continue

                X, y, orjinal_df, scaled_data = self.veri_hazirla_lstm(df)
                
                if X is None:
                    print("❌ (Matris Hatası)")
                    continue
                
                # Model Eğitimi (Hızlı olması için epochs=1)
                model = self.model_olustur((X.shape[1], X.shape[2]))
                model.fit(X, y, batch_size=16, epochs=1, verbose=0) 
                
                # Tahmin
                son_girdiler = scaled_data[-self.lookback:].reshape(1, self.lookback, 5)
                tahmin_scaled = model.predict(son_girdiler, verbose=0)
                
                dummy = np.zeros((1, 5))
                dummy[0, 0] = tahmin_scaled[0, 0]
                tahmin_fiyat = self.scaler.inverse_transform(dummy)[0, 0]
                
                guncel_fiyat = orjinal_df['Close'].iloc[-1]
                fark_yuzde = ((tahmin_fiyat - guncel_fiyat) / guncel_fiyat) * 100
                
                # Karar
                sinyal = "NÖTR"
                if fark_yuzde > 2.0: sinyal = "GÜÇLÜ AL"
                elif fark_yuzde > 0.5: sinyal = "AL"
                elif fark_yuzde < -2.0: sinyal = "GÜÇLÜ SAT"
                
                sonuc_dict = {
                    "Hisse": ticker,
                    "Güncel Fiyat": f"{guncel_fiyat:.2f}",
                    "AI Tahmini (Yarın)": f"{tahmin_fiyat:.2f}",
                    "Beklenen Değişim": f"%{fark_yuzde:.2f}",
                    "Sinyal": sinyal
                }
                
                self.tahmin_kaydet(sonuc_dict)
                print(f"✅ {sinyal} (%{fark_yuzde:.2f})")
                basarili_sayisi += 1
                
            except Exception as e:
                print(f"HATA: {e}")
                
            time.sleep(0.2) # Hızlandırdım (0.2sn)

        print(f"\nTarama Bitti. Toplam {basarili_sayisi} hisse analiz edildi.")

# --- TAM BIST 100 LİSTESİ (Sorunlu hisseleri temizledim) ---
bist100_listesi = [
    'AEFES.IS', 'AGHOL.IS', 'AHGAZ.IS', 'AKBNK.IS', 'AKCNS.IS', 'AKFGY.IS', 'AKFYE.IS', 'AKSA.IS', 'AKSEN.IS', 'ALARK.IS',
    'ALBRK.IS', 'ALFAS.IS', 'ARCLK.IS', 'ASELS.IS', 'ASTOR.IS', 'ASUZU.IS', 'AYDEM.IS', 'BAGFS.IS', 'BERA.IS', 'BIMAS.IS',
    'BIOEN.IS', 'BRSAN.IS', 'BRYAT.IS', 'BUCIM.IS', 'CANTE.IS', 'CCOLA.IS', 'CEMTS.IS', 'CIMSA.IS', 'CWENE.IS', 'DOAS.IS',
    'DOHOL.IS', 'ECILC.IS', 'ECZYT.IS', 'EGEEN.IS', 'EKGYO.IS', 'ENJSA.IS', 'ENKAI.IS', 'EREGL.IS', 'EUPWR.IS', 'EUREN.IS',
    'FROTO.IS', 'GARAN.IS', 'GENIL.IS', 'GESAN.IS', 'GLYHO.IS', 'GUBRF.IS', 'GWIND.IS', 'HALKB.IS', 'HEKTS.IS', 'IMASM.IS',
    'ISCTR.IS', 'ISDMR.IS', 'ISGYO.IS', 'ISMEN.IS', 'IZMDC.IS', 'KARSN.IS', 'KAYSE.IS', 'KCAER.IS', 'KCHOL.IS',
    'KMPUR.IS', 'KONTR.IS', 'KONYA.IS', 'KORDS.IS', 'KRDMD.IS', 'KZBGY.IS', 'MAVI.IS', 'MGROS.IS',
    'MIATK.IS', 'ODAS.IS', 'OTKAR.IS', 'OYAKC.IS', 'PENTA.IS', 'PETKM.IS', 'PGSUS.IS', 'PSGYO.IS', 'QUAGR.IS', 'SAHOL.IS',
    'SASA.IS', 'SAYAS.IS', 'SDTTR.IS', 'SISE.IS', 'SKBNK.IS', 'SMRTG.IS', 'SOKM.IS', 'TAVHL.IS', 'TCELL.IS', 'THYAO.IS',
    'TKFEN.IS', 'TOASO.IS', 'TSKB.IS', 'TTKOM.IS', 'TTRAK.IS', 'TUKAS.IS', 'TUPRS.IS', 'ULKER.IS', 'VAKBN.IS', 'VESBE.IS',
    'VESTL.IS', 'YEOTK.IS', 'YKBNK.IS', 'YYLGD.IS', 'ZOREN.IS'
]

if __name__ == "__main__":
    # Tüm liste ile başlat
    bot = BistTraderAI(bist100_listesi, lookback_days=60)
    bot.piyasayi_tara_ve_kaydet()
    
    print("\n--- 🚀 GÜNÜN FIRSATLARI (AL VE GÜÇLÜ AL) ---")
    conn = sqlite3.connect("borsa_hafiza.db")
    today_date = datetime.now().strftime("%Y-%m-%d")
    df = pd.read_sql_query(f"""
        SELECT hisse, sinyal, beklenen_degisim, guncel_fiyat, ai_tahmin_fiyat 
        FROM tahminler 
        WHERE tarih = '{today_date}' AND (sinyal = 'AL' OR sinyal = 'GÜÇLÜ AL')
        ORDER BY beklenen_degisim DESC
    """, conn)
    
    if not df.empty:
        print(df.to_string(index=False))
    else:
        print("Bugün için kriterlere uyan yükseliş sinyali yok.")
    
    conn.close()