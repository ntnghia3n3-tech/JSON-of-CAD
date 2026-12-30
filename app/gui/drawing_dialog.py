"""Form for the title block of a technical drawing. Vietnamese, like the drawing itself."""
from datetime import date

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
                               QPlainTextEdit)

from app.drawing.sheet import A4_LANDSCAPE, FIELDS, SIZES

SIZE_NAMES = {"A4": "A4 (đặt đứng, theo TCVN 7285)", A4_LANDSCAPE: "A4 nằm ngang (theo ISO, không theo TCVN)"}
REMEMBERED = ("owner", "author", "approver", "material")


class DrawingDialog(QDialog):
    def __init__(self, name, parent=None, settings=None):
        super().__init__(parent)
        self.setWindowTitle("Xuất bản vẽ kỹ thuật")
        self.setMinimumWidth(480)
        self.settings = settings or QSettings("JSON of CAD", "JSON of CAD")
        form = QFormLayout(self)
        self.edits = {}
        for field, caption, needed in FIELDS:
            edit = QLineEdit()
            if field in REMEMBERED:
                edit.setText(str(self.settings.value("drawing/" + field, "") or ""))
            self.edits[field] = edit
            form.addRow(caption + (" *" if needed else ""), edit)
        self.edits["title"].setText(name)
        self.edits["date"].setText(date.today().strftime("%d/%m/%Y"))
        self.size_box = QComboBox()
        self.size_box.addItem("Tự động theo TCVN (A4 đứng hoặc A3 ngang)", "auto")
        for size in SIZES:
            self.size_box.addItem(SIZE_NAMES.get(size, size + " (nằm ngang)"), size)
        form.addRow("Khổ giấy", self.size_box)
        self.notes_edit = QPlainTextEdit(str(self.settings.value("drawing/notes", "") or ""))
        self.notes_edit.setPlaceholderText("Mỗi dòng một yêu cầu. Ví dụ:\nDung sai chung theo ISO 2768-m\nĐộ nhám các mặt gia công Ra 3,2\nLỗ Ø5: ta rô M6 suốt chiều dày")
        self.notes_edit.setMaximumHeight(110)
        form.addRow("Yêu cầu kỹ thuật", self.notes_edit)
        self.names_box = QCheckBox("Ghi tên hình chiếu (tiêu chuẩn không bắt buộc)")
        self.names_box.setChecked(self.settings.value("drawing/names", "false") in (True, "true"))
        form.addRow("", self.names_box)
        form.addRow("", QLabel("* Mục bắt buộc theo TCVN 3821. Có thể để trống để điền tay sau."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Xuất bản vẽ")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def info(self):
        return {field: edit.text().strip() for field, edit in self.edits.items()}

    def notes(self):
        return self.notes_edit.toPlainText()

    def sheet_size(self):
        return self.size_box.currentData()

    def view_names(self):
        return self.names_box.isChecked()

    def accept(self):
        for field in REMEMBERED:
            self.settings.setValue("drawing/" + field, self.info()[field])
        self.settings.setValue("drawing/notes", self.notes())
        self.settings.setValue("drawing/names", "true" if self.view_names() else "false")
        super().accept()
