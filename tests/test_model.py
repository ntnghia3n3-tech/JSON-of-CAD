import json
from pathlib import Path

import pytest
from build123d import export_step

from app.geometry_builder import build_model, shape_from_json
from app.view_exporter import export_views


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


def test_add_box_extends_base_bounds():
    model = build_model({"schema_version": "1.0", "name": "joined", "units": "mm",
                         "base": {"type": "box", "length": 10, "width": 10, "height": 10},
                         "operations": [{"operation": "add", "shape": {
                             "type": "box", "length": 4, "width": 4, "height": 4,
                             "position": [7, 0, 0]}}]})
    bounds = model.bounding_box().size
    assert bounds.X == pytest.approx(14)
    assert len(model.solids()) == 1


def test_triangular_prism_is_centered_on_z():
    model = build_model({"schema_version": "1.0", "name": "triangle", "units": "mm",
                         "base": {"type": "box", "length": 40, "width": 40, "height": 10},
                         "operations": [{"operation": "add", "shape": {
                             "type": "triangular_prism", "vertices": [[0, 0], [8, 0], [0, 6]],
                             "height": 10}}]})
    bounds = model.bounding_box()
    assert bounds.min.Z == pytest.approx(-5)
    assert bounds.max.Z == pytest.approx(5)
    assert len(model.solids()) == 1


def test_step_export_creates_nonempty_file(tmp_path):
    model = build_model({"schema_version": "1.0", "name": "export", "units": "mm",
                         "base": {"type": "box", "length": 12, "width": 8, "height": 3},
                         "operations": []})
    output = tmp_path / "export.step"
    export_step(model, str(output))
    assert output.is_file()
    assert output.stat().st_size > 0


def test_view_export_writes_all_pngs(tmp_path):
    model = build_model({"schema_version": "1.0", "name": "views", "units": "mm",
                         "base": {"type": "box", "length": 12, "width": 8, "height": 3},
                         "operations": []})
    paths = export_views(model, tmp_path, width=320, height=240)
    assert len(paths) == 5
    assert all(path.is_file() and path.stat().st_size > 0 for path in paths)


@pytest.mark.parametrize("vertices", [
    [[10, 10], [30, 10], [10, 30]],   # counter-clockwise
    [[10, 30], [30, 10], [10, 10]],   # clockwise
])
def test_triangular_prism_keeps_vertex_coordinates(vertices):
    solid = shape_from_json({"type": "triangular_prism", "vertices": vertices,
                             "height": 4, "position": [1, 2, 3]})
    bounds = solid.bounding_box()
    assert (bounds.min.X, bounds.min.Y, bounds.min.Z) == pytest.approx((11, 12, 1))
    assert (bounds.max.X, bounds.max.Y, bounds.max.Z) == pytest.approx((31, 32, 5))
    assert solid.volume == pytest.approx(800)


def test_operations_continue_after_separate_bodies():
    def box(operation, size, position):
        return {"operation": operation, "shape": {"type": "box", "length": size, "width": size,
                                                  "height": size, "position": position}}

    model = build_model({"schema_version": "1.0", "name": "separate", "units": "mm",
                         "base": {"type": "box", "length": 40, "width": 30, "height": 10},
                         "operations": [box("add", 4, [0, 0, 7]),      # on top of the base
                                        box("add", 4, [40, 0, 0]),     # separate body
                                        box("add", 4, [-40, 0, 0]),    # another one
                                        box("subtract", 2, [40, 0, 0])]})
    assert model.is_valid
    assert len(model.solids()) == 3
    assert sum(s.volume for s in model.solids()) == pytest.approx(12000 + 64 + 64 + 64 - 8)
