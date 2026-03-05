from config import BIST100_TICKERS, DB_NAME, LOOKBACK_DAYS, EPOCHS, BATCH_SIZE
from src.database import DatabaseManager
from src.data_loader import DataManager
from src.model import ModelFactory

import numpy as np
import pandas as pd
import sqlite3
import concurrent.futures
from datetime import datetime
import os

def get_reliability_scores():
    """
    Veritabanındaki backtest sonuçlarını okur.
    """
    conn = sqlite3.connect("borsa_hafiza.db")
    try:
        df = pd.read_sql_query("SELECT hisse, ortalama_hata_yuzde FROM backtest_sonuclari", conn)
    except:
        return {} 
    conn.close()
    
    scores = {}
    for _, row in df.iterrows():
        error = row['ortalama_hata_yuzde']
        # Hata %0 ise Güven 1.0, Hata %20 ise Güven 0.8
        score = max(0.50, (100 - error) / 100)
        scores[row['hisse']] = score
    return scores

def analyze_stock_strategy(ticker, reliability_score, macro_data=None, mc_simulations=30):
    """
    Bir hisse için 3 vadede (Günlük, Haftalık, Aylık) analiz yapar.
    En karlı stratejiyi seçer ve 'Güven Skoru' (Risk) ile dengeler.
    """
    data_manager = DataManager(lookback_days=LOOKBACK_DAYS)
    df = data_manager.veri_getir_ve_islet(ticker, macro_data)
    
    if df is None: 
        print(f"UYARI {ticker}: Veri çekilemedi veya yetersiz veri.")
        return None
    

    current_price = df['Close'].iloc[-1]
    
    # Zaman Çizelgesi: (Gün Değeri, Etiket, Fiyat)
    timeline = {
        0: {"label": "Bugün", "price": current_price}
    }
    
    # Tahminleri Yap
    horizons = {1: "Yarın", 5: "1 Hafta", 22: "1 Ay"}
    
    predictions_made = False
    for horizon, label in horizons.items():
        try:
            X, y, _, scaled_data = data_manager.veri_hazirla_lstm(df, horizon)
            if X is None: continue
            
            # ModelFactory'den bir model örneği oluştur
            model_factory = ModelFactory()
            
            # Tahmin al (Monte Carlo Dropout ile)
            # predict_price_with_uncertainty, df'i, horizon'u ve mc_simulations'ı alır.
            # current_price'ı tekrar döndürmesi gereksiz olabilir, ancak mevcut API'ye uyum sağlıyoruz.
            _, price, price_min, price_max, ai_confidence = model_factory.predict_price_with_uncertainty(
                df, horizon, n_iter=mc_simulations
            )
            
            # GÜNLÜK %10 LİMİT KONTROLÜ (BIST KURALI)
            if horizon == 1:
                # Tavan/Taban Fiyatlar
                tavan = current_price * 1.10
                taban = current_price * 0.90
                
                # Fiyatları sınırlara çek
                if price > tavan: price = tavan
                if price < taban: price = taban
                
                if price_min > tavan: price_min = tavan
                if price_min < taban: price_min = taban
                
                if price_max > tavan: price_max = tavan
                if price_max < taban: price_max = taban
            
            timeline[horizon] = {
                "label": label, 
                "price": price, 
                "min": price_min, 
                "max": price_max, 
                "conf": ai_confidence
            }
            predictions_made = True
        except Exception as e:
            print(f"HATA {ticker} Tahmin Hatasi: {e}")
            continue
            
    if not predictions_made: 
        print(f"UYARI {ticker}: Hiçbir vade için tahmin üretilemedi.")
        return None

    # --- STRATEJİ MOTORU ---
    strategies = []
    
    # 1. Pozitif Kar Fırsatlarını Ara (Gelecekte Al -> Daha Sonra Sat)
    buy_times = [t for t in timeline.keys() if t != 22]
    
    for buy_time in buy_times:
        buy_info = timeline[buy_time]
        sell_times = [t for t in timeline.keys() if t > buy_time]
        
        for sell_time in sell_times:
            sell_info = timeline[sell_time]
            
            buy_price = buy_info["price"]
            sell_price = sell_info["price"]
            
            profit_raw = ((sell_price - buy_price) / buy_price) * 100
            
            # Güven Skoru Hesabı
            profit_risk_adjusted = profit_raw * reliability_score if profit_raw > 0 else profit_raw
            
            strategies.append({
                "buy_time": buy_info["label"],
                "buy_price": buy_price,
                "sell_time": sell_info["label"],
                "sell_price": sell_price,
                "profit_raw": profit_raw,
                "profit_risk_adjusted": profit_risk_adjusted,
                "sell_min": sell_info.get("min", sell_price),
                "sell_max": sell_info.get("max", sell_price),
                "confidence": sell_info.get("conf", 0)
            })
            
    if not strategies: 
        print(f"BILGI {ticker}: Uygun karlı strateji bulunamadı.")
        return None
    
    # EN İYİ SEÇENEĞİ BUL
    best_strategy = max(strategies, key=lambda x: x['profit_risk_adjusted'])
    
    # 2. ZARAR KONTROLÜ (BEARISH DURUMU)
    # Eğer en iyi strateji bile zarar yazıyorsa, demek ki hisse sürekli düşüyor.
    # O zaman "Yarın Al" demek saçmadır. "Bugün" elimizde varmış gibi davranıp en iyi çıkışı bulmalıyız.
    
    if best_strategy['profit_risk_adjusted'] < 0:
        # Sadece "Bugün Alınmış" (Mevcut Durum) senaryolarına bak
        fallback_strategies = [s for s in strategies if s['buy_time'] == "Bugün"]
        
        if fallback_strategies:
            # Zararın en az olduğu (veya varsa karın olduğu) çıkışı bul
            best_fallback = max(fallback_strategies, key=lambda x: x['profit_raw'])
            
            # Eğer "Bugün Alıp Yarın Satmak" bile zarar ise (-%5), ve yarın satmak diğer günlerden (örn -%10) iyiyse:
            # Yine de bunu öneririz: "Bugün (Tut), Yarın Sat".
            
            # Ancak, eğer Bugün Fiyatı > Gelecekteki Tüm Fiyatlar ise:
            # O zaman "HEMEN SAT" (Nakite Dön) en iyisidir.
            is_huge_crash = True
            for future_time in [1, 5, 22]:
                if future_time in timeline and timeline[future_time]['price'] > current_price:
                    is_huge_crash = False
                    break
            
            if is_huge_crash:
                 # Yarınki tahmini al (varsa) referans olsun
                 tom_info = timeline.get(1, {})
                 
                 best_strategy = {
                    "buy_time": "Bugün (ELİNDE TUTMA)",
                    "buy_price": current_price,
                    "sell_time": "HEMEN", # Yarın düşecek, kaç!
                    "sell_price": current_price,
                    "profit_raw": 0.0,
                    "profit_risk_adjusted": 0.0,
                    "sell_min": current_price * 0.95, # Tahmini alt sınır
                    "sell_max": current_price * 1.05, # Tahmini üst sınır
                    "confidence": tom_info.get("conf", 50.0) # Yarınki güveni kullan
                 }
            else:
                 best_strategy = best_fallback
                 best_strategy['buy_time'] = "Bugün (Tut)"
        else:
             # Fallback yoksa
             tom_info = timeline.get(1, {})
             best_strategy = {
                "buy_time": "Bugün", 
                "buy_price": current_price,
                "sell_time": "HEMEN",
                "sell_price": current_price,
                "profit_raw": 0.0,
                "profit_risk_adjusted": 0.0,
                "sell_min": current_price * 0.95,
                "sell_max": current_price * 1.05,
                "confidence": tom_info.get("conf", 50.0)
             }

    return {
        "Hisse": ticker,
        "Güven Skoru": round(reliability_score * 100, 1),
        "Güncel Fiyat": round(current_price, 2),
        "Sinyal": f"{best_strategy['buy_time']} al, {best_strategy['sell_time']} sat ({best_strategy['sell_price']:.2f})",
        "Alım Fiyatı": round(best_strategy['buy_price'], 2),
        "Satış Fiyatı": round(best_strategy['sell_price'], 2),
        "Alt Sınır": round(best_strategy.get('sell_min', 0), 2),
        "Üst Sınır": round(best_strategy.get('sell_max', 0), 2),
        "Yapay Zeka Güveni": round(best_strategy.get('confidence', 0), 1),
        "Beklenen Değişim": round(best_strategy['profit_raw'], 2),
        "Risk Puanlı Getiri": round(best_strategy['profit_risk_adjusted'], 2)
    }

