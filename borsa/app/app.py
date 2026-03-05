import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
import yfinance as yf
import plotly.graph_objects as go
from datetime import datetime, timedelta
from supabase import create_client, Client
from config import SUPABASE_URL, SUPABASE_KEY

# Sayfa Ayarları
st.set_page_config(page_title="Borsa AI Tahmin", layout="wide", page_icon="📈")

# Supabase Bağlantısı
@st.cache_resource
def init_supabase():
    try:
        return create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as e:
        st.error(f"Supabase Bağlantı Hatası: {e}")
        return None

supabase = init_supabase()

# Database Manager Başlat
from src.database import DatabaseManager
db = DatabaseManager()

def get_latest_predictions(table_name="tahminler_gunluk"):
    """Veritabanından en son tarihli tahminleri çeker."""
    if not supabase: return None, None
    
    try:
        # En son tarihi bul
        # Not: Supabase'de aggregate (MAX) için RPC veya order().limit(1) kullanılır
        res = supabase.table(table_name).select("tarih").order("tarih", desc=True).limit(1).execute()
        if not res.data:
            return None, None
            
        last_date = res.data[0]['tarih']
        
        # O tarihe ait verileri çek
        res = supabase.table(table_name).select("*").eq("tarih", last_date).execute()
        df = pd.DataFrame(res.data)
        
        return df, last_date
    except Exception as e:
        st.error(f"Veri Çekme Hatası: {e}")
        return None, None

def get_stock_history(ticker, days=90):
    """Yahoo Finance'den geçmiş veriyi çeker (Grafik için)"""
    try:
        stock = yf.Ticker(f"{ticker}.IS" if not ticker.endswith(".IS") else ticker)
        df = stock.history(period=f"{days}d")
        return df
    except:
        return None


# --- OPTIMİZASYON RAPORU FONKSİYONLARI ---
@st.cache_data(ttl=600)
def fetch_all_periods_data():
    """Günlük, Haftalık ve Aylık en güncel tahminleri çeker."""
    if not supabase: return {}
    
    periods = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
    data = {}
    
    for table in periods:
        try:
            # En son tarihi bul
            res = supabase.table(table).select("tarih").order("tarih", desc=True).limit(1).execute()
            if res.data:
                last_date = res.data[0]['tarih']
                # Veriyi çek
                res_data = supabase.table(table).select("*").eq("tarih", last_date).execute()
                if res_data.data:
                    data[table] = pd.DataFrame(res_data.data)
        except Exception as e:
            st.error(f"{table} verisi çekilemedi: {e}")
            
    return data

