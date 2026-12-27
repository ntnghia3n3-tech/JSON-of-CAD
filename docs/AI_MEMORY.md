# AI memory: JSON of CAD

Read this before changing the code. Last update: 2026-12-27, version 0.2.1.

## What it does
JSON model -> validation -> build123d solid -> STEP file, 3D preview, view images. Units: mm. No CNC toolpaths.

## Files
| File | Role |
|---|---|
| `app/geometry_builder.py` | Core: `validate_document`, `shape_from_json`, `build_model` |
| `schemas/model.schema.json` | JSON contract (schema_version 1.0) |
| `app/main.py` | Command line: JSON -> STEP |
| `app/gui_app.py`, `app/gui/main_window.py` | Desktop GUI |
| `app/preview_widget.py` | VTK preview widget |
| `app/view_exporter.py` | Export view images |
| `app/version.py` | Application version |
| `tests/test_model.py` | pytest tests |
| `docs/AI_GUIDE.md`, `docs/JSON_SCHEMA.md` | How to write model JSON |

## Geometry rules
- `base` is a box. `operations` (`add` / `subtract`) run in order.
- Box and cylinder are centered at `position`. Cylinder axis is Z.
- Triangular prism: vertices are coordinates relative to `position` (NOT re-centered),
  any vertex order, extruded from -height/2 to +height/2.
- With build123d, always keep `align=None` on `Polygon` and `dir=(0,0,1)` on `extrude`.

## Commands
- `pip install -r requirements.txt`
- `python -m pytest`
- `python -m app.main parameters/example.json --step output/example.step`
- `python -m app.gui_app [model.json]`

## Review status
- Reviewed: geometry core and schema.
- Not reviewed yet: GUI, preview widget, view exporter, CLI, all documentation.

## Known minor issues (not fixed)
- A disjoint `add`, a `subtract` that misses, or a cut that splits the body gives no warning.
- A tiny triangle (edge 1e-5 mm) passes the check.
- A huge integer coordinate raises `OverflowError` instead of a clear message.

## When you change the code
Update `CHANGELOG.md`, this file, `README.md` and `app/version.py`.

## Test status (2026-12-27, Linux without a real display, build123d 0.10.0)
- 9 tests pass with `python -m pytest -k "not view_export"`.
- `test_view_export_writes_all_pngs` ends with a segmentation fault here, also under `xvfb-run`.
  Cause not checked yet: it may be the environment or `app/view_exporter.py`. Test it on a desktop PC.
