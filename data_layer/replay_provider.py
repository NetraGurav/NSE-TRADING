import time
import math
import random
import threading
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from config.settings import settings, get_logger
from config.constants import WATCHLIST_SYMBOLS
from data_layer.base_provider import BaseDataProvider, TickData

logger = get_logger("ReplayProvider")

class ReplayProvider(BaseDataProvider):
    """
    Development/Demo Replay Provider that reads historical tick data or generates
    realistic streamable market ticks at controllable speeds.
    """
    def __init__(self, symbols: Optional[List[Dict]] = None, replay_speed: float = 5.0):
        super().__init__()
        self.symbols = symbols if symbols else WATCHLIST_SYMBOLS
        self.replay_speed = replay_speed
        self._worker_thread = None
        self._paused = False

        # Internal state for realistic stock data generation
        self._stock_state = {}
        for s in self.symbols:
            sym = s["symbol"]
            # Assign varied base prices around ₹30 to ₹500 range
            if sym == "TATAMOTORS": base_p = 340.0
            elif sym == "SBIN": base_p = 480.0
            elif sym == "GMRINFRA": base_p = 85.0
            elif sym == "IDEA": base_p = 35.0
            elif sym == "SUZLON": base_p = 45.0
            elif sym == "PNB": base_p = 95.0
            elif sym == "IDFCFIRSTB": base_p = 75.0
            elif sym == "ICICIBANK": base_p = 490.0
            else: base_p = 150.0

            self._stock_state[sym] = {
                "price": base_p,
                "trend": random.choice([-1.0, 1.0]),
                "step": 0,
                "base_vol": random.randint(500, 5000)
            }

    def set_speed(self, speed: float):
        """Update playback speed dynamically."""
        self.replay_speed = max(0.1, speed)
        logger.info(f"Replay speed updated to {self.replay_speed}x")

    def start(self):
        """Start the replay loop thread."""
        self.is_running = True
        self.connection_status.emit("Replay Running", True)
        self._worker_thread = threading.Thread(target=self._replay_loop, daemon=True)
        self._worker_thread.start()

    def stop(self):
        """Stop replay."""
        self.is_running = False
        self.connection_status.emit("Replay Stopped", False)

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False

    def _replay_loop(self):
        logger.info(f"Starting Replay loop at {self.replay_speed}x speed.")
        curr_time = datetime.now() - timedelta(hours=2)

        while self.is_running:
            if self._paused:
                time.sleep(0.2)
                continue

            curr_time += timedelta(seconds=1)

            # Emit ticks for each symbol in sequence
            for s in self.symbols:
                sym = s["symbol"]
                st = self._stock_state[sym]
                st["step"] += 1

                # Every 30 steps, fluctuate trend to generate organic SMMA crossovers
                if st["step"] % random.randint(25, 45) == 0:
                    st["trend"] *= -1.0

                # Simulate realistic small random price walk (0.005% to 0.02% per tick)
                delta_pct = (st["trend"] * 0.00015) + (random.uniform(-0.0001, 0.0001))
                st["price"] = max(10.0, round(st["price"] * (1.0 + delta_pct), 2))

                # LTQ simulation with occasional sudden LTQ volume surges
                ltq = random.randint(100, 3000)
                if random.random() < 0.12:  # 12% chance of volume surge
                    ltq *= random.randint(5, 20)

                # High liquidity simulation (>1M bid/ask qty for high liquidity filter test)
                if sym in ["TATAMOTORS", "SBIN", "GMRINFRA", "IDEA", "SUZLON", "PNB"]:
                    bid_qty = random.randint(1_200_000, 3_500_000)
                    ask_qty = random.randint(1_100_000, 3_200_000)
                else:
                    bid_qty = random.randint(200_000, 900_000)
                    ask_qty = random.randint(150_000, 850_000)

                spread = round(st["price"] * 0.0005, 2)
                bid_p = round(st["price"] - (spread / 2), 2)
                ask_p = round(st["price"] + (spread / 2), 2)

                tick = TickData(
                    symbol=sym,
                    ltp=st["price"],
                    ltq=ltq,
                    bid_price=bid_p,
                    bid_qty=bid_qty,
                    ask_price=ask_p,
                    ask_qty=ask_qty,
                    timestamp=curr_time,
                    volume=st["base_vol"] + (st["step"] * 150)
                )

                self.tick_received.emit(tick)

            # Sleep time based on replay speed setting
            sleep_delay = max(0.01, 1.0 / self.replay_speed)
            time.sleep(sleep_delay)

    def get_historical_candles(self, symbol: str, interval: str = "ONE_MINUTE", days: int = 5) -> List[Dict]:
        """Generate realistic synthetic historical candles using NumPy vectorised ops."""
        t0 = time.perf_counter()
        total_minutes = days * 375  # ~375 trading mins per day
        base_p = self._stock_state.get(symbol, {}).get("price", 150.0)

        # ── NumPy vectorised candle generation (replaces Python for-loop) ──
        rng = np.random.default_rng()  # thread-safe RNG
        idx = np.arange(total_minutes, dtype=np.float64)

        # Price walk: sine-wave drift + Gaussian noise
        changes = np.sin(idx / 15.0) * 0.4 + rng.uniform(-0.3, 0.3, total_minutes)
        # Cumulative sum starting from base_p to get close prices
        close_arr = np.maximum(5.0, base_p + np.cumsum(changes))
        open_arr = np.roll(close_arr, 1)  # open = prev close
        open_arr[0] = base_p

        high_wicks = rng.uniform(0.05, 0.4, total_minutes)
        low_wicks = rng.uniform(0.05, 0.4, total_minutes)
        high_arr = np.maximum(open_arr, close_arr) + high_wicks
        low_arr = np.minimum(open_arr, close_arr) - low_wicks
        vol_arr = rng.integers(5000, 50000, total_minutes)

        start_time = datetime.now() - timedelta(minutes=total_minutes)
        timestamps = [
            (start_time + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
            for i in range(total_minutes)
        ]

        candles = [
            {
                "timestamp": timestamps[i],
                "open":  round(float(open_arr[i]),  2),
                "high":  round(float(high_arr[i]),  2),
                "low":   round(float(low_arr[i]),   2),
                "close": round(float(close_arr[i]), 2),
                "volume": int(vol_arr[i]),
            }
            for i in range(total_minutes)
        ]

        logger.info(
            f"[ReplayProvider] Generated {total_minutes} historical candles for {symbol} "
            f"in {time.perf_counter() - t0:.3f}s"
        )
        return candles

    def get_previous_close(self, symbol: str) -> float:
        """Return simulated reference close price for replay provider."""
        st = self._stock_state.get(symbol, {})
        base_p = st.get("price", 150.0)
        # Apply a subtle reference shift so Chg% is non-zero in replay mode
        return round(base_p * 0.995, 2)
