"""Access control and integrity of the offline model selection experiment."""

import csv
import hashlib
import io
import json
import runpy
import sys
from pathlib import Path
from typing import get_args
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import harvest, selection


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12345),
        headers={"X-API-Key": "dev-orbitrisk-key"},
    )


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_selection_requires_local_authenticated_access(client, monkeypatch, suffix):
    path = "/v2/selection/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    path = tmp_path / "test.zip"
    monkeypatch.setattr(selection, "SNAPSHOT", path)
    selection.report.cache_clear()
    yield path
    selection.report.cache_clear()


@pytest.mark.parametrize("crop,schema", [("wine", 2), ("wheat", 1)])
def test_wrong_report_edition_or_crop_rejected(snapshot, crop, schema):
    with ZipFile(snapshot, "w") as archive:
        archive.writestr("wine.json", json.dumps(dict(crop=crop, schema=schema)))
    with pytest.raises(ValueError, match="incompatible"):
        selection.report("wine")


def test_tampered_audit_file_rejected(snapshot):
    data = dict(
        schema=1, crop="wine", files={"folds.json": hashlib.sha256(b"original").hexdigest()}
    )
    with ZipFile(snapshot, "w") as archive:
        archive.writestr("wine.json", json.dumps(data))
        archive.writestr("wine/folds.json", b"changed")
    with pytest.raises(ValueError, match="folds.json"):
        selection.bundle("wine")


def _table(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode())))


def test_abstention_is_distinct_from_a_negative_alert(snapshot):
    decisions = {
        "32": dict(
            status="issued",
            candidate="logit.base",
            rank_years=[2019, 2020],
            ranking=[dict(candidate="logit.base", brier=0.15, gain=0.02, wins=1)],
        ),
        "01": dict(status="insufficient", candidate=None, rank_years=[], ranking=[]),
    }
    rows = [
        dict(region="32", department="02", actual=0, change_pct=1.0, probability=0, alert=False),
        dict(
            region="01", department="971", actual=1, change_pct=-11.0, probability=None, alert=None
        ),
    ]
    period = dict(year=2025, month=6, observed_through="2025-04-30", decisions=decisions, rows=rows)
    data = dict(
        schema=1,
        crop="wine",
        files={},
        regions={"32": "Hauts-de-France", "01": "Guadeloupe"},
        panels=[dict(key="country", periods=[period], summary=[])],
    )
    with ZipFile(snapshot, "w") as archive:
        archive.writestr("wine.json", json.dumps(data))
    with ZipFile(io.BytesIO(selection.bundle("wine"))) as archive:
        issued, withheld = _table(archive, "predictions.csv")
        assert issued["alert"] == "False" and issued["probability"] == "0"
        assert withheld["alert"] == withheld["probability"] == withheld["candidate"] == ""
        assert withheld["status"] == "insufficient"
        assert _table(archive, "decisions.csv")[0]["rank_years"] == "2019 2020"
        (winner,) = _table(archive, "rankings.csv")
        assert winner["candidate"] == issued["candidate"] and winner["region"] == "32"


def _assert_fields(row, values):
    for field, value in values.items():
        assert row[field] == (str(value) if value is not None else "")


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_real_archive_reproduces_the_api(client, crop):
    path = f"/v2/selection/{crop}"
    data = client.get(path).raise_for_status().json()
    with ZipFile(selection.SNAPSHOT) as snapshot:
        assert data["version"] == hashlib.sha256(snapshot.read(f"{crop}.json")).hexdigest()
    response = client.get(path + "/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "no-store"
    name = f"orbitrisk-selection-{crop}-{data['version'][:10]}.zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert json.loads(archive.read("manifest.json")) == data
        assert {"sources.json", "history.json", "folds.json"} <= set(data["files"])
        for name, digest in data["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        predictions = iter(_table(archive, "predictions.csv"))
        decisions = iter(_table(archive, "decisions.csv"))
        rankings = iter(_table(archive, "rankings.csv"))
        scores = _table(archive, "scores.csv")
        campaigns = _table(archive, "campaigns.csv")
        for exported_case, case in zip(campaigns, selection.campaigns(data), strict=True):
            _assert_fields(exported_case, case)

    for panel in data["panels"]:
        for period in panel["periods"]:
            context = dict(panel=panel["key"], month=period["month"], year=period["year"])
            for row in period["rows"]:
                exported = next(predictions)
                decision = period["decisions"][row["region"]]
                _assert_fields(exported, context)
                _assert_fields(exported, row)
                _assert_fields(exported, {k: decision[k] for k in ("status", "candidate")})
            for code, decision in period["decisions"].items():
                region = dict(**context, region=code, region_name=data["regions"][code])
                exported = next(decisions)
                _assert_fields(exported, region)
                fields = {k: v for k, v in decision.items() if k not in ("ranking", "rank_years")}
                _assert_fields(exported, fields)
                assert exported["rank_years"] == " ".join(map(str, decision["rank_years"]))
                for rank, metrics in enumerate(decision["ranking"], 1):
                    _assert_fields(next(rankings), dict(**region, rank=rank, **metrics))
    assert not list(predictions) and not list(decisions) and not list(rankings)

    summaries = {
        (panel["key"], s["month"]): s for panel in data["panels"] for s in panel["summary"]
    }
    assert len(scores) == sum(
        1 + len(s["annual"]) + len(s["regional"]) + len(s["without_year"])
        for s in summaries.values()
    )
    assert {s["scope"] for s in scores} == {"paired", "annual", "regional", "without_year"}
    for row in scores:
        summary = summaries[row["panel"], int(row["month"])]
        if row["scope"] == "paired":
            values = summary["scores"]
        elif row["scope"] == "regional":
            assert row["region_name"] == data["regions"][row["region"]]
            values = summary["regional"][row["region"]]
        else:
            values = summary[row["scope"]][row["year"]]
        _assert_fields(row, values)


def test_offline_benchmark_uses_the_same_cases(tmp_path, monkeypatch):
    script = Path(__file__).parents[2] / "scripts" / "selection_benchmark.py"
    monkeypatch.setattr(sys, "argv", [str(script), "--output", str(tmp_path)])
    runpy.run_path(str(script), run_name="__main__")
    page = (tmp_path / "bilan.html").read_text(encoding="utf-8")
    payload = page.split('<script type="application/json" id="data">')[1].split("</script>")[0]
    reports = json.loads(payload)
    assert set(reports) == set(get_args(harvest.Crop))
    for crop, panels in reports.items():
        with ZipFile(tmp_path / f"selection-{crop}.zip") as archive:
            data = json.loads(archive.read("manifest.json"))
        for panel in data["panels"]:
            for summary in panel["summary"]:
                period = panels[panel["key"]][str(summary["month"])]
                assert period == {"all": summary["scores"], **summary["annual"]}
    for filename, rows in (
        ("scores", selection.scores),
        ("decisions", selection.decisions),
        ("campaigns", selection.campaigns),
    ):
        with (tmp_path / f"{filename}.csv").open(encoding="utf-8", newline="") as stream:
            exported = csv.DictReader(stream)
            for crop in get_args(harvest.Crop):
                for values in rows(selection.report(crop)):
                    _assert_fields(next(exported), {"crop": crop, **values})
            assert next(exported, None) is None
