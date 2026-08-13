import time
import threading
from datetime import datetime, timedelta
import pyotp
from SmartApi import SmartConnect
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
from config.settings import settings, get_logger
from config.constants import WATCHLIST_SYMBOLS
from data_layer.base_provider import BaseDataProvider, TickData

logger = get_logger("AngelOneProvider")


class AngelOneProvider(BaseDataProvider):
    """
    Data Ingestion Provider using Angel One SmartAPI REST & WebSocket V2.
    Strictly READ-ONLY / Market Data.
    """

    def __init__(self):
        super().__init__()
        self.api_key = settings.ANGEL_API_KEY
        self.client_id = settings.ANGEL_CLIENT_ID
        self.pin = settings.ANGEL_PIN
        self.totp_secret = settings.ANGEL_TOTP_SECRET

        self.smart_api = None
        self.feed_token = None
        self.jwt_token = None
        self.ws = None
        self._worker_thread = None
        self._auth_time = None

        self.symbol_to_token = {s["symbol"]: s["token"] for s in WATCHLIST_SYMBOLS}
        self.token_to_symbol = {s["token"]: s["symbol"] for s in WATCHLIST_SYMBOLS}
        self._last_ticks = {}

    def authenticate(self) -> bool:
        """Authenticate using API Key, Client ID, PIN, and TOTP."""
        if not all([self.api_key, self.client_id, self.pin, self.totp_secret]):
            err_msg = (
                "Missing Angel One credentials in environment settings. "
                "Check ANGEL_API_KEY, ANGEL_CLIENT_ID, ANGEL_PIN, and ANGEL_TOTP_SECRET in .env."
            )
            logger.error(err_msg)
            self.error_occurred.emit(err_msg)
            self.connection_status.emit("Missing Credentials", False)
            return False

        try:
            totp_code = pyotp.TOTP(self.totp_secret).now()
        except Exception as totp_err:
            err_msg = (
                f"Failed to generate TOTP code from secret: {totp_err}. "
                f"Verify ANGEL_TOTP_SECRET and system clock synchronization."
            )
            logger.error(err_msg)
            self.error_occurred.emit(err_msg)
            self.connection_status.emit("TOTP Generation Error", False)
            return False

        try:
            self.smart_api = SmartConnect(api_key=self.api_key)
            session = self.smart_api.generateSession(self.client_id, self.pin, totp_code)

            if not session or not session.get("status"):
                err = session.get("message", "Authentication failed") if session else "No response from auth endpoint"
                err_msg = f"Angel One Login Failed: {err} (ErrorCode: {session.get('errorcode') if session else 'N/A'})"
                logger.error(err_msg)
                self.error_occurred.emit(err_msg)
                self.connection_status.emit(f"Auth Failed: {err}", False)
                return False

            self.feed_token = self.smart_api.getfeedToken()
            self.jwt_token = session['data']['jwtToken']
            self._auth_time = datetime.now()
            logger.info("Angel One SmartAPI authentication successful.")
            self.connection_status.emit("Authenticated", True)
            return True

        except Exception as e:
            err_msg = f"Exception during Angel One authentication: {e}"
            logger.exception(err_msg)
            self.error_occurred.emit(err_msg)
            self.connection_status.emit("Network/Auth Exception", False)
            return False

    def start(self, token_list=None):
        """Starts WebSocket streaming and token renewal watcher thread."""
        if not self.authenticate():
            return

        self.is_running = True
        self._worker_thread = threading.Thread(target=self._run_websocket, args=(token_list,), daemon=True)
        self._worker_thread.start()

    def _run_websocket(self, token_list=None):
        """Websocket runner with midnight token refresh handling."""
        if token_list is None:
            tokens = [s["token"] for s in WATCHLIST_SYMBOLS]
            token_list = [{"exchangeType": 1, "tokens": tokens}]

        try:
            self.ws = SmartWebSocketV2(
                auth_token=self.jwt_token,
                api_key=self.api_key,
                client_code=self.client_id,
                feed_token=self.feed_token
            )

            def on_data(wsapp, message):
                try:
                    raw_token = str(message.get("token", "UNKNOWN"))
                    symbol = self.token_to_symbol.get(raw_token, raw_token)

                    # Load cached state
                    last_tick = self._last_ticks.get(symbol)

                    # DIAGNOSTIC: Log raw WebSocket arrival for TATAMOTORS exactly as received, no processing
                    if symbol == "TATAMOTORS" or raw_token == "3456":
                        logger.info(
                            f"[WS-RAW] timestamp={message.get('exchange_timestamp')} "
                            f"token={raw_token} ltp={message.get('last_traded_price')} "
                            f"ltq={message.get('last_traded_quantity')} vol={message.get('volume_trade_for_the_day')} "
                            f"raw_buy_data={(message.get('best_5_buy_data') or [])[:1]} "
                            f"raw_sell_data={(message.get('best_5_sell_data') or [])[:1]}"
                        )

                    # Extract price/volume with caches
                    raw_ltp = message.get("last_traded_price", 0)
                    ltp = float(raw_ltp) / 100.0 if raw_ltp else (last_tick.ltp if last_tick else 0.0)

                    raw_ltq = message.get("last_traded_quantity", 0)
                    ltq = int(raw_ltq) if raw_ltq else (last_tick.ltq if last_tick else 0)

                    volume = int(message.get("volume_trade_for_the_day", 0))
                    if not volume and last_tick:
                        volume = last_tick.volume

                    raw_close = message.get("closed_price", 0)
                    prev_close = float(raw_close) / 100.0 if raw_close else (last_tick.prev_close if last_tick else 0.0)

                    # Robust Depth Demux: Demultiplex bids/asks using flag (0=Buy, 1=Sell)
                    all_depth = (message.get("best_5_buy_data") or []) + (message.get("best_5_sell_data") or [])
                    bids = [d for d in all_depth if isinstance(d, dict) and str(d.get("flag")) in ("0", "BUY") and float(d.get("price", 0) or 0) > 0]
                    asks = [d for d in all_depth if isinstance(d, dict) and str(d.get("flag")) in ("1", "SELL") and float(d.get("price", 0) or 0) > 0]

                    if bids:
                        bid_price = float(bids[0].get("price", 0)) / 100.0
                        bid_qty = sum(int(d.get("quantity", 0)) for d in bids)
                    else:
                        bid_price = last_tick.bid_price if last_tick else 0.0
                        bid_qty = last_tick.bid_qty if last_tick else 0

                    if asks:
                        ask_price = float(asks[0].get("price", 0)) / 100.0
                        ask_qty = sum(int(d.get("quantity", 0)) for d in asks)
                    else:
                        ask_price = last_tick.ask_price if last_tick else 0.0
                        ask_qty = last_tick.ask_qty if last_tick else 0

                    tick = TickData(
                        symbol=symbol,
                        ltp=ltp,
                        ltq=ltq,
                        bid_price=bid_price,
                        bid_qty=bid_qty,
                        ask_price=ask_price,
                        ask_qty=ask_qty,
                        timestamp=datetime.now(),
                        volume=volume,
                        prev_close=prev_close
                    )
                    self._last_ticks[symbol] = tick
                    self.tick_received.emit(tick)
                except Exception as ex:
                    logger.error(f"Error parsing WebSocket tick: {ex} | raw_msg_keys={list(message.keys()) if isinstance(message, dict) else type(message)}")

            def on_open(wsapp):
                logger.info("SmartAPI WebSocket Connection Opened. Subscribing to tokens...")
                self.connection_status.emit("WebSocket Live", True)
                self.ws.subscribe(correlation_id="screener_stream", mode=3, token_list=token_list)

            def on_error(wsapp, error):
                logger.error(f"SmartAPI WebSocket Error: {error}")
                self.error_occurred.emit(f"WebSocket Error: {error}")
                self.connection_status.emit(f"WS Error: {error}", False)

            def on_close(wsapp):
                logger.warning("SmartAPI WebSocket Connection Closed.")
                self.connection_status.emit("Disconnected", False)

            self.ws.on_data = on_data
            self.ws.on_open = on_open
            self.ws.on_error = on_error
            self.ws.on_close = on_close

            self.ws.connect()

            # Session renewal loop (for midnight token resets)
            while self.is_running:
                time.sleep(10)
                if datetime.now().hour == 0 and datetime.now().minute == 1:
                    logger.info("Midnight token expiration detected. Re-authenticating...")
                    self.authenticate()

        except Exception as e:
            err_msg = f"WebSocket execution failed: {e}"
            logger.exception(err_msg)
            self.error_occurred.emit(err_msg)
            self.connection_status.emit("WS Failed", False)

    def stop(self):
        self.is_running = False
        if self.ws:
            try:
                self.ws.close_connection()
            except Exception:
                pass
        self.connection_status.emit("Stopped", False)

    def get_historical_candles(self, symbol_or_token: str, interval: str = "ONE_MINUTE", days: int = 5):
        """Fetch historical candle data via SmartAPI REST endpoint."""
        if not self.smart_api and not self.authenticate():
            return None

        token_id = self.symbol_to_token.get(symbol_or_token, symbol_or_token)

        to_date = datetime.now()
        from_date = to_date - timedelta(days=days)

        params = {
            "exchange": "NSE",
            "symboltoken": token_id,
            "interval": interval,
            "fromdate": from_date.strftime("%Y-%m-%d 09:15"),
            "todate": to_date.strftime("%Y-%m-%d 15:30")
        }

        try:
            response = self.smart_api.getCandleData(params)
            if response and response.get("status") and response.get("data"):
                raw_candles = response.get("data")
                formatted = []
                for c in raw_candles:
                    # SmartAPI returns [timestamp_str, open, high, low, close, volume]
                    if isinstance(c, list) and len(c) >= 6:
                        formatted.append({
                            "timestamp": c[0],
                            "open": float(c[1]),
                            "high": float(c[2]),
                            "low": float(c[3]),
                            "close": float(c[4]),
                            "volume": int(c[5])
                        })
                return formatted
            return None
        except Exception as e:
            logger.error(f"Failed to fetch historical candles for token {token_id} ({symbol_or_token}): {e}")
            return None

    def get_previous_close(self, symbol: str) -> float:
        """Fetch previous day's close price from daily candle history."""
        try:
            candles = self.get_historical_candles(symbol, interval="ONE_DAY", days=5)
            if not candles:
                return 0.0
            today_str = datetime.now().strftime("%Y-%m-%d")
            # If the last candle belongs to today's in-progress session, take the bar before it
            if candles[-1]["timestamp"][:10] == today_str and len(candles) >= 2:
                return float(candles[-2]["close"])
            return float(candles[-1]["close"])
        except Exception as e:
            logger.error(f"Error fetching previous close for {symbol}: {e}")
            return 0.0
