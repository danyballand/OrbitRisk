"""Temporal isolation, frozen references and offline replay of forecast experiments."""

import csv
import hashlib
import io
import json
import math
import zipfile
from statistics import median

import pytest

from orbitrisk.timeseries import forecast, training
from orbitrisk.timeseries.forecast_metrics import score

pytest.importorskip("sklearn")


def panel(target="yield_ha"):
    """Keep the original vintages but restrict repeated fits to three departments."""
    data = training.build(training.Options(target=target))
    data["rows"] = [r for r in data["rows"] if r["department"] in {"11", "33", "34"}]
    return data


def gironde(data, year=2025):
    [row] = [r for r in data["rows"] if r["year"] == year and r["department"] == "33"]
    return row


@pytest.mark.parametrize("target", ["yield_ha", "change_pct", "drop_10"])
def test_held_out_values_labels_and_metadata_cannot_change_training(target):
    data = panel(target)
    original = forecast.evaluate(data)
    for row in data["rows"]:
        if row["split"] == "train":
            continue
        row["y"] = 1 - row["y"] if target == "drop_10" else row["y"] + 100
        row["x"] = dict(row["x"], temp_c=60)
        row.update(
            notice="2099-01-01",
            small_area=True,
            harvest_source="changed",
            coverage={},
            outcomes={"yield_ha": 9999},
        )
    data.update(version="changed", harvest_sha256="changed", environment_sha256="changed")
    data["rows"].reverse()
    changed = forecast.evaluate(data)
    assert changed.training_rows == original.training_rows
    assert changed.model == original.model
    for key in ("model_sha256", "train_sha256", "train"):
        assert changed.report[key] == original.report[key]
    assert changed.report["version"] != original.report["version"]
    assert changed.report["scores"] != original.report["scores"]
    assert all("temp_c" in r["outside"] for r in changed.report["rows"])
    assert all(r["year"] < 2022 for r in original.training_rows)
    ys = [r["y"] for r in original.training_rows]
    ref = original.model["baseline"]
    if target == "yield_ha":
        assert ref["default"] == median(ys)
    else:
        expected = 0 if target == "change_pct" else sum(ys) / len(ys)
        assert ref == {"default": expected, "departments": {}}


def test_notice_cutoff_five_most_recent_eligible_yields_and_global_fallback():
    data = panel()
    for row in data["rows"]:
        if row["split"] != "train":
            continue
        if row["department"] in ("11", "34"):
            row["eligible"] = row["year"] >= (2019 if row["department"] == "11" else 2020)
    late = gironde(data, 2021)
    late.update(notice="2022-07-01", y=1234)
    at_cutoff = forecast.evaluate(data)
    assert not at_cutoff.report["train"]["skipped_late"]
    late["notice"] = "2022-07-02"
    result = forecast.evaluate(data)
    info = result.report["train"]
    assert info["cutoff"] == "2022-07-01" and info["skipped_late"] == [late["id"]]
    assert info["n"] == at_cutoff.report["train"]["n"] - 1
    assert late["id"] not in {r["id"] for r in result.training_rows}
    assert result.report["train_sha256"] != at_cutoff.report["train_sha256"]
    ref = result.model["baseline"]
    assert set(ref["departments"]) == {"11", "33"}
    expected = median(gironde(data, y)["y"] for y in range(2016, 2021))
    assert ref["departments"]["33"] == expected
    for row in result.report["rows"]:
        if row["department"] == "34":
            assert row["predictions"]["baseline"] == median(r["y"] for r in result.training_rows)


@pytest.mark.parametrize("target", ["change_pct", "drop_10"])
def test_late_reference_yield_excludes_affected_training_labels_only(target):
    data = panel(target)
    # 2014 enters both its own label and the next five relative labels.
    gironde(data, 2014)["notice"] = "2022-08-01"
    result = forecast.evaluate(data)
    assert set(result.report["train"]["skipped_late"]) == {
        gironde(data, year)["id"] for year in range(2014, 2020)
    }
    assert [r["year"] for r in result.training_rows if r["department"] == "33"] == [2020, 2021]


