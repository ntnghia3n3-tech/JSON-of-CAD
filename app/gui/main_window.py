"""Minimal JSON editor and interactive CAD preview window."""
import json
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QPlainTextEdit, QSplitter, QTabWidget,
                               QToolBar, QVBoxLayout, QWidget)

from app.gui.cad_loader import CadLoader
from app.gui.json_blocks import block_at, find_blocks, python_index
from app.gui.log_panel import LogView, WarningLamp
from app.preview_widget import PreviewWidget
from app.version import __version__

# Do not import build123d (or modules that need it) here: it takes seconds to load.
# CadLoader loads it in the background; the methods below import it when they run.


class MainWindow(QMainWindow):
    def __init__(self, initial_file=None):
        super().__init__()
        self.setWindowTitle("JSON of CAD v{}".format(__version__))
        self.resize(1280, 820)
        self.current_path = None
        self.model = None
        self.built_text = None
        self.saved_text = ""

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Open or enter a JSON model")
        self.editor.textChanged.connect(self._mark_stale)
        self.editor.cursorPositionChanged.connect(self._caret_moved)
        self.editor.viewport().setMouseTracking(True)
        self.editor.viewport().installEventFilter(self)
        self.cad_ready = True
        self.loader = None
        self._hover = None  # mouse point in the editor; None means follow the caret
        self._blocks = None  # blocks of the current text; None means not parsed yet
        self._highlighted = None
        self._highlight_timer = QTimer(self)
        self._highlight_timer.setSingleShot(True)
        self._highlight_timer.setInterval(40)
        self._highlight_timer.timeout.connect(self.update_highlight)
        self.preview = PreviewWidget()
        self.block_label = QLabel("")
        self.block_label.setWordWrap(True)
        self.status = QLabel("Open a JSON file, then click Validate or Build")
        self.status.setWordWrap(True)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("Model JSON"))
        left_layout.addWidget(self.editor)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(self.preview, 1)
        right_layout.addWidget(self.block_label)
        right_layout.addWidget(self.status)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([470, 810])
        self.log_view = LogView()
        self.tabs = QTabWidget()
        self.tabs.addTab(splitter, "Model")
        self.tabs.addTab(self.log_view, "Log")
        self.setCentralWidget(self.tabs)
        self.lamp = WarningLamp()
        self.lamp.clicked.connect(lambda: self.tabs.setCurrentWidget(self.log_view))
        self.tabs.currentChanged.connect(self._tab_changed)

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
        self.cad_buttons = []
        for title, callback in (("Open", self.open_json), ("Save", self.save_json),
                                ("Validate", self.validate), ("Build", self.build),
                                ("Export STEP", self.export_step),
                                ("Export Views", self.export_views),
                                ("Export Drawing", self.export_drawing)):
            button = QPushButton(title)
            button.clicked.connect(callback)
            toolbar.addWidget(button)
            if title not in ("Open", "Save"):
                self.cad_buttons.append(button)
        self.highlight_action = QAction("Highlight", self)
        self.highlight_action.setCheckable(True)
        self.highlight_action.setChecked(True)
        self.highlight_action.setToolTip("Color the block under the mouse or text cursor")
        self.highlight_action.toggled.connect(self.update_highlight)
        toolbar.addAction(self.highlight_action)
        self.measure_action = QAction("Measure", self)
        self.measure_action.setCheckable(True)
        self.measure_action.setToolTip("Click two points in the 3D view. Drag to rotate. Esc: cancel or clear")
        self.measure_action.toggled.connect(self._measure_toggled)
        toolbar.addAction(self.measure_action)
        self.preview.measure.hovered.connect(self.block_label.setText)
        self.preview.measure.measured.connect(self._measured)
        self.preview.measure.failed.connect(self._measure_failed)
        toolbar.addSeparator()
        toolbar.addWidget(self.lamp)
        if initial_file:
            self._load(Path(initial_file))
        self._update_title()

    def _info(self, message):
        self.status.setText(message)
        self.log_view.add("INFO", message)

    def report_error(self, title, exc):
        """Single place for errors: status line, log tab and warning lamp (no popup)."""
        message = "{}: {}".format(title, exc)
        self.status.setText(message)
        self.log_view.add("ERROR", message)
        if self.tabs.currentWidget() is not self.log_view:
            self.lamp.alarm()

    def load_cad_library(self):
        """Load build123d in the background; buttons that need it wait."""
        self.cad_ready = False
        for button in self.cad_buttons:
            button.setEnabled(False)
        self._info("Loading the CAD library... You can open and edit JSON now.")
        self.loader = CadLoader(self)
        self.loader.loaded.connect(self._cad_loaded)
        self.loader.failed.connect(lambda message: self.report_error("CAD library failed to load", message))
        self.loader.start()

    def _cad_loaded(self):
        self.cad_ready = True
        for button in self.cad_buttons:
            button.setEnabled(True)
        self._info("CAD library ready. Click Validate or Build.")
        self.update_highlight()

    def eventFilter(self, watched, event):
        if watched is self.editor.viewport():
            if event.type() == QEvent.Type.MouseMove:
                self._hover = event.position().toPoint()
                self._highlight_timer.start()
            elif event.type() == QEvent.Type.Leave:
                self._hover = None
                self._highlight_timer.start()
        return super().eventFilter(watched, event)

    def _caret_moved(self):
        self._hover = None  # the last device used wins
        self._highlight_timer.start()

    def _pointed_block(self):
        text = self.editor.toPlainText()
        if self._blocks is None:
            self._blocks = find_blocks(text)
        cursor = self.editor.textCursor() if self._hover is None else self.editor.cursorForPosition(self._hover)
        return block_at(self._blocks, python_index(text, cursor.position()))

    def update_highlight(self, *_args):
        """Color the block under the mouse or text cursor in the 3D view."""
        if not self.cad_ready:
            return
        wanted = self.highlight_action.isChecked() and not self.measure_action.isChecked()
        block = self._pointed_block() if wanted else None
        key = None if block is None else (block.index, json.dumps(block.value, sort_keys=True))
        if key == self._highlighted:
            return
        self._highlighted = key
        solid = None
        label = ""
        if block is not None:
            label = "Base" if block.is_base else "Operation {} ({})".format(block.index + 1, block.operation)
            try:
                from app.geometry_builder import shape_from_json
                if not isinstance(block.shape, dict):
                    raise ValueError("the shape is missing")
                solid = shape_from_json(block.shape)
                label += ": {}".format(block.shape["type"])
            except Exception as exc:
                # Usual while a block is being typed, so it does not start the lamp.
                label += ": cannot be drawn - {}".format(exc)
        self.block_label.setText(label)
        try:
            if solid is None:
                self.preview.clear_highlight()
            else:
                self.preview.show_highlight(solid, block.operation == "subtract")
        except Exception as exc:
            self.report_error("Highlight failed", exc)

    def _measure_toggled(self, active):
        self.update_highlight()  # no highlight while measuring: the model must be opaque
        self.block_label.setText("Measure: click the first point" if active else "")
        try:
            self.preview.set_measuring(active)
        except Exception as exc:
            self.report_error("Measuring failed", exc)
        if not active:
            self._refresh_highlight()

    def _measured(self, message):
        if self.editor.toPlainText() != self.built_text:
            message += " [JSON has changed: this is the last built model]"
        self._info(message)

    def _measure_failed(self, message):
        self.measure_action.setChecked(False)
        self.report_error("Measuring failed", message)

    def _refresh_highlight(self):
        """Draw the highlight again after the 3D view was cleared or replaced."""
        self._highlighted = None
        self._highlight_timer.start()

    def _tab_changed(self, _index):
        if self.tabs.currentWidget() is self.log_view:
            self.lamp.reset()

    def _load(self, path):
        """Read a JSON file into the editor. On failure nothing changes."""
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            self.report_error("Open failed ({})".format(path), exc)
            return
        self.current_path = path
        self.editor.setPlainText(content)
        self.saved_text = self.editor.toPlainText()
        self.model = None
        self.built_text = None
        try:
            self.preview.clear()
        except Exception as exc:
            self.report_error("Preview could not be cleared", exc)
        self._refresh_highlight()
        self._info("Opened {}. Validate or build the model.".format(path.name))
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
        self._blocks = None
        self._highlight_timer.start()
        self._update_title()
        if self.model is not None and self.editor.toPlainText() != self.built_text:
            self.status.setText("Model is out of date. Build again before exporting.")

    def validate(self):
        try:
            from app.geometry_builder import validate_document
            validate_document(self._data())
        except Exception as exc:
            self.report_error("Validation failed", exc)
            return False
        self._info("JSON is valid")
        return True

    def build(self):
        try:
            from app.geometry_builder import build_model
            model = build_model(self._data())
            bounds = model.bounding_box().size
            summary = "Built: {:.3f} × {:.3f} × {:.3f} mm; {} solid(s)".format(
                bounds.X, bounds.Y, bounds.Z, len(model.solids()))
        except Exception as exc:
            self.report_error("Build failed", exc)
            return
        self.model = model
        self.built_text = self.editor.toPlainText()
        self._info(summary)
        try:
            self.preview.show_model(model)
        except Exception as exc:
            # The model is valid and can still be exported; do not keep an old picture.
            self.report_error("Built, but the 3D preview failed", exc)
            try:
                self.preview.clear()
            except Exception as clear_exc:
                self.report_error("Preview could not be cleared", clear_exc)
        self._refresh_highlight()

    def _current_model(self):
        if self.model is None or self.built_text != self.editor.toPlainText():
            raise ValueError("Build the current JSON before exporting")
        return self.model

    def export_step(self):
        try:
            model = self._current_model()
            filename, _ = QFileDialog.getSaveFileName(self, "Export STEP", "model.step", "STEP (*.step *.stp)")
            if filename:
                from build123d import export_step
                if not export_step(model, filename):
                    raise RuntimeError("STEP writer reported a failure: {}".format(filename))
                self._info("STEP exported: {}".format(filename))
        except Exception as exc:
            self.report_error("Export failed", exc)

    def export_views(self):
        try:
            model = self._current_model()
            folder = QFileDialog.getExistingDirectory(self, "Export view images")
            if folder:
                from app.view_exporter import export_views
                paths = export_views(model, folder)
                self._info("Exported {} view images to {}".format(len(paths), folder))
        except Exception as exc:
            self.report_error("Export failed", exc)

    def export_drawing(self):
        """Write a technical drawing (PDF and DXF) with Vietnamese text."""
        try:
            model = self._current_model()
            from app.gui.drawing_dialog import DrawingDialog
            dialog = DrawingDialog(self._data()["name"], self)
            if dialog.exec() != DrawingDialog.DialogCode.Accepted:
                return
            stem = dialog.info()["number"] or "ban_ve"
            stem = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in stem)
            filename, _ = QFileDialog.getSaveFileName(self, "Export drawing (PDF + DXF)", stem + ".pdf", "PDF (*.pdf)")
            if not filename:
                return
            pdf = Path(filename)
            if pdf.suffix.lower() != ".pdf":
                pdf = pdf.with_name(pdf.name + ".pdf")
            dxf = pdf.with_suffix(".dxf")
            if dxf.exists() and QMessageBox.question(
                    self, "Replace file", "{} already exists. Replace it?".format(dxf.name)) \
                    != QMessageBox.StandardButton.Yes:
                return
            self._write_drawing(model, dialog, pdf, dxf)
        except Exception as exc:
            self.report_error("Drawing failed", exc)

    def _write_drawing(self, model, dialog, pdf, dxf):
        from app.drawing.sheet import Drawing
        from app.drawing.writers import font_problem, measure, write_dxf, write_pdf
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            drawing = Drawing(model, dialog.info(), measure, dialog.sheet_size(), dialog.notes(), dialog.view_names())
            write_pdf(drawing.pages, str(pdf), dialog.info()["title"])
            write_dxf(drawing.pages, str(dxf))
        finally:
            QApplication.restoreOverrideCursor()
        for warning in drawing.warnings + [text for text in (font_problem(),) if text]:
            self.log_view.add("WARNING", warning)
        self._info("Drawing exported: {} and {} ({}, scale {}:{}, {} sheet(s){})".format(
            pdf, dxf.name, drawing.size, *drawing.ratio, len(drawing.pages),
            "; see warnings in the Log tab" if drawing.warnings else ""))

    def open_json(self):
        if not self._confirm_discard():
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Open JSON", "", "JSON (*.json)")
        if filename:
            self._load(Path(filename))

    def save_json(self):
        if self.current_path is None:
            filename, _ = QFileDialog.getSaveFileName(self, "Save JSON", "model.json", "JSON (*.json)")
            if not filename:
                return
            self.current_path = Path(filename)
        try:
            self.current_path.write_text(self.editor.toPlainText(), encoding="utf-8")
            self.saved_text = self.editor.toPlainText()
            self._info("Saved: {}".format(self.current_path))
            self._update_title()
        except (OSError, UnicodeError) as exc:
            self.report_error("Save failed", exc)

    def closeEvent(self, event):
        if self._confirm_discard():
            if self.loader is not None:
                self.hide()
                self.loader.wait()  # a running QThread must not be destroyed
            event.accept()
        else:
            event.ignore()
