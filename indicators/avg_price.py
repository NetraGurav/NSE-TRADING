from collections import deque
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

class AvgPriceTracker:
    """
    Calculates rolling Average Last Traded Price (LTP) over 20 and 60-minute windows.
    """
    def __init__(self, windows_minutes: List[int] = [20, 60]):
        self.windows_minutes = sorted(windows_minutes)
        self.buffer: deque[Tuple[datetime, float]] = deque()  # (timestamp, ltp)

    def add_tick(self, ts: datetime, ltp: float):
        self.buffer.append((ts, ltp))
        self._prune_old_entries(ts)

    def _prune_old_entries(self, current_ts: datetime):
        max_window = timedelta(minutes=max(self.windows_minutes))
        cutoff = current_ts - max_window
        while self.buffer and self.buffer[0][0] < cutoff:
            self.buffer.popleft()

    def get_avg_price(self, current_ts: datetime) -> Dict[int, float]:
        """
        Returns dict mapping window_minutes -> avg LTP over that window.
        Example: {20: 345.50, 60: 342.10}
        """
        self._prune_old_entries(current_ts)
        sums = {w: 0.0 for w in self.windows_minutes}
        counts = {w: 0 for w in self.windows_minutes}

        for ts, ltp in reversed(self.buffer):
            age_mins = (current_ts - ts).total_seconds() / 60.0
            for w in self.windows_minutes:
                if age_mins <= w:
                    sums[w] += ltp
                    counts[w] += 1

        averages = {}
        for w in self.windows_minutes:
            averages[w] = round(sums[w] / counts[w], 2) if counts[w] > 0 else 0.0
        return averages
