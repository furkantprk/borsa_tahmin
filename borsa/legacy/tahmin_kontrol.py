import sqlite3
import pandas as pd
import yfinance as yf
import os
from datetime import datetime

# Renkli çıktı için ANSI kodları
class Colors:
    GREEN = '\033[92m' # Yeşil
    RED = '\033[91m'   # Kırmızı
    YELLOW = '\033[93m' # Sarı
    CYAN = '\033[96m'   # Turkuaz
    RESET = '\033[0m'  # Sıfırla
    BOLD = '\033[1m'   # Kalın

DB_FILE = "borsa_hafiza.db"

def get_latest_predictions():
    """Veritabanından en son tarihli günlük tahminleri çeker."""
    if not os.path.exists(DB_FILE):
        print(f"{Colors.RED}HATA: '{DB_FILE}' veritabanı bulunamadı!{Colors.RESET}")
        return None

    conn = sqlite3.connect(DB_FILE)
    
    # En son tarihi bul
    try:
        max_date_query = "SELECT MAX(tarih) FROM tahminler_gunluk"
        cursor = conn.cursor()
        cursor.execute(max_date_query)
        last_date = cursor.fetchone()[0]
        
        if not last_date:
            print(f"{Colors.YELLOW}Veritabanında henüz kayıtlı tahmin yok.{Colors.RESET}")
            conn.close()
            return None

        print(f"📅 İncelenen Tahmin Tarihi: {Colors.BOLD}{last_date}{Colors.RESET}\n")

        # O tarihe ait tahminleri çek
        query = f"SELECT hisse, guncel_fiyat, ai_tahmin_fiyat, sinyal FROM tahminler_gunluk WHERE tarih = ?"
        df = pd.read_sql_query(query, conn, params=(last_date,))
        conn.close()
        return df
    except Exception as e:
        print(f"{Colors.RED}Veritabanı hatası: {e}{Colors.RESET}")
        if conn: conn.close()
        return None

def get_current_price(ticker):
    """YFinance üzerinden anlık fiyat çeker."""
    try:
        # BIST uyumluluğu
        search_ticker = f"{ticker}.IS" if not ticker.endswith(".IS") else ticker
        
        # Sadece son fiyatı hızlıca al
        stock = yf.Ticker(search_ticker)
        data = stock.history(period="1d")
        
        if not data.empty:
            return data['Close'].iloc[-1]
        return None
    except:
        return None

def main():
    print(f"\n{Colors.BOLD}--- 🧠 AI TAHMİN vs GERÇEK PİYASA DOĞRULAMA ARACI ---{Colors.RESET}")
    
    df_pred = get_latest_predictions()
    if df_pred is None or df_pred.empty:
        return

    print(f"{'HİSSE':<10} {'SİNYAL':<10} {'TAHMİN (HEDEF)':<18} {'GÜNCEL FİYAT':<15} {'FARK (SAPMA)':<15} {'DURUM'}")
    print("-" * 90)

    total_diff = 0
    match_count = 0
    total_checked = 0

    for _, row in df_pred.iterrows():
        ticker = row['hisse']
        target_price = row['ai_tahmin_fiyat']
        # Tahmin anındaki fiyat (Veritabanında 'guncel_fiyat' olarak kayıtlı ama o geçmişteki fiyat)
        # Bize karşılaştırma için hedef fiyat lazım.
        
        signal = row['sinyal']

        current_price = get_current_price(ticker)
        
        if current_price is None:
            print(f"{ticker:<10} {signal:<10} {target_price:<18.2f} {'---':<15} {'---':<15} ❓ Veri Yok")
            continue

        # Sapma Hesabı: Hedef - Güncel arasındaki fark
        # Eğer hedef 110 ise ve güncel 109 ise başarı yüksektir.
        # Eğer hedef 110 iken güncel 100 ise sapma yüksektir.
        
        diff_pct = ((current_price - target_price) / target_price) * 100
        abs_diff = abs(diff_pct)
        
        total_diff += abs_diff
        total_checked += 1

        # Renklendirme
        # %1 altı sapma: Mükemmel
        # %3 altı sapma: Başarılı
        if abs_diff < 1.0:
            color = Colors.CYAN
            status = "🎯 NOKTA ATIŞI"
            match_count += 1
        elif abs_diff < 3.0:
            color = Colors.GREEN
            status = "✅ BAŞARILI"
            match_count += 1
        elif abs_diff < 5.0:
            color = Colors.YELLOW
            status = "⚠️ YAKLAŞTI"
        else:
            color = Colors.RED
            status = "❌ SAPMA"

        print(f"{color}{ticker:<10} {signal:<10} {target_price:<18.2f} {current_price:<15.2f} %{diff_pct:<15.2f} {status}{Colors.RESET}")

    if total_checked > 0:
        avg_diff = total_diff / total_checked
        success_rate = (match_count / total_checked) * 100
        
        print("-" * 90)
        print(f"\n{Colors.BOLD}--- SONUÇ RAPORU ---{Colors.RESET}")
        print(f"Toplam İncelenen: {total_checked}")
        print(f"Ortalama Sapma : %{avg_diff:.2f} (Sıfıra ne kadar yakınsa o kadar iyi)")
        print(f"İsabet Oranı (<%3): {Colors.GREEN if success_rate > 50 else Colors.YELLOW}%{success_rate:.1f}{Colors.RESET}")

if __name__ == "__main__":
    main()
