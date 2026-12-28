"""Measure distances with the mouse in the 3D view. Snapping is in app/gui/snap.py."""
import numpy as np
from PySide6.QtCore import QEvent, QObject, Qt, Signal
# Needed: registers the text renderer. Without it labels are not drawn.
import vtkmodules.vtkRenderingFreeType  # noqa: F401
from vtkmodules.vtkCommonCore import reference, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkCellLocator, vtkPolyData
from vtkmodules.vtkRenderingCore import (vtkActor, vtkBillboardTextActor3D, vtkPolyDataMapper,
                                         vtkRenderer)

from app.gui.snap import Snap, SnapEngine, View, curves_from_model, describe_distance

HOVER_COLOR = (0.0, 0.65, 0.2)
MEASURE_COLOR = (0.75, 0.0, 0.55)
EDGE_COLOR = (0.12, 0.14, 0.18)
CLICK_PIXELS = 4  # a longer mouse move is a rotation, not a click


class MeasureTool(QObject):
    hovered = Signal(str)
    measured = Signal(str)
    failed = Signal(str)

    def __init__(self, view, renderer):
        super().__init__(view)
        self.view, self.renderer = view, renderer
        self.active = False
        self.model = self.mesh = self.engine = self.locator = None
        self.first = None
        self._press = None
        self._shown = None  # what the hover marks show now
        self._edges = None  # outline of the model while measuring
        self._hover_actors, self._first_actors, self._kept_actors = [], [], []
        # A second layer with the same camera: marks are never hidden by the model.
        self.overlay = vtkRenderer()
        self.overlay.SetLayer(1)
        self.overlay.InteractiveOff()
        self.overlay.SetActiveCamera(renderer.GetActiveCamera())
        window = view.GetRenderWindow()
        window.SetNumberOfLayers(2)
        window.AddRenderer(self.overlay)
        view.installEventFilter(self)

    # --- state -----------------------------------------------------------------
    def set_model(self, model, mesh):
        """New model (or None): old measurements no longer apply."""
        self.model, self.mesh = model, mesh
        self._show_edges(False)
        self.engine = self.locator = None  # made when first needed
        self.clear()
        self._show_edges(self.active)

    def set_active(self, active):
        self.active = active
        self._press = None
        self.clear()
        self._show_edges(active)
        if active:
            self.view.setCursor(Qt.CursorShape.CrossCursor)
            self.view.setFocus()
        else:
            self.view.unsetCursor()

    def _show_edges(self, show):
        """Draw the CAD edges, so faces of the same color can be told apart."""
        if self._edges is not None:
            self.renderer.RemoveActor(self._edges)
            self._edges = None
        if show and self.model is not None:
            self._prepare()
            self._edges = self._lines([c.samples() for c in self.engine.curves], EDGE_COLOR, 1.5)
            mapper = self._edges.GetMapper()  # in front of the faces that share the edge
            mapper.SetResolveCoincidentTopologyToPolygonOffset()
            mapper.SetRelativeCoincidentTopologyLineOffsetParameters(-2.0, -2.0)
            self.renderer.AddActor(self._edges)

    def clear(self):
        self.first = None
        for group in (self._hover_actors, self._first_actors, self._kept_actors):
            self._remove(group)

    def cancel(self):
        """Esc: drop the first point; if there is none, remove all measurements."""
        if self.first is not None:
            self.first = None
            self._remove(self._first_actors)
            self._remove(self._hover_actors)
        else:
            self.clear()
        self._render()

    # --- mouse -----------------------------------------------------------------
    def eventFilter(self, _watched, event):
        """Watch the mouse but let VTK have every event, so rotate and zoom still work."""
        if self.active:
            try:
                self._handle(event)
            except Exception as exc:
                self.active = False  # do not repeat the error at every mouse move
                self.failed.emit("{}: {}".format(type(exc).__name__, exc))
        return False

    def _handle(self, event):
        kind = event.type()
        if kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.cancel()
        elif kind == QEvent.Type.Leave:
            self._remove(self._hover_actors)
            self._render()
        elif kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position()
        elif kind == QEvent.Type.MouseMove and event.buttons() == Qt.MouseButton.NoButton:
            self.hover(self._pixel(event.position()))
        elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            press, self._press = self._press, None
            if press is not None and (event.position() - press).manhattanLength() <= CLICK_PIXELS:
                self.click(self._pixel(event.position()))

    def _pixel(self, position):
        """Qt position (from the top, logical pixels) to VTK position (from the bottom, real pixels)."""
        ratio = self.view.devicePixelRatioF()
        return position.x() * ratio, self.view.GetRenderWindow().GetSize()[1] - 1 - position.y() * ratio

    # --- picking ---------------------------------------------------------------
    def _prepare(self):
        if self.engine is None:
            self.engine = SnapEngine(curves_from_model(self.model))
            self.locator = vtkCellLocator()
            self.locator.SetDataSet(self.mesh)
            self.locator.BuildLocator()

    def _hit(self, start, end):
        """First point where a line meets the model, or None."""
        t, sub_id = reference(0.0), reference(0)
        x, pcoords = [0.0] * 3, [0.0] * 3
        if self.locator.IntersectWithLine(start, end, 0.0, t, x, pcoords, sub_id):
            return np.array(x)
        return None

    def find(self, pixel):
        """Snap at a pixel, or a plain surface point, or None beside the model."""
        if self.model is None:
            return None
        self._prepare()
        camera = self.renderer.GetActiveCamera()
        matrix = camera.GetCompositeProjectionTransformMatrix(self.renderer.GetTiledAspectRatio(), -1, 1)
        view = View([[matrix.GetElement(i, j) for j in range(4)] for i in range(4)],
                    self.view.GetRenderWindow().GetSize())
        eye = np.array(camera.GetPosition())
        tolerance = 1e-3 * self.mesh.GetLength()

        def visible(point):
            hit = self._hit(eye, point)
            return hit is None or np.linalg.norm(hit - point) <= tolerance

        first = None if self.first is None else self.first.point
        snap = self.engine.find(view, pixel, visible, first, 12.0 * self.view.devicePixelRatioF())
        if snap is None:
            origin, direction = view.ray(pixel)
            hit = self._hit(origin, origin + direction)
            snap = None if hit is None else Snap("surface", hit)
        return snap

    def hover(self, pixel):
        if self.model is None:
            self.hovered.emit("Measure: build a model first")
            return
        snap = self.find(pixel)
        shown = None if snap is None else (snap.kind, tuple(snap.point))
        if shown == self._shown and (shown is None or self._hover_actors):
            return  # nothing new to draw
        self._remove(self._hover_actors)
        self._shown = shown
        step = "first" if self.first is None else "second"
        if snap is None:
            self.hovered.emit("Measure: click the {} point".format(step))
        else:
            if snap.curve is not None:
                self._add(self._hover_actors, self._line(snap.curve.samples(), HOVER_COLOR, 4))
            self._add(self._hover_actors, self._dot(snap.point, HOVER_COLOR))
            text = "Measure, {} point: {}".format(step, snap.describe())
            if self.first is not None:
                self._add(self._hover_actors, self._line([self.first.point, snap.point], HOVER_COLOR, 2))
                text += " | {:.3f} mm".format(describe_distance(self.first, snap)[0])
            self.hovered.emit(text)
        self._render()

    def click(self, pixel):
        snap = self.find(pixel) if self.model is not None else None
        if snap is None:
            return
        self._remove(self._hover_actors)
        if self.first is None:
            self.first = snap
            self._add(self._first_actors, self._dot(snap.point, MEASURE_COLOR))
        else:
            first, self.first = self.first, None
            self._remove(self._first_actors)
            distance, text = describe_distance(first, snap)
            self._add(self._kept_actors, self._line([first.point, snap.point], MEASURE_COLOR, 3))
            self._add(self._kept_actors, self._dot(first.point, MEASURE_COLOR))
            self._add(self._kept_actors, self._dot(snap.point, MEASURE_COLOR))
            self._add(self._kept_actors, self._text((first.point + snap.point) / 2, "{:.3f} mm".format(distance)))
            self.measured.emit(text)
        self._render()

    # --- drawing ---------------------------------------------------------------
    def _render(self):
        self.view.GetRenderWindow().Render()

    def _add(self, group, actor):
        group.append(actor)
        self.overlay.AddActor(actor)

    def _remove(self, group):
        for actor in group:
            self.overlay.RemoveActor(actor)
        group.clear()

    @staticmethod
    def _actor(data, color):
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(data)
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*color)
        actor.GetProperty().LightingOff()
        return actor

    def _line(self, points, color, width):
        return self._lines([points], color, width)

    def _lines(self, polylines, color, width):
        data, vtk_points, cells = vtkPolyData(), vtkPoints(), vtkCellArray()
        for points in polylines:
            cells.InsertNextCell(len(points))
            for p in points:
                cells.InsertCellPoint(vtk_points.InsertNextPoint(*p))
        data.SetPoints(vtk_points)
        data.SetLines(cells)
        actor = self._actor(data, color)
        actor.GetProperty().SetLineWidth(width * self.view.devicePixelRatioF())
        return actor

    def _dot(self, point, color):
        data, vtk_points, cells = vtkPolyData(), vtkPoints(), vtkCellArray()
        cells.InsertNextCell(1)
        cells.InsertCellPoint(vtk_points.InsertNextPoint(*point))
        data.SetPoints(vtk_points)
        data.SetVerts(cells)
        actor = self._actor(data, color)
        actor.GetProperty().SetPointSize(11 * self.view.devicePixelRatioF())
        actor.GetProperty().RenderPointsAsSpheresOn()
        return actor

    def _text(self, point, text):
        actor = vtkBillboardTextActor3D()
        actor.SetPosition(*point)
        actor.SetInput(text)
        actor.SetDisplayOffset(8, 8)
        style = actor.GetTextProperty()
        style.SetFontSize(int(18 * self.view.devicePixelRatioF()))
        style.SetBold(True)
        style.SetColor(*MEASURE_COLOR)
        style.SetBackgroundColor(1, 1, 1)
        style.SetBackgroundOpacity(0.85)
        return actor
