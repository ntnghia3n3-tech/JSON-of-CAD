# JSON format, version 1.0

All dimensions use millimeters. A box or cylinder is positioned by its geometric center. An omitted `position` means `[0, 0, 0]`. Axes are right-handed XYZ. Cylinders use Z as their axis. A triangular prism is defined by three `[x, y]` vertices in its local XY cross-section in either winding order and extruded symmetrically along Z. For a prism, `position` is the offset added to the vertex coordinates; it is not the center of the triangle.

The required `base` is a box. `operations` are applied in array order to the current result. Each operation has `operation` (`add` or `subtract`) and a shape (`box`, `cylinder`, or `triangular_prism`). Shape dimensions must be positive. The JSON Schema is `schemas/model.schema.json`; geometric conditions such as a degenerate triangle or an invalid Boolean result are checked during building.

Example: `parameters/example.json`.
