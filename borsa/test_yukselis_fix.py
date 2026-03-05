import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer

# Yükselişte durumu için özel test
test_cases = [
    ("AHGAZ hisseleri yükselişte", "Pozitif - phrase pattern"),
    ("THYAO hisse yükselişte", "Pozitif - phrase pattern"),
    ("Hisseler yükselişte devam ediyor", "Pozitif - phrase pattern"),
    ("GARAN hisse yükseldi", "Pozitif - phrase pattern"),
]

print("\n=== YÜKSELİŞTE PHRASE PATTERN TESTİ ===\n")
print("Yeni ağırlıklar: Tek 55%/35%, Çoklu 65%/25%\n")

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
