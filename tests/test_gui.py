import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from app.gui import main_window

EXAMPLE = (Path(__file__).resolve().parents[1] / "parameters" / "example.json").read_text(encoding="utf-8")


class FakePreview(QWidget):
    """Stands in for VTK, which needs a real display."""
    model = None
    fail = False

    def show_model(self, model):
        if self.fail:
            raise RuntimeError("no OpenGL")
        self.model = model

    def clear(self):
        self.model = None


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
