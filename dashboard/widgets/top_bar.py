from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QComboBox, QLineEdit, QPushButton
from config.constants import UI_COLORS, WATCHLIST_SYMBOLS
from config.settings import settings

class TopBarWidget(QWidget):
    """
    Header bar navigation layout.
    """
    symbol_changed = pyqtSignal(str)
    timeframe_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(46)
        self.setStyleSheet(f"background-color: {UI_COLORS['PANEL_BG']}; border-bottom: 1px solid {UI_COLORS['BORDER']};")
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(12)

        # App Brand Title
        lbl_brand = QLabel("<span style='color:#2962ff; font-weight:bold; font-size:16px;'>⚡ NSE AI/ML SCREENER</span>")
        lbl_brand.setStyleSheet("background: transparent;")
        layout.addWidget(lbl_brand)

        # Divider
        lbl_div1 = QLabel("|")
        lbl_div1.setStyleSheet(f"color: {UI_COLORS['BORDER']}; background: transparent;")
        layout.addWidget(lbl_div1)

        # Symbol Selector Search Combo
        self.combo_symbol = QComboBox()
        self.combo_symbol.setEditable(True)
        self.combo_symbol.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.combo_symbol.setMinimumWidth(220)
        
        for s in WATCHLIST_SYMBOLS:
            self.combo_symbol.addItem(f"{s['symbol']} - {s['name']}", s['symbol'])
        
        # Add Completer for auto-filtering dropdown suggestions
        from PyQt6.QtWidgets import QCompleter
        completer = QCompleter(self.combo_symbol.model(), self.combo_symbol)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.combo_symbol.setCompleter(completer)

        self.combo_symbol.currentIndexChanged.connect(self._on_symbol_changed)
        if self.combo_symbol.lineEdit():
            self.combo_symbol.lineEdit().returnPressed.connect(self._on_return_pressed)
            
        layout.addWidget(self.combo_symbol)

        # Timeframe Selector
        self.combo_tf = QComboBox()
        self.combo_tf.addItems(["1m", "5m", "15m", "1h", "1D"])
        self.combo_tf.currentTextChanged.connect(self.timeframe_changed.emit)
        layout.addWidget(self.combo_tf)

        layout.addStretch()

        # Market Status Badge
        source_mode = settings.DATA_SOURCE.upper()
        self.lbl_status = QLabel(f"● MARKET STATUS: {source_mode}")
        if source_mode == "ANGELONE":
            self.lbl_status.setObjectName("statusLive")
        else:
            self.lbl_status.setObjectName("statusReplay")

        layout.addWidget(self.lbl_status)

    def _on_symbol_changed(self, idx):
        if idx < 0:
            return
        sym_data = self.combo_symbol.itemData(idx)
        if sym_data:
            self.symbol_changed.emit(sym_data)

    def _on_return_pressed(self):
        text = self.combo_symbol.currentText().strip().upper()
        # Search for exact symbol match or match in item string
        for i in range(self.combo_symbol.count()):
            sym = self.combo_symbol.itemData(i)
            full_text = self.combo_symbol.itemText(i).upper()
            if text == sym or text in full_text:
                self.combo_symbol.setCurrentIndex(i)
                self.symbol_changed.emit(sym)
                break

    def set_active_symbol(self, symbol: str):
        for i in range(self.combo_symbol.count()):
            if self.combo_symbol.itemData(i) == symbol:
                self.combo_symbol.blockSignals(True)
                self.combo_symbol.setCurrentIndex(i)
                self.combo_symbol.blockSignals(False)
                break

    def set_market_status(self, status_text: str, state: str):
        """
        Dynamically update Market Status badge to LIVE, REPLAY, or DISCONNECTED/ERROR.
        """
        if state == "LIVE":
            self.lbl_status.setText(f"● MARKET STATUS: LIVE ({status_text})")
            self.lbl_status.setStyleSheet("color: #26a69a; font-weight: bold; font-size: 11px;")
        elif state == "REPLAY":
            self.lbl_status.setText("● MARKET STATUS: REPLAY")
            self.lbl_status.setStyleSheet("color: #2962ff; font-weight: bold; font-size: 11px;")
        else:
            self.lbl_status.setText(f"● MARKET STATUS: DISCONNECTED/ERROR ({status_text})")
            self.lbl_status.setStyleSheet("color: #ef5350; font-weight: bold; font-size: 11px;")
