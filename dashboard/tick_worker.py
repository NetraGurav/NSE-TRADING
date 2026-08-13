"""
dashboard/tick_worker.py
------------------------
Background QThread worker for per-tick computation.

The main thread emits raw TickData → processed_tick signal.
This keeps the Qt event loop free for input events.

Pipeline (runs on background thread):
  - SMMA(20) and SMMA(120) stream update
  - ETQ / AvgPrice tracker update
  - Liquidity filter evaluation
  - Crossover detection
  - (If crossover) Feature extraction + ML inference
  - DB persistence of ticks, signals, trades

The worker emits two signals back to the main thread:
  metrics_ready(sym, metrics_dict)       — for screener table / watchlist
  signal_event(crossover, verdict, ...)  — for signals tab, chart marker, trade log
"""

import time
import queue
import logging
from typing import Dict, Optional, Any
from PyQt6.QtCore import QObject, QThread, pyqtSignal
from config.constants import SCREENER_LIMITS

logger = logging.getLogger("TickWorker")


class TickProcessorWorker(QObject):
    """
    Consumes TickData objects from an internal queue on a background thread.
    Performs all CPU-heavy work (indicator update, crossover, ML) off the GUI thread.
    Results are emitted as Qt signals, which Qt delivers via the event loop — 
    the main thread picks them up without blocking.
    """

    # Emitted after every tick's indicator computation
    metrics_ready = pyqtSignal(str, dict)   # (symbol, metrics_dict)

    # Emitted when a crossover event fires and ML inference completes
    signal_event = pyqtSignal(object, str, float, str)   # (crossover, verdict, conf, explanation)

    # Emitted when a trade is closed by the simulator
    trade_closed = pyqtSignal(object)   # closed TradeResult

    # Emitted on unrecoverable error
    error = pyqtSignal(str)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._queue: queue.Queue = queue.Queue(maxsize=2000)
        self._running = False

        # All engines set via wire_engines() after startup
        self.storage = None
        self.ml_engine = None
        self.smma20_calcs: Dict = {}
        self.smma120_calcs: Dict = {}
        self.etq_trackers: Dict = {}
        self.avg_price_trackers: Dict = {}
        self.liquidity_filters: Dict = {}
        self.crossover_detectors: Dict = {}
        self.feature_extractors: Dict = {}
        self.trade_simulators: Dict = {}

        # Per-symbol tick counters for throttled diagnostic logging
        self._liquidity_log_counters: Dict[str, int] = {}
        # Log thresholds once at startup
        logger.info(
            f"[TickWorker] Liquidity thresholds: "
            f"MIN_BID_QTY={SCREENER_LIMITS['MIN_BID_QTY']:,}  "
            f"MIN_ASK_QTY={SCREENER_LIMITS['MIN_ASK_QTY']:,}"
        )

    # ------------------------------------------------------------------
    # Called from main thread to wire up engines after startup
    # ------------------------------------------------------------------

    def wire_engines(self, storage, ml_engine, engines: Dict):
        """Assign all pre-built engines. Thread-safe (called before run())."""
        self.storage = storage
        self.ml_engine = ml_engine
        self.smma20_calcs        = engines["smma20_calcs"]
        self.smma120_calcs       = engines["smma120_calcs"]
        self.etq_trackers        = engines["etq_trackers"]
        self.avg_price_trackers  = engines["avg_price_trackers"]
        self.liquidity_filters   = engines["liquidity_filters"]
        self.crossover_detectors = engines["crossover_detectors"]
        self.feature_extractors  = engines["feature_extractors"]
        self.trade_simulators    = engines["trade_simulators"]

    def enqueue_tick(self, tick) -> bool:
        """
        Called from the main thread (via Qt signal → slot) to push a tick.
        Non-blocking: drops the tick if the queue is at capacity (backpressure).
        Returns True if enqueued, False if dropped.
        """
        try:
            self._queue.put_nowait(tick)
            return True
        except queue.Full:
            logger.debug("Tick queue full — dropping oldest tick")
            try:
                self._queue.get_nowait()  # discard oldest
                self._queue.put_nowait(tick)
            except Exception:
                pass
            return False

    def stop(self):
        self._running = False
        # Unblock the queue.get() call with a sentinel
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Main worker body — runs on QThread (NOT the GUI thread)
    # ------------------------------------------------------------------

    def run(self):
        logger.info("[TickWorker] Background tick processor started.")
        self._running = True

        while self._running:
            try:
                tick = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if tick is None:
                break  # sentinel → shutdown

            self._process_tick(tick)

        logger.info("[TickWorker] Background tick processor stopped.")

    # ------------------------------------------------------------------
    # Per-tick pipeline
    # ------------------------------------------------------------------

    def _process_tick(self, tick):
        try:
            sym = tick.symbol
            ts = tick.timestamp

            if sym not in self.smma20_calcs:
                return

            # 1. Persist raw tick
            try:
                if self.storage:
                    self.storage.save_tick(tick.to_dict())
            except Exception as exc:
                logger.error(f"[TickWorker] DB save_tick error: {exc}")

            # 2. Indicator computation
            s20  = self.smma20_calcs[sym].update(tick.ltp)
            s120 = self.smma120_calcs[sym].update(tick.ltp)
            self.etq_trackers[sym].add_execution(ts, tick.ltq)
            self.avg_price_trackers[sym].add_tick(ts, tick.ltp)
            self.feature_extractors[sym].add_tick(tick)

            etq_dict  = self.etq_trackers[sym].get_etq(ts)
            avg_dict  = self.avg_price_trackers[sym].get_avg_price(ts)
            eval_res  = self.liquidity_filters[sym].evaluate_tick(tick)

            # Throttled liquidity diagnostic: log raw quantities every 50 ticks per symbol
            self._liquidity_log_counters[sym] = self._liquidity_log_counters.get(sym, 0) + 1
            if self._liquidity_log_counters[sym] % 50 == 1:
                min_qty = SCREENER_LIMITS["MIN_BID_QTY"]
                logger.info(
                    f"[LIQUID-DIAG] {sym:<12} "
                    f"bid_qty={tick.bid_qty:>12,}  ask_qty={tick.ask_qty:>12,}  "
                    f"threshold={min_qty:,}  "
                    f"bid_pass={'YES' if tick.bid_qty >= min_qty else 'NO '}  "
                    f"ask_pass={'YES' if tick.ask_qty >= min_qty else 'NO '}  "
                    f"liquid_pass={eval_res['liquidity_passed']}  "
                    f"ltp={tick.ltp:.2f}"
                )

            # 3. Emit lightweight metrics dict (screener table + watchlist update)
            metrics = {
                "ltp":         tick.ltp,
                "bid_price":   tick.bid_price,
                "bid_qty":     tick.bid_qty,
                "ask_price":   tick.ask_price,
                "ask_qty":     tick.ask_qty,
                "price_pass":  eval_res["price_screened"],
                "liquid_pass": eval_res["liquidity_passed"],
                "smma20":      s20,
                "smma120":     s120,
                "etq":         etq_dict,
                "avg_price":   avg_dict,
                # carry-through fields for watchlist
                "_tick_ltp":   tick.ltp,
                "_bid_price":  tick.bid_price,
                "_bid_qty":    tick.bid_qty,
                "_ask_price":  tick.ask_price,
                "_ask_qty":    tick.ask_qty,
            }
            self.metrics_ready.emit(sym, metrics)

            # 4. Crossover detection (may trigger ML inference)
            crossover = self.crossover_detectors[sym].process_update(ts, tick.ltp, s20, s120)
            if not crossover:
                return
        except Exception as exc:
            logger.exception(f"[TickWorker] Error in _process_tick for {tick.symbol}: {exc}")
            self.error.emit(f"Tick processing failure on {tick.symbol}: {exc}")
            return

        # 5. Feature extraction + ML inference
        try:
            feats = self.feature_extractors[sym].extract_features(
                event=crossover,
                current_tick=tick,
                etq_5m=etq_dict.get(5, 0),
                etq_20m=etq_dict.get(20, 0),
                etq_60m=etq_dict.get(60, 0),
            )
            verdict, conf, explanation = self.ml_engine.evaluate_crossover(feats)
        except Exception as exc:
            logger.error(f"[TickWorker] ML inference error for {sym}: {exc}")
            verdict, conf, explanation = "REJECT", 0.0, "ML error"

        # 6. Persist signal
        try:
            if self.storage:
                sig_dict = {
                    "signal_id":     crossover.signal_id,
                    "symbol":        crossover.symbol,
                    "timestamp":     crossover.timestamp,
                    "signal_type":   crossover.signal_type,
                    "ltp":           crossover.ltp,
                    "smma20":        crossover.smma20,
                    "smma120":       crossover.smma120,
                    "ml_prediction": verdict,
                    "confidence":    conf,
                    "explanation":   explanation,
                }
                self.storage.save_signal(sig_dict)
        except Exception as exc:
            logger.error(f"[TickWorker] DB save_signal error: {exc}")

        # 7. Trade simulator
        try:
            closed_trade = self.trade_simulators[sym].on_crossover_signal(
                crossover, ml_verdict=verdict
            )
            if closed_trade:
                if self.storage:
                    trade_dict = {
                        "trade_id":    closed_trade.trade_id,
                        "symbol":      closed_trade.symbol,
                        "signal_type": closed_trade.signal_type,
                        "entry_time":  closed_trade.entry_time,
                        "entry_price": closed_trade.entry_price,
                        "exit_time":   closed_trade.exit_time,
                        "exit_price":  closed_trade.exit_price,
                        "pnl":         closed_trade.pnl,
                        "pnl_pct":     closed_trade.pnl_pct,
                        "ml_verdict":  closed_trade.ml_verdict,
                    }
                    self.storage.save_trade_log(trade_dict)
                self.trade_closed.emit(closed_trade)
        except Exception as exc:
            logger.error(f"[TickWorker] TradeSimulator error for {sym}: {exc}")

        # 8. Emit signal event for UI (Signals Feed + Chart Marker)
        self.signal_event.emit(crossover, verdict, conf, explanation)
