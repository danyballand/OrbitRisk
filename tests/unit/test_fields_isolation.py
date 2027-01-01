"""Audit field forecasts against the actual harvests, masks and withheld observations."""

import json
from copy import deepcopy
from math import exp, fsum
from statistics import fmean
from typing import get_args
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import fields, harvest
from orbitrisk.timeseries import backtest, training
from orbitrisk.timeseries import fields as experiment

METHODS = {"weather", "modis", "zone", "crop"}
YEARS = {2022, 2023, 2024, 2025}


def forecasts(sites):
    for site in sites:
        for season in site["seasons"]:
            for month in season["months"]:
                if month["forecast"] is not None:
                    yield month["forecast"]


def check_scores(stats, rows):
    assert stats["n"] == len(rows)
    assert stats["positives"] == sum(r["actual"] for r in rows)
    assert set(stats["methods"]) == METHODS
    if not rows:
        assert stats["frequency_brier"] is stats["gain"] is None
        assert all(m["brier"] is None for m in stats["methods"].values())
        return
    baseline = fmean((r["frequency"] - r["actual"]) ** 2 for r in rows)
    assert stats["frequency_brier"] == pytest.approx(baseline)
    errors = {}
    for method, result in stats["methods"].items():
        pairs = [(r["predictions"][method], r["actual"]) for r in rows]
        errors[method] = fmean((p - y) ** 2 for p, y in pairs)
        assert result["brier"] == pytest.approx(errors[method])
        assert result["tp"] == sum(p >= 0.5 and y == 1 for p, y in pairs)
        assert result["fp"] == sum(p >= 0.5 and y == 0 for p, y in pairs)
        assert result["fn"] == sum(p < 0.5 and y == 1 for p, y in pairs)
    assert stats["gain"] == pytest.approx(errors["zone"] - errors["crop"])


def check_models(fold, row, month):
    code = row["department"]
    assert code in fold["test_departments"]
    assert not set(fold["train_departments"]).intersection(backtest.REGIONS[row["region"]])
    assert row["last_year"] == max(fold["train_years"]) <= row["year"] - 2
    assert row["train_n"] == fold["train_n"]
    assert row["frequency"] == fold["train_positives"] / fold["train_n"]
    for scope in ("zone", "crop"):
        for key in ("ndvi", "ndmi"):
            assert row["x"][f"{scope}_{key}"] == month[scope][key]
    weather = {k for k, _, _ in training.COLUMNS["weather"]}
    for method in METHODS:
        extra = {
            "weather": set(),
            "modis": {"ndvi", "ndvi_delta"},
            "zone": {"zone_ndvi", "zone_ndmi"},
            "crop": {"crop_ndvi", "crop_ndmi"},
        }[method]
        model = fold["models"][method]
        assert set(model["features"]) == weather | extra
        terms = zip(model["features"], model["coef"], model["mean"], model["scale"], strict=True)
        z = model["intercept"] + fsum((row["x"][k] - avg) * beta / sd for k, beta, avg, sd in terms)
        assert row["predictions"][method] == pytest.approx(1 / (1 + exp(-z)), abs=1e-12)


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_published_comparisons_use_the_same_real_harvests(crop):
    report = fields.report(crop)
    with ZipFile(fields.SNAPSHOT) as archive:
        folds = {
            (f["year"], f["month"], f["region"]): f
            for f in json.loads(archive.read(f"{crop}/folds.json"))
        }
    harvests = {
        (r.department, r.year): r.yield_ha
        for r in harvest.load()[0].records
        if r.crop == crop and r.yield_ha is not None
    }
    rows = list(forecasts(report["sites"]))
    assert len(rows) == len({(r["department"], r["year"], r["month"]) for r in rows})
    for site in report["sites"]:
        code = site["code"]
        assert code in backtest.REGIONS[site["region"]]
        for season in site["seasons"]:
            year = season["year"]
            for m in season["months"]:
                r = m["forecast"]
                if r is None:
                    assert m["reason"]
                    continue
                assert year in YEARS and not m["reason"] and m["count"] > 0
                assert r["year"] == year and r["month"] == m["month"] + 2
                assert r["department"] == code and r["region"] == site["region"]
                check_models(folds[year, r["month"], r["region"]], r, m)
                assert set(r["predictions"]) == METHODS
                assert all(0 <= p <= 1 for p in r["predictions"].values())
                reference = fmean(harvests[code, y] for y in range(year - 5, year))
                change = 100 * (harvests[code, year] / reference - 1)
                assert r["change_pct"] == pytest.approx(change)
                assert r["actual"] == int(change <= -10 + 1e-10)

    assert {s["month"] for s in report["summary"]} == {5, 6, 7, 8}
    for summary in report["summary"]:
        dated = [r for r in rows if r["month"] == summary["month"]]
        check_scores(summary["scores"], dated)
        for year in YEARS:
            check_scores(summary["annual"][str(year)], [r for r in dated if r["year"] == year])
            check_scores(
                summary["without_year"][str(year)], [r for r in dated if r["year"] != year]
            )
        assert {r["region"] for r in dated} <= summary["regional"].keys()
        for region, stats in summary["regional"].items():
            check_scores(stats, [r for r in dated if r["region"] == region])


