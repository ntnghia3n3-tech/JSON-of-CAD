"""Core JSON-to-solid builder, independent from the CLI and GUI."""
import json
import math
from pathlib import Path

from build123d import Box, Compound, Cylinder, Pos


def validate_document(data, schema_path=None):
    """Validate a parsed model document against the project's JSON Schema."""
    from jsonschema import Draft202012Validator

    if not isinstance(data, dict):
        raise ValueError("Model document must be a JSON object")
    if schema_path is None:
        schema_path = Path(__file__).resolve().parents[1] / "schemas" / "model.schema.json"
    schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(data),
                    key=lambda err: tuple(str(part) for part in err.absolute_path))
    if errors:
        details = "; ".join("/{}: {}".format("/".join(map(str, err.absolute_path)), err.message)
                            for err in errors)
        raise ValueError("JSON schema validation failed: " + details)


def _positive(value, label):
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or not math.isfinite(value) or value <= 0):
        raise ValueError("{} must be a positive finite number".format(label))
    return float(value)


def shape_from_json(spec):
    """Build a centered box, cylinder, or XY triangular prism."""
    kind = spec.get("type")
    position = spec.get("position", [0, 0, 0])
    if not isinstance(position, list) or len(position) != 3:
        raise ValueError("shape.position must be [x, y, z]")
    try:
        xyz = tuple(float(v) for v in position)
    except (TypeError, ValueError) as exc:
        raise ValueError("position coordinates must be finite numbers") from exc
    if not all(math.isfinite(v) for v in xyz):
        raise ValueError("position coordinates must be finite numbers")
    if kind == "box":
        solid = Box(_positive(spec.get("length"), "length"), _positive(spec.get("width"), "width"),
                    _positive(spec.get("height"), "height"))
    elif kind == "cylinder":
        solid = Cylinder(_positive(spec.get("radius"), "radius"), _positive(spec.get("height"), "height"))
    elif kind == "triangular_prism":
        points = spec.get("vertices")
        if not isinstance(points, list) or len(points) != 3 or any(
                not isinstance(p, list) or len(p) != 2 for p in points):
            raise ValueError("triangular_prism.vertices must contain three [x, y] points")
        try:
            points = [(float(p[0]), float(p[1])) for p in points]
        except (TypeError, ValueError) as exc:
            raise ValueError("triangle coordinates must be finite numbers") from exc
        if not all(math.isfinite(v) for p in points for v in p):
            raise ValueError("triangle coordinates must be finite numbers")
        area2 = abs((points[1][0] - points[0][0]) * (points[2][1] - points[0][1]) -
                    (points[1][1] - points[0][1]) * (points[2][0] - points[0][0]))
        if area2 <= 1e-12:
            raise ValueError("triangular_prism.vertices must form a non-degenerate triangle")
        height = _positive(spec.get("height"), "height")
        from build123d import Polygon, extrude
        # align=None keeps the vertex coordinates (the default re-centers the triangle).
        # dir=+Z keeps clockwise triangles from being extruded downwards.
        face = Polygon(*points, align=None)
        solid = Pos(0, 0, -height / 2) * extrude(face, amount=height, dir=(0, 0, 1))
    else:
        raise ValueError("Unsupported shape type: {!r}".format(kind))
    return Pos(*xyz) * solid


def build_model(data, schema_path=None):
    """Validate and build a model; operations are applied in listed order."""
    validate_document(data, schema_path)
    result = shape_from_json(data["base"])
    for index, operation in enumerate(data["operations"]):
        tool = shape_from_json(operation["shape"])
        try:
            if operation["operation"] == "add":
                result = result + tool
            else:
                result = result - tool
        except Exception as exc:
            raise ValueError("Boolean operation {} failed: {}".format(index, exc)) from exc
        if isinstance(result, list):
            # build123d can return a ShapeList for separate bodies. It has no is_valid, and
            # + / - on a list do not do Boolean operations, so turn it back into one shape.
            result = Compound(list(result))
        if result is None or len(result.solids()) == 0 or not result.is_valid:
            raise ValueError("Boolean operation {} produced empty or invalid geometry".format(index))
    if not result.is_valid:
        raise ValueError("Resulting model is not valid geometry")
    return result
