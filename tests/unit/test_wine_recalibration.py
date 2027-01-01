"""Chronological and geographic controls for wine probability corrections."""

import json
from copy import deepcopy
from math import exp, fsum
from statistics import mean
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import wine_calendar
from orbitrisk.timeseries import alert_models, fields, phenology_models, spring
from orbitrisk.timeseries import wine_recalibration as calibration

pytest.importorskip("sklearn")


@pytest.fixture(scope="module")
def folds():
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        data = json.loads(z.read("weather_folds.json"))
    return {(r["region"], r["as_of"]): r for r in data}


@pytest.fixture
def sample(folds):
    # No forecast in the outer region in 2021 or 2022. Both years can still
    # inform calibration, using only historical forecasts for its peers.
    return deepcopy(
        [folds[region, f"{year}-07-01"] for year in (2021, 2022, 2024) for region in ("76", "84")]
        + [folds["75", "2024-07-01"]]
    )


def target(folds):
    rows, audits = calibration.replay(folds)
    return (
        [r for r in rows if r["region"] == "75"],
        next(a for a in audits if a["region"] == "75"),
    )


def test_dated_join_double_holdout_and_network_estimators(sample):
    outer = sample[-1]
    # Remove one label from the as-of training set. The department's weather
    # forecast should still contribute to the network in its original year.
    hidden = sample[0]["test"][0]["department"]
    outer["train"] = [r for r in outer["train"] if (r["department"], r["year"]) != (hidden, 2021)]
    outer["train_n"] -= 1
    original = deepcopy(sample)
    rows, audit = target(sample)
    assert sample == original
    assert audit["history_n"] == 38
    assert audit["history_years"] == [2021, 2022]
    assert audit["history_available"] == "2024-05-10"
    assert audit["reason"] is None
    assert 0 <= audit["weight"] <= 1

    def correct(p):
        return p / (p + (1 - p) * exp(-audit["offset"]))

    available = {(r["department"], r["year"]): r for r in outer["train"]}
    expected = {}
    means = {}
    for y, net in audit["networks"].items():
        assert net["excluded"] == "75"
        assert {fit["region"] for fit in net["fits"]} == {"76", "84"}
        all_predictions = []
        for fit in net["fits"]:
            fold = next(
                f for f in sample if f["region"] == fit["region"] and f["as_of"] == f"{y}-07-01"
            )
            train = [r for r in fold["train"] if fields.REGIONS[r["department"]] != "75"]
            assert all(fields.REGIONS[r["department"]] != fit["region"] for r in train)
            assert fit["train_sha256"] == alert_models._digest(train)
            assert fit["train_available"] < fit["as_of"] and max(fit["train_years"]) <= int(y) - 2
            probs, _ = phenology_models._predict(spring.WEATHER, train, fold["test"])
            for p, r in zip(probs, fold["test"], strict=True):
                key = r["department"], int(y)
                assert fit["raw"][key[0]] == pytest.approx(p)
                all_predictions.append(correct(p))
                if key in available:
                    expected[key] = (p, available[key]["y"])
        means[int(y)] = mean(all_predictions)
        assert net["mean"] == pytest.approx(means[int(y)])
    history = audit["history"]
    assert {(r["department"], r["year"]): (r["raw"], r["actual"]) for r in history} == expected
    assert (hidden, 2021) not in expected
    error = fsum(correct(r["raw"]) - r["actual"] for r in history)
    assert error + 4 * audit["offset"] == pytest.approx(0, abs=1e-10)

    def loss(w):
        return fsum(
            (w * correct(r["raw"]) + (1 - w) * means[r["year"]] - r["actual"]) ** 2 for r in history
        )

    assert loss(audit["weight"]) <= min(loss(k / 100) for k in range(101)) + 1e-12
    raw, _ = phenology_models._predict(spring.WEATHER, outer["train"], outer["test"])
    for row, p in zip(rows, raw, strict=True):
        assert row["frequency"] == mean(r["y"] for r in outer["train"])
        assert row["raw"] == pytest.approx(p)
        assert row["network"] == pytest.approx(means[2024])
        assert row["network_n"] == sum(len(f["test"]) for f in sample[-3:-1])
        assert row["calibrated"] == pytest.approx(correct(p))
        w = row["weight"]
        assert row["blended"] == pytest.approx(w * correct(p) + (1 - w) * means[2024])
    json.dumps([rows, audit], allow_nan=False)


def test_no_information_from_target_region_history_test_labels_or_other_dates(sample, folds):
    before = target(sample)
    for f in sample:
        for r in f["train"]:
            if fields.REGIONS[r["department"]] == "75":
                r["y"] = 1 - r["y"]
                r["x"]["temp_c"] += 10
        for r in f["test"]:
            r.update(y=1, actual=1, change_pct=-100)
    sample.extend(folds["76", day] for day in ("2021-08-01", "2023-07-01", "2025-07-01"))
    assert target(sample[::-1]) == before


def test_contemporary_peer_inputs_move_network_but_cannot_fit_calibration(sample):
    rows, _ = target(sample)
    sample[-2]["test"][0]["x"]["rain_mm"] += 300
    after, _ = target(sample)
    for old, new in zip(rows, after, strict=True):
        assert old["network"] != new["network"]
        for k in ("offset", "weight", "calibrated", "raw", "frequency"):
            assert old[k] == new[k]


@pytest.mark.parametrize("reason", ["few_cases", "one_year", "one_class", "no_network"])
def test_insufficient_information_is_explicit_and_raw_is_preserved(sample, reason):
    if reason == "few_cases":
        sample = [f for f in sample if f["region"] != "84"]
    elif reason == "one_year":
        sample = [f for f in sample if not f["as_of"].startswith("2021")]
    elif reason == "one_class":
        for r in sample[-1]["train"]:
            if r["year"] >= 2021:
                r["y"] = 0
    else:
        sample = [*sample[:-3], sample[-1]]
    rows, audit = target(sample)
    assert rows and audit["reason"]
    for row in rows:
        assert 0 < row["raw"] < 1 and row["reason"] == audit["reason"]
        for name in ("blended", "calibrated", "network", "offset", "weight"):
            assert row[name] is None


@pytest.mark.parametrize("bad", ["duplicate", "cutoff", "lag", "region", "horizon"])
def test_invalid_fold_rejected(sample, bad):
    f = sample[0]
    if bad == "duplicate":
        sample.append(deepcopy(f))
    elif bad == "cutoff":
        f["train"][0]["available"] = f["as_of"]
    elif bad == "lag":
        f["train"][0]["year"] = 2020
    elif bad == "region":
        f["train"][0]["department"] = f["test"][0]["department"]
    elif bad == "horizon":
        f["horizon"] = 6
    with pytest.raises(ValueError):
        calibration.replay(sample)


@pytest.mark.parametrize("successes,expected", [(0, 0), (3, 0.4), (5, 1)])
def test_bounded_weight_and_identical_predictions(successes, expected):
    history = [dict(year=2021, raw=0.75, actual=int(i < successes)) for i in range(5)]
    assert calibration._weight(history, {2021: 0.5}, 0) == pytest.approx(expected)
    identical = calibration._correct(0.75, 0)
    assert calibration._weight(history, {2021: identical}, 0) == 0
