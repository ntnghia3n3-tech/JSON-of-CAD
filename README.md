# JSON of CAD

Parametric CAD model builder driven by JSON. The first version uses a box as the base and applies ordered `add` or `subtract` operations using boxes, cylinders, and triangular prisms. It builds and exports CAD geometry; CNC toolpaths are outside this project's scope.

## Architecture

`app/geometry_builder.py` is the independent geometry core. It accepts a parsed JSON object, validates it against `schemas/model.schema.json`, and returns a build123d model after applying operations in order. It has no GUI or command-line dependency. `app/main.py` is a thin CLI that reads JSON and exports STEP.

Box and cylinder primitives are centered at `position` (default `[0, 0, 0]`). Cylinders use the Z axis. Triangular prisms use three XY vertices, extrude symmetrically around local Z, and translate the vertex coordinate frame by `position`. See `docs/JSON_SCHEMA.md` for the complete format.

For image-to-JSON instructions, dimension certainty guidance, and a supported-feature checklist, see `docs/AI_GUIDE.md`.

For the change history, see `CHANGELOG.md`. AI assistants should read `docs/AI_MEMORY.md` before changing the code.

## Setup

Use Python 3.10 or newer, install `requirements.txt`, then run `python -m app.main parameters/example.json --step output/example.step`.

The command line MVP builds and validates geometry and exports STEP. To use the geometry core directly, import `build_model` from `app.geometry_builder` and pass it a parsed model document.

## Preview and view images

`app.preview_widget.PreviewWidget` is an embeddable PySide6/VTK widget. Call `show_model(model)` with the result of `build_model(data)`; mouse drag rotates, wheel zooms, and the standard VTK trackball style pans. `app.view_exporter.export_views(model, output_dir)` writes isometric, front, top, side, and `model_3D.png` images. This preview uses a triangulated STL mesh for display; STEP export remains based on the original CAD solid.

## Desktop GUI

Launch with `python -m app.gui_app [path-to-model.json]`. The current application version is `0.2.1` (`app/version.py`); this is independent from the JSON `schema_version`. The GUI opens and saves JSON, validates, builds and previews the model, and exports STEP or view PNGs. Undo/Redo are available in the toolbar and use the standard Ctrl+Z/Ctrl+Y shortcuts. The title marks unsaved edits with `*`; opening another file or closing the window asks whether to save, discard, or cancel. Validation/build errors are shown in a dialog and status area. Export is blocked until the current editor text has been built.
