"""Import the slow CAD library in a background thread."""
from PySide6.QtCore import QThread, Signal


class CadLoader(QThread):
    loaded = Signal()
    failed = Signal(str)

    def run(self):
        try:
            import app.geometry_builder  # noqa: F401  (imports build123d)
            import app.view_exporter  # noqa: F401
        except Exception as exc:
            self.failed.emit("{}: {}".format(type(exc).__name__, exc))
        else:
            self.loaded.emit()
