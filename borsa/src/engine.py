import sys
import os
import sqlite3
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime

# Proje içi importlar
# (Eğer dosya yapın farklıysa buraları kontrol et)
from config import LOOKBACK_DAYS
from src.database import DatabaseManager
from src.data_loader import DataManager
from src.data_loader import DataManager
from src.model import ModelFactory
from src.sentiment_analyzer import SentimentAnalyzer

from supabase import create_client, Client
from config import SUPABASE_URL, SUPABASE_KEY

def get_reliability_scores(scope="gunluk"):
    """
    Supabase'den en güncel güven skorlarını çeker.
    """
    try:
        supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
        
        # Supabase Query: Period tipine göre filtrele, skoru al
        # Not: Supabase'de 'last_updated'e göre max almak query ile biraz kompleks olabilir.
        # Basitlik adına: performance_scores tablosunda (hisse, period_type) unique olduğu için
        # direkt o tipe ait tüm satırları çekebiliriz. Upsert mantığıyla zaten en günceli var.
        
        response = supabase.table("performance_scores").select("hisse, score").eq("period_type", scope).execute()
        
        data = response.data
        
        scores = {}
        for row in data:
            scores[row['hisse']] = row['score']
            
        print(f"✅ Supabase'den {len(scores)} adet güven skoru çekildi ({scope}).")
        return scores
        
    except Exception as e:
        print(f"⚠️ Supabase Hatası (Skor Okuma): {e}")
        print("Yerel SQLite deneniyor...")
        
        # Fallback to SQLite
        conn = sqlite3.connect("borsa_hafiza.db")
        try:
            query = """
            SELECT hisse, score 
            FROM performance_scores 
            WHERE period_type = ? 
            AND last_updated = (SELECT MAX(last_updated) FROM performance_scores WHERE period_type = ?)
            """
            df = pd.read_sql_query(query, conn, params=(scope, scope))
            scores = dict(zip(df['hisse'], df['score'])) if not df.empty else {}
            conn.close()
            return scores
        except:
            conn.close()
            return {}

def fetch_macro_data():
    """BIST 100 ve USD/TRY verilerini TEK SEFERDE çeker"""
    try:
        print("Makro ekonomik veriler (BIST 100, Dolar) indiriliyor...")
        
        # XU100
        xu100_df = yf.download("XU100.IS", period="2y", interval="1d", progress=False, auto_adjust=True)
        if isinstance(xu100_df.columns, pd.MultiIndex):
            xu100_df.columns = xu100_df.columns.droplevel(1)
        xu100 = xu100_df['Close']

        # USDTRY
        usdtry_df = yf.download("USDTRY=X", period="2y", interval="1d", progress=False, auto_adjust=True)
        if isinstance(usdtry_df.columns, pd.MultiIndex):
            usdtry_df.columns = usdtry_df.columns.droplevel(1)
        usdtry = usdtry_df['Close']
        
        # DataFrame olarak birleştir
        df_macro = pd.DataFrame()
        df_macro['XU100'] = xu100
        df_macro['USDTRY'] = usdtry
        
        # Sektör Endeksleri
        sectors = {
            'XBANK': 'XBANK.IS',
            'XUSIN': 'XUSIN.IS', 
            'XUTEK': 'XUTEK.IS',
            'XU030': 'XU030.IS'
        }
        
        for name, ticker in sectors.items():
            try:
                s_df = yf.download(ticker, period="2y", interval="1d", progress=False, auto_adjust=True)
                if isinstance(s_df.columns, pd.MultiIndex):
                    s_df.columns = s_df.columns.droplevel(1)
                
                # Sütun adı temizliği
                col_name = 'Close' if 'Close' in s_df.columns else s_df.columns[0]
                df_macro[name] = s_df[col_name]
            except:
                print(f"UYARI: {name} endeksi indirilemedi.")

        # Eksikleri doldur
        df_macro = df_macro.ffill().bfill()
        print("OK Makro ve Sektör verileri hazir.")
        return df_macro
    except Exception as e:
        print(f"UYARI Makro veri indirilemedi: {e}")
        return None

