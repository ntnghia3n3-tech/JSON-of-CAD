"""Interactive Qt preview for build123d models through a VTK mesh bridge."""
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QWidget, QVBoxLayout
# Needed: registers the OpenGL classes. Without it VTK makes a window that draws nothing.
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.vtkIOGeometry import vtkSTLReader
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera

from app.gui.measure_tool import MeasureTool


MODEL_COLOR = (0.72, 0.79, 0.87)
ADD_COLOR = (1.0, 0.55, 0.0)  # orange: base and added blocks
SUBTRACT_COLOR = (0.88, 0.13, 0.13)  # red: removed blocks


def mesh_from_solid(solid):
    """Triangulate a build123d shape into VTK data."""
    from build123d import export_stl  # slow to import, see app/gui/cad_loader.py

    # The mesh is read fully into memory, so the temporary file is removed at once.
    with tempfile.TemporaryDirectory(suffix="-json-of-cad") as temporary:
        mesh_path = Path(temporary) / "model.stl"
        if not export_stl(solid, str(mesh_path)):
            raise RuntimeError("Could not write the preview mesh")
        reader = vtkSTLReader()
        reader.SetFileName(str(mesh_path))
        reader.Update()
        mesh = reader.GetOutput()
    if mesh.GetNumberOfCells() == 0:
        raise RuntimeError("The preview mesh is empty")
    return mesh


def make_actor(mesh, color):
    mapper = vtkPolyDataMapper()
    mapper.SetInputData(mesh)
    mapper.ScalarVisibilityOff()
    actor = vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*color)
    return actor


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
        self.model_actor = None
        self.highlight_actor = None
        self.measure = MeasureTool(self.view, self.renderer)

    def _render(self):
        self.view.GetRenderWindow().Render()

    def clear(self):
        """Remove the current model and highlight from the view."""
        self.renderer.RemoveAllViewProps()
        self.model_actor = None
        self.highlight_actor = None
        self.measure.set_model(None, None)
        self._render()

    def show_model(self, model):
        """Replace current preview mesh from a build123d model. Also removes the highlight."""
        mesh = mesh_from_solid(model)
        actor = make_actor(mesh, MODEL_COLOR)
        self.renderer.RemoveAllViewProps()
        self.highlight_actor = None
        self.model_actor = actor
        self.renderer.AddActor(actor)
        self.measure.set_model(model, mesh)
        self.renderer.ResetCamera()
        self._render()

    def show_highlight(self, solid, subtract=False):
        """Draw one block in another color; the model turns translucent to show hidden parts."""
        actor = make_actor(mesh_from_solid(solid), SUBTRACT_COLOR if subtract else ADD_COLOR)
        # Pull the highlight forward a little, so faces shared with the model do not flicker.
        actor.GetMapper().SetResolveCoincidentTopologyToPolygonOffset()
        actor.GetMapper().SetRelativeCoincidentTopologyPolygonOffsetParameters(-1.0, -1.0)
        self._drop_highlight()
        self.highlight_actor = actor
        self.renderer.AddActor(actor)
        if self.model_actor is None:
            self.renderer.ResetCamera()
        else:
            self.model_actor.GetProperty().SetOpacity(0.35)
            self.renderer.ResetCameraClippingRange()
        self._render()

    def set_measuring(self, active):
        """Turn distance measuring with the mouse on or off."""
        self.measure.set_active(active)
        self._render()

    def clear_highlight(self):
        """Remove the highlight and show the model solid again."""
        self._drop_highlight()
        self._render()

    def _drop_highlight(self):
        if self.highlight_actor is not None:
            self.renderer.RemoveActor(self.highlight_actor)
            self.highlight_actor = None
        if self.model_actor is not None:
            self.model_actor.GetProperty().SetOpacity(1.0)
