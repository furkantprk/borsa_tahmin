
import sys
import os
import pandas as pd
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import DatabaseManager
from app.app import fetch_all_periods_data, generate_optimization_report

def run_analysis_and_save():
    print(f"🚀 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - Analiz Başlatılıyor...")
    
    # 1. Veritabanı Yöneticisi
    db = DatabaseManager()
    
    # 2. Verileri Çek
    print("📥 Günlük, Haftalık ve Aylık tahminler çekiliyor...")
    # Not: fetch_all_periods_data st.cache kullanıyor, script içinde st bağlamı olmadığı için
    # doğrudan supabase ile çekmemiz gerekebilir.
    # Ancak app.py'yi import ettik, st.cache dekoratörü script modunda uyarı verebilir ama çalışır.
    # Yine de garanti olsun diye app.py'deki fonksiyon yerine manuel çekelim veya app.py'yi refactor edelim.
    # app.py'deki fetch_all_periods_data st.secrets kullanıyor olabilir mi? Hayır, supabase client global.
    # Ancak supabase objesi app.py'de initialize ediliyor. 
    # Global supabase objesini buradan kullanmak zor olabilir.
    # En temizi DatabaseManager üzerinden okumak veya supabase client'i yeniden oluşturmak.
    
    # DatabaseManager zaten supabase client'a sahip.
    # Veri çekme mantığını buraya kopyalayalım (veya db.py'ye taşımak lazımdı ama pratik olsun)
    
    data_dict = {}
    periods = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
    
    if db.use_supabase:
        for table in periods:
            try:
                # En son tarih
                res = db.supabase.table(table).select("tarih").order("tarih", desc=True).limit(1).execute()
                if res.data:
                    last_date = res.data[0]['tarih']
                    # Veriyi çek
                    res_data = db.supabase.table(table).select("*").eq("tarih", last_date).execute()
                    if res_data.data:
                        data_dict[table] = pd.DataFrame(res_data.data)
                        print(f"   ✅ {table} verisi çekildi ({last_date}, {len(res_data.data)} satır)")
            except Exception as e:
                print(f"   ⚠️ {table} hatası: {e}")
    else:
        print("❌ Supabase bağlantısı yok, işlem yapılamaz.")
        return

    if not data_dict:
        print("❌ Yeterli veri bulunamadı.")
        return

    # 3. Analizi Çalıştır
    print("⚙️ Optimizasyon algoritması çalıştırılıyor...")
    opt_df = generate_optimization_report(data_dict)
    
    if opt_df.empty:
        print("❌ Rapor oluşturulamadı (Boş sonuç).")
        return

    # 4. Kar Potansiyeli Tablosunu Hazırla ve Kaydet
    print("💾 Kar Potansiyeli tablosu kaydediliyor...")
    db.kaydet_optimizasyon_verisi(opt_df.to_dict('records'), "optimizasyon_analizi_kar")
    
    # 5. Risk Dengeli Tabloyu Hazırla ve Kaydet
    print("💾 Risk Dengeli tablosu hazırlanıyor ve kaydediliyor...")
    risk_generated = opt_df.sort_values(by="Max Risk Puanı", ascending=False).copy()
    
    risk_df = risk_generated.copy()
    risk_df['Öneri'] = risk_df['Risk Öneri'] 
    risk_df['Zamanlama'] = risk_df['Risk Zamanlama']
    risk_df['Max Getiri (%)'] = risk_df['Max Risk Puanı']
    risk_df['Günlük Getiri'] = risk_df['Günlük Risk']
    risk_df['Haftalık Getiri'] = risk_df['Haftalık Risk']
    risk_df['Aylık Getiri'] = risk_df['Aylık Risk']
    
    db.kaydet_optimizasyon_verisi(risk_df.to_dict('records'), "optimizasyon_analizi_risk")
    
    print("✅✅ TÜM İŞLEMLER TAMAMLANDI!")

if __name__ == "__main__":
    run_analysis_and_save()
