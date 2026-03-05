import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.sentiment_analyzer import SentimentAnalyzer
import torch

# Test için özel debug
text = "BIMAS temettü dağıtacak"

# BERTurk modelini yükle
model, tokenizer, device = SentimentAnalyzer.get_model()

# Tokenize
inputs = tokenizer(text.lower(), return_tensors="pt", truncation=True, max_length=512, padding=True)
inputs = {k: v.to(device) for k, v in inputs.items()}

# BERTurk tahmini
with torch.no_grad():
    outputs = model(**inputs)
    logits = outputs.logits
    probs = torch.softmax(logits, dim=1).cpu().numpy()[0]

negative_prob = probs[0]
positive_prob = probs[1]
berturk_score = positive_prob - negative_prob

# Keyword skorları
text_lower = text.lower()

positive_keywords = ['temettü', 'kâr payı', 'kar payı', 'dağıt']
negative_keywords = []

positive_count = sum(1 for kw in positive_keywords if kw in text_lower)
negative_count = sum(1 for kw in negative_keywords if kw in text_lower)

if positive_count + negative_count > 0:
    keyword_score = (positive_count - negative_count) / (positive_count + negative_count)
else:
    keyword_score = 0.0

# Ensemble
weights = {'berturk': 0.45, 'keyword': 0.45, 'numeric': 0.10}
final_score = berturk_score * weights['berturk'] + keyword_score * weights['keyword']

print("\n=== TEMETTÜ DEBUG ===\n")
print(f"Metin: {text}")
print(f"\nBERTurk:")
print(f"  Negative prob: {negative_prob:.3f}")
print(f"  Positive prob: {positive_prob:.3f}")
print(f"  BERTurk score: {berturk_score:.3f}")
print(f"\nKeywords:")
print(f"  Positive count: {positive_count}")
print(f"  Negative count: {negative_count}")
print(f"  Keyword score: {keyword_score:.3f}")
print(f"\nWeighted Ensemble:")
print(f"  BERTurk contribution: {berturk_score * weights['berturk']:.3f} (45%)")
print(f"  Keyword contribution: {keyword_score * weights['keyword']:.3f} (45%)")
print(f"  Final score: {final_score:.3f}")
print()
