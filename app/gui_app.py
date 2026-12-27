"""Launch the JSON of CAD desktop application."""
import sys

from PySide6.QtWidgets import QApplication

from app.gui.main_window import MainWindow
from app.version import __version__


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("JSON of CAD")
    app.setApplicationVersion(__version__)
    window = MainWindow(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
