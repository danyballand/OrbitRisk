"""Chronology and paired class weighting for retrospective loss alerts."""

import json
from datetime import date, timedelta
from typing import Any

import pytest

from orbitrisk.timeseries import alert_models, forecast_models, training

pytest.importorskip("sklearn")
Panel = dict[tuple[str, int, int], dict[str, Any]]


@pytest.fixture
def panel(monkeypatch: pytest.MonkeyPatch) -> Panel:
    rows: Panel = {}
    for i, code in enumerate(("01", "02", "03", "04", "05", "06")):
        for year in range(2009, 2026):
            event = int((year + i) % 3 == 0)
            for m in range(5, 9):
                rows[code, year, m] = dict(
                    id=f"wine-{code}-{year}",
                    department=code,
                    year=year,
                    notice=f"{year + 1}-04-01",
                    as_of=f"{year}-{m:02d}-01",
                    observed_through=(date(year, m - 1, 1) - timedelta(days=1)).isoformat(),
                    x={"temp": m + i, "ndvi": (year % 5) / 10},
                    y=event if year >= 2014 else None,
                    outcomes=dict(yield_ha=10 - 2 * event, reference=10, change_pct=-20 * event),
                    eligible=year >= 2014,
                    reasons=[] if year >= 2014 else ["reference"],
                    split="test",  # No fixed split should override the expanding training window.
                )

    def build(opts: training.Options) -> dict[str, Any]:
        assert opts.crop == "wine" and opts.features == "satellite" and opts.target == "drop_10"
        return dict(
            rows=[r for (_, _, m), r in reversed(rows.items()) if m == opts.as_of],
            features=[dict(key="temp"), dict(key="ndvi")],
            environment_sha256="environment",
            harvest_sha256="harvest",
            sources={"weather": {}, "ndvi": {}},
        )

    monkeypatch.setattr(training, "build", build)
    monkeypatch.setitem(alert_models.PARAMS, "n_estimators", 3)
    monkeypatch.setitem(alert_models.PARAMS, "min_samples_leaf", 1)
    return rows


def test_expanding_training_and_audit_including_failed_campaigns(panel: Panel) -> None:
    panel["01", 2017, 8].update(eligible=False, reasons=["ndvi"])
    report = alert_models.evaluate("wine")
    json.dumps(report, allow_nan=False)
    assert len(report["folds"]) == 48
    assert len(report["rows"]) == 9 * 4 * 6 - 1
    for fold in report["folds"]:
        year, month = fold["year"], fold["month"]
        rows = [r for r in report["rows"] if (r["year"], r["month"]) == (year, month)]
        if year < 2017:
            assert fold["error"] and not rows and not fold["scores"]
            continue
        assert fold["error"] is None
        assert fold["first_year"] == 2014 and fold["last_year"] == year - 2
        assert fold["train_n"] == 6 * (year - 2015) - int(year >= 2019 and month == 8)
        assert len(rows) == fold["test_n"] == 6 - int((year, month) == (2017, 8))
        assert fold["test_excluded"] == 6 - len(rows)
        assert fold["test_reasons"] == ({"ndvi": 1} if len(rows) == 5 else {})
        for method in ("raw", "balanced"):
            assert all(0 <= r[method] <= 1 for r in rows)
            loss = sum((r["actual"] - r[method]) ** 2 for r in rows) / len(rows)
            assert fold["scores"][method]["brier"] == pytest.approx(loss)
            assert len(fold["model_sha256"][method]) == 64


