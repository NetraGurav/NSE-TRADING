"""
dashboard/app.py
-----------------
Main application window — boots instantly (<50 ms to first render).

Bootstrap sequence:
  1. MainWindow.__init__ builds the UI skeleton + shows a LoadingOverlay.
  2. window.show() is called immediately in main.py — T3 timestamp logged.
  3. A StartupWorker runs on a QThread performing all blocking I/O:
       - DuckDB connect + DDL
       - Data provider construction (AngelOneProvider is NOT imported unless
         DATA_SOURCE=angelone — zero api.ipify.org calls in replay mode)
       - Per-symbol indicator engine construction
       - ML model load (with 10 s timeout)
       - Historical candle generation (NumPy vectorised)
  4. When the worker signals ready(), _on_startup_complete() wires up
     all objects, seeds the chart, starts the data provider, and hides
     the overlay.

Thread architecture (Issue 2 fix):
  - Provider thread  → emits tick_received signal
  - Main thread      → receives tick via signal, immediately enqueues it into
                       TickProcessorWorker's queue (O(1), non-blocking)
  - Tick worker thread → dequeues ticks, runs indicators/ML/DB, emits
                         metrics_ready / signal_event / trade_closed signals
  - Main thread      → receives computed signals, buffers them in
                       _pending_metrics / _pending_signals / _pending_trades
  - QTimer @ 200 ms  → drains pending buffers and repaints widgets once
                       per batch window — GUI never starved.
"""

import time
from typing import Dict, Any, Optional
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QTabWidget, QLabel, QProgressBar, QFrame,
)
from config.settings import settings, get_logger
from config.constants import WATCHLIST_SYMBOLS
from dashboard.theme import APP_DARK_THEME_QSS
from dashboard.startup_worker import StartupWorker
from dashboard.tick_worker import TickProcessorWorker
from dashboard.widgets import (
    TopBarWidget, LeftSidebarWidget, WatchlistWidget, MarketDepthWidget,
    CandlestickChartWidget, ScreenerDashboardWidget, SignalsFeedWidget, TradeLogTableWidget
)
from data_layer import BaseDataProvider, TickData
from indicators import SMMAStreamCalculator

logger = get_logger("MainWindow")

# Repaint / update batch interval in milliseconds
_BATCH_INTERVAL_MS = 200


# ---------------------------------------------------------------------------
# Loading Overlay widget
# ---------------------------------------------------------------------------

class LoadingOverlay(QWidget):
    """
    Full-window translucent loading overlay shown while the background
    StartupWorker is running.  Automatically sizes itself to its parent.
    """

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAutoFillBackground(False)

        # Semi-transparent dark backdrop
        self._backdrop = QFrame(self)
        self._backdrop.setStyleSheet(
            "background-color: rgba(13, 17, 23, 0.88); border-radius: 0px;"
        )

        # Centre card
        card = QFrame(self._backdrop)
        card.setFixedWidth(420)
        card.setStyleSheet(
            """
            QFrame {
                background-color: #1e222d;
                border: 1px solid #363c4e;
                border-radius: 12px;
            }
            """
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(36, 32, 36, 32)
        card_layout.setSpacing(16)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Title
        title = QLabel("NSE AI/ML Stock Screener")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            "color: #d1d4dc; font-size: 16px; font-weight: 700; border: none;"
        )
        card_layout.addWidget(title)

        # Animated indeterminate progress bar
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)          # indeterminate mode
        self._progress.setFixedHeight(6)
        self._progress.setTextVisible(False)
        self._progress.setStyleSheet(
            """
            QProgressBar {
                background-color: #2a2e39;
                border-radius: 3px;
                border: none;
            }
            QProgressBar::chunk {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #2962ff, stop:0.5 #26a69a, stop:1 #2962ff
                );
                border-radius: 3px;
            }
            """
        )
        card_layout.addWidget(self._progress)

        # Status label
        self._status = QLabel("Initialising…")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)
        self._status.setStyleSheet(
            "color: #787b86; font-size: 12px; border: none;"
        )
        card_layout.addWidget(self._status)

        # Layout for centering the card in the backdrop
        backdrop_layout = QVBoxLayout(self._backdrop)
        backdrop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        backdrop_layout.addWidget(card)

        self.raise_()

    def set_status(self, msg: str):
        self._status.setText(msg)

    def resizeEvent(self, event):
        """Keep backdrop and overlay geometry always filling the parent."""
        super().resizeEvent(event)
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())
            self._backdrop.setGeometry(0, 0, self.parent().width(), self.parent().height())


