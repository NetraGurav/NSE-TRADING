import sys
import os

# Ensure scratch directory is in pythonpath
sys.path.insert(0, r"c:\Users\Prasad\.gemini\antigravity\scratch")

from config.constants import WATCHLIST_SYMBOLS
from data_layer.replay_provider import ReplayProvider

def test_verification():
    print("Testing Watchlist Symbols Configuration:")
    suzlon = next((s for s in WATCHLIST_SYMBOLS if s["symbol"] == "SUZLON"), None)
    print("SUZLON token configuration:", suzlon)
    assert suzlon and suzlon["token"] == "12018", "SUZLON token mismatch!"

    print("\nTesting ReplayProvider previous close resolution:")
    rp = ReplayProvider()
    for s in WATCHLIST_SYMBOLS:
        sym = s["symbol"]
        prev_c = rp.get_previous_close(sym)
        print(f"  {sym:12s} Previous Close: Rs. {prev_c:.2f}")
        assert prev_c > 0, f"Previous close for {sym} should be > 0"

    print("\nAll automated checks passed successfully!")

if __name__ == "__main__":
    test_verification()
