"""Export consistent PNG views from build123d solids using VTK."""
import tempfile
from pathlib import Path

from build123d import export_stl
from vtkmodules.vtkIOGeometry import vtkSTLReader
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer, vtkRenderWindow
from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter


VIEWS = {
    "isometric": ((1, -1, 1), (0, 0, 1)),
    "front": ((0, -1, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)),
    "side": ((1, 0, 0), (0, 0, 1)),
}


def export_views(model, output_dir, width=1200, height=900):
    """Write isometric/front/top/side PNGs and a model_3D.png isometric copy."""
    from vtkmodules.vtkIOImage import vtkPNGWriter

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(suffix="-json-of-cad") as temporary:
        mesh_path = Path(temporary) / "model.stl"
        export_stl(model, str(mesh_path))
        reader = vtkSTLReader()
        reader.SetFileName(str(mesh_path))
        reader.Update()
        for name, (direction, up) in VIEWS.items():
            renderer = vtkRenderer()
            renderer.SetBackground(1.0, 1.0, 1.0)
            actor = vtkActor()
            mapper = vtkPolyDataMapper()
            mapper.SetInputConnection(reader.GetOutputPort())
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(0.68, 0.76, 0.85)
            renderer.AddActor(actor)
            renderer.ResetCamera()
            camera = renderer.GetActiveCamera()
            center = actor.GetCenter()
            camera.SetFocalPoint(center)
            camera.SetPosition(*(center[i] + direction[i] * 5000 for i in range(3)))
            camera.SetViewUp(*up)
            renderer.ResetCamera()
            window = vtkRenderWindow()
            window.SetOffScreenRendering(1)
            window.SetSize(width, height)
            window.AddRenderer(renderer)
            window.Render()
            capture = vtkWindowToImageFilter()
            capture.SetInput(window)
            capture.Update()
            writer = vtkPNGWriter()
            writer.SetFileName(str(output / (name + "_view.png")))
            writer.SetInputConnection(capture.GetOutputPort())
            writer.Write()
            if name == "isometric":
                (output / "model_3D.png").write_bytes((output / "isometric_view.png").read_bytes())
            window.Finalize()
    return [output / (name + "_view.png") for name in VIEWS] + [output / "model_3D.png"]
