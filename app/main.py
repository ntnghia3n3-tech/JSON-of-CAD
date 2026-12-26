"""Build a CAD model from a JSON specification."""
import argparse
import json
import math
from pathlib import Path

from build123d import Box, Cylinder, Pos, export_step


def _positive(value, label):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be a positive number")
    return float(value)


def shape_from_json(spec):
    kind = spec.get("type")
    position = spec.get("position", [0, 0, 0])
    if not isinstance(position, list) or len(position) != 3:
        raise ValueError("shape.position must be [x, y, z]")
    x, y, z = (float(v) for v in position)
    if kind == "box":
        shape = Box(_positive(spec.get("length"), "length"),
                    _positive(spec.get("width"), "width"),
                    _positive(spec.get("height"), "height"))
    elif kind == "cylinder":
        shape = Cylinder(_positive(spec.get("radius"), "radius"),
                         _positive(spec.get("height"), "height"))
    elif kind == "triangular_prism":
        points = spec.get("vertices")
        if not isinstance(points, list) or len(points) != 3 or any(len(p) != 2 for p in points):
            raise ValueError("triangular_prism.vertices must contain three [x, y] points")
        points = [(float(p[0]), float(p[1])) for p in points]
        area2 = abs((points[1][0] - points[0][0]) * (points[2][1] - points[0][1]) -
                    (points[1][1] - points[0][1]) * (points[2][0] - points[0][0]))
        if not math.isfinite(area2) or area2 <= 1e-12:
            raise ValueError("triangular_prism.vertices must form a non-degenerate triangle")
        height = _positive(spec.get("height"), "height")
        from build123d import Polygon, extrude
        profile = Polygon(*points)
        shape = Pos(0, 0, -height / 2) * extrude(profile, amount=height)
    else:
        raise ValueError(f"Unsupported shape type: {kind!r}")
    return Pos(x, y, z) * shape


def build_model(data):
    from jsonschema import Draft202012Validator
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "model.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda error: list(error.absolute_path))
    if errors:
        details = "; ".join(f"/{'/'.join(map(str, error.absolute_path))}: {error.message}" for error in errors)
        raise ValueError(f"JSON schema validation failed: {details}")
    if data.get("units", "mm") != "mm":
        raise ValueError("Only millimeters are supported in version 1")
    base = data.get("base")
    if not isinstance(base, dict) or base.get("type") != "box":
        raise ValueError("base must be a box in version 1")
    result = shape_from_json(base)
    operations = data.get("operations", [])
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    for index, item in enumerate(operations):
        op = item.get("operation")
        tool_shape = shape_from_json(item.get("shape", {}))
        try:
            if op == "add":
                result = result + tool_shape
            elif op == "subtract":
                result = result - tool_shape
            else:
                raise ValueError(f"operations[{index}].operation must be add or subtract")
        except Exception as exc:
            raise ValueError(f"Boolean operation {index} failed: {exc}") from exc
        if result is None or result.is_empty:
            raise ValueError(f"Boolean operation {index} produced an empty model")
        if not result.is_valid:
            raise ValueError(f"Boolean operation {index} produced invalid geometry")
    if not result.is_valid:
        raise ValueError("Resulting model is not a valid solid")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path)
    parser.add_argument("--step", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.json_file.read_text(encoding="utf-8"))
    model = build_model(data)
    args.step.parent.mkdir(parents=True, exist_ok=True)
    export_step(model, str(args.step))
    box = model.bounding_box()
    print(f"Built {data.get('name', 'model')}: {box.size.X:.3f} x {box.size.Y:.3f} x {box.size.Z:.3f} mm")
    print(f"STEP: {args.step}")


if __name__ == "__main__":
    main()
