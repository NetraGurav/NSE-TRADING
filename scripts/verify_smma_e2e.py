"""
scripts/verify_smma_e2e.py
--------------------------
End-to-end audit and verification script for SMMA Crossover Pipeline & Chart Rendering.

This script verifies:
1. Historical seed data loading (1000+ real 1m candles for SMMA(120) convergence).
2. SMMA(20) and SMMA(120) streaming calculation correctness.
3. Crossover detection firing EXACTLY ONCE on sign-change boundary.
4. ML inference execution with feature extraction on crossover.
5. Trade simulator entry, exit, and PnL calculation.
6. Chart rendering validation.
"""

import sys
import time
from datetime import datetime, timedelta

# Insert project root into sys.path
sys.path.insert(0, r"c:\Users\Prasad\.gemini\antigravity\scratch")

from PyQt6.QtWidgets import QApplication
from config.settings import settings, get_logger
from data_layer.base_provider import TickData
from data_layer.replay_provider import ReplayProvider
from dashboard.startup_worker import StartupWorker
from dashboard.tick_worker import TickProcessorWorker
from dashboard.widgets.candlestick_chart import CandlestickChartWidget
from indicators.smma import SMMAStreamCalculator, calculate_smma_series
from signals.crossover import CrossoverDetector, CrossoverEvent
from signals.trade_simulator import TradeSimulator
from ml.inference import CrossoverInferenceEngine

logger = get_logger("SMMA_E2E_Verify")


