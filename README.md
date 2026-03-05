# borsa_tahmin
BIST100 verileriyle günlük, haftalık ve aylık analiz yapılabilecek, duygu ve haber analizine sahip bir borsa ai aracı.

# BIST-AI: Predictive Market Engine & Algorithmic Trading Pipeline

## 📌 Overview
This repository contains a machine learning-based market prediction and analysis tool tailored specifically for **Borsa Istanbul (BIST)**. Moving beyond standard price-action models, this pipeline integrates behavioral market anomalies, natural language processing (NLP) for news sentiment, and strict risk-management protocols calibrated for real-world trading environments.

## 🚀 Core Features

* **Multi-Timeframe Forecasting:**
  The engine generates independent predictive models for **daily, weekly, and monthly** intervals, allowing for versatile trading strategies ranging from short-term swing trades to medium-term position holding.

* **Dynamic Model Calibration:**
  Addresses common machine learning pitfalls in financial time-series forecasting. The model's probability outputs are strictly calibrated to prevent overly aggressive (overconfident) or excessively conservative trading signals. 

* **Cost-Aware Signal Thresholding:**
  Predictions are not blindly converted into trades. The system employs a dynamic thresholding mechanism where buy/sell signals are only triggered if the predicted profit margin explicitly exceeds the **brokerage commission costs** and slippage estimates.

* **Behavioral Market Anomalies:**
  The feature engineering pipeline incorporates specific calendar anomalies and behavioral patterns inherent to the BIST market, most notably leveraging the **"Monday Effect"** to increase prediction accuracy during market opens.

* **News & Sentiment Analysis Integration:**
  Combines quantitative OHLCV data with qualitative insights. The system scrapes financial news and applies sentiment analysis, turning market psychology into actionable, quantifiable features for the underlying predictive models.

## ⚙️ Architecture & Pipeline
1. **Data Ingestion:** Automated fetching of historical BIST data and financial news.
2. **Feature Engineering:** Calculation of technical indicators, calendar flags (e.g., Monday effect), and NLP-based sentiment scores.
3. **Model Training & Calibration:** Training the core classifier/regressor and adjusting confidence intervals for real-world reliability.
4. **Execution Logic:** Passing probability outputs through the commission-cost threshold filters to generate the final actionable signals.

## 🛠️ Usage
*(This section can be updated once the specific file structure is finalized.)*
To run the analysis pipeline:
```bash
# Install dependencies
pip install -r requirements.txt

# Run the data fetcher and sentiment analyzer
python fetch_data.py

# Execute the multi-timeframe prediction model
python run_predictions.py
