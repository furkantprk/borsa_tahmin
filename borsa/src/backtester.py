
import sys
import os
import pandas as pd
import numpy as np
from datetime import timedelta

# Ensure src is in path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_loader import DataManager
from src.model import ModelFactory
from config import LOOKBACK_DAYS

class Backtester:
    def __init__(self):
        self.data_manager = DataManager(lookback_days=LOOKBACK_DAYS)
        self.model_factory = ModelFactory()
        
    def calculate_reliability(self, ticker, horizon, periods=5):
        """
        Geçmişe dönük 'periods' kadar test yapar.
        horizon: 1 (Günlük), 5 (Haftalık), 22 (Aylık)
        
        Returns:
            score (0.0 - 1.0): Başarı puanı
            details (list): Test detayları
        """
        try:
            # ... (Veri indirme kısmı aynı) ...
            
            df_full = self.data_manager.veri_getir_ve_islet(ticker, macro_data=None)
            
            # Gerekli minimum veri
            if df_full is None or len(df_full) < LOOKBACK_DAYS + horizon + periods + 50:
                print(f"UYARI {ticker}: Yetersiz veri.")
                return 0.50, []
                
            results = []
            
            # --- ZAMAN DİZİSİNİ HAZIRLA (ESKİDEN YENİYE) ---
            # Amacımız: Modeli geçmişten başlatıp bugüne doğru eğiterek (online learning) getirmek.
            
            step = horizon 
            last_idx = len(df_full) - 1
            # Test edilecek EN SON gün (Bugüne en yakın)
            end_test_idx = last_idx - horizon 
            
            indices_to_test = []
            for i in range(periods):
                idx = end_test_idx - (i * step)
                if idx > LOOKBACK_DAYS + 50: 
                    indices_to_test.append(idx)
            
            # Kronolojik Sıralama: En eski tarih ilk sırada olmalı
            indices_to_test.sort()
            
            if not indices_to_test:
                return 0.50, []

            # --- MODEL VE SCALER BAŞLATMA ---
            model = None
            is_scaler_fitted = False
            
            import tensorflow as tf
            
            for i, cut_idx in enumerate(indices_to_test):
                # cut_idx: Tahmin yapılacak an (O günkü kapanış)
                # target_idx: Hedeflenen gelecek an
                target_idx = cut_idx + horizon
                
                # Veri Hazırlığı
                train_df = df_full.iloc[:cut_idx+1].copy()
                
                # Model verisini hazırla
                # İlk adımda scaler fit et, sonraki adımlarda sadece transform et
                data_manager_local = DataManager(lookback_days=LOOKBACK_DAYS)
                if i == 0:
                    # İlk tur: Scaler'ı eğit
                    data_manager_local.scaler = self.data_manager.scaler # Mevcut instance'ı kullanabiliriz
                    X, y, _, scaled_data = data_manager_local.veri_hazirla_lstm(train_df, horizon, fit_scaler=True)
                    # Scaler state'ini sakla (self.data_manager üzerinden gidiyor zaten)
                    self.data_manager.scaler = data_manager_local.scaler 
                else:
                    # Sonraki turlar: Scaler'ı tekrar fit ETME, sadece kullan
                    # (Böylece veri seti kayması/data leakage olmaz)
                    data_manager_local.scaler = self.data_manager.scaler
                    X, y, _, scaled_data = data_manager_local.veri_hazirla_lstm(train_df, horizon, fit_scaler=False)

                if X is None: continue

                # --- MODEL EĞİTİMİ / GÜNCELLEME ---
                if model is None:
                    # 1. İlk Kez Model Oluştur (FULL EĞİTİM)
                    # Input Shape: (Timesteps, Features)
                    input_shape = (X.shape[1], X.shape[2])
                    model = self.model_factory.create_lstm_model(input_shape)
                    
                    # İlk eğitim uzun sürer (Trendi öğrensin)
                    # epochs=75 (Config'den veya sabit)
                    from config import BATCH_SIZE
                    callbacks = self.model_factory.get_callbacks()
                    model.fit(X, y, batch_size=BATCH_SIZE, epochs=75, verbose=0, callbacks=callbacks)
                else:
                    # 2. Mevcut Modeli Güncelle (ONLINE LEARNING)
                    # Sadece son eklenen verileri veya tüm veriyi kısa süre göster
                    # epochs=5 (Az eğitim yeterli, çünkü zaten biliyor)
                    model = self.model_factory.train_online(model, X, y, epochs=5)
                
                # --- TAHMİN (TEST) ---
                current_price = df_full['Close'].iloc[cut_idx]
                future_real_price = df_full['Close'].iloc[target_idx]
                
                # Gerçek Getiri
                real_return_pct = ((future_real_price - current_price) / current_price) * 100
                
                # Tahmin
                try:
                    preds_return = self.model_factory.predict_step(model, scaled_data, LOOKBACK_DAYS, n_iter=5)
                    mean_pred_pct = np.mean(preds_return)
                    
                    # Başarı Kontrolü
                    is_correct_direction = (mean_pred_pct * real_return_pct) > 0
                    error_margin = abs(mean_pred_pct - real_return_pct)
                    
                    tolerance = 1.0 if horizon == 1 else (2.5 if horizon == 5 else 5.0)
                    
                    # Yön Tespiti (Loglama İçin)
                    pred_direction = "Y" if mean_pred_pct > 0 else "D"
                    if abs(mean_pred_pct) < 0.1: pred_direction = "N" # Nötr
                    
                    # Başarı Durumu
                    if is_correct_direction:
                        results.append(f"{pred_direction}+") # Yön Doğru (Örn: Y+)
                    elif error_margin < tolerance:
                        results.append(f"({pred_direction})") # Yön Yanlış ama Toleransla Kurtardı (Örn: (Y))
                    else:
                        results.append(f"{pred_direction}-") # Başarısız (Örn: Y-)
                        
                except Exception as e:
                    print(f"HATA Tahmin {ticker}: {e}")
                    results.append("ERR")
            
            # Döngü bitti, temizlik
            import gc
            tf.keras.backend.clear_session()
            del model
            gc.collect()

            if not results:
                return 0.50, []
            
            # Skor Hesabı: İçinde '+' veya '(' veya 'N' geçenler başarılıdır.
            # (Nötr durumu şu an kodda yok ama eklersek diye)
            success_count = sum(1 for r in results if '+' in r or '(' in r)
            score = success_count / len(results)
            
            # Detaylı sonuçları döndür
            return round(score, 2), results
            
        except Exception as e:
            print(f"GENEL HATA {ticker}: {e}")
            import traceback
            traceback.print_exc()
            return 0.50, []

if __name__ == "__main__":
    # Test
    bt = Backtester()
    score, res = bt.calculate_reliability("GARAN", 1, 5)
    print(f"GARAN Günlük Skor (Son 5): {score} -> {res}")