def fetch_macro_data():
    """BIST 100 ve USD/TRY verilerini TEK SEFERDE çeker"""
    try:
        import yfinance as yf
        print("Makro ekonomik veriler (BIST 100, Dolar) indiriliyor...")
        
        # Ayrı ayrı indirip Series'e dönüştürelim
        # squeeze=True tek sütunsa Series yapar
        xu100_df = yf.download("XU100.IS", period="2y", interval="1d", progress=False, auto_adjust=True)
        if isinstance(xu100_df.columns, pd.MultiIndex):
            xu100_df.columns = xu100_df.columns.droplevel(1)
        xu100 = xu100_df['Close']

        usdtry_df = yf.download("USDTRY=X", period="2y", interval="1d", progress=False, auto_adjust=True)
        if isinstance(usdtry_df.columns, pd.MultiIndex):
            usdtry_df.columns = usdtry_df.columns.droplevel(1)
        usdtry = usdtry_df['Close']
        
        # DataFrame olarak birleştir
        df_macro = pd.DataFrame()
        df_macro['XU100'] = xu100
        df_macro['USDTRY'] = usdtry
        
        # Forward Fill ile eksikleri doldur
        df_macro = df_macro.ffill().bfill()
        print("OK Makro veriler hazir.")
        return df_macro
    except Exception as e:
        print(f"UYARI Makro veri indirilemedi: {e}")
        return None

