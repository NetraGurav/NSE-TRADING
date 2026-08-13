"""
Constants and default configurations for the NSE Stock Screener application.
"""

# Screening Parameters
SCREENER_LIMITS = {
    "MIN_PRICE": 30.0,
    "MAX_PRICE": 500.0,
    "MIN_BID_QTY": 1_000_000,  # 10 Lakhs
    "MIN_ASK_QTY": 1_000_000,  # 10 Lakhs
}

# Technical Indicators
INDICATOR_PARAMS = {
    "SMMA_FAST": 20,
    "SMMA_SLOW": 120,
    "ETQ_WINDOWS": [5, 20, 60],        # in minutes
    "AVG_PRICE_WINDOWS": [20, 60],     # in minutes
}

# Default NSE Watchlist
WATCHLIST_SYMBOLS = [
    {"symbol": "TATAMOTORS", "name": "Tata Motors Ltd", "token": "3456"},
    {"symbol": "SBIN", "name": "State Bank of India", "token": "3045"},
    {"symbol": "RELIANCE", "name": "Reliance Industries Ltd", "token": "2885"},
    {"symbol": "INFOSYS", "name": "Infosys Ltd", "token": "1594"},
    {"symbol": "ICICIBANK", "name": "ICICI Bank Ltd", "token": "4963"},
    {"symbol": "GMRINFRA", "name": "GMR Airports Infrastructure", "token": "13528"},
    {"symbol": "IDEA", "name": "Vodafone Idea Ltd", "token": "14366"},
    {"symbol": "SUZLON", "name": "Suzlon Energy Ltd", "token": "12018"},
    {"symbol": "IDFCFIRSTB", "name": "IDFC First Bank Ltd", "token": "11184"},
    {"symbol": "PNB", "name": "Punjab National Bank", "token": "10666"}
]

# Dark UI Color Palette
UI_COLORS = {
    "CANVAS_BG": "#131722",
    "PANEL_BG": "#1e222d",
    "PANEL_ALT_BG": "#2a2e39",
    "BORDER": "#363c4e",
    "TEXT_PRIMARY": "#d1d4dc",
    "TEXT_SECONDARY": "#787b86",
    "GREEN_BULL": "#26a69a",      # Bull Green (Up / Accept / Profit)
    "RED_BEAR": "#ef5350",        # Bear Red (Down / Avoid / Loss)
    "SMMA_20": "#ff9800",         # Orange
    "SMMA_120": "#2196f3",        # Blue
    "ACCENT_BLUE": "#2962ff",
    "GOLD_WARNING": "#f57c00",
}
