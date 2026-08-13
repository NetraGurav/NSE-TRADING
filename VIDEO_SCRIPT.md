# 🎬 NSE AI/ML Stock Screener — Video Recording Script

> **Total Estimated Duration:** ~45–52 minutes
> **Mode:** Replay Mode (offline — works 24×7, market open or closed)
> **Recording Setup:** OBS / screen recorder + microphone. VS Code open at project root, PowerShell terminal ready.

---

## 📌 BEFORE YOU START — CHECKLIST

- [ ] Open VS Code at `C:\Users\Prasad\projectfolder\project\scratch`
- [ ] Open PowerShell terminal at the same folder
- [ ] Verify `.env` has `DATA_SOURCE=replay` and `REPLAY_SPEED=5`
- [ ] Close all other apps to keep screen clean
- [ ] Start OBS / screen recorder
- [ ] Increase VS Code font size to 16–18pt for visibility

---

## 🎬 SCENE 1 — INTRO (2 min)

**[On Screen: Desktop / project folder open in VS Code]**

> "Hello everyone, welcome. In this video I'm going to walk you through my project — the **NSE AI/ML-Based Stock Market Screening and Analysis System** — built completely from scratch in Python.
>
> This is a full-featured desktop application that does real-time NSE stock screening, technical indicator computation, AI/ML-based trade signal validation using XGBoost, and gives plain-English explanations for every signal using SHAP — all wrapped in a TradingView-style dark-themed UI.
>
> One important thing to mention before we start — **the market is currently closed.** NSE market hours are 9:15 AM to 3:30 PM on weekdays. Since we're outside those hours right now, live Angel One data would have no ticks flowing.
>
> But I've built this project with a **Replay Mode** — a fully offline market simulator — specifically for exactly this situation. Replay Mode generates realistic synthetic tick data at controllable speed and exercises every single component — indicators, ML model, crossover detection, trade simulation — exactly as it works during live hours.
>
> Let's start with the project structure."

---

## 🎬 SCENE 2 — PROJECT STRUCTURE OVERVIEW (2 min)

**[On Screen: VS Code Explorer panel showing the folder tree]**

> "Here's the top-level structure. Let me do a quick high-level tour before we open individual files."

**[Click through each folder as you explain]**

- **`config/`** — App settings, environment variable loading, UI color constants
- **`data_layer/`** — Live Angel One WebSocket provider + offline Replay provider + DuckDB storage
- **`indicators/`** — SMMA moving average, ETQ volume tracker, Average Price tracker, Liquidity Filter
- **`signals/`** — SMMA crossover detector + virtual Trade Simulator (P&L calculation)
- **`ml/`** — Feature engineering, XGBoost training, SHAP explainer, inference engine
- **`dashboard/`** — Complete PyQt6 UI: main window, startup worker, tick worker, all widgets
- **`scripts/`** — Replay dataset generator, model trainer, PyInstaller exe builder
- **`data/`** — DuckDB database, trained model file, dataset CSV, model report
- **`main.py`** — Single entry point

> "Data flows upward: Provider → Indicators → Signals → ML → UI. Let's open each file."

---

## 🎬 SCENE 3 — CONFIG LAYER (3 min)

### `main.py`
**[Open `main.py`]**

> "`main.py` is intentionally minimal — only 53 lines. It creates the Qt application, constructs `MainWindow`, and calls `window.show()`.
>
> The four timestamps T0–T3 log the startup timeline. **T3 is time-to-first-render** — the window becomes visible and responsive before any heavy work (database, ML, API) starts. All blocking work is offloaded to a background thread.
>
> `DATA_SOURCE` is read from settings — one `.env` change switches the entire data source between Angel One live streaming and offline Replay."

---

### `config/settings.py`
**[Open `config/settings.py`]**

> "The configuration hub. A Python `dataclass` loads every value from environment variables — `DATA_SOURCE`, `LOG_LEVEL`, `DATABASE_PATH`, `REPLAY_SPEED`, and all four Angel One credentials.
>
> Credentials **never** appear in source code. They live only in `.env`, which is gitignored.
>
> `get_logger()` creates timestamped loggers used consistently across all modules."

