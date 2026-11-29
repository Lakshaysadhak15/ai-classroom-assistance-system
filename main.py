"""Entry point:  python main.py"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

# Faster webcam start-up on Windows (must be set before OpenCV is imported).
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")

from config.settings import LOG_DIR, ensure_dirs  # noqa: E402


def setup_logging() -> None:
    ensure_dirs()
    handler = RotatingFileHandler(LOG_DIR / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    root.addHandler(logging.StreamHandler())     # no face images or embeddings are ever logged


def main() -> int:
    setup_logging()
    log = logging.getLogger("main")
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
    except ImportError:
        print("PySide6 is not installed. Run:  pip install -r requirements.txt")
        return 1

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    def excepthook(exc_type, exc, tb):
        log.error("Unhandled exception", exc_info=(exc_type, exc, tb))
        QMessageBox.critical(None, "Unexpected error", f"{exc_type.__name__}: {exc}\n\nDetails are in data/logs/app.log")

    sys.excepthook = excepthook

    from app.context import AppContext
    from app.errors import AppError
    from ui.main_window import MainWindow

    try:
        ctx = AppContext()
    except AppError as exc:
        QMessageBox.critical(None, "Startup failed", str(exc))
        return 1
    window = MainWindow(ctx)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
