"""
startup_worker.py
-----------------
Background QThread worker for non-blocking application bootstrap.

All heavy startup operations (DB connection, ML model load, SHAP init,
historical candle generation) are executed here — off the GUI main thread —
so MainWindow.__init__ can call self.show() within milliseconds.

Signals emitted:
  progress(str)   — human-readable status updates for LoadingOverlay
  ready(dict)     — payload of constructed objects handed back to MainWindow
  failed(str)     — emitted if a critical init step raises an unrecoverable error
"""

import time
from typing import Optional, List, Dict
from PyQt6.QtCore import QObject, QThread, pyqtSignal

from config.settings import settings, get_logger
from config.constants import WATCHLIST_SYMBOLS

logger = get_logger("StartupWorker")


class StartupWorker(QObject):
    """
    Performs all blocking startup work on a background thread.

    Usage:
        self._worker = StartupWorker(current_symbol="TATAMOTORS")
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.ready.connect(self._on_startup_complete)
        self._thread.start()
    """

    # Signal: human-readable status string for the loading overlay label
    progress = pyqtSignal(str)
    # Signal: dict carrying fully-constructed objects ready for the main window
    ready = pyqtSignal(dict)
    # Signal: emitted when a non-recoverable error occurs
    failed = pyqtSignal(str)

    def __init__(self, current_symbol: str = "TATAMOTORS", parent: Optional[QObject] = None):
        super().__init__(parent)
        self.current_symbol = current_symbol

    # ------------------------------------------------------------------
    # Main worker body — runs on QThread
    # ------------------------------------------------------------------

    def run(self):
        t0 = time.perf_counter()
        payload: dict = {}

        try:
            # ── Step 1: Database Storage ───────────────────────────────
            self.progress.emit("Initialising database…")
            t_db = time.perf_counter()
            from data_layer.storage import DatabaseStorage
            storage = DatabaseStorage()
            logger.info(f"[STARTUP] DatabaseStorage ready in {time.perf_counter() - t_db:.3f}s")
            payload["storage"] = storage

            # ── Step 2: Data Provider ──────────────────────────────────
            # Use the lazy factory — AngelOneProvider (and the SmartAPI SDK
            # that calls api.ipify.org on import) is NEVER loaded unless
            # DATA_SOURCE == "angelone".
            self.progress.emit("Starting data provider…")
            t_prov = time.perf_counter()
            from data_layer import get_provider
            if settings.DATA_SOURCE == "angelone":
                logger.info("[STARTUP] Initialising Angel One SmartAPI Data Provider…")
            else:
                logger.info("[STARTUP] Initialising Replay Mode Data Provider (no network)…")
            provider = get_provider(settings.DATA_SOURCE, replay_speed=settings.REPLAY_SPEED)
            logger.info(f"[STARTUP] DataProvider ready in {time.perf_counter() - t_prov:.3f}s")
            payload["provider"] = provider

            # ── Step 3: Per-symbol indicator engines ───────────────────
            self.progress.emit("Building indicator engines…")
            t_ind = time.perf_counter()
            engines = self._build_symbol_engines()
            logger.info(f"[STARTUP] Indicator engines ready in {time.perf_counter() - t_ind:.3f}s")
            payload["engines"] = engines

            # ── Step 4: ML Inference Engine (heaviest step) ────────────
            self.progress.emit("Loading AI/ML model (may take a few seconds)…")
            t_ml = time.perf_counter()
            ml_engine = self._load_ml_engine_with_timeout(timeout_seconds=10)
            logger.info(f"[STARTUP] ML engine ready in {time.perf_counter() - t_ml:.3f}s")
            payload["ml_engine"] = ml_engine

            # ── Step 5: Pre-fetch historical candle data for ALL symbols ──
            self.progress.emit("Fetching historical chart data for all watchlist symbols…")
            t_hist = time.perf_counter()
            all_historical = {}
            for s in WATCHLIST_SYMBOLS:
                sym = s["symbol"]
                try:
                    c_data = provider.get_historical_candles(sym, days=5) or []
                    all_historical[sym] = c_data
                    if c_data:
                        closes = [c["close"] for c in c_data]
                        engines["smma20_calcs"][sym].seed_history(closes)
                        engines["smma120_calcs"][sym].seed_history(closes)
                    if settings.DATA_SOURCE == "angelone":
                        time.sleep(0.35)
                except Exception as ex:
                    logger.warning(f"Failed to fetch historical candles for {sym}: {ex}")
                    all_historical[sym] = []

            logger.info(
                f"[STARTUP] Pre-fetched historical candles for {len(all_historical)} symbols "
                f"(current={len(all_historical.get(self.current_symbol, []))} bars) "
                f"in {time.perf_counter() - t_hist:.3f}s"
            )
            payload["all_historical_candles"] = all_historical
            payload["historical_candles"] = all_historical.get(self.current_symbol, [])

            # ── Step 6: Fetch previous close prices for Watchlist ─────
            self.progress.emit("Fetching previous session close prices…")
            prev_closes = {}
            for s in WATCHLIST_SYMBOLS:
                sym = s["symbol"]
                try:
                    prev_closes[sym] = provider.get_previous_close(sym)
                    if settings.DATA_SOURCE == "angelone":
                        time.sleep(0.35)
                except Exception as ex:
                    logger.warning(f"Failed to fetch previous close for {sym}: {ex}")
            payload["previous_closes"] = prev_closes

            # ── Done ───────────────────────────────────────────────────
            total = time.perf_counter() - t0
            logger.info(f"[STARTUP] Background bootstrap complete in {total:.3f}s")
            self.progress.emit("Ready!")
            self.ready.emit(payload)

        except Exception as exc:
            msg = f"Startup failed: {exc}"
            logger.exception(msg)
            self.failed.emit(msg)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_symbol_engines(self) -> dict:
        """Build per-symbol indicator/signal/feature objects (pure Python, fast)."""
        from indicators import SMMAStreamCalculator, ETQTracker, AvgPriceTracker, LiquidityFilter
        from signals import CrossoverDetector, TradeSimulator
        from ml import FeatureExtractor

        smma20_calcs = {}
        smma120_calcs = {}
        etq_trackers = {}
        avg_price_trackers = {}
        liquidity_filters = {}
        crossover_detectors = {}
        feature_extractors = {}
        trade_simulators = {}

        for s in WATCHLIST_SYMBOLS:
            sym = s["symbol"]
            smma20_calcs[sym] = SMMAStreamCalculator(20)
            smma120_calcs[sym] = SMMAStreamCalculator(120)
            etq_trackers[sym] = ETQTracker([5, 20, 60])
            avg_price_trackers[sym] = AvgPriceTracker([20, 60])
            liquidity_filters[sym] = LiquidityFilter()
            crossover_detectors[sym] = CrossoverDetector(sym)
            feature_extractors[sym] = FeatureExtractor()
            trade_simulators[sym] = TradeSimulator()

        return {
            "smma20_calcs": smma20_calcs,
            "smma120_calcs": smma120_calcs,
            "etq_trackers": etq_trackers,
            "avg_price_trackers": avg_price_trackers,
            "liquidity_filters": liquidity_filters,
            "crossover_detectors": crossover_detectors,
            "feature_extractors": feature_extractors,
            "trade_simulators": trade_simulators,
        }

    def _load_ml_engine_with_timeout(self, timeout_seconds: float = 10):
        """
        Load CrossoverInferenceEngine on a sub-thread-pool thread with a hard
        timeout. Falls back gracefully to the rule-based engine if time exceeds
        the limit or the model file is missing / corrupt.
        """
        import concurrent.futures
        from ml import CrossoverInferenceEngine

        def _load():
            return CrossoverInferenceEngine()

        with concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="MLLoad") as ex:
            future = ex.submit(_load)
            try:
                engine = future.result(timeout=timeout_seconds)
                return engine
            except concurrent.futures.TimeoutError:
                logger.warning(
                    f"[STARTUP] ML model load timed out after {timeout_seconds}s — "
                    "falling back to rule-based inference engine."
                )
                future.cancel()
                # Return a fresh engine; if model load timed out it will use rule-based fallback
                engine = CrossoverInferenceEngine.__new__(CrossoverInferenceEngine)
                engine.model_path = None
                engine.model = None
                engine.scaler = None
                from ml.trainer import FEATURE_COLUMNS
                engine.feature_names = FEATURE_COLUMNS
                engine.shap_explainer = None
                engine.data_source_type = "Fallback/Rule-Based"
                return engine
            except Exception as exc:
                logger.error(f"[STARTUP] ML engine load error: {exc} — using rule-based fallback.")
                engine = CrossoverInferenceEngine.__new__(CrossoverInferenceEngine)
                engine.model_path = None
                engine.model = None
                engine.scaler = None
                from ml.trainer import FEATURE_COLUMNS
                engine.feature_names = FEATURE_COLUMNS
                engine.shap_explainer = None
                engine.data_source_type = "Fallback/Rule-Based"
                return engine
