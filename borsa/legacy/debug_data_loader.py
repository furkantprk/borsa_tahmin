import yfinance as yf
import pandas as pd
import numpy as np

def test_data_load(ticker):
    print(f"--- TESTING {ticker} ---")
    
    # 1. Macro Simulation
    print("1. Fetching Macro Data...")
    xu100_df = yf.download("XU100.IS", period="1mo", interval="1d", progress=False, auto_adjust=True)
    if isinstance(xu100_df.columns, pd.MultiIndex):
        xu100_df.columns = xu100_df.columns.droplevel(1)
    
    usdtry_df = yf.download("USDTRY=X", period="1mo", interval="1d", progress=False, auto_adjust=True)
    if isinstance(usdtry_df.columns, pd.MultiIndex):
        usdtry_df.columns = usdtry_df.columns.droplevel(1)
        
    df_macro = pd.DataFrame()
    df_macro['XU100'] = xu100_df['Close']
    df_macro['USDTRY'] = usdtry_df['Close']
    df_macro = df_macro.ffill().bfill()
    print("Macro Data Head:")
    print(df_macro.head(2))
    
    # 2. Stock Simulation
    print(f"\n2. Fetching Stock {ticker}...")
    df = yf.download(ticker, period="1mo", interval="1d", progress=False, auto_adjust=True)
    print(f"Raw Columns: {df.columns}")
    print(f"Raw Head:\n{df.head(2)}")
    
    # 3. Apply Logic from data_loader.py
    print("\n3. Cleaning MultiIndex...")
    if isinstance(df.columns, pd.MultiIndex):
        try: df.columns = df.columns.droplevel(1)
        except: pass
    print(f"Columns after droplevel: {df.columns}")
    
    print("\n4. Joining Macro...")
    try:
        df = df.join(df_macro, how='left')
    except Exception as e:
        print(f"Join Error: {e}")
        
    print(f"Columns after join: {df.columns}")
    
    print("\n5. Column Renaming Logic...")
    if ticker in df.columns:
         df.rename(columns={ticker: 'Close'}, inplace=True)
    elif 'Close' not in df.columns and len(df.columns) > 0:
         print("WARN: 'Close' not found, using iloc[:, 0]")
         df['Close'] = df.iloc[:, 0]
         
    print(f"Final Columns: {df.columns}")
    print(f"Final Last Row:\n{df.iloc[-1]}")
    print(f"Final Price Used: {df['Close'].iloc[-1]}")

if __name__ == "__main__":
    test_data_load("AKBNK.IS")
