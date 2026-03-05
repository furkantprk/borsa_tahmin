import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer

# Test başlıkları (çeşitli senaryolar)
test_cases = [
    # Basit pozitif/negatif
    ("AHGAZ hisseleri yükselişte", "Pozitif - keyword"),
    ("AHGAZ'da zarar açıklaması", "Negatif - keyword"),
    
    # Sayısal değerler
    ("THYAO hisseleri %5 arttı", "Pozitif - numeric + keyword"),
    ("GARAN %3.5 düştü", "Negatif - numeric + keyword"),
    ("Hisseler yüzde 10 yükseldi", "Pozitif - numeric + keyword"),
    
    # Karmaşık cümleler
    ("AHGAZ için devre kesici tetiklendi, işlemler askıya alındı", "Negatif - strong keywords"),
    ("THYAO'nun karı %15 arttı, rekor kırdı", "Çok Pozitif - numeric + keywords"),
    ("BIMAS'ta satış baskısı, %2 düşüş yaşandı", "Negatif - numeric + keywords"),
    
    # Nötr/belirsiz
    ("ARCLK için yeni yatırım açıklandı", "Nötr - belirsiz"),
    ("FROTO yönetim kurulu toplandı", "Nötr - bilgi"),
]

print("\n=== WEIGHTED ENSEMBLE SENTIMENT TEST ===\n")
print("Ağırlıklar: BERTurk 60%, Keywords 30%, Numeric 10%\n")

for headline, expected in test_cases:
    score = SentimentAnalyzer.analyze_text(headline)
    
    if score > 0.3:
        sentiment = "POZITIF"
        symbol = "[+]"
    elif score < -0.3:
        sentiment = "NEGATIF"
        symbol = "[-]"
    else:
        sentiment = "NOTR"
        symbol = "[=]"
    
    print(f"{symbol} {headline}")
    print(f"   Skor: {score:.3f} - {sentiment}")
    print(f"   Beklenen: {expected}")
    print()
