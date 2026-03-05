import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer

# Türkiye piyasası jargon testi
test_cases = [
    # Yeni pozitif jargon
    ("THYAO bedelsiz sermaye artırımı yapacak", "Pozitif - bedelsiz"),
    ("Aracı kurum hedef fiyatı revize etti", "Pozitif - revize"),
    ("GARAN'a para girişi başladı", "Pozitif - para girişi"),
    ("Piyasada alıcılı seyir var", "Pozitif - alıcılı"),
    ("BIMAS halka arz hazırlığında", "Pozitif - halka arz"),
    ("Hisseye teyit geldi", "Pozitif - teyit"),
    
    # Yeni negatif jargon
    ("Hisseden para çıkışı sürüyor", "Negatif - para çıkışı"),
    ("THYAO bedelli sermaye artırımı", "Negatif - bedelli"),
    ("Hisseye brüt takas geldi", "Negatif - brüt takas"),
    ("FROTO gözaltı pazarına alındı", "Negatif - gözaltı"),
    ("Satıcılı seyir devam ediyor", "Negatif - satıcılı"),
    ("Şirkette bilanço makyajı iddiası", "Negatif - makyaj"),
]

print("\n=== TÜRKİYE PİYASASI JARGON TESTİ ===\n")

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
