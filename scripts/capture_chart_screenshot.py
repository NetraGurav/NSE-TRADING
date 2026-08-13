import sys
import os
import pandas as pd
from datetime import datetime, timedelta
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QSize

sys.path.insert(0, r"c:\Users\Prasad\.gemini\antigravity\scratch")

from dashboard.widgets.candlestick_chart import CandlestickChartWidget
from data_layer.replay_provider import ReplayProvider
from indicators.smma import calculate_smma_series
from signals.crossover import CrossoverEvent

def capture():
    app = QApplication.instance() or QApplication(sys.argv)
    chart = CandlestickChartWidget()
    chart.resize(QSize(1200, 700))

    provider = ReplayProvider()
    candles = provider.get_historical_candles("TATAMOTORS", days=5)

    closes = [c["close"] for c in candles]
    df_closes = pd.Series(closes)
    smma20_series = list(calculate_smma_series(df_closes, 20))
    smma120_series = list(calculate_smma_series(df_closes, 120))

    chart.set_chart_data(candles, smma20_series, smma120_series)

    # Add crossover markers
    last_candle = candles[-1]
    evt_buy = CrossoverEvent(
        signal_id="sig001",
        symbol="TATAMOTORS",
        timestamp=datetime.now(),
        signal_type="BUY",
        ltp=last_candle["close"],
        smma20=smma20_series[-1],
        smma120=smma120_series[-1],
        prev_smma20=smma20_series[-2],
        prev_smma120=smma120_series[-2]
    )
    chart.add_crossover_marker(evt_buy, "ACCEPT")

    # Render widget to pixmap
    pixmap = chart.grab()
    output_path = r"C:\Users\Prasad\.gemini\antigravity\brain\a5dcac72-fc88-4b5f-8ee2-402dfb57a271\chart_screenshot.png"
    pixmap.save(output_path, "PNG")
    print(f"[OK] Chart screenshot successfully saved to {output_path}")

if __name__ == "__main__":
    capture()
