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

    def clear(self):
        """Remove the current model from the view."""
        self.renderer.RemoveAllViewProps()
        self.view.GetRenderWindow().Render()

    def show_model(self, model):
        """Replace current preview mesh from a build123d model."""
        # The mesh is read fully into memory, so the temporary file is removed at once.
        with tempfile.TemporaryDirectory(suffix="-json-of-cad") as temporary:
            mesh_path = Path(temporary) / "model.stl"
            if not export_stl(model, str(mesh_path)):
                raise RuntimeError("Could not write the preview mesh")
            reader = vtkSTLReader()
            reader.SetFileName(str(mesh_path))
            reader.Update()
            mesh = reader.GetOutput()
        if mesh.GetNumberOfCells() == 0:
            raise RuntimeError("The preview mesh is empty")
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(mesh)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(0.72, 0.79, 0.87)
        self.renderer.RemoveAllViewProps()
        self.renderer.AddActor(actor)
        self.renderer.ResetCamera()
        self.view.GetRenderWindow().Render()
