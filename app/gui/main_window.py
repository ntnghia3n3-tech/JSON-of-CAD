"""Minimal JSON editor and interactive CAD preview window."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QFileDialog, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QPlainTextEdit, QSplitter, QToolBar,
                               QVBoxLayout, QWidget)
from build123d import export_step

from app.geometry_builder import build_model, validate_document
from app.preview_widget import PreviewWidget
from app.view_exporter import export_views
from app.version import __version__


class MainWindow(QMainWindow):
    def __init__(self, initial_file=None):
        super().__init__()
        self.setWindowTitle("JSON of CAD v{}".format(__version__))
        self.resize(1280, 820)
        self.current_path = Path(initial_file) if initial_file else None
        self.model = None
        self.built_text = None
        self.saved_text = None

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Open or enter a JSON model")
        self.editor.textChanged.connect(self._mark_stale)
        self.preview = PreviewWidget()
        self.status = QLabel("Open a JSON file, then click Validate or Build")
        self.status.setWordWrap(True)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("Model JSON"))
        left_layout.addWidget(self.editor)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(self.preview, 1)
        right_layout.addWidget(self.status)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([470, 810])
        self.setCentralWidget(splitter)

        toolbar = QToolBar("Actions", self)
        self.addToolBar(toolbar)
        undo_action = QAction("Undo", self)
        undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        undo_action.triggered.connect(self.editor.undo)
        redo_action = QAction("Redo", self)
        redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        redo_action.triggered.connect(self.editor.redo)
        self.addAction(undo_action)
        self.addAction(redo_action)
        toolbar.addAction(undo_action)
        toolbar.addAction(redo_action)
        for title, callback in (("Open", self.open_json), ("Save", self.save_json),
                                ("Validate", self.validate), ("Build", self.build),
                                ("Export STEP", self.export_step),
                                ("Export Views", self.export_views)):
            button = QPushButton(title)
            button.clicked.connect(callback)
            toolbar.addWidget(button)
        if self.current_path and self.current_path.exists():
            self.editor.setPlainText(self.current_path.read_text(encoding="utf-8"))
            self.saved_text = self.editor.toPlainText()
        self._update_title()

    def _update_title(self):
        filename = self.current_path.name if self.current_path else "Untitled"
        dirty = self.editor.toPlainText() != self.saved_text
        self.setWindowTitle("{}{} — JSON of CAD v{}".format("*" if dirty else "", filename, __version__))

    def _confirm_discard(self):
        if self.editor.toPlainText() == self.saved_text:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes", "Save changes before continuing?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
            QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            self.save_json()
            return self.editor.toPlainText() == self.saved_text
        return True

    def _data(self):
        try:
            return json.loads(self.editor.toPlainText())
        except json.JSONDecodeError as exc:
            raise ValueError("JSON syntax error at line {}, column {}: {}".format(
                exc.lineno, exc.colno, exc.msg)) from exc

    def _mark_stale(self):
        self._update_title()
        if self.model is not None and self.editor.toPlainText() != self.built_text:
            self.status.setText("Model is out of date. Build again before exporting.")

    def validate(self):
        try:
            validate_document(self._data())
            self.status.setText("JSON is valid")
            return True
        except Exception as exc:
            self.status.setText("Validation failed: {}".format(exc))
            QMessageBox.warning(self, "Validation failed", str(exc))
            return False

    def build(self):
        try:
            data = self._data()
            model = build_model(data)
            self.model = model
            self.built_text = self.editor.toPlainText()
            self.preview.show_model(model)
            bounds = model.bounding_box().size
            self.status.setText("Built: {:.3f} × {:.3f} × {:.3f} mm; {} solid(s)".format(
                bounds.X, bounds.Y, bounds.Z, len(model.solids())))
        except Exception as exc:
            self.status.setText("Build failed: {}".format(exc))
            QMessageBox.critical(self, "Build failed", str(exc))

    def _current_model(self):
        if self.model is None or self.built_text != self.editor.toPlainText():
            raise ValueError("Build the current JSON before exporting")
        return self.model

    def export_step(self):
        try:
            model = self._current_model()
            filename, _ = QFileDialog.getSaveFileName(self, "Export STEP", "model.step", "STEP (*.step *.stp)")
            if filename:
                export_step(model, filename)
                self.status.setText("STEP exported: {}".format(filename))
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))

    def export_views(self):
        try:
            model = self._current_model()
            folder = QFileDialog.getExistingDirectory(self, "Export view images")
            if folder:
                paths = export_views(model, folder)
                self.status.setText("Exported {} view images to {}".format(len(paths), folder))
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))

    def open_json(self):
        if not self._confirm_discard():
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Open JSON", "", "JSON (*.json)")
        if filename:
            try:
                content = Path(filename).read_text(encoding="utf-8")
                self.current_path = Path(filename)
                self.editor.setPlainText(content)
                self.saved_text = content
                self.model = None
                self.built_text = None
                self.status.setText("Opened {}. Validate or build the model.".format(self.current_path.name))
                self._update_title()
            except OSError as exc:
                QMessageBox.critical(self, "Open failed", str(exc))

    def save_json(self):
        if self.current_path is None:
            filename, _ = QFileDialog.getSaveFileName(self, "Save JSON", "model.json", "JSON (*.json)")
            if not filename:
                return
            self.current_path = Path(filename)
        try:
            self.current_path.write_text(self.editor.toPlainText(), encoding="utf-8")
            self.saved_text = self.editor.toPlainText()
            self.status.setText("Saved: {}".format(self.current_path))
            self._update_title()
        except OSError as exc:
            QMessageBox.critical(self, "Save failed", str(exc))

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()
