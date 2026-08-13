import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional, List
from config.settings import get_logger
from signals.crossover import CrossoverEvent

logger = get_logger("TradeSimulator")

@dataclass
class TradeRecord:
    trade_id: str
    symbol: str
    signal_type: str  # "BUY" or "SELL"
    entry_time: datetime
    entry_price: float
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl: Optional[float] = None
    pnl_pct: Optional[float] = None
    ml_verdict: str = "PENDING"  # "ACCEPT" or "AVOID"

class TradeSimulator:
    """
    Simulates trades based on SMMA Crossovers.
    - Buy Trade: entry = LTP at Buy Signal, exit = LTP when SMMA(20) crosses below SMMA(120).
    - Sell Trade: entry = LTP at Sell Signal, exit = LTP when SMMA(20) crosses above SMMA(120).
    - Profit/Loss:
        Buy P/L = Exit LTP - Entry LTP
        Sell P/L = Entry LTP - Exit LTP
    """
    def __init__(self):
        self.active_trades: Dict[str, TradeRecord] = {}  # symbol -> TradeRecord
        self.closed_trades: List[TradeRecord] = []

    def on_crossover_signal(self, event: CrossoverEvent, ml_verdict: str = "ACCEPT") -> Optional[TradeRecord]:
        """
        Process a new crossover event, closing any active opposite trade and opening a new trade.
        """
        symbol = event.symbol
        closed_trade = None

        # Check if there is an active trade for this symbol
        if symbol in self.active_trades:
            active = self.active_trades[symbol]
            # Close existing position if signal type flips
            if (active.signal_type == "BUY" and event.signal_type == "SELL") or \
               (active.signal_type == "SELL" and event.signal_type == "BUY"):
                
                active.exit_time = event.timestamp
                active.exit_price = event.ltp

                if active.signal_type == "BUY":
                    active.pnl = round(event.ltp - active.entry_price, 2)
                else:  # SELL
                    active.pnl = round(active.entry_price - event.ltp, 2)

                active.pnl_pct = round((active.pnl / active.entry_price) * 100.0, 2)
                closed_trade = active
                self.closed_trades.append(active)
                del self.active_trades[symbol]
                logger.info(f"Closed {active.signal_type} Trade for {symbol}: Entry={active.entry_price}, Exit={event.ltp}, P/L={active.pnl}")

        # Open new trade record
        new_trade = TradeRecord(
            trade_id=str(uuid.uuid4())[:8],
            symbol=symbol,
            signal_type=event.signal_type,
            entry_time=event.timestamp,
            entry_price=event.ltp,
            ml_verdict=ml_verdict
        )
        self.active_trades[symbol] = new_trade
        logger.info(f"Opened new {event.signal_type} Trade for {symbol} at {event.ltp} (ML: {ml_verdict})")

        return closed_trade
