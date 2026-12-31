"""Fit an independent presence check on reviewed, dated candidate locations."""

import argparse
import json
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

import numpy as np
import psycopg
import sklearn
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field
from sklearn.ensemble import ExtraTreesClassifier

from orbitrisk.detection.evidence import crops_for, digest

Label = Literal["visible", "covered", "partial", "absent", "unsure"]
Record = dict[str, Any]
METHOD = "orbitrisk.crop.extra_trees.v1"
CUTOFF = 0.60
OUTPUT = Path("data/processed/reviews")


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["orbitrisk.review.v1"] = Field(alias="schema")
    target: Literal["pool", "solar_panel"]
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    labels: dict[str, tuple[Label | None, Label | None]]


def describe(image: NDArray[np.uint8]) -> list[float]:
    """Summarize a centered object independently of its orientation and the other year."""
    if image.shape != (3, 192, 192):
        raise ValueError("Expected one 192px RGB crop")
    rgb = image.astype(float)
    light = rgb.mean(axis=0)
    gradient = np.hypot(*np.gradient(light))
    channels = [
        light,
        rgb[2] - rgb[0],
        rgb[1] - rgb[0],
        rgb.max(axis=0) - rgb.min(axis=0),
        gradient,
    ]
    values = []
    for channel in channels:
        core = channel[91:101, 91:101]
        for radius in (5, 10, 16, 24, 36):
            region = channel[96 - radius : 96 + radius, 96 - radius : 96 + radius]
            values.extend(
                [
                    region.mean(),
                    region.std(),
                    region.mean() - core.mean(),
                    np.mean(abs(region - core.mean()) < 12),
                    *np.percentile(region, [10, 90]),
                ]
            )
    return list(map(float, values))


def tracks(result: Record) -> dict[str, Record]:
    return {f["id"]: f for pair in result["comparisons"] for f in pair["features"]}


def load(db: Any, sha: str) -> Record:
    row = db.execute(
        "SELECT result FROM orbitrisk.municipal_survey WHERE sha256=%s", (sha,)
    ).fetchone()
    if not row:
        raise ValueError(f"Unknown survey {sha}")
    return dict(row[0])


def validate(result: Record, review: Review) -> None:
    # Legacy municipal results predate the target field and always describe pools.
    if review.target != result.get("target", "pool"):
        raise ValueError("Survey and review targets differ")
    if review.labels.keys() - tracks(result).keys():
        raise ValueError("Review references an unknown track")


def fit(db: Any, reviews: list[Review]) -> tuple[ExtraTreesClassifier, Record]:
    samples = []
    targets = []
    codes = set()
    counts: Counter[str] = Counter()
    if len({r.target for r in reviews}) != 1:
        raise ValueError("Train exactly one object class per model")
    if len({r.sha256 for r in reviews}) != len(reviews):
        raise ValueError("Supply only one review file per survey")
    for review in sorted(reviews, key=lambda r: r.sha256):
        result = load(db, review.sha256)
        validate(result, review)
        codes.add(result["code"])
        for key, pair in sorted(review.labels.items()):
            crops = crops_for(result, key)
            for i, label in enumerate(pair):
                if label in (None, "unsure"):
                    continue
                counts[str(label)] += 1
                targets.append(int(label != "absent"))
                samples.append(describe(crops[:, :, i * 192 : (i + 1) * 192]))
    if set(targets) != {0, 1}:
        raise ValueError("Training requires both present and absent examples")
    model = ExtraTreesClassifier(
        n_estimators=256, min_samples_leaf=2, class_weight="balanced", random_state=42, n_jobs=2
    )
    model.fit(samples, targets)
    info = dict(
        method=METHOD,
        target=reviews[0].target,
        threshold=CUTOFF,
        sklearn=sklearn.__version__,
        training_codes=sorted(codes),
        samples=counts,
        sources={r.sha256: digest(r.model_dump()) for r in reviews},
    )
    return model, {**info, "model_id": digest(info)}


def score(model: ExtraTreesClassifier, info: Record, result: Record) -> Record:
    if info["target"] != result.get("target", "pool"):
        raise ValueError("Model and survey targets differ")
    if result["code"] in info["training_codes"]:
        raise ValueError("Training and scoring municipalities must be disjoint")
    keys = list(tracks(result))
    inputs: list[list[float]] = []
    for key in keys:
        pair = crops_for(result, key)
        inputs.extend(describe(image) for image in np.split(pair, 2, axis=2))
    predictions = (
        model.predict_proba(inputs)[:, 1].reshape(-1, 2).round(5).tolist() if inputs else []
    )
    return {**info, "scores": dict(zip(keys, predictions, strict=True))}


def metrics(result: Record, prediction: Record, review: Review) -> Record:
    validate(result, review)
    stored = tracks(result)
    totals: dict[str, Counter[str]] = {"baseline": Counter(), "review": Counter()}
    for key, labels in review.labels.items():
        props = stored[key]["properties"]
        for i, label in enumerate(labels):
            if label in (None, "unsure"):
                continue
            actual = label != "absent"
            baseline = any(
                f["properties"]["score"] >= result["threshold"]
                for f in props[("before", "after")[i]]
            )
            check = prediction["scores"][key][i] >= prediction["threshold"]
            for method, hit in [("baseline", baseline), ("review", check)]:
                counts = totals[method]
                counts[("tp" if hit else "fn") if actual else ("fp" if hit else "tn")] += 1
                counts[str(label)] += 1
                counts[f"{label}_positive"] += int(hit)
    return totals


def write(path: Path, payload: Record) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        json.dump(payload, tmp, indent=2, sort_keys=True)
    Path(tmp.name).replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", nargs="+", type=Path, required=True)
    parser.add_argument("--test", nargs="+", type=Path, default=[])
    parser.add_argument("--survey", nargs="+", type=int, default=[])
    parser.add_argument("--publish", action="store_true", help="Activate local review suggestions")
    args = parser.parse_args()
    if not args.test and not args.survey:
        parser.error("Choose --test or --survey")
    training = [Review.model_validate_json(p.read_bytes()) for p in args.train]
    tests = [Review.model_validate_json(p.read_bytes()) for p in args.test]
    with psycopg.connect("", autocommit=True) as db:
        model, info = fit(db, training)
        print(json.dumps(info), flush=True)
        requested: dict[str, Review | None] = {r.sha256: r for r in tests}
        for key in args.survey:
            row = db.execute(
                "SELECT sha256 FROM orbitrisk.municipal_survey WHERE id=%s", (key,)
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown survey {key}")
            requested.setdefault(row[0], None)
        outputs = {}
        for sha, reference in requested.items():
            result = load(db, sha)
            prediction = score(model, info, result)
            if reference:
                print(
                    result["code"], json.dumps(metrics(result, prediction, reference)), flush=True
                )
            outputs[sha] = {**prediction, "survey_sha256": sha}
        if args.publish:
            for sha, output in outputs.items():
                write(OUTPUT / f"{sha}.json", output)


if __name__ == "__main__":
    main()
