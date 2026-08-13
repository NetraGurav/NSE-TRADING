from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView
from PyQt6.QtGui import QColor, QFont
from config.constants import UI_COLORS
from signals.trade_simulator import TradeRecord

class TradeLogTableWidget(QWidget):
    """
    Tab 3: Real-time Simulated Trade Logs showing closed positions and P/L results.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.trade_row_map = {}
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        headers = ["Trade ID", "Symbol", "Signal", "Entry Time", "Entry ₹", "Exit Time", "Exit ₹", "P/L (₹)", "P/L (%)", "ML Verdict"]
        self.table = QTableWidget()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        layout.addWidget(self.table)

    def add_or_update_trade(self, trade: TradeRecord):
        """Add or update a trade execution record in the log table."""
        trade_id = trade.trade_id

        if trade_id in self.trade_row_map:
            row = self.trade_row_map[trade_id]
        else:
            row = 0
            self.table.insertRow(0)
            # Shift existing row indices
            for tid in self.trade_row_map:
                self.trade_row_map[tid] += 1
            self.trade_row_map[trade_id] = row

            for c in range(10):
                item = QTableWidgetItem("--")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, c, item)

        entry_t_str = trade.entry_time.strftime("%H:%M:%S") if trade.entry_time else "--"
        exit_t_str = trade.exit_time.strftime("%H:%M:%S") if trade.exit_time else "OPEN"
        pnl_str = f"{trade.pnl:+.2f}" if trade.pnl is not None else "OPEN"
        pnl_pct_str = f"{trade.pnl_pct:+.2f}%" if trade.pnl_pct is not None else "OPEN"

        color_pnl = UI_COLORS['GREEN_BULL'] if (trade.pnl and trade.pnl >= 0) else UI_COLORS['RED_BEAR']
        color_sig = UI_COLORS['GREEN_BULL'] if trade.signal_type == "BUY" else UI_COLORS['RED_BEAR']

        self.table.item(row, 0).setText(trade.trade_id)
        self.table.item(row, 1).setText(trade.symbol)
        self.table.item(row, 2).setText(trade.signal_type)
        self.table.item(row, 3).setText(entry_t_str)
        self.table.item(row, 4).setText(f"{trade.entry_price:.2f}")
        self.table.item(row, 5).setText(exit_t_str)
        self.table.item(row, 6).setText(f"{trade.exit_price:.2f}" if trade.exit_price else "--")
        
        item_pnl = self.table.item(row, 7)
        item_pct = self.table.item(row, 8)
        item_vdt = self.table.item(row, 9)

        item_pnl.setText(pnl_str)
        item_pct.setText(pnl_pct_str)
        item_vdt.setText(trade.ml_verdict)

        bold_font = QFont()
        bold_font.setBold(True)

        sig_item = self.table.item(row, 2)
        sig_item.setForeground(QColor(color_sig))
        sig_item.setFont(bold_font)

        if trade.pnl is not None:
            item_pnl.setForeground(QColor(color_pnl))
            item_pnl.setFont(bold_font)
            item_pct.setForeground(QColor(color_pnl))
            item_pct.setFont(bold_font)
