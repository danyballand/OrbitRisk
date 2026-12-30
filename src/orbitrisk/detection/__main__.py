"""Run the pilot, or infer on one local RGB GeoTIFF and save GeoJSON."""

import argparse
import json
from pathlib import Path

from orbitrisk.detection.pipeline import LABELS, detect, fit, read, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--year", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.image is None and args.output is None and args.year is None:
        run()
        return
    if not (args.image and args.output and args.year and 1900 <= args.year <= 2100):
        parser.error("Provide --image, --year and --output together")
    if args.output.exists():
        parser.error("Output already exists")
    image = read(args.image)
    model, digest = fit(json.loads(LABELS.read_bytes()))
    scene = detect(model, digest, args.year, args.image.stem, image)
    features = [
        {"type": "Feature", "properties": props, "geometry": geom}
        for _, _, props, geom in scene.rows
    ]
    with args.output.open("x") as stream:
        json.dump(
            {"type": "FeatureCollection", "metadata": scene.metadata, "features": features}, stream
        )


if __name__ == "__main__":
    main()
