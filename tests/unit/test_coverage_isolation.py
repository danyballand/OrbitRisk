"""Audit the archived expansion without calling its selectors, estimators or scoring code."""

import json
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from itertools import groupby
from statistics import fmean
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import coverage, harvest
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries.backtest import REGIONS

FEATURES = ["temp_c", "rain_mm", "frost_days", "hot_days", "hot_spell"]
SCENARIOS = {"pilot", "wide", "history", "full", "isolated"}
YEARS = range(2021, 2026)


@pytest.fixture(scope="module")
def edition():
    with ZipFile(coverage.SNAPSHOT) as z:
        return [
            json.loads(z.read(f"{name}.json"))
            for name in ("report", "folds", "weather", "sources", "training")
        ]


def _predictors(w):
    months = w["months"]
    assert [m["month"] for m in months] == [3, 4, 5]
    stamps = [w["station_available"]]
    for m in months:
        for s in m["sources"]:
            modified = datetime.fromisoformat(s["modified"])
            assert datetime.fromisoformat(s["observed_through"]) <= modified
            stamps.append(modified.date().isoformat())
    assert max(stamps) == w["available"]
    if any(m["temp_c"] is None or m["rain_valid"] / m["rain_slots"] < 0.98 for m in months):
        return None
    hot = [date.fromisoformat(d).toordinal() for m in months for d in m["hot_dates"]]
    runs = groupby(enumerate(hot), key=lambda x: x[1] - x[0])
    return [
        months[-1]["temp_c"],
        round(sum(m["rain_mm"] for m in months), 3),
        sum(len(m["frost_dates"]) for m in months),
        len(hot),
        max((len(list(group)) for _, group in runs), default=0),
    ]


def _harvest(code, y, records, stamps):
    history = [records.get((code, year)) for year in range(y - 5, y + 1)]
    if any(not r or r.yield_ha is None for r in history):
        return None, None
    reference = fmean(r.yield_ha for r in history[:-1])
    if not reference:
        return None, None
    return int(history[-1].yield_ha / reference <= 0.9 + 1e-12), max(
        stamps[r.source] for r in history
    )


def _check_fit(fold, train, targets, rows):
    name = fold["scenario"]
    truth = np.array([label for _, label in train])
    years = fold["train_years"]
    if len(train) < 10 or len(years) < 2 or len(set(truth)) < 2:
        assert fold["model"] is fold["frequency"] is None and fold["reason"]
        assert all(rows[c]["forecasts"][name]["probability"] is None for c in targets)
        return
    if not targets:
        assert fold["model"] is None
        return
    model = fold["model"]
    assert model["features"] == FEATURES and fold["reason"] is None
    assert fold["frequency"] == pytest.approx(truth.mean())
    x = np.array([values for values, _ in train])
    mu, sigma = x.mean(axis=0), x.std(axis=0)
    sigma[sigma == 0] = 1
    assert model["mean"] == pytest.approx(mu)
    assert model["scale"] == pytest.approx(sigma)
    weights = np.array(model["coef"])

    def predict(z):
        return 1 / (1 + np.exp(-(z @ weights + model["intercept"])))

    # Verify the score equations for L2 logistic regression (C=0.1) without sklearn.
    z = (x - mu) / sigma
    residual = predict(z) - truth
    assert abs(residual.mean()) < 1.1e-4
    gradient = (z.T @ residual + weights / 0.1) / len(train)
    assert np.abs(gradient).max() < 1.1e-4
    for code, values in targets.items():
        p = rows[code]["forecasts"][name]
        assert p["reason"] is None
        assert p["frequency"] == fold["frequency"]
        assert (p["train_n"], p["last_year"]) == (len(train), max(years))
        assert p["probability"] == pytest.approx(predict((values - mu) / sigma), abs=1e-12)


