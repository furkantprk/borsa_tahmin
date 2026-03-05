-- ALREADY EXIST: id, tarih, hisse, guncel_fiyat, ai_tahmin_fiyat, beklenen_degisim, sinyal, alt_sinir, ust_sinir, guven_skoru, ai_guven, alim_fiyati, risk_getiri, kayit_zamani

-- NEW COLUMNS FOR PHASE 2 & 3
ALTER TABLE tahminler_gunluk
ADD COLUMN IF NOT EXISTS stop_loss float;

ALTER TABLE tahminler_gunluk
ADD COLUMN IF NOT EXISTS trailing_stop float;

ALTER TABLE tahminler_gunluk
ADD COLUMN IF NOT EXISTS sinyal_detayi text;

-- OPTIONAL: If using other horizons (weekly, monthly)
ALTER TABLE tahminler_haftalik
ADD COLUMN IF NOT EXISTS stop_loss float;

ALTER TABLE tahminler_haftalik
ADD COLUMN IF NOT EXISTS trailing_stop float;

ALTER TABLE tahminler_haftalik
ADD COLUMN IF NOT EXISTS sinyal_detayi text;

ALTER TABLE tahminler_aylik ADD COLUMN IF NOT EXISTS stop_loss float;

ALTER TABLE tahminler_aylik
ADD COLUMN IF NOT EXISTS trailing_stop float;

ALTER TABLE tahminler_aylik
ADD COLUMN IF NOT EXISTS sinyal_detayi text;

-- Notify user upon completion
-- SELECT 'Schema update completed successfully' as result;