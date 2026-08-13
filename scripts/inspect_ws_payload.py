import sys
import time
from datetime import datetime

sys.path.insert(0, r"c:\Users\Prasad\.gemini\antigravity\scratch")

from config.settings import settings, get_logger
from data_layer.angel_one_provider import AngelOneProvider

logger = get_logger("InspectWS")

def main():
    print("Connecting to live WebSocket to inspect message keys/values...")
    provider = AngelOneProvider()
    if not provider.authenticate():
        print("Authentication FAILED!")
        return

    # To inspect raw message, we'll hook directly into smartWebSocketV2's on_data
    # before we start the provider.
    original_run_websocket = provider._run_websocket

    def print_raw_on_data(token_list=None):
        from SmartApi.smartWebSocketV2 import SmartWebSocketV2
        
        if token_list is None:
            from config.constants import WATCHLIST_SYMBOLS
            tokens = [s["token"] for s in WATCHLIST_SYMBOLS]
            token_list = [{"exchangeType": 1, "tokens": tokens}]

        provider.ws = SmartWebSocketV2(
            auth_token=provider.jwt_token,
            api_key=provider.api_key,
            client_code=provider.client_id,
            feed_token=provider.feed_token
        )

        def on_data(wsapp, message):
            token = message.get("token")
            symbol = provider.token_to_symbol.get(token, token)
            # Print the entire message dictionary to inspect all keys and nested objects
            print(f"\n--- RAW MESSAGE FOR {symbol} (Token {token}) ---")
            for k, v in sorted(message.items()):
                print(f"  {k}: {v}")
            
        def on_open(wsapp):
            print("WS Opened. Subscribing...")
            provider.ws.subscribe("inspect_stream", 3, token_list)

        provider.ws.on_data = on_data
        provider.ws.on_open = on_open
        provider.ws.connect()

    provider._run_websocket = print_raw_on_data
    provider.start()

    time.sleep(15)
    provider.stop()

if __name__ == "__main__":
    main()
