import yfinance as yf
import pandas as pd
import numpy as np
import pandas_ta as ta
from sklearn.preprocessing import StandardScaler

class DataManager:
    def __init__(self, lookback_days=60):
        self.lookback = lookback_days
        self.scaler = StandardScaler()

    def veri_getir_ve_islet(self, ticker, macro_data=None):
        try:
            # 1. Veri İndirme (Sadece Hisse)
            import time
            df = pd.DataFrame()
            for attempt in range(3):
                try:
                    df = yf.download(ticker, period="2y", interval="1d", progress=False, auto_adjust=True, threads=False)
                    if not df.empty:
                        break
                except Exception:
                    time.sleep(1 + attempt)
            
            if df.empty:
                 print(f"HATA {ticker}: Veri indirilemedi (Boş Dataframe).")
                 return None
            
            # --- 2. Sütun ve MultiIndex Temizliği ---
            # Hedef: Düz (Single Level) bir DataFrame: ['Close', 'High', 'Low', 'Open', 'Volume']
            
            if isinstance(df.columns, pd.MultiIndex):
                # Genelde yf.download -> (Price, Ticker) döner.
                # Eğer seviye 1'de Ticker varsa onu sileriz.
                try: 
                    # Ticker seviyesini düşür
                    if df.columns.nlevels > 1:
                         df.columns = df.columns.droplevel(1)
                except: 
                    pass
            
            # Hala MultiIndex ise veya Ticker sütun adıysa düzelt
            if ticker in df.columns:
                 df.rename(columns={ticker: 'Close'}, inplace=True)
            elif 'Close' not in df.columns and len(df.columns) > 0:
                 # 'Close' yoksa ilk sütunu 'Close' yap (Yedek plan)
                 df['Close'] = df.iloc[:, 0]
            
            # Duplicate sütun varsa temizle (Bu 'The truth value of a Series is ambiguous' hatasını çözer)
            df = df.loc[:, ~df.columns.duplicated()]
                 
            # Gerekli sütunlar var mı kontrolü
            required_cols = ['Close', 'High', 'Low']
            # Bazen auto_adjust=True sadece Close döndürür
            if 'Close' in df.columns:
                if 'High' not in df.columns: df['High'] = df['Close']
                if 'Low' not in df.columns: df['Low'] = df['Close']
                if 'Volume' not in df.columns: df['Volume'] = 0
            else:
                 print(f"HATA {ticker}: 'Close' sütunu bulunamadı. Mevcut: {df.columns.tolist()}")
                 return None

            # --- 3. Makro Veri Birleştirme ---
            if macro_data is not None:
                try:
                    # Tarih indeksine göre birleştir
                    df = df.join(macro_data, how='left')
                    df['XU100'] = df['XU100'].ffill().fillna(0)
                    df['USDTRY'] = df['USDTRY'].ffill().fillna(0)
                except:
                    df['XU100'] = 0
                    df['USDTRY'] = 0
            else:
                 df['XU100'] = 0
                 df['USDTRY'] = 0

            # Yeterli veri kontrolü
            if len(df) < 100: 
                print(f"HATA {ticker}: Veri çok kısa ({len(df)} satır).")
                return None

            # --- 4. Teknik Analiz (Feature Engineering) ---
            try:
                # DEBUG START
                # print(f"DEBUG {ticker} BEFORE RSI:")
                # print(f"Shape: {df.shape}")
                # print(f"Dtypes:\n{df.dtypes}")
                # print(f"Head:\n{df.head(2)}")
                # DEBUG END

                # RSI
                # Check for NaNs in Close
                if df['Close'].isnull().all():
                     print(f"HATA {ticker}: Close tamamen NaN.")
                     return None
                
                # Check numeric
                if not pd.api.types.is_numeric_dtype(df['Close']):
                     print(f"HATA {ticker}: Close numerik degil. {df['Close'].dtype}")
                     try: df['Close'] = pd.to_numeric(df['Close'], errors='coerce')
                     except: pass
                
                rsi = ta.rsi(df['Close'], length=14)
                if rsi is None: 
                    # Detaylı Hata
                    print(f"HATA {ticker}: RSI None döndü. Len: {len(df)}")
                    print(f"Close Head: {df['Close'].head(5).tolist()}")
                    return None
                df['RSI'] = rsi

                # SMA
                df['SMA_50'] = ta.sma(df['Close'], length=50) 
                df['SMA_200'] = ta.sma(df['Close'], length=200)
                
                # ATR
                atr = ta.atr(df['High'], df['Low'], df['Close'], length=14)
                if atr is None: 
                    print(f"HATA {ticker}: ATR hesaplanamadı.")
                    return None
                df['ATR'] = atr
                
                # Makro Trendler
                df['XU100_Trend'] = df['XU100'].pct_change(50).fillna(0)
                df['USD_Trend'] = df['USDTRY'].pct_change(50).fillna(0)
                
                # MACD
                macd = ta.macd(df['Close'])
                if macd is not None:
                    cols = macd.columns
                    df['MACD'] = macd[cols[0]] # MACD line
                else: 
                    print(f"HATA {ticker}: MACD hesaplanamadı.")
                    return None
                
                # Bollinger Bands    
                bb = ta.bbands(df['Close'], length=20)
                if bb is not None:
                    cols = bb.columns
                    # BBU (Upper Band)
                    upper = [c for c in cols if c.startswith('BBU')]
                    if upper: df['UPPER_BB'] = bb[upper[0]]
                    else: 
                        print(f"HATA {ticker}: BB Upper Band bulunamadı.")
                        return None
                else: 
                    print(f"HATA {ticker}: BB hesaplanamadı.")
                    return None
                
                # OBV
                if 'Volume' in df.columns and (df['Volume'] != 0).any():
                    obv = ta.obv(df['Close'], df['Volume'])
                    if obv is not None: df['OBV'] = obv
                    else: df['OBV'] = 0
                else:
                    df['OBV'] = 0

                # --- YENİ EKLENEN HACİM İNDİKATÖRLERİ (Volatilite ve Para Girişi) ---
                
                # 1. RVOL (Relative Volume - Göreceli Hacim)
                # Anlık Hacim / Son 20 Günün Ortalama Hacmi
                # 1.0 üstü hacim artışı, 2.0+ patlama
                df['Vol_SMA20'] = df['Volume'].rolling(window=20).mean()
                df['RVOL'] = df['Volume'] / (df['Vol_SMA20'] + 1e-8) # Sıfıra bölünme hatası önlemi
                
                # 2. MFI (Money Flow Index)
                # RSI'ın hacimli versiyonu. Para giriş/çıkışını gösterir.
                mfi = ta.mfi(df['High'], df['Low'], df['Close'], df['Volume'], length=14)
                if mfi is not None: df['MFI'] = mfi
                else: df['MFI'] = 50 # Varsayılan Nötr
                
                # 3. Hacim Değişimi (Yüzdesel)
                df['Vol_Pct'] = df['Volume'].pct_change().fillna(0)

                
                df.dropna(inplace=True)
                if len(df) < 65: 
                    print(f"HATA {ticker}: İşlendikten sonra veri yetersiz ({len(df)} satır).")
                    return None
                
                return df
                
            except Exception as e:
                # Hesaplama hatası (Sütun eksikliği vs)
                import traceback
                traceback.print_exc()
                print(f"HATA {ticker} indikatör hesaplama: {e}")
                return None
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"HATA {ticker} genel veri işleme: {e}")
            return None

    def veri_hazirla_lstm(self, df, horizon, fit_scaler=True):
        """
        Model için durağan (stationary) featurelar ve GETİRİ (Return) hedefi hazırlar.
        Artık Fiyat değil, Yüzdesel Değişim tahmin edilecek.
        """
        # --- FEATURE ENGINEERING (Durağanlaştırma) ---
        # Fiyatın kendisi yerine, ortalamalara olan uzaklığı, değişim oranları vs. kullanılır.
        
        df_model = df.copy()
        epsilon = 1e-8 # Sıfıra bölünme hatasını önlemek için
        
        # 1. Log Return (Günlük Getiri)
        df_model['Log_Ret'] = np.log(df_model['Close'] / df_model['Close'].shift(1))
        
        # 2. SMA Uzaklıkları (Yüzdesel)
        df_model['Dist_SMA50'] = (df_model['Close'] - df_model['SMA_50']) / (df_model['SMA_50'] + epsilon)
        df_model['Dist_SMA200'] = (df_model['Close'] - df_model['SMA_200']) / (df_model['SMA_200'] + epsilon)
        
        # 3. Bollinger Konumu (Bandın neresindeyiz? 0=Alt, 1=Üst)
        # BB Upper zaten hesaplanmıştı ama Lower lazım. Normalizasyon için tekrar hesaplayabiliriz veya basitleştirebiliriz.
        # Basitlik için: Fiyatın Upper Band'a uzaklığı
        df_model['Dist_UpperBB'] = (df_model['UPPER_BB'] - df_model['Close']) / (df_model['Close'] + epsilon)
        
        # 4. Volatilite (ATR / Fiyat)
        df_model['ATR_Pct'] = df_model['ATR'] / (df_model['Close'] + epsilon)
        
        # 5. MACD (Fiyata oranla)
        df_model['MACD_Pct'] = df_model['MACD'] / (df_model['Close'] + epsilon)
        
        # 6. OBV (Değişim Oranı olarak)
        df_model['OBV_Chg'] = df_model['OBV'].pct_change().fillna(0)

        # 7. RVOL (Olduğu gibi kullanılabilir, scaling yapılacak)
        # Zaten oransal bir değer (Örn: 1.5, 0.8 vb.)
        df_model['RVOL'] = df_model['RVOL'].fillna(1.0) # Veri yoksa normal kabul et

        # 8. MFI (0-100 arası, 100'e bölüp 0-1 arasına çekebiliriz veya olduğu gibi bırakıp scaler halletsin)
        # StandardScaler kullanıldığı için olduğu gibi bırakıyoruz.
        df_model['MFI'] = df_model['MFI'].fillna(50)

        # 9. Vol_Pct (Zaten yüzdesel)
        df_model['Vol_Pct'] = df_model['Vol_Pct'].fillna(0)
        
        # Mevcut RSI, XU100_Trend, USD_Trend zaten oransal/skor bazlı, aynen kalabilir.
        
        features = [
            'Log_Ret', 'RSI', 'MACD_Pct', 'Dist_UpperBB', 
            'OBV_Chg', 'Dist_SMA50', 'Dist_SMA200', 
            'ATR_Pct', 'XU100_Trend', 'USD_Trend',
            'RVOL', 'MFI', 'Vol_Pct' # <--- YENİ EKLENENLER
        ]
        
        # Sonsuz değerleri ve NaN'ları temizle
        df_model.replace([np.inf, -np.inf], np.nan, inplace=True)
        df_model.dropna(subset=features, inplace=True)
        
        if len(df_model) < self.lookback + horizon + 5:
            # Yeterli veri kalmadı
            return None, None, None, None

        data = df_model[features].values
        
        # Scaler fit (Artık -1 ile 1 arasına sıkıştırmak daha mantıklı olabilir ama 0-1 de çalışır)
        # Not: Log Return gibi veriler negatif olabilir, MinMaxScaler bunu otomatik 0-1 yapar.
        if fit_scaler:
            scaled_data = self.scaler.fit_transform(data)
        else:
            # Daha önce fit edilmiş scaler'ı kullan
            scaled_data = self.scaler.transform(data)
        
        X, y = [], []
        
        # Target Oluşturma: Gelecekteki GETİRİ
        # Target = (Fiyat(t+horizon) - Fiyat(t)) / Fiyat(t)
        # Yani şu anki fiyattan horizon kadar sonra % kaç kar/zarar etti?
        
        close_prices = df_model['Close'].values
        
        # İndeksler scaled_data ile uyumlu olmalı.
        # scaled_data[i] -> df_model.iloc[i] 'ye denk gelir.
        
        for i in range(self.lookback, len(scaled_data) - horizon + 1):
            X.append(scaled_data[i-self.lookback:i]) # Geçmiş veriler (Features)
            
            curr_price = close_prices[i-1] # i-1 çünkü scaled_data[i-1] son görebildiğimiz an
            # Aslında: X son elemanı i-1 indexli datadır. Biz i anında karar veriyoruz gibi düşünebiliriz ama
            # lookback penceresi [i-lookback : i] ise, son veri (i-1)'dir.
            # Doğrusu: X = data[i-lb : i] -> Son veri noktası feature'ı data[i-1].
            # Tahmin edeceğimiz şey: Fiyat[i + horizon - 1] ile Fiyat[i-1] arasındaki fark.
            
            future_price = close_prices[i + horizon - 1]
            try:
                ret = (future_price - curr_price) / curr_price
            except:
                ret = 0.0
            
            # Yüzde olarak kaydet (Örn: 0.05 -> 5.0). Modelin küçük sayılarla boğulmasını engeller.
            y.append(ret * 100) 
            
        return np.array(X), np.array(y), df_model, scaled_data
