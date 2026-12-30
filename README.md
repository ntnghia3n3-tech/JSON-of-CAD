# JSON of CAD

Parametric CAD model builder driven by JSON. The first version uses a box as the base and applies ordered `add` or `subtract` operations using boxes, cylinders, and triangular prisms. It builds and exports CAD geometry; CNC toolpaths are outside this project's scope.

## Architecture

`app/geometry_builder.py` is the independent geometry core. It accepts a parsed JSON object, validates it against `schemas/model.schema.json`, and returns a build123d model after applying operations in order. It has no GUI or command-line dependency. `app/main.py` is a thin CLI that reads JSON and exports STEP.

Box and cylinder primitives are centered at `position` (default `[0, 0, 0]`). Cylinders use the Z axis. Triangular prisms use three XY vertices, extrude symmetrically around local Z, and translate the vertex coordinate frame by `position`. See `docs/JSON_SCHEMA.md` for the complete format.

For image-to-JSON instructions, dimension certainty guidance, and a supported-feature checklist, see `docs/AI_GUIDE.md`.

For the change history, see `CHANGELOG.md`. AI assistants should read `docs/AI_MEMORY.md` before changing the code.

## Setup

Use Python 3.10 to 3.13, install `requirements.txt`, then run `python -m app.main parameters/example.json --step output/example.step`.

The command line MVP builds and validates geometry and exports STEP. To use the geometry core directly, import `build_model` from `app.geometry_builder` and pass it a parsed model document.

## Tests

Run `python -m pytest`. The image export tests need a display (on a headless Linux machine use `xvfb-run -a -s "-noreset" python -m pytest`).

## Technical drawing (PDF + DXF, Vietnamese)

Build the model, click **Export Drawing** and fill in the title block. One PDF and one DXF with the same name are written. The entries are remembered for the next drawing.

Rules used: sheet and frame TCVN 7285 (ISO 5457), scales TCVN 7286 (ISO 5455), lines TCVN 8-24 (ISO 128-24) line group 0.5, views TCVN 8-30 (ISO 128-30) with first-angle projection, dimensions TCVN 7583-1 (ISO 129-1), title block fields TCVN 3821 (ISO 7200).

- Views: front, top (below), left (on the right), and an isometric view if there is space.
- All positions are measured from the lower left corner and from the bottom face. Equal holes share one text such as `4×Ø5 xuyên suốt` or `2×Ø6 sâu 4`.
- With more than 12 positions along X or Y, points are numbered and a coordinate table is put on extra sheets.
- Sheet direction follows TCVN 7285:2003: A4 is upright, A3 to A0 are landscape. **A4 nằm ngang** is an extra choice allowed by ISO 5457:1999/Amd 1:2010 but not by the TCVN; its title block is 120 mm wide.
- **Khổ giấy: Tự động** uses A4 if the part fits at 1:1 or larger, otherwise A3. The largest standard scale that fits is chosen.

Letters follow ISO 3098 (TCVN 7284) with the included font osifont. No font has to be installed: the PDF contains the font, and in the DXF letters are filled outlines, so they look the same in every CAD program but cannot be edited as text.

Check every drawing before use. Write tolerances, surface roughness and threads in **Yêu cầu kỹ thuật**. There are no sections. If the part changes, export the drawing again: DXF dimensions are plain lines and text.

## Windows quick start

Install the packages once with `python -m pip install -r requirements.txt` (Python 3.10 to 3.13). Then double-click `run_gui.bat`, or drag a JSON file onto it. The launcher runs `python -m app.gui_app` and does not install anything.

## Preview and view images

`app.preview_widget.PreviewWidget` is an embeddable PySide6/VTK widget. Call `show_model(model)` with the result of `build_model(data)`; mouse drag rotates, wheel zooms, and the standard VTK trackball style pans. `app.view_exporter.export_views(model, output_dir)` writes isometric, front, top, side, and `model_3D.png` images using parallel (orthographic) projection. The preview and the images use a triangulated STL mesh; STEP export remains based on the original CAD solid.

## Desktop GUI

Launch with `python -m app.gui_app [path-to-model.json]`. The current application version is `0.6.1` (`app/version.py`); this is independent from the JSON `schema_version`. The GUI opens and saves JSON, validates, builds and previews the model, and exports STEP or view PNGs. Undo/Redo are available in the toolbar and use the standard Ctrl+Z/Ctrl+Y shortcuts. The title marks unsaved edits with `*`; opening another file or closing the window asks whether to save, discard, or cancel. Errors are written to the **Log** tab and the status line; the **Errors** lamp in the toolbar blinks red until the Log tab is opened. Export is blocked until the current editor text has been built.

The window opens first and the CAD library loads in the background; Validate, Build and Export are disabled until it is ready.

**Highlight:** move the mouse or the text cursor into a block of the JSON (`base` or one item of `operations`) and that block is drawn in another color in the 3D view: orange for the base and added blocks, red for removed blocks. The model turns translucent so that hidden blocks can be seen. The highlight follows the current text, even before Build. Use the **Highlight** button to turn it off.

**Measure:** build the model, click **Measure**, then click two points in the 3D view. The distance and its X, Y, Z parts are shown and written to the Log tab.

- The mouse snaps to, in this order: corners, edge midpoints and circle centers; the foot of the perpendicular from the first point; any point on an edge. Snapped points come from the exact CAD geometry, not from the display mesh.
- To get the distance between two parallel edges, click any point on the first edge, then move along the second edge until the text says `perpendicular`.
- Point at a circle to read its diameter. Away from edges a plain surface point is used; it is approximate.
- Hidden points are not snapped. Drag to rotate and use the wheel to zoom as usual.
- Esc cancels the first point; press it again to remove all measurements. Highlight is paused while measuring.
