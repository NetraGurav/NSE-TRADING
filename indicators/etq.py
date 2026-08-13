from collections import deque
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

class ETQTracker:
    """
    Tracks rolling Exchange Traded Quantity (ETQ) for 5, 20, and 60-minute windows.
    """
    def __init__(self, windows_minutes: List[int] = [5, 20, 60]):
        self.windows_minutes = sorted(windows_minutes)
        self.buffer: deque[Tuple[datetime, int]] = deque()  # (timestamp, ltq)

    def add_execution(self, ts: datetime, ltq: int):
        """Add a tick execution to rolling window buffer."""
        self.buffer.append((ts, ltq))
        self._prune_old_entries(ts)

    def _prune_old_entries(self, current_ts: datetime):
        """Prune entries older than maximum window (60 mins)."""
        max_window = timedelta(minutes=max(self.windows_minutes))
        cutoff = current_ts - max_window
        while self.buffer and self.buffer[0][0] < cutoff:
            self.buffer.popleft()

    def get_etq(self, current_ts: datetime) -> Dict[int, int]:
        """
        Returns dict mapping window_minutes -> sum of LTQ executed in that window.
        Example: {5: 154000, 20: 520000, 60: 1890000}
        """
        self._prune_old_entries(current_ts)
        totals = {w: 0 for w in self.windows_minutes}

        for ts, ltq in reversed(self.buffer):
            age_mins = (current_ts - ts).total_seconds() / 60.0
            for w in self.windows_minutes:
                if age_mins <= w:
                    totals[w] += ltq

        return totals
