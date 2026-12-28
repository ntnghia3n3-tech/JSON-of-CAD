import json
import sys
from pathlib import Path

import pytest
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkIOImage import vtkPNGReader

from app import main as cli
from app.geometry_builder import build_model
from app.view_exporter import export_views

EXAMPLE = Path(__file__).resolve().parents[1] / "parameters" / "example.json"


def model():
    return build_model(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_blocked_image_raises(tmp_path):
    (tmp_path / "top_view.png").mkdir()
    with pytest.raises(OSError):
        export_views(model(), tmp_path)


def test_top_view_does_not_show_hole_walls(tmp_path):
    """With parallel projection the vertical hole walls are invisible from above."""
    export_views(model(), tmp_path)
    reader = vtkPNGReader()
    reader.SetFileName(str(tmp_path / "top_view.png"))
    reader.Update()
    pixels = vtk_to_numpy(reader.GetOutput().GetPointData().GetScalars())
    assert (pixels.max(axis=1) < 60).sum() == 0


def run_cli(monkeypatch, source, step):
    monkeypatch.setattr(sys, "argv", ["main", str(source), "--step", str(step)])
    return cli.main()


def test_cli_accepts_bom(monkeypatch, tmp_path):
    source = tmp_path / "bom.json"
    source.write_bytes(b"\xef\xbb\xbf" + EXAMPLE.read_bytes())
    assert run_cli(monkeypatch, source, tmp_path / "m.step") == 0
    assert (tmp_path / "m.step").is_file()


def test_cli_error_is_one_line(monkeypatch, tmp_path, capsys):
    assert run_cli(monkeypatch, tmp_path / "none.json", tmp_path / "m.step") == 1
    error = capsys.readouterr().err
    assert error.startswith("Error: FileNotFoundError") and error.count("\n") == 1
