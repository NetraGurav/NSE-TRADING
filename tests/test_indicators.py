import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from indicators.smma import calculate_smma_series, SMMAStreamCalculator
from indicators.etq import ETQTracker
from indicators.avg_price import AvgPriceTracker
from indicators.liquidity_filter import LiquidityFilter
from data_layer.base_provider import TickData

def test_smma_calculation():
    prices = [10.0, 12.0, 11.0, 13.0, 15.0, 14.0, 16.0, 18.0, 17.0, 19.0, 20.0]
    series = pd.Series(prices)
    period = 5

    smma_series = calculate_smma_series(series, period)
    assert not np.isnan(smma_series.iloc[4])
    # Initial SMMA is SMA of first 5 items: (10+12+11+13+15)/5 = 12.2
    assert pytest.approx(smma_series.iloc[4], 0.01) == 12.2

    # Stream calculator check
    stream_calc = SMMAStreamCalculator(period)
    for p in prices[:5]:
        res = stream_calc.update(p)
    assert pytest.approx(res, 0.01) == 12.2

def test_etq_tracker():
    tracker = ETQTracker([5, 20, 60])
    now = datetime.now()

    # Add execution 3 mins ago
    tracker.add_execution(now - timedelta(minutes=3), 1000)
    # Add execution 15 mins ago
    tracker.add_execution(now - timedelta(minutes=15), 2000)
    # Add execution 45 mins ago
    tracker.add_execution(now - timedelta(minutes=45), 3000)

    etq = tracker.get_etq(now)
    assert etq[5] == 1000
    assert etq[20] == 3000   # 1000 + 2000
    assert etq[60] == 6000   # 1000 + 2000 + 3000

def test_avg_price_tracker():
    tracker = AvgPriceTracker([20, 60])
    now = datetime.now()

    tracker.add_tick(now - timedelta(minutes=5), 100.0)
    tracker.add_tick(now - timedelta(minutes=10), 200.0)

    avgs = tracker.get_avg_price(now)
    assert avgs[20] == 150.0

def test_liquidity_filter():
    l_filter = LiquidityFilter(min_price=30.0, max_price=500.0, min_bid_qty=1_000_000, min_ask_qty=1_000_000)
    
    # Passing tick
    tick_pass = TickData(
        symbol="TATAMOTORS", ltp=150.0, ltq=500,
        bid_price=149.9, bid_qty=1_200_000,
        ask_price=150.1, ask_qty=1_500_000,
        timestamp=datetime.now()
    )
    res_pass = l_filter.evaluate_tick(tick_pass)
    assert res_pass["overall_pass"] is True

    # Failing tick (Price too high & bid qty low)
    tick_fail = TickData(
        symbol="HIGHSTOCK", ltp=650.0, ltq=500,
        bid_price=649.9, bid_qty=200_000,
        ask_price=650.1, ask_qty=1_500_000,
        timestamp=datetime.now()
    )
    res_fail = l_filter.evaluate_tick(tick_fail)
    assert res_fail["overall_pass"] is False
