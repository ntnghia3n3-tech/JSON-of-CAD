# JSON of CAD

Parametric CAD model builder driven by JSON. The first version uses a box as the base and applies ordered `add` or `subtract` operations using boxes, cylinders, and triangular prisms.

## Setup

Use Python 3.10 or newer, then install `requirements.txt` and run `python -m app.main parameters/example.json --step output/example.step`.

The current command line MVP builds and validates geometry and exports STEP. It does not generate CNC toolpaths.
