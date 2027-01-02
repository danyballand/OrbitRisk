"""Check information barriers, spatial pairing, matched alerts and fitted folds."""

import json
from copy import deepcopy
from datetime import date
from math import exp, fsum
from typing import get_args
from zipfile import ZipFile

import pytest
from replay_assertions import assert_replay

from orbitrisk.catalog import dated, fields, harvest
from orbitrisk.timeseries import dated as replay
from orbitrisk.timeseries.fields import REGIONS


def campaign(year=2025):
    day = f"{year}-05-31"
    weather = dict(available=day, station_available="2020-12-05", temp_c=15)
    shots = [
        dict(
            half=i,
            date=f"{year}-05-{i * 14:02d}",
            available=day,
            windows=[dict(status="ok", ndvi=0.6, ndmi=0.3) for _ in range(3)],
        )
        for i in [1, 2]
    ]
    return dict(year=year, weather=weather, shots=shots)


@pytest.mark.parametrize("stamp", ["2025-07-01", "2026-02-28", None])
def test_unavailable_versions_cannot_supply_a_temperature_or_pixels(stamp):
    record = campaign()
    cutoff = date(2025, 7, 1)
    record["shots"][0].update(available=stamp, windows=[{}])
    view = replay.visible_month(record, cutoff)
    assert view["shots"][0]["windows"] == []
    assert view["x"]["multi_ndvi"] == pytest.approx(0.6)
    for k in ("station_available", "available"):
        revised = deepcopy(record)
        revised["weather"][k] = stamp
        assert not replay.visible_month(revised, cutoff)["x"]
    record["shots"][1]["available"] = stamp
    assert not replay.visible_month(record, cutoff)["x"]


def test_common_days_control_both_estimates_and_quorum():
    cutoff = date(2025, 7, 1)
    record = campaign()
    record["shots"][0]["windows"][1]["status"] = "cloudy"
    record["shots"][0]["windows"][0]["ndvi"] = 1
    record["shots"][1]["windows"][0]["ndvi"] = 0.45
    month = replay.visible_month(record, cutoff)
    assert month["x"]["single_ndvi"] == pytest.approx(0.45)
    assert month["x"]["multi_ndvi"] == pytest.approx(0.55)
    past = [replay.visible_month(campaign(y), cutoff) for y in range(2018, 2025)]
    month["x"]["temp_c"] = 16
    signal = replay.issue(month, past)["signal"]
    assert signal["hot"] and signal["multi"]["alert"]
    month["x"]["temp_c"] = 15.99
    assert not replay.issue(month, past)["signal"]["multi"]["alert"]
    for row in past[:-1]:
        row["x"] = {}
    assert replay.issue(month, past)["signal"] is None
    record["shots"][1]["windows"][2]["status"] = "cloudy"
    assert not replay.visible_month(record, cutoff)["x"]
    with pytest.raises(ValueError):
        replay.issue(month, past + [month])


@pytest.mark.parametrize("year", range(2017, 2023))
def test_late_revision_of_any_of_the_six_yields_blocks_training(year):
    data, _ = harvest.load()
    obs = {(r.department, r.year): r for r in data.records if r.crop == "wine"}
    target = obs["33", 2022]
    editions = {r.source: dict(available=f"{r.year + 1}-05-01") for r in obs.values()}
    cutoff = date(2024, 7, 1)
    assert replay.label(target, obs, editions, cutoff)
    for bad in (None, "2024-07-01", "2026-02-24"):
        editions[obs["33", year].source]["available"] = bad
        assert replay.label(target, obs, editions, cutoff) is None
        assert replay.label(target, obs, editions, None)


def inputs():
    with ZipFile(dated.SNAPSHOT) as z:
        return json.loads(z.read("observations.json")), json.loads(z.read("sources.json"))


def test_poison_unavailable_observations_and_unseen_harvests():
    sites, sources = inputs()
    original, _ = harvest.load()
    clean, clean_folds = replay.replay("wine", sites, original, sources["harvest"])
    original_rows = dated.predictions(clean | dict(crop="wine"))
    assert_replay(original_rows, dated.predictions(dated.report("wine")))
    modified = original.model_copy(deep=True)
    for r in modified.records:
        if r.crop == "wine" and r.year >= 2024:
            object.__setattr__(r, "production", 0.0)
    # Too late even for the final model. Current-year measurements are
    # allowed to contribute to another year's history once published.
    for site in sites:
        for record in site["seasons"]:
            for shot in record["shots"]:
                if not shot["available"] or shot["available"] >= "2025-07-01":
                    shot["windows"] = []
    replayed, folds = replay.replay("wine", sites, modified, sources["harvest"])
    altered = dated.predictions(replayed | dict(crop="wine"))
    assert any(a["actual"] != b["actual"] for a, b in zip(original_rows, altered, strict=True))
    for a, b in zip(original_rows, altered, strict=True):
        for k in ("actual", "change_pct"):
            del a[k], b[k]
        assert a == b
    with ZipFile(dated.SNAPSHOT) as z:
        assert_replay(clean_folds, json.loads(z.read("wine/folds.json")))
    assert folds == clean_folds


