"""Cross-check paired results directly against the pinned observations and held-out folds."""

import json
from statistics import fmean
from typing import get_args
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import daily_signals, harvest, signals, soil_water
from orbitrisk.timeseries import backtest, signal_features
from orbitrisk.timeseries import signals as experiment


def test_brier_gain_is_a_paired_difference_with_a_common_frequency():
    rows = [
        dict(
            actual=y,
            predictions=dict(forest=dict(a=0.4, b=p), logit=dict(a=p, b=0.4)),
            frequency=0.3,
        )
        for y, p in ((0, 0), (1, 0.9), (0, 0.1))
    ]
    scores = experiment.scores(rows, ["a", "b"])
    assert scores["forest"]["frequency"]["brier"] == scores["logit"]["frequency"]["brier"]
    assert scores["forest"]["b"]["gain"] == pytest.approx((0.16 + 0.36 + 0.16 - 0.02) / 3)
    assert scores["forest"]["b"]["gain"] == -scores["logit"]["b"]["gain"]
    assert scores["logit"]["b"]["tp"] == scores["logit"]["b"]["fp"] == 0
    assert experiment.scores([], ["a", "b"]) == {}
    rows[0]["predictions"]["logit"]["b"] = float("nan")
    with pytest.raises(ValueError):
        experiment.scores(rows, ["a", "b"])


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_offline_predictions_reconstruct_all_paired_scores(crop):
    data = signals.report(crop)
    assert data["daily_sha256"] == daily_signals.load()["version"]
    assert data["water_sha256"] == soil_water.load()["version"]
    assert len(data["panels"]) == (2 if crop in ("wheat", "wine") else 1)
    with ZipFile(signals.SNAPSHOT) as archive:
        audits = json.loads(archive.read(f"{crop}/folds.json"))
    by_key = {(a["panel"], a["region"], a["year"], a["month"]): a for a in audits}
    assert len(by_key) == len(audits) == 4 * 13 * 4 * len(data["panels"])
    for a in audits:
        held = set(backtest.REGIONS[a["region"]])
        assert held.issuperset(a["test_departments"])
        assert held.isdisjoint(a["train_departments"])
        assert all(y <= a["year"] - 2 for y in a["train_years"])
        if not a["error"]:
            assert a["models"].keys() == signal_features.PANELS[a["panel"]].keys()

    for panel in data["panels"]:
        assert panel["fields"] == signal_features.PANELS[panel["key"]]
        assert panel["methods"] == list(signal_features.PANELS[panel["key"]])
        rows = [r for p in panel["periods"] for r in p["rows"]]
        assert len({(r["department"], r["month"], r["year"]) for r in rows}) == len(rows)
        assert len(rows) == sum(
            a["test_n"] for a in audits if a["panel"] == panel["key"] and not a["error"]
        )
        for r in rows:
            a = by_key[panel["key"], r["region"], r["year"], r["month"]]
            assert r["department"] in a["test_departments"]
            assert r["train_n"] == a["train_n"]
            assert r["frequency"] == a["train_positives"] / r["train_n"]
            years = [int(y) for y in r["ndvi_years"].split()]
            assert 3 <= len(years) <= 5
            assert all(r["year"] - 5 <= y < r["year"] for y in years)
            assert all(0 <= v <= 1 for p in r["predictions"].values() for v in p.values())
            assert ("parcel_ndmi" in r["x"]) == (panel["key"] == "pilot") == bool(r["site"])
        for month in panel["summary"]:
            cases = [r for r in rows if r["month"] == month["month"]]
            for alg, group in month["scores"].items():
                base = group[panel["methods"][0]]["brier"]
                for method, result in group.items():
                    assert result["n"] == len(cases)
                    assert result["positives"] == sum(r["actual"] for r in cases)
                    estimates = [
                        r["frequency"] if method == "frequency" else r["predictions"][alg][method]
                        for r in cases
                    ]
                    assert result["brier"] == pytest.approx(
                        fmean((p - r["actual"]) ** 2 for p, r in zip(estimates, cases, strict=True))
                    )
                    assert result["gain"] == pytest.approx(base - result["brier"])
                    for scope in ("annual", "regional"):
                        assert sum(g[alg][method]["n"] for g in month[scope].values()) == len(cases)
                    for year, other in month["without_year"].items():
                        assert other[alg][method]["n"] == sum(r["year"] != int(year) for r in cases)


def test_wheat_june_probabilities_and_threshold_decisions_are_distinct():
    country, pilot = signals.report("wheat")["panels"]
    june = country["summary"][1]
    forest = june["scores"]["forest"]
    assert forest["water"]["n"] == 371
    assert forest["water"]["gain"] > 0
    assert (forest["base"]["tp"], forest["water"]["tp"]) == (13, 8)
    assert (forest["base"]["fp"], forest["water"]["fp"]) == (32, 24)
    assert june["stability"]["forest"]["water"]["years_better"] == 2
    assert pilot["summary"][1]["scores"]["forest"]["parcel"]["n"] == 51
