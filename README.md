# NSE AI/ML-Based Stock Market Screening and Analysis System

A desktop application for real-time NSE stock screening, SMMA technical indicator analysis, AI/ML trade validation (XGBoost/LightGBM + SHAP explanations), and a TradingView-style dark-themed UI built natively with `PyQt6` and `pyqtgraph`.

---

## 🌟 Key Features

1. **TradingView-Style UI (Native PyQt6 + pyqtgraph)**
   - Dark theme canvas (`#131722`) with custom QSS palette.
   - Interactive Candlestick chart rendered natively with custom `CandlestickItem` (`QPainter`).
   - SMMA(20) (Orange) and SMMA(120) (Blue) overlays with crosshairs and price callouts.
   - Buy/Sell crossover markers color-coded Green (Accept) and Red (Avoid) per ML predictions.
   - Slim left navigation rail, scrollable watchlist, and market depth order book ladder.
   - Bottom Tabbed Panel:
     - **Tab 1 "Screener/Dashboard"**: Real-time tabular dashboard scanning LTP (₹30-₹500), Liquidity (>10L Bid/Ask Qty), SMMA20/120, ETQ (5/20/60m), and Avg Price (20/60m).
     - **Tab 2 "Signals"**: Real-time live feed of detected crossovers with ML predictions, confidence %, and SHAP explanations.
     - **Tab 3 "Trade Log"**: Closed trade entry/exit execution tracking and P/L results.

2. **Dual Data Ingestion Engine**
   - **Angel One SmartAPI Provider**: Live WebSocket tick streaming (LTP, LTQ, depth) + REST symbol master & historical candle seeding with TOTP 2FA auto-auth and midnight token reset handling.
   - **ReplayProvider**: 100% offline tick playback engine with speed controls (1x to 50x) for instant demonstration and testing without live broker credentials.

3. **AI/ML Trade Validation & Plain-English SHAP Explanations**
   - XGBoost / LightGBM trade profitability classification model.
   - **Mandatory Feature**: 2-min avg LTQ vs 5-min avg LTQ ratio/delta and volume surge signal alignment.
   - **Additional Features**: Order book depth imbalance, spread %, ETQ trend (5m vs 20m pace), 5m LTP volatility, SMMA distance %, and crossover duration.
   - **SHAP Explanations**: Non-LLM rule template mapping top feature contributions into natural language sentences.

---

## 📁 Directory Structure

```
scratch/
├── config/                  # App settings, environment variables, UI palette constants
├── data_layer/              # SmartAPI provider, Replay provider, DuckDB storage
├── indicators/              # SMMA, ETQ, Avg Price, and Liquidity Filter engines
├── signals/                 # SMMA Crossover detector and virtual Trade Simulator
├── ml/                      # Feature engineering, XGBoost trainer, SHAP explainer, inference
├── dashboard/               # PyQt6 TradingView UI components & pyqtgraph candlestick chart
├── scripts/                 # Replay dataset generator, model trainer, and PyInstaller builder
├── tests/                   # Pytest suite (indicators, crossover, ML pipeline)
├── .env.example             # Credential configuration template
├── requirements.txt         # Dependency specification
├── main.py                  # Main GUI entrypoint
└── README.md                # Documentation
```

---

## 🚀 Quick Start Guide

### 1. Installation

Ensure Python 3.10+ is installed on Windows:

```bash
pip install -r requirements.txt
```

### 2. Running in Offline Replay / Mock Mode (Default)

The application defaults to `DATA_SOURCE=replay`, allowing complete end-to-end execution without needing live market hours or broker API keys:

```bash
python main.py
```

---

## 🔐 Angel One SmartAPI Live Credential Setup

To connect to live market tick streams from Angel One:

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and set `DATA_SOURCE=angelone`:
   ```env
   DATA_SOURCE=angelone
   ANGEL_API_KEY=your_smartapi_key
   ANGEL_CLIENT_ID=your_client_id
   ANGEL_PIN=your_4_digit_pin
   ANGEL_TOTP_SECRET=your_totp_secret_key
   ```

3. Launch the application:
   ```bash
   python main.py
   ```

---

## 🧠 AI/ML Training & Model Report Generation

To train the XGBoost trade validation model and produce the performance comparison report:

1. Generate synthetic/historical multi-day tick data:
   ```bash
   python scripts/generate_replay_data.py
   ```

2. Train model and produce report:
   ```bash
   python scripts/train_model.py
   ```

The script generates `data/model_report.txt` containing Precision, Recall, F1-Score, Confusion Matrix, and P/L comparison (Unfiltered Baseline vs ML-Filtered).

---

## 🧪 Running Pytest Unit Tests

Run the test suite covering indicator math, crossover detection, and ML features:

```bash
pytest tests/ -v
```

---

## 📦 Building Standalone `.exe` Executable

To bundle the application into a standalone Windows `.exe` using PyInstaller:

```bash
python scripts/build_exe.py
```

The compiled standalone executable directory will be output to: `dist/NSE_Stock_Screener_TradingView/`.

---

## 🔒 Security & Compliance Confirmation

This application is strictly **READ-ONLY / Market Data Only** (no order execution endpoints). No API keys, Client IDs, PINs, or TOTP secrets appear anywhere in source code or version control. Credentials are read exclusively from environment variables via `.env`.
