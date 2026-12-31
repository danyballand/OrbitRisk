"""Chronological and geographical isolation, threshold budgets and regression checks."""

import csv
import json
from io import StringIO
from typing import get_args
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import alerts, harvest, reliability
from orbitrisk.timeseries import alert_calibration as calibration
from orbitrisk.timeseries import alert_models, backtest, reliability_models, training
from orbitrisk.timeseries import reliability as experiment


def test_false_positive_limits_include_boundary_and_preserve_ties():
    def group(n, actual, risk):
        return [dict(actual=actual, calibrated=risk) for _ in range(n)]

    points = (
        group(1, 1, 0.7) + group(1, 0, 0.7) + group(3, 1, 0.6) + group(1, 0, 0.6) + group(8, 0, 0.1)
    )
    assert calibration._threshold(points) == 0.6
    assert calibration._threshold(points, 10) == 0.7
    assert calibration._threshold(points, 9) is None
    for invalid in (-1, 101, 10.1, True):
        with pytest.raises(ValueError):
            calibration.calibrate([], 2023, 6, max_fpr_pct=invalid)


def test_same_predictions_if_hidden_region_and_future_are_replaced(monkeypatch):
    """Perturb every excluded training input, including prior regional scores."""
    pytest.importorskip("sklearn")
    options = backtest.Options(crop="wheat", features="satellite")
    data = training.build(options.snapshot(6, 2019))
    monkeypatch.setitem(alert_models.PARAMS, "n_estimators", 6)
    monkeypatch.setattr(alert_models, "YEARS", range(2018, 2025))
    held = set(backtest.REGIONS["24"])

    def replay():
        run = reliability_models.replay_region(options, data, 6, "24")
        rows, fits = experiment.issue(run)
        return run, [r for r in rows if r["year"] == 2024], fits

    before, initial, fits = replay()
    assert initial and fits[-2]["alert"]["n"] > 0
    for row in data["rows"]:
        local = row["department"] in held
        if local or row["year"] > 2022:
            row["notice"] = "2030-01-01"
            if row["eligible"]:
                row["y"] = 1 - row["y"]
                if not (local and row["year"] == 2024):
                    row["x"] = {key: 999 for key in row["x"]}
    after, changed, updated = replay()
    assert before["folds"] == after["folds"]
    # Only eligible historical scores are comparable. 2023 is embargoed for 2024.
    assert [r for r in before["history"] if r["year"] <= 2022] == [
        r for r in after["history"] if r["year"] <= 2022
    ]
    assert fits[-2] == updated[-2]
    for a, b in zip(initial, changed, strict=True):
        assert a["actual"] != b["actual"]
        for key in ("balanced", "calibrated", "threshold", "strict", "alert", "contributions"):
            assert a[key] == b[key]


def test_contaminated_folds_and_unmatched_replays_are_rejected():
    run = dict(month=6, region="24", history=[], rows=[], folds=[])
    bad = dict(month=6, department="28", held_out="24")
    with pytest.raises(ValueError, match="contaminé"):
        experiment.issue(dict(run, history=[bad]))
    fold = dict(region="24", month=6, train_departments=["45"], last_year=2022, year=2024)
    with pytest.raises(ValueError, match="Exclusion"):
        experiment.issue(dict(run, folds=[fold]))
    with pytest.raises(ValueError, match="Exclusion"):
        experiment.issue(dict(run, folds=[dict(fold, train_departments=["01"], last_year=2023)]))
    with pytest.raises(ValueError, match="doublon"):
        experiment._match([dict(id="x")] * 2, {"rows": [dict(id="x")]})
    with pytest.raises(ValueError, match="Campagnes"):
        experiment._match([], {"rows": [dict(id="x")]})


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_every_regional_fit_and_calibration_uses_only_permitted_rows(crop):
    with ZipFile(reliability.SNAPSHOT) as archive:
        folds = json.loads(archive.read(f"{crop}/folds.json"))
        fits = json.loads(archive.read(f"{crop}/calibration.json"))
        history = csv.DictReader(StringIO(archive.read(f"{crop}/history.csv").decode()))
        for row in history:
            assert row["department"] not in backtest.REGIONS[row["held_out"]]
    assert len(folds) == 13 * 4 * len(alert_models.YEARS)
    for f in folds:
        held = set(backtest.REGIONS[f["region"]])
        assert held.isdisjoint(f["train_departments"])
        assert set(f["test_departments"]).issubset(held)
        assert not f["last_year"] or f["last_year"] <= f["year"] - 2
    assert len(fits) == 13 * 4 * 5
    for f in fits:
        for field in ("years", "n", "positives", "coefficient", "intercept", "undated"):
            assert f["alert"][field] == f["strict"][field]
        for rule, pct in experiment.BUDGETS.items():
            fit = f[rule]
            assert all(y <= f["year"] - 2 for y in fit["years"])
            if fit["status"] == "ok":
                assert fit["historical"]["fpr"] <= pct / 100
                assert fit["historical"]["tp"] > 0
            else:
                assert fit["threshold"] is None


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_identical_panel_including_all_abstentions(crop):
    national = alerts.report(crop)
    data = reliability.report(crop)
    assert data["national_version"] == national["version"]
    for period, reference in zip(data["periods"], national["periods"], strict=True):
        for r, ref in zip(period["rows"], reference["rows"], strict=True):
            assert (r["id"], r["paired"], r["national"]) == (ref["id"], ref["paired"], ref["alert"])
            assert r["department"] in backtest.REGIONS[r["region"]]
            assert not r["strict"] or r["alert"]
            for method, field in (("strict", "strict_threshold"), ("alert", "threshold")):
                if r[field] is None:
                    assert r[method] is None
                else:
                    assert r[method] == (r["calibrated"] >= r[field])
    for s, base in zip(data["summary"], national["summary"], strict=True):
        for key in ("n", "positives", "tp", "fp", "tn", "fn", "fpr", "precision", "recall"):
            assert s["scores"]["national"][key] == base["scores"]["alert"][key]
        for method, scores in s["scores"].items():
            for field in ("annual", "regional"):
                for key in ("n", "positives", "tp", "fp", "fn", "abstentions"):
                    assert scores[key] == sum(group[method][key] for group in s[field].values())
            assert scores["positives"] == scores["tp"] + scores["fn"]
            assert scores["missed_while_abstaining"] <= scores["fn"]
            assert scores["tp"] + scores["fp"] <= scores["n"] - scores["abstentions"]


def test_wheat_june_stress_excludes_2024_without_retraining():
    june = reliability.report("wheat")["summary"][1]
    normal, strict = (june["scores"][k] for k in ("alert", "strict"))
    assert (normal["n"], normal["tp"], normal["fp"]) == (369, 61, 89)
    assert (strict["tp"], strict["fp"], strict["abstentions"]) == (35, 52, 45)
    others = june["without_year"]["2024"]["strict"]
    assert (others["positives"], others["tp"], others["fp"]) == (40, 1, 40)