def generate_optimization_report(data_dict):
    """Farklı vadelerdeki tahminleri birleştirip en iyi çıkış zamanını hesaplar."""
    if not data_dict: return pd.DataFrame()
    
    # DataFrame'leri al
    df_d = data_dict.get("tahminler_gunluk", pd.DataFrame())
    df_w = data_dict.get("tahminler_haftalik", pd.DataFrame())
    df_m = data_dict.get("tahminler_aylik", pd.DataFrame())
    
    # Sadece gerekli kolonlar ve rename (Suffix ile birleştirme için)
    cols = ['hisse', 'beklenen_degisim', 'guven_skoru', 'sinyal', 'ai_tahmin_fiyat', 'risk_getiri', 'alt_sinir', 'ust_sinir', 'guncel_fiyat']
    
    # Günlük
    if not df_d.empty:
        df_d = df_d[cols].rename(columns={
            'beklenen_degisim': 'd_getiri', 
            'guven_skoru': 'd_guven',
            'sinyal': 'd_sinyal',
            'ai_tahmin_fiyat': 'd_fiyat',
            'risk_getiri': 'd_risk',
            'alt_sinir': 'd_min',
            'ust_sinir': 'd_max',
            'guncel_fiyat': 'd_current'
        })
    
    # Haftalık
    if not df_w.empty:
        df_w = df_w[cols].rename(columns={
            'beklenen_degisim': 'w_getiri', 
            'guven_skoru': 'w_guven',
            'sinyal': 'w_sinyal',
            'ai_tahmin_fiyat': 'w_fiyat',
            'risk_getiri': 'w_risk',
            'alt_sinir': 'w_min',
            'ust_sinir': 'w_max',
            'guncel_fiyat': 'w_current'
        })
        
    # Aylık
    if not df_m.empty:
        df_m = df_m[cols].rename(columns={
            'beklenen_degisim': 'm_getiri', 
            'guven_skoru': 'm_guven',
            'sinyal': 'm_sinyal',
            'ai_tahmin_fiyat': 'm_fiyat',
            'risk_getiri': 'm_risk',
            'alt_sinir': 'm_min',
            'ust_sinir': 'm_max',
            'guncel_fiyat': 'm_current'
        })
        
    # Birleştirme (Outer Join - Herhangi birinde varsa raporda olsun)
    merged = pd.DataFrame()
    if not df_d.empty:
        merged = df_d
    
    if not df_w.empty:
        if merged.empty:
            merged = df_w
        else:
            merged = pd.merge(merged, df_w, on='hisse', how='outer')
            
    if not df_m.empty:
        if merged.empty:
            merged = df_m
        else:
            merged = pd.merge(merged, df_m, on='hisse', how='outer')
            
    if merged.empty: return pd.DataFrame()
    
    # Analiz Mantığı
    results = []
    
    for _, row in merged.iterrows():
        hisse = row['hisse']
        
        # Getirileri al (NaN ise None yap)
        d_ret = row.get('d_getiri', None) if pd.notnull(row.get('d_getiri')) else None
        w_ret = row.get('w_getiri', None) if pd.notnull(row.get('w_getiri')) else None
        m_ret = row.get('m_getiri', None) if pd.notnull(row.get('m_getiri')) else None
        
        # Risk Getirilerini al
        d_risk = row.get('d_risk', None) if pd.notnull(row.get('d_risk')) else None
        w_risk = row.get('w_risk', None) if pd.notnull(row.get('w_risk')) else None
        m_risk = row.get('m_risk', None) if pd.notnull(row.get('m_risk')) else None

        # Hedef Fiyat Aralıkları (String Format)
        def format_range(min_val, max_val):
            if pd.isnull(min_val) or pd.isnull(max_val) or min_val == 0:
                return "-"
            return f"{min_val:.2f} - {max_val:.2f}"

        d_range = format_range(row.get('d_min'), row.get('d_max'))
        w_range = format_range(row.get('w_min'), row.get('w_max'))
        m_range = format_range(row.get('m_min'), row.get('m_max'))

        # Sinyalleri al
        d_sig = row.get('d_sinyal', 'NÖTR')
        w_sig = row.get('w_sinyal', 'NÖTR')
        m_sig = row.get('m_sinyal', 'NÖTR')
        
        # Ortaklık Durumu (Hangi vadelerde öneriliyor?)
        consensus = []
        if "AL" in str(d_sig): consensus.append("Gün")
        if "AL" in str(w_sig): consensus.append("Hafta")
        if "AL" in str(m_sig): consensus.append("Ay")
        
        consensus_text = ", ".join(consensus) if consensus else "Yok"
        is_common = len(consensus) >= 2 # En az 2 vade aynı fikirde mi?

        # ---------------------------------------------------------
        # 1. KAR ODAKLI STRATEJİ
        # ---------------------------------------------------------
        buy_now_returns = {}
        if d_ret is not None: buy_now_returns["Günlük"] = d_ret
        if w_ret is not None: buy_now_returns["Haftalık"] = w_ret
        if m_ret is not None: buy_now_returns["Aylık"] = m_ret
        
        # Varsayılan Değerler
        action = "BEKLE / NÖTR"
        horizon = "-"
        final_return = -999
        
        if buy_now_returns:
            best_buy_now = max(buy_now_returns.values())
            best_horizon_now = max(buy_now_returns, key=buy_now_returns.get)
            
            # Dip Fırsatı (Kar Odaklı)
            dip_returns = {}
            if d_ret is not None and w_ret is not None and d_ret < 0 and w_ret > d_ret:
                dip_returns["1 Gün Bekle -> Haftalık Sat"] = ((1 + w_ret/100) / (1 + d_ret/100) - 1) * 100
            if d_ret is not None and m_ret is not None and d_ret < 0 and m_ret > d_ret:
                dip_returns["1 Gün Bekle -> Aylık Sat"] = ((1 + m_ret/100) / (1 + d_ret/100) - 1) * 100
            if w_ret is not None and m_ret is not None and w_ret < 0 and m_ret > w_ret:
                 dip_returns["1 Hafta Bekle -> Aylık Sat"] = ((1 + m_ret/100) / (1 + w_ret/100) - 1) * 100

            if dip_returns:
                best_dip_val = max(dip_returns.values())
                best_dip_str = max(dip_returns, key=dip_returns.get)
            else:
                best_dip_val = -999

            # Karşılaştırma
            final_return = best_buy_now
            thresholds = {"Günlük": 0.5, "Haftalık": 1.0, "Aylık": 1.5}

            if best_dip_val > 0.5 and best_dip_val > best_buy_now:
                 final_return = best_dip_val
                 horizon = best_dip_str
                 action = f"DİP FIRSATI (Potansiyel: %{final_return:.2f})"
            elif best_buy_now > 0:
                 current_threshold = thresholds.get(best_horizon_now, 0.5)
                 if best_buy_now > current_threshold:
                     final_return = best_buy_now
                     horizon = f"ŞİMDİ AL -> {best_horizon_now} Sat"
                     if best_horizon_now == "Günlük": action = f"AL-SAT (Trade) -> Hedef: %{final_return:.2f}"
                     else: action = f"TUT ({best_horizon_now}) -> Hedef: %{final_return:.2f}"
                 else:
                     final_return = best_buy_now
                     horizon = "NÖTR / BEKLE"
                     action = f"BEKLE (Getiri < %{current_threshold})"
            elif best_buy_now <= 0:
                 final_return = best_buy_now
                 valid_returns = [val for val in [d_ret, w_ret, m_ret] if val is not None]
                 if valid_returns and min(valid_returns) < -1.0:
                     horizon = "RİSKLİ DÖNEM"
                     action = f"SATIŞ / UZAK DUR (Risk: %{min(valid_returns):.2f})"

        # ---------------------------------------------------------
        # 2. RİSK ODAKLI STRATEJİ
        # ---------------------------------------------------------
        buy_now_risk = {}
        if d_risk is not None: buy_now_risk["Günlük"] = d_risk
        if w_risk is not None: buy_now_risk["Haftalık"] = w_risk
        if m_risk is not None: buy_now_risk["Aylık"] = m_risk
        
        action_risk = "BEKLE / NÖTR"
        horizon_risk = "-"
        final_risk_return = -999
        
        if buy_now_risk:
            best_buy_risk = max(buy_now_risk.values())
            best_horizon_risk = max(buy_now_risk, key=buy_now_risk.get)
            
            # 2. Düşüş Bekleyip Alım (Dip Fırsatı - Risk Odaklı)
            dip_risk_returns = {}
            if d_risk is not None and w_risk is not None and d_risk < 0 and w_risk > d_risk:
                roi = ((1 + w_risk/100) / (1 + d_risk/100) - 1) * 100
                dip_risk_returns["1 Gün Bekle -> Haftalık Sat"] = roi
                
            if d_risk is not None and m_risk is not None and d_risk < 0 and m_risk > d_risk:
                roi = ((1 + m_risk/100) / (1 + d_risk/100) - 1) * 100
                dip_risk_returns["1 Gün Bekle -> Aylık Sat"] = roi
                
            if w_risk is not None and m_risk is not None and w_risk < 0 and m_risk > w_risk:
                 roi = ((1 + m_risk/100) / (1 + w_risk/100) - 1) * 100
                 dip_risk_returns["1 Hafta Bekle -> Aylık Sat"] = roi

            if dip_risk_returns:
                best_dip_risk_val = max(dip_risk_returns.values())
                best_dip_risk_str = max(dip_risk_returns, key=dip_risk_returns.get)
            else:
                best_dip_risk_val = -999

            # Karşılaştırma
            final_risk_return = best_buy_risk
            risk_thresholds = {"Günlük": 0.25, "Haftalık": 0.5, "Aylık": 0.75}
            
            if best_dip_risk_val > 0.25 and best_dip_risk_val > best_buy_risk:
                 final_risk_return = best_dip_risk_val
                 horizon_risk = best_dip_risk_str
                 action_risk = f"DİP FIRSATI (Potansiyel: %{final_risk_return:.2f})"
                 
            elif best_buy_risk > 0:
                curr_risk_thresh = risk_thresholds.get(best_horizon_risk, 0.25)
                if best_buy_risk > curr_risk_thresh:
                    final_risk_return = best_buy_risk
                    horizon_risk = f"GÜVENLİ AL -> {best_horizon_risk}"
                    action_risk = f"TUT (Risk Puanı: {final_risk_return:.2f})"
                else:
                    final_risk_return = best_buy_risk # Nötr kaldığında da değeri göster
                    horizon_risk = "NÖTR / BEKLE"
                    action_risk = f"BEKLE (Puan < {curr_risk_thresh})"
                    
            elif best_buy_risk <= 0:
                 final_risk_return = best_buy_risk
                 valid_risks = [val for val in [d_risk, w_risk, m_risk] if val is not None]
                 if valid_risks and min(valid_risks) < -0.5:
                     horizon_risk = "KAÇIN"
                     action_risk = f"UZAK DUR (Risk Puanı: {min(valid_risks):.2f})"

        # Mevcut Fiyatı Belirle (Herhangi bir vadede varsa al)
        current_price = row.get('d_current')
        if pd.isna(current_price):
             current_price = row.get('w_current')
        if pd.isna(current_price):
             current_price = row.get('m_current')
        if pd.isna(current_price):
             current_price = 0

        results.append({
            "Hisse": hisse,
            "Mevcut Fiyat": current_price,
            # Kar Odaklı Veriler
            "Öneri": action,
            "Zamanlama": horizon,
            "Max Getiri (%)": final_return,
            # Hedef Fiyat Aralıkları
            "Günlük Hedef": d_range,
            "Haftalık Hedef": w_range,
            "Aylık Hedef": m_range,
            # Risk Odaklı Veriler
            "Risk Öneri": action_risk,
            "Risk Zamanlama": horizon_risk,
            "Max Risk Puanı": final_risk_return,
            # Ham Veriler
            "Ortak Sinyal": consensus_text,
            "Ortaklık": is_common,
            "Günlük Getiri": d_ret,
            "Haftalık Getiri": w_ret,
            "Aylık Getiri": m_ret,
            "Günlük Risk": d_risk,
            "Haftalık Risk": w_risk,
            "Aylık Risk": m_risk
        })
        
    return pd.DataFrame(results).sort_values(by="Max Getiri (%)", ascending=False)


