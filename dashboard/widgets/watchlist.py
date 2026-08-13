from typing import Dict
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QHeaderView
from config.constants import UI_COLORS, WATCHLIST_SYMBOLS

from PyQt6.QtGui import QColor

class WatchlistWidget(QWidget):
    """
    Right sidebar Watchlist panel displaying live monitored symbols, LTP, and day change %.
    """
    symbol_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(220)
        self.setStyleSheet(f"background-color: {UI_COLORS['PANEL_BG']}; border-left: 1px solid {UI_COLORS['BORDER']};")
        self.symbol_row_map: Dict[str, int] = {}
        self.prev_prices: Dict[str, float] = {}

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        lbl_header = QLabel("<b>WATCHLIST</b>")
        lbl_header.setStyleSheet(f"color: {UI_COLORS['TEXT_SECONDARY']}; font-size: 11px; padding: 4px;")
        layout.addWidget(lbl_header)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Symbol", "LTP", "Chg %"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.cellClicked.connect(self._on_cell_clicked)

        # Initialize default watchlist rows
        self.table.setRowCount(len(WATCHLIST_SYMBOLS))
        for idx, s in enumerate(WATCHLIST_SYMBOLS):
            sym = s["symbol"]
            self.symbol_row_map[sym] = idx
            
            item_sym = QTableWidgetItem(sym)
            item_ltp = QTableWidgetItem("--")
            item_chg = QTableWidgetItem("0.00%")

            item_sym.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            item_ltp.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item_chg.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            self.table.setItem(idx, 0, item_sym)
            self.table.setItem(idx, 1, item_ltp)
            self.table.setItem(idx, 2, item_chg)

        layout.addWidget(self.table)

    def set_previous_closes(self, prev_closes: Dict[str, float]):
        """Set official previous session close prices for watchlist stocks."""
        for sym, price in prev_closes.items():
            if price > 0:
                self.prev_prices[sym] = price

    def update_tick(self, symbol: str, ltp: float):
        """Update live LTP and price change % for a symbol."""
        if symbol not in self.symbol_row_map:
            return

        row = self.symbol_row_map[symbol]
        # Fallback to current ltp if previous close hasn't been set yet
        if symbol not in self.prev_prices or self.prev_prices[symbol] <= 0:
            self.prev_prices[symbol] = ltp

        ref_p = self.prev_prices[symbol]
        chg_pct = ((ltp - ref_p) / ref_p * 100.0) if ref_p > 0 else 0.0

        color_str = UI_COLORS['GREEN_BULL'] if chg_pct >= 0 else UI_COLORS['RED_BEAR']

        item_ltp = self.table.item(row, 1)
        item_chg = self.table.item(row, 2)

        if item_ltp and item_chg:
            item_ltp.setText(f"{ltp:.2f}")
            item_chg.setText(f"{chg_pct:+.2f}%")
            item_ltp.setForeground(QColor("#ffffff"))
            item_chg.setForeground(QColor(color_str))

    def _on_cell_clicked(self, row, col):
        item = self.table.item(row, 0)
        if item:
            self.symbol_selected.emit(item.text())
