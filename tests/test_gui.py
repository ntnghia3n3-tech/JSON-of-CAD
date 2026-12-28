import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from app.gui import main_window

EXAMPLE = (Path(__file__).resolve().parents[1] / "parameters" / "example.json").read_text(encoding="utf-8")


class FakeMeasure(QObject):
    hovered = Signal(str)
    measured = Signal(str)
    failed = Signal(str)


class FakePreview(QWidget):
    """Stands in for VTK, which needs a real display."""
    model = None
    highlight = None
    fail = False
    measuring = False

    def __init__(self):
        super().__init__()
        self.measure = FakeMeasure()

    def set_measuring(self, active):
        self.measuring = active

    def show_model(self, model):
        if self.fail:
            raise RuntimeError("no OpenGL")
        self.model = model

    def clear(self):
        self.model = None
        self.highlight = None

    def show_highlight(self, solid, subtract=False):
        self.highlight = (solid, subtract)

    def clear_highlight(self):
        self.highlight = None


@pytest.fixture
def window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main_window, "PreviewWidget", FakePreview)
    return lambda *args: main_window.MainWindow(*args)


def test_new_window_is_not_modified(window):
    assert not window().windowTitle().startswith("*")


@pytest.mark.parametrize("content", [None, b'{"name": "\xe9"}'])
def test_unreadable_startup_file_is_logged(window, tmp_path, content):
    path = tmp_path / "bad.json"
    if content is not None:
        path.write_bytes(content)
    w = window(str(path))
    assert w.current_path is None
    assert "[ERROR] Open failed" in w.log_view.toPlainText()
    assert w.lamp.is_blinking()


def test_lamp_stops_when_log_tab_is_opened(window):
    w = window()
    w.editor.setPlainText("{")
    assert not w.validate()
    assert w.lamp.is_blinking()
    w.tabs.setCurrentWidget(w.log_view)
    assert not w.lamp.is_blinking()


def test_open_clears_the_old_preview(window, tmp_path):
    w = window()
    w.editor.setPlainText(EXAMPLE)
    w.build()
    assert w.preview.model is not None
    path = tmp_path / "other.json"
    path.write_text(EXAMPLE, encoding="utf-8")
    w._load(path)
    assert w.preview.model is None and w.model is None


def test_preview_failure_is_logged_and_model_kept(window):
    w = window()
    w.preview.fail = True
    w.editor.setPlainText(EXAMPLE)
    w.build()
    assert w.model is not None
    assert "3D preview failed" in w.log_view.toPlainText()


def put_caret(w, text):
    cursor = w.editor.textCursor()
    cursor.setPosition(w.editor.toPlainText().index(text))
    w.editor.setTextCursor(cursor)
    w.update_highlight()


def test_caret_highlights_the_block(window):
    w = window()
    w.editor.setPlainText(EXAMPLE)
    put_caret(w, '"base"')
    solid, subtract = w.preview.highlight
    assert solid.volume == pytest.approx(60000) and not subtract
    put_caret(w, "[35, 15, 0]")
    solid, subtract = w.preview.highlight
    assert (solid.center().X, solid.center().Y) == pytest.approx((35, 15)) and subtract
    assert "Operation 4 (subtract)" in w.block_label.text()
    put_caret(w, '"units"')
    assert w.preview.highlight is None


def test_mouse_wins_until_it_leaves(window):
    w = window()
    w.show()
    w.editor.setLineWrapMode(w.editor.LineWrapMode.NoWrap)
    w.editor.setPlainText(EXAMPLE)
    put_caret(w, '"base"')
    cursor = w.editor.textCursor()
    cursor.setPosition(EXAMPLE.index('{"operation"') + 3)
    point = QPointF(w.editor.cursorRect(cursor).center())
    viewport = w.editor.viewport()
    QApplication.sendEvent(viewport, QMouseEvent(
        QEvent.Type.MouseMove, point, viewport.mapToGlobal(point), Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    w.update_highlight()
    assert "Operation 1" in w.block_label.text()
    QApplication.sendEvent(viewport, QEvent(QEvent.Type.Leave))
    w.update_highlight()
    assert w.block_label.text().startswith("Base")
    w.saved_text = w.editor.toPlainText()
    w.close()


def test_unfinished_block_is_not_an_alarm(window):
    w = window()
    w.editor.setPlainText(EXAMPLE.replace('"length": 100', '"length": 0'))
    put_caret(w, '"base"')
    assert "cannot be drawn" in w.block_label.text()
    assert w.preview.highlight is None and not w.lamp.is_blinking()


def test_highlight_can_be_turned_off(window):
    w = window()
    w.editor.setPlainText(EXAMPLE)
    put_caret(w, '"base"')
    w.highlight_action.setChecked(False)
    assert w.preview.highlight is None


def test_background_loading(window):
    w = window()
    w.load_cad_library()
    assert not any(b.isEnabled() for b in w.cad_buttons)
    assert w.loader.wait(60000)
    QApplication.processEvents()
    assert all(b.isEnabled() for b in w.cad_buttons)


def test_gui_import_does_not_load_the_cad_library():
    code = "import sys, app.gui_app; sys.exit('build123d' in sys.modules)"
    root = Path(__file__).resolve().parents[1]
    assert subprocess.run([sys.executable, "-c", code], cwd=root).returncode == 0


def test_opengl_is_registered_before_the_cad_library():
    code = ("import app.gui_app; from vtkmodules.vtkRenderingCore import vtkRenderWindow; "
            "assert 'OpenGL' in vtkRenderWindow().GetClassName()")
    root = Path(__file__).resolve().parents[1]
    assert subprocess.run([sys.executable, "-c", code], cwd=root).returncode == 0


def test_measure_mode(window):
    w = window()
    w.editor.setPlainText(EXAMPLE)
    put_caret(w, '"base"')
    w.measure_action.setChecked(True)
    assert w.preview.measuring and w.preview.highlight is None
    w.preview.measure.measured.emit("Distance 70.000 mm")
    assert "Distance 70.000 mm [JSON has changed" in w.log_view.toPlainText()
    w.preview.measure.failed.emit("boom")
    assert not w.preview.measuring and w.lamp.is_blinking()
    assert "Measuring failed: boom" in w.log_view.toPlainText()
