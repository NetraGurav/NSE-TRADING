import pandas as pd
import numpy as np
from typing import List, Union

def calculate_smma_series(series: pd.Series, period: int) -> pd.Series:
    """
    Vectorized calculation of Smoothed Moving Average (SMMA / RMA) for a pandas Series.
    Formula:
      SMMA_1 = SMA(period)
      SMMA_t = (SMMA_{t-1} * (period - 1) + Price_t) / period
    """
    if len(series) < period:
        return pd.Series(index=series.index, dtype=float)

    smma = np.full(len(series), np.nan)
    # First value is standard simple moving average
    smma[period - 1] = series.iloc[:period].mean()

    # Iterative calculation for subsequent values
    prices = series.values
    for i in range(period, len(series)):
        smma[i] = (smma[i - 1] * (period - 1) + prices[i]) / period

    return pd.Series(smma, index=series.index)


class SMMAStreamCalculator:
    """
    Stateful streaming SMMA calculator for real-time tick/candle processing.
    """
    def __init__(self, period: int):
        self.period = period
        self.history: List[float] = []
        self.prev_smma: float = None

    def update(self, price: float) -> float:
        """
        Incorporate a new price update and return current SMMA value.
        """
        self.history.append(price)

        if self.prev_smma is None:
            if len(self.history) >= self.period:
                # Seed initial SMMA with SMA of first 'period' items
                self.prev_smma = float(np.mean(self.history[:self.period]))
                return self.prev_smma
            else:
                return float(np.mean(self.history))
        else:
            current_smma = (self.prev_smma * (self.period - 1) + price) / self.period
            self.prev_smma = current_smma
            return current_smma

    def seed_history(self, prices: List[float]):
        """Seed calculator with historical price array."""
        self.history = list(prices)
        if len(prices) >= self.period:
            series = pd.Series(prices)
            smma_res = calculate_smma_series(series, self.period)
            self.prev_smma = smma_res.iloc[-1]
