import sqlite3
from datetime import datetime
from supabase import create_client, Client
from config import SUPABASE_URL, SUPABASE_KEY

class DatabaseManager:
    def __init__(self, db_name="borsa_hafiza.db"):
        self.db_name = db_name
        # Supabase Bağlantısı
        try:
            self.supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
            self.use_supabase = True
            print("✅ Supabase Bağlantısı Başarılı")
        except Exception as e:
            print(f"⚠️ Supabase Bağlantı Hatası: {e}. Yerel SQLite kullanılacak.")
            self.use_supabase = False
            self.init_local_db()

    def init_local_db(self):
        """Yerel SQLite veritabanını başlatır (Yedek)"""
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        
        # Tabloları oluştur (Aynı şema)
        tahmin_tablolari = ["tahminler_gunluk", "tahminler_haftalik", "tahminler_aylik"]
        for tablo in tahmin_tablolari:
            cursor.execute(f'''
                CREATE TABLE IF NOT EXISTS {tablo} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tarih TEXT,
                    hisse TEXT,
                    guncel_fiyat REAL,
                    ai_tahmin_fiyat REAL,
                    beklenen_degisim REAL,
                    sinyal TEXT,
                    alt_sinir REAL,
                    ust_sinir REAL,
                    guven_skoru REAL,
                    ai_guven REAL,
                    alim_fiyati REAL,
                    risk_getiri REAL,
                    stop_loss REAL,
                    kayit_zamani TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS backtest_sonuclari (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hisse TEXT,
                test_tarihi TEXT,
                test_edilen_gun_sayisi INTEGER,
                ortalama_hata_yuzde REAL,
                basari_orani TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS performance_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hisse TEXT,
                period_type TEXT,
                score REAL,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(hisse, period_type)
            )
        ''')
        
        # Optimizasyon Rapor Tabloları (Kar ve Risk)
        for tablo in ["optimizasyon_analizi_kar", "optimizasyon_analizi_risk"]:
            cursor.execute(f'''
                CREATE TABLE IF NOT EXISTS {tablo} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tarih TEXT,
                    hisse TEXT,
                    mevcut_fiyat REAL,
                    oneri TEXT,
                    zamanlama TEXT,
                    max_getiri REAL,
                    gunluk_hedef_str TEXT,
                    haftalik_hedef_str TEXT,
                    aylik_hedef_str TEXT,
                    gunluk_getiri REAL,
                    haftalik_getiri REAL,
                    aylik_getiri REAL,
                    kayit_zamani TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(tarih, hisse)
                )
            ''')
        conn.commit()
        conn.close()

    def tahmin_kaydet(self, veri, tablo_adi):
        """Verilen tabloya tahmin sonucunu ekler (Supabase Öncelikli)"""
        
        try:
            tarih = datetime.now().strftime("%Y-%m-%d")
            hisse = veri['Hisse']
            
            kayit_verisi = {
                "tarih": tarih,
                "hisse": hisse,
                "guncel_fiyat": float(veri['Güncel Fiyat']),
                "ai_tahmin_fiyat": float(veri.get('AI Hedef Fiyat', veri.get('Satış Fiyatı', 0))),
                # FIX: Veritabanındaki 'beklenen_degisim' artık saf AI tahminini tutacak
                "beklenen_degisim": float(veri.get('Ham AI Tahmini', veri['Beklenen Değişim'])), 
                "sinyal": veri['Sinyal'],
                "alt_sinir": float(veri.get('Alt Sınır', 0)),
                "ust_sinir": float(veri.get('Üst Sınır', 0)),
                "guven_skoru": float(veri.get('Güven Skoru', 0)) / 100.0 if veri.get('Güven Skoru', 0) > 1 else float(veri.get('Güven Skoru', 0)),
                "ai_guven": float(veri.get('Yapay Zeka Güveni', 0)),
                "alim_fiyati": float(veri.get('Alım Fiyatı', 0)),
                # FIX: 'risk_getiri' ise sistemin nihai kararı olan risk puanlı getiriyi tutacak
                "risk_getiri": float(veri.get('Risk Puanlı Getiri', 0)),
                "stop_loss": float(veri.get('Stop-Loss', 0)),
                "trailing_stop": float(veri.get('Trailing Stop', 0)),
                "sinyal_detayi": veri.get('Sinyal Detayı', "")
            }

            if self.use_supabase:
                try:
                    # Upsert (Varsa güncelle, yoksa ekle) - "on_conflict" yerine "upsert" metodu kullanılır
                    # Supabase'de unique constraint (tarih, hisse) olmalı
                    response = self.supabase.table(tablo_adi).upsert(kayit_verisi, on_conflict="tarih, hisse").execute()
                    # print(f"Supabase Kayıt OK: {hisse}")
                except Exception as e:
                    print(f"Supabase Hatası ({hisse}): {e}")
                    # Hata durumunda yerel DB'ye yazmayı deneyebiliriz (Opsiyonel)
            else:
                # Yerel SQLite Kayıt
                self._kaydet_sqlite(kayit_verisi, tablo_adi)
                
        except Exception as e:
            print(f"Veri Hazırlama Hatası ({veri.get('Hisse', 'Bilinmeyen')}): {e}")
            import traceback
            traceback.print_exc()

    def _kaydet_sqlite(self, data, tablo):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        
        # Önce sil
        cursor.execute(f"DELETE FROM {tablo} WHERE tarih = ? AND hisse = ?", (data['tarih'], data['hisse']))
        
        cols = ', '.join(data.keys())
        placeholders = ', '.join(['?'] * len(data))
        sql = f"INSERT INTO {tablo} ({cols}) VALUES ({placeholders})"
        
        cursor.execute(sql, tuple(data.values()))
        conn.commit()
        conn.close()

    def kaydet_optimizasyon_verisi(self, veri_listesi, tablo_adi):
        """Optimizasyon rapor satırlarını (liste halinde) kaydeder."""
        if not veri_listesi:
            return

        tarih = datetime.now().strftime("%Y-%m-%d")
        
        def clean_float(val):
            try:
                if val is None: return 0.0
                f = float(val)
                if f != f: return 0.0 # NaN check
                if f == float('inf') or f == float('-inf'): return 0.0
                return f
            except:
                return 0.0

        # Toplu kayıt için verileri hazırla
        kayitlar = []
        for row in veri_listesi:
            kayitlar.append({
                "tarih": tarih,
                "hisse": row['Hisse'],
                "mevcut_fiyat": clean_float(row.get('Mevcut Fiyat')),
                "oneri": row.get('Öneri') or row.get('Strateji'), 
                "zamanlama": row['Zamanlama'],
                "max_getiri": clean_float(row.get('Max Getiri (%)')),
                "gunluk_hedef_str": row.get('Günlük Hedef', '-'),
                "haftalik_hedef_str": row.get('Haftalık Hedef', '-'),
                "aylik_hedef_str": row.get('Aylık Hedef', '-'),
                "gunluk_getiri": clean_float(row.get('Günlük Getiri')),
                "haftalik_getiri": clean_float(row.get('Haftalık Getiri')),
                "aylik_getiri": clean_float(row.get('Aylık Getiri'))
            })

        if self.use_supabase:
            try:
                # Toplu Upsert
                self.supabase.table(tablo_adi).upsert(kayitlar, on_conflict="tarih, hisse").execute()
                print(f"✅ {len(kayitlar)} kayıt {tablo_adi} tablosuna eklendi.")
            except Exception as e:
                print(f"⚠️ Supabase Rapor Kayıt Hatası: {e}")
        else:
            # SQLite (Basit döngü ile)
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            for kayit in kayitlar:
                cols = ', '.join(kayit.keys())
                placeholders = ', '.join(['?'] * len(kayit))
                
                # Önce sil (Update yerine delete-insert)
                cursor.execute(f"DELETE FROM {tablo_adi} WHERE tarih = ? AND hisse = ?", (kayit['tarih'], kayit['hisse']))
                
                sql = f"INSERT INTO {tablo_adi} ({cols}) VALUES ({placeholders})"
                cursor.execute(sql, tuple(kayit.values()))
            conn.commit()
            conn.close()

    def getir_optimizasyon_gecmisi(self, tarih, tablo_adi):
        """Belirli bir tarihe ait raporu getirir."""
        if self.use_supabase:
            try:
                res = self.supabase.table(tablo_adi).select("*").eq("tarih", tarih).execute()
                return res.data
            except Exception as e:
                print(f"Supabase Okuma Hatası: {e}")
                return []
        else:
            conn = sqlite3.connect(self.db_name)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(f"SELECT * FROM {tablo_adi} WHERE tarih = ?", (tarih,))
            rows = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return rows
