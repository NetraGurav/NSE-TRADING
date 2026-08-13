from typing import Dict, Any
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView
from config.constants import UI_COLORS, WATCHLIST_SYMBOLS

class ScreenerDashboardWidget(QWidget):
    """
    Tab 1: Real-time Tabular Stock Screener & Dashboard.
    Scans LTP (₹30-₹500), Liquidity (>10L Bid/Ask Qty), SMMA20/120, ETQ, and Avg Prices.
    """
    stock_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.symbol_rows: Dict[str, int] = {}
        self.raw_data: Dict[str, Dict[str, Any]] = {}
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Control Bar
        ctl_layout = QHBoxLayout()
        self.chk_filter = QCheckBox("Filter: Screened (₹30-₹500) & Liquid (>10L Bid/Ask Qty) Only")
        self.chk_filter.setChecked(False)
        self.chk_filter.stateChanged.connect(self._apply_filter)
        ctl_layout.addWidget(self.chk_filter)
        ctl_layout.addStretch()

        layout.addLayout(ctl_layout)

        # Table Widget
        headers = [
            "Symbol", "LTP (₹)", "Bid Price", "Bid Qty", "Ask Price", "Ask Qty",
            "Price Pass", "Liquid Pass", "SMMA(20)", "SMMA(120)",
            "ETQ (5m)", "ETQ (20m)", "ETQ (60m)", "Avg Price (20m)", "Avg Price (60m)"
        ]
        self.table = QTableWidget()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.cellClicked.connect(self._on_cell_clicked)

        # Populate rows
        self.table.setRowCount(len(WATCHLIST_SYMBOLS))
        for idx, s in enumerate(WATCHLIST_SYMBOLS):
            sym = s["symbol"]
            self.symbol_rows[sym] = idx
            for col in range(len(headers)):
                item = QTableWidgetItem("--")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter if col > 0 else Qt.AlignmentFlag.AlignLeft)
                self.table.setItem(idx, col, item)
            self.table.item(idx, 0).setText(sym)

        layout.addWidget(self.table)

    def update_stock_metrics(self, sym: str, metrics: Dict[str, Any]):
        """Update row metrics for a symbol."""
        if sym not in self.symbol_rows:
            return

        self.raw_data[sym] = metrics
        row = self.symbol_rows[sym]

        ltp = metrics.get("ltp", 0.0)
        bid_p = metrics.get("bid_price", 0.0)
        bid_q = metrics.get("bid_qty", 0)
        ask_p = metrics.get("ask_price", 0.0)
        ask_q = metrics.get("ask_qty", 0)
        price_pass = metrics.get("price_pass", False)
        liquid_pass = metrics.get("liquid_pass", False)
        smma20 = metrics.get("smma20", 0.0)
        smma120 = metrics.get("smma120", 0.0)
        etq_dict = metrics.get("etq", {5: 0, 20: 0, 60: 0})
        avg_dict = metrics.get("avg_price", {20: 0.0, 60: 0.0})

        self._set_cell(row, 1, f"{ltp:.2f}")
        self._set_cell(row, 2, f"{bid_p:.2f}")
        self._set_cell(row, 3, f"{bid_q:,}", color=UI_COLORS['GREEN_BULL'] if bid_q >= 1_000_000 else UI_COLORS['TEXT_PRIMARY'])
        self._set_cell(row, 4, f"{ask_p:.2f}")
        self._set_cell(row, 5, f"{ask_q:,}", color=UI_COLORS['RED_BEAR'] if ask_q >= 1_000_000 else UI_COLORS['TEXT_PRIMARY'])

        self._set_cell(row, 6, "PASS" if price_pass else "FAIL", color=UI_COLORS['GREEN_BULL'] if price_pass else UI_COLORS['RED_BEAR'])
        self._set_cell(row, 7, "PASS" if liquid_pass else "FAIL", color=UI_COLORS['GREEN_BULL'] if liquid_pass else UI_COLORS['RED_BEAR'])

        self._set_cell(row, 8, f"{smma20:.2f}", color=UI_COLORS['SMMA_20'])
        self._set_cell(row, 9, f"{smma120:.2f}", color=UI_COLORS['SMMA_120'])

        self._set_cell(row, 10, f"{etq_dict.get(5, 0):,}")
        self._set_cell(row, 11, f"{etq_dict.get(20, 0):,}")
        self._set_cell(row, 12, f"{etq_dict.get(60, 0):,}")

        self._set_cell(row, 13, f"{avg_dict.get(20, 0.0):.2f}")
        self._set_cell(row, 14, f"{avg_dict.get(60, 0.0):.2f}")

        self._apply_row_visibility(row, price_pass, liquid_pass)

    def _set_cell(self, row: int, col: int, text: str, color: str = None):
        item = self.table.item(row, col)
        if item:
            item.setText(text)
            if color:
                item.setForeground(QColor(color))
                font = item.font()
                # Guard: QFont returns pointSize==-1 when not explicitly set.
                # Calling setBold on such a font triggers the Qt warning
                # "QFont::setPointSize: Point size <= 0 (-1)".
                if font.pointSize() <= 0:
                    font.setPointSize(12)  # match table font-size in QSS
                font.setBold(True)
                item.setFont(font)

    def _apply_filter(self):
        for sym, row in self.symbol_rows.items():
            metrics = self.raw_data.get(sym, {})
            price_pass = metrics.get("price_pass", False)
            liquid_pass = metrics.get("liquid_pass", False)
            self._apply_row_visibility(row, price_pass, liquid_pass)

    def _apply_row_visibility(self, row: int, price_pass: bool, liquid_pass: bool):
        if self.chk_filter.isChecked():
            is_visible = price_pass and liquid_pass
            self.table.setRowHidden(row, not is_visible)
        else:
            self.table.setRowHidden(row, False)

    def _on_cell_clicked(self, row, col):
        item = self.table.item(row, 0)
        if item:
            self.stock_selected.emit(item.text())
