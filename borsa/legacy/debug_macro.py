import yfinance as yf
import pandas as pd
import traceback

print("Testing yfinance download...")
try:
    print("1. Downloading XU100.IS...")
    xu100 = yf.download("XU100.IS", period="2y", interval="1d", progress=False, auto_adjust=True)
    print(f"Success. Shape: {xu100.shape}")
    print(xu100.head())

    print("\n2. Downloading USDTRY=X...")
    usdtry = yf.download("USDTRY=X", period="2y", interval="1d", progress=False, auto_adjust=True)
    print(f"Success. Shape: {usdtry.shape}")
    print(usdtry.head())

except Exception:
    traceback.print_exc()
