
import sys
import os
from datetime import datetime

# Path ayarı
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import DatabaseManager

def main():
    print("--- MANUEL GÜNLÜK SKOR DETAYLI YÜKLEME ---")
    
    # Verilen veriler (Hisse: Skor)
    daily_data = {
        "AEFES.IS": 0.5, "AGHOL.IS": 0.59, "AHGAZ.IS": 0.68, "AKBNK.IS": 0.59, 
        "AKCNS.IS": 0.55, "AKFGY.IS": 0.59, "AKFYE.IS": 0.55, "AKSA.IS": 0.64, 
        "AKSEN.IS": 0.59, "ALARK.IS": 0.41, "ALBRK.IS": 0.64, "ALFAS.IS": 0.73, 
        "ARCLK.IS": 0.82, "ASELS.IS": 0.64, "ASTOR.IS": 0.64, "ASUZU.IS": 0.68, 
        "AYDEM.IS": 0.45, "BAGFS.IS": 0.5, "BERA.IS": 0.59, "BIMAS.IS": 0.36, 
        "BIOEN.IS": 0.55, "BRSAN.IS": 0.86, "BRYAT.IS": 0.59, "BUCIM.IS": 0.91, 
        "CANTE.IS": 0.55, "CCOLA.IS": 0.41, "CEMTS.IS": 0.77, "CIMSA.IS": 0.45, 
        "CWENE.IS": 0.68, "DOAS.IS": 0.5, "DOHOL.IS": 0.64, "ECILC.IS": 0.55, 
        "ECZYT.IS": 0.59, "EGEEN.IS": 0.68, "EKGYO.IS": 0.55, "ENJSA.IS": 0.41, 
        "ENKAI.IS": 0.55, "EREGL.IS": 0.77, "EUPWR.IS": 0.55, "EUREN.IS": 0.45, 
        "FROTO.IS": 0.73, "GARAN.IS": 0.68, "GENIL.IS": 0.41, "GESAN.IS": 0.41, 
        "GLYHO.IS": 0.5, "GUBRF.IS": 0.27, "GWIND.IS": 0.64, "HALKB.IS": 0.55, 
        "HEKTS.IS": 0.5, "IMASM.IS": 0.45, "ISCTR.IS": 0.59, "ISDMR.IS": 0.45, 
        "ISGYO.IS": 0.5, "ISMEN.IS": 0.5, "IZMDC.IS": 0.77, "KARSN.IS": 0.64, 
        "KAYSE.IS": 0.55, "KCAER.IS": 0.55, "KCHOL.IS": 0.64, "KMPUR.IS": 0.68, 
        "KONTR.IS": 0.64, "KONYA.IS": 0.68, "KORDS.IS": 0.73, "KRDMD.IS": 0.68, 
        "KZBGY.IS": 0.45, "MAVI.IS": 0.64, "MGROS.IS": 0.41, "MIATK.IS": 0.55, 
        "ODAS.IS": 0.64, "OTKAR.IS": 0.55, "OYAKC.IS": 0.41, "PENTA.IS": 0.68, 
        "PETKM.IS": 0.68, "PGSUS.IS": 0.77, "PSGYO.IS": 0.41, "QUAGR.IS": 0.59, 
        "SAHOL.IS": 0.5, "SASA.IS": 0.68, "SAYAS.IS": 0.41, "SDTTR.IS": 0.73, 
        "SISE.IS": 0.73, "SKBNK.IS": 0.68, "SMRTG.IS": 0.64, "SOKM.IS": 0.36, 
        "TAVHL.IS": 0.68, "TCELL.IS": 0.55, "THYAO.IS": 0.45, "TKFEN.IS": 0.64, 
        "TOASO.IS": 0.82, "TSKB.IS": 0.5, "TTKOM.IS": 0.36, "TTRAK.IS": 0.45, 
        "TUKAS.IS": 0.5, "TUPRS.IS": 0.55, "ULKER.IS": 0.5, "VAKBN.IS": 0.5, 
        "VESBE.IS": 0.64, "VESTL.IS": 0.55, "YEOTK.IS": 0.41, "YKBNK.IS": 0.5, 
        "YYLGD.IS": 0.59, "ZOREN.IS": 0.55
    }

    db = DatabaseManager()
    
    if not db.use_supabase:
        print("⚠️ HATA: Supabase bağlantısı yok! İşlem iptal edildi.")
        return

    print(f"Toplam {len(daily_data)} adet hisse verisi işleniyor...")
    
    success_count = 0
    for ticker, score in daily_data.items():
        try:
            # 1. performance_scores (gunluk) güncelleme
            score_data = {
                "hisse": ticker,
                "period_type": "gunluk",
                "score": score,
                "last_updated": datetime.now().isoformat()
            }
            db.supabase.table("performance_scores").upsert(score_data, on_conflict="hisse, period_type").execute()
            
            # 2. tahminler_gunluk son tahminin güven skorunu güncelleme
            last_record = db.supabase.table("tahminler_gunluk")\
                .select("id")\
                .eq("hisse", ticker)\
                .order("tarih", desc=True)\
                .limit(1)\
                .execute()
                
            if last_record.data:
                record_id = last_record.data[0]['id']
                db_score = round(score * 100, 1)
                
                db.supabase.table("tahminler_gunluk")\
                    .update({"guven_skoru": db_score})\
                    .eq("id", record_id)\
                    .execute()
                # print(f"OK {ticker}: {score}")
                success_count += 1
            else:
                # Eğer tahminler yoksa bile performans skorunu kaydettik, bu da bir başarıdır.
                # Ancak kullanıcıya bilgi verebiliriz.
                # print(f"INFO {ticker}: Skor kaydedildi ama 'tahminler_gunluk' tablosunda kaydı yok.")
                success_count += 1
                
        except Exception as e:
            print(f"HATA {ticker}: {e}")
            
    print(f"\n✅ BAŞARILI: {success_count}/{len(daily_data)} hisse Supabase'e işlendi.")

if __name__ == "__main__":
    main()
