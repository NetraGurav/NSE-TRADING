"""
tests/test_live_data_pipeline.py
---------------------------------
Unit test to verify that the live tick processing pipeline correctly updates
Watchlist and Screener Dashboard metrics when ticks are emitted.
"""

import sys
import time
from PyQt6.QtWidgets import QApplication
from data_layer.base_provider import TickData
from datetime import datetime
from dashboard.tick_worker import TickProcessorWorker
from dashboard.startup_worker import StartupWorker
from dashboard.widgets.watchlist import WatchlistWidget
from dashboard.widgets.screener_table import ScreenerDashboardWidget


from dashboard.widgets.candlestick_chart import CandlestickChartWidget


def test_pipeline():
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. Build engines
    worker = StartupWorker("TATAMOTORS")
    engines = worker._build_symbol_engines()
    ml_engine = worker._load_ml_engine_with_timeout(5)

    # 2. Build tick processor
    processor = TickProcessorWorker()
    processor.wire_engines(None, ml_engine, engines)

    # Widgets
    watchlist = WatchlistWidget()
    screener = ScreenerDashboardWidget()
    chart = CandlestickChartWidget()

    # Set initial prev_close on watchlist
    watchlist.set_previous_closes({"TATAMOTORS": 340.00})

    received_metrics = {}

    def on_metrics(sym, metrics):
        received_metrics[sym] = metrics
        screener.update_stock_metrics(sym, metrics)
        watchlist.update_tick(sym, metrics["ltp"])

    processor.metrics_ready.connect(on_metrics)

    # Simulate tick carrying prev_close
    tick = TickData(
        symbol="TATAMOTORS",
        ltp=345.50,
        ltq=1000,
        bid_price=345.40,
        bid_qty=1500000,
        ask_price=345.60,
        ask_qty=1200000,
        timestamp=datetime.now(),
        volume=50000,
        prev_close=340.00
    )

    # Enqueue and process
    processor.enqueue_tick(tick)
    processor._process_tick(tick)

    # Assertions
    assert "TATAMOTORS" in received_metrics, "Metrics not emitted for TATAMOTORS!"
    m = received_metrics["TATAMOTORS"]
    assert m["ltp"] == 345.50, f"Expected LTP 345.50, got {m['ltp']}"
    assert m["price_pass"] == True, f"Price pass failed: {m['price_pass']}"
    assert m["liquid_pass"] == True, f"Liquid pass failed: {m['liquid_pass']}"

    # Check watchlist item and non-zero change %
    item_ltp = watchlist.table.item(0, 1)
    item_chg = watchlist.table.item(0, 2)
    assert item_ltp is not None and item_ltp.text() == "345.50", f"Watchlist LTP item invalid: {item_ltp.text() if item_ltp else None}"
    assert item_chg is not None and item_chg.text() == "+1.62%", f"Watchlist Change % invalid: {item_chg.text() if item_chg else None}"

    # Check screener item
    cell_ltp = screener.table.item(0, 1)
    assert cell_ltp is not None and cell_ltp.text() == "345.50", f"Screener LTP cell invalid: {cell_ltp.text() if cell_ltp else None}"

    # Test Candlestick Chart live tick update with SMMA values
    chart.update_live_tick(tick, smma20=342.10, smma120=338.50)
    assert len(chart.candle_data) > 0, "Chart candle data was not updated!"
    assert len(chart.smma20_data) > 0 and chart.smma20_data[-1] == 342.10, "Chart SMMA20 data invalid!"
    assert len(chart.smma120_data) > 0 and chart.smma120_data[-1] == 338.50, "Chart SMMA120 data invalid!"

    print("✅ All pipeline assertions passed successfully!")

if __name__ == "__main__":
    test_pipeline()