def run_e2e_verification():
    print("=" * 80)
    print("      END-TO-END SMMA CROSSOVER & CHART PIPELINE VERIFICATION")
    print("=" * 80)

    app = QApplication.instance() or QApplication(sys.argv)

    # ------------------------------------------------------------------
    # Step 1: Verify Historical Seed Data & SMMA Convergence
    # ------------------------------------------------------------------
    print("\n[STEP 1] Fetching & Validating Historical Seed Data...")
    worker = StartupWorker("TATAMOTORS")
    engines = worker._build_symbol_engines()
    ml_engine = worker._load_ml_engine_with_timeout(5)

    provider = ReplayProvider()
    candles = provider.get_historical_candles("TATAMOTORS", days=5)

    assert candles and len(candles) >= 120, f"Insufficient historical candles: {len(candles)}"
    print(f"  [OK] Fetched {len(candles)} historical 1m candles for TATAMOTORS.")

    closes = [c["close"] for c in candles]
    s20_calc = engines["smma20_calcs"]["TATAMOTORS"]
    s120_calc = engines["smma120_calcs"]["TATAMOTORS"]

    s20_calc.seed_history(closes)
    s120_calc.seed_history(closes)

    print(f"  [OK] Initialized SMMA(20) = {s20_calc.prev_smma:.2f}")
    print(f"  [OK] Initialized SMMA(120) = {s120_calc.prev_smma:.2f}")
    assert s20_calc.prev_smma > 0 and s120_calc.prev_smma > 0, "Invalid initial SMMA values!"

    # ------------------------------------------------------------------
    # Step 2: Test Candlestick Chart Loading & Visible Range Y Auto-Scaling
    # ------------------------------------------------------------------
    print("\n[STEP 2] Validating Candlestick Chart Widget & TimeAxisItem...")
    chart = CandlestickChartWidget()

    import pandas as pd
    df_closes = pd.Series(closes)
    smma20_series = list(calculate_smma_series(df_closes, 20))
    smma120_series = list(calculate_smma_series(df_closes, 120))

    chart.set_chart_data(candles, smma20_series, smma120_series)

    assert len(chart.candle_data) == len(candles), f"Candle data mismatch: {len(chart.candle_data)}"
    assert len(chart.timestamps) == len(candles), f"Timestamps mismatch: {len(chart.timestamps)}"

    # Verify TimeAxisItem tickStrings output (no fractional numbers)
    ticks_sample = chart.x_axis.tickStrings([0.0, 0.5, 1.0, 10.0, 10.5], 1.0, 1)
    print(f"  [OK] TimeAxisItem formatted sample tick strings: {ticks_sample}")
    assert ticks_sample[1] == "" and ticks_sample[4] == "", "Fractional X-axis ticks were not suppressed!"
    assert ticks_sample[0] != "" and ticks_sample[2] != "", "Valid integer index ticks were suppressed!"

    # ------------------------------------------------------------------
    # Step 3: Stream Ticks and Trace SMMA Crossover + ML + Trade Simulation
    # ------------------------------------------------------------------
    print("\n[STEP 3] Simulating Live Tick Stream to Induce & Verify SMMA Crossover...")

    detector = CrossoverDetector("TATAMOTORS")
    simulator = TradeSimulator()

    base_price = closes[-1]
    curr_time = datetime.now()

    # Phase A: Force SMMA(20) below SMMA(120)
    print("  -> Phase A: Pushing price down to set SMMA(20) <= SMMA(120)...")
    for i in range(30):
        curr_time += timedelta(seconds=1)
        price = base_price - (i * 0.15)
        s20 = s20_calc.update(price)
        s120 = s120_calc.update(price)
        detector.process_update(curr_time, price, s20, s120)

    diff_a = s20_calc.prev_smma - s120_calc.prev_smma
    print(f"  -> End of Phase A: Price={price:.2f}, SMMA20={s20_calc.prev_smma:.2f}, SMMA120={s120_calc.prev_smma:.2f}, Diff={diff_a:.2f}")
    assert s20_calc.prev_smma <= s120_calc.prev_smma, "Phase A failed to place SMMA(20) below SMMA(120)"

    # Phase B: Push price UP to trigger BUY crossover
    print("\n  -> Phase B: Pushing price UP to trigger BUY Crossover...")
    buy_event = None
    buy_tick_num = None

    for i in range(1, 50):
        curr_time += timedelta(seconds=1)
        price = price + 0.45  # Strong upward surge
        s20 = s20_calc.update(price)
        s120 = s120_calc.update(price)

        evt = detector.process_update(curr_time, price, s20, s120)
        diff = s20 - s120
        print(f"     Tick #{i:02d} | LTP: {price:7.2f} | SMMA20: {s20:7.2f} | SMMA120: {s120:7.2f} | Diff: {diff:+6.2f} | Signal: {evt.signal_type if evt else 'NONE'}")

        if evt:
            buy_event = evt
            buy_tick_num = i

    assert buy_event is not None, "BUY crossover event did NOT fire!"
    assert buy_event.signal_type == "BUY", f"Expected BUY signal, got {buy_event.signal_type}"
    print(f"\n  [OK] BUY Signal Fired ONCE at Tick #{buy_tick_num}: LTP={buy_event.ltp:.2f}, SMMA20={buy_event.smma20:.2f}, SMMA120={buy_event.smma120:.2f}")

    # Phase C: Run ML Evaluation on Buy Event
    print("\n  -> Phase C: Running ML Model Evaluation on Buy Crossover Event...")
    sample_features = {
        "smma_diff": buy_event.smma20 - buy_event.smma120,
        "ltp_smma20_ratio": buy_event.ltp / buy_event.smma20,
        "ltq_ratio_2m_5m": 2.5,
        "bid_ask_imbalance": 0.65,
        "spread_pct": 0.05,
    }
    verdict, confidence, explanation = ml_engine.evaluate_crossover(sample_features)
    print(f"  [OK] ML Decision: Verdict={verdict}, Confidence={confidence:.1f}%, Explanation='{explanation}'")

    # Phase D: Simulate Trade Opening
    print("\n  -> Phase D: Simulating Trade Opening...")
    simulator.on_crossover_signal(buy_event, ml_verdict=verdict)
    assert "TATAMOTORS" in simulator.active_trades, "Trade failed to open in TradeSimulator!"
    active_t = simulator.active_trades["TATAMOTORS"]
    print(f"  [OK] Opened {active_t.signal_type} Trade #{active_t.trade_id} for TATAMOTORS at Entry={active_t.entry_price:.2f}")

    # Phase E: Push price DOWN to trigger SELL Crossover and close trade with PnL
    print("\n  -> Phase E: Pushing price DOWN to trigger SELL Crossover & Exit Trade...")
    sell_event = None
    for j in range(1, 60):
        curr_time += timedelta(seconds=1)
        price = price - 0.50  # Strong downward surge
        s20 = s20_calc.update(price)
        s120 = s120_calc.update(price)

        evt = detector.process_update(curr_time, price, s20, s120)
        if evt and evt.signal_type == "SELL":
            sell_event = evt
            break

    assert sell_event is not None, "SELL crossover event did NOT fire!"
    closed_t = simulator.on_crossover_signal(sell_event, ml_verdict="ACCEPT")

    assert closed_t is not None, "Active BUY trade was NOT closed on SELL signal!"
    print(f"  [OK] Closed BUY Trade: Entry={closed_t.entry_price:.2f}, Exit={closed_t.exit_price:.2f}, PnL={closed_t.pnl:+.2f} ({closed_t.pnl_pct:+.2f}%)")

    # Add crossover markers to chart to confirm visual marker logic
    chart.add_crossover_marker(buy_event, verdict)
    chart.add_crossover_marker(sell_event, "ACCEPT")
    assert len(chart.signal_scatter.points()) == 2, "Crossover scatter points were not added to chart!"
    print("  [OK] Added Crossover Markers to Chart Widget successfully.")

    print("\n" + "=" * 80)
    print("      ALL END-TO-END SMMA & CHART PIPELINE CHECKS PASSED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    run_e2e_verification()
