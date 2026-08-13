import uuid
import math
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

logger = logging.getLogger("CrossoverDetector")


@dataclass
class CrossoverEvent:
    signal_id: str
    symbol: str
    timestamp: datetime
    signal_type: str  # "BUY" or "SELL"
    ltp: float
    smma20: float
    smma120: float
    prev_smma20: float
    prev_smma120: float


def _sign(x: float) -> int:
    """Return -1, 0, or +1 for the sign of x."""
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0


class CrossoverDetector:
    """
    Detects SMMA(20) / SMMA(120) crossovers using a sign-state machine.

    A signal is emitted ONCE and ONLY ONCE at the exact tick where the sign of
    (SMMA20 - SMMA120) flips from the previous tick.  It does NOT re-fire while
    the sign remains unchanged.

    State:
      _prev_sign  — sign of (smma20 - smma120) from the most recent processed tick
                    |  None  → first tick ever (no previous state)
                    |  0     → last tick had smma20 == smma120 (exactly equal)
                    | +1     → last tick had smma20 > smma120
                    | -1     → last tick had smma20 < smma120

    Crossover rules:
      BUY  fires when _prev_sign < 0 (was below) and current_sign > 0 (now above)
      SELL fires when _prev_sign > 0 (was above) and current_sign < 0 (now below)
      No signal fires if _prev_sign == 0 (ambiguous crossing point) or if sign
      did not change.
    """

    def __init__(self, symbol: str):
        self.symbol = symbol
        self._prev_sign: Optional[int] = None   # None = no prior tick
        # Keep last smma values for the CrossoverEvent dataclass fields
        self._prev_smma20: float = 0.0
        self._prev_smma120: float = 0.0

    def process_update(
        self,
        ts: datetime,
        ltp: float,
        smma20: float,
        smma120: float,
    ) -> Optional[CrossoverEvent]:
        """
        Called once per tick.  Returns a CrossoverEvent only when the sign of
        (smma20 - smma120) strictly flips from the previous tick's sign.
        """
        current_sign = _sign(smma20 - smma120)

        if self._prev_sign is None:
            # First tick — establish baseline, never emit a signal
            self._prev_sign = current_sign
            self._prev_smma20 = smma20
            self._prev_smma120 = smma120
            return None

        event: Optional[CrossoverEvent] = None

        if self._prev_sign != current_sign:
            # Sign has changed — but only emit a directional signal when the
            # new sign is unambiguous (+1 or -1), i.e. not an exact equal.
            if self._prev_sign < 0 and current_sign > 0:
                # SMMA20 crossed from below to above → BUY
                event = CrossoverEvent(
                    signal_id=str(uuid.uuid4())[:8],
                    symbol=self.symbol,
                    timestamp=ts,
                    signal_type="BUY",
                    ltp=ltp,
                    smma20=smma20,
                    smma120=smma120,
                    prev_smma20=self._prev_smma20,
                    prev_smma120=self._prev_smma120,
                )
                logger.info(
                    f"[XOVER] {self.symbol} BUY  sign {self._prev_sign:+d}→{current_sign:+d} "
                    f"smma20={smma20:.4f} smma120={smma120:.4f} ltp={ltp:.2f}"
                )

            elif self._prev_sign > 0 and current_sign < 0:
                # SMMA20 crossed from above to below → SELL
                event = CrossoverEvent(
                    signal_id=str(uuid.uuid4())[:8],
                    symbol=self.symbol,
                    timestamp=ts,
                    signal_type="SELL",
                    ltp=ltp,
                    smma20=smma20,
                    smma120=smma120,
                    prev_smma20=self._prev_smma20,
                    prev_smma120=self._prev_smma120,
                )
                logger.info(
                    f"[XOVER] {self.symbol} SELL sign {self._prev_sign:+d}→{current_sign:+d} "
                    f"smma20={smma20:.4f} smma120={smma120:.4f} ltp={ltp:.2f}"
                )
            else:
                # Sign changed but passed through zero (e.g. -1→0 or 0→+1).
                # Update state but do NOT emit a signal — wait for the next
                # unambiguous directional tick.
                logger.debug(
                    f"[XOVER] {self.symbol} sign passed through zero "
                    f"({self._prev_sign:+d}→{current_sign:+d}) — no signal emitted"
                )

        # Always advance state
        self._prev_sign = current_sign
        self._prev_smma20 = smma20
        self._prev_smma120 = smma120
        return event