---

### `config/constants.py`
**[Open `config/constants.py`]**

> "`constants.py` holds all domain constants:
>
> - **`SCREENER_LIMITS`**: Price Rs.30–500, bid/ask quantity minimum 10 lakh units
> - **`INDICATOR_PARAMS`**: SMMA periods 20 and 120, ETQ windows 5/20/60 min
> - **`WATCHLIST_SYMBOLS`**: 10 NSE stocks — TATAMOTORS, SBIN, RELIANCE, INFOSYS, ICICIBANK, GMRINFRA, IDEA, SUZLON, IDFCFIRSTB, PNB — each with their Angel One token ID
> - **`UI_COLORS`**: Full TradingView-style dark theme palette. Canvas is `#131722` — exactly TradingView's background."

---

## 🎬 SCENE 4 — DATA LAYER (6 min)

### `data_layer/base_provider.py`
**[Open `data_layer/base_provider.py`]**

> "`base_provider.py` — the abstract base class.
>
> `TickData` is a dataclass for one market tick: symbol, LTP, LTQ, bid/ask price and quantity, timestamp, volume, previous close.
>
> `BaseDataProvider` is a `QObject` subclass — compatible with Qt signals system. Signals: `tick_received` (new market tick) and `connection_status`.
>
> Both live and replay providers inherit from this. The rest of the app has no idea which provider is active."

---

### `data_layer/angel_one_provider.py`
**[Open `data_layer/angel_one_provider.py`]**

> "`AngelOneProvider` — the **live market provider** used when the exchange is open.
>
> **`authenticate()`**: Generates TOTP code using `pyotp`, sends credentials to SmartAPI REST, gets back JWT token and feed token.
>
> **`start()`**: Opens a **WebSocket V2 connection** and subscribes to all 10 watchlist tokens in Full-Quote mode (Mode 3) — delivers LTP, LTQ, volume, and Level 2 order book depth per tick.
>
> **`on_data` callback**: Extracts LTP (divides by 100 — SmartAPI sends in paise), LTQ, volume, previous close, and order book depth. Bid/ask separation uses a flag field: flag=0 is Buy, flag=1 is Sell.
>
> **Midnight renewal loop**: JWT tokens expire at midnight. The loop re-authenticates automatically.
>
> Since the market is closed right now — even if connected, no ticks would arrive. That's exactly why Replay Mode exists."

---

### `data_layer/replay_provider.py` ⭐
**[Open `data_layer/replay_provider.py`]**

> "The **star file for today's demo** — `ReplayProvider`. Fully synthetic, fully offline, zero network calls.
>
> In the constructor, each of the 10 stocks gets a realistic base price — TATAMOTORS Rs.340, SBIN Rs.480, GMRINFRA Rs.85, IDEA Rs.35, SUZLON Rs.45, and so on.
>
> **`_replay_loop()`**: Advances simulated time by 1 second each iteration, emits a tick for every symbol. Price walks using a **drift model**: trend direction (bull/bear) plus Gaussian random noise. Every 25–45 steps, the trend reverses — this naturally generates SMMA crossovers over time.
>
> **Liquidity injection**: TATAMOTORS, SBIN, GMRINFRA, IDEA, SUZLON, and PNB get bid/ask quantities of 1.1M–3.5M — above the 10 lakh threshold. The others get 200K–900K — below. This gives a realistic 6-pass / 4-fail split in the screener.
>
> **`get_historical_candles()`**: NumPy vectorized generation — sine-wave drift plus Gaussian noise produces realistic OHLCV data for chart seeding in milliseconds.
>
> **`REPLAY_SPEED=5`**: 5 ticks/second per symbol = 50 ticks/second total. Configurable — set 10x or 20x to generate signals faster for demos."

---

### `data_layer/storage.py`
**[Open `data_layer/storage.py`]**

