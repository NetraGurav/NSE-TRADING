import pytest
from datetime import datetime
from signals.crossover import CrossoverDetector
from signals.trade_simulator import TradeSimulator

def test_crossover_detection():
    detector = CrossoverDetector("SBIN")
    now = datetime.now()

    # Step 1: Initial state SMMA20 below SMMA120
    event1 = detector.process_update(now, ltp=100.0, smma20=10.0, smma120=12.0)
    assert event1 is None

    # Step 2: SMMA20 crosses above SMMA120 -> BUY Signal
    event2 = detector.process_update(now, ltp=105.0, smma20=13.0, smma120=12.0)
    assert event2 is not None
    assert event2.signal_type == "BUY"
    assert event2.ltp == 105.0

    # Step 3: SMMA20 stays above SMMA120 -> No new crossover
    event3 = detector.process_update(now, ltp=108.0, smma20=14.0, smma120=12.5)
    assert event3 is None

    # Step 4: SMMA20 crosses below SMMA120 -> SELL Signal
    event4 = detector.process_update(now, ltp=102.0, smma20=11.0, smma120=12.2)
    assert event4 is not None
    assert event4.signal_type == "SELL"

def test_trade_simulator_pnl():
    simulator = TradeSimulator()
    now = datetime.now()

    # Open Buy Trade at 100
    detector = CrossoverDetector("TATAMOTORS")
    detector.process_update(now, 98.0, 10.0, 12.0)
    buy_event = detector.process_update(now, 100.0, 13.0, 12.0)
    
    simulator.on_crossover_signal(buy_event)
    assert "TATAMOTORS" in simulator.active_trades
    assert simulator.active_trades["TATAMOTORS"].entry_price == 100.0

    # Sell Signal at 110 -> Closes Buy trade with +10 P/L
    sell_event = detector.process_update(now, 110.0, 11.0, 12.0)
    closed = simulator.on_crossover_signal(sell_event)

    assert closed is not None
    assert closed.pnl == 10.0
    assert closed.pnl_pct == 10.0
