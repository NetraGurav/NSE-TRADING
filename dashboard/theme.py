"""
Professional Dark QSS Theme & Palette Definition for PyQt6.
"""
from config.constants import UI_COLORS

APP_DARK_THEME_QSS = f"""
/* Global Reset & Base Styling */
QWidget {{
    background-color: {UI_COLORS['CANVAS_BG']};
    color: {UI_COLORS['TEXT_PRIMARY']};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}}

/* Main Window & Toolbars */
QMainWindow {{
    background-color: {UI_COLORS['CANVAS_BG']};
}}

QToolBar {{
    background-color: {UI_COLORS['PANEL_BG']};
    border-bottom: 1px solid {UI_COLORS['BORDER']};
    padding: 4px;
    spacing: 6px;
}}

/* Splitters & Containers */
QSplitter::handle {{
    background-color: {UI_COLORS['BORDER']};
}}

QSplitter::handle:horizontal {{
    width: 2px;
}}

QSplitter::handle:vertical {{
    height: 2px;
}}

/* Panels & Frames */
QFrame#panelFrame {{
    background-color: {UI_COLORS['PANEL_BG']};
    border: 1px solid {UI_COLORS['BORDER']};
    border-radius: 4px;
}}

/* Tab Widget Styling */
QTabWidget::pane {{
    border: 1px solid {UI_COLORS['BORDER']};
    background-color: {UI_COLORS['PANEL_BG']};
    top: -1px;
}}

QTabBar::tab {{
    background-color: {UI_COLORS['PANEL_BG']};
    color: {UI_COLORS['TEXT_SECONDARY']};
    padding: 8px 16px;
    border: 1px solid {UI_COLORS['BORDER']};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background-color: {UI_COLORS['CANVAS_BG']};
    color: {UI_COLORS['ACCENT_BLUE']};
    border-bottom: 2px solid {UI_COLORS['ACCENT_BLUE']};
}}

QTabBar::tab:hover {{
    color: {UI_COLORS['TEXT_PRIMARY']};
}}

/* Tables (QTableWidget / QTableView) */
QTableWidget, QTableView {{
    background-color: {UI_COLORS['PANEL_BG']};
    color: {UI_COLORS['TEXT_PRIMARY']};
    gridline-color: {UI_COLORS['BORDER']};
    border: none;
    font-family: "Cascadia Code", "Roboto Mono", "Courier New", monospace;
    font-size: 12px;
    selection-background-color: {UI_COLORS['PANEL_ALT_BG']};
    selection-color: {UI_COLORS['TEXT_PRIMARY']};
}}

QHeaderView::section {{
    background-color: {UI_COLORS['PANEL_ALT_BG']};
    color: {UI_COLORS['TEXT_SECONDARY']};
    padding: 6px;
    border: 1px solid {UI_COLORS['BORDER']};
    font-weight: bold;
    font-family: sans-serif;
}}

/* Buttons */
QPushButton {{
    background-color: {UI_COLORS['PANEL_ALT_BG']};
    color: {UI_COLORS['TEXT_PRIMARY']};
    border: 1px solid {UI_COLORS['BORDER']};
    border-radius: 4px;
    padding: 6px 12px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {UI_COLORS['BORDER']};
}}

QPushButton:pressed {{
    background-color: {UI_COLORS['ACCENT_BLUE']};
}}

/* Inputs & Dropdowns */
QLineEdit, QComboBox {{
    background-color: {UI_COLORS['PANEL_ALT_BG']};
    color: {UI_COLORS['TEXT_PRIMARY']};
    border: 1px solid {UI_COLORS['BORDER']};
    border-radius: 4px;
    padding: 5px 8px;
}}

QComboBox::drop-down {{
    border: none;
}}

/* Status Indicators */
QLabel#statusLive {{
    background-color: {UI_COLORS['GREEN_BULL']};
    color: #ffffff;
    border-radius: 10px;
    padding: 2px 8px;
    font-weight: bold;
    font-size: 11px;
}}

QLabel#statusReplay {{
    background-color: {UI_COLORS['GOLD_WARNING']};
    color: #ffffff;
    border-radius: 10px;
    padding: 2px 8px;
    font-weight: bold;
    font-size: 11px;
}}
"""
