"""Reconstruct the archived July comparisons without calling the production selectors."""

import json
from copy import deepcopy
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from itertools import combinations
from math import exp, fsum
from statistics import fmean, pstdev
from typing import get_args
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import harvest, spring
from orbitrisk.timeseries import backtest
from orbitrisk.timeseries import spring as experiment

WEATHER = {"temp_c", "rain_mm", "hot_days", "frost_days", "hot_spell"}
INDICES = {"ndvi", "ndmi"}
FEATURES = {
    "weather": {
        "temp": {"temp_c"},
        "rain": {"temp_c", "rain_mm"},
        "heat": {"temp_c", "hot_days", "hot_spell"},
        "frost": {"temp_c", "frost_days"},
        "weather": WEATHER,
    },
    "satellite": {
        "weather": WEATHER,
        "may": {"temp_c"} | INDICES,
        "combined": WEATHER | INDICES,
        "trajectory": WEATHER | INDICES | {"ndvi_slope", "ndmi_slope"},
    },
}


@pytest.fixture(scope="module")
def edition():
    with ZipFile(spring.SNAPSHOT) as z:
        return [
            json.loads(z.read(k)) for k in ("observations.json", "sources.json", "wine/folds.json")
        ]


def _wine_labels(code, year, records, sources):
    rows = [records.get((code, y)) for y in range(year - 5, year + 1)]
    if any(not r or r.yield_ha is None for r in rows):
        return None, None
    ref = fmean(r.yield_ha for r in rows[:-1])
    if not ref:
        return None, None
    versions = [sources["harvest"][r.source] for r in rows]
    versions = [
        max(v["published"], parsedate_to_datetime(v["last_modified"]).date().isoformat())
        for v in versions
    ]
    return int(rows[-1].yield_ha / ref <= 0.9 + 1e-12), max(versions)


def test_all_observation_dates_follow_the_latest_version(edition):
    sites, sources, _ = edition
    seen = set()
    assert len(sites) == 30 and len(sources["images"]) == 1073
    for site in sites:
        for record in site["seasons"]:
            weather = record["weather"]
            stamps = [weather["station_available"]]
            for m in weather["months"]:
                for s in m["sources"]:
                    instant = datetime.fromisoformat(s["modified"]).astimezone(UTC)
                    assert datetime.fromisoformat(s["observed_through"]) <= instant
                    stamps.append(instant.date().isoformat())
            assert weather["available"] == max(stamps)
            for month in record["months"]:
                for shot in month["shots"]:
                    if not shot["scene_id"]:
                        assert not shot["date"] and not shot["available"]
                        continue
                    key = shot["scene_id"]
                    seen.add(key)
                    version = sources["images"][key]
                    assert version["scene_id"] == key and version["date"] == shot["date"]
                    assert set(version["assets"]) == {"red", "nir", "swir16", "scl"}
                    objects = [
                        parsedate_to_datetime(r["last_modified"])
                        for r in version["assets"].values()
                    ]
                    catalog = [datetime.fromisoformat(version[k]) for k in ("created", "updated")]
                    expected = max(objects + catalog).astimezone(UTC).date().isoformat()
                    assert shot["available"] == version["available"] == expected
    assert seen == set(sources["images"])


def _predictors(record, cutoff, panel, strict):
    w = record["weather"]
    if not w["available"] or w["available"] >= cutoff:
        return None
    if any(m["temp_c"] is None or m["rain_mm"] is None for m in w["months"]):
        return None
    if strict and any(m["rain_valid"] != m["rain_slots"] for m in w["months"]):
        return None
    hot = [date.fromisoformat(d) for m in w["months"] for d in m["hot_dates"]]
    runs = []
    for i, d in enumerate(hot):
        runs.append(1 + (runs[-1] if i and (d - hot[i - 1]).days == 1 else 0))
    x = dict(
        temp_c=w["months"][-1]["temp_c"],
        rain_mm=fsum(m["rain_mm"] for m in w["months"]),
        frost_days=sum(len(m["frost_dates"]) for m in w["months"]),
        hot_days=len(hot),
        hot_spell=max(runs, default=0),
    )
    if panel == "weather":
        return x
    # Fit the slope independently via all pairwise differences of the monthly means.
    points = []
    for month in record["months"]:
        usable = [
            s
            for s in month["shots"]
            if s["available"] and s["available"] < cutoff and s["status"] == "ok"
        ]
        if not usable:
            if month["month"] == 5:
                return None
            continue
        t = fmean(date.fromisoformat(s["date"]).toordinal() for s in usable)
        points.append((t, {k: fmean(s[k] for s in usable) for k in INDICES}))
    if len(points) < 2:
        return None
    x.update(points[-1][1])
    pairs = list(combinations(points, 2))
    denom = fsum((b - a) ** 2 for (a, _), (b, _) in pairs)
    for k in INDICES:
        x[k + "_slope"] = 30 * fsum((b - a) * (v[k] - u[k]) for (a, u), (b, v) in pairs) / denom
    return x