def wheat_sites():
    sites = deepcopy(fields.report("wheat")["sites"])
    for site in sites:
        for season in site["seasons"]:
            for month in season["months"]:
                month.pop("forecast")
                month.pop("reason")
    return sites


def replay(sites):
    _, folds = experiment.evaluate("wheat", sites)
    for fold in folds:
        assert not set(fold["train_departments"]).intersection(backtest.REGIONS[fold["region"]])
        assert all(y <= fold["year"] - 2 for y in fold["train_years"])
    return {(r["department"], r["year"], r["month"]): r for r in forecasts(sites)}


@pytest.fixture(scope="module")
def original():
    pytest.importorskip("sklearn")
    return replay(wheat_sites())


def test_future_sentinel_measurements_cannot_change_earlier_predictions(original):
    changed = wheat_sites()
    for site in changed:
        for season in site["seasons"]:
            for month in season["months"]:
                if month["month"] < 5 or not month["count"]:
                    continue
                for scope in ("crop", "zone"):
                    for shot in month["shots"]:
                        if shot["paired"]:
                            shot[scope].update(ndvi=0.25, ndmi=-0.05)
                    month[scope].update(ndvi=0.25, ndmi=-0.05)

    after = replay(changed)
    # A June forecast ends in April. Changing all May-June scenes must have
    # a measurable effect later to demonstrate that the intervention worked.
    assert original.keys() == after.keys()
    assert any(k[2] == 6 for k in original)
    assert all(original[k] == after[k] for k in original if k[2] <= 6)
    assert any(
        original[k]["predictions"]["crop"] != after[k]["predictions"]["crop"]
        for k in original
        if k[2] > 6
    )


def test_current_target_embargo_and_held_region_are_excluded(monkeypatch, original):
    held = set(backtest.REGIONS["24"])
    original_build = training.build

    def poison(options):
        data = original_build(options)
        for r in data["rows"]:
            if r["y"] is not None and (r["department"] in held or r["year"] >= 2023):
                r["y"] = 1 - r["y"]
                r["outcomes"].update(drop_10=r["y"], change_pct=-20 if r["y"] else 20)
        return data

    def local(records):
        return {key: r for key, r in records.items() if key[0] in held and key[1] == 2024}

    before = local(original)
    monkeypatch.setattr(training, "build", poison)
    after = local(replay(wheat_sites()))
    assert before and before.keys() == after.keys()
    for key, row in before.items():
        assert after[key]["actual"] == 1 - row["actual"]
        assert after[key]["frequency"] == row["frequency"]
        assert after[key]["predictions"] == row["predictions"]


def test_misaligned_acquisition_cannot_be_used_as_an_earlier_observation():
    sites = wheat_sites()
    year, month, shot = next(
        (season["year"], m["month"], s)
        for site in sites
        for season in site["seasons"]
        for m in season["months"]
        for s in m["shots"]
        if s["paired"] and s["half"] == 1
    )
    for date in (
        None,
        f"{year + 1}-{month:02d}-01",
        f"{year}-{month + 1:02d}-01",
        f"{year}-{month:02d}-16",
    ):
        shot["date"] = date
        with pytest.raises(ValueError):
            experiment._cases(sites, month)
