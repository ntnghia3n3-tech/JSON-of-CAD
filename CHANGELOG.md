# Changelog

## 0.6.1 - 2026-12-30

### Changed
- Technical drawing: extra sheet size **A4 nằm ngang** with a compact title block. The automatic choice still follows TCVN 7285:2003 (A4 upright, A3 to A0 landscape).
- The isometric view uses more of the free space.

### Fixed
- Height extension lines could start outside the part, even outside the frame, when a circle is cut by the edge of the part.

## 0.6.0 - 2026-12-28

### Added
- **Export Drawing** button: technical drawing with Vietnamese text following TCVN / ISO, as PDF and DXF (`app/drawing/`, `app/gui/drawing_dialog.py`).
- Technical font osifont (ISO 3098, LGPL 3 with font exception) in `app/drawing/fonts/`.
- `ezdxf` is now listed in `requirements.txt` (build123d already installs it).

## 0.5.0 - 2026-12-28

### Added
- **Measure** button: distance between two points clicked in the 3D view, with snapping to corners, midpoints, circle centers, perpendicular feet and edges (`app/gui/snap.py`, `app/gui/measure_tool.py`).

## 0.4.0 - 2026-12-28

### Added
- The block under the mouse or text cursor in the JSON editor is highlighted in the 3D view (`app/gui/json_blocks.py`). Button **Highlight** turns it off.

### Changed
- Faster start: the window opens first and build123d loads in a background thread (`app/gui/cad_loader.py`).

### Documentation
- The random abort during image export on Linux was caused by the test display, not by this program: Xvfb resets when its last client disconnects. Run it with `-noreset`.

## 0.3.3 - 2026-12-28

### Changed
- `run_gui.bat` only starts the program with the installed `python`. It no longer creates `.venv` or installs packages.

## 0.3.2 - 2026-12-28

### Fixed
- Some valid models did not build: `'ShapeList' object has no attribute 'is_valid'`.
  It happened for example after adding a block on top of the base and then a separate block.
  build123d returned a list of bodies; it is now combined into a `Compound` after each operation.

### Added
- Regression test `test_operations_continue_after_separate_bodies`.

## 0.3.1 - 2026-12-28

### Fixed
- Image export reported success when a PNG could not be written. It now raises an error.
- View images used perspective projection. They now use parallel projection: export them again.
- The command line could not read a JSON file that starts with a BOM.
- Command line errors printed a full traceback. They now print one line and exit with code 1.

### Added
- `tests/test_export_cli.py`.

### Documentation
- `docs/JSON_SCHEMA.md` wrongly said that `position` moves the center of a triangular prism. It is the offset of the vertex coordinates.
- Added how to run the tests, and a note about operations that give no warning.

## 0.3.0 - 2026-12-28

### Fixed (GUI)
- Opening or starting with a non UTF-8 file raised an unhandled error.
- After Open, the 3D view still showed the previous model.
- A missing file given at startup was accepted silently.
- A new empty window was marked as modified and asked to save on close.
- Every Build left a temporary STL file on disk.
- `requirements.txt` installed a second VTK (`vtk`) over `cadquery_vtk`, which crashed image export with a segmentation fault (seen on Linux). The `vtk` line is removed. In an old environment run `pip uninstall -y vtk cadquery_vtk`, then `pip install -r requirements.txt`.

### Changed
- Error popups are replaced by a **Log** tab and a blinking **Errors** lamp. Unexpected errors are logged too.
- Preview and STEP export failures are now detected.

### Added
- `app/gui/log_panel.py`, `run_gui.bat`, `tests/test_gui.py`.

## 0.2.1 - 2026-12-27

### Fixed (`app/geometry_builder.py`, `shape_from_json`, `triangular_prism`)
1. The triangle was moved so that its bounding box was centered on the origin, so vertex coordinates were lost.
   - Example: vertices (10,10), (30,10), (10,30) produced X and Y from -10 to 10 instead of 10 to 30.
   - Cause: build123d `Polygon` uses `align=CENTER` by default.
   - Fix: `Polygon(*points, align=None)`.
2. Clockwise vertices produced a prism shifted down along Z.
   - Example: height 4 produced Z from -6 to -2 instead of -2 to 2.
   - Cause: the face normal points to -Z, and `extrude` followed the normal.
   - Fix: `extrude(..., dir=(0, 0, 1))`.

Both errors were silent. STEP files and view images made by 0.2.0 from models with a
triangular prism may be wrong: build and export them again.
If a JSON file was adjusted by hand to compensate for these errors, check its vertices and position.

### Added
- Test `test_triangular_prism_keeps_vertex_coordinates` (both vertex orders, checks X, Y, Z and volume).
