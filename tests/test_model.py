import json
from pathlib import Path

import pytest

from app.geometry_builder import build_model, shape_from_json


ROOT = Path(__file__).resolve().parents[1]


def sample():
    return json.loads((ROOT / "parameters" / "example.json").read_text(encoding="utf-8"))


def test_box_dimensions():
    model = build_model({"schema_version": "1.0", "name": "box", "units": "mm",
                         "base": {"type": "box", "length": 100, "width": 60, "height": 10},
                         "operations": []})
    bounds = model.bounding_box().size
    assert (bounds.X, bounds.Y, bounds.Z) == pytest.approx((100, 60, 10))


def test_example_subtracts_four_holes():
    model = build_model(sample())
    assert model.is_valid
    assert len(model.solids()) == 1


def test_rejects_unknown_shape():
    with pytest.raises(ValueError, match="schema validation"):
        build_model({"schema_version": "1.0", "name": "bad", "units": "mm",
                     "base": {"type": "box", "length": 1, "width": 1, "height": 1},
                     "operations": [{"operation": "add", "shape": {"type": "sphere", "radius": 1}}]})


def test_rejects_degenerate_triangle():
    with pytest.raises(ValueError, match="non-degenerate"):
        shape_from_json({"type": "triangular_prism", "vertices": [[0, 0], [1, 1], [2, 2]], "height": 5})
