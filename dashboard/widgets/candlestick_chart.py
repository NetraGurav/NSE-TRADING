from typing import List, Dict, Optional
import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF, Qt, QPointF
from PyQt6.QtGui import QColor, QPainter, QPicture, QPen, QBrush, QFont
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from config.constants import UI_COLORS
from signals.crossover import CrossoverEvent

pg.setConfigOptions(antialias=True)

class CandlestickItem(pg.GraphicsObject):
    """
    Custom pyqtgraph GraphicsObject for native high-performance Candlestick rendering.
    Candle body width is computed relative to the actual data spacing so candles
    render cleanly on any timeframe (1m dense or 1D sparse) without overlap.
    Wicks are drawn with a dedicated thin pen so they are always visually distinct.
    """
    # Body occupies this fraction of the inter-candle spacing (< 1.0 prevents overlap)
    _BODY_FILL_RATIO = 0.70
    # Minimum/maximum half-width in data units (prevents invisible or huge candles)
    _MIN_W = 0.05
    _MAX_W = 0.48

    def __init__(self, data=None):
        super().__init__()
        self.data = data if data is not None else []  # list of (x, open, high, low, close)
        self.picture = QPicture()
        self._generate_picture()

    def set_data(self, data):
        self.data = data
        self._generate_picture()
        self.informViewBoundsChanged()
        self.update()

    def _generate_picture(self):
        self.picture = QPicture()
        painter = QPainter(self.picture)

        if not self.data:
            painter.end()
            return

        # ── Compute candle half-width relative to actual data spacing ────────
        if len(self.data) >= 2:
            # Measure the median gap between consecutive x positions
            xs = sorted(set(d[0] for d in self.data))
            if len(xs) >= 2:
                gaps = [xs[i+1] - xs[i] for i in range(len(xs)-1)]
                median_gap = float(sorted(gaps)[len(gaps)//2])
            else:
                median_gap = 1.0
            w = max(self._MIN_W, min(self._MAX_W, (median_gap * self._BODY_FILL_RATIO) / 2.0))
        else:
            w = 0.35  # single-candle fallback

        # ── Pens and brushes ─────────────────────────────────────────────────
        green_body_pen = QPen(QColor(UI_COLORS['GREEN_BULL']))
        green_body_pen.setWidthF(0.5)   # hairline outline on body
        green_brush = QBrush(QColor(UI_COLORS['GREEN_BULL']))

        red_body_pen = QPen(QColor(UI_COLORS['RED_BEAR']))
        red_body_pen.setWidthF(0.5)
        red_brush = QBrush(QColor(UI_COLORS['RED_BEAR']))

        # Wicks drawn in cosmetic (pixel-width) pens so they stay 1px thin at any zoom
        green_wick_pen = QPen(QColor(UI_COLORS['GREEN_BULL']))
        green_wick_pen.setCosmetic(True)
        green_wick_pen.setWidthF(1.5)

        red_wick_pen = QPen(QColor(UI_COLORS['RED_BEAR']))
        red_wick_pen.setCosmetic(True)
        red_wick_pen.setWidthF(1.5)

        for t, open_p, high_p, low_p, close_p in self.data:
            is_bull = close_p >= open_p

            # ── Wick (thin cosmetic line from low to high) ───────────────────
            painter.setPen(green_wick_pen if is_bull else red_wick_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(t, low_p), QPointF(t, high_p))

            # ── Body (filled rectangle open↔close) ──────────────────────────
            painter.setPen(green_body_pen if is_bull else red_body_pen)
            painter.setBrush(green_brush if is_bull else red_brush)

            body_top    = max(open_p, close_p)
            body_bottom = min(open_p, close_p)
            # Doji candle (open == close): draw a flat 1-unit-high line
            body_height = max(w * 0.05, body_top - body_bottom)
            painter.drawRect(QRectF(t - w, body_bottom, w * 2.0, body_height))

        painter.end()

    def paint(self, p, *args):
        p.drawPicture(0, 0, self.picture)

    def boundingRect(self):
        return QRectF(self.picture.boundingRect())


class TimeAxisItem(pg.AxisItem):
    """
    Custom pyqtgraph AxisItem for the X-axis that maps candle bar indices (0..N-1)
    to formatted timestamp strings (HH:MM / MM-DD) and suppresses fractional tick labels.
    """
    def __init__(self, timestamps_ref: list, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.timestamps_ref = timestamps_ref

    def tickStrings(self, values, scale, spacing):
        strings = []
        n = len(self.timestamps_ref)
        for v in values:
            idx = int(round(v))
            if abs(v - idx) < 0.01 and 0 <= idx < n:
                ts = self.timestamps_ref[idx]
                if isinstance(ts, str):
                    try:
                        # Extract "HH:MM" or "MM-DD HH:MM"
                        if " " in ts:
                            parts = ts.split(" ")
                            date_p, time_p = parts[0], parts[1]
                            strings.append(f"{date_p[5:]} {time_p[:5]}")
                        elif "T" in ts:
                            parts = ts.split("T")
                            date_p, time_p = parts[0], parts[1]
                            strings.append(f"{date_p[5:]} {time_p[:5]}")
                        else:
                            strings.append(str(ts)[:10])
                    except Exception:
                        strings.append(str(ts)[:10])
                elif hasattr(ts, "strftime"):
                    strings.append(ts.strftime("%H:%M"))
                else:
                    strings.append(str(idx))
            else:
                strings.append("")
        return strings


class CandlestickChartWidget(QWidget):
    """
    Interactive Chart Widget containing pyqtgraph plot,
    SMMA overlays, crossover markers, and interactive crosshair.
    """

    # Timeframe → seconds per candle bar
    _TF_SECONDS = {
        "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1D": 86400,
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_symbol = "TATAMOTORS"
        self.current_timeframe = "1m"
        self.candle_data = []  # list of (index, open, high, low, close)
        self.smma20_data = []
        self.smma120_data = []
        self.timestamps = []

        # Live candle bar state
        self._live_bar_start_ts = None   # datetime when current live bar opened
        self._live_tick_count = 0        # diagnostic counter
        self._is_updating_y = False      # guard recursion flag

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header Info Bar (Symbol, Price, SMMA Legend)
        self.header_bar = QWidget()
        self.header_bar.setStyleSheet(f"background-color: {UI_COLORS['PANEL_BG']}; border-bottom: 1px solid {UI_COLORS['BORDER']};")
        header_layout = QHBoxLayout(self.header_bar)
        header_layout.setContentsMargins(10, 4, 10, 4)

        self.lbl_symbol_info = QLabel(f"<b>{self.current_symbol}</b>  •  {self.current_timeframe}  •  NSE")
        self.lbl_symbol_info.setStyleSheet("font-size: 14px; color: #ffffff;")

        self.lbl_smma20_legend = QLabel("SMMA(20): --")
        self.lbl_smma20_legend.setStyleSheet(f"color: {UI_COLORS['SMMA_20']}; font-weight: bold; margin-left: 15px;")

        self.lbl_smma120_legend = QLabel("SMMA(120): --")
        self.lbl_smma120_legend.setStyleSheet(f"color: {UI_COLORS['SMMA_120']}; font-weight: bold; margin-left: 10px;")

        header_layout.addWidget(self.lbl_symbol_info)
        header_layout.addWidget(self.lbl_smma20_legend)
        header_layout.addWidget(self.lbl_smma120_legend)
        header_layout.addStretch()

        layout.addWidget(self.header_bar)

        # Custom Time Axis Item
        self.x_axis = TimeAxisItem(self.timestamps, orientation='bottom')

        # pyqtgraph Plot Canvas
        self.plot_widget = pg.PlotWidget(axisItems={'bottom': self.x_axis})
        self.plot_widget.setBackground(UI_COLORS['CANVAS_BG'])
        self.plot_widget.showGrid(x=True, y=True, alpha=0.15)
        self.plot_widget.getAxis('left').setPen(pg.mkPen(color=UI_COLORS['TEXT_SECONDARY']))
        self.plot_widget.getAxis('bottom').setPen(pg.mkPen(color=UI_COLORS['TEXT_SECONDARY']))

        # Connect X-range changed signal to visible-range Y auto-scaling
        self.plot_widget.getViewBox().sigXRangeChanged.connect(self._on_x_range_changed)

        # Candlestick Item
        self.candlestick_item = CandlestickItem()
        self.plot_widget.addItem(self.candlestick_item)

        # SMMA Plot Curves
        self.curve_smma20 = pg.PlotCurveItem(pen=pg.mkPen(color=UI_COLORS['SMMA_20'], width=2))
        self.curve_smma120 = pg.PlotCurveItem(pen=pg.mkPen(color=UI_COLORS['SMMA_120'], width=2))
        self.plot_widget.addItem(self.curve_smma20)
        self.plot_widget.addItem(self.curve_smma120)

        # Signal Markers Scatter Item
        self.signal_scatter = pg.ScatterPlotItem()
        self.plot_widget.addItem(self.signal_scatter)

        # Interactive Crosshairs
        self.v_line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(color='#5d606b', style=Qt.PenStyle.DashLine))
        self.h_line = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen(color='#5d606b', style=Qt.PenStyle.DashLine))
        self.plot_widget.addItem(self.v_line)
        self.plot_widget.addItem(self.h_line)

        self.proxy = pg.SignalProxy(self.plot_widget.scene().sigMouseMoved, rateLimit=60, slot=self._on_mouse_moved)

        layout.addWidget(self.plot_widget)

    def _on_x_range_changed(self):
        if not self._is_updating_y:
            self.update_visible_y_range()

    def update_visible_y_range(self):
        """Scale Y-axis dynamically based on the min/max of visible candles only."""
        if not self.candle_data:
            return

        self._is_updating_y = True
        try:
            view_range = self.plot_widget.getViewBox().viewRange()
            x_min, x_max = view_range[0]

            start_idx = max(0, int(np.floor(x_min)))
            end_idx = min(len(self.candle_data), int(np.ceil(x_max)))

            if start_idx >= end_idx:
                visible_candles = self.candle_data[-80:] if len(self.candle_data) >= 80 else self.candle_data
                s_idx, e_idx = max(0, len(self.candle_data) - 80), len(self.candle_data)
            else:
                visible_candles = self.candle_data[start_idx:end_idx]
                s_idx, e_idx = start_idx, end_idx

            if not visible_candles:
                return

            lows = [c[3] for c in visible_candles]
            highs = [c[2] for c in visible_candles]

            min_y = min(lows)
            max_y = max(highs)

            if self.smma20_data:
                visible_s20 = [s for s in self.smma20_data[s_idx:e_idx] if s is not None and s > 0]
                if visible_s20:
                    min_y = min(min_y, min(visible_s20))
                    max_y = max(max_y, max(visible_s20))

            if self.smma120_data:
                visible_s120 = [s for s in self.smma120_data[s_idx:e_idx] if s is not None and s > 0]
                if visible_s120:
                    min_y = min(min_y, min(visible_s120))
                    max_y = max(max_y, max(visible_s120))

            padding = max(0.15, (max_y - min_y) * 0.05)
            self.plot_widget.setYRange(min_y - padding, max_y + padding)
        finally:
            self._is_updating_y = False

    def set_symbol(self, symbol: str):
        self.current_symbol = symbol
        self.lbl_symbol_info.setText(f"<b>{self.current_symbol}</b>  •  {self.current_timeframe}  •  NSE")
        self.candle_data = []
        self.smma20_data = []
        self.smma120_data = []
        self.timestamps = []
        self.x_axis.timestamps_ref = self.timestamps
        self._live_bar_start_ts = None
        self._live_tick_count = 0
        self.signal_scatter.clear()
        self.curve_smma20.clear()
        self.curve_smma120.clear()
        self.lbl_smma20_legend.setText("SMMA(20): --")
        self.lbl_smma120_legend.setText("SMMA(120): --")

    def set_timeframe(self, timeframe: str):
        self.current_timeframe = timeframe
        self._live_bar_start_ts = None
        self._live_tick_count = 0
        self.lbl_symbol_info.setText(f"<b>{self.current_symbol}</b>  •  {self.current_timeframe}  •  NSE")

    def update_live_tick(self, tick, smma20: Optional[float] = None, smma120: Optional[float] = None):
        """Aggregate incoming live tick into current candle bar, rolling new bars at timeframe boundaries."""
        from datetime import datetime
        import logging
        _chart_logger = logging.getLogger("ChartLiveTick")

        ltp = getattr(tick, "ltp", 0.0)
        tick_ts = getattr(tick, "timestamp", None) or datetime.now()
        if not ltp or ltp <= 0:
            return

        self._live_tick_count += 1
        bar_seconds = self._TF_SECONDS.get(self.current_timeframe, 60)
        need_new_bar = False

        if self._live_bar_start_ts is None:
            # First live tick after chart load / symbol change
            need_new_bar = True
        else:
            elapsed = (tick_ts - self._live_bar_start_ts).total_seconds()
            if elapsed >= bar_seconds:
                need_new_bar = True

        if need_new_bar:
            # Finalize previous bar and start a new one
            new_idx = len(self.candle_data)
            self.candle_data.append((new_idx, ltp, ltp, ltp, ltp))
            self.timestamps.append(tick_ts.strftime("%Y-%m-%d %H:%M:%S") if hasattr(tick_ts, "strftime") else str(tick_ts))
            self._live_bar_start_ts = tick_ts
            if smma20 is not None:
                self.smma20_data.append(smma20)
            if smma120 is not None:
                self.smma120_data.append(smma120)

            # Auto-scroll X-range and Auto-range Y-axis to keep current pricing in view
            n = len(self.candle_data)
            self.plot_widget.setXRange(max(0, n - 80), n + 5)
            self.update_visible_y_range()
        else:
            # Update current (last) bar in-place
            if not self.candle_data:
                self.candle_data.append((0, ltp, ltp, ltp, ltp))
                self.timestamps.append(tick_ts.strftime("%Y-%m-%d %H:%M:%S") if hasattr(tick_ts, "strftime") else str(tick_ts))
                self._live_bar_start_ts = tick_ts
                if smma20 is not None:
                    self.smma20_data.append(smma20)
                if smma120 is not None:
                    self.smma120_data.append(smma120)
            else:
                idx, open_p, high_p, low_p, close_p = self.candle_data[-1]
                self.candle_data[-1] = (idx, open_p, max(high_p, ltp), min(low_p, ltp), ltp)

                if smma20 is not None:
                    if self.smma20_data:
                        self.smma20_data[-1] = smma20
                    else:
                        self.smma20_data.append(smma20)

                if smma120 is not None:
                    if self.smma120_data:
                        self.smma120_data[-1] = smma120
                    else:
                        self.smma120_data.append(smma120)

        self.candlestick_item.set_data(self.candle_data)

        # Re-draw SMMA curves & legend
        x_vals = list(range(len(self.candle_data)))
        if self.smma20_data and len(self.smma20_data) == len(x_vals):
            self.curve_smma20.setData(x_vals, self.smma20_data)
            self.lbl_smma20_legend.setText(f"SMMA(20): {self.smma20_data[-1]:.2f}")
        if self.smma120_data and len(self.smma120_data) == len(x_vals):
            self.curve_smma120.setData(x_vals, self.smma120_data)
            self.lbl_smma120_legend.setText(f"SMMA(120): {self.smma120_data[-1]:.2f}")

        # Diagnostic log [CHART-PUSH] for TATAMOTORS
        sym = getattr(tick, "symbol", "")
        if sym == "TATAMOTORS":
            ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            s20_val = f"{smma20:.2f}" if smma20 is not None else "N/A"
            s120_val = f"{smma120:.2f}" if smma120 is not None else "N/A"
            _chart_logger.info(
                f"[CHART-PUSH] {ts_str} TATAMOTORS ltp={ltp:.2f} smma20={s20_val} smma120={s120_val} bars={len(self.candle_data)}"
            )

    def set_chart_data(self, candles: List[Dict], smma20_series: List[float], smma120_series: List[float]):
        """Load full historical candle series into chart."""
        self.candle_data = []
        self.smma20_data = list(smma20_series) if smma20_series else []
        self.smma120_data = list(smma120_series) if smma120_series else []
        self.timestamps = [c["timestamp"] for c in candles]
        self.x_axis.timestamps_ref = self.timestamps

        for idx, c in enumerate(candles):
            self.candle_data.append((idx, c["open"], c["high"], c["low"], c["close"]))

        self.candlestick_item.set_data(self.candle_data)

        x_vals = list(range(len(candles)))
        if smma20_series:
            self.curve_smma20.setData(x_vals, smma20_series)
            self.lbl_smma20_legend.setText(f"SMMA(20): {smma20_series[-1]:.2f}")
        if smma120_series:
            self.curve_smma120.setData(x_vals, smma120_series)
            self.lbl_smma120_legend.setText(f"SMMA(120): {smma120_series[-1]:.2f}")

        if x_vals:
            self.plot_widget.setXRange(max(0, len(x_vals) - 80), len(x_vals) + 5)
            self.update_visible_y_range()

    def add_crossover_marker(self, event: CrossoverEvent, verdict: str):
        """Add Buy/Sell signal arrow to candlestick chart."""
        x_pos = len(self.candle_data) - 1 if self.candle_data else 0
        y_pos = event.ltp

        symbol_shape = 't1' if event.signal_type == "BUY" else 't'  # Up arrow vs Down arrow
        color = UI_COLORS['GREEN_BULL'] if verdict == "ACCEPT" else UI_COLORS['RED_BEAR']

        spot = {
            'pos': (x_pos, y_pos),
            'size': 16,
            'pen': pg.mkPen(color=color, width=1.5),
            'brush': pg.mkBrush(color=color),
            'symbol': symbol_shape
        }
        self.signal_scatter.addPoints([spot])

    def toggle_crosshair(self):
        visible = not self.v_line.isVisible()
        self.v_line.setVisible(visible)
        self.h_line.setVisible(visible)

    def zoom_in(self):
        self.plot_widget.getViewBox().scaleBy((0.75, 0.75))

    def zoom_out(self):
        self.plot_widget.getViewBox().scaleBy((1.25, 1.25))

    def reset_view(self):
        if self.candle_data:
            self.plot_widget.setXRange(max(0, len(self.candle_data) - 80), len(self.candle_data) + 5)
            self.plot_widget.enableAutoRange(axis=pg.ViewBox.YAxis)

    def _on_mouse_moved(self, evt):
        pos = evt[0]
        if self.plot_widget.sceneBoundingRect().contains(pos):
            mouse_point = self.plot_widget.plotItem.vb.mapSceneToView(pos)
            self.v_line.setPos(mouse_point.x())
            self.h_line.setPos(mouse_point.y())
