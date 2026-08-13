from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from PyQt6.QtCore import QObject, pyqtSignal

@dataclass
class TickData:
    symbol: str
    ltp: float
    ltq: int
    bid_price: float
    bid_qty: int
    ask_price: float
    ask_qty: int
    timestamp: datetime
    volume: Optional[int] = 0
    prev_close: Optional[float] = 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "ltp": self.ltp,
            "ltq": self.ltq,
            "bid_price": self.bid_price,
            "bid_qty": self.bid_qty,
            "ask_price": self.ask_price,
            "ask_qty": self.ask_qty,
            "timestamp": self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else self.timestamp,
            "volume": self.volume,
            "prev_close": self.prev_close
        }

class BaseDataProvider(QObject):
    """
    Abstract Base Data Provider emitting normalized TickData events via Qt Signals.
    """
    tick_received = pyqtSignal(TickData)
    connection_status = pyqtSignal(str, bool)  # (status_message, is_connected)
    error_occurred = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.is_running = False

    def start(self):
        raise NotImplementedError

    def stop(self):
        raise NotImplementedError

    def get_historical_candles(self, symbol: str, interval: str, days: int = 5):
        raise NotImplementedError

    def get_previous_close(self, symbol: str) -> float:
        """Return reference close price from previous trading session."""
        return 0.0
