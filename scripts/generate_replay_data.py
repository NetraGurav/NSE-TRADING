import sys
from pathlib import Path

# Add project root to Python module search path
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import os
import pandas as pd
from config.settings import get_logger
from config.constants import WATCHLIST_SYMBOLS
from data_layer.replay_provider import ReplayProvider
from ml.dataset_builder import DatasetBuilder

logger = get_logger("GenerateReplayData")

def generate_dataset(num_ticks_per_symbol: int = 1500, output_csv: str = "data/replay_ticks_dataset.csv"):
    """
    Generates multi-stock tick stream and extracts crossover features & trade P/L labels.
    """
    logger.info("Generating realistic tick history for ML dataset building...")
    provider = ReplayProvider(symbols=WATCHLIST_SYMBOLS)
    
    ticks = []
    # Collect synthetic candles converted to ticks
    for s in WATCHLIST_SYMBOLS:
        sym = s["symbol"]
        candles = provider.get_historical_candles(sym, days=5)
        for idx, c in enumerate(candles):
            ts = pd.to_datetime(c["timestamp"])
            # Generate 2 ticks per candle minute
            t1 = provider._stock_state[sym]["price"]
            ltq = c["volume"] // 2
            
            # Inject liquidity (>10L bid/ask) for liquid stocks
            if sym in ["TATAMOTORS", "SBIN", "GMRINFRA", "IDEA", "SUZLON"]:
                bid_q, ask_q = 1_500_000, 1_400_000
            else:
                bid_q, ask_q = 400_000, 350_000

            tick1 = provider._stock_state[sym]
            from data_layer.base_provider import TickData
            tick_obj = TickData(
                symbol=sym,
                ltp=c["close"],
                ltq=ltq,
                bid_price=round(c["close"] - 0.05, 2),
                bid_qty=bid_q,
                ask_price=round(c["close"] + 0.05, 2),
                ask_qty=ask_q,
                timestamp=ts,
                volume=c["volume"]
            )
            ticks.append(tick_obj)

    logger.info(f"Processing {len(ticks)} synthetic ticks through SMMA Crossover simulator...")
    builder = DatasetBuilder()
    df, trades = builder.build_dataset_from_ticks(ticks)

    Path(output_csv).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)
    logger.info(f"ML dataset successfully saved to {output_csv} ({len(df)} crossover events, {len(trades)} trades).")
    return df

if __name__ == "__main__":
    generate_dataset()
