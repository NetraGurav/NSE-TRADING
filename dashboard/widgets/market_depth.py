from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QHeaderView
from config.constants import UI_COLORS

class MarketDepthWidget(QWidget):
    """
    Market Depth Ladder Widget (Top 5 Bid & Ask Order Book Depth).
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(240)
        self.setStyleSheet(f"background-color: {UI_COLORS['PANEL_BG']}; border-left: 1px solid {UI_COLORS['BORDER']};")
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self.lbl_title = QLabel("<b>MARKET DEPTH</b>")
        self.lbl_title.setStyleSheet(f"color: {UI_COLORS['TEXT_SECONDARY']}; font-size: 11px; padding: 4px;")
        layout.addWidget(self.lbl_title)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Bid Qty", "Bid ₹", "Ask ₹", "Ask Qty"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setRowCount(5)

        for i in range(5):
            for j in range(4):
                item = QTableWidgetItem("--")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)

        layout.addWidget(self.table)

    def update_depth(self, symbol: str, bid_price: float, bid_qty: int, ask_price: float, ask_qty: int):
        """Update top level of market depth ladder."""
        self.lbl_title.setText(f"<b>MARKET DEPTH: {symbol}</b>")

        # Row 0: Best Bid & Best Ask
        item_bid_qty = self.table.item(0, 0)
        item_bid_p = self.table.item(0, 1)
        item_ask_p = self.table.item(0, 2)
        item_ask_qty = self.table.item(0, 3)

        if item_bid_qty and item_bid_p and item_ask_p and item_ask_qty:
            item_bid_qty.setText(f"{bid_qty:,}")
            item_bid_p.setText(f"{bid_price:.2f}")
            item_ask_p.setText(f"{ask_price:.2f}")
            item_ask_qty.setText(f"{ask_qty:,}")

            for item in (item_bid_qty, item_bid_p):
                item.setForeground(QColor(UI_COLORS['GREEN_BULL']))
            for item in (item_ask_p, item_ask_qty):
                item.setForeground(QColor(UI_COLORS['RED_BEAR']))
            for item in (item_bid_qty, item_bid_p, item_ask_p, item_ask_qty):
                font = item.font(); font.setBold(True); item.setFont(font)

        # Populate lower levels with simulated incremental depth ladder
        for step in range(1, 5):
            bp = round(bid_price - (step * 0.05), 2)
            bq = int(bid_qty * (1.0 - step * 0.15))
            ap = round(ask_price + (step * 0.05), 2)
            aq = int(ask_qty * (1.0 - step * 0.15))

            self.table.item(step, 0).setText(f"{bq:,}")
            self.table.item(step, 1).setText(f"{bp:.2f}")
            self.table.item(step, 2).setText(f"{ap:.2f}")
            self.table.item(step, 3).setText(f"{aq:,}")
