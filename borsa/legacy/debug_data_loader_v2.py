import yfinance as yf
import pandas as pd
import pandas_ta as ta
from sklearn.preprocessing import MinMaxScaler
import time

ticker = "AKBNK.IS"
print(f"--- DEBUGGING {ticker} ---")

# 1. Download
print("1. Downloading...")
df = pd.DataFrame()
try:
    df = yf.download(ticker, period="2y", interval="1d", progress=False, auto_adjust=True, threads=False)
except Exception as e:
    print(f"Download Error: {e}")

print(f"Raw Shape: {df.shape}")
print("Raw Columns:", df.columns)
print(df.head(2))

if df.empty:
    print("FATAL: DataFrame is empty after download.")
    exit()

# 2. Cleaning
print("\n2. Cleaning Columns...")
if isinstance(df.columns, pd.MultiIndex):
    print(f"MultiIndex detected. Levels: {df.columns.nlevels}")
    try:
        if df.columns.nlevels > 1:
            df.columns = df.columns.droplevel(1)
            print("Dropped level 1.")
    except Exception as e:
        print(f"Droplevel Error: {e}")

print("Columns after droplevel:", df.columns)

if ticker in df.columns:
    print(f"Renaming {ticker} to Close")
    df.rename(columns={ticker: 'Close'}, inplace=True)
elif 'Close' not in df.columns and len(df.columns) > 0:
    print("No Close column, using col 0 as Close")
    df['Close'] = df.iloc[:, 0]

# Check required
required_cols = ['Close', 'High', 'Low']
print(f"Checking required: {required_cols}")
if 'Close' in df.columns:
    if 'High' not in df.columns: 
        print("High missing, copying Close")
        df['High'] = df['Close']
    if 'Low' not in df.columns:
        print("Low missing, copying Close")
        df['Low'] = df['Close']
    if 'Volume' not in df.columns:
        print("Volume missing, setting 0")
        df['Volume'] = 0
else:
    print("FATAL: 'Close' column missing even after fixes.")
    print("Current columns:", df.columns)
    exit()

print("Columns after cleaning:", df.columns)
print(df.head(2))

# 3. Macro Merge (Simulated)
print("\n3. Macro Merge (Simulated)...")
macro_data = pd.DataFrame({
    'XU100': [10000] * len(df),
    'USDTRY': [30] * len(df)
}, index=df.index)

try:
    df = df.join(macro_data, how='left')
    df['XU100'] = df['XU100'].ffill().fillna(0)
    df['USDTRY'] = df['USDTRY'].ffill().fillna(0)
    print("Macro merge success.")
except Exception as e:
    print(f"Macro merge error: {e}")

# 4. Feature Engineering
print("\n4. Feature Engineering...")
try:
    print("Calculating RSI...")
    rsi = ta.rsi(df['Close'], length=14)
    if rsi is None: print("RSI is None")
    else: df['RSI'] = rsi

    print("Calculating SMA...")
    df['SMA_50'] = ta.sma(df['Close'], length=50) 
    
    print("Calculating ATR...")
    atr = ta.atr(df['High'], df['Low'], df['Close'], length=14)
    if atr is None: print("ATR is None")
    df['ATR'] = atr
    
    print("Calculating Trend...")
    df['XU100_Trend'] = df['XU100'].pct_change(50).fillna(0)
    df['USD_Trend'] = df['USDTRY'].pct_change(50).fillna(0)
    
    print("Calculating MACD...")
    macd = ta.macd(df['Close'])
    if macd is not None:
        cols = macd.columns
        print(f"MACD Cols: {cols}")
        df['MACD'] = macd[cols[0]]
    else: print("MACD is None")
        
    print("Calculating BB...")
    bb = ta.bbands(df['Close'], length=20)
    if bb is not None:
        cols = bb.columns
        print(f"BB Cols: {cols}")
        upper = [c for c in cols if c.startswith('BBU')]
        if upper: df['UPPER_BB'] = bb[upper[0]]
        else: print("No BBU column found")
    else: print("BB is None")
    
    print("Calculating OBV...")
    if 'Volume' in df.columns and (df['Volume'] != 0).any():
        try:
             # Force convert to float/int just in case
            close_s = df['Close'].astype(float)
            vol_s = df['Volume'].astype(float)
            obv = ta.obv(close_s, vol_s)
            if obv is not None: df['OBV'] = obv
            else: 
                print("OBV returned None")
                df['OBV'] = 0
        except Exception as e:
             print(f"OBV Error: {e}")
             df['OBV'] = 0
    else:
        print("Volume is 0 or missing, setting OBV=0")
        df['OBV'] = 0
    
    print("Dropping NaNs...")
    before_len = len(df)
    df.dropna(inplace=True)
    after_len = len(df)
    print(f"Length before: {before_len}, after: {after_len}")
    
    if len(df) < 65:
        print("FATAL: DataFrame too short after dropna.")
    else:
        print("SUCCESS! Data ready.")
        print(df.tail(2))
        
except Exception as e:
    print(f"Feature Engineering Crash: {e}")
