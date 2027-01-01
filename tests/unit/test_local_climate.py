"""Chronological and regional isolation of the local spring references."""

import json
from datetime import date
from math import exp
from statistics import mean, median
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import coverage, harvest
from orbitrisk.timeseries import local_climate
from orbitrisk.timeseries.fields import REGIONS

STATION = "07510"
JULY = date(2025, 7, 1)
RAW = ["temp_c", "rain_mm", "frost_days", "hot_days", "hot_spell"]
DELTA = ["delta_" + k for k in RAW]


@pytest.fixture
def weather():
    with ZipFile(coverage.SNAPSHOT) as z:
        return json.loads(z.read("weather.json"))


def test_reference_does_not_replace_a_missing_year_or_condition_on_the_test(weather):
    # Bordeaux 2020 lacks a reliable rainfall total, so the common reference drops it.
    weather["07510-2019"]["rain_mm"] = 100_000
    climate = local_climate.project(weather, STATION, 2025, JULY)
    assert climate["years"] == [2021, 2022, 2023, 2024]
    assert climate["reference"] == pytest.approx(
        dict(temp_c=16.413105, rain_mm=178.4, frost_days=3.5, hot_days=9.5, hot_spell=5)
    )
    assert climate["delta"] == pytest.approx(
        dict(temp_c=0.808266, rain_mm=14.7, frost_days=-2.5, hot_days=-1.5, hot_spell=-2)
    )
    weather["07510-2025"]["rain_mm"] = 0
    changed = local_climate.project(weather, STATION, 2025, JULY)
    assert changed["reference"] == climate["reference"]
    assert changed["delta"]["rain_mm"] == pytest.approx(-178.4)


def test_history_is_recomputed_at_each_issue_from_strictly_prior_editions(weather):
    weather["07510-2023"]["months"][0]["sources"][-1]["modified"] = "2025-07-01T00:00:00+00:00"
    now = local_climate.project(weather, STATION, 2025, JULY)
    assert now["years"] == [2021, 2022, 2024] and now["delta"]
    later = local_climate.project(weather, STATION, 2025, date(2026, 7, 1))
    assert later["years"] == [2021, 2022, 2023, 2024]
    assert later["available"] == "2025-07-01"
    del weather["07510-2022"]
    short = local_climate.project(weather, STATION, 2025, JULY)
    assert short["x"] and short["years"] == [2021, 2024] and short["reason"]
    assert short["delta"] == short["reference"] == {}


def test_current_and_history_have_independent_availability(weather):
    weather["07510-2025"]["station_available"] = None
    blocked = local_climate.project(weather, STATION, 2025, JULY)
    assert blocked["reason"] and blocked["reference"]
    assert blocked["delta"] == blocked["x"] == {}
    assert blocked["available"] is None
    with pytest.raises(ValueError, match="juillet"):
        local_climate.project(weather, STATION, 2026, JULY)
    with pytest.raises(ValueError, match="juillet"):
        local_climate.project(weather, STATION, 2025, date(2025, 6, 1))


def test_short_fit_abstains_in_all_models(weather):
    row = dict(
        department="33",
        year=2025,
        station=STATION,
        probabilities=None,
        climate=local_climate.project(weather, STATION, 2025, JULY),
    )
    fold = local_climate._fit("75", JULY, [], [row])
    assert not fold["models"] and fold["reason"] == row["reason"]
    assert row["probabilities"] is None and row["last_year"] is None


@pytest.fixture(scope="module")
def result():
    pytest.importorskip("sklearn")
    with ZipFile(coverage.SNAPSHOT) as z:
        observations = json.loads(z.read("weather.json"))
        versions = json.loads(z.read("sources.json"))["harvest"]
    return local_climate.replay(
        coverage.report()["sites"], observations, harvest.load()[0], versions
    )