> "`storage.py` — using **DuckDB**, a zero-server embedded analytical database. Like SQLite but optimized for OLAP.
>
> Three tables:
> - **`ticks`**: Raw market ticks with timestamp, LTP, LTQ, bid/ask, volume
> - **`crossover_signals`**: Every SMMA crossover with ML verdict, confidence, SHAP explanation
> - **`trade_logs`**: Closed simulated trades with full P&L breakdown
>
> All writes use a threading lock — ticks arrive on the background tick-processor thread, reads can come from the UI thread. Fallback to in-memory DuckDB if the file is locked — app never crashes on a DB issue."

---

## 🎬 SCENE 5 — INDICATORS (5 min)

### `indicators/smma.py`
**[Open `indicators/smma.py`]**

> "The **Smoothed Moving Average** — also called RMA. Formula: `SMMA = (prev_SMMA × (period−1) + price) / period`
>
> Two implementations:
> - **`calculate_smma_series()`**: Vectorized batch version for historical candle seeding
> - **`SMMAStreamCalculator`**: Stateful streaming version for real-time. Maintains `prev_smma` and updates incrementally per tick.
>
> Two instances per stock: SMMA(20) = orange fast line, SMMA(120) = blue slow line. When they cross → signal.
>
> `seed_history()` initializes the streaming calculator from historical data so it starts from a meaningful state rather than needing to warm up from scratch in real time."

---

### `indicators/liquidity_filter.py`
**[Open `indicators/liquidity_filter.py`]**

> "The **first-stage screening gate**.
>
> `is_price_screened()`: LTP between Rs.30 and Rs.500.
> `is_liquid()`: Both bid quantity AND ask quantity exceed 10 lakh.
> `evaluate_tick()`: Returns three booleans — `price_screened`, `liquidity_passed`, `overall_pass`.
>
> Why Rs.30–500? Sub-Rs.30 stocks are often illiquid penny stocks with manipulation risk. Above Rs.500 requires larger capital and has different volatility characteristics. The 10 lakh quantity threshold ensures enough depth to enter/exit without significant slippage."

---

### `indicators/etq.py`
**[Open `indicators/etq.py`]**

> "**Exchange Traded Quantity tracker** — rolling volume aggregation over 5, 20, and 60-minute windows.
>
> Uses a deque of (timestamp, LTQ) pairs. Each tick's LTQ is appended, entries older than 60 minutes are pruned. `get_etq()` walks the deque in reverse and sums LTQ for each window.
>
> A rising ETQ(5m) vs ETQ(20m) pace indicates accelerating volume — one of the key ML features for detecting conviction behind a crossover."

---

### `indicators/avg_price.py`
**[Open `indicators/avg_price.py`]**

> "Same structure as ETQ but tracks rolling average LTP (not sum of LTQ) over 20 and 60-minute windows.
>
> Shows the average price level where the market has been trading recently — useful context for the current tick's price relative to recent history."

---

## 🎬 SCENE 6 — SIGNALS (4 min)

### `signals/crossover.py`
**[Open `signals/crossover.py`]**

> "The **CrossoverDetector** — core signal generator using a **sign-state machine**.
>
> At each tick: compute sign of `(SMMA20 − SMMA120)`. +1 if SMMA20 above, −1 if below, 0 if equal.
>
> **BUY signal**: sign flips from −1 to +1 → SMMA20 just crossed above SMMA120.
> **SELL signal**: sign flips from +1 to −1 → SMMA20 just crossed below.
>
> Fires **exactly once** at the crossing point. Does NOT re-fire while the relationship holds. If sign passes through zero, state updates but no signal emitted — waits for clear direction.
>
> `CrossoverEvent` dataclass: symbol, timestamp, signal type, LTP, both SMMA values, UUID-based signal ID for database uniqueness."

---

### `signals/trade_simulator.py`
**[Open `signals/trade_simulator.py`]**

> "The **TradeSimulator** — virtual backtesting against every crossover.
>
> BUY signal: opens virtual long trade at current LTP. Next SELL signal: closes it. P&L = exit LTP − entry LTP.
> SELL signal: opens virtual short trade. Next BUY: closes. P&L = entry LTP − exit LTP.
>
> `TradeRecord` stores trade ID, entry/exit times and prices, P&L, P&L%, and ML verdict. Closed trades → DuckDB → Trade Log tab.
>
> This is also how the training labels were generated for the ML model — profitable trade = label 1 (ACCEPT), loss = label 0 (AVOID)."

