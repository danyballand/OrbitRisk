"""Local spring measurements and matched out-of-region fits, before any outcome join."""

import json
from copy import deepcopy
from datetime import date
from math import exp
from statistics import median
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import training as environment
from orbitrisk.catalog import wine_calendar
from orbitrisk.timeseries import alert_models, fields, spring
from orbitrisk.timeseries import wine_calendar as calendar
from orbitrisk.timeseries import wine_local_models as local

pytest.importorskip("sklearn")


@pytest.fixture(scope="module")
def source():
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        folds = json.loads(z.read("weather_folds.json"))
        weather = json.loads(z.read("weather.json"))
    fold = next(f for f in folds if f["region"] == "75" and f["as_of"] == "2025-07-01")
    return fold, weather


def test_frost_continues_across_months_and_matches_calendar():
    march = dict(year=2024, month=3, frost_dates=["2024-03-01", "2024-03-31"], frost_days=2)
    april = dict(year=2024, month=4, frost_dates=["2024-04-01", "2024-04-02"], frost_days=2)
    dates, visible = local._frost([march])
    assert dates == march["frost_dates"]
    assert visible == dict(late_frost=0, frost_spell=1, last_frost=31)
    dates, full = local._frost([march, april])
    assert dates == march["frost_dates"] + april["frost_dates"]
    assert full == dict(late_frost=2, frost_spell=3, last_frost=33)
    assert local._frost([march | dict(frost_dates=[], frost_days=0)]) == (
        [],
        dict(late_frost=0, frost_spell=0, last_frost=0),
    )


@pytest.mark.parametrize(
    "dates",
    [
        ["2024-02-29"],
        ["2024-04-01"],
        ["2024-03-03", "2024-03-03"],
        ["2024-03-08", "2024-03-04"],
        ["2024-03-32"],
    ],
)
def test_bad_frost_date_is_not_counted(dates):
    with pytest.raises(ValueError):
        local._frost([dict(year=2024, month=3, frost_dates=dates, frost_days=len(dates))])


def test_homologous_springs_and_strict_vintage_limit(source):
    _, original = source
    station = "07510"
    cutoff = date(2025, 7, 1)
    weather = {key: deepcopy(v) for key, v in original.items() if key.startswith(station + "-")}
    row = local._station_features(weather, station, 2025, cutoff)
    assert row["years"] == [2021, 2022, 2023, 2024]
    assert row["frost_dates"] == ["2025-03-14"]
    for k in spring.WEATHER:
        before = [
            calendar.project(weather, station, y, cutoff)["features"][k] for y in row["years"]
        ]
        assert row["x"]["delta_" + k] == pytest.approx(row["x"][k] - median(before))
    # June is out of scope. So is an old spring before the five-year window.
    weather["07510-2025"]["months"][3] = {}
    del weather["07510-2019"]
    assert local._station_features(weather, station, 2025, cutoff) == row
    for y in (2023, 2024):
        weather[f"07510-{y}"]["months"][0]["available"] = cutoff.isoformat()
    reduced = local._station_features(weather, station, 2025, cutoff)
    assert reduced["years"] == [2021, 2022]
    assert not any(k.startswith("delta_") for k in reduced["x"])
    assert local._reason(reduced, "dated") and local._reason(reduced, "extended")


def test_retro_month_only_and_incomplete_modis_preserves_other_signals(monkeypatch):
    x, years = local._retrospective("33", 2025, 5)
    assert years == list(range(2020, 2025))
    assert x["soil_anomaly"] == pytest.approx(-18.257098)
    assert x["root_anomaly"] == pytest.approx(-9.9548)
    assert x["ndvi_anomaly"] == pytest.approx(0.018632)
    assert x["growth_anomaly"] == pytest.approx(-0.023359)
    table = environment.load().tables["ndvi"]
    monkeypatch.delitem(table, ("33", 2025, 6))
    assert local._retrospective("33", 2025, 5) == (x, years)
    monkeypatch.setitem(table["33", 2025, 5], "pair_coverage", 0)
    partial, prior = local._retrospective("33", 2025, 5)
    assert prior == years
    assert all(partial[k] == x[k] for k in local.SOIL)
    assert "ndvi_anomaly" not in partial and "growth_anomaly" not in partial
    case = dict(years=prior, x=partial)
    assert local._reason(case, "dated") is None
    assert "MODIS" in local._reason(case, "extended")


