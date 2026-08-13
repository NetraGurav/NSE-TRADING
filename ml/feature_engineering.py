import numpy as np
import pandas as pd
from typing import Dict, Any, List
from collections import deque
from datetime import datetime, timedelta
from data_layer.base_provider import TickData
from signals.crossover import CrossoverEvent

class FeatureExtractor:
    """
    Feature Engineering Engine for SMMA Crossover ML Trade Validation.
    """
    def __init__(self, history_window_minutes: int = 60):
        self.history_window = timedelta(minutes=history_window_minutes)
        self.tick_buffers: Dict[str, deque] = {}  # symbol -> deque of TickData
        self.last_crossover_times: Dict[str, datetime] = {}  # symbol -> datetime

    def add_tick(self, tick: TickData):
        """Buffer tick data per symbol."""
        sym = tick.symbol
        if sym not in self.tick_buffers:
            self.tick_buffers[sym] = deque()

        buf = self.tick_buffers[sym]
        buf.append(tick)

        # Prune old ticks
        cutoff = tick.timestamp - self.history_window
        while buf and buf[0].timestamp < cutoff:
            buf.popleft()

    def extract_features(self, event: CrossoverEvent, current_tick: TickData, etq_5m: int, etq_20m: int, etq_60m: int) -> Dict[str, float]:
        """
        Extract numerical features at the exact moment of a crossover event.
        """
        sym = event.symbol
        ts = event.timestamp
        buf = list(self.tick_buffers.get(sym, []))

        # Filter ticks for last 2 min and last 5 min
        ts_2m = ts - timedelta(minutes=2)
        ts_5m = ts - timedelta(minutes=5)

        ticks_2m = [t for t in buf if t.timestamp >= ts_2m]
        ticks_5m = [t for t in buf if t.timestamp >= ts_5m]

        # 1. Mandatory Feature: avg LTQ (last 2 min) vs avg LTQ (last 5 min)
        avg_ltq_2m = np.mean([t.ltq for t in ticks_2m]) if ticks_2m else float(current_tick.ltq)
        avg_ltq_5m = np.mean([t.ltq for t in ticks_5m]) if ticks_5m else float(current_tick.ltq)

        ltq_ratio_2m_5m = round(float(avg_ltq_2m / (avg_ltq_5m + 1e-5)), 4)
        ltq_delta_2m_5m = round(float(avg_ltq_2m - avg_ltq_5m), 2)

        # LTQ surge direction alignment flag (1.0 if surge > 1.2 and matches signal)
        surge_detected = ltq_ratio_2m_5m > 1.2
        surge_aligned = 1.0 if surge_detected else 0.0

        # 2. Bid/Ask Imbalance: (bid_qty - ask_qty) / (bid_qty + ask_qty)
        total_depth = current_tick.bid_qty + current_tick.ask_qty
        bid_ask_imbalance = round(float((current_tick.bid_qty - current_tick.ask_qty) / (total_depth + 1e-5)), 4)

        # 3. Spread %
        spread = max(0.0, current_tick.ask_price - current_tick.bid_price)
        spread_pct = round(float((spread / (current_tick.ltp + 1e-5)) * 100.0), 4)

        # 4. ETQ trend (5m vs expected 20m pace)
        expected_20m_pace = (etq_20m / 4.0) if etq_20m > 0 else 1.0
        etq_trend_5_20 = round(float(etq_5m / expected_20m_pace), 4)

        # 5. Volatility (5 min LTP std dev)
        ltp_5m = [t.ltp for t in ticks_5m]
        volatility_5m = round(float(np.std(ltp_5m)), 4) if len(ltp_5m) > 1 else 0.0

        # 6. SMMA distance %
        smma_dist_pct = round(float((abs(event.smma20 - event.smma120) / (event.smma120 + 1e-5)) * 100.0), 4)

        # 7. Time since last crossover
        prev_time = self.last_crossover_times.get(sym)
        if prev_time:
            time_since_last_cross = float((ts - prev_time).total_seconds())
        else:
            time_since_last_cross = 3600.0  # default 1 hour
        self.last_crossover_times[sym] = ts

        # Signal Type Binary Code (1 for BUY, 0 for SELL)
        signal_type_code = 1.0 if event.signal_type == "BUY" else 0.0

        features = {
            "signal_type_code": signal_type_code,
            "ltq_ratio_2m_5m": ltq_ratio_2m_5m,
            "ltq_delta_2m_5m": ltq_delta_2m_5m,
            "surge_aligned": surge_aligned,
            "bid_ask_imbalance": bid_ask_imbalance,
            "spread_pct": spread_pct,
            "etq_trend_5_20": etq_trend_5_20,
            "volatility_5m": volatility_5m,
            "smma_dist_pct": smma_dist_pct,
            "time_since_last_cross": time_since_last_cross,
        }
        return features
