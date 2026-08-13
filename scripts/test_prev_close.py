import sys
import time

sys.path.insert(0, r"c:\Users\Prasad\.gemini\antigravity\scratch")

from config.settings import settings, get_logger
from config.constants import WATCHLIST_SYMBOLS
from data_layer.angel_one_provider import AngelOneProvider

logger = get_logger("TestPrevClose")

def main():
    print("Testing AngelOneProvider.get_previous_close() for all symbols...")
    provider = AngelOneProvider()
    if not provider.authenticate():
        print("Authentication FAILED!")
        return

    for s in WATCHLIST_SYMBOLS:
        sym = s["symbol"]
        try:
            prev_c = provider.get_previous_close(sym)
            historical = provider.get_historical_candles(sym, interval="ONE_DAY", days=5)
            candles_len = len(historical) if historical else 0
            print(f"  {sym:12s} -> Prev Close: {prev_c:.2f} (Daily candles fetched: {candles_len})")
        except Exception as e:
            print(f"  {sym:12s} -> ERROR: {e}")

if __name__ == "__main__":
    main()
