import os

# TensorFlow uyarılarını temizle
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
import logging
logging.getLogger('tensorflow').setLevel(logging.ERROR)

class ModelFactory:
    @staticmethod
    def _import_tf():
        """Lazy import helper for TensorFlow"""
        import tensorflow as tf
        from tensorflow.keras.models import Sequential
        from tensorflow.keras.layers import LSTM, Dense, Dropout, Bidirectional, BatchNormalization, Input
        from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
        
        try:
            tf.get_logger().setLevel('ERROR')
            tf.autograph.set_verbosity(0)
        except:
            pass
            
        return tf, Sequential, LSTM, Dense, Dropout, Bidirectional, BatchNormalization, Input, EarlyStopping, ReduceLROnPlateau

    @staticmethod
    def get_callbacks():
        """Early Stopping ve ReduceLR callback'lerini döndürür"""
        tf, Sequential, LSTM, Dense, Dropout, Bidirectional, BatchNormalization, Input, EarlyStopping, ReduceLROnPlateau = ModelFactory._import_tf()
        return [
            EarlyStopping(
                monitor='loss',        
                patience=5,            
                restore_best_weights=True
            ),
            ReduceLROnPlateau(
                monitor='loss', 
                factor=0.2, 
                patience=2, 
                min_lr=0.0001
            )
        ]

    @staticmethod
    def create_lstm_model(input_shape):
        tf, Sequential, LSTM, Dense, Dropout, Bidirectional, BatchNormalization, Input, _, _ = ModelFactory._import_tf()
        
        model = Sequential()
        model.add(Input(shape=input_shape))
        # Çift Yönlü LSTM (Bidirectional) - Geçmiş ve Gelecek bağlamını öğrenir
        model.add(Bidirectional(LSTM(100, return_sequences=True)))
        model.add(Dropout(0.2))
        model.add(BatchNormalization()) # Stabilizasyon için
        
        model.add(Bidirectional(LSTM(50, return_sequences=False)))
        model.add(Dropout(0.2))
        
        model.add(Dense(32, activation='relu'))
        model.add(Dense(16, activation='relu'))
        model.add(Dense(1)) # Lineer çıkış (Fiyat tahmini)
        
        # Huber Loss: Küçük hatalar için MSE (Karesel), büyük hatalar için MAE (Lineer) gibi davranır.
        # Bu sayede outlier'lara karşı dirençli olurken, küçük değişimleri de öğrenir.
        huber_loss = tf.keras.losses.Huber(delta=1.0)
        model.compile(optimizer='adam', loss=huber_loss)
        return model

    @staticmethod
    def train_online(model, X, y, epochs=5):
        """
        Mevcut modeli yeni veri ile 'hatırlatma' eğitimi yapar (Fine-Tuning).
        Optimizer state korunur çünkü model yeniden derlenmez (mevcut model gelir).
        """
        from config import BATCH_SIZE
        callbacks = ModelFactory.get_callbacks()
        
        # Verbose=0 (Sessiz)
        model.fit(X, y, batch_size=BATCH_SIZE, epochs=epochs, verbose=0, callbacks=callbacks)
        return model

    @staticmethod
    def predict_step(model, scaled_data, lookback_days, n_iter=30):
        """
        Eğitilmiş model ile tek bir adım (son gün) için belirsizlik tahmini yapar.
        State korunduğu için model dışarıdan gelir.
        """
        import numpy as np
        
        # Son girdiler (Learning Context)
        num_features = scaled_data.shape[1]
        son_girdiler = scaled_data[-lookback_days:].reshape(1, lookback_days, num_features)
        son_girdiler = son_girdiler.astype(np.float32)
        
        # Monte Carlo Dropout
        preds_return = []
        for _ in range(n_iter):
            p = model(son_girdiler, training=True) # Training=True: Dropout açık
            preds_return.append(float(p[0,0]))
            
        return np.array(preds_return)

    @staticmethod
    def predict_price_with_uncertainty(df, horizon, n_iter=30, epochs=None):
        """
        [DEPRECATED for Reliability Check] Tekil tahminler için kullanılabilir.
        Eski uyumluluk için bırakıldı. Sıfırdan model eğitir.
        """
        import numpy as np
        from src.data_loader import DataManager
        from config import LOOKBACK_DAYS, EPOCHS as CONFIG_EPOCHS, BATCH_SIZE
        
        training_epochs = epochs if epochs is not None else CONFIG_EPOCHS
        
        data_manager = DataManager(lookback_days=LOOKBACK_DAYS)
        X, y, df_model, scaled_data = data_manager.veri_hazirla_lstm(df, horizon)
        
        if X is None:
            return 0, 0, 0, 0, 0

        # Model Oluşturma
        model = ModelFactory.create_lstm_model((X.shape[1], X.shape[2]))
        callbacks = ModelFactory.get_callbacks()
        
        # Eğit
        model.fit(X, y, batch_size=BATCH_SIZE, epochs=training_epochs, verbose=0, callbacks=callbacks)
        
        # Tahmin (Yeni fonksiyonu kullanır)
        preds_return = ModelFactory.predict_step(model, scaled_data, LOOKBACK_DAYS, n_iter)
        
        # İstatistikler ve Fiyat Dönüşümü
        mean_return_pct = np.mean(preds_return)
        std_return_pct = np.std(preds_return)
        
        lower_return_pct = mean_return_pct - (1.96 * std_return_pct)
        upper_return_pct = mean_return_pct + (1.96 * std_return_pct)
        
        last_real_price = df['Close'].iloc[-1]
        
        predicted_price = last_real_price * (1 + (mean_return_pct / 100.0))
        min_price = last_real_price * (1 + (lower_return_pct / 100.0))
        max_price = last_real_price * (1 + (upper_return_pct / 100.0))
        
        uncertainty_penalty = (std_return_pct) * 10 
        ai_confidence = max(0, min(100, 100 - uncertainty_penalty))
        
        return last_real_price, predicted_price, min_price, max_price, ai_confidence
