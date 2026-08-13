import os
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional
import duckdb
from config.settings import settings, get_logger

logger = get_logger("Storage")


class DatabaseStorage:
    """
    DuckDB Persistence engine for Tick data, Crossover Signals, and Simulated Trade logs.
    Uses a single persistent connection to avoid file-lock conflicts.
    """

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = settings.DATABASE_PATH

        # Ensure parent folder exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._lock = threading.Lock()
        self.conn: Optional[duckdb.DuckDBPyConnection] = None
        self._connect()
        self._init_db()

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def _connect(self):
        """Open a single persistent read/write connection."""
        try:
            self.conn = duckdb.connect(self.db_path, read_only=False)
            logger.info(f"DuckDB connected to {self.db_path}")
        except Exception as e:
            logger.warning(
                f"Could not open DuckDB file ({e}). Falling back to in-memory database."
            )
            self.conn = duckdb.connect(":memory:")

    def close(self):
        """Cleanly close the connection (call on app shutdown)."""
        with self._lock:
            if self.conn:
                try:
                    self.conn.close()
                except Exception:
                    pass
                self.conn = None
                logger.info("DuckDB connection closed.")

    # ------------------------------------------------------------------
    # Schema initialisation
    # ------------------------------------------------------------------

    def _init_db(self):
        """Initialize database schema tables."""
        try:
            with self._lock:
                self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS ticks (
                        symbol VARCHAR,
                        timestamp TIMESTAMP,
                        ltp DOUBLE,
                        ltq INTEGER,
                        bid_price DOUBLE,
                        bid_qty INTEGER,
                        ask_price DOUBLE,
                        ask_qty INTEGER,
                        volume INTEGER
                    )
                """)

                self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS crossover_signals (
                        signal_id VARCHAR PRIMARY KEY,
                        symbol VARCHAR,
                        timestamp TIMESTAMP,
                        signal_type VARCHAR,
                        ltp DOUBLE,
                        smma20 DOUBLE,
                        smma120 DOUBLE,
                        ml_prediction VARCHAR,
                        confidence DOUBLE,
                        explanation TEXT
                    )
                """)

                self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS trade_logs (
                        trade_id VARCHAR PRIMARY KEY,
                        symbol VARCHAR,
                        signal_type VARCHAR,
                        entry_time TIMESTAMP,
                        entry_price DOUBLE,
                        exit_time TIMESTAMP,
                        exit_price DOUBLE,
                        pnl DOUBLE,
                        pnl_pct DOUBLE,
                        ml_verdict VARCHAR
                    )
                """)
            logger.info(f"DuckDB schema ready at {self.db_path}")
        except Exception as e:
            logger.error(f"Failed to initialize DuckDB schema: {e}")

    # ------------------------------------------------------------------
    # Write helpers
    # ------------------------------------------------------------------

    def save_tick(self, tick_dict: Dict[str, Any]):
        """Insert a single tick record."""
        try:
            with self._lock:
                self.conn.execute(
                    "INSERT INTO ticks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        tick_dict["symbol"],
                        tick_dict["timestamp"],
                        tick_dict["ltp"],
                        tick_dict["ltq"],
                        tick_dict["bid_price"],
                        tick_dict["bid_qty"],
                        tick_dict["ask_price"],
                        tick_dict["ask_qty"],
                        tick_dict.get("volume", 0),
                    ),
                )
        except Exception as e:
            logger.error(f"Error saving tick: {e}")

    def save_signal(self, sig_dict: Dict[str, Any]):
        """Save a detected crossover signal."""
        try:
            with self._lock:
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO crossover_signals
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sig_dict["signal_id"],
                        sig_dict["symbol"],
                        sig_dict["timestamp"],
                        sig_dict["signal_type"],
                        sig_dict["ltp"],
                        sig_dict["smma20"],
                        sig_dict["smma120"],
                        sig_dict["ml_prediction"],
                        sig_dict["confidence"],
                        sig_dict["explanation"],
                    ),
                )
        except Exception as e:
            logger.error(f"Error saving signal: {e}")

    def save_trade_log(self, trade_dict: Dict[str, Any]):
        """Save a closed simulated trade log."""
        try:
            with self._lock:
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO trade_logs
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        trade_dict["trade_id"],
                        trade_dict["symbol"],
                        trade_dict["signal_type"],
                        trade_dict["entry_time"],
                        trade_dict["entry_price"],
                        trade_dict["exit_time"],
                        trade_dict["exit_price"],
                        trade_dict["pnl"],
                        trade_dict["pnl_pct"],
                        trade_dict["ml_verdict"],
                    ),
                )
        except Exception as e:
            logger.error(f"Error saving trade log: {e}")

    # ------------------------------------------------------------------
    # Read helpers
    # ------------------------------------------------------------------

    def get_recent_signals(self, limit: int = 50) -> List[Dict]:
        try:
            with self._lock:
                res = self.conn.execute(
                    "SELECT * FROM crossover_signals ORDER BY timestamp DESC LIMIT ?",
                    [limit],
                ).fetchall()
                cols = [d[0] for d in self.conn.description]
                return [dict(zip(cols, row)) for row in res]
        except Exception as e:
            logger.error(f"Error fetching signals: {e}")
            return []

    def get_trade_logs(self, limit: int = 100) -> List[Dict]:
        try:
            with self._lock:
                res = self.conn.execute(
                    "SELECT * FROM trade_logs ORDER BY exit_time DESC LIMIT ?",
                    [limit],
                ).fetchall()
                cols = [d[0] for d in self.conn.description]
                return [dict(zip(cols, row)) for row in res]
        except Exception as e:
            logger.error(f"Error fetching trade logs: {e}")
            return []
