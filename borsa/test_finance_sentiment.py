import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer

# Test başlıkları
test_headlines = [
    "AHGAZ için devre kesici tetiklendi, işlemler askıya alındı",
    "AHGAZ hisseleri yükselişte",
    "AHGAZ için yeni yatırım açıklandı",
    "AHGAZ'da zarar açıklaması",
    "AHGAZ'ın karı arttı"
]

print("\n=== BERTurk Sentiment Test (Finans Başlıkları) ===\n")

for headline in test_headlines:
    score = SentimentAnalyzer.analyze_text(headline)
    
    if score > 0.3:
        sentiment = "POZITIF"
    elif score < -0.3:
        sentiment = "NEGATIF"
    else:
        sentiment = "NOTR"
    
    print(f"Başlık: {headline}")
    print(f"Skor: {score:.3f} - {sentiment}")
    print()