# --- UI BAŞLANGIÇ ---
st.title("🧠 AI Destekli Borsa Tahmin Merkezi")
st.markdown("---")

# Yan Menü: Mod Seçimi
menu_options = ["Analiz Raporları (Günlük/Haftalık/Aylık)", "🚀 Kâr Optimizasyonu Raporu"]
mode = st.sidebar.radio("Çalışma Modu:", menu_options)

if mode == "🚀 Kâr Optimizasyonu Raporu":
    st.header("🚀 Kâr Optimizasyonu ve Zamanlama Analizi")
    st.info("Bu modül, Günlük, Haftalık ve Aylık tahminleri çapraz analiz ederek **en karlı çıkış zamanını** ve **ortak sinyalleri** tespit eder.")
    
    # Tarih Seçimi (Rapor Geçmişi)
    # Supabase'den mevcut tarihleri çekebiliriz veya basitçe son 7 günü gösterebiliriz
    # Şimdilik: Bugün ve Geçmiş Rapor Var mı kontrolü
    
    report_date = st.date_input("📅 Rapor Tarihi:", datetime.now())
    selected_date_str = report_date.strftime("%Y-%m-%d")
    
    # 1. Veritabanından Oku
    saved_kar = db.getir_optimizasyon_gecmisi(selected_date_str, "optimizasyon_analizi_kar")
    saved_risk = db.getir_optimizasyon_gecmisi(selected_date_str, "optimizasyon_analizi_risk")
    
    opt_df = pd.DataFrame()
    risk_df = pd.DataFrame()
    common_df = pd.DataFrame()
    
    data_source = "DB"
    
    if saved_kar and saved_risk:
        # DB'den Yükle
        st.success(f"📂 {selected_date_str} tarihli kayıtlı rapor yüklendi.")
        opt_df = pd.DataFrame(saved_kar)
        risk_df = pd.DataFrame(saved_risk)
        
        # Sütun isimlerini UI formatına çevir (DB'den gelenler farklı olabilir)
        # DB: gunluk_getiri -> UI: Günlük Getiri
        # Bu mapping işlemini dataframe oluştururken veya display aşamasında yapabiliriz.
        # Kolaylık olsun diye DB sütunlarını UI sütunlarına maple:
        col_map = {
            "hisse": "Hisse",
            "mevcut_fiyat": "Mevcut Fiyat",
            "oneri": "Öneri", # Risk tablosunda Strateji olabilir, aşağıda handle edeceğiz
            "zamanlama": "Zamanlama",
            "max_getiri": "Max Getiri (%)",
            "gunluk_hedef_str": "Günlük Hedef",
            "haftalik_hedef_str": "Haftalık Hedef",
            "aylik_hedef_str": "Aylık Hedef",
            "gunluk_getiri": "Günlük Getiri",
            "haftalik_getiri": "Haftalık Getiri",
            "aylik_getiri": "Aylık Getiri"
        }
        opt_df = opt_df.rename(columns=col_map)
        risk_df = risk_df.rename(columns=col_map)
        
        # Ortak Fırsatları Bul (Her iki tabloda da 'AL' verenler veya sadece Kar tablosundan türet)
        # Basitçe: Kar tablosunda 'Ortaklık' sütunu kaydetmedik ama yeniden hesaplayabiliriz.
        # Veya sadece Kar tablosundaki 'Öneri' ve Risk tablosundaki 'Öneri'ye bakabiliriz.
        # Şimdilik MVP: Ortak fırsatlar için 'Kar Potansiyeli' tablosunu baz alıp,
        # eğer 'tahminler' tablosuna erişip tekrar hesaplama şansımız yoksa (geçmiş tarih),
        # sadece 'Kar Potansiyeli' tablosundaki verilere güveneceğiz.
        # DB saving sırasında 'Ortaklık' bilgisini kaydetmediysek, geçmiş veride bunu göstermek zor.
        # EĞER BUGÜNSE zaten hesaplanacak. GEÇMİŞSE: Sadece listeleri göster.
        
    elif selected_date_str == datetime.now().strftime("%Y-%m-%d"):
        # Bugün ve Kayıt Yok -> Kullanıcıya scripti çalıştırması gerektiğini söyle
        st.warning(f"⚠️ {selected_date_str} tarihi için henüz analiz verisi bulunamadı.")
        st.info("Lütfen `src/run_optimization_analysis.py` scriptini çalıştırarak bugünün analizini veritabanına yükleyin.")
        st.code("python src/run_optimization_analysis.py", language="bash")

    else:
        st.warning(f"{selected_date_str} tarihi için kayıtlı rapor bulunamadı.")

    # Raporu Göster (Eğer df doluysa)
    if not opt_df.empty:
        st.info("""
        **ℹ️ Bilgilendirme:**
        *   **Ortak Sinyal:** Günlük, Haftalık veya Aylık modellerin kendi katı kurallarına göre (örn: Haftalık > %1.5) **aynı anda** "AL" sinyali üretmesi durumudur. Nadir görülür ama çok güçlüdür.
        *   **Akıllı Bekleme:** Sistem, kar marjı düşükse (örn: Günlük < %0.5) riske girmemeniz için "Bekle" der.
        *   **🛡️ Risk Puanı:** (Getiri x Güven Skoru). Yani %10 getiri vaat eden ama güveni düşük bir hisse yerine, %8 getiri vaat eden ama güveni yüksek hisseyi öne çıkarır.
        *   **Zarar Riski:** Kırmızı/Gri renkler düşüş trendini gösterir.
        """)
        
        # Sekmeler
        tab1, tab2 = st.tabs(["🚀 Kar Potansiyeli (Agresif)", "🛡️ Risk Dengeli (Güvenli)"])
        
        with tab1:
            # 1. Ortak Fırsatlar (Sadece Canlı Modda veya DB'ye eklersek)
            if data_source == "LIVE" and not common_df.empty:
                 st.success(f"🔥 **{len(common_df)} Adet EŞLEŞEN FIRSAT Bulundu!**")
                 st.dataframe(common_df[['Hisse', 'Öneri', 'Zamanlama', 'Max Getiri (%)', 'Mevcut Fiyat', 'Günlük Hedef', 'Haftalık Hedef']].rename(columns={'Öneri': 'Strateji'}), use_container_width=True)
                 st.markdown("---")
            
            # 2. Tüm Liste (Kar Odaklı)
            st.subheader("📋 Tüm Hisseler (Getiri Odaklı Sıralama)")
            
            # Sayısal Dönüşüm
            cols_to_style = ["Max Getiri (%)", "Günlük Getiri", "Haftalık Getiri", "Aylık Getiri"]
            for col in cols_to_style:
                if col in opt_df.columns:
                    opt_df[col] = pd.to_numeric(opt_df[col], errors='coerce')
            
            # Gmap (Arkaplan renklendirme)
            # NaN değerleri 0 yaparak (nötr renk) renklendirmeyi sağla
            gmap_val = opt_df[cols_to_style].fillna(0)

            st.dataframe(
                opt_df[['Hisse', 'Öneri', 'Zamanlama', 'Max Getiri (%)', 'Mevcut Fiyat', 'Günlük Hedef', 'Haftalık Hedef', 'Aylık Hedef', 'Günlük Getiri', 'Haftalık Getiri', 'Aylık Getiri']]
                .rename(columns={'Öneri': 'Strateji'})
                .style
                .format({
                    "Max Getiri (%)": "{:.2f}",
                    "Mevcut Fiyat": "{:.2f}",
                    "Günlük Getiri": "{:.2f}",
                    "Haftalık Getiri": "{:.2f}",
                    "Aylık Getiri": "{:.2f}"
                }, na_rep="-")
                .background_gradient(subset=[c for c in cols_to_style if c in opt_df.columns], cmap='RdYlGn', vmin=-5, vmax=5, axis=None, gmap=gmap_val), 
                use_container_width=True
            )

        with tab2:
            st.subheader("🛡️ Risk/Getiri Dengeli Sıralama (Güven Puanına Göre)")
            st.caption("Bu liste, sadece yüksek getiriye değil, modelin ne kadar 'Emin' olduğuna da bakar.")
            
            # Risk DataFrame (Zaten yüklendi veya oluşturuldu)
            # Sayısal Dönüşüm
            risk_numeric_cols = ["Max Getiri (%)", "Günlük Getiri", "Haftalık Getiri", "Aylık Getiri"]
            for col in risk_numeric_cols:
                if col in risk_df.columns:
                    risk_df[col] = pd.to_numeric(risk_df[col], errors='coerce')
            
            # Gmap (Arkaplan renklendirme) için vmin/vmax ayarla (-2, +2 daha hassas risk puanları için)
            gmap_frame = risk_df[risk_numeric_cols].fillna(0)
            
            # Sütun İsimleri (DB'den gelenler zaten uygun olabilir, kontrol et)
            display_cols = ['Hisse', 'Öneri', 'Zamanlama', 'Max Getiri (%)', 'Mevcut Fiyat', 'Günlük Hedef', 'Haftalık Hedef', 'Aylık Hedef', 'Günlük Getiri', 'Haftalık Getiri', 'Aylık Getiri']
            final_cols = [c for c in display_cols if c in risk_df.columns]

            st.dataframe(
                risk_df[final_cols]
                .rename(columns={'Öneri': 'Strateji'})
                .style
                .format({
                    "Max Getiri (%)": "{:.2f}",
                    "Mevcut Fiyat": "{:.2f}",
                    "Günlük Getiri": "{:.2f}",
                    "Haftalık Getiri": "{:.2f}",
                    "Aylık Getiri": "{:.2f}"
                }, na_rep="-")
                .background_gradient(subset=["Max Getiri (%)", "Günlük Getiri", "Haftalık Getiri", "Aylık Getiri"], cmap='RdYlGn', vmin=-2, vmax=2, gmap=gmap_frame, axis=None),
                use_container_width=True
            )