# ---------------------------------------------------------------------------
# Main Window
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    """
    Main Application Window for NSE Stock Screening & AI/ML Analysis.

    The constructor is intentionally lightweight — only the UI skeleton is built
    here.  All blocking I/O (DB, ML, candles) is delegated to StartupWorker.
    """

    # Internal bridge signal — raw TickData → enqueue in worker (main-thread safe)
    _tick_to_worker = pyqtSignal(object)

    def __init__(self):
        t_ctor_start = time.perf_counter()
        super().__init__()
        self.setWindowTitle("NSE AI/ML Stock Screener & Technical Analysis System")
        self.resize(1550, 950)
        self.setStyleSheet(APP_DARK_THEME_QSS)

        # Selected active symbol
        self.current_symbol = "TATAMOTORS"

        # These will be populated by _on_startup_complete once the worker finishes
        self.storage = None
        self.ml_engine = None
        self.provider: BaseDataProvider | None = None
        self.smma20_calcs: Dict[str, SMMAStreamCalculator] = {}
        self.smma120_calcs: Dict[str, SMMAStreamCalculator] = {}
        self.etq_trackers: Dict = {}
        self.avg_price_trackers: Dict = {}
        self.liquidity_filters: Dict = {}
        self.crossover_detectors: Dict = {}
        self.feature_extractors: Dict = {}
        self.trade_simulators: Dict = {}

        # Pending update buffers for batched UI repaint
        self._latest_metrics: Dict[str, dict] = {}           # sym → latest computed metrics dict
        self._pending_metrics: Dict[str, dict] = {}          # sym → latest metrics
        self._pending_signals: list = []                      # list of (crossover, verdict, conf, expl)
        self._pending_trades: list = []                       # list of closed trades
        self._pending_depth: Optional[dict] = None            # latest depth update for active symbol

        # Build UI skeleton (fast — no I/O)
        self._init_ui()

        # Show loading overlay (constructed BEFORE show() is called)
        self._loading_overlay = LoadingOverlay(self)
        self._loading_overlay.show()

        logger.info(
            f"[STARTUP] MainWindow UI skeleton ready in "
            f"{time.perf_counter() - t_ctor_start:.3f}s — calling show() next."
        )

        # ── Startup bootstrap thread ──────────────────────────────────────
        self._startup_thread = QThread(self)
        self._startup_worker = StartupWorker(current_symbol=self.current_symbol)
        self._startup_worker.moveToThread(self._startup_thread)

        self._startup_thread.started.connect(self._startup_worker.run)
        self._startup_worker.progress.connect(self._loading_overlay.set_status)
        self._startup_worker.ready.connect(self._on_startup_complete)
        self._startup_worker.failed.connect(self._on_startup_failed)
        self._startup_worker.ready.connect(self._startup_thread.quit)
        self._startup_worker.failed.connect(self._startup_thread.quit)
        self._startup_thread.finished.connect(self._startup_thread.deleteLater)

        self._startup_thread.start()

    # ------------------------------------------------------------------
    # Startup completion handler (called from background QThread via signal)
    # ------------------------------------------------------------------

    def _on_startup_complete(self, payload: dict):
        """Receives fully-constructed objects from StartupWorker and wires up the app."""
        t0 = time.perf_counter()
        logger.info("[STARTUP] Received startup payload from worker — wiring up application…")

        # Unpack payload
        self.storage   = payload["storage"]
        self.ml_engine = payload["ml_engine"]
        self.provider  = payload["provider"]

        engines = payload["engines"]
        self.smma20_calcs        = engines["smma20_calcs"]
        self.smma120_calcs       = engines["smma120_calcs"]
        self.etq_trackers        = engines["etq_trackers"]
        self.avg_price_trackers  = engines["avg_price_trackers"]
        self.liquidity_filters   = engines["liquidity_filters"]
        self.crossover_detectors = engines["crossover_detectors"]
        self.feature_extractors  = engines["feature_extractors"]
        self.trade_simulators    = engines["trade_simulators"]

        # ── Start background tick processor ──────────────────────────────
        self._tick_thread = QThread(self)
        self._tick_processor = TickProcessorWorker()
        self._tick_processor.wire_engines(self.storage, self.ml_engine, engines)
        self._tick_processor.moveToThread(self._tick_thread)

        # Wire: computed results → pending buffers (then drained by QTimer)
        self._tick_processor.metrics_ready.connect(self._on_metrics_ready)
        self._tick_processor.signal_event.connect(self._on_signal_event)
        self._tick_processor.trade_closed.connect(self._on_trade_closed)
        self._tick_processor.error.connect(self._on_worker_error)

        self._tick_thread.started.connect(self._tick_processor.run)
        self._tick_thread.start()

        # ── UI batch-update timer ─────────────────────────────────────────
        self._batch_timer = QTimer(self)
        self._batch_timer.setInterval(_BATCH_INTERVAL_MS)
        self._batch_timer.timeout.connect(self._flush_pending_updates)
        self._batch_timer.start()

        # Connect provider signals
        self.provider.tick_received.connect(self._on_tick_received)
        self.provider.connection_status.connect(self._on_connection_status)
        if hasattr(self.provider, "error_occurred"):
            self.provider.error_occurred.connect(self._on_provider_error)

        # Seed chart with pre-fetched candles (no I/O — already done by worker)
        historical = payload.get("historical_candles", [])
        self._display_historical_candles(self.current_symbol, historical)

        # Set official previous close prices on Watchlist
        prev_closes = payload.get("previous_closes", {})
        if prev_closes:
            self.watchlist_widget.set_previous_closes(prev_closes)

        # Start streaming
        self.provider.start()

        # Hide loading overlay with a brief fade delay for visual polish
        QTimer.singleShot(300, self._loading_overlay.hide)

        logger.info(
            f"[STARTUP] Application fully operational — wiring complete in "
            f"{time.perf_counter() - t0:.3f}s"
        )

    def _on_startup_failed(self, error_msg: str):
        """Handle fatal startup failures gracefully (log + hide overlay)."""
        logger.error(f"[STARTUP] Startup worker failed: {error_msg}")
        self._loading_overlay.set_status(f"⚠ Startup error: {error_msg}")

    # ------------------------------------------------------------------
    # UI construction — FAST, no I/O
    # ------------------------------------------------------------------

    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_vbox = QVBoxLayout(central_widget)
        main_vbox.setContentsMargins(0, 0, 0, 0)
        main_vbox.setSpacing(0)

        # 1. Top Bar Navigation Rail
        self.top_bar = TopBarWidget()
        self.top_bar.symbol_changed.connect(self._on_symbol_selected)
        self.top_bar.timeframe_changed.connect(self._on_timeframe_changed)
        main_vbox.addWidget(self.top_bar)

        # Alert / Error Banner (Hidden by default)
        self.error_banner = QLabel()
        self.error_banner.setStyleSheet(
            "background-color: #7f1d1d; color: #fca5a5; padding: 6px 12px; "
            "font-weight: bold; font-size: 12px; border-bottom: 1px solid #991b1b;"
        )
        self.error_banner.hide()
        main_vbox.addWidget(self.error_banner)

        # 2. Main Work Area Splitter (Left Rail + Center Chart + Right Side Panels)
        work_splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Thin Sidebar Rail
        self.left_sidebar = LeftSidebarWidget()
        self.left_sidebar.tool_triggered.connect(self._on_sidebar_tool_triggered)
        work_splitter.addWidget(self.left_sidebar)

        # Center Area (Vertical Splitter: Top Chart, Bottom Tabs)
        center_splitter = QSplitter(Qt.Orientation.Vertical)

        # Center Chart Widget
        self.chart_widget = CandlestickChartWidget()
        center_splitter.addWidget(self.chart_widget)

        # Bottom Tabbed Panel
        self.bottom_tabs = QTabWidget()

        self.screener_tab  = ScreenerDashboardWidget()
        self.signals_tab   = SignalsFeedWidget()
        self.trade_log_tab = TradeLogTableWidget()

        self.screener_tab.stock_selected.connect(self._on_symbol_selected)
        self.signals_tab.signal_selected.connect(self._on_symbol_selected)

        self.bottom_tabs.addTab(self.screener_tab,   "📊 Screener / Live Dashboard")
        self.bottom_tabs.addTab(self.signals_tab,    "⚡ Signals Feed & AI Analysis")
        self.bottom_tabs.addTab(self.trade_log_tab,  "📜 Simulated Trade Log")

        center_splitter.addWidget(self.bottom_tabs)
        center_splitter.setSizes([550, 300])

        work_splitter.addWidget(center_splitter)

        # Right Sidebar Splitter (Watchlist + Market Depth)
        right_splitter = QSplitter(Qt.Orientation.Vertical)

        self.watchlist_widget = WatchlistWidget()
        self.watchlist_widget.symbol_selected.connect(self._on_symbol_selected)

        self.depth_widget = MarketDepthWidget()

        right_splitter.addWidget(self.watchlist_widget)
        right_splitter.addWidget(self.depth_widget)
        right_splitter.setSizes([450, 300])

        work_splitter.addWidget(right_splitter)
        work_splitter.setSizes([42, 1150, 260])

        main_vbox.addWidget(work_splitter)

    # ------------------------------------------------------------------
    # Symbol switch — on-demand historical load (called after startup)
    # ------------------------------------------------------------------

    def _on_symbol_selected(self, symbol: str):
        if symbol != self.current_symbol:
            logger.info(f"Switching active symbol view to {symbol}")
            self.current_symbol = symbol
            self.top_bar.set_active_symbol(symbol)
            self.chart_widget.set_symbol(symbol)
            if self.provider:
                self._load_historical_chart_data(symbol, self.chart_widget.current_timeframe)

    def _on_timeframe_changed(self, timeframe: str):
        logger.info(f"Switching chart timeframe to {timeframe}")
        self.chart_widget.set_timeframe(timeframe)
        if self.provider:
            self._load_historical_chart_data(self.current_symbol, timeframe)

    def _on_sidebar_tool_triggered(self, tool_name: str):
        if tool_name == "crosshair":
            self.chart_widget.toggle_crosshair()
        elif tool_name == "zoom_in":
            self.chart_widget.zoom_in()
        elif tool_name == "zoom_out":
            self.chart_widget.zoom_out()
        elif tool_name == "reset":
            self.chart_widget.reset_view()

    def _load_historical_chart_data(self, symbol: str, timeframe: str = "1m"):
        """Fetch historical candles with timeframe interval support."""
        tf_map = {
            "1m":  ("ONE_MINUTE", 3),
            "5m":  ("FIVE_MINUTE", 3),
            "15m": ("FIFTEEN_MINUTE", 5),
            "1h":  ("ONE_HOUR", 15),
            "1D":  ("ONE_DAY", 60),
        }
        interval, days = tf_map.get(timeframe, ("ONE_MINUTE", 3))
        candles = self.provider.get_historical_candles(symbol, interval=interval, days=days)
        self._display_historical_candles(symbol, candles or [])

    def _display_historical_candles(self, symbol: str, candles: list):
        """Seed SMMA calculators and update chart widget from a candle list."""
        if not candles:
            return
        smma20_list  = []
        smma120_list = []
        s20_calc  = SMMAStreamCalculator(20)
        s120_calc = SMMAStreamCalculator(120)

        for c in candles:
            smma20_list.append(s20_calc.update(c["close"]))
            smma120_list.append(s120_calc.update(c["close"]))

        # Seed real-time stream calculators (only if engines are ready)
        if symbol in self.smma20_calcs:
            self.smma20_calcs[symbol].seed_history([c["close"] for c in candles])
            self.smma120_calcs[symbol].seed_history([c["close"] for c in candles])

        self.chart_widget.set_chart_data(candles, smma20_list, smma120_list)

    # ------------------------------------------------------------------
    # Tick path — LIGHTWEIGHT main-thread handler
    # O(1): just validates guard and enqueues into worker queue
    # ------------------------------------------------------------------

    def _on_tick_received(self, tick: TickData):
        """
        Called on the main thread when the provider emits tick_received.
        Does NO computation — immediately forwards to background worker queue.
        Guard: drop ticks that arrive before engines are wired (early startup).
        """
        if not self.storage or tick.symbol not in self.smma20_calcs:
            return

        # Dynamically update reference close price on watchlist if present in tick payload
        if getattr(tick, "prev_close", 0.0) > 0:
            self.watchlist_widget.prev_prices[tick.symbol] = tick.prev_close

        # DIAGNOSTIC: Log every tick for TATAMOTORS arriving at the main thread
        if tick.symbol == "TATAMOTORS":
            from datetime import datetime
            ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            logger.info(
                f"[UI-RECV] {ts} TATAMOTORS ltp={tick.ltp:.2f} "
                f"bid={tick.bid_price:.2f} ask={tick.ask_price:.2f} vol={tick.volume}"
            )

        # Forward directly to background worker queue (thread-safe O(1) queue.Queue)
        if hasattr(self, "_tick_processor"):
            self._tick_processor.enqueue_tick(tick)

        # Market Depth & Live Candlestick update for active symbol — O(1), stays on main thread
        if tick.symbol == self.current_symbol:
            m = self._latest_metrics.get(tick.symbol, {})
            s20 = m.get("smma20") or (self.smma20_calcs[tick.symbol].prev_smma if tick.symbol in self.smma20_calcs else None)
            s120 = m.get("smma120") or (self.smma120_calcs[tick.symbol].prev_smma if tick.symbol in self.smma120_calcs else None)

            self.chart_widget.update_live_tick(tick, smma20=s20, smma120=s120)
            self._pending_depth = {
                "sym": tick.symbol,
                "bid_p": tick.bid_price,
                "bid_q": tick.bid_qty,
                "ask_p": tick.ask_price,
                "ask_q": tick.ask_qty,
            }

    # ------------------------------------------------------------------
    # Slots wired to TickProcessorWorker signals
    # These run on the main thread (they are regular Qt slot calls).
    # They ONLY buffer data — no widget calls here.
    # ------------------------------------------------------------------

    def _on_metrics_ready(self, sym: str, metrics: dict):
        """Buffer the latest metrics per symbol (older values overwritten = free throttle)."""
        self._latest_metrics[sym] = metrics
        self._pending_metrics[sym] = metrics

    def _on_signal_event(self, crossover, verdict: str, conf: float, explanation: str):
        """Buffer crossover events — drained at next batch flush."""
        self._pending_signals.append((crossover, verdict, conf, explanation))

    def _on_trade_closed(self, closed_trade):
        """Buffer closed trades — drained at next batch flush."""
        self._pending_trades.append(closed_trade)

    def _on_worker_error(self, err_msg: str):
        """Handle background tick worker errors visually in the UI."""
        logger.error(f"[UI Alert] Worker error: {err_msg}")
        self.error_banner.setText(f"⚠️ Data Pipeline Alert: {err_msg}")
        self.error_banner.show()

    # ------------------------------------------------------------------
    # Batch flush — called every 200 ms by QTimer (main thread)
    # This is where all widget mutations happen, in one controlled burst.
    # ------------------------------------------------------------------

    def _flush_pending_updates(self):
        t0 = time.perf_counter()

        # 1. Screener + Watchlist updates
        if self._pending_metrics:
            metrics_snapshot = self._pending_metrics
            self._pending_metrics = {}
            for sym, metrics in metrics_snapshot.items():
                self.screener_tab.update_stock_metrics(sym, metrics)
                self.watchlist_widget.update_tick(sym, metrics["ltp"])

        # 2. Market Depth update for active symbol
        if self._pending_depth:
            d = self._pending_depth
            self._pending_depth = None
            self.depth_widget.update_depth(
                d["sym"], d["bid_p"], d["bid_q"], d["ask_p"], d["ask_q"]
            )

        # 3. Signal Events (Signals Feed tab + Chart Marker)
        if self._pending_signals:
            signals_snapshot = self._pending_signals
            self._pending_signals = []
            for (crossover, verdict, conf, explanation) in signals_snapshot:
                self.signals_tab.add_signal_event(crossover, verdict, conf, explanation)
                if crossover.symbol == self.current_symbol:
                    self.chart_widget.add_crossover_marker(crossover, verdict)

        # 4. Trade Log
        if self._pending_trades:
            trades_snapshot = self._pending_trades
            self._pending_trades = []
            for closed_trade in trades_snapshot:
                self.trade_log_tab.add_or_update_trade(closed_trade)

        elapsed = time.perf_counter() - t0
        if elapsed > 0.05:  # warn if a single flush takes >50ms
            logger.debug(f"[UI] Batch flush took {elapsed*1000:.1f}ms")

    # ------------------------------------------------------------------

    def _on_connection_status(self, msg: str, is_ok: bool):
        logger.info(f"Connection Status Update: {msg} (OK={is_ok})")
        if settings.DATA_SOURCE.lower() == "angelone":
            if is_ok:
                self.top_bar.set_market_status(msg, "LIVE")
                if "WebSocket Live" in msg or "Authenticated" in msg:
                    self.error_banner.hide()
            else:
                self.top_bar.set_market_status(msg, "ERROR")
                self.error_banner.setText(f"❌ LIVE CONNECTION FAILED: {msg}")
                self.error_banner.show()
        else:
            self.top_bar.set_market_status(msg, "REPLAY")

    def _on_provider_error(self, err_msg: str):
        logger.error(f"[AngelOne Error] {err_msg}")
        self.top_bar.set_market_status(err_msg, "ERROR")
        self.error_banner.setText(f"❌ Angel One Connection / Auth Alert: {err_msg}")
        self.error_banner.show()

    # ------------------------------------------------------------------
    # Override resizeEvent to keep overlay filling the window
    # ------------------------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_loading_overlay"):
            self._loading_overlay.setGeometry(
                0, 0, self.width(), self.height()
            )
            self._loading_overlay._backdrop.setGeometry(
                0, 0, self.width(), self.height()
            )

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def closeEvent(self, event):
        logger.info("Application closing. Stopping data provider and closing database…")
        # Stop batch timer first
        if hasattr(self, "_batch_timer") and self._batch_timer.isActive():
            self._batch_timer.stop()
        # Stop tick processor worker
        if hasattr(self, "_tick_processor"):
            self._tick_processor.stop()
        if hasattr(self, "_tick_thread") and self._tick_thread.isRunning():
            self._tick_thread.quit()
            self._tick_thread.wait(2000)
        # Stop startup thread if still running (e.g., close during startup)
        # Guard against RuntimeError if the thread was already deleted by deleteLater()
        try:
            if hasattr(self, "_startup_thread") and self._startup_thread.isRunning():
                self._startup_thread.quit()
                self._startup_thread.wait(2000)
        except RuntimeError:
            pass  # QThread was already deleted — expected after normal startup completion
        if self.provider:
            self.provider.stop()
        if self.storage:
            self.storage.close()
        event.accept()