@pytest.mark.parametrize("target,undefined", [("yield_ha", "r2"), ("drop_10", "auc")])
def test_annual_and_partition_scores_exclude_rejected_rows_and_allow_constant_years(
    target, undefined
):
    data = panel(target)
    for row in data["rows"]:
        if row["year"] == 2024 or row["id"] == "wine-33-2023":
            row.update(eligible=False, reasons=["weather"], x={}, y=None)
        if row["year"] == 2022:
            row["y"] = 0
    report = forecast.evaluate(data).report
    assert report["years"] == [2022, 2023, 2024, 2025]
    assert report["annual"]["2024"] is None
    assert report["annual"]["2022"] == report["scores"]["validation"]
    for row in report["rows"]:
        assert (row["predictions"] is not None) == row["eligible"]
    for method in ("baseline", "linear", "forest"):
        assert report["scores"]["validation"][method][undefined] is None
        assert report["annual"]["2023"][method]["n"] == 2
        assert report["annual"]["2025"][method]["n"] == 3
        test = [r for r in report["rows"] if r["eligible"] and r["split"] == "test"]
        expected = score(
            target, [r["actual"] for r in test], [r["predictions"][method] for r in test]
        )
        assert report["scores"]["test"][method] == expected


def test_refuse_wrong_split_insufficient_campaigns_and_single_class():
    data = panel("drop_10")
    gironde(data)["split"] = "train"
    with pytest.raises(ValueError, match="Découpage"):
        forecast.evaluate(data)
    for exclude in ("train", "validation", "test"):
        data = panel()
        for row in data["rows"]:
            if row["split"] == exclude and row["year"] != 2021:
                row["eligible"] = False
        with pytest.raises(forecast.InsufficientData):
            forecast.evaluate(data)
    data = panel("drop_10")
    for row in data["rows"]:
        if row["split"] == "train":
            row["y"] = 0
    with pytest.raises(forecast.InsufficientData):
        forecast.evaluate(data)


def test_gironde_real_harvest_and_scenario_without_observed_yield():
    experiment = forecast.run(training.Options(crop="wine", test_from=2023, as_of=7))
    row = gironde(experiment.report)
    assert row["actual"] == pytest.approx(3189493.35 / 91264.3957)
    assert row["observed_through"] == "2025-05-31"
    assert row["predictions"]["baseline"] == pytest.approx(43.530631838)
    x = row["x"]
    replay = forecast.scenario(experiment, "33", x)
    assert replay["predictions"] == row["predictions"]
    assert replay["version"] == experiment.report["version"]
    warmer = forecast.scenario(experiment, "33", dict(x, temp_c=60))
    assert "temp_c" in warmer["outside"]
    assert warmer["predictions"]["baseline"] == replay["predictions"]["baseline"]
    assert warmer["predictions"]["linear"] != replay["predictions"]["linear"]
    for invalid in (
        {},
        dict(x, actual=row["actual"]),
        dict(x, temp_c=math.nan),
        dict(x, ph=True),
        dict(x, ph=14.1),
        dict(x, ndvi=-0.1),
        dict(x, rain_last_mm=x["rain_mm"] + 1),
    ):
        with pytest.raises(ValueError):
            forecast.scenario(experiment, "33", invalid)


def test_reproducible_zip_and_standalone_json_inference():
    data = panel("drop_10")
    gironde(data, 2024).update(eligible=False, reasons=["soil"])
    experiment = forecast.evaluate(data)
    payload = forecast.bundle(experiment)
    data["rows"].reverse()
    assert payload == forecast.bundle(forecast.evaluate(data))
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        raw = archive.read("model.json")
        model = json.loads(raw)
        assert hashlib.sha256(raw).hexdigest() == manifest["model_sha256"]
        assert manifest["version"] == experiment.report["version"]
        assert json.loads(archive.read("sources.json")) == experiment.sources
        sample = json.loads(archive.read("example.json"))
        assert set(sample) == {"department", "x"}
        first = next(r for r in experiment.report["rows"] if r["eligible"])
        assert forecast.predict(model, **sample) == first["predictions"]

        def table(name):
            return list(csv.DictReader(io.StringIO(archive.read(name).decode())))

        assert [r["id"] for r in table("train.csv")] == [r["id"] for r in experiment.training_rows]
        assert len(table("scores.csv")) == 3 * (2 + len(manifest["years"]))
        for r in table("predictions.csv"):
            if r["eligible"] == "0":
                assert r["reasons"] == "soil" and not any(r[k] for k in forecast.METHODS)
                continue
            x = {key: float(r[key]) for key in model["features"]}
            assert forecast.predict(model, r["department"], x) == {
                method: float(r[method]) for method in forecast.METHODS
            }
