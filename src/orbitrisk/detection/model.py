"""A small supervised pool detector. Output footprints are candidates, not surveys."""

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage as ndi
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from sklearn.ensemble import ExtraTreesClassifier

Image = NDArray[np.uint8]
Matrix = NDArray[np.float32]
METHOD = "orbitrisk.pool.extra_trees.v1"
THRESHOLD = 0.75


def method_for(target: str) -> str:
    return {"pool": METHOD, "solar_panel": "orbitrisk.solar.extra_trees.v1"}[target]


@dataclass(frozen=True)
class Detection:
    x: float
    y: float
    width: int
    height: int
    score: float
    pixels: int


def features(rgb: Image) -> Matrix:
    """One feature vector per 2x2 block, with local color and texture context."""
    _, h, w = rgb.shape
    red, green, blue = rgb.reshape(3, h // 2, 2, w // 2, 2).mean(axis=(2, 4), dtype=np.float32)
    light = (red + green + blue) / 3
    channels = [red, green, blue, blue - red, green - red, blue - green]
    result = list(channels)
    for width in (5, 15):
        result.extend(ndi.uniform_filter(channel, width) for channel in channels)
        mean = ndi.uniform_filter(light, width)
        result.append(np.sqrt(np.maximum(ndi.uniform_filter(light**2, width) - mean**2, 0)))
    return np.stack(result, axis=-1)


def samples(rgb: Image, centers: list[list[int]]) -> tuple[Matrix, NDArray[np.bool_]]:
    """Seed small cores at positive clicks, and background away from every click."""
    inputs = features(rgb)
    h, w, _ = inputs.shape
    if not centers:
        raise ValueError("Missing training points")
    y, x = np.ogrid[:h, :w]
    dist = np.full((h, w), np.inf)
    for u, v in centers:
        if not (0 <= u < 1024 and 0 <= v < 1024):
            raise ValueError("Training click outside image")
        dist = np.minimum(dist, (x - u * w / 1024) ** 2 + (y - v * h / 1024) ** 2)
    positive = dist <= 2.5**2
    negatives = np.flatnonzero(dist > 22**2)
    rng = np.random.default_rng(42)
    idx = rng.choice(negatives, min(len(negatives), 24000), replace=False)
    subset = positive.copy()
    subset.flat[idx] = True
    return inputs[subset], positive[subset]


def train(batches: list[tuple[Matrix, NDArray[np.bool_]]]) -> ExtraTreesClassifier:
    x, y = map(np.concatenate, zip(*batches, strict=True))
    if len(np.unique(y)) != 2:
        raise ValueError("Expected both labels")
    model = ExtraTreesClassifier(
        n_estimators=64,
        min_samples_leaf=2,
        max_depth=20,
        class_weight="balanced",
        random_state=42,
        n_jobs=2,
    )
    model.fit(x, y)
    return model


def objects(prob: Matrix, pitch: float) -> list[Detection]:
    mask = ndi.binary_closing(prob >= 0.40, iterations=1)
    labels, _ = ndi.label(mask)
    output = []
    for i, (sy, sx) in enumerate(ndi.find_objects(labels), 1):
        region = labels[sy, sx] == i
        count = int(region.sum())
        w, h = 2 * (sx.stop - sx.start), 2 * (sy.stop - sy.start)
        if not (
            5 <= count * 4 * pitch**2 <= 160
            and min(w, h) * pitch >= 1.5
            and max(w, h) * pitch <= 22
            and count * 4 >= 0.30 * w * h
        ):
            continue
        score = float(prob[sy, sx][region].mean())
        output.append(
            Detection(sx.start + sx.stop, sy.start + sy.stop, w, h, round(score, 4), count * 4)
        )
    return sorted(output, key=lambda d: (-d.score, d.y, d.x))


def predict(model: ExtraTreesClassifier, rgb: Image, pitch: float) -> list[Detection]:
    if not 0.17 <= pitch <= 0.26:
        raise ValueError("Expected imagery near 21 cm per pixel")
    data = features(rgb)
    h, w, c = data.shape
    prob = model.predict_proba(data.reshape(-1, c))[:, 1].reshape(h, w)
    return objects(prob, pitch)


def evaluate(
    detections: list[Detection],
    centers: list[list[int]],
    pitch: float,
    threshold: float = THRESHOLD,
) -> dict[str, Any]:
    """One-to-one matching of predicted and annotated centers within 3 metres."""
    selected = [(d.x, d.y) for d in detections if d.score >= threshold]
    hits = 0
    if selected and centers:
        distances = cdist(selected, np.asarray(centers) * 1.5) * pitch
        cost = np.where(distances <= 3, distances, 4 * (len(selected) + 1))
        hits = int(np.sum(cost[linear_sum_assignment(cost)] <= 3))
    return {"matched": hits, "predicted": len(selected), "reference": len(centers)}
