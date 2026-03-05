
import time
from gnews import GNews
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

class SentimentAnalyzer:
    """
    BERTurk tabanlı Türkçe sentiment analiz sistemi.
    Google News üzerinden Investing.com Türkiye haberlerini çeker ve analiz eder.
    """
    _model = None
    _tokenizer = None
    _device = None

    @classmethod
    def get_model(cls):
        """BERTurk modelini lazy loading ile yükler (singleton pattern)"""
        if cls._model is None:
            print("BERTurk sentiment modeli yükleniyor...")
            model_name = "savasy/bert-base-turkish-sentiment-cased"
            
            cls._tokenizer = AutoTokenizer.from_pretrained(model_name)
            cls._model = AutoModelForSequenceClassification.from_pretrained(model_name)
            
            # GPU varsa kullan
            cls._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            cls._model.to(cls._device)
            cls._model.eval()
            
            print(f"[OK] BERTurk modeli yuklendi (Device: {cls._device})")
        
        return cls._model, cls._tokenizer, cls._device

    @staticmethod
    def analyze_text(text):
        """
        Tek bir metin için BERTurk sentiment analizi yapar.
        
        Returns:
            float: -1.0 (Çok Negatif) ile +1.0 (Çok Pozitif) arası skor
        """
        model, tokenizer, device = SentimentAnalyzer.get_model()
        
        # Metni tokenize et
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512, padding=True)
        inputs = {k: v.to(device) for k, v in inputs.items()}
        
        # Tahmin yap
        with torch.no_grad():
            outputs = model(**inputs)
            logits = outputs.logits
            probs = torch.softmax(logits, dim=1).cpu().numpy()[0]
        
        # BERTurk bu modelde 2 sınıf döndürür: [negatif, pozitif]
        negative_prob = probs[0]
        positive_prob = probs[1]
        
        # === 1. BERTurk Base Score ===
        berturk_score = positive_prob - negative_prob
        
        # === 2. Keyword Polarity Score ===
        text_lower = text.lower()
        
        # Pozitif finans terimleri
        positive_keywords = [
            # Fiyat hareketi
            'yükseliş', 'yükseldi', 'yükselişte', 'arttı', 'artış',
            'sıçrama', 'ralli', 'toparlanma', 'canlanma',
            
            # Finansal performans
            'kazanç', 'kâr', 'kar', 'gelir', 'karlılık', 'büyüme',
            'rekor', 'temettü', 'kâr payı', 'kar payı', 'değer artışı',
            
            # Genel pozitif
            'güçlü', 'olumlu', 'pozitif', 'başarı', 'avantaj',
            'atılım', 'yenilik', 'lider', 'güven', 'ödeme', 'ilan',
            
            # Türkiye piyasası jargonu
            'bedelsiz', 'revize', 'para girişi', 'risk iştahı',
            'normalleşme', 'teyit', 'konsensus', 'alıcılı',
            'tepki alım', 'iskonto', 'teşvik', 'halka arz',
            'pozitif ayrışma', 'çed olumlu', 'tescil',
            'faaliyet raporu', 'nakit temettü', 'turnaround',
            'favök', 'iş ilişkisi',
            
            # Phrase patterns (BERTurk'ün hata yaptığı durumlar için override)
            'hisse yükselişte', 'hisseler yükselişte', 'hisseleri yükselişte',
            'hisse yükseldi', 'hisseler yükseldi',
            
            # Compound keywords (özel finans durumları)
            'temettü dağıt', 'kar payı dağıt', 'kâr payı dağıt'
        ]
        
        # Negatif finans terimleri
        negative_keywords = [
            # Fiyat hareketi
            'düşüş', 'düştü', 'azaldı', 'gerileme', 'çöküş',
            
            # İşlem durumu
            'devre kesici', 'askıya alındı', 'durduruldu', 'iptal',
            
            # Finansal sorunlar
            'zarar', 'kayıp', 'borç', 'iflas', 'temerrüt',
            
            # Ekonomik problemler
            'kriz', 'buhran', 'durgunluk', 'enflasyon', 'işsizlik',
            
            # Genel negatif
            'zayıf', 'olumsuz', 'negatif', 'risk', 'korku',
            'soruşturma', 'ceza', 'skandal', 'manipülasyon',
            'uyarı', 'yaptırım', 'stres',
            
            # Türkiye piyasası jargonu
            'para çıkışı', 'kar satışı', 'satıcılı', 'testere',
            'sığ', 'kaldıraç', 'gri liste', 'cds', 'yatay',
            'bedelli', 'brüt takas', 'gözaltı', 'kot dışı', 'vbts',
            'makyaj', 'faaliyet zararı', 'döviz açığı', 'tahsisli',
            'eksi rezerv', 'döviz pozisyonu'
        ]
        
        positive_count = sum(1 for kw in positive_keywords if kw in text_lower)
        negative_count = sum(1 for kw in negative_keywords if kw in text_lower)
        
        # Keyword polarity: -1.0 to +1.0
        if positive_count + negative_count > 0:
            keyword_score = (positive_count - negative_count) / (positive_count + negative_count)
        else:
            keyword_score = 0.0
        
        # === 3. Numeric Direction Score ===
        import re
        
        # Sayısal değişimleri yakala: "%5 arttı", "5% arttı", "yüzde 10 yükseldi"
        # İki farklı pattern: prefix (%, yüzde) ve postfix (sayı%)
        numeric_patterns = [
            r'(%|yüzde)\s*(\d+(?:[.,]\d+)?)',  # "%5" veya "yüzde 5"
            r'(\d+(?:[.,]\d+)?)\s*%',           # "5%"
        ]
        
        # Yön kelimeleri
        direction_patterns = [
            r'(arttı|artt|yükseldi|yüksel|büyüdü)',  # Pozitif
            r'(düştü|düş|azaldı|azal|geriledi)'       # Negatif
        ]
        
        numeric_score = 0.0
        
        # Önce sayıları bul
        numbers = []
        for pattern in numeric_patterns:
            matches = re.findall(pattern, text_lower)
            for match in matches:
                # match tuple olabilir, sayıyı çıkar
                num_str = match[1] if isinstance(match, tuple) and len(match) > 1 else match
                if num_str and num_str.replace(',', '').replace('.', '').isdigit():
                    numbers.append(float(num_str.replace(',', '.')))
        
        # Yön bul
        positive_direction = re.search(direction_patterns[0], text_lower) is not None
        negative_direction = re.search(direction_patterns[1], text_lower) is not None
        
        # Eğer hem sayı hem yön varsa skor hesapla
        if numbers and (positive_direction or negative_direction):
            avg_value = sum(numbers) / len(numbers)
            
            if positive_direction:
                numeric_score = min(avg_value / 10.0, 1.0)  # Max 1.0
            elif negative_direction:
                numeric_score = -min(avg_value / 10.0, 1.0)  # Max -1.0
        
        # === 4. Weighted Ensemble ===
        # Final ağırlık optimizasyonu: 92+ keyword ile keyword dominant
        total_keywords = positive_count + negative_count
        
        if total_keywords >= 2:
            # Çoklu keyword → Keyword çok dominant
            weights = {
                'berturk': 0.25,  # BERTurk minimize edildi
                'keyword': 0.65,  # Keyword dominant
                'numeric': 0.10
            }
        else:
            # Tek keyword → Keyword hala güçlü
            weights = {
                'berturk': 0.35,  # BERTurk azaltıldı
                'keyword': 0.55,  # Keyword artırıldı
                'numeric': 0.10
            }
        
        final_score = (
            berturk_score * weights['berturk'] +
            keyword_score * weights['keyword'] +
            numeric_score * weights['numeric']
        )
        
        return final_score

    @staticmethod
    def get_company_name(ticker):
        """
        Hisse kodundan şirket ismini çıkarır (Google News araması için)
        .IS uzantısını kaldırır ve bilinen kısaltmaları genişletir.
        """
        # .IS uzantısını kaldır
        base_ticker = ticker.replace('.IS', '')
        
        # Bilinen şirket isimleri (daha iyi haber filtreleme için)
        company_names = {
            'THYAO': 'Türk Hava Yolları',
            'GARAN': 'Garanti Bankası',
            'AKBNK': 'Akbank',
            'ISCTR': 'İş Bankası',
            'EREGL': 'Ereğli Demir Çelik',
            'TUPRS': 'Tüpraş',
            'ASELS': 'Aselsan',
            'KCHOL': 'Koç Holding',
            'SAHOL': 'Sabancı Holding',
            'VAKBN': 'Vakıfbank',
            'HALKB': 'Halkbank',
            'TCELL': 'Turkcell',
            'PETKM': 'Petkim',
            'BIMAS': 'BİM',
            'MGROS': 'Migros',
            'ARCLK': 'Arçelik',
            'TTKOM': 'Türk Telekom',
            'SISE': 'Şişe Cam',
            'FROTO': 'Ford Otosan',
            'TOASO': 'Tofaş'
        }
        
        return company_names.get(base_ticker, base_ticker)

    @staticmethod
    def get_sentiment_score(ticker):
        """
        Verilen hisse için Google News'den Türkçe haberleri çeker ve BERTurk ile analiz eder.
        
        Args:
            ticker: Hisse kodu (örn: THYAO.IS)
            
        Returns:
            float: -1.0 (Çok Negatif) ile +1.0 (Çok Pozitif) arası sentiment skoru
                   Haber yoksa veya hata olursa 0.0 döner.
        """
        try:
            company_name = SentimentAnalyzer.get_company_name(ticker)
            
            # Google News istemcisi (Türkiye, Türkçe, Son 24 saat)
            google_news = GNews(
                language='tr',
                country='TR',
                period='1d',  # Son 24 saat
                max_results=10
            )
            
            # Haber ara (Şirket adı + borsa/hisse kelimeleri)
            search_query = f"{company_name} borsa hisse"
            news_items = google_news.get_news(search_query)
            
            if not news_items:
                print(f"BİLGİ {ticker}: Haber bulunamadı. Sentiment Nötr (0.0).")
                return 0.0
            
            # Güvenilir finans haber kaynakları
            trusted_sources = [
                'investing.com',
                'bloomberght.com',
                'aa.com.tr',
                'dunya.com',
                'ekonomim.com'
            ]
            
            # Başlıkları topla (Sadece güvenilir kaynaklardan)
            headlines = []
            for item in news_items:
                publisher_url = item.get('publisher', {}).get('href', '') if isinstance(item.get('publisher'), dict) else ''
                
                # Güvenilir kaynaklardan birinden mi?
                is_trusted = any(source in publisher_url.lower() for source in trusted_sources)
                
                if is_trusted and 'title' in item:
                    headlines.append(item['title'])
            
            if not headlines:
                print(f"BİLGİ {ticker}: Güvenilir kaynaklardan haber bulunamadı. Sentiment Nötr (0.0).")
                return 0.0
            
            # Benzer başlıkları tespit et ve ağırlıklandır
            def calculate_similarity(text1, text2):
                """İki metin arasındaki kelime benzerliğini hesaplar (0-1 arası)"""
                words1 = set(text1.lower().split())
                words2 = set(text2.lower().split())
                
                if not words1 or not words2:
                    return 0.0
                
                intersection = words1.intersection(words2)
                union = words1.union(words2)
                
                return len(intersection) / len(union)
            
            # Her başlık için BERTurk sentiment analizi (ağırlıklı)
            weighted_score = 0.0
            total_weight = 0.0
            processed_headlines = []
            
            for i, headline in enumerate(headlines):
                try:
                    score = SentimentAnalyzer.analyze_text(headline)
                    
                    # Benzerlik kontrolü: Daha önce işlenmiş başlıklarla karşılaştır
                    weight = 1.0
                    for prev_headline in processed_headlines:
                        similarity = calculate_similarity(headline, prev_headline)
                        if similarity > 0.7:  # %70+ benzer
                            weight = 0.3  # Duplicate haberler düşük ağırlık
                            break
                    
                    weighted_score += score * weight
                    total_weight += weight
                    processed_headlines.append(headline)
                    
                except Exception as e:
                    print(f"UYARI {ticker}: Başlık analiz hatası: {e}")
                    continue
            
            
            if total_weight == 0:
                return 0.0
            
            average_score = weighted_score / total_weight
            unique_count = len(processed_headlines)
            duplicate_count = len(headlines) - unique_count
            
            if duplicate_count > 0:
                print(f"SENTIMENT {ticker}: {unique_count} unique + {duplicate_count} benzer haber. Ağırlıklı BERTurk Skoru: {average_score:.2f}")
            else:
                print(f"SENTIMENT {ticker}: {unique_count} haber analiz edildi. BERTurk Skoru: {average_score:.2f}")
            
            return average_score
            
        except Exception as e:
            print(f"UYARI Sentiment Analizi Hatası ({ticker}): {e}")
            return 0.0

if __name__ == "__main__":
    # Test
    ticker = "THYAO.IS"
    score = SentimentAnalyzer.get_sentiment_score(ticker)
    print(f"{ticker} Sentiment Score: {score}")