---

## 🎬 SCENE 7 — ML PIPELINE (7 min)

### `ml/feature_engineering.py`
**[Open `ml/feature_engineering.py`]**

> "The **FeatureExtractor** — at the exact moment a crossover fires, 10 numerical features are extracted:
>
> 1. **LTQ ratio (2m vs 5m)**: avg LTQ last 2 min ÷ avg LTQ last 5 min. Ratio > 1.2 = volume surge = conviction.
> 2. **LTQ delta (2m vs 5m)**: absolute difference in average LTQ.
> 3. **Surge alignment flag**: 1.0 if ratio > 1.2, else 0.0.
> 4. **Bid/Ask imbalance**: (bid_qty − ask_qty) / total_depth. Positive = buyer dominance.
> 5. **Spread %**: (ask − bid) / LTP × 100. Wide spread = slippage risk.
> 6. **ETQ trend (5m vs 20m pace)**: Is 5-min volume rate above the 20-min implied rate?
> 7. **5-min price volatility**: Standard deviation of LTP in last 5 minutes.
> 8. **SMMA distance %**: How far apart are the two SMMA lines at crossing? Wider = stronger signal.
> 9. **Time since last crossover**: Frequent crossovers may be whipsaws.
> 10. **Signal type code**: 1.0 = BUY, 0.0 = SELL."

---

### `ml/dataset_builder.py`
**[Open `ml/dataset_builder.py`]**

> "The **DatasetBuilder** — batch pipeline for training data generation.
>
> Takes historical TickData, runs SMMA computation + crossover detection + feature extraction + trade simulation chronologically. Every crossover → one row with all 10 features + actual P&L label.
>
> Output: `data/replay_ticks_dataset.csv` — the training dataset."

---

### `ml/trainer.py`
**[Open `ml/trainer.py`]**

> "The **ModelTrainer** trains an **XGBoost classifier** with a time-series-aware chronological split — 70% train, 15% validation, 15% test.
>
> `StandardScaler` fit ONLY on training set — prevents data leakage.
>
> XGBoost: 100 estimators, max_depth=4, learning_rate=0.05, subsample=0.8.
>
> Evaluation reports: Precision, Recall, F1, Confusion Matrix, and the key **P&L comparison** — baseline (trade all crossovers) vs ML-filtered (trade only ACCEPT signals). The goal: ML-filtered P&L beats baseline.
>
> Model + scaler + feature names saved as `data/models/crossover_model.joblib`."

---

### `data/model_report.txt`
**[Open `data/model_report.txt`]**

> "The latest training report. Trained on synthetic replay data — which is random — so metrics reflect that. In production with real historical live market data, signal separation improves significantly.
>
> The P&L comparison shows the ML filter avoided baseline losses — the system works as designed even on synthetic data."

---

### `ml/shap_explainer.py`
**[Open `ml/shap_explainer.py`]**

> "The **SHAPExplainer** — making the ML layer explainable.
>
> SHAP = SHapley Additive exPlanations. Computes each feature's contribution to pushing the model toward ACCEPT or AVOID.
>
> Uses `shap.TreeExplainer` — optimized for XGBoost. `explain_instance()` computes SHAP values, ranks by magnitude, and formats the top positive and negative contributors into a plain-English sentence.
>
> **No LLMs. No API calls. Zero network.** Purely deterministic, 100% reproducible, works offline.
>
> Example: 'ACCEPTED (82% conf): Supported by strong LTQ volume surge ratio (1.45). LTQ surge ratio 1.45x confirms trade momentum.'"

---

### `ml/inference.py`
**[Open `ml/inference.py`]**

