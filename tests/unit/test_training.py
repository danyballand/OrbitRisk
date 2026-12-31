"""Chronological isolation, sample quality and the training archive contract."""

import csv
import gzip
import hashlib
import io
import json
import zipfile

import pytest

from orbitrisk.catalog import harvest
from orbitrisk.catalog import training as catalog
from orbitrisk.timeseries import training

DEPARTMENTS = {"01", "2B"}
SPLITS = ("train", "validation", "test")


@pytest.fixture
def panel(monkeypatch):
    """Two departments, overlapping crops and an exact 10% loss in 2025."""
    monkeypatch.setattr(harvest, "DEPARTMENTS", DEPARTMENTS)
    tables = {name: {} for name in catalog.MONTHS}
    yields = {2020: 8, 2021: 9, 2022: 10, 2023: 11, 2024: 12, 2025: 9}
    rows = []
    for code in sorted(DEPARTMENTS):
        site = dict(department=code, coverage=100, samples=50)
        tables["soil"][code, 0, 0] = dict(site, ph=6, clay=20, sand=50, silt=30, soc=1)
        tables["terrain"][code, 0, 0] = dict(site, elevation=500, slope=4, exposure=30)
        for year in catalog.YEARS:
            for m in range(1, 13):
                common = dict(department=code, year=year, month=m, coverage=100)
                tables["weather"][code, year, m] = dict(
                    common, temp=m, rain=10 * m, deficit=2 * m, solar=m
                )
                if m <= 6:
                    tables["ndvi"][code, year, m] = dict(
                        common,
                        ndvi=m / 10,
                        samples=20,
                        delta=0.1 if m > 1 else None,
                        pair_coverage=100 if m > 1 else None,
                        pair_samples=20 if m > 1 else 0,
                    )
            if year == 2009:
                continue
            for crop in ("wine", "wheat"):
                value = yields.get(year, 20) if code == "01" and crop == "wine" else 31
                area = year - 2000
                rows.append(
                    dict(
                        crop=crop,
                        department=code,
                        year=year,
                        area=area,
                        production=area * value,
                        url="https://example.org/data",
                        sha256="a" * 64,
                    )
                )
    sources = {key: dict(source=key, url=f"https://example.org/{key}") for key in tables}
    sources["boundaries"] = dict(sha256=catalog.training_zones.DIGEST)
    archive = catalog.Archive(tables, sources, "b" * 64)
    monkeypatch.setattr(catalog, "load", lambda: archive)
    monkeypatch.setattr(harvest, "load", lambda: (harvest.normalize(rows), "c" * 64))
    return tables, rows


def build(**params):
    options = dict(crop="wine", as_of=7, test_from=2023, target="yield_ha", features="all")
    return training.build(training.Options(**(options | params)))


def record(data, year=2025, code="01"):
    [row] = [r for r in data["rows"] if r["year"] == year and r["department"] == code]
    return row