def main():
    print(f"\n--- AKILLI YATIRIMCI v2: ZARAR MINIMIZASYONU EKLENDI ({datetime.now().strftime('%Y-%m-%d')}) ---\n")
    reliability_scores = get_reliability_scores()
    
    # MAKRO VERİLERİ ÖNDEN ÇEK
    macro_data = fetch_macro_data()
    
    print("Analiz Basliyor (Bu islem 3-5 dakika surebilir)...")
    
    all_strategies = []
    completed = 0
    total = len(BIST100_TICKERS)
    
    # ProcessPoolExecutor Windows'ta TensorFlow ile çakışabiliyor (Deadlock).
    # ThreadPoolExecutor daha güvenli (veya workers=1 yapmalıyız).
    # Ayrıca anlık DB kaydı ekliyoruz.
    db_manager = DatabaseManager()
    
    # İSTEK ÜZERİNE 8 WORKER OLARAK GÜNCELLENDİ
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        future_map = {}
        for ticker in BIST100_TICKERS:
            score = reliability_scores.get(ticker, 0.70)
            if reliability_scores and ticker not in reliability_scores:
                score = 0.50
                
            # mc_simulations=15 (İdeal Denge: Hız/Kalite)
            future = executor.submit(analyze_stock_strategy, ticker, score, macro_data, mc_simulations=15)
            future_map[future] = ticker
            
        for future in concurrent.futures.as_completed(future_map):
            try:
                res = future.result()
                if res:
                    all_strategies.append(res)
                    print(f"OK {res['Hisse']}: {res['Sinyal']} -> Getiri: %{res['Beklenen Değişim']}")
                    
                    # SONUCU HEMEN VERİTABANINA YAZ (App'te görünsün)
                    try:
                        db_manager.tahmin_kaydet(res, "tahminler_gunluk")
                    except Exception as e:
                        print(f"DB Kayit Hatasi ({res['Hisse']}): {e}")
                        
            except Exception as exc:
                print(f"HATA ({future_map[future]}): {exc}")
            
            completed += 1
            print(f"Ilerleme: {completed}/{total}")

    if not all_strategies:
        print("Sonuç bulunamadı.")
        return

    print("\n📊 Excel Hazırlanıyor...")
    df = pd.DataFrame(all_strategies)
    
    # Sıralama: En çok kazandırandan en çok kaybettirene doğru
    df = df.sort_values(by="Risk Puanlı Getiri", ascending=False)
    
    filename = "akilli_yatirim_tavsiyesi_v2.xlsx"
    df.to_excel(filename, index=False)
    
    print(f"\nISLEM TAMAMLANDI! Dosya: {filename}")
    
    # Konsola ÖZET Bas (İlk 5 Kar, Son 5 Zarar)
    print("\nEN IYI 5 FIRSAT")
    print(df[['Hisse', 'Sinyal', 'Beklenen Değişim', 'Risk Puanlı Getiri']].head(5).to_string(index=False))
    
    print("\nKRITIK UYARILAR (Hemen Satilmasi Gerekenler)")
    # Getirisi 0 olanlar (Hemen Sat kararı)
    crashes = df[df['Risk Puanlı Getiri'] == 0]
    if not crashes.empty:
        print(crashes[['Hisse', 'Sinyal']].head(5).to_string(index=False))

if __name__ == "__main__":
    main()
