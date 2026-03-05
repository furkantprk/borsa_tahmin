import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pandas as pd
import sqlite3
from datetime import datetime

def main():
    print("\n📊 Rapor Oluşturuluyor...")
    
    db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "borsa_hafiza.db")
    conn = sqlite3.connect(db_path)
    
    # Bugünün tarihiyle kaydedilmiş en son tahminleri çek
    # (Not: Eğer aynı gün birden fazla çalıştırıldıysa en sonuncular alınmalı)
    # Burada basitçe son 24 saatteki tüm tahminleri alıp hisse bazında en yenisini seçiyoruz
    
    query = """
    SELECT hisse, sinyal, alim_fiyati, ai_tahmin_fiyat, 
           beklenen_degisim, risk_getiri, guven_skoru, ai_guven, tarih
    FROM tahminler_gunluk 
    WHERE tarih >= date('now', '-1 day')
    """
    
    try:
        df = pd.read_sql_query(query, conn)
    except Exception as e:
        print(f"Veri okuma hatası: {e}")
        return
    finally:
        conn.close()
        
    if df.empty:
        print("Bugüne ait veri bulunamadı. Önce analiz scriptlerini çalıştırın!")
        return

    # Tekrarları Önle (Her hisse için en güncel kaydı al)
    # Eğer aynı hisse hem günlük hem haftalık için çalıştıysa DB'ye birden fazla kayıt düşmüyor
    # çünkü DB insert/replace mantığımıza göre primary key ayarı önemli.
    # Ancak create table'da ID primary key olduğundan hepsi eklenir.
    # Bu yüzden Python tarafında filtreleyelim:
    
    # En yüksek 'Risk Puanlı Getiri'ye sahip senaryoyu seçelim
    # (Örneğin Günlük %2 veriyor ama Haftalık %10 veriyorsa, Haftalığı rapora koy)
    
    # Önce sayısal düzeltmeler
    df['risk_getiri'] = pd.to_numeric(df['risk_getiri'])
    df['beklenen_degisim'] = pd.to_numeric(df['beklenen_degisim'])
    
    # Grupla ve en iyi getiriyi seç
    # idxmax() kullanabilmek için indexi resetle
    idx = df.groupby('hisse')['risk_getiri'].idxmax()
    df_best = df.loc[idx]
    
    # Sıralama
    df_best = df_best.sort_values(by="risk_getiri", ascending=False)
    
    # Kolon İsimlerini Güzelleştir
    df_best.rename(columns={
        'hisse': 'Hisse',
        'sinyal': 'Sinyal',
        'alim_fiyati': 'Alış Fiyatı',
        'ai_tahmin_fiyat': 'Satış Fiyatı (Hedef)',
        'beklenen_degisim': 'Beklenen Değişim (%)',
        'risk_getiri': 'Risk Puanlı Getiri (%)',
        'guven_skoru': 'Güven Skoru',
        'ai_guven': 'YZ Güveni',
        'tarih': 'Tarih'
    }, inplace=True)
    
    filename = "akilli_yatirim_tavsiyesi_v2.xlsx"
    df_best.to_excel(filename, index=False)
    
    print(f"\nISLEM TAMAMLANDI! Dosya: {filename}")
    
    print("\nEN IYI 5 FIRSAT")
    print(df_best[['Hisse', 'Sinyal', 'Beklenen Değişim (%)', 'Risk Puanlı Getiri (%)']].head(5).to_string(index=False))
    
    print("\nKRITIK UYARILAR (Hemen Satilmasi Gerekenler)")
    crashes = df_best[df_best['Risk Puanlı Getiri (%)'] < 0] # Sadece 0 degil, negatifleri de goster
    if not crashes.empty:
        print(crashes[['Hisse', 'Sinyal']].head(5).to_string(index=False))

if __name__ == "__main__":
    main()
