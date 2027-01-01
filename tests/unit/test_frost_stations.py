"""Distance, source vintage and completeness checks for the local frost archive."""

import gzip
import io
import json
from statistics import median
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import frost_stations as stations
from orbitrisk.catalog import frost_stations_build as build
from orbitrisk.catalog import wine_calendar

SOURCE = dict(department="33", start=2025, end=2025)
ROW = dict(NUM_POSTE="33000001", NOM_USUEL="A", LAT=45, LON=0, ALTI=30, TN=0, QTN=1)


def test_archive_reconstructs_daily_series_and_distances():
    meta, panel = stations.metadata(), stations.report()
    assert (meta["complete"], meta["candidates"]) == (1706, 2236)
    assert len(meta["sources"]) == 20 and len(panel) == 240
    assert len({s["id"] for s in panel.values()}) == 35
    for key, s in panel.items():
        _, year, _ = key.split("-")
        source = meta["sources"][s["source"]]
        assert source["department"] == s["id"][:2]
        assert source["start"] <= int(year) <= source["end"]
        assert s["available"] is None
        assert s["archive_date"] == source["last_modified"][:10] > f"{year}-08-01"
        assert list(s["minima"]) == list(s["quality"]) == list(stations.days(int(year)))
        assert set(s["quality"].values()) <= {"0", "1"}
    site = panel["33-2021-0"]
    assert (site["id"], site["minima"]["2021-04-07"], site["distance_km"]) == (
        "33394002",
        0.5,
        11.37,
    )
    old, new = [], []
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        records = json.loads(z.read("observations.json"))
    for s in wine_calendar.report()["sites"]:
        if not s["vineyard"]:
            continue
        for year in stations.YEARS:
            key = f"{s['code']}-{year}"
            for w in records[key]["windows"]:
                if not w["shots"]:
                    continue
                new.append(panel[f"{key}-{w['position']}"]["distance_km"])
                old.append(
                    stations.GEOD.inv(w["lon"], w["lat"], s["station_lon"], s["station_lat"])[2]
                    / 1000
                )
    assert len(new) == 187 and all(a < b for a, b in zip(new, old, strict=True))
    assert (round(median(new), 2), round(median(old), 2)) == (9.22, 52.78)


def test_nearest_complete_station_is_chosen_without_using_temperature():
    window = {"lat": 45, "lon": 0}
    bad = window | dict(valid=121, id="01")
    a = dict(valid=122, id="02", lat=45, lon=0.1, minima=[0] * 122)
    b = a | dict(id="03", minima=[-15] * 122)
    far = b | dict(id="00", lon=0.2)
    assert stations.nearest(window, [bad, far, b, a])[0] == a
    with pytest.raises(ValueError, match="122 jours"):
        stations.nearest(window, [bad])


def test_qtn_validation_and_no_gap_filling():
    rr = [ROW | {"AAAAMMJJ": d} for d in stations.days(2025)]
    rr[0]["TN"] = -0.1
    rr[0]["QTN"] = "0"
    good = build._read(iter(rr), "test", SOURCE)[2025][0]
    assert good["quality"] == "0" + "1" * 121 and good["minima"][:2] == [-0.1, 0]
    rr[1]["TN"] = None
    rr[2]["QTN"] = 9
    rr[3]["QTN"] = 2
    bad = build._read(iter(rr), "test", SOURCE)[2025][0]
    assert bad["valid"] == 119 and "minima" not in bad


def test_reject_duplicates_station_changes_and_incomplete_source():
    row = ROW | dict(AAAAMMJJ="2025-03-01")
    with pytest.raises(ValueError, match="répétée"):
        build._read(iter([row, row]), "test", SOURCE)
    with pytest.raises(ValueError, match="déplacée"):
        build._read(iter([row, row | dict(AAAAMMJJ="2025-03-02", LAT=44)]), "test", SOURCE)
    with pytest.raises(ValueError, match="manquante"):
        build._read(iter([row | dict(AAAAMMJJ="2026-03-01")]), "test", SOURCE)
    with pytest.raises(ValueError, match="invalide"):
        build._read(iter([row | dict(TN=float("nan"))]), "test", SOURCE)


def test_daily_csv_and_hydra_preserve_date_and_validated_zero():
    header = ";".join(build.COLUMNS)
    raw = gzip.compress((header + "\n33000001;A;45;0;30;20250301;;;0;1\n").encode())
    geo = json.dumps(
        dict(
            features=[
                dict(
                    geometry=dict(coordinates=[0, 45]),
                    properties=ROW | dict(QTN=True, AAAAMMJJ="2025-03-01"),
                )
            ]
        )
    ).encode()
    csv_data = build._read(build._rows(raw, False), "test", SOURCE)
    assert csv_data == build._read(build._rows(geo, True), "test", SOURCE)
    assert csv_data[2025][0]["valid"] == 1


@pytest.mark.parametrize("end,expected", [(2024, 2), (2025, 1)])
def test_rollover_uses_complete_history_when_available(tmp_path, monkeypatch, end, expected):
    url = "https://hydra.s3.rbx.io.cloud.ovh.net/geojson/latest.geojson"
    resources = [
        dict(
            id="previous", url=f"{build.agroclimate.BASE}Q_33_previous-1950-{end}_RR-T-Vent.csv.gz"
        ),
        dict(
            id="latest",
            url=f"{build.agroclimate.BASE}Q_33_latest-2026-2027_RR-T-Vent.csv.gz",
            extras={"analysis:parsing:geojson_url": url},
        ),
    ]
    monkeypatch.setattr(
        build, "urlopen", lambda *a, **k: io.StringIO(json.dumps(dict(resources=resources)))
    )
    monkeypatch.setattr(build, "_download", lambda url: (b"payload", "2027-01-02T00:00:00+00:00"))
    sources = build.collect(tmp_path, ["33"])
    assert len(sources) == expected
    assert [year for s in sources.values() for year in range(s["start"], s["end"] + 1)] == list(
        stations.YEARS
    )


def test_source_digest_blocks_replacement(tmp_path):
    (tmp_path / "source.geojson").write_bytes(b"changed")
    (tmp_path / "sources.json").write_text(json.dumps({"source.geojson": {"sha256": "old"}}))
    with pytest.raises(ValueError, match="modifiée"):
        build.build(tmp_path, tmp_path / "untouched.zip")
    assert not (tmp_path / "untouched.zip").exists()
