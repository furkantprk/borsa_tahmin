"""
BERTurk Sentiment Analizi Test Script
Kullanıcı verilerini kullanmadan temel fonksiyonaliteyi test eder.
"""

import sys
import os

# Proje kök dizinini path'e ekle
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer

def test_text_analysis():
    """BERTurk metin analizi testi (haber çekmeden)"""
    print("=" * 60)
    print("BERTurk Sentiment Analizi - Metin Testi")
    print("=" * 60)
    
    test_cases = [
        ("Şirket rekor kâr açıkladı", "Pozitif"),
        ("Hisse fiyatları düştü, yatırımcılar endişeli", "Negatif"),
        ("Şirket yeni fabrika açtı", "Pozitif"),
        ("Büyük zarar açıklandı", "Negatif"),
        ("Şirket bugün yeni bir duyuru yaptı", "Nötr")
    ]
    
    print("\n[TEST] Test Metinleri:\n")
    
    for i, (text, expected) in enumerate(test_cases, 1):
        try:
            score = SentimentAnalyzer.analyze_text(text)
            
            # Skor yorumu
            if score > 0.3:
                sentiment = "POZITIF"
            elif score < -0.3:
                sentiment = "NEGATIF"
            else:
                sentiment = "NOTR"
            
            print(f"{i}. Metin: \"{text}\"")
            print(f"   Beklenen: {expected}")
            print(f"   Sonuç: {sentiment} (Skor: {score:.3f})")
            print()
            
        except Exception as e:
            print(f"{i}. Metin: \"{text}\"")
            print(f"   [ERROR]: {e}")
            print()

def test_company_name_mapping():
    """Hisse kodu -> Şirket adı eşleştirme testi"""
    print("=" * 60)
    print("Şirket Adı Eşleştirme Testi")
    print("=" * 60)
    
    test_tickers = [
        "THYAO.IS",
        "GARAN.IS",
        "AKBNK.IS",
        "BIREY.IS"  # Tanımsız bir kod
    ]
    
    print("\n[MAPPING] Hisse Kodlari -> Sirket Adlari:\n")
    
    for ticker in test_tickers:
        company_name = SentimentAnalyzer.get_company_name(ticker)
        print(f"  {ticker} - {company_name}")

if __name__ == "__main__":
    print("\n[START] BERTurk Sentiment Analizi Test Basliyor...\n")
    
    try:
        # Test 1: Metin Analizi
        test_text_analysis()
        
        # Test 2: Şirket Adı Eşleştirme
        test_company_name_mapping()
        
        print("\n[OK] Testler tamamlandi!")
        
    except Exception as e:
        print(f"\n[ERROR] Test sirasinda hata olustu: {e}")
        import traceback
        traceback.print_exc()