> "The **CrossoverInferenceEngine** — real-time inference.
>
> `_load_model()`: Loads joblib bundle via `ThreadPoolExecutor` with 10-second hard timeout. If loading hangs, falls back to rule-based engine — UI never blocks.
>
> `evaluate_crossover()`: Scales the 10-feature dict, runs `predict_proba`, returns (verdict, confidence%, SHAP explanation).
>
> **Rule-based fallback**: If model file missing — uses LTQ ratio > 1.15 AND spread < 0.25% AND imbalance >= -0.10 heuristic. App works end-to-end even before you run model training."

---

## 🎬 SCENE 8 — DASHBOARD LAYER (8 min)

### `dashboard/startup_worker.py`
**[Open `dashboard/startup_worker.py`]**

> "All blocking startup work runs on a background **`StartupWorker` QThread** so `MainWindow.show()` is called within milliseconds. Six steps:
>
> 1. Init DuckDB storage
> 2. Create data provider (lazy — AngelOne SDK never imported in replay mode)
> 3. Build per-symbol indicator engines (10 stocks × 8 engine types = 80 objects)
> 4. Load ML inference engine with 10-second timeout fallback
> 5. Pre-fetch historical candles for all 10 symbols, seed SMMA calculators
> 6. Fetch previous session close prices for watchlist % display
>
> Progress strings emitted to the LoadingOverlay. Full payload dictionary emitted via `ready` signal when done."

---

### `dashboard/tick_worker.py`
**[Open `dashboard/tick_worker.py`]**

> "The **TickProcessorWorker** — the real-time data pipeline on a background QThread.
>
> Internal queue (max 2000). `enqueue_tick()` is O(1) — main thread never stalls.
>
> `_process_tick()` full pipeline per tick:
> 1. Persist raw tick to DuckDB
> 2. SMMA20 + SMMA120 stream update
> 3. ETQ + AvgPrice tracker update
> 4. Liquidity filter evaluation
> 5. Emit `metrics_ready` → screener table + watchlist update
> 6. Crossover detector → if no crossover: done. If crossover:
> 7. Feature extraction
> 8. ML inference → verdict, confidence, SHAP explanation
> 9. Persist signal to DuckDB
> 10. Trade simulator → if trade closes: persist + emit `trade_closed`
> 11. Emit `signal_event` → Signals Feed tab + chart marker
>
> All results delivered to main thread via Qt signals — thread-safe, non-blocking."

---

### `dashboard/app.py` — Main Window
**[Open `dashboard/app.py`]**

> "The **MainWindow** — root of the UI.
>
> Constructor: builds only the UI skeleton (no I/O). Calls `window.show()` immediately — the window is visible and responsive before data loads. A `LoadingOverlay` is displayed while StartupWorker runs.
>
> Layout:
> - **Top bar**: symbol selector, timeframe buttons, market status badge
> - **Left rail**: chart interaction tools
> - **Center**: candlestick chart (top) + tabbed panel (bottom)
> - **Right panel**: watchlist (top) + market depth (bottom)
>
> **`_flush_pending_updates()`** — QTimer every 200ms. Drains all pending metrics, signals, trades in one batch. Key to smooth UI at 50 ticks/second.
>
> `_on_tick_received()` on main thread is O(1) — just validates and forwards to tick processor queue."

---

### Dashboard Widgets Overview
**[Show `dashboard/widgets/` directory]**

> "Eight widget files:
>
> - **`top_bar.py`**: Symbol selector, timeframe buttons (1m/5m/15m/1h/1D), market status badge
> - **`candlestick_chart.py`**: Custom QPainter candlestick chart. SMMA overlays, crosshair, BUY/SELL markers, price scale, live tick rendering
> - **`screener_table.py`**: Main screener: LTP, Change%, Price Pass, Liquidity Pass, SMMA20/120, ETQ (5/20/60m), Avg Price (20/60m), Bid/Ask
> - **`watchlist.py`**: 10 stocks, LTP, % change from previous close
> - **`market_depth.py`**: Top 5 bid and ask levels — live order book ladder
> - **`signals_feed.py`**: Live crossover feed with ML verdict, confidence, and SHAP explanation per signal
> - **`trade_log_table.py`**: Closed trade history with entry/exit/P&L
> - **`left_sidebar.py`**: Icon rail for chart tool buttons"

