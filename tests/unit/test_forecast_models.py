"""Portable predictions compared to freshly fitted scikit-learn estimators."""

import json
from typing import Any

import numpy as np
import pytest

from orbitrisk.timeseries.forecast_models import fit, predict

sklearn = pytest.importorskip("sklearn")

FEATURES = ["rain", "temp", "constant"]
ROW = {"x": {"rain": 1.0}, "y": 2.0}


def observations(target: str) -> list[dict[str, Any]]:
    rng = np.random.default_rng(42)
    rows = []
    for rain, temp in rng.normal(size=(125, 2)):
        x = dict(temp=15 + temp, rain=300 + 50 * rain, constant=42)
        response = 5 * rain - 3 * temp + rng.normal()
        y = {
            "yield_ha": response + 35,
            "change_pct": response,
            "drop_10": int(response < -3),
        }[target]
        rows.append(dict(x=x, y=y))
    return rows


@pytest.mark.parametrize("target", ["yield_ha", "change_pct", "drop_10"])
def test_json_round_trip_matches_sklearn_on_new_points(target: str) -> None:
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.preprocessing import StandardScaler

    rows = observations(target)
    model = json.loads(json.dumps(fit(target, FEATURES, rows), allow_nan=False))
    assert model["target"] == target and model["features"] == FEATURES
    assert model["sklearn_version"] == sklearn.__version__
    assert model["linear"]["scale"][-1] == 1
    binary = target == "drop_10"
    x = [[row["x"][key] for key in FEATURES] for row in rows]
    y = [row["y"] for row in rows]
    scaler = StandardScaler().fit(x)
    linear = LogisticRegression(C=0.1, max_iter=1000) if binary else Ridge(alpha=10)
    linear.fit(scaler.transform(x), y)
    forest = (RandomForestClassifier if binary else RandomForestRegressor)(
        n_estimators=96,
        max_depth=7,
        min_samples_leaf=6,
        max_features=0.75,
        random_state=24,
        n_jobs=1,
    ).fit(x, y)

    probes: list[list[float]] = [[264.2, 16, 42], [350, 14, 42], [-1e6, 12, 42], [1e6, 15, 42]]
    # Tree inputs should round to float32 before comparison to float64 thresholds.
    for tree in forest.estimators_[:10]:
        point = [300.0, 15.0, 42.0]
        point[tree.tree_.feature[0]] = float(np.nextafter(tree.tree_.threshold[0], np.inf))
        probes.append(point)
    scores = [predict(model, dict(zip(FEATURES, p, strict=True))) for p in probes]
    for name, reference, values in [
        ("linear", linear, scaler.transform(probes)),
        ("forest", forest, probes),
    ]:
        if binary:
            expected = reference.predict_proba(values)[:, 1]
        else:
            expected = np.maximum(0 if target == "yield_ha" else -100, reference.predict(values))
        np.testing.assert_allclose([r[name] for r in scores], expected, atol=1e-12, rtol=1e-12)


def test_determinism_and_no_dependency_on_metadata_or_unselected_features() -> None:
    rows = observations("drop_10")
    features = FEATURES.copy()
    model = fit("drop_10", features, rows)
    features.reverse()
    for row in rows:
        row.update(id="other", year=2100, split="test", outcomes={"yield_ha": 999})
        row["x"]["unselected"] = float("nan")
    assert model == fit("drop_10", FEATURES, rows)
    assert model["features"] == FEATURES


@pytest.mark.parametrize(
    "target,features,rows",
    [
        ("invalid", ["rain"], [ROW]),
        ("yield_ha", [], [ROW]),
        ("yield_ha", ["rain", "rain"], [ROW]),
        ("yield_ha", ["rain"], []),
        ("yield_ha", ["temp"], [ROW]),
        ("yield_ha", ["rain"], [dict(y=2)]),
        ("yield_ha", ["rain"], [ROW | dict(y=float("nan"))]),
        ("yield_ha", ["rain"], [ROW | dict(x={"rain": float("inf")})]),
        ("yield_ha", ["rain"], [ROW | dict(y=-1)]),
        ("change_pct", ["rain"], [ROW | dict(y=-101)]),
        ("drop_10", ["rain"], [ROW | dict(y=0)]),
        ("drop_10", ["rain"], [ROW | dict(y=1), ROW]),
    ],
)
def test_invalid_training_inputs(
    target: str, features: list[str], rows: list[dict[str, Any]]
) -> None:
    with pytest.raises(ValueError):
        fit(target, features, rows)


def test_invalid_prediction_inputs_and_self_referencing_tree() -> None:
    rows = observations("yield_ha")
    model = fit("yield_ha", FEATURES, rows)
    point: dict[str, float] = rows[0]["x"]
    invalid: list[dict[str, float]] = [{}, point | {"temp": float("nan")}, point | {"rain": 1e100}]
    for x in invalid:
        with pytest.raises(ValueError):
            predict(model, x)
    root = model["forest"]["trees"][0]
    root["children_left"][0] = root["children_right"][0] = 0
    with pytest.raises(ValueError, match="Arbre"):
        predict(model, point)
