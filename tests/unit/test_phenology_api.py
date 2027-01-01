"""Access control and integrity of the offline crop calendar experiment."""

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
from orbitrisk.catalog import harvest, phenology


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
def test_phenology_requires_local_authenticated_access(client, monkeypatch, suffix):
    path = "/v2/phenology/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    path = tmp_path / "test.zip"
    monkeypatch.setattr(phenology, "SNAPSHOT", path)
    phenology.report.cache_clear()
    yield path
    phenology.report.cache_clear()


@pytest.mark.parametrize("crop,schema", [("wine", 2), ("wheat", 1)])
def test_wrong_report_edition_or_crop_rejected(snapshot, crop, schema):
    with ZipFile(snapshot, "w") as archive:
        archive.writestr("wine.json", json.dumps(dict(crop=crop, schema=schema)))
    with pytest.raises(ValueError, match="incompatible"):
        phenology.report("wine")


def test_tampered_audit_file_rejected(snapshot):
    data = dict(
        schema=1, crop="wine", files={"folds.json": hashlib.sha256(b"original").hexdigest()}
    )
    with ZipFile(snapshot, "w") as archive:
        archive.writestr("wine.json", json.dumps(data))
        archive.writestr("wine/folds.json", b"changed")
    with pytest.raises(ValueError, match="folds.json"):
        phenology.bundle("wine")


def _table(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode())))


def _assert_fields(row, values):
    for field, value in values.items():
        assert row[field] == (str(value) if value is not None else "")


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_real_archive_reproduces_the_api(client, crop):
    path = f"/v2/phenology/{crop}"
    data = client.get(path).raise_for_status().json()
    with ZipFile(phenology.SNAPSHOT) as snapshot:
        assert data["version"] == hashlib.sha256(snapshot.read(f"{crop}.json")).hexdigest()
    response = client.get(path + "/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "no-store"
    name = f"orbitrisk-phenology-{crop}-{data['version'][:10]}.zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert json.loads(archive.read("manifest.json")) == data
        assert {"sources.json", "folds.json"} <= set(data["files"])
        for name, digest in data["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        predictions = iter(_table(archive, "predictions.csv"))
        points = iter(_table(archive, "trajectories.csv"))
        scores = _table(archive, "scores.csv")
        campaigns = _table(archive, "campaigns.csv")

    cases = {}
    for period in data["periods"]:
        for row in period["rows"]:
            key = (row["department"], row["year"])
            cases.setdefault(key, []).append(row)
            target = next(predictions)
            _assert_fields(
                target,
                {
                    k: v
                    for k, v in row.items()
                    if k not in ("series", "x", "predictions", "selected")
                },
            )
            _assert_fields(
                target,
                dict(
                    crop=crop,
                    observed_through=period["observed_through"],
                    budget=period["budget"],
                    region_name=data["regions"][row["region"]],
                ),
            )
            for k, values in (
                ("x", row["x"]),
                ("p", row["predictions"]),
                ("selected", row["selected"]),
            ):
                _assert_fields(target, {f"{k}_{name}": value for name, value in values.items()})
            for point in row["series"]:
                target = next(points)
                _assert_fields(
                    target,
                    dict(
                        crop=crop,
                        id=row["id"],
                        department=row["department"],
                        year=row["year"],
                        forecast_month=row["month"],
                        region=row["region"],
                        **point,
                    ),
                )
                assert int(target["month"]) <= int(target["forecast_month"]) - 2
    assert next(predictions, None) is None and next(points, None) is None
    for case in campaigns:
        rows = cases.pop((case["department"], int(case["year"])))
        assert len(rows) == int(case["available"])
        for method in rows[0]["selected"]:
            dates = [f"{r['year']}-{r['month']:02d}-01" for r in rows if r["selected"][method]]
            assert case[f"first_{method}"] == min(dates, default="")
    assert not cases
    expected = {}
    for s in data["summary"]:
        for scope, group in (
            ("paired", {"all": s["scores"]}),
            ("recent", {"2022-2025": s["recent"]}),
            ("annual", s["annual"]),
            ("regional", s["regional"]),
        ):
            for key, stats in group.items():
                for method, metrics in stats["methods"].items():
                    expected[s["month"], scope, key, method] = dict(
                        n=stats["n"],
                        positives=stats["positives"],
                        frequency_brier=stats["frequency_brier"],
                        **metrics,
                    )
    for row in scores:
        key = row["region"] if row["scope"] == "regional" else row["year"]
        _assert_fields(row, expected.pop((int(row["month"]), row["scope"], key, row["method"])))
    assert not expected


def test_campaigns_distinguish_early_late_and_unselected():
    def case(month, base, calendar):
        row = dict(
            region="11",
            department="01",
            year=2020,
            actual=1,
            change_pct=-12,
            selected=dict(base=base, calendar=calendar, blend=False),
        )
        return dict(year=2020, month=month, rows=[row])

    data = dict(
        crop="potato", periods=[case(8, True, True), case(6, False, True), case(7, True, True)]
    )
    (summary,) = phenology.campaigns(data)
    assert summary["first_available"] == summary["first_calendar"] == "2020-06-01"
    assert summary["first_base"] == "2020-07-01"
    assert summary["first_blend"] is None
    data["periods"][0]["rows"][0]["actual"] = 0
    with pytest.raises(ValueError, match="incohérente"):
        phenology.campaigns(data)


def test_offline_benchmark_uses_distinct_harvests_by_cutoff(tmp_path, monkeypatch):
    script = Path(__file__).parents[2] / "scripts" / "phenology_benchmark.py"
    monkeypatch.setattr(sys, "argv", [str(script), "--output", str(tmp_path)])
    runpy.run_path(str(script), run_name="__main__")
    page = (tmp_path / "bilan.html").read_text(encoding="utf-8")
    payload = page.split('<script type="application/json" id="data">')[1].split("</script>")[0]
    archive_data = json.loads(payload)
    assert set(archive_data["reports"]) == {"5", "10", "20"}
    reports = archive_data["reports"]["10"]
    assert set(reports) == set(get_args(harvest.Crop))
    for crop, months in reports.items():
        with ZipFile(tmp_path / f"phenology-{crop}.zip") as archive:
            data = json.loads(archive.read("manifest.json"))
        for s in data["summary"]:
            expected = {"all": s["scores"], "recent": s["recent"], **s["annual"]}
            values = months[str(s["month"])]
            assert set(values) == set(expected)
            for key, stats in expected.items():
                assert values[key]["scores"] == stats
                rows = [
                    r
                    for p in data["periods"]
                    if p["month"] <= s["month"]
                    and (
                        key == "all"
                        or key == str(p["year"])
                        or key == "recent"
                        and p["year"] >= 2022
                    )
                    for r in p["rows"]
                ]
                c = values[key]["cumulative"]

                def distinct(sample):
                    return {(r["year"], r["department"]): r["actual"] for r in sample}

                assert c["n"] == len(distinct(rows))
                assert c["positives"] == sum(distinct(rows).values())
                for method, tally in c["methods"].items():
                    targeted = distinct([r for r in rows if r["selected"][method]])
                    assert tally == dict(selected=len(targeted), tp=sum(targeted.values()))
    for filename, rows in (("scores", phenology.scores), ("campaigns", phenology.campaigns)):
        with (tmp_path / f"{filename}.csv").open(encoding="utf-8", newline="") as stream:
            exported = csv.DictReader(stream)
            for crop in get_args(harvest.Crop):
                for values in rows(phenology.report(crop)):
                    _assert_fields(next(exported), values)
            assert next(exported, None) is None
