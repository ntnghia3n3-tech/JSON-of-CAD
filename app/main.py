"""Command line interface for JSON of CAD."""
import argparse
import json
from pathlib import Path

from build123d import export_step

from app.geometry_builder import build_model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path)
    parser.add_argument("--step", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.json_file.read_text(encoding="utf-8"))
    model = build_model(data)
    args.step.parent.mkdir(parents=True, exist_ok=True)
    export_step(model, str(args.step))
    bounds = model.bounding_box().size
    print("Built {}: {:.3f} x {:.3f} x {:.3f} mm".format(
        data.get("name", "model"), bounds.X, bounds.Y, bounds.Z))
    print("STEP: {}".format(args.step))


if __name__ == "__main__":
    main()
