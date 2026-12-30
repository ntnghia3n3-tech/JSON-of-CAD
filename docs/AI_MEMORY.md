# AI memory: JSON of CAD

Read this before changing the code. Last update: 2026-12-30, version 0.6.1.

## What it does
JSON model -> validation -> build123d solid -> STEP file, 3D preview, view images. Units: mm. No CNC toolpaths.

## Files
| File | Role |
|---|---|
| `app/geometry_builder.py` | Core: `validate_document`, `shape_from_json`, `build_model` |
| `schemas/model.schema.json` | JSON contract (schema_version 1.0) |
| `app/main.py` | Command line: JSON -> STEP |
| `app/gui_app.py`, `app/gui/main_window.py` | Desktop GUI |
| `app/gui/json_blocks.py` | Finds the JSON block at a text position (pure Python) |
| `app/gui/cad_loader.py` | Imports build123d in a background thread |
| `app/gui/snap.py` | Snapping math on exact CAD edges (numpy only) |
| `app/gui/measure_tool.py` | Measure mode: mouse events, marks and labels (VTK overlay layer) |
| `app/drawing/geometry.py` | Views (hidden-line removal), holes and coordinates for drawings |
| `app/drawing/sheet.py` | Drawing layout: scale, dimensions, title block, table. Output: simple shapes in mm |
| `app/drawing/writers.py` | PDF (Qt) and DXF (ezdxf) writers |
| `app/gui/drawing_dialog.py` | Title block form (Vietnamese) |
| `app/gui/log_panel.py` | Log view and blinking warning lamp |
| `run_gui.bat` | Windows launcher: runs the installed `python`, installs nothing (owner's choice) |
| `app/preview_widget.py` | VTK preview widget |
| `app/view_exporter.py` | Export view images |
| `app/version.py` | Application version |
| `tests/test_model.py`, `test_gui.py`, `test_json_blocks.py`, `test_snap.py`, `test_drawing.py`, `test_export_cli.py` | pytest tests |
| `CHANGELOG.md` | Change history |
| `docs/AI_GUIDE.md`, `docs/JSON_SCHEMA.md` | How to write model JSON |

## Geometry rules
- `base` is a box. `operations` (`add` / `subtract`) run in order.
- Box and cylinder are centered at `position`. Cylinder axis is Z.
- Triangular prism: vertices are coordinates relative to `position` (NOT re-centered),
  any vertex order, extruded from -height/2 to +height/2.
- With build123d, always keep `align=None` on `Polygon` and `dir=(0,0,1)` on `extrude`.
- A Boolean result can be a `ShapeList` (a Python list). Always turn it into a `Compound` before the next operation.

## GUI rules (owner requirement)
- Never swallow an error. Send it to `MainWindow.report_error` (Log tab + blinking lamp), no error popups.
- Never import `build123d`, `app.geometry_builder` or `app.view_exporter` at the top of a GUI module: it delays the window by seconds. A test checks this.
- Keep `import vtkmodules.vtkRenderingOpenGL2` in `app/preview_widget.py`. Before, build123d loaded it by accident;
  without it the 3D view is black and no error is raised.
- Drawing: text on the sheet is Vietnamese, numbers use a decimal comma. Do not write a size twice (e.g. blind hole depth).
  All shapes have a vertical axis, so X and Y are dimensioned in the top view and Z in the front view.
  A new shape type needs new rules in `Part`.
  Owner's decision: follow Vietnamese standards (A4 upright, others landscape; landscape A4 only when chosen); no sections; tolerances, roughness and threads are free text; no associative DXF dimensions.
  DXF text is outlines (HATCH) and line types are named HIDDEN2 / CENTER2, because LibreCAD lost Vietnamese letters and dashes.
- Measure: distances must use CAD edge data (`curves_from_model`), never mesh points. Cylinder seam edges are skipped.
  Labels need `import vtkmodules.vtkRenderingFreeType`.
- Highlight: `MainWindow.update_highlight` -> `PreviewWidget.show_highlight`. The last device used (mouse or caret) wins.
  An unfinished block is normal while typing, so it only changes `block_label`, not the lamp.

## Commands
- `pip install -r requirements.txt`
- `python -m pytest`
- `python -m app.main parameters/example.json --step output/example.step`
- `python -m app.gui_app [model.json]`

## Review status
- Reviewed: geometry core, schema, GUI, preview widget, view exporter, CLI, documentation.
- 3D preview renders on Linux with a virtual display. Never tested: mouse rotate/zoom, `run_gui.bat` on Windows.

## Known minor issues (not fixed)
- Build runs in the GUI thread, so a large model freezes the window.
- A disjoint `add`, a `subtract` that misses, or a cut that splits the body gives no warning.
- A tiny triangle (edge 1e-5 mm) passes the check.
- A huge integer coordinate raises `OverflowError` instead of a clear message.

## When you change the code
Update `CHANGELOG.md`, this file, `README.md` and `app/version.py`.

## Test status (2026-12-28, Linux with virtual display, build123d 0.10.0)
- All tests pass. Use `xvfb-run -a -s "-noreset" python -m pytest`. Without `-noreset`, Xvfb resets between
  windows and VTK aborts at random ("bad X server connection"). This is not a bug of this program.
- Never add `vtk` to `requirements.txt`: it conflicts with `cadquery_vtk` and causes segmentation faults.