else:
    # Yan Menü: Tarih Seçimi
    # Period Seçimi
    period_map = {
        "Günlük": "tahminler_gunluk",
        "Haftalık": "tahminler_haftalik",
        "Aylık": "tahminler_aylik"
    }
    selected_period = st.sidebar.radio("Analiz Periyodu:", list(period_map.keys()))
    table_name = period_map[selected_period]
    
    # Yan Menü: Tarih Seçimi (Seçilen Tabloya Göre)
    all_dates = []
    if supabase:
        try:
            # Supabase'den benzersiz tarihleri çekmek için stored procedure gerekebilir 
            # veya basitçe son 30 günü çekip Python'da ayıklayabiliriz (daha kolay)
            # Şimdilik: order by tarih desc ile sadece tarih sütununu çekiyoruz
            # Distinct desteklenmediği için Python tarafında yapacağız
            res = supabase.table(table_name).select("tarih").order("tarih", desc=True).execute()
            
            dates_raw = [item['tarih'] for item in res.data]
            all_dates = sorted(list(set(dates_raw)), reverse=True) # Unique ve Sıralı
        except Exception as e:
            st.sidebar.error(f"Tarih Listesi Hatası: {e}")
    
    if not all_dates:
        st.warning(f"{selected_period} analiz kaydı bulunamadı. Lütfen analiz scriptini çalıştırın.")
        st.stop()
    
    selected_date = st.sidebar.selectbox("📅 Analiz Tarihi Seçin:", all_dates, index=0)
    
    @st.cache_data(ttl=60) # 60 saniye cache
    def load_data(date, table):
        if not supabase: return pd.DataFrame()
        try:
            res = supabase.table(table).select("*").eq("tarih", date).execute()
            df = pd.DataFrame(res.data)
            return df
        except Exception as e:
            st.error(f"Veri Yükleme Hatası: {e}")
            return pd.DataFrame()
    
    df_pred = load_data(selected_date, table_name)
    
    if df_pred is None or df_pred.empty:
        st.warning(f"{selected_date} tarihi için veri bulunamadı.")
    else:
        st.success(f"[{selected_period}] Analiz Tarihi: **{selected_date}** | Toplam {len(df_pred)} Hisse")
        
        # KPI Kartları (En İyi Fırsatlar)
        # Risk Puanlı Getiriye göre sırala (Excel ile uyumlu)
        if 'risk_getiri' in df_pred.columns:
            top_picks = df_pred.sort_values(by='risk_getiri', ascending=False).head(3)
            
            if not top_picks.empty:
                st.subheader("🏆 Günün Yıldızları (Risk Puanlı Getiri)")
                cols = st.columns(3)
                for i, (idx, row) in enumerate(top_picks.iterrows()):
                    with cols[i]:
                        st.metric(
                            label=f"{row['hisse']}",
                            value=f"{row['ai_tahmin_fiyat']:.2f} TL",
                            delta=f"%{row['beklenen_degisim']:.2f}",
                            help=f"Yapay Zeka Güveni: %{row['ai_guven']:.1f}"
                        )
        
        # Ana Tablo
        st.subheader("📋 Detaylı Tahmin Listesi")
        
        # Filtreleme
        search_term = st.text_input("Hisse Ara:", "")
        
        display_df = df_pred.copy()
        if search_term:
            display_df = display_df[display_df['hisse'].str.contains(search_term.upper())]
            
        st.dataframe(
            display_df.style.format({
                "guncel_fiyat": "{:.2f}",
                "ai_tahmin_fiyat": "{:.2f}",
                "alt_sinir": "{:.2f}",
                "ust_sinir": "{:.2f}",
                "guven_skoru": "{:.2%}", # Geçmiş Başarı
                "ai_guven": "{:.1f}",    # Anlık Güven
                "beklenen_degisim": "{:.2f}",
                "risk_getiri": "{:.2f}"
            }).background_gradient(subset=['risk_getiri'], cmap='RdYlGn'),
            use_container_width=True
        )
        
        # Detay Analiz
        st.markdown("---")
        st.subheader("🔎 Teknik Detay & Grafik")
        
        selected_ticker = st.selectbox("Grafik Görüntülemek İstediğiniz Hisse:", df_pred['hisse'].tolist())
        
        if selected_ticker:
            # Seçilen hissenin verisi
            filtered_rows = df_pred[df_pred['hisse'] == selected_ticker]
            if not filtered_rows.empty:
                row = filtered_rows.iloc[0]
                hist_df = get_stock_history(selected_ticker)
                
                if hist_df is not None:
                    fig = go.Figure()
                    
                    # Geçmiş Fiyat (Line)
                    fig.add_trace(go.Scatter(
                        x=hist_df.index, 
                        y=hist_df['Close'], 
                        name='Geçmiş Fiyat',
                        line=dict(color='blue', width=2)
                    ))
                    
                    # Tahmin Noktası & Aralığı
                    tahmin_date = datetime.strptime(selected_date, "%Y-%m-%d") + timedelta(days=1)
                    
                    # Tahmin Aralığı (Error Bar gibi)
                    fig.add_trace(go.Scatter(
                        x=[hist_df.index[-1], tahmin_date],
                        y=[hist_df['Close'].iloc[-1], row['ai_tahmin_fiyat']],
                        name='AI Tahmini',
                        line=dict(color='orange', width=2, dash='dot')
                    ))
                    
                    # Güven Aralığı (Min-Max)
                    fig.add_trace(go.Scatter(
                        x=[tahmin_date, tahmin_date],
                        y=[row['alt_sinir'], row['ust_sinir']],
                        mode='markers+lines',
                        name='Güven Aralığı (%95)',
                        marker=dict(color='green', size=10, symbol='line-ns-open'),
                        line=dict(width=5, color='rgba(0,128,0,0.3)')
                    ))
                    
                    # Hedef Nokta
                    fig.add_trace(go.Scatter(
                        x=[tahmin_date],
                        y=[row['ai_tahmin_fiyat']],
                        mode='markers+text',
                        name='Hedef',
                        text=[f"{row['ai_tahmin_fiyat']:.2f}"],
                        textposition="top center",
                        marker=dict(color='orange', size=12)
                    ))
                    
                    fig.update_layout(title=f"{selected_ticker} - AI Öngörüsü", xaxis_title="Tarih", yaxis_title="Fiyat")
                    st.plotly_chart(fig, use_container_width=True)
                    
                    # Yorum
                    st.info(f"Yapay Zeka bu hisse için **%{row['guven_skoru']*100:.1f}** güvenle konuşuyor.\n"
                            f"Beklenen fiyat aralığı: **{row['alt_sinir']:.2f} TL** - **{row['ust_sinir']:.2f} TL**")