def test_replay_audit_same_rows_same_scaling_and_held_out_region(source):
    fold, weather = source
    rows, audits = local.replay([fold], weather)
    (audit,) = audits
    assert [r["department"] for r in rows] == [r["department"] for r in fold["test"]]
    gironde = next(r for r in rows if r["department"] == "33")
    assert gironde["available"] < gironde["as_of"]
    assert gironde["dated"]["train_n"] == 347
    assert gironde["extended"]["train_n"] == 343
    assert set(audit["extended"]["train_indices"]) < set(audit["dated"]["train_indices"])
    for panel, models in local.MODELS.items():
        fit = audit[panel]
        history = [fold["train"][i] for i in fit["train_indices"]]
        assert len(history) == fit["train_n"] == gironde[panel]["train_n"]
        assert fit["train_available"] < fold["as_of"]
        assert fit["last_year"] == max(fit["train_years"]) <= 2023
        assert all(fields.REGIONS[r["department"]] != "75" for r in history)
        matrix = []
        for r in history:
            c = local._station_features(weather, r["station"], r["year"], date(2025, 7, 1))
            x = c["x"]
            if panel == "extended":
                x = x | local._retrospective(r["department"], r["year"], 5)[0]
            matrix.append(
                [
                    r["department"],
                    r["year"],
                    max(r["available"], c["available"]),
                    r["y"],
                    *[x[k] for k in fit["columns"]],
                ]
            )
        assert alert_models._digest(matrix) == fit["train_sha256"]
        for name, keys in models.items():
            params = fit["models"][name]
            assert params["features"] == keys
            for row in rows:
                prediction = row[panel]
                if row["department"] not in fit["test_departments"]:
                    assert prediction["reason"] and prediction["probabilities"] is None
                    continue
                z = params["intercept"] + sum(
                    coef * (row["x"][key] - mu) / scale
                    for key, coef, mu, scale in zip(
                        keys, params["coef"], params["mean"], params["scale"], strict=True
                    )
                )
                assert prediction["probabilities"][name] == pytest.approx(
                    1 / (1 + exp(-z)), abs=1e-12
                )


def test_no_outcome_access_no_retro_input_in_dated_models(source, monkeypatch):
    fold, weather = source
    rows, audits = local.replay([fold], weather)
    changed = deepcopy(fold)
    for r in changed["test"]:
        r["actual"] = r["y"] = 1
    assert local.replay([changed], weather) == (rows, audits)
    monkeypatch.setattr(local, "_retrospective", lambda *args: ({}, []))
    other, controls = local.replay([changed], weather)
    assert controls[0]["dated"] == audits[0]["dated"]
    assert not controls[0]["extended"]["train_n"]
    assert all(r["extended"]["probabilities"] is None and r["extended"]["reason"] for r in other)
    assert [r["dated"] for r in rows] == [r["dated"] for r in other]


@pytest.mark.parametrize("bad", ["station", "score", "duplicate", "same_day", "lag", "region"])
def test_corrupt_folds_fail_before_scoring(source, bad):
    original, weather = source
    fold = deepcopy(original)
    test = fold["test"][0]
    if bad == "station":
        test["station"] = "00000"
    elif bad == "score":
        test["x"]["temp_c"] += 1
    elif bad == "duplicate":
        fold["test"].append(test)
    elif bad == "same_day":
        test["available"] = fold["as_of"]
    elif bad == "lag":
        fold["train"][0]["year"] = 2024
    else:
        fold["train"][0]["department"] = "33"
    with pytest.raises(ValueError):
        local.replay([fold], weather)