def test_reconstruct_each_origin_region_and_scenario(edition):
    report, folds, weather, sources, library = edition
    wine = {(r.department, r.year): r for r in harvest.load()[0].records if r.crop == "wine"}
    stamps = {
        key: max(v["published"], parsedate_to_datetime(v["last_modified"]).date().isoformat())
        for key, v in sources["harvest"].items()
        if "last_modified" in v
    }
    inputs = {k: _predictors(w) for k, w in weather.items()}
    stations = {s["code"]: s["station"] for s in report["sites"]}
    assert len(report["sites"]) == len(stations) == 96
    assert set(stations) == harvest.DEPARTMENTS
    assert len(set(stations.values())) == 41
    assert all(s["pilot"] == (s["code"] in SITES) for s in report["sites"])
    labels = {(c, y): _harvest(c, y, wine, stamps) for c in stations for y in range(2014, 2026)}
    audits = {(f["as_of"], f["region"], f["scenario"]): f for f in folds}
    assert len(audits) == len(folds)
    expected_records = set()
    for year in YEARS:
        cutoff = f"{year}-07-01"
        eligible = {}
        for c, y in labels:
            w = f"{stations[c]}-{y}"
            if y <= year and inputs[w] and weather[w]["available"] < cutoff:
                eligible[c, y] = inputs[w]
        rows = {s["code"]: r for s in report["sites"] for r in s["seasons"] if r["year"] == year}
        history = {
            (c, y): (x, labels[c, y][0])
            for (c, y), x in eligible.items()
            if y <= year - 2 and labels[c, y][1] and labels[c, y][1] < cutoff
        }
        for (c, y), (values, target) in history.items():
            key = f"{c}-{y}"
            expected_records.add(key)
            row = library[key]
            assert (row["id"], row["department"], row["station"], row["year"]) == (
                key,
                c,
                stations[c],
                y,
            )
            assert row["x"] == pytest.approx(dict(zip(FEATURES, values, strict=True)))
            assert row["y"] == target
            assert row["available"] == max(
                labels[c, y][1], weather[f"{stations[c]}-{y}"]["available"]
            )
        for region, codes in REGIONS.items():
            shared = {stations[c] for c in codes}
            targets = {}
            for c in codes:
                row = rows[c]
                assert row["department"] == c and row["as_of"] == cutoff
                assert row["actual"] == labels[c, year][0]
                assert set(row["forecasts"]) == SCENARIOS
                areas = {
                    y: r.area
                    for y in range(year - 6, year - 1)
                    if (r := wine.get((c, y))) and r.area and stamps[r.source] < cutoff
                }
                latest = max(areas, default=None)
                assert (row["area_year"], row["area_ha"]) == (latest, areas.get(latest))
                if areas and (c, year) in eligible:
                    targets[c] = eligible[c, year]
                    assert row["reason"] is None
                    assert [row[k] for k in FEATURES] == pytest.approx(targets[c])
                else:
                    assert row["reason"]
                    assert all(
                        f["probability"] is f["frequency"] is None
                        for f in row["forecasts"].values()
                    )
            if not targets:
                continue
            for name in SCENARIOS:
                fold = audits.pop((cutoff, region, name))
                train = {
                    (c, y): v
                    for (c, y), v in history.items()
                    if c not in codes
                    and (name not in {"pilot", "history"} or c in SITES)
                    and (name not in {"pilot", "wide"} or y >= 2018)
                    and (name != "isolated" or stations[c] not in shared)
                }
                assert set(fold["test"]) == set(targets)
                assert len(fold["test"]) == len(targets)
                assert len(fold["train"]) == fold["train_n"] == len(train)
                assert set(fold["train"]) == {f"{c}-{y}" for c, y in train}
                assert fold["train_years"] == sorted({y for _, y in train})
                roster = {stations[c] for c, _ in train}
                assert fold["station_n"] == len(roster)
                assert fold["shared_stations"] == sorted(roster & shared)
                _check_fit(fold, list(train.values()), targets, rows)
    assert not audits and set(library) == expected_records


def _scores(rows, stats, *, satellite=False, pooled=False):
    names = {"frequency", *SCENARIOS}
    if satellite:
        names.update(["trajectory", "blend"])
    assert set(stats["methods"]) == names
    predicted = []
    for r in rows:
        prob = {k: f["probability"] for k, f in r["forecasts"].items()}
        prob["frequency"] = r["forecasts"]["full"]["frequency"]
        if satellite:
            prob.update(trajectory=r["trajectory"], blend=r["blend"])
        if None not in prob.values():
            assert all(0 <= p <= 1 for p in prob.values())
            predicted.append((prob, r["actual"], r["year"]))
    tests = [t for t in predicted if t[1] is not None]
    assert stats["total"] == len(rows) and stats["predicted"] == len(predicted)
    assert stats["n"] == len(tests) and stats["positives"] == sum(y for _, y, _ in tests)
    for method, s in stats["methods"].items():
        assert s["tp"] == sum(p[method] >= 0.5 and y == 1 for p, y, _ in tests)
        assert s["fp"] == sum(p[method] >= 0.5 and y == 0 for p, y, _ in tests)
        assert s["fn"] == sum(p[method] < 0.5 and y == 1 for p, y, _ in tests)
        if not tests:
            assert s["brier"] is s["gain_vs_frequency"] is s["gain_range"] is None
            continue
        assert s["brier"] == pytest.approx(fmean((p[method] - y) ** 2 for p, y, _ in tests))
        diff = [(yr, (p["frequency"] - y) ** 2 - (p[method] - y) ** 2) for p, y, yr in tests]
        assert s["gain_vs_frequency"] == pytest.approx(fmean(v for _, v in diff))
        years = {yr for yr, _ in diff}
        if pooled and len(years) > 1:
            gains = [fmean(v for yr, v in diff if yr != omitted) for omitted in years]
            assert s["gain_range"] == pytest.approx([min(gains), max(gains)])
        else:
            assert s["gain_range"] is None


def test_reconstruct_paired_scores_including_annual_spatial_and_area_subsets(edition):
    report = edition[0]
    rows = [r for s in report["sites"] for r in s["seasons"]]
    assert len(rows) == 96 * len(YEARS)
    pilots = [r for r in rows if r["department"] in SITES and r["year"] >= 2022]
    for scope in ("national", "pilot", "satellite"):
        cohort = rows if scope == "national" else pilots
        _scores(cohort, report["summary"][scope], satellite=scope == "satellite", pooled=True)
        for year in YEARS:
            _scores(
                [r for r in cohort if r["year"] == year],
                report["annual"][str(year)][scope],
                satellite=scope == "satellite",
            )
    for region, codes in REGIONS.items():
        _scores([r for r in rows if r["department"] in codes], report["regions"][region])
    _scores(
        [r for r in rows if r["department"] not in SITES], report["subsets"]["new"], pooled=True
    )
    _scores(
        [r for r in rows if (r["area_ha"] or 0) >= 1000], report["subsets"]["large"], pooled=True
    )