---

## 🎬 SCENE 9 — SCRIPTS (2 min)

**[Briefly open `scripts/generate_replay_data.py` and `scripts/train_model.py`]**

> "`generate_replay_data.py`: Runs ReplayProvider in batch, processes synthetic ticks through the full SMMA→crossover→feature pipeline, saves to `data/replay_ticks_dataset.csv`.
>
> `train_model.py`: Loads CSV, trains XGBoost, saves model to `data/models/crossover_model.joblib`, saves report to `data/model_report.txt`.
>
> Run once during setup. Model auto-loads on every subsequent app start."

---

## 🎬 SCENE 10 — LIVE DEMO: REPLAY MODE ⭐ (10 min)

### Step 1 — Show `.env`
**[Open `.env` in VS Code]**

> "`DATA_SOURCE=replay` — offline Replay provider. `REPLAY_SPEED=5` — 5 ticks/sec per symbol, 50 total. Angel One credentials are present but completely unused in replay mode — the SDK isn't even imported."

---

### Step 2 — Launch
**[Switch to PowerShell]**

```powershell
cd C:\Users\Prasad\projectfolder\project\scratch
python main.py
```

> "Launching now. Watch the terminal for startup timestamps...
>
> T0 — main() entered. T1 — QApplication ready. T2 — MainWindow built. T3 — window **visible and responsive** while the background worker is still loading.
>
> There's the loading overlay. DuckDB connecting... indicator engines building... ML model loading... historical candles generating for all 10 symbols..."

**[Wait for loading to complete]**

> "Done. Overlay hidden. TATAMOTORS chart is pre-populated, screener table is live, watchlist is updating."

---

### Step 3 — Top Bar
> "Market status badge shows **'REPLAY RUNNING'** in amber. During live market hours with Angel One credentials, this shows 'WebSocket Live' in green."

---

### Step 4 — Candlestick Chart
> "Custom TradingView-style chart — orange SMMA(20), blue SMMA(120), both updating in real time.
>
> BUY crossover = green arrow marker. SELL crossover = red arrow. The fill color also reflects ML verdict — ACCEPT shows solid, AVOID shows faded or outlined.
>
> Switch timeframes using the buttons — 5m, 15m, 1h, 1D — chart reloads cleanly."

---

### Step 5 — Screener Tab
> "The screener dashboard. Each row = one stock. LTP updating live. Price Pass green tick if Rs.30–500. Liquidity Pass green tick if bid + ask > 10L.
>
> TATAMOTORS, SBIN, GMRINFRA, IDEA, SUZLON, PNB → green Liquidity Pass.
> RELIANCE, INFOSYS, ICICIBANK, IDFCFIRSTB → red — intentionally below threshold in replay data."

---

### Step 6 — Signals Feed Tab
> "Every SMMA crossover detected lands here in real time: symbol, timestamp, BUY/SELL, LTP, ML verdict with confidence %, and the SHAP plain-English explanation.
>
> Read one aloud: 'ACCEPTED 78% conf — LTQ volume surge ratio (1.32) confirms trade momentum.' That's the SHAP explainer. No GPT, no API — pure math."

---

### Step 7 — Trade Log Tab
> "Closed simulated trades appear here. Entry price, exit price, P&L, P&L%, and the ML verdict at time of entry. This is a live virtual backtest running in real time."

---

### Step 8 — Market Depth + Watchlist
> "Right panel: order book ladder — top 5 bids and asks for the active symbol. Watchlist: click any stock to switch the active chart instantly."

---

## 🎬 SCENE 11 — MARKET CLOSED CONTEXT (1 min)

> "NSE market hours: 9:15 AM to 3:30 PM, Monday–Friday IST. Outside these hours, with Angel One connected, the WebSocket establishes but receives no ticks — the exchange is not broadcasting.
>
> The dual-provider architecture is the designed answer:
> - `DATA_SOURCE=replay` → full offline simulation, works 24/7
> - `DATA_SOURCE=angelone` → live streaming during market hours
>
> **One word in `.env`. Zero code changes.** Every feature identical in both modes."

