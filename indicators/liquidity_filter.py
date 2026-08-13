from typing import Dict, Any
from config.constants import SCREENER_LIMITS
from data_layer.base_provider import TickData

class LiquidityFilter:
    """
    Screens stocks based on LTP range (₹30 - ₹500) and Liquidity criteria
    (Bid Qty > 10,00,000 AND Ask Qty > 10,00,000).
    """
    def __init__(self,
                 min_price: float = SCREENER_LIMITS["MIN_PRICE"],
                 max_price: float = SCREENER_LIMITS["MAX_PRICE"],
                 min_bid_qty: int = SCREENER_LIMITS["MIN_BID_QTY"],
                 min_ask_qty: int = SCREENER_LIMITS["MIN_ASK_QTY"]):
        self.min_price = min_price
        self.max_price = max_price
        self.min_bid_qty = min_bid_qty
        self.min_ask_qty = min_ask_qty

    def is_price_screened(self, ltp: float) -> bool:
        """Check if price falls within ₹30 and ₹500."""
        return self.min_price <= ltp <= self.max_price

    def is_liquid(self, bid_qty: int, ask_qty: int) -> bool:
        """Check if both bid & ask quantity exceed 1,000,000 (10 Lakhs)."""
        return bid_qty >= self.min_bid_qty and ask_qty >= self.min_ask_qty

    def evaluate_tick(self, tick: TickData) -> Dict[str, bool]:
        """
        Returns boolean flags for price screening and liquidity requirements.
        """
        price_pass = self.is_price_screened(tick.ltp)
        liquidity_pass = self.is_liquid(tick.bid_qty, tick.ask_qty)
        return {
            "price_screened": price_pass,
            "liquidity_passed": liquidity_pass,
            "overall_pass": price_pass and liquidity_pass
        }
