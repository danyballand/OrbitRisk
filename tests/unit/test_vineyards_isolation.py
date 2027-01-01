"""Reconstruct the paired vineyard experiment without calling its feature selectors."""

import json
from copy import deepcopy
from datetime import date
from email.utils import parsedate_to_datetime
from math import exp
from statistics import fmean, linear_regression
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import vineyards
from orbitrisk.timeseries import vineyards as model

SCOPES = ("zone", "vineyard")


@pytest.fixture(scope="module")
def edition():
    with ZipFile(vineyards.SNAPSHOT) as archive:
        return [
            json.loads(archive.read(k + ".json"))
            for k in ("report", "observations", "sources", "weather_folds", "vineyard_folds")
        ]


def _version(shot, images):
    source = images[shot["key"]]["version"]
    assert source["scene_id"] == shot["scene_id"] and source["date"] == shot["date"]
    assert set(source["assets"]) == {"nir", "red", "scl", "swir16"}
    stamps = [
        parsedate_to_datetime(v["last_modified"]).date().isoformat()
        for v in source["assets"].values()
    ]
    day = max(*stamps, source["created"][:10], source["updated"][:10])
    assert shot["date"] <= day == shot["available"] == source["available"]
    return day


def _paired(row, cutoff, land, images):
    code = row["department"]
    raw = land.get(f"{code}-{row['year']}")
    if not raw:
        return None
    fixed = land[f"{code}-2018"]
    assert raw["mask_key"] == fixed["mask_key"] == f"masks/wine/{code}-2018"
    assert raw["mask_sha256"] == fixed["mask_sha256"]
    assert [m["month"] for m in raw["months"]] == [3, 4, 5]
    months = {}
    shots = []
    for m in raw["months"]:
        pairs = []
        for s in m["shots"]:
            if not s["date"] or _version(s, images) >= cutoff:
                continue
            if all(s[k]["valid_pixels"] >= max(25, 0.6 * s[k]["pixels"]) for k in SCOPES):
                pairs.append(s)
        if pairs:
            months[m["month"]] = pairs
            shots.extend(pairs)
    if 5 not in months or len(months) < 2:
        return None
    times = [
        fmean(date.fromisoformat(s["date"]).toordinal() for s in pairs) for pairs in months.values()
    ]
    x = row["x"].copy()
    for scope in SCOPES:
        for index in ("ndvi", "ndmi"):
            k = f"{scope}_{index}"
            means = [fmean(s[scope][index] for s in pairs) for pairs in months.values()]
            x[k] = means[-1]
            x[k + "_slope"] = linear_regression(times, means).slope * 30
    return row | dict(
        x=x,
        mask_sha256=fixed["mask_sha256"],
        scene_ids=[s["scene_id"] for s in shots],
        available=max(row["available"], *(s["available"] for s in shots)),
    )


def test_rebuild_paired_dates_and_predictions_from_weather_folds(edition):
    data, land, sources, weather, folds = edition
    assert sources["mask_year"] == 2018 and not sources["verified_rpg_version"]
    published = {
        (s["code"], r["year"]): r["forecasts"]["vineyard"]["probabilities"]
        for s in data["sites"]
        for r in s["seasons"]
    }
    actual = {(f["region"], f["as_of"]): f for f in folds}
    assert len(actual) == len(folds)
    predicted = set()
    for w in weather:
        key = w["region"], w["as_of"]
        for split in ("test", "train"):
            cases = [_paired(r, w["as_of"], land, sources["images"]) for r in w[split]]
            expected = [r for r in cases if r]
            if split == "test" and not expected:
                assert key not in actual
                break
            for sample, row in zip(expected, actual[key][split], strict=True):
                assert row["available"] < w["as_of"]
                assert row == sample | dict(x=pytest.approx(sample["x"], abs=5.1e-7))
        else:
            fold = actual.pop(key)
            if not fold["reason"]:
                for scope in SCOPES:
                    expected_features = set(fold["models"]["both"]["features"]) | {
                        f"{scope}_{name}" for name in ("ndvi", "ndmi", "ndvi_slope", "ndmi_slope")
                    }
                    assert set(fold["models"][scope]["features"]) == expected_features
            for row in fold["test"]:
                target = row["department"], row["year"]
                scores = published[target]
                if fold["reason"]:
                    assert scores is None
                    continue
                predicted.add(target)
                assert scores["frequency"] == pytest.approx(fmean(r["y"] for r in fold["train"]))
                for name, fit in fold["models"].items():
                    inputs = [row["x"][k] for k in fit["features"]]
                    z = zip(inputs, fit["mean"], fit["scale"], fit["coef"], strict=True)
                    logit = fit["intercept"] + sum((x - m) * w / s for x, m, s, w in z)
                    assert scores[name] == pytest.approx(1 / (1 + exp(-logit)), abs=1e-12)
    assert not actual and predicted
    assert predicted == {key for key, score in published.items() if score}


def test_all_models_score_the_same_verified_harvests(edition):
    report = edition[0]
    rows = [r for s in report["sites"] for r in s["seasons"] if r["imagery"]]
    for year, panels in {None: report["summary"], **report["annual"]}.items():
        stats = panels["vineyard"]
        cohort = [r for r in rows if year is None or str(r["year"]) == year]
        pairs = [(r["actual"], r["forecasts"]["vineyard"]["probabilities"]) for r in cohort]
        tests = [(y, p) for y, p in pairs if y is not None and p]
        assert stats["total"] == len(cohort) and stats["n"] == len(tests)
        assert stats["predicted"] == sum(bool(p) for _, p in pairs)
        for k, m in stats["methods"].items():
            assert m["tp"] == sum(p[k] >= 0.5 and y == 1 for y, p in tests)
            assert m["fp"] == sum(p[k] >= 0.5 and y == 0 for y, p in tests)
            if tests:
                assert m["brier"] == pytest.approx(fmean((p[k] - y) ** 2 for y, p in tests))
            else:
                assert m["brier"] is None


def test_current_declarations_are_diagnostics_only(edition):
    pytest.importorskip("sklearn")
    report, land, _, weather, _ = edition
    sites = [{k: v for k, v in s.items() if k != "seasons"} for s in report["sites"]]
    rows = [r | r["forecasts"]["weather"] for s in report["sites"] for r in s["seasons"]]
    baseline, folds = model.compare(sites, land, rows, weather)
    changed = deepcopy(land)
    for r in changed.values():
        if r["year"] != 2018:
            r.update(
                current_pixels=0, intersection_pixels=0, current_mask_key="", current_sha256=""
            )
    result, audit = model.compare(sites, changed, rows, weather)
    assert audit == folds
    assert result["summary"] == baseline["summary"] and result["annual"] == baseline["annual"]
    for s, t in zip(baseline["sites"], result["sites"], strict=True):
        for before, after in zip(s["seasons"], t["seasons"], strict=True):
            assert before["forecasts"] == after["forecasts"]
            if before["imagery"]:
                assert (
                    before["imagery"]["current_sha256"] and not after["imagery"]["current_sha256"]
                )
