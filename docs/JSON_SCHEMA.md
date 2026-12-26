# JSON format, version 1.0

All dimensions use millimeters. Every shape is positioned by its geometric center; an omitted `position` means `[0, 0, 0]`. Axes are right-handed XYZ. Cylinders use Z as their axis. A triangular prism is defined by three `[x, y]` vertices in its local XY cross-section and extruded symmetrically along Z; `position` translates its center.

The required `base` is a box. `operations` are applied in array order to the current result. Each operation has `operation` (`add` or `subtract`) and a shape (`box`, `cylinder`, or `triangular_prism`). Shape dimensions must be positive. The JSON Schema is `schemas/model.schema.json`; geometric conditions such as a degenerate triangle or an invalid Boolean result are checked during building.

Example: `parameters/example.json`.
