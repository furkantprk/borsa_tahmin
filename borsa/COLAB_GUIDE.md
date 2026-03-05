# 🚀 Google Colab Kurulum ve GPU Çalıştırma Rehberi

Projeyi Google Colab'da **GPU (Ekran Kartı)** gücüyle çok daha hızlı çalıştırmak için aşağıdaki adımları izleyin.

## 1. Hazırlık (Bilgisayarınızda)
1.  Masaüstünüzdeki `borsa` klasörüne sağ tıklayın ve **"Arşive Ekle"** veya **"Gönder > Sıkıştırılmış Klasör"** diyerek **`borsa.zip`** dosyasını oluşturun.

## 2. Google Drive'a Yükleme
1.  [Google Drive](https://drive.google.com/) hesabınızı açın.
2.  Ana dizine bir klasör açın (örneğin `YapayZekaBorsa`) ve **`borsa.zip`** dosyasını buraya yükleyin.

## 3. Colab Ortamını Hazırlama
1.  [Google Colab](https://colab.research.google.com/) adresine gidin ve **"Yeni Not Defteri"** (New Notebook) oluşturun.
2.  Üst menüden **Düzenle > Not Defteri Ayarları** (Runtime > Change runtime type) kısmına girin.
    *   **Donanım hızlandırıcı (Hardware accelerator):** `T4 GPU` seçin.
    *   **Kaydet** deyin.

## 4. Kodları Çalıştırma (Sırasıyla Hücrelere Yapıştırın)

### Adım 1: Google Drive'ı Bağlayın
```python
from google.colab import drive
drive.mount('/content/drive')
```

### Adım 2: Dosyaları Kopyalayıp Açın
*(Dosya yolunu kendi Drive klasörünüze göre düzenleyin)*
```python
import os
# Eski dosyalar varsa temizle
!rm -rf /content/borsa

# Zip dosyasını Drive'dan al ve Colab içine aç
!cp "/content/drive/MyDrive/YapayZekaBorsa/borsa.zip" /content/
!unzip -q /content/borsa.zip -d /content/borsa
print("✅ Dosyalar başarıyla açıldı!")
```

### Adım 3: Gerekli Kütüphaneleri Kurun
Dosya yüklemediyseniz bile bu komut requirements.txt dosyasını oluşturur:
```python
%cd /content/borsa
```

**Bu kodu şuraya yapıştırıp çalıştırın (En garantili yöntem):**
```python
# requirements.txt dosyasını Python ile oluştur
content = """tensorflow
pandas
numpy
yfinance
pandas_ta
scikit-learn
streamlit
"""

with open("requirements.txt", "w") as f:
    f.write(content)
```

**Son olarak kurulumu yapın:**
```python
!pip install -r requirements.txt
```

### Adım 4: Analizi Başlatın 🚀
Burada önemli bir detay var: **Colab GPU'su tek bir karttır.**
Bizim yazdığımız kodlarda `processes=3` (3 işlemci) ayarı var. CPU için bu harika ama GPU için sorun olabilir, çünkü ilk işlemci GPU'nun tamamını kapabilir ve diğerleri hata verebilir.

**ÖNERİ:** Eğer hata alırsanız (OOM / Out of Memory), scripts klasöründeki dosyalarda `processes=3` yerini `processes=1` yapmanız gerekebilir. Ancak Colab T4 GPU güçlü olduğundan önce direkt deneyin.

**Reliability Check (Güven Testi) Çalıştırma:**
```python
# Günlük Test
!python jobs/daily/check_reliability_daily.py

# Haftalık Test
!python jobs/weekly/check_reliability_weekly.py
```

**Seçici Analizleri Çalıştırma:**
```python
# Günlük Seçici Analiz
!python jobs/daily/secici_daily_analysis.py

# Haftalık Seçici Analiz
!python jobs/weekly/secici_weekly_analysis.py
```

## ⚠️ Önemli İpuçları
*   **Veritabanı:** Artık **Supabase (Bulut)** kullandığımız için verileriniz otomatik olarak kaydolur. Bilgisayarınızdan da aynı sonuçları anlık olarak görebilirsiniz. Dosya indirip bindirmeye gerek yok! ☁️✅
*   **Süre:** Colab belli bir süre boş kalırsa bağlantıyı keser. Sekmeyi açık tutun.
