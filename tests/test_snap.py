import json
from pathlib import Path

import numpy as np
import pytest

from app.geometry_builder import build_model
from app.gui.snap import Arc, SnapEngine, View, curves_from_model, describe_distance

EXAMPLE = Path(__file__).resolve().parents[1] / "parameters" / "example.json"
SCALE = 10  # pixels per mm
# Orthographic view from above: x right, y up, 1200 x 800 pixels, z = 0 in the middle.
TOP = View(np.array([[1 / 60, 0, 0, 0], [0, 1 / 40, 0, 0], [0, 0, -1 / 100, 0], [0, 0, 0, 1]]), (1200, 800))


@pytest.fixture(scope="module")
def engine():
    return SnapEngine(curves_from_model(build_model(json.loads(EXAMPLE.read_text(encoding="utf-8")))))


def pixel(x, y):
    return 600 + x * SCALE, 400 + y * SCALE


def find(engine, x, y, first=None):
    return engine.find(TOP, pixel(x, y), lambda p: p[2] > 0, first)  # only the top face is visible


def test_only_real_edges(engine):
    arcs = [c for c in engine.curves if isinstance(c, Arc)]
    assert len(arcs) == 8 and all(a.closed and a.radius == pytest.approx(2.5) for a in arcs)
    assert len(engine.curves) == 12 + 8  # no cylinder seams


def test_hole_spacing_is_exact(engine):
    a, b = find(engine, -34.6, -15.5), find(engine, 35.7, -14.8)
    assert (a.kind, b.kind) == ("center", "center")
    distance, text = describe_distance(a, b)
    assert distance == pytest.approx(70, abs=1e-9)
    assert "D=5.000" in text


def test_corner_midpoint_and_edge(engine):
    corner = find(engine, 49.5, 29.6)
    assert corner.kind == "corner" and corner.point == pytest.approx([50, 30, 5], abs=1e-9)
    middle = find(engine, 0.6, 29.5)
    assert middle.kind == "midpoint" and middle.point == pytest.approx([0, 30, 5], abs=1e-9)
    edge = find(engine, 20, 29.5)
    assert edge.kind == "on edge" and edge.point == pytest.approx([20, 30, 5], abs=1e-9)
    assert find(engine, 10, 5) is None


def test_perpendicular_gives_the_distance_between_edges(engine):
    first = find(engine, 20, -29.6)
    second = find(engine, 20.7, 29.5, first.point)
    assert second.kind == "perpendicular"
    assert describe_distance(first, second)[0] == pytest.approx(60, abs=1e-9)


def test_point_on_circle_is_exact(engine):
    snap = find(engine, 35 + 1.9, 15 + 1.9)
    assert snap.kind == "on edge"
    assert np.linalg.norm(snap.point - [35, 15, 5]) == pytest.approx(2.5, abs=1e-9)


def test_cut_arc_and_empty_model():
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["operations"] = [{"operation": "subtract", "shape": {
        "type": "cylinder", "radius": 10, "height": 30, "position": [50, 0, 0]}}]
    curves = curves_from_model(build_model(data))
    arcs = [c for c in curves if isinstance(c, Arc)]
    assert len(arcs) == 2 and all(a.sweep == pytest.approx(np.pi) for a in arcs)
    for arc in arcs:
        assert arc.point(0.5)[:2] == pytest.approx([40, 0])
        assert arc.foot(np.array([0.0, 0, 5]))[:2] == pytest.approx([40, 0])
        assert arc.foot(np.array([90.0, 0, 5])) is None  # that side was cut away
    assert SnapEngine([]).find(TOP, (600, 400), lambda p: True) is None
