import pandas as pd
import numpy as np
from typing import List, Dict, Tuple
from datetime import datetime, timedelta
from config.settings import get_logger
from data_layer.base_provider import TickData
from indicators.smma import SMMAStreamCalculator
from indicators.etq import ETQTracker
from signals.crossover import CrossoverDetector, CrossoverEvent
from signals.trade_simulator import TradeSimulator, TradeRecord
from ml.feature_engineering import FeatureExtractor

logger = get_logger("DatasetBuilder")

class DatasetBuilder:
    """
    Simulates historical tick streams to build labeled ML training datasets.
    """
    def __init__(self):
        pass

    def build_dataset_from_ticks(self, ticks: List[TickData]) -> Tuple[pd.DataFrame, List[TradeRecord]]:
        """
        Processes a sequence of TickData, detects crossovers, extracts features,
        simulates trades to compute P/L labels, and returns a DataFrame.
        """
        # Organize ticks by symbol
        symbols = list(set([t.symbol for t in ticks]))
        
        crossover_detectors = {s: CrossoverDetector(s) for s in symbols}
        smma20_calcs = {s: SMMAStreamCalculator(20) for s in symbols}
        smma120_calcs = {s: SMMAStreamCalculator(120) for s in symbols}
        etq_trackers = {s: ETQTracker([5, 20, 60]) for s in symbols}
        feature_extractors = {s: FeatureExtractor() for s in symbols}
        trade_simulators = {s: TradeSimulator() for s in symbols}

        recorded_events: List[Dict] = []
        crossover_event_map: Dict[str, Tuple[CrossoverEvent, Dict]] = {}

        # Process ticks chronologically
        for tick in sorted(ticks, key=lambda x: x.timestamp):
            sym = tick.symbol
            ts = tick.timestamp

            etq_trackers[sym].add_execution(ts, tick.ltq)
            feature_extractors[sym].add_tick(tick)

            s20 = smma20_calcs[sym].update(tick.ltp)
            s120 = smma120_calcs[sym].update(tick.ltp)

            event = crossover_detectors[sym].process_update(ts, tick.ltp, s20, s120)
            if event:
                etq_dict = etq_trackers[sym].get_etq(ts)
                feats = feature_extractors[sym].extract_features(
                    event=event,
                    current_tick=tick,
                    etq_5m=etq_dict.get(5, 0),
                    etq_20m=etq_dict.get(20, 0),
                    etq_60m=etq_dict.get(60, 0)
                )

                # Simulate trade entry/exit
                closed_trade = trade_simulators[sym].on_crossover_signal(event)
                
                # If an active trade was closed by this signal, update its record
                if closed_trade:
                    # Update label for closed trade
                    trade_id = closed_trade.trade_id
                    if trade_id in crossover_event_map:
                        prev_ev, prev_row = crossover_event_map[trade_id]
                        prev_row["pnl"] = closed_trade.pnl
                        prev_row["target_profitable"] = 1 if (closed_trade.pnl and closed_trade.pnl > 0) else 0

                row_dict = {
                    "trade_id": trade_simulators[sym].active_trades[sym].trade_id,
                    "signal_id": event.signal_id,
                    "symbol": sym,
                    "timestamp": event.timestamp,
                    "signal_type": event.signal_type,
                    "ltp": event.ltp,
                    "smma20": event.smma20,
                    "smma120": event.smma120,
                    "pnl": 0.0,
                    "target_profitable": 0,
                    **feats
                }
                crossover_event_map[row_dict["trade_id"]] = (event, row_dict)
                recorded_events.append(row_dict)

        # Force close open positions at end of dataset for label assignment
        all_closed_trades = []
        for s in symbols:
            if s in trade_simulators[s].active_trades:
                active = trade_simulators[s].active_trades[s]
                last_tick = [t for t in ticks if t.symbol == s][-1]
                active.exit_time = last_tick.timestamp
                active.exit_price = last_tick.ltp
                active.pnl = round(last_tick.ltp - active.entry_price if active.signal_type == "BUY" else active.entry_price - last_tick.ltp, 2)
                active.pnl_pct = round((active.pnl / active.entry_price) * 100.0, 2)
                trade_simulators[s].closed_trades.append(active)
                
                if active.trade_id in crossover_event_map:
                    _, r_dict = crossover_event_map[active.trade_id]
                    r_dict["pnl"] = active.pnl
                    r_dict["target_profitable"] = 1 if active.pnl > 0 else 0

            all_closed_trades.extend(trade_simulators[s].closed_trades)

        df = pd.DataFrame(recorded_events)
        logger.info(f"Built ML dataset with {len(df)} crossover events.")
        return df, all_closed_trades
