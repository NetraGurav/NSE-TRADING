from typing import Dict, Any
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView
from PyQt6.QtGui import QColor, QFont
from config.constants import UI_COLORS
from signals.crossover import CrossoverEvent

class SignalsFeedWidget(QWidget):
    """
    Tab 2: Real-time Live Feed of Detected SMMA Crossovers with ML Predictions & SHAP Explanations.
    """
    signal_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        headers = ["Time", "Symbol", "Signal", "LTP (₹)", "SMMA(20)", "SMMA(120)", "ML Verdict", "Conf %", "SHAP Plain-English Explanation"]
        self.table = QTableWidget()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)  # Explanation column stretches
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.cellClicked.connect(self._on_cell_clicked)

        layout.addWidget(self.table)

    def add_signal_event(self, event: CrossoverEvent, verdict: str, confidence: float, explanation: str):
        """Insert a newly detected crossover signal at top of table (index 0)."""
        self.table.insertRow(0)

        ts_str = event.timestamp.strftime("%H:%M:%S")
        color_verdict = UI_COLORS['GREEN_BULL'] if verdict == "ACCEPT" else UI_COLORS['RED_BEAR']
        color_sig = UI_COLORS['GREEN_BULL'] if event.signal_type == "BUY" else UI_COLORS['RED_BEAR']

        items = [
            QTableWidgetItem(ts_str),
            QTableWidgetItem(event.symbol),
            QTableWidgetItem(f"{event.signal_type}"),
            QTableWidgetItem(f"{event.ltp:.2f}"),
            QTableWidgetItem(f"{event.smma20:.2f}"),
            QTableWidgetItem(f"{event.smma120:.2f}"),
            QTableWidgetItem(f"{verdict}"),
            QTableWidgetItem(f"{confidence:.1f}%"),
            QTableWidgetItem(explanation)
        ]

        # Alignments & Styles
        for col_idx, item in enumerate(items):
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter if col_idx < 8 else Qt.AlignmentFlag.AlignLeft)
            self.table.setItem(0, col_idx, item)

        bold_font = QFont()
        bold_font.setBold(True)
        for idx in [2, 6, 7]:
            items[idx].setFont(bold_font)
        items[2].setForeground(QColor(color_sig))
        items[6].setForeground(QColor(color_verdict))
        items[7].setForeground(QColor(color_verdict))

    def _on_cell_clicked(self, row, col):
        sym_item = self.table.item(row, 1)
        if sym_item:
            self.signal_selected.emit(sym_item.text())
