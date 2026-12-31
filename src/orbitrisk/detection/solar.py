"""Experimental rooftop solar-array detector on dated RGB orthophotos."""

import hashlib
import json
from pathlib import Path

from sklearn.ensemble import ExtraTreesClassifier

from orbitrisk.detection.evidence import digest
from orbitrisk.detection.grid import Core
from orbitrisk.detection.imagery import ROOT
from orbitrisk.detection.model import method_for, samples, train
from orbitrisk.detection.survey import mosaic, read_tile


def fit_solar() -> tuple[ExtraTreesClassifier, str]:
    labels = json.loads(Path("examples/solar_centers.json").read_bytes())
    batches = []
    (ROOT / "2024").mkdir(parents=True, exist_ok=True)
    for entry in labels:
        x, y = entry["origin"]
        core = Core(x, y, 6, 6)
        image = mosaic(core, [read_tile((2024, x, y)) for x, y in core.tiles()])[
            :, 256:-256, 256:-256
        ]
        if hashlib.sha256(image.tobytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Solar training imagery differs from annotations")
        clicks = [[round(v * 1024 / 960) for v in point] for point in entry["centers"]]
        batches.append(samples(image, clicks))
    return train(batches), digest([method_for("solar_panel"), labels])