def test_reconstruct_model_inputs_and_probabilities_on_common_support(weather, result):
    rows, folds = result
    assert len(rows) == 480
    predicted = {(r["department"], r["year"]): r for r in rows if r["probabilities"]}
    assert len(predicted) == 360
    assert sum(r["actual"] is not None for r in predicted.values()) == 285
    assert all(bool(r["reason"]) != bool(r["probabilities"]) for r in rows)
    held = set()
    for f in folds:
        year = int(f["as_of"][:4])
        assert all(
            r["year"] <= year - 2 and REGIONS[r["department"]] != f["region"] for r in f["train"]
        )
        assert f["frequency"] == mean(r["y"] for r in f["train"])
        for r in f["train"] + f["test"]:
            assert r["available"] < f["as_of"]
            prior = [
                weather[f"{r['station']}-{y}"] for y in range(max(2014, r["year"] - 5), r["year"])
            ]
            valid = [o for o in prior if o["status"] == "ok" and o["available"] < f["as_of"]]
            assert len(valid) >= 3 and [o["year"] for o in valid] == r["years"]
            for k in RAW:
                reference = median(o["months"][-1][k] if k == "temp_c" else o[k] for o in valid)
                assert r["reference"][k] == reference
                assert r["x"]["delta_" + k] == pytest.approx(r["x"][k] - reference)
        for t in f["test"]:
            key = t["department"], t["year"]
            assert key not in held and REGIONS[key[0]] == f["region"] and key[1] == year
            held.add(key)
            row = predicted[key]
            assert row["area_year"] <= year - 2 and row["area_available"] < f["as_of"]
            assert row["train_n"] == len(f["train"])
            assert row["probabilities"]["frequency"] == f["frequency"]
            for method, keys in (("raw", RAW), ("anomaly", DELTA), ("both", RAW + DELTA)):
                model = f["models"][method]
                assert model["features"] == keys
                score = model["intercept"] + sum(
                    coef * (t["x"][k] - mu) / scale
                    for k, coef, mu, scale in zip(
                        keys, model["coef"], model["mean"], model["scale"], strict=True
                    )
                )
                assert row["probabilities"][method] == pytest.approx(1 / (1 + exp(-score)))
    assert held == set(predicted)


def test_test_labels_and_held_region_yields_cannot_alter_forecasts(weather, result):
    with ZipFile(coverage.SNAPSHOT) as z:
        versions = json.loads(z.read("sources.json"))["harvest"]
    data = harvest.load()[0].model_copy(deep=True)
    for r in data.records:
        if r.crop == "wine" and (REGIONS[r.department] == "75" or r.year >= 2024):
            object.__setattr__(r, "production", 0.0)
    changed, _ = local_climate.replay(coverage.report()["sites"], weather, data, versions)
    pairs = [
        (r, s) for r, s in zip(result[0], changed, strict=True) if REGIONS[r["department"]] == "75"
    ]
    assert any(r["actual"] != s["actual"] for r, s in pairs)
    for r, s in pairs:
        assert r["probabilities"] == s["probabilities"] and r["reason"] == s["reason"]


def test_additional_predictors_keep_test_order_and_common_training_cases():
    batch = [dict(department="33", year=2025, probabilities=None)]
    sample = dict(department="33", year=2025, x={"ndvi": 0.5}, available="2025-05-01")
    for samples in ([], [sample | dict(department="16")], [sample | dict(year=2024)]):
        with pytest.raises(ValueError, match="appariés"):
            local_climate._fit("75", JULY, [], batch, samples=samples)
    pytest.importorskip("sklearn")
    train = [
        dict(department=code, year=y, x={"ndvi": i / 10}, y=i % 2, available="2024-01-01")
        for y in (2021, 2022)
        for i, code in enumerate(["11", "34", "84", "51", "21"])
    ]
    audit = local_climate._fit(
        "75", JULY, train, batch, samples=[sample], methods={"site": ["ndvi"]}
    )
    assert audit["models"]["site"]["features"] == ["ndvi"]
    assert set(batch[0]["probabilities"]) == {"site", "frequency"}
    assert batch[0]["probabilities"]["frequency"] == 0.4
