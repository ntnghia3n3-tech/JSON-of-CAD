# AI memory: JSON of CAD

Read this before changing the code. Last update: 2026-12-28, version 0.3.3.

## What it does
JSON model -> validation -> build123d solid -> STEP file, 3D preview, view images. Units: mm. No CNC toolpaths.

## Files
| File | Role |
|---|---|
| `app/geometry_builder.py` | Core: `validate_document`, `shape_from_json`, `build_model` |
| `schemas/model.schema.json` | JSON contract (schema_version 1.0) |
| `app/main.py` | Command line: JSON -> STEP |
| `app/gui_app.py`, `app/gui/main_window.py` | Desktop GUI |
| `app/gui/log_panel.py` | Log view and blinking warning lamp |
| `run_gui.bat` | Windows launcher: runs the installed `python`, installs nothing (owner's choice) |
| `app/preview_widget.py` | VTK preview widget |
| `app/view_exporter.py` | Export view images |
| `app/version.py` | Application version |
| `tests/test_model.py`, `test_gui.py`, `test_export_cli.py` | pytest tests |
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
- Tests pass with `python -m pytest`, but the run sometimes aborts (3 of 15 runs) in `window.Render()`
  during image export under a virtual display. Cause unknown; not checked on Windows.
- Never add `vtk` to `requirements.txt`: it conflicts with `cadquery_vtk` and causes segmentation faults.
