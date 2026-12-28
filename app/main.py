"""Command line interface for JSON of CAD."""
import argparse
import json
import sys
from pathlib import Path

from build123d import export_step

from app.geometry_builder import build_model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path)
    parser.add_argument("--step", type=Path, required=True)
    args = parser.parse_args()
    try:
        # utf-8-sig also accepts files that start with a byte order mark (BOM).
        data = json.loads(args.json_file.read_text(encoding="utf-8-sig"))
        model = build_model(data)
        args.step.parent.mkdir(parents=True, exist_ok=True)
        if not export_step(model, str(args.step)):
            raise RuntimeError("STEP writer reported a failure: {}".format(args.step))
        bounds = model.bounding_box().size
    except Exception as exc:
        print("Error: {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
        return 1
    print("Built {}: {:.3f} x {:.3f} x {:.3f} mm".format(
        data.get("name", "model"), bounds.X, bounds.Y, bounds.Z))
    print("STEP: {}".format(args.step))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
