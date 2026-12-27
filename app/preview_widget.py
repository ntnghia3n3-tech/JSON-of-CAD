"""Interactive Qt preview for build123d models through a VTK mesh bridge."""
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QWidget, QVBoxLayout
from build123d import export_stl
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.vtkIOGeometry import vtkSTLReader
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera


class PreviewWidget(QWidget):
    """Embeddable rotate/zoom/pan model preview."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = QVTKRenderWindowInteractor(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.renderer = vtkRenderer()
        self.renderer.SetBackground(0.94, 0.96, 0.98)
        self.view.GetRenderWindow().AddRenderer(self.renderer)
        self.view.SetInteractorStyle(vtkInteractorStyleTrackballCamera())
        self.view.Initialize()
        self._mesh_file = None

    def show_model(self, model):
        """Replace current preview mesh from a build123d model."""
        with tempfile.NamedTemporaryFile(suffix=".stl", delete=False) as temp:
            self._mesh_file = Path(temp.name)
        export_stl(model, str(self._mesh_file))
        reader = vtkSTLReader()
        reader.SetFileName(str(self._mesh_file))
        reader.Update()
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(reader.GetOutputPort())
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(0.72, 0.79, 0.87)
        self.renderer.RemoveAllViewProps()
        self.renderer.AddActor(actor)
        self.renderer.ResetCamera()
        self.view.GetRenderWindow().Render()

    def closeEvent(self, event):
        if self._mesh_file:
            self._mesh_file.unlink(missing_ok=True)
        super().closeEvent(event)
