# JSON of CAD

Parametric CAD model builder driven by JSON. The first version uses a box as the base and applies ordered `add` or `subtract` operations using boxes, cylinders, and triangular prisms. It builds and exports CAD geometry; CNC toolpaths are outside this project's scope.

## Architecture

`app/geometry_builder.py` is the independent geometry core. It accepts a parsed JSON object, validates it against `schemas/model.schema.json`, and returns a build123d model after applying operations in order. It has no GUI or command-line dependency. `app/main.py` is a thin CLI that reads JSON and exports STEP.

All shapes are centered at `position` (default `[0, 0, 0]`). Cylinders use the Z axis. Triangular prisms use three XY vertices and are extruded symmetrically around their center along Z. See `docs/JSON_SCHEMA.md` for the complete format.

## Setup

Use Python 3.10 or newer, install `requirements.txt`, then run `python -m app.main parameters/example.json --step output/example.step`.

The command line MVP builds and validates geometry and exports STEP. To use the geometry core directly, import `build_model` from `app.geometry_builder` and pass it a parsed model document.
