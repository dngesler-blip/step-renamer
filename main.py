"""
STEP Renamer - Утилита для переименования компонентов в STEP файлах.
"""

import sys
import logging
from pathlib import Path

if sys.platform == "win32":
    import codecs

    try:
        sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer, "strict")
    except:
        pass

BASE_DIR = Path(__file__).parent
log_dir = BASE_DIR / "logs"
log_dir.mkdir(exist_ok=True)

import time

log_file = log_dir / f"step_renamer_{int(time.time())}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)

logger = logging.getLogger(__name__)


def check_dependencies():
    try:
        import PyQt6
    except ImportError:
        logger.error("Отсутствует PyQt6. Установите: pip install -r requirements.txt")
        return False
    return True


def main():
    logger.info("=" * 50)
    logger.info("STEP Renamer - Запуск")
    logger.info("=" * 50)

    if not check_dependencies():
        input("\nНажмите Enter для выхода...")
        sys.exit(1)

    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from main_window import MainWindow

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("STEP Renamer")
    app.setOrganizationName("STP_RENAME")

    font = QFont("Segoe UI", 10)
    app.setFont(font)

    window = MainWindow()
    window.show()

    exit_code = app.exec()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
