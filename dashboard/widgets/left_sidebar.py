from PyQt6.QtCore import pyqtSignal, QSize
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QToolButton
from config.constants import UI_COLORS

class LeftSidebarWidget(QWidget):
    """
    Slim Left Tool Rail for canvas operations.
    """
    tool_triggered = pyqtSignal(str)  # "crosshair", "zoom_in", "zoom_out", "reset"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(42)
        self.setStyleSheet(f"""
            QWidget {{
                background-color: {UI_COLORS['PANEL_BG']};
                border-right: 1px solid {UI_COLORS['BORDER']};
            }}
            QToolButton {{
                background-color: transparent;
                border: none;
                border-radius: 4px;
                color: {UI_COLORS['TEXT_PRIMARY']};
                font-weight: bold;
                font-size: 14px;
                padding: 6px;
            }}
            QToolButton:hover {{
                background-color: {UI_COLORS['PANEL_ALT_BG']};
                color: {UI_COLORS['ACCENT_BLUE']};
            }}
        """)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(8)

        btn_crosshair = QToolButton()
        btn_crosshair.setText("➕")
        btn_crosshair.setToolTip("Crosshair (C)")
        btn_crosshair.clicked.connect(lambda: self.tool_triggered.emit("crosshair"))

        btn_zoom_in = QToolButton()
        btn_zoom_in.setText("🔍+")
        btn_zoom_in.setToolTip("Zoom In (+)")
        btn_zoom_in.clicked.connect(lambda: self.tool_triggered.emit("zoom_in"))

        btn_zoom_out = QToolButton()
        btn_zoom_out.setText("🔍-")
        btn_zoom_out.setToolTip("Zoom Out (-)")
        btn_zoom_out.clicked.connect(lambda: self.tool_triggered.emit("zoom_out"))

        btn_reset = QToolButton()
        btn_reset.setText("🔄")
        btn_reset.setToolTip("Reset Chart View")
        btn_reset.clicked.connect(lambda: self.tool_triggered.emit("reset"))

        layout.addWidget(btn_crosshair)
        layout.addWidget(btn_zoom_in)
        layout.addWidget(btn_zoom_out)
        layout.addWidget(btn_reset)
        layout.addStretch()
