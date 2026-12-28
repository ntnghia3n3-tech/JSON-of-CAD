"""Export consistent PNG views from build123d solids using VTK."""
import shutil
import tempfile
from pathlib import Path

from build123d import export_stl
# Needed: registers the OpenGL classes. Without it VTK makes a window that draws nothing.
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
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
        if not export_stl(model, str(mesh_path)):
            raise RuntimeError("Could not write the mesh for image export")
        reader = vtkSTLReader()
        reader.SetFileName(str(mesh_path))
        reader.Update()
        if reader.GetOutput().GetNumberOfCells() == 0:
            raise RuntimeError("The mesh for image export is empty")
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
            # Orthographic views: parallel rays, so size does not depend on depth.
            camera.ParallelProjectionOn()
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
            # VTK does not raise on write errors. Write to the temporary folder first,
            # then copy: copyfile raises OSError if the target cannot be written.
            image = Path(temporary) / (name + "_view.png")
            writer.SetFileName(str(image))
            writer.SetInputConnection(capture.GetOutputPort())
            writer.Write()
            if not image.is_file() or image.stat().st_size == 0:
                raise RuntimeError("Could not render the {} view".format(name))
            shutil.copyfile(image, output / image.name)
            if name == "isometric":
                shutil.copyfile(image, output / "model_3D.png")
            window.Finalize()
    return [output / (name + "_view.png") for name in VIEWS] + [output / "model_3D.png"]