def test_later_months_and_unavailable_harvests_cannot_affect_may(
    panel: Panel, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(alert_models, "YEARS", range(2017, 2020))
    before = alert_models.evaluate("wine")
    for (_, year, month), row in panel.items():
        if month > 5 or year > 2017:
            row["x"]["ndvi"] = 0.99
        if year >= 2017:
            row["y"] = 1 - row["y"]
    panel["02", 2017, 6].update(eligible=False, reasons=["weather"])
    after = alert_models.evaluate("wine")
    for index in (0, 4):  # May 2017 and 2018 cannot use the 2017 label.
        for key in ("train_sha256", "model_sha256"):
            assert before["folds"][index][key] == after["folds"][index][key]
    assert before["folds"][8]["train_sha256"] != after["folds"][8]["train_sha256"]
    for a, b in zip(before["rows"][:6], after["rows"][:6], strict=True):
        assert a["month"] == b["month"] == 5
        assert a["actual"] != b["actual"]
        assert (a["department"], a["raw"], a["balanced"]) == (
            b["department"],
            b["raw"],
            b["balanced"],
        )


def test_notice_checks_cover_all_six_harvests(
    panel: Panel, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(alert_models, "YEARS", (2018,))
    for (code, year, _), row in panel.items():
        if code == "01" and year == 2014:
            row["notice"] = "2018-06-01"
        if code == "02" and year == 2013:
            row["notice"] = None
        if code == "03" and year == 2013:
            row["notice"] = "2021-08-01"
        if code == "04" and year == 2012:
            row["notice"] = "2022-01-01"
        if code == "05":
            row["notice"] = None
        if code == "06" and year == 2018:
            row["notice"] = None
    report = alert_models.evaluate("wine")
    may, june = report["folds"][:2]
    assert may["unknown_included"] == 6
    assert may["late"] == 9 and may["train_n"] == 9 and "dix" in may["error"]
    assert june["late"] == 6 and june["train_n"] == 12 and not june["error"]
    cases = {r["department"]: r for r in report["rows"] if r["month"] == 6}
    assert cases["02"]["undated"] and cases["02"]["available_on"] == "2019-04-01"
    assert not cases["03"]["undated"] and cases["03"]["available_on"] == "2021-08-01"
    assert cases["04"]["available_on"] == "2019-04-01"
    assert cases["05"]["undated"] and cases["05"]["available_on"] is None
    assert cases["06"]["undated"] and cases["06"]["available_on"] == "2018-04-01"


def test_no_predictions_with_single_class_or_empty_test(
    panel: Panel, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(alert_models, "YEARS", (2018,))
    for (_, year, month), row in panel.items():
        if 2014 <= year <= 2016:
            row["y"] = 0
        if year == 2018 and month == 6:
            row.update(eligible=False, reasons=["weather"])
    report = alert_models.evaluate("wine")
    assert not report["rows"]
    assert "classe" in report["folds"][0]["error"]
    assert report["folds"][1]["error"] and report["folds"][1]["test_n"] == 0


@pytest.mark.parametrize(
    "change",
    [
        dict(department="02"),
        dict(observed_through="2017-04-01"),
        dict(y=2),
        dict(x={"temp": None, "ndvi": 0.1}),
    ],
)
def test_inconsistent_rows_rejected(panel: Panel, change: dict[str, Any]) -> None:
    panel["01", 2017, 5].update(change)
    with pytest.raises(ValueError):
        alert_models.evaluate("wine")


def test_gironde_matches_reference_forest_and_weighted_variant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sklearn.ensemble import RandomForestClassifier

    monkeypatch.setattr(alert_models, "YEARS", (2025,))
    monkeypatch.setattr(alert_models, "MONTHS", (7,))
    report = alert_models.evaluate("wine")
    case = next(r for r in report["rows"] if r["department"] == "33")
    assert case["actual"] == 1 and case["change_pct"] == pytest.approx(-10.54126, abs=1e-5)
    assert case["observed_through"] == "2025-05-31"
    assert case["available_on"] == "2026-06-22" and not case["undated"]
    data = training.build(
        training.Options(crop="wine", as_of=7, target="drop_10", features="satellite")
    )
    fields = [f["key"] for f in data["features"]]
    train = sorted(
        (r for r in data["rows"] if r["year"] <= 2023 and r["eligible"]),
        key=lambda r: (r["year"], r["department"]),
    )
    x = next(r["x"] for r in data["rows"] if r["id"] == case["id"])
    model = forecast_models.fit("drop_10", fields, train)
    assert case["raw"] == pytest.approx(forecast_models.predict(model, x)["forest"])
    params = model["forest"]["params"] | {"class_weight": "balanced_subsample"}
    weighted = RandomForestClassifier(**params).fit(
        [[r["x"][k] for k in fields] for r in train], [r["y"] for r in train]
    )
    assert case["balanced"] == pytest.approx(weighted.predict_proba([[x[k] for k in fields]])[0, 1])
