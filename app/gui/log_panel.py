"""Log view and blinking warning lamp."""
from datetime import datetime

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QPlainTextEdit, QToolButton


class LogView(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(5000)

    def add(self, level, message):
        self.appendPlainText("{} [{}] {}".format(datetime.now().strftime("%H:%M:%S"), level, message))


class WarningLamp(QToolButton):
    """Grey when idle; blinks red until reset() is called."""
    COLORS = {False: "#b0b0b0", True: "#e02020"}
    blinking_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setToolTip("Unread errors - click to open the Log tab")
        self.setAutoRaise(True)
        self._lit = False
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(lambda: self._paint(not self._lit))
        self._paint(False)

    def _paint(self, lit):
        self._lit = lit
        self.setText("● Errors")
        self.setStyleSheet("QToolButton {{ color: {}; }}".format(self.COLORS[lit]))

    def is_blinking(self):
        return self.timer.isActive()

    def alarm(self):
        self._paint(True)
        self.timer.start()
        self.blinking_changed.emit(True)

    def reset(self):
        self.timer.stop()
        self._paint(False)
        self.blinking_changed.emit(False)