def analyze_stock_strategy(ticker, reliability_score, macro_data=None, mc_simulations=100, target_horizons=None):
    """
    Bir hisse için belirtilen vadelerde analiz yapar, strateji belirler.
    
    ticker: Hisse kodu (örn: THYAO.IS)
    reliability_score: Güven skoru (0.0 - 1.0 arası)
    mc_simulations: Monte Carlo simülasyon sayısı (Tavsiye: en az 100)
    target_horizons: [1, 5, 22] gibi vade listesi. None ise hepsi.
    """
    
    # 1. Veriyi Getir
    data_manager = DataManager(lookback_days=LOOKBACK_DAYS)
    df = data_manager.veri_getir_ve_islet(ticker, macro_data)
    
    if df is None: 
        print(f"UYARI {ticker}: Veri çekilemedi veya yetersiz veri.")
        return None
    
    current_price = df['Close'].iloc[-1]
    
    # --- PHASE 3: TEMEL ANALİZ (VALUATION) ---
    fundamentals = {}
    try:
        if ticker.endswith(".IS"):
            stock_info = yf.Ticker(ticker).info
            fundamentals['pe'] = stock_info.get('trailingPE')
            fundamentals['pb'] = stock_info.get('priceToBook')
            
            # Fallback: Bazen info boş geliyor, farklı yollar dene
            if fundamentals.get('pe') is None:
                 # Ticker stats/valuation denenebilir (Yahoo sürümüne göre değişir)
                 pass
            
            print(f"DEBUG: {ticker} PE={fundamentals.get('pe')}, PB={fundamentals.get('pb')}") 
            fundamentals['sector'] = stock_info.get('sector', 'Unknown')

    except Exception as e:
        print(f"Temel Analiz Hatası ({ticker}): {e}")
        pass
        
    # --- PHASE 3: SEKTÖR ANALİZİ HARİTASI ---
    # Basitlik için manuel harita (Geliştirilebilir)
    SECTOR_MAP = {
        'AKBNK.IS': 'XBANK', 'GARAN.IS': 'XBANK', 'ISCTR.IS': 'XBANK', 'YKBNK.IS': 'XBANK', 
        'SKBNK.IS': 'XBANK', 'VAKBN.IS': 'XBANK', 'HALKB.IS': 'XBANK', 'ALBRK.IS': 'XBANK',
        'TSKB.IS': 'XBANK',
        'THYAO.IS': 'XUSIN', 'PGSUS.IS': 'XUSIN', 'TAVHL.IS': 'XUSIN', 'TUPRS.IS': 'XUSIN',
        'FROTO.IS': 'XUSIN', 'TOASO.IS': 'XUSIN', 'ARCLK.IS': 'XUSIN', 'KCHOL.IS': 'XUSIN',
        'SAHOL.IS': 'XUSIN', 'SISE.IS': 'XUSIN', 'EREGL.IS': 'XUSIN', 'KRDMD.IS': 'XUSIN',
        'ASELS.IS': 'XUSIN', 'SASA.IS': 'XUSIN', 'HEKTS.IS': 'XUSIN',
        'MIATK.IS': 'XUTEK', 'KONTR.IS': 'XUTEK', 'SMART.IS': 'XUTEK', 'SDTTR.IS': 'XUTEK',
        'ASELS.IS': 'XUTEK', 'LOGO.IS': 'XUTEK', 'ARDYZ.IS': 'XUTEK', 'FONET.IS': 'XUTEK'
    }
    
    sector_index_code = SECTOR_MAP.get(ticker, 'XU030') # Varsayılan XU030
    
    # --- SENTIMENT ANALİZİ (Global olarak hisse için yap) ---
    sentiment_score = SentimentAnalyzer.get_sentiment_score(ticker)
    
    # RVOL Bazlı Dinamik Etki Katsayısı
    # RVOL verisini DataManager zaten indirmişti ama 'df' içinde var.
    # Son günün RVOL değerini al.
    try:
        current_rvol = df['RVOL'].iloc[-1]
    except:
        current_rvol = 1.0 # Varsayılan
        
    if current_rvol > 2.5:
        impact_factor = 0.35 # Hacim Patlaması (Ciddi Fiyatlama)
        print(f"BİLGİ {ticker}: Yüksek Hacim (RVOL: {current_rvol:.2f}). Haber etkisi artırıldı (0.35).")
    elif current_rvol < 1.0:
        impact_factor = 0.15 # Düşük Hacim (Dedikodu/Zayıf Etki)
        print(f"BİLGİ {ticker}: Düşük Hacim (RVOL: {current_rvol:.2f}). Haber etkisi azaltıldı (0.15).")
    else:
        impact_factor = 0.20 # Normal seviye
        
    sentiment_impact = sentiment_score * impact_factor
    # Bu etkiyi aşağıda stratejilere ekleyeceğiz.
    
    # Zaman Çizelgesi: (Gün Değeri -> {Etiket, Fiyat, Güven})
    timeline = {
        0: {"label": "Bugün", "price": current_price}
    }
    
    # 2. Tahminleri Yap
    all_horizons = {1: "Yarın", 5: "1 Hafta", 22: "1 Ay"}
    
    if target_horizons:
        horizons = {h: l for h, l in all_horizons.items() if h in target_horizons}
    else:
        horizons = all_horizons
    
    predictions_made = False
    
    for horizon, label in horizons.items():
        try:
            # LSTM için veri hazırla
            X, y, _, scaled_data = data_manager.veri_hazirla_lstm(df, horizon)
            if X is None: continue
            
            # ModelFactory'den tahmin al
            model_factory = ModelFactory()
            
            # Monte Carlo Dropout ile Belirsizlik Tahmini
            _, price, price_min, price_max, ai_confidence = model_factory.predict_price_with_uncertainty(
                df, horizon, n_iter=mc_simulations, epochs=75
            )
            
            # --- GÜNLÜK %10 LİMİT KONTROLÜ (BIST KURALI) ---
            if horizon == 1:
                tavan = current_price * 1.10
                taban = current_price * 0.90
                
                # Fiyatları tavan/taban içine çek
                price = max(taban, min(price, tavan))
                price_min = max(taban, min(price_min, tavan))
                price_max = max(taban, min(price_max, tavan))
            
            timeline[horizon] = {
                "label": label, 
                "price": price, 
                "min": price_min, 
                "max": price_max, 
                "conf": ai_confidence
            }
            predictions_made = True
            
        except Exception as e:
            print(f"HATA {ticker} Tahmin Hatasi ({label}): {e}")
            continue
            
    if not predictions_made: 
        print(f"UYARI {ticker}: Hiçbir vade için tahmin üretilemedi.")
        return None

    # 3. Strateji Motoru (Al/Sat Kararları)
    strategies = []
    
    # Alım zamanı: Bugün (0) veya gelecekteki bir tarih (vade sonu hariç)
    buy_times = [t for t in timeline.keys() if t != max(horizons.keys())] 
    
    for buy_time in buy_times:
        buy_info = timeline[buy_time]
        
        # Satış zamanı: Alımdan sonraki tarihler
        sell_times = [t for t in timeline.keys() if t > buy_time]
        
        for sell_time in sell_times:
            sell_info = timeline[sell_time]
            
            buy_price = buy_info["price"]
            sell_price = sell_info["price"]
            
            # Saf Getiri Hesabı
            profit_raw = ((sell_price - buy_price) / buy_price) * 100
            
            # Güven Skoru ile Düzeltilmiş Getiri
            # Pozitif getiri varsa güven skoruyla çarp (Risk Analizi), negatifse olduğu gibi bırak
            profit_risk_adjusted = profit_raw * reliability_score if profit_raw > 0 else profit_raw
            
            # --- SENTIMENT (DUYGU) ANALİZİ ENTEGRASYONU ---
            # Stratejiye "Bonus/Ceza" puanı ekle.
            # Final Skor = Teknik Skor + (Duygu Skoru * 0.20)
            # Not: Duygu Skoru sadece 'buy_time' bugünse anlamlıdır (veya yakın gelecek).
            # Biz her tahmin için genel hisse algısını ekliyoruz.
             
            sentiment_score = 0.0
            if buy_info["label"] == "Bugün":
                # Sadece bugün alım yapılıyorsa anlık haberler önemlidir.
                # Her döngüde çağırmamak için cachelenebilir ama şimdilik her hisse için 1 kere çağırılsa iyi olur.
                # Ancak burada döngü içindeyiz. En iyisi döngü dışında hesaplayıp buraya paslamak.
                pass 

            strategies.append({
                "horizon": sell_time - buy_time,
                "buy_time": buy_info["label"],
                "buy_price": buy_price,
                "sell_time": sell_info["label"],
                "sell_price": sell_price,
                "profit_raw": profit_raw,
                "profit_risk_adjusted": profit_risk_adjusted, # Sentiment aşağıda eklenecek
                "sell_min": sell_info.get("min", sell_price),
                "sell_max": sell_info.get("max", sell_price),
                "confidence": sell_info.get("conf", 0)
            })
            
    if not strategies: 
        print(f"BILGI {ticker}: Uygun strateji bulunamadı.")
        return None
    
    # --- 4. En İyi Stratejiyi Seç ve GELİŞMİŞ FİLTRELERİ Uygula ---
    
    # Teknik İndikatörleri Al (Son gün verisi)
    last_row = df.iloc[-1]
    
    # Güvenli veri çekme (KeyError önlemi)
    rsi = last_row.get('RSI', 50)
    macd = last_row.get('MACD', 0)
    sma50 = last_row.get('SMA_50', 0)
    sma200 = last_row.get('SMA_200', 0)
    rvol = last_row.get('RVOL', 1.0)
    close_price = last_row['Close']
    
    # --- YENİ: VOLATİLİTE HESAPLAMA (Son 10 günlük standart sapma) ---
    volatility = df['Close'].pct_change().tail(10).std()
    volatility_factor = 1.0  # Varsayılan
    
    if volatility > 0.03:  # Yüksek volatilite (%3+)
        volatility_factor = 1.15  # Hafif artış
    elif volatility < 0.01:  # Düşük volatilite (%1-)
        volatility_factor = 0.90  # Hafif azaltma
    
    # --- PHASE 3: SEKTÖR BOOST HESAPLAMA ---
    sector_score = 0
    sector_msg = ""
    if macro_data is not None and sector_index_code in macro_data and 'XU100' in macro_data:
        # Son 20 günlük performansa bak
        try:
            sec_series = macro_data[sector_index_code].iloc[-21:]
            bist_series = macro_data['XU100'].iloc[-21:]
            
            if len(sec_series) > 0 and len(bist_series) > 0:
                sec_ret = (sec_series.iloc[-1] / sec_series.iloc[0]) - 1
                bist_ret = (bist_series.iloc[-1] / bist_series.iloc[0]) - 1
                
                # Eğer Sektör > BIST + %2 ise
                if sec_ret > bist_ret + 0.02:
                    sector_score = 1
                    sector_msg = f" (Sektör Boost: {sector_index_code} +{(sec_ret-bist_ret)*100:.1f}%)"
                elif sec_ret < bist_ret - 0.03:
                    sector_score = -1
                    sector_msg = f" (Sektör Negatif: {sector_index_code})"
        except:
            pass
            
    # --- PHASE 3: TEMEL ANALİZ SKORLAMASI ---
    fund_score = 0
    fund_msg = ""
    pe = fundamentals.get('pe')
    pb = fundamentals.get('pb')
    
    if pe is not None:
        if 0 < pe < 8.0: # Çok ucuz
             fund_score += 1
             fund_msg += " (F/K Ucuz)"
        elif pe > 50.0: # Aşırı Pahalı (Balon Riski)
             fund_score -= 6 # -3.0 Puan Etki
             fund_msg += " (F/K Aşırı Pahalı)"
        elif pe > 30.0: # Pahalı
             fund_score -= 4 # -2.0 Puan Etki
             fund_msg += " (F/K Pahalı)"
             
    if pb is not None:
        if 0 < pb < 1.0: # Defter değerinin altında
             fund_score += 1
             fund_msg += " (PD/DD Cazip)"
    
    # --- A. MOMENTUM SKORU (BOĞA DESTEĞİ) ---
    # Eğer YZ "Nötr" veya "Zayıf Sat" diyorsa ama teknik veriler "Güçlü Al" diyorsa müdahale et.
    momentum_score = 0
    if rsi > 55: momentum_score += 1
    if close_price > sma50: momentum_score += 1
    if macd > 0: momentum_score += 1
    if rvol > 1.25: momentum_score += 1 # Hacim desteği
    
    momentum_boost_msg = ""
    
    # --- B. TREND FİLTRESİ (AYI KORUMASI) ---
    # Eğer YZ "Al" diyorsa ama ana trend "Çöküş" modundaysa frenle.
    is_major_downtrend = (close_price < sma200) and (macd < 0)
    
    # Golden Cross (SMA50 > SMA200) - YENİ
    is_golden_cross = (last_row.get('SMA_50', 0) > last_row.get('SMA_200', 100000)) and (last_row.get('SMA_50_Prev', 0) <= last_row.get('SMA_200_Prev', 100000))
    trend_penalty_msg = ""

    for s in strategies:
        if 'history_log' not in s: s['history_log'] = []
        
        # Sadece "Bugün" alım yapan stratejiler için bu kurallar geçerli
        if s['buy_time'] == "Bugün":
            
            # 1. Sentiment Etkisi (Mevcut mantık)
            s['profit_risk_adjusted'] += sentiment_impact
            s['sentiment_bonus'] = sentiment_impact
            
            # 1a. YENİ: Negatif Sentiment Kontrolü (Güçlü negatif haberler AL sinyalini engeller)
            if sentiment_score < -0.5 and s['profit_risk_adjusted'] > 0.5:
                s['profit_risk_adjusted'] *= 0.25  # %75 azaltma
                s['confidence'] -= 35
                s['history_log'].append(f"Çok negatif haberler (Sentiment: {sentiment_score:.2f}). AL riski azaltıldı.")
                print(f"UYARI {ticker}: Negatif sentiment nedeniyle AL sinyali bastırıldı.")
            
            # 2. Bullish Boost (Momentum Desteği) - CONSERVATIVE
            if momentum_score >= 3:
                # Negatif getiriyi pozitife çevirirken sınırlandır (Max +0.20 Nötr'e çek)
                if s['profit_raw'] < 0:
                    boost_amount = abs(s['profit_raw']) + 0.20 # Sadece zararı kapatıp hafif artıya geçir
                    s['profit_risk_adjusted'] += boost_amount
                    momentum_boost_msg = f" (Momentum Desteği: Nötr'e Çekildi)"
                    if 'history_log' not in s: s['history_log'] = []
                    s['history_log'].append(f"Momentum Skoru {momentum_score}/4. Negatif getiri Nötr yapıldı.")
                
                # Zaten pozitifse ama düşükse destekle
                elif s['profit_raw'] < 1.0:
                    # KONSERVATIF: Zayıf tahminlerde boost çok sınırlı
                    boost_amount = min(1.0, 0.5 + (0.15 * momentum_score))  # Max +1.0%
                    s['profit_risk_adjusted'] += boost_amount
                    momentum_boost_msg = f" (Momentum Desteği: +{boost_amount:.1f}%)"
                    if 'history_log' not in s: s['history_log'] = []
                    s['history_log'].append(f"Momentum Skoru {momentum_score}/4. Zayıf pozitif getiri konservatif desteklendi.")
                
                elif s['profit_raw'] < 2.0: 
                    # Orta seviye tahminler - eski mantık
                    boost_amount = 1.0 + (0.2 * momentum_score)  # Eskiden 0.3, şimdi 0.2
                    s['profit_risk_adjusted'] += boost_amount
                    momentum_boost_msg = f" (Momentum Desteği: +{boost_amount:.1f}%)"
                    if 'history_log' not in s: s['history_log'] = []
                    s['history_log'].append(f"Momentum Skoru {momentum_score}/4. Pozitif getiri desteklendi.")

            # 2b. YENİ: RVOL Yön Kontrolü (Satış Baskısı Tespiti)
            # Yüksek hacim + Düşen fiyat = Satış baskısı, AL sinyalini engelle
            # 2b. YENİ: RVOL Yön Kontrolü (Satış Baskısı Tespiti)
            # Yüksek hacim + Düşen fiyat = Satış baskısı, AL sinyalini engelle
            price_data = df  # Local scope'taki df'i kullan
            latest_candle = price_data.iloc[-1]
            
            if rvol > 3.0 and latest_candle['Close'] < latest_candle['Open']:
                # Yüksek hacimli düşüş = Satış baskısı!
                if s['profit_risk_adjusted'] > 0.5:
                    s['profit_risk_adjusted'] *= 0.4  # %60 azaltma
                    s['confidence'] -= 25
                    if 'history_log' not in s: s['history_log'] = []
                    s['history_log'].append(f"RVOL Uyarısı: Yüksek hacimli düşüş (RVOL: {rvol:.2f}, Close < Open). AL sinyali zayıflatıldı.")
                    print(f"UYARI {ticker}: Satış baskısı tespit edildi! AL sinyali bastırıldı (RVOL: {rvol:.2f}).")
            
            # 2c. YENİ: Sentiment Veto Sistemi
            # Çok negatif haber + Yüksek hacim = AL sinyalini tamamen engelle
            if sentiment_score < -0.5 and rvol > 3.0 and s['profit_risk_adjusted'] > 0:
                s['profit_risk_adjusted'] *= 0.25  # %75 azaltma
                s['confidence'] -= 40
                if 'history_log' not in s: s['history_log'] = []
                s['history_log'].append(f"SENTIMENT VETO: Çok negatif haber ({sentiment_score:.2f}) + Yüksek hacim. AL engellendi.")
                print(f"🚨 VETO {ticker}: Negatif haber + yüksek hacim. AL sinyali neredeyse iptal edildi.")
            
            # 3. Bearish Dampener (Trend Filtresi)
            # ISTISNA: Eğer RSI < 30 ise (Aşırı Satım), bu bir "Tepki Alımı" (Reversal) olabilir.
            # Bu durumda trend bozuk olsa bile cezalandırma, LSTM'in kararına güven.
            if is_major_downtrend and rsi > 30:
                if s['profit_raw'] > 0:
                    # Yükseliş bekliyor ama trend bozuk ve aşırı satımda değiliz (Düşen Bıçak Riski).
                    # Güveni ve getiriyi kırp.
                    s['profit_risk_adjusted'] *= 0.5 # Beklentiyi yarıya indir
                    s['confidence'] -= 20 # Güven puanını düşür
                    trend_penalty_msg = " (Trend Filtresi: Risk Azaltıldı)"
                    if 'history_log' not in s: s['history_log'] = []
                    s['history_log'].append("Ana Trend Düşüşte (Fiyat<SMA200). Risk/Getiri düşürüldü.")
            
            # 4. YENİ: RVOL (Hacim) Filtresi - Düşük Hacimli AL Sinyallerini Engelle
            # RVOL < 0.8 olan hisselerde AL sinyali vermek riskli (ISGYO gibi)
            if rvol < 0.8 and s['profit_risk_adjusted'] > 0.5:
                s['profit_risk_adjusted'] *= 0.35  # %65 azaltma
                s['confidence'] -= 30
                if 'history_log' not in s: s['history_log'] = []
                s['history_log'].append(f"Düşük hacim (RVOL: {rvol:.2f}). AL riski büyük oranda azaltıldı.")
                print(f"UYARI {ticker}: Düşük hacim nedeniyle AL sinyali bastırıldı (RVOL: {rvol:.2f}).")
            
            # --- PHASE 4: BREAKOUT HUNTER (KIRILIM AVCISI) ---
            # Kural: Fiyat > Son 20 Günün En Yükseği VE Hacim Patlaması (RVOL > 3)
            try:
                prev_20d_high = df['High'].iloc[-21:-1].max()
                is_breakout = (close_price > prev_20d_high) and (rvol > 3.0)
                
                if is_breakout:
                    s['profit_risk_adjusted'] += 2.0 # +2.0 Puan Boost
                    volatility_factor = max(volatility_factor, 1.5) # Hedefi yükselt (En az 1.5x)
                    
                    if 'history_log' not in s: s['history_log'] = []
                    s['history_log'].append(f"🚀 BREAKOUT TESPİT EDİLDİ! (Fiyat > {prev_20d_high:.2f} & RVOL {rvol:.1f})")
                    print(f"🚀 ROKET {ticker}: Hacimli Kırılım Yakalandı!")
            except:
                pass

            # 5. YENİ: Volatilite Bazlı Kalibrasyon
            s['profit_risk_adjusted'] *= volatility_factor
            if volatility_factor != 1.0:
                if 'history_log' not in s: s['history_log'] = []
                s['history_log'].append(f"Volatilite ayarı (σ={volatility:.3f}): {volatility_factor:.2f}x")
        
        # 6. YENİ: SEKTÖR VE TEMEL ANALİZ ETKİSİ (Tüm zaman dilimleri için geçerli)
        # Sektör Boost
        if sector_score > 0:
            boost = 1.5 # +%1.5 ekle
            s['profit_risk_adjusted'] += boost
            s['confidence'] += 10
            if 'history_log' not in s: s['history_log'] = []
            s['history_log'].append(f"Sektör Rallisi ({sector_index_code}): +1.5% Boost.")
        elif sector_score < 0 and s['profit_risk_adjusted'] > 0:
            s['profit_risk_adjusted'] -= 1.0 # -%1.0 ceza
            if 'history_log' not in s: s['history_log'] = []
            s['history_log'].append(f"Zayıf Sektör ({sector_index_code}): -1.0% Ceza.")
            
        # Temel Analiz Etkisi
        if fund_score > 0:
            s['profit_risk_adjusted'] += 0.5 * fund_score
            if 'history_log' not in s: s['history_log'] = []
            s['history_log'].append(f"Temel Veriler Pozitif {fund_msg}.")
        elif fund_score < 0:
            s['profit_risk_adjusted'] += 0.5 * fund_score # Negatif etki
            if 'history_log' not in s: s['history_log'] = []
            s['history_log'].append(f"Temel Veriler Negatif {fund_msg}.")
            
        # --- LIMIT KONTROLÜ (BIST %10 KURALI) ---
        # Eğer vade 1 gün ise, skor ne olursa olsun %9.9'u geçmemeli (Realistik görünüm)
        if s['horizon'] == 1 and s['profit_risk_adjusted'] > 9.9:
             s['profit_risk_adjusted'] = 9.9
             if 'history_log' not in s: s['history_log'] = []
             s['history_log'].append("Skor tavan (%9.9) seviyesine sınırlandı.")

    # En iyi stratejiyi seç (Güncellenmiş puanlara göre)
    # En iyi stratejiyi seç (Güncellenmiş puanlara göre)
    best_strategy = max(strategies, key=lambda x: x['profit_risk_adjusted'])
    
    # --- STOP-LOSS & TRAILING STOP HESAPLAMA ---
    
    # 1. Standart Stop-Loss (Volatilite Bazlı)
    # Basitlik için: %3 veya volatiliteye göre max %5
    stop_loss_pct = max(3.0, volatility * 100 * 1.5) # Min %3
    stop_loss_price = current_price * (1 - (stop_loss_pct / 100.0))
    best_strategy['stop_loss'] = stop_loss_price
    
    # 2. Trailing Stop (Süren Stop - Kar Kilitme) - PHASE 3
    # Son 5 günün en yükseğini bul (High Watermark)
    try:
        highest_high_5d = df['High'].tail(5).max()
    except:
        highest_high_5d = current_price
        
    # Eğer fiyat SMA200 üzerindeyse (Yükseliş Trendi), trailing stop daha agresif olsun
    trailing_pct = stop_loss_pct # Varsayılan olarak stop-loss oranıyla aynı
    if close_price > sma200:
        trailing_pct = max(2.5, volatility * 100) # Uptrend'de daha yakın takip (%2.5 min)
        
    trailing_stop_price = highest_high_5d * (1 - (trailing_pct / 100.0))
    
    # Trailing stop, standart stop-loss'tan düşük olamaz (Mantıken)
    # Ancak burada 'stop_loss' alım fiyatına göre, 'trailing' ise zirveye göre.
    # Kullanıcıya ikisini de sunacağız: "Stop Loss (Risk)" ve "Trailing Stop (Kar Al)"
    best_strategy['trailing_stop'] = trailing_stop_price
    
    # --- TODO: STOP-LOSS MEKANİZMASI (Gelecek Geliştirme) ---
    # Geçmiş tahminlerin performansına göre ceza sistemi
    # Örnek: Son tahmin -2%'den kötüyse, bir sonraki tahminde getiri * 0.7
    # Database schema değişikliği gerekli: "last_prediction_performance" alanı
    # Şimdilik placeholder bırakıldı.
    
    # --- 5. ZARAR KONTROL VE DÜŞÜŞ SENARYOSU (FIXED) ---
    if best_strategy['profit_risk_adjusted'] < 0:
        # Fallback: "Bugün Al" senaryolarına bak
        fallback_strategies = [s for s in strategies if s['buy_time'] == "Bugün"]
        
        if fallback_strategies:
            best_fallback = max(fallback_strategies, key=lambda x: x['profit_raw'])
            
            # Büyük Çöküş Kontrolü: Gelecekteki herhangi bir fiyat bugünden yüksek mi?
            is_huge_crash = True
            for t, info in timeline.items():
                if t == 0: continue
                if info['price'] > current_price:
                    is_huge_crash = False
                    break
            
            if is_huge_crash:
                # En yakın vadeli tahmini bul (1 gün, yoksa 5 gün, yoksa 22 gün)
                future_keys = sorted([k for k in timeline.keys() if k > 0])
                nearest_horizon = future_keys[0] if future_keys else 0
                
                tom_info = timeline.get(nearest_horizon, {})
                tom_price = tom_info.get('price', current_price) # Tahmin edilen düşük fiyat
                
                # Kayıp oranını hesapla
                expected_loss = ((tom_price - current_price) / current_price) * 100
                
                best_strategy = {
                    "buy_time": "Bugün (ALMA!)",
                    "buy_price": current_price,
                    "sell_time": "HEMEN (Düşüş Trendi)",
                    "sell_price": tom_price,  
                    "profit_raw": expected_loss,
                    "profit_risk_adjusted": expected_loss,
                    "sell_min": tom_info.get("min", current_price * 0.95),
                    "sell_max": tom_info.get("max", current_price * 1.05),
                    "confidence": tom_info.get("conf", 50.0)
                }
            else:
                # Çöküş değilse normal fallback'i kullan (hafif düşüş veya yatay)
                best_strategy = best_fallback
                best_strategy['buy_time'] = "Bugün (Tut)"
        else:
            # Hiçbir veri yoksa nötr döndür
            best_strategy = {
                "buy_time": "Bugün", "buy_price": current_price,
                "sell_time": "HEMEN", "sell_price": current_price,
                "profit_raw": 0.0, "profit_risk_adjusted": 0.0,
                "sell_min": current_price * 0.95, "sell_max": current_price * 1.05,
                "confidence": 50.0
            }


    # 6. Sinyal Metni Oluşturma (Kullanıcı Tanımlı Eşikler)
    main_horizon = 1 # Varsayılan Günlük
    if target_horizons and len(target_horizons) > 0:
        main_horizon = target_horizons[0] # Listeden ana vadeyi seç
        
    # --- 6. MARKET MODE (PİYASA MODU) ---
    market_mode = "NEUTRAL"
    if macro_data is not None and 'XU100' in macro_data:
        xu100 = macro_data['XU100']
        if len(xu100) > 50:
            current_xu100 = xu100.iloc[-1]
            sma50_xu100 = xu100.rolling(window=50).mean().iloc[-1]
            
            if current_xu100 > sma50_xu100:
                market_mode = "BULL"
                # BOĞA PİYASASI: Defansif kalkanlar %20 indiriliyor.
                # Eşik değerini düşür (Daha kolay AL sinyali)
            elif current_xu100 < sma50_xu100 * 0.95:
                # AYI PİYASASI: Daha defansif ol
                market_mode = "BEAR"

    # --- 7. Sinyal Metni Oluşturma (Market Mode Duyarlı) ---
    expected_return = best_strategy['profit_risk_adjusted'] # Risk/Momentum/Trend duzeltilmis getiri
    
    sinyal_metni = "⚪ NÖTR (BEKLE)"
    
    # Eşik Değerleri
    buy_threshold = 0.50
    sell_threshold = -0.50
    
    if market_mode == "BULL":
        buy_threshold = 0.40 # Boğa piyasasında daha agresif AL (0.50 -> 0.40)
    elif market_mode == "BEAR":
        buy_threshold = 0.70 # Ayı piyasasında daha zor AL
    
    if main_horizon == 1: # Günlük Analiz Eşikleri
        if expected_return <= sell_threshold: sinyal_metni = "🔴 DÜŞÜŞ TRENDİ (SAT)"
        elif expected_return >= buy_threshold: sinyal_metni = "🟢 YÜKSELİŞ TRENDİ (AL)"
        else: sinyal_metni = "⚪ NÖTR (BEKLE)"
        
    elif main_horizon == 5: # Haftalık Analiz Eşikleri
        if expected_return <= -1.50: sinyal_metni = "🔴 DÜŞÜŞ TRENDİ (SAT)"
        elif expected_return >= 1.50: sinyal_metni = "🟢 YÜKSELİŞ TRENDİ (AL)"
        else: sinyal_metni = "⚪ NÖTR (BEKLE)"
        
    elif main_horizon == 22: # Aylık Analiz Eşikleri
        if expected_return <= -3.00: sinyal_metni = "🔴 DÜŞÜŞ TRENDİ (SAT)"
        elif expected_return > 4.00: sinyal_metni = "🟢 YÜKSELİŞ TRENDİ (AL)"
        else: sinyal_metni = "⚪ NÖTR (BEKLE)"

    # 7. Sonucu Döndür
    return {
        "Hisse": ticker,
        "Güven Skoru": round(reliability_score * 100, 1),
        "Güncel Fiyat": round(current_price, 2),
        "Sinyal": sinyal_metni,
        "Alım Fiyatı": round(best_strategy['buy_price'], 2),
        "Satış Fiyatı": round(best_strategy['sell_price'], 2), 
        "Alt Sınır": round(best_strategy.get('sell_min', 0), 2),
        "Üst Sınır": round(best_strategy.get('sell_max', 0), 2),
        "Yapay Zeka Güveni": round(best_strategy.get('confidence', 0), 1),
        "Beklenen Değişim": round(best_strategy['profit_risk_adjusted'], 2), # FIX: Sinyal ile uyumlu değer
        "Ham AI Tahmini": round(best_strategy['profit_raw'], 2), # FIX: Saf tahmin
        "Risk Puanlı Getiri": round(best_strategy['profit_risk_adjusted'], 2),
        "Stop-Loss": round(best_strategy.get('stop_loss', current_price * 0.97), 2),
        "Trailing Stop": round(best_strategy.get('trailing_stop', 0), 2),
        "Sinyal Detayı": f"Piyasa Modu: {market_mode}" if 'market_mode' in locals() else "",
        "Analiz Günlüğü": best_strategy.get('history_log', [])
    }