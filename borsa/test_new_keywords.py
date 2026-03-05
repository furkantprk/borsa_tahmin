import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer

# Test başlıkları - YENİ KEYWORD'LERİ TEST EDELIM
test_cases = [
    # Yeni pozitif keywords
    ("THYAO'da ralli basladi", "Pozitif - 'ralli' keyword"),
    ("GARAN'da toparlanma sinyali", "Pozitif - 'toparlanma' keyword"),
    ("BIMAS temettü dağıtacak", "Pozitif - 'temettü' keyword"),
    ("Hisseler sıçrama yaptı", "Pozitif - 'sıçrama' keyword"),
    ("ARCLK'da canlanma var", "Pozitif - 'canlanma' keyword"),
    
    # Yeni negatif keywords
    ("Piyasada buhran riski", "Negatif - 'buhran' keyword"),
    ("Enflasyon endisesi artti", "Negatif - 'enflasyon' keyword"),
    ("THYAO'ya manipülasyon iddiasi", "Negatif - 'manipülasyon' keyword"),
    ("GARAN'a yaptırım gelebilir", "Negatif - 'yaptırım' keyword"),
    ("Ekonomide durgunluk sinyalleri", "Negatif - 'durgunluk' keyword"),
    ("Hisselerde çöküs yasandi", "Negatif - 'çöküs' keyword"),
    
    # Eski keywords (referans)
    ("AHGAZ hisseleri yükseliste", "Pozitif - eski keyword"),
    ("FROTO'da zarar açiklamasi", "Negatif - eski keyword"),
]

print("\n=== YENİ KEYWORD TESTİ ===\n")
print("Toplam 54 keyword ile test ediliyor...\n")

for headline, expected in test_cases:
    score = SentimentAnalyzer.analyze_text(headline)
    
    if score > 0.2:
        sentiment = "POZITIF"
        symbol = "[+]"
    elif score < -0.2:
        sentiment = "NEGATIF"
        symbol = "[-]"
    else:
        sentiment = "NOTR"
        symbol = "[=]"
    
    print(f"{symbol} {headline}")
    print(f"   Skor: {score:.3f} - {sentiment}")
    print(f"   Beklenen: {expected}")
    print()