---

## 🎬 SCENE 12 — HOW TO GO LIVE (1 min)

> "When the market is open, to go live:
> 1. Fill Angel One SmartAPI credentials in `.env`
> 2. Set `DATA_SOURCE=angelone`
> 3. `python main.py`
>
> App authenticates via TOTP, opens WebSocket, subscribes to all 10 tokens. Top bar shows 'WebSocket Live' in green. Real ticks, real prices, real signals."

---

## 🎬 SCENE 13 — ARCHITECTURE SUMMARY (2 min)

> "End-to-end data flow:
>
> 1. **Provider** emits `tick_received` at 50 ticks/sec (replay) or real market rate (live)
> 2. **MainWindow** receives on main thread — O(1) — enqueues to TickProcessorWorker
> 3. **TickProcessorWorker** (background thread): DB → SMMA → ETQ/Avg → Liquidity → Metrics emit → Crossover → Features → ML inference → Signal DB → Trade sim → Trade emit → Signal emit
> 4. Results arrive on **main thread** via Qt event loop
> 5. **QTimer 200ms** drains all pending updates in one batch — smooth UI guaranteed
>
> Three threads. Lock-free between UI and tick processor. Everything via Qt signals."

---

## 🎬 SCENE 14 — CLOSING (1 min)

> "That's the complete walkthrough. Summary:
>
> - Native PyQt6 desktop app, TradingView-style dark UI
> - Dual provider: Angel One WebSocket live + Replay offline
> - SMMA(20) and SMMA(120) streaming engines per stock
> - Liquidity filter, ETQ tracker, average price tracker
> - Sign-state machine crossover detector
> - XGBoost trade validation — 10 engineered features
> - SHAP explanations — no LLMs, fully offline, 100% deterministic
> - Virtual trade simulator with real P&L
> - DuckDB persistence: ticks, signals, trades
> - Non-blocking multi-threaded architecture
>
> Single command: `python main.py`. Thank you."

---

## 📋 QUICK COMMAND REFERENCE

```powershell
# Default run — Replay Mode (works any time)
cd C:\Users\Prasad\projectfolder\project\scratch
python main.py

# Generate ML training dataset
python scripts/generate_replay_data.py

# Train ML model
python scripts/train_model.py

# Run unit tests
pytest tests/ -v

# Faster demo (more signals per minute)
# Edit .env: REPLAY_SPEED=10, then run:
python main.py
```

---

## ⏱ TIMING BREAKDOWN

| Scene | Topic | Est. Time |
|-------|-------|-----------|
| 1 | Intro + market closed note | 2 min |
| 2 | Project structure | 2 min |
| 3 | Config (main.py, settings, constants) | 3 min |
| 4 | Data layer (providers + storage) | 6 min |
| 5 | Indicators | 5 min |
| 6 | Signals | 4 min |
| 7 | ML pipeline | 7 min |
| 8 | Dashboard | 8 min |
| 9 | Scripts | 2 min |
| 10 | Live Replay Demo | 10 min |
| 11 | Market closed context | 1 min |
| 12 | Live mode switch | 1 min |
| 13 | Architecture summary | 2 min |
| 14 | Closing | 1 min |
| **Total** | | **~54 min** |

> **Shorter version (30 min):** Skip Scenes 9, 13. Condense ML to 4 min. Demo to 5 min.

---

## 🎯 EMPHASIZE THESE POINTS

1. **Market closed = Replay Mode is the designed solution** — say it at the start
2. **One `.env` word** — live vs. replay, zero code changes
3. **Three threads, non-blocking** — UI never freezes at 50 ticks/second
4. **No LLMs** — SHAP is deterministic, offline, reproducible
5. **End-to-end in one codebase** — raw exchange byte → plain-English explanation
6. **10 real NSE stock names** — feels production-ready
7. **Liquidity split is intentional** — 6 pass, 4 fail in replay = realistic screener demo
8. **DuckDB = zero-server analytics** — embedded, full SQL, history persisted