def test_models_rebuilt_from_coefficients_with_no_region_or_date_leak():
    with ZipFile(dated.SNAPSHOT) as z:
        folds = json.loads(z.read("wine/folds.json"))
    predictions = {(r["department"], r["year"]): r for r in dated.predictions(dated.report("wine"))}
    checked = set()
    for fold in folds:
        cutoff = fold["as_of"]
        for r in fold["train"]:
            assert r["year"] <= int(cutoff[:4]) - 2 and r["available"] < cutoff
            assert REGIONS[r["department"]] != fold["region"]
        if fold["reason"]:
            assert not fold["models"]
            continue
        for test in fold["test"]:
            key = test["department"], test["year"]
            assert key not in checked
            checked.add(key)
            for name, m in fold["models"].items():
                level = m["intercept"] + fsum(
                    b * (test["x"][k] - u) / s
                    for k, b, u, s in zip(
                        m["features"], m["coef"], m["mean"], m["scale"], strict=True
                    )
                )
                assert predictions[key]["p_" + name] == pytest.approx(1 / (1 + exp(-level)))
    assert checked and checked == {
        k for k, r in predictions.items() if r.get("p_multi") is not None
    }


def test_complete_versions_history_and_holdout_metrics():
    sites, sources = inputs()
    assert len(sites) == 30 and len(sources["images"]) == 366
    assert all(len(site["zones"]) == 3 for site in sites)
    reference = dated.report("wine")
    assert [
        sum(s["visible"] for site in reference["sites"] for s in site["seasons"][i]["shots"])
        for i in range(4)
    ] == [0, 49, 59, 60]
    for crop in get_args(harvest.Crop):
        report = dated.report(crop)
        forecasts = dated.predictions(report)
        assert len(forecasts) == 120
        assert report["annual"]["2022"]["eligible"] == 0
        if crop != "wine":
            assert not report["summary"]["model_n"]
        for a, b in zip(reference["sites"], report["sites"], strict=True):
            for x, y in zip(a["seasons"], b["seasons"], strict=True):
                assert x["signal"] == y["signal"]
                assert all(2018 <= v < x["year"] for v in x["history"])
                assert not x["signal"] or len(x["history"]) >= 2
        test = [p for p in forecasts if p["actual"] is not None and p["hot"] is not None]
        assert len(test) == report["summary"]["n"]
        for method, k in (("hot", "hot"), ("single", "single_alert"), ("multi", "multi_alert")):
            counts = report["summary"]["methods"][method]
            assert counts["tp"] == sum(p["actual"] == 1 and p[k] for p in test)
            assert counts["fp"] == sum(p["actual"] == 0 and p[k] for p in test)
            assert counts["fn"] == sum(p["actual"] == 1 and not p[k] for p in test)


def test_matched_comparison_never_treats_abstentions_as_negative_predictions():
    from pathlib import Path
    from runpy import run_path

    compare = run_path(str(Path(__file__).parents[2] / "scripts" / "dated_benchmark.py"))["overlap"]
    all_rows = []
    for crop in get_args(harvest.Crop):
        rows = dated.predictions(dated.report(crop))
        matched = compare(crop, rows)
        observed = {(r["department"], r["year"]): r for r in rows if r["multi_alert"] is not None}
        prior = {
            (r["department"], r["year"]): r
            for r in fields.predictions(fields.report(crop))
            if r["observed_month"] == 5 and r["actual"] is not None
        }
        assert {(r["department"], r["year"]) for r in matched} == observed.keys() & prior.keys()
        for row in matched:
            key = row["department"], row["year"]
            assert row["year"] > 2022
            assert row["actual"] == prior[key]["actual"] == observed[key]["actual"]
            assert row["retrospective_crop"] == (prior[key]["p_crop"] >= 0.5)
            assert type(row["multi"]) is bool
        all_rows.extend(matched)
    assert len(all_rows) == 136 and sum(r["actual"] for r in all_rows) == 25