def test_pinned_input_round_trip_and_reject_invalid_measurements(panel, tmp_path):
    tables, _ = panel
    layers = {
        key: dict(records=list(values.values()), meta=catalog.load().sources[key])
        for key, values in tables.items()
    }
    path = tmp_path / "training.json.gz"
    catalog.write_snapshot(layers, path)
    raw = gzip.decompress(path.read_bytes())
    snapshot = catalog.decode(raw)
    assert snapshot.tables == tables and snapshot.version == hashlib.sha256(raw).hexdigest()
    doc = json.loads(raw)
    doc["boundaries"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Contours"):
        catalog.decode(json.dumps(doc).encode())
    rows = layers["ndvi"]["records"]
    for bad in (rows[1:], rows + [rows[0]]):
        with pytest.raises(ValueError):
            catalog.index("ndvi", bad)
    for change in (
        dict(month=7),
        dict(year=2008),
        dict(department="20"),
        dict(coverage=101),
        dict(samples=-1),
        dict(ndvi=1.1),
        dict(delta=0.3),
        dict(pair_coverage=120),
        dict(ndvi=float("nan")),
    ):
        with pytest.raises(ValueError):
            catalog.index("ndvi", [rows[0] | change, *rows[1:]])


def test_target_is_unweighted_trailing_five_year_mean_for_one_crop_and_department(panel):
    for key, expected in (("yield_ha", 9), ("change_pct", -10), ("drop_10", 1)):
        data = build(target=key)
        last = record(data)
        assert last["eligible"] and last["y"] == pytest.approx(expected)
        assert last["outcomes"]["reference"] == 10
        assert last["outcomes"]["area"] == 25
        assert last["outcomes"]["production"] == 225
        assert record(data, code="2B")["outcomes"]["reference"] == 31
        assert record(data, code="2B")["outcomes"]["drop_10"] == 0
        first = record(data, year=2010)
        assert first["outcomes"]["reference"] is None
        assert first["eligible"] == (key == "yield_ha")
    assert record(build(crop="wheat"))["y"] == 31


def test_no_backfilling_gaps_or_dividing_by_zero(panel):
    _, rows = panel
    for item in rows:
        if item["crop"] != "wine":
            continue
        if item["department"] == "01" and item["year"] == 2022:
            item["production"] = None
        if item["department"] == "2B" and item["year"] < 2025:
            item["production"] = 0
    data = build(target="drop_10")
    assert record(data)["outcomes"]["reference"] is None
    for code in DEPARTMENTS:
        last = record(data, code=code)
        assert not last["eligible"] and last["reasons"] and last["y"] is None
    absolute = build()
    assert record(absolute)["eligible"] and record(absolute, 2022, "2B")["y"] == 0
    assert not record(absolute, 2022)["eligible"]
    json.dumps(data, allow_nan=False)


def test_missing_crop_vs_missing_inputs_and_empty_csv_partitions(panel):
    with pytest.raises(ValueError, match="récolte"):
        build(crop="maize")
    tables, _ = panel
    for soil in tables["soil"].values():
        soil["ph"] = None
    data = build()
    assert data["counts"]["eligible"] == 0
    assert data["reasons"] == {"soil": data["counts"]["total"]}
    with zipfile.ZipFile(io.BytesIO(training.bundle(data))) as archive:
        for split in SPLITS:
            for file in ("index", "X", "y"):
                assert len(archive.read(f"{split}/{file}.csv").splitlines()) == 1


def test_diagnostics_warn_without_mixing_publication_dates_or_surface_into_x(panel):
    _, rows = panel
    original = record(build(), year=2022)
    for item in rows:
        if item["crop"] == "wine" and item["year"] >= 2022 and item["department"] == "01":
            item.update(sha256="d" * 64, published="2023-07-02", area=9)
    data = build()
    diagnostics = data["diagnostics"]
    assert diagnostics["verified_historical_availability"] is False
    assert diagnostics["small_areas"] == 4
    assert diagnostics["late_notices_before_test_split"] == 1
    row = record(data, year=2022)
    assert row["small_area"] and row["notice"] == "2023-07-02"
    assert row["x"] == original["x"] and row["eligible"]


@pytest.mark.parametrize("as_of,cutoff", [(4, "02-29"), (7, "05-31"), (8, "06-30")])
def test_future_observations_and_harvest_never_enter_predictors(panel, as_of, cutoff):
    tables, rows = panel
    current = record(build(as_of=as_of), 2024)
    assert current["as_of"] == f"2024-{as_of:02}-01"
    assert current["observed_through"] == f"2024-{cutoff}"
    assert current["eligible"]
    for source in ("weather", "ndvi"):
        for (code, year, month), values in tables[source].items():
            if code == "01" and (year, month) > (2024, as_of - 2):
                values.update({key: None for key in catalog.FIELDS[source]}, coverage=0)
    for item in rows:
        if item["year"] >= 2024:
            item.update(area=1, production=999)
    after = record(build(as_of=as_of), 2024)
    assert after["y"] == 999 and current["y"] != after["y"]
    assert after["x"] == current["x"] and after["eligible"]
    # Positive control. The last month allowed by the cutoff must affect X.
    tables["weather"]["01", 2024, as_of - 2]["rain"] += 123
    assert record(build(as_of=as_of), 2024)["x"] != current["x"]


def test_daily_weighting_monthly_totals_and_exact_ndvi_window(panel):
    tables, _ = panel
    for year, february in ((2023, 28), (2024, 29)):
        row = record(build(as_of=4), year)
        expected = (31 + 2 * february) / (31 + february)
        assert row["x"]["temp_c"] == pytest.approx(expected, abs=1e-6)
        assert row["x"]["solar_kwh_m2_day"] == pytest.approx(expected, abs=1e-6)
        assert row["x"]["rain_mm"] == 30 and row["x"]["deficit_mm"] == 6
        assert row["x"]["temp_last_c"] == 2 and row["x"]["rain_last_mm"] == 20
    tables["ndvi"]["01", 2025, 3].update(coverage=None, ndvi=None)
    tables["ndvi"]["01", 2025, 4]["ndvi"] = 0.81
    tables["ndvi"]["01", 2025, 5]["delta"] = -0.22
    row = record(build(as_of=7))
    assert row["eligible"] and row["x"]["ndvi"] == 0.5 and row["x"]["ndvi_delta"] == -0.22


@pytest.mark.parametrize(
    "source,group,month,field,threshold",
    [
        ("weather", "weather", 1, "coverage", 70),
        ("weather", "weather", 5, "coverage", 70),
        ("ndvi", "satellite", 4, "coverage", 70),
        ("ndvi", "satellite", 5, "samples", 10),
        ("ndvi", "satellite", 5, "pair_samples", 10),
        ("ndvi", "satellite", 5, "pair_coverage", 70),
        ("soil", "site", 0, "samples", 10),
        ("terrain", "site", 0, "coverage", 70),
    ],
)
def test_quality_limits_apply_to_each_used_source_only(
    panel, source, group, month, field, threshold
):
    tables, _ = panel
    values = tables[source]["01", 2025 if month else 0, month]
    values[field] = threshold
    assert record(build(features=group))["eligible"]
    values[field] -= 1
    for selected in ("all", group):
        invalid = record(build(features=selected))
        assert not invalid["eligible"] and invalid["reasons"] == [source]
        assert invalid[field.removeprefix("pair_")][source] == threshold - 1
    if group != "weather":
        assert record(build(features="weather"))["eligible"]


def test_feature_set_is_disjoint_from_audit_metadata_and_outcomes(panel):
    groups = {}
    for group in ("weather", "satellite", "site", "all"):
        data = build(features=group)
        keys = [item["key"] for item in data["features"]]
        assert len(keys) == len(set(keys)) > 0
        assert all({"label", "unit", "group"} <= f.keys() for f in data["features"])
        row = record(data)
        assert set(keys) == row["x"].keys()
        assert set(keys).isdisjoint(row.keys() | row["outcomes"].keys())
        groups[group] = set(keys)
    assert groups["all"] == groups["satellite"] | groups["site"]
    assert groups["weather"] == groups["satellite"] & groups["site"]
    assert {key: len(columns) for key, columns in groups.items()} == {
        "weather": 6,
        "satellite": 8,
        "site": 14,
        "all": 16,
    }


def test_temporal_splits_and_zip_matrix_alignment(panel):
    data = build(target="change_pct")
    rows, counts = data["rows"], data["counts"]
    assert len({r["id"] for r in rows}) == len(rows) == counts["total"]
    assert counts["eligible"] + counts["excluded"] == counts["total"]
    assert sum(counts[split] for split in SPLITS) == counts["eligible"]
    assert counts["excluded"] == 10
    for row in rows:
        year = row["year"]
        assert row["split"] == (
            "train" if year < 2022 else "validation" if year == 2022 else "test"
        )
    payload = training.bundle(data)
    assert payload == training.bundle(build(target="change_pct"))
    assert data["version"] != build(target="drop_10")["version"]
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert archive.testzip() is None
        assert json.loads(archive.read("manifest.json"))["version"] == data["version"]
        assert json.loads(archive.read("sources.json")) == data["sources"]

        def table(path):
            return list(csv.DictReader(io.StringIO(archive.read(path).decode("utf-8-sig"))))

        audit = table("audit.csv")
        assert {r["id"] for r in audit} == {r["id"] for r in rows}
        assert sum(bool(r["reasons"]) for r in audit) == counts["excluded"]
        assert all(r["harvest_source"] in data["sources"]["harvest"] for r in audit)
        keys = [item["key"] for item in data["features"]]
        for split in SPLITS:
            expected = {r["id"]: r for r in rows if r["eligible"] and r["split"] == split}
            x, y, index = [table(f"{split}/{file}.csv") for file in ("X", "y", "index")]
            assert len(x) == len(y) == len(index) == len(expected) == counts[split]
            assert set(expected) == {r["id"] for r in index}
            for vector, target, info in zip(x, y, index, strict=True):
                row = expected[info["id"]]
                assert list(vector) == keys
                assert {k: float(v) for k, v in vector.items()} == pytest.approx(row["x"])
                assert target.keys() == {"change_pct"}
                assert float(target["change_pct"]) == pytest.approx(row["y"])
