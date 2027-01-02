"""Cross-check matched panels, data vintages, frozen issues and reproducible exports."""

import csv
import hashlib
import io
import json
from datetime import date
from statistics import fmean
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import harvest
from orbitrisk.catalog import season_yields as study
from orbitrisk.timeseries import season_validation
from orbitrisk.timeseries.forecast import _json


@pytest.mark.parametrize("crop", harvest.LABELS)
def test_frozen_predictions_and_matched_scores(crop):
    report = study.report(crop)
    rows = report["rows"]
    assert report["unit"] == ("hl/ha" if crop == "wine" else "t/ha")
    assert len(rows) == len({(r["code"], r["as_of"]) for r in rows}) == 1440
    assert ("dated" in report["panels"]) == (crop == "wine")
    frozen = [{k: v for k, v in row.items() if k != "actual"} for row in rows]
    assert hashlib.sha256(_json(frozen)).hexdigest() == report["seasons_sha256"]
    for panel, methods in report["panels"].items():
        for row in rows:
            run = row[panel]
            if run["reason"]:
                assert run["predictions"] is None
                continue
            assert set(run["predictions"]) == set(methods)
            assert all(v >= 0 for v in run["predictions"].values())
            assert run["latest"] < row["as_of"]
            assert max(run["years"]) <= row["year"] - 2
            assert len(run["history"]) == 5 and max(run["history"]) < row["year"]
            assert row["climate"]["available"] < row["as_of"]
            if panel == "microwave":
                assert row["ground"]["moisture"] is not None
                assert row["year"] <= 2024
        for month in study.MONTHS:
            valid = [
                r
                for r in rows
                if r["month"] == month and r["actual"] is not None and r[panel]["predictions"]
            ]
            result = report["summaries"][panel][str(month)]["all"]
            assert result["n"] == len(valid) > 0
            for method in methods:
                assert result["metrics"][method]["mae"] == pytest.approx(
                    fmean(abs(r["actual"] - r[panel]["predictions"][method]) for r in valid)
                )


def test_audit_covers_every_test_and_excludes_shared_stations_and_late_vintages():
    with ZipFile(io.BytesIO(study.bundle("wine"))) as z:
        report = json.loads(z.read("manifest.json"))
        audit = json.loads(z.read("audit.json"))
        assert hashlib.sha256(z.read("audit.json")).hexdigest() == report["audit_sha256"]
        assert (
            len(list(csv.DictReader(io.StringIO(z.read("predictions.csv").decode())))) == 1440 * 15
        )
    for cutoff, panels in audit["epochs"].items():
        for panel, group in panels.items():
            for fold in group["folds"]:
                stations = {
                    s["station"] for s in report["sites"].values() if s["region"] == fold["region"]
                }
                assert stations == set(fold["excluded"])
                assert fold["n"] == len(fold["indices"])
                for idx in fold["indices"]:
                    sample = group["train"][idx]
                    assert sample["region"] != fold["region"] and sample["station"] not in stations
                    assert sample["year"] <= int(cutoff[:4]) - 2
                    if panel == "dated":
                        assert (
                            audit["harvest"][sample["code"]][str(sample["year"])]["available"]
                            < cutoff
                        )
            for test in group["tests"]:
                assert not {"actual", "delta", "observed"} & set(test)
                if panel == "dated":
                    assert not {"soil_mm", "moisture"} & set(test["x"])
                    assert all(
                        audit["harvest"][test["code"]][str(y)]["available"] < cutoff
                        for y in test["history"]
                    )
    assert not audit["epochs"]["2024-05-01"]["dated"]["tests"]


def test_unseen_harvest_cannot_change_predictions():
    inputs = study._inputs()
    records = study._yields("wine", inputs)
    day = date(2024, 7, 1)
    panels = list(study.EXTRA)
    unseen = {code: {y: r for y, r in data.items() if y < 2024} for code, data in records.items()}
    assert study.simulate(inputs, records, day, panels) == study.simulate(
        inputs, unseen, day, panels
    )


def test_gain_vanishes_when_2024_is_held_out():
    report = study.report("wheat")
    panel = report["summaries"]["microwave"]["7"]
    metric = panel["all"]["metrics"]["nonlinear"]
    assert panel["all"]["n"] == 280 and panel["paired"]["n"] == 226
    assert panel["annual"]["2025"]["metrics"] == {}
    assert panel["annual"]["2024"]["metrics"]["nonlinear"]["without_year"] is None
    assert metric["gain"] > 0
    assert metric["without_year"]["omitted"] == 2024
    other = [r for r in report["rows"] if r["year"] != 2024 and r["month"] == 7]
    check = season_validation.score(other, "microwave", report["panels"]["microwave"])
    assert metric["without_year"]["gain"] == pytest.approx(check["metrics"]["nonlinear"]["gain"])
    assert metric["without_year"]["gain"] < 0
