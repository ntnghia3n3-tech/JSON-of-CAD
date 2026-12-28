# AI Guide: creating JSON of CAD models from images

Read this file first, then consult `docs/JSON_SCHEMA.md` for the field definitions and `schemas/model.schema.json` for the exact machine-checked contract. Use `parameters/example.json` as a complete example. The application builds CAD from JSON; it does not infer dimensions itself and does not create CNC toolpaths.

## Image-to-model workflow

1. Identify the main solid and decompose it into the supported shapes: `box`, `cylinder`, and `triangular_prism`.
2. Choose the initial rectangular stock as `base` (`box` is the only supported base in schema 1.0).
3. Describe each remaining shape as an ordered operation. Use `add` for material to include and `subtract` for material to remove. A cylindrical subtraction represents a round hole or cylindrical recess depending on its height and position.
4. Derive dimensions and positions from explicit drawing annotations whenever possible. Do not treat perspective measurements from a photo as exact.
5. Emit only fields accepted by the schema. Validate the complete JSON against `schemas/model.schema.json`; then build it in the application and inspect the resulting bounds and preview.
6. If the image does not provide enough information, state the uncertainty outside the JSON or ask for clarification. Do not silently invent precision.

## Coordinates and shape rules

- Units are millimeters (`"units": "mm"`). Axes are right-handed XYZ.
- Box and cylinder primitives are centered on their own local origin. `position`, when present, translates that origin; omitted position means `[0, 0, 0]`.
- A cylinder axis is always Z. Schema 1.0 does not expose rotation or arbitrary axes.
- A triangular prism uses exactly three `[x, y]` vertices in the XY plane and is extruded symmetrically around local Z by `height`. Its `position` translates the vertex coordinate frame. Vertices may be listed clockwise or counter-clockwise. To make the prism centered at the model origin, choose vertices centered around `[0, 0]`.
- `base` must be a box. Operations are applied sequentially to the result produced so far; order can change the result.
- `add` and `subtract` are the only supported operations. Unsupported shape types, rotation fields, and extra properties are rejected.
- Dimensions must be positive. Triangle vertices must not be collinear. The Boolean result must remain valid and contain at least one solid.
- No warning is given when an `add` does not touch the body, a `subtract` misses it, or a cut splits it. Check the size and the number of solids after building.

## Dimension confidence

Keep the source and certainty of dimensions explicit in your accompanying explanation:

- **Read from drawing**: directly annotated value, with unit conversion if needed.
- **Derived**: calculated from stated dimensions or clear geometric constraints; show the relationship briefly.
- **Estimated from image**: approximate visual measurement; state assumptions and do not present as exact.
- **Unknown**: insufficient evidence; ask for a measurement or provide a clearly labeled provisional assumption only when requested.

The JSON schema has no confidence metadata fields. Do not add custom fields because `additionalProperties` is false. Put confidence notes in the response accompanying the JSON.

## Output checklist

- Output valid JSON only when the user asks for a JSON file or JSON-only response; otherwise explain assumptions separately.
- Include `schema_version`, `name`, `units`, `base`, and `operations`.
- Use concise, stable shape ordering and descriptive model names.
- Verify every position and dimension is numeric and finite.
- Confirm the base and every operation match the supported schema.
- Never claim the model was built or validated unless the application actually built it successfully.

## Example pattern

```json
{
  "schema_version": "1.0",
  "name": "plate_with_round_hole",
  "units": "mm",
  "base": {
    "type": "box",
    "length": 40,
    "width": 30,
    "height": 8
  },
  "operations": [
    {
      "operation": "subtract",
      "shape": {
        "type": "cylinder",
        "radius": 3,
        "height": 8,
        "position": [0, 0, 0]
      }
    }
  ]
}
```

This example is a schema illustration. Replace dimensions and feature locations with values supported by the supplied drawing or clearly labeled assumptions.