def _check_fit(fold, forecasts):
    panel = fold["panel"]
    seeds = fold["train"]
    if len(seeds) < 10 or len({r["year"] for r in seeds}) < 2 or len({r["y"] for r in seeds}) < 2:
        assert fold["reason"] and not fold["models"]
        assert all(r["probabilities"] is None for r in forecasts.values())
        return
    assert not fold["reason"] and set(fold["models"]) == set(FEATURES[panel])
    for name, m in fold["models"].items():
        assert set(m["features"]) == FEATURES[panel][name]
        for k, mu, scale in zip(m["features"], m["mean"], m["scale"], strict=True):
            values = [r["x"][k] for r in seeds]
            assert mu == pytest.approx(fmean(values))
            assert scale == pytest.approx(pstdev(values) or 1)
    for row in fold["test"]:
        out = forecasts[row["department"]]
        assert out["train_n"] == len(seeds) and out["last_year"] == max(r["year"] for r in seeds)
        p = out["probabilities"]
        assert set(p) == {"frequency", *fold["models"]}
        assert p["frequency"] == pytest.approx(fmean(r["y"] for r in seeds))
        for name, m in fold["models"].items():
            terms = zip(m["features"], m["mean"], m["scale"], m["coef"], strict=True)
            z = m["intercept"] + fsum((row["x"][k] - u) * b / s for k, u, s, b in terms)
            assert p[name] == pytest.approx(1 / (1 + exp(-z)), abs=1e-12)


@pytest.mark.parametrize("strict", [False, True])
def test_reconstruct_every_training_and_test_set_by_region_and_year(edition, strict):
    sites, sources, folds = edition
    report = spring.report("wine")
    if strict:
        with ZipFile(spring.SNAPSHOT) as z:
            report = json.loads(z.read("wine/complete_rain.json"))
        folds = report["folds"]
    archive = harvest.load()[0]
    wine = {(r.department, r.year): r for r in archive.records if r.crop == "wine"}
    raw = {(s["code"], r["year"]): r for s in sites for r in s["seasons"]}
    labels = {key: _wine_labels(*key, wine, sources) for key in raw}
    published = {(s["code"], r["year"]): r for s in report["sites"] for r in s["seasons"]}
    assert len(published) == 120
    for key, r in published.items():
        assert r["actual"] == labels[key][0]
    audits = {(f["panel"], f["as_of"], f["region"]): f for f in folds}
    assert len(audits) == len(folds)
    for panel in FEATURES:
        _score(list(published.values()), panel, report["summary"][panel], True)
        for year in range(2022, 2026):
            cutoff = f"{year}-07-01"
            eligible = {
                k: x
                for k, r in raw.items()
                if k[1] <= year and (x := _predictors(r, cutoff, panel, strict))
            }
            for region, codes in backtest.REGIONS.items():
                target = {k for k in eligible if k[1] == year and k[0] in codes}
                train = {
                    k
                    for k in eligible
                    if k[0] not in codes
                    and k[1] <= year - 2
                    and labels[k][1]
                    and labels[k][1] < cutoff
                }
                for key, r in published.items():
                    if key[0] in codes and key[1] == year and key not in target:
                        assert r["forecasts"][panel]["probabilities"] is None
                if not target:
                    continue
                fold = audits.pop((panel, cutoff, region))
                for name, expected in (("train", train), ("test", target)):
                    assert len(fold[name]) == len(expected)
                    assert {(r["department"], r["year"]) for r in fold[name]} == expected
                    for row in fold[name]:
                        key = row["department"], row["year"]
                        assert row["x"] == pytest.approx(eligible[key], abs=5.01e-7)
                        if name == "train":
                            assert (row["y"], row["available"]) == labels[key]
                _check_fit(fold, {c: published[c, y]["forecasts"][panel] for c, y in target})
    assert not audits


