"""
main.py — Application entry point with timestamped startup sequence logging.

Startup timeline logged:
  T0  — main() entered
  T1  — QApplication created
  T2  — MainWindow() constructor returned (UI skeleton only)
  T3  — window.show() called  ← TIME-TO-FIRST-RENDER (must be < 2 s)
  T4  — (logged inside app.py via StartupWorker.ready signal)  ← FULLY OPERATIONAL
"""

import sys
import time
from PyQt6.QtWidgets import QApplication
from config.settings import settings, get_logger

logger = get_logger("MainApp")


def main():
    T0 = time.perf_counter()
    logger.info(
        f"[STARTUP T0] NSE AI/ML Stock Screener starting "
        f"(DATA_SOURCE={settings.DATA_SOURCE}) …"
    )

    app = QApplication(sys.argv)
    app.setApplicationName("NSE AI/ML Stock Screener & Technical Analysis System")
    T1 = time.perf_counter()
    logger.info(f"[STARTUP T1] QApplication ready in {T1 - T0:.3f}s")

    # Import here so the import cost is captured in the timeline
    from dashboard.app import MainWindow
    window = MainWindow()
    T2 = time.perf_counter()
    logger.info(
        f"[STARTUP T2] MainWindow() constructor returned in {T2 - T0:.3f}s "
        f"(UI skeleton + background worker started)"
    )

    window.show()
    T3 = time.perf_counter()
    logger.info(
        f"[STARTUP T3] *** Window visible and responsive in {T3 - T0:.3f}s *** "
        f"(background worker still loading…)"
    )

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
