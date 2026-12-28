"""Launch the JSON of CAD desktop application."""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app.gui.main_window import MainWindow
from app.version import __version__


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("JSON of CAD")
    app.setApplicationVersion(__version__)
    window = MainWindow(sys.argv[1] if len(sys.argv) > 1 else None)
    def log_unexpected(kind, value, trace):
        sys.__excepthook__(kind, value, trace)
        window.report_error("Unexpected error", "{}: {}".format(kind.__name__, value))

    sys.excepthook = log_unexpected
    window.show()
    QTimer.singleShot(0, window.load_cad_library)  # after the window is painted
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
