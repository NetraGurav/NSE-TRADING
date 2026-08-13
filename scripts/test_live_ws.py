import sys
import os
import time
from datetime import datetime

sys.path.insert(0, r"c:\Users\Prasad\.gemini\antigravity\scratch")

from config.settings import settings, get_logger
from data_layer.angel_one_provider import AngelOneProvider

logger = get_logger("TestLiveWS")

def main():
    print("=" * 70)
    print("ANGEL ONE LIVE WEBSOCKET DIAGNOSTIC TEST")
    print("=" * 70)
    
    provider = AngelOneProvider()
    print("Authenticating with Angel One...")
    if not provider.authenticate():
        print("Authentication FAILED!")
        return

    print("Authentication Successful!")
    print(f"Feed Token: {provider.feed_token[:10]}...")
    print(f"JWT Token: {provider.jwt_token[:15]}...")

    ticks_received = []

    def on_tick(tick):
        ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        log_msg = f"[{ts_str}] RAW WEBSOCKET TICK -> Symbol: {tick.symbol:12s} | LTP: {tick.ltp:8.2f} | LTQ: {tick.ltq:5d} | Vol: {tick.volume}"
        print(log_msg)
        if tick.symbol == "TATAMOTORS":
            ticks_received.append((ts_str, tick.ltp))

    provider.tick_received.connect(on_tick)

    print("\nStarting WebSocket Stream for 30 seconds...")
    provider.start()

    start_time = time.time()
    try:
        while time.time() - start_time < 30:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        provider.stop()

    print("\n" + "=" * 70)
    print(f"SUMMARY: Total TATAMOTORS ticks captured: {len(ticks_received)}")
    for ts, ltp in ticks_received:
        print(f"  {ts} -> TATAMOTORS LTP: {ltp}")
    print("=" * 70)

if __name__ == "__main__":
    main()
