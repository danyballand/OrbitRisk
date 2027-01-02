"""Reproduce the outer scores and check the isolated history used for selection."""

import json
from zipfile import ZipFile

import pytest
from replay_assertions import assert_forest_probability

from orbitrisk.catalog import signals
from orbitrisk.timeseries import backtest, selection_history, signal_features, signal_models


def test_losses_group_by_latest_of_all_six_notices_and_keep_missing_dates_separate():
    def prediction(code, actual):
        return dict(
            department=code,
            year=2023,
            actual=actual,
            predictions=dict(forest=dict(base=0.25), logit=dict(base=0.5)),
            frequency=0.125,
        )

    rows = [prediction("01", 0), prediction("02", 1), prediction("03", 1), prediction("04", 0)]
    notices = {
        (code, year): f"{year + 1}-03-01"
        for code in ("01", "02", "03")
        for year in range(2018, 2024)
    }
    # A late revision of N−5 matters as much as publication of N. N−6 and N+1 do not.
    notices["01", 2018] = notices["02", 2023] = notices["03", 2023] = "2024-06-15"
    notices["01", 2017] = notices["02", 2024] = "2030-07-01"
    notices["03", 2020] = None

    unknown, known, incomplete = selection_history.losses(rows, notices)
    assert unknown["available_on"] is None and unknown["undated"] and unknown["n"] == 1
    assert known == dict(
        available_on="2024-06-15",
        undated=False,
        n=2,
        positives=1,
        sse={
            "forest.base": 0.25**2 + 0.75**2,
            "logit.base": 2 * 0.5**2,
            "frequency": 0.125**2 + 0.875**2,
        },
    )
    assert incomplete == dict(
        available_on="2024-06-15",
        undated=True,
        n=1,
        positives=1,
        sse={"forest.base": 0.75**2, "logit.base": 0.5**2, "frequency": 0.875**2},
    )


@pytest.mark.parametrize("panel", ["country", "pilot"])
def test_default_replay_reproduces_published_signals(panel):
    sklearn = pytest.importorskip("sklearn")
    report = signals.report("wheat")
    if report["sklearn_version"] != sklearn.__version__:
        pytest.skip("Reproduction needs the version of scikit-learn used to publish Signaux.")
    source = next(p for p in report["panels"] if p["key"] == panel)
    period = next(p for p in source["periods"] if p["year"] == 2023 and p["month"] == 6)
    archived = {r["id"]: r for r in period["rows"] if r["region"] == "24"}
    data = signal_features.dataset("wheat", 6)
    forecasts, audit = signal_models.replay("wheat", 6, data, panel, "24", 2023)
    with ZipFile(signals.SNAPSHOT) as archive:
        folds = json.loads(archive.read("wheat/folds.json"))
    published = next(
        f
        for f in folds
        if (f["panel"], f["region"], f["year"], f["month"]) == (panel, "24", 2023, 6)
    )
    assert audit["train_sha256"] == published["train_sha256"]
    assert audit["error"] is None and archived
    assert {row["id"] for row in forecasts} == set(archived)
    for row in forecasts:
        expected = archived[row["id"]]
        assert row["frequency"] == expected["frequency"]
        assert row["x"] == expected["x"]
        assert row["actual"] == expected["actual"]
        assert row["predictions"]["logit"] == pytest.approx(expected["predictions"]["logit"])
        forest = row["predictions"]["forest"]
        assert forest.keys() == expected["predictions"]["forest"].keys()
        for method, probability in forest.items():
            assert_forest_probability(probability, expected["predictions"]["forest"][method])


def test_history_excludes_entire_region_embargo_and_future_on_both_panels(monkeypatch):
    sklearn = pytest.importorskip("sklearn")
    data = signal_features.dataset("wheat", 6)
    source = signals.report("wheat")
    # Keep one outer region and one validation year, but fit on the full real cohorts.
    periods = [dict(month=6, rows=[dict(region="24")])]
    panels = [dict(panel, periods=periods) for panel in source["panels"]]
    outer = dict(source, panels=panels, sklearn_version=sklearn.__version__)
    monkeypatch.setattr(signals, "report", lambda crop: outer)
    monkeypatch.setattr(signal_features, "dataset", lambda crop, month: data)
    monkeypatch.setattr(selection_history, "YEARS", (2023,))
    held = set(backtest.REGIONS["24"])
    before = selection_history.evaluate_month("wheat", 6)
    assert {fold["panel"] for fold in before["history"]} == {"country", "pilot"}
    for fold in before["history"]:
        panel = fold["panel"]
        cohort = [
            r
            for r in data["rows"]
            if r["eligible"] and r["department"] not in held and (panel == "country" or r["pilot"])
        ]
        expected = {r["department"] for r in cohort if r["year"] == 2023}
        assert fold["error"] is None
        assert set(fold["models"]) == set(signal_features.PANELS[panel])
        assert held.isdisjoint(fold["train_departments"])
        assert set(fold["train_departments"]) <= {
            r["department"] for r in cohort if r["year"] <= 2021
        }
        assert max(fold["train_years"]) == fold["last_year"] == 2021
        assert set(fold["test_departments"]) == expected
        methods = (
            {"full", "parcel"}
            if panel == "pilot"
            else {"base", "anomaly", "water", "events", "full"}
        )
        scores = {f"{algo}.{method}" for algo in ("forest", "logit") for method in methods}
        assert all(set(g["sse"]) == scores | {"frequency"} for g in fold["groups"])
        assert sum(g["n"] for g in fold["groups"]) == len(expected) > 0
        assert sum(g["positives"] for g in fold["groups"]) == sum(
            r["y"] for r in cohort if r["year"] == 2023
        )

    for row in data["rows"]:
        local = row["department"] in held
        if local or row["year"] > 2023:
            row["notice"] = "2035-09-01"
        # N−1's publication date still belongs to the six-year validation label.
        if row["eligible"] and (local or row["year"] == 2022 or row["year"] > 2023):
            row["y"] = 1 - row["y"]
            row["x"] = {key: 999.0 for key in row["x"]}
            if row["pilot"]:
                row["parcel"] = {key: -0.999 for key in row["parcel"]}
    assert selection_history.evaluate_month("wheat", 6) == before
