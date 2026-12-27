# Changelog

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