def _score(rows, panel, stats, pooled=False):
    predicted = [
        (r["forecasts"][panel]["probabilities"], r["actual"], r["year"])
        for r in rows
        if r["forecasts"][panel]["probabilities"] is not None
    ]
    tests = [item for item in predicted if item[1] is not None]
    assert stats["n"] == len(tests) and stats["predicted"] == len(predicted)
    assert stats["total"] == len(rows) and stats["positives"] == sum(y for _, y, _ in tests)
    assert set(stats["methods"]) == {"frequency", *FEATURES[panel]}
    for name, m in stats["methods"].items():
        assert m["tp"] == sum(p[name] >= 0.5 and y == 1 for p, y, _ in tests)
        assert m["fp"] == sum(p[name] >= 0.5 and y == 0 for p, y, _ in tests)
        assert m["fn"] == sum(p[name] < 0.5 and y == 1 for p, y, _ in tests)
        if not tests:
            assert m["brier"] is m["gain_vs_frequency"] is m["gain_range"] is None
            continue
        errors = [(p[name] - y) ** 2 for p, y, _ in tests]
        diffs = [((p["frequency"] - y) ** 2 - (p[name] - y) ** 2, year) for p, y, year in tests]
        assert m["brier"] == pytest.approx(fmean(errors))
        assert m["gain_vs_frequency"] == pytest.approx(fmean(v for v, _ in diffs))
        years = {y for _, y in diffs}
        if pooled and len(years) > 1:
            gains = [fmean(v for v, y in diffs if y != excluded) for excluded in years]
            assert m["gain_range"] == pytest.approx([min(gains), max(gains)])


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_scores_use_only_common_evaluable_harvests(crop):
    report = spring.report(crop)
    rows = [r for s in report["sites"] for r in s["seasons"]]
    for panel in FEATURES:
        _score(rows, panel, report["summary"][panel], True)
        for y, stats in report["annual"].items():
            _score([r for r in rows if r["year"] == int(y)], panel, stats[panel])
        assert bool(report["summary"][panel]["n"]) == (crop == "wine")


def test_late_images_and_embargoed_or_regional_yields_cannot_alter_held_forecasts(edition):
    pytest.importorskip("sklearn")
    sites, sources, _ = edition
    original, _ = harvest.load()
    versions = sources["harvest"]
    baseline, _ = experiment.replay("wine", sites, original, versions)
    changed = original.model_copy(deep=True)
    held = set(backtest.REGIONS["75"])
    for r in changed.records:
        if r.crop == "wine" and (r.year >= 2024 or r.department in held):
            object.__setattr__(r, "production", 0.0)
    altered = deepcopy(sites)
    poisoned = 0
    for s in altered:
        for season in s["seasons"]:
            for m in season["months"]:
                for shot in m["shots"]:
                    if shot["available"] and shot["available"] >= "2025-07-01":
                        poisoned += 1
                        shot.update(ndvi=999, ndmi=999)
    assert poisoned
    after, _ = experiment.replay("wine", altered, changed, versions)
    pairs = [
        (r, t)
        for s, u in zip(baseline["sites"], after["sites"], strict=True)
        if s["code"] in held
        for r, t in zip(s["seasons"], u["seasons"], strict=True)
    ]
    assert any(r["actual"] != t["actual"] for r, t in pairs)
    for panel in FEATURES:
        assert any(r["forecasts"][panel]["probabilities"] for r, _ in pairs)
        for r, t in pairs:
            assert r["forecasts"][panel] == t["forecasts"][panel]
