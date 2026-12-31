import gzip
import hashlib
import json
from datetime import date, timedelta
from statistics import mean

import pytest

from orbitrisk.catalog import agroclimate as agro

HEADER = "NUM_POSTE;NOM_USUEL;LAT;LON;AAAAMMJJ;TN;QTN;TX;QTX;RR;QRR"
CODE = "35000000"
NAMES = {CODE: "Site test"}


def observations(year):
    rows = []
    for i in range(214):
        day = date(year, 4, 1) + timedelta(days=i)
        values = {
            "0401": "-2;0;16;9;0;1",  # Below the Winkler base, frost
            "0531": "-1;1;30;9;1.5;0",  # Frost and a hot day
            "0601": "-1;1;22;1;0;9",  # Outside the frost window
            "1031": "0;9;31.1;0;1;1",
        }.get(day.strftime("%m%d"), "0;0;20;1;0.1;9")
        rows.append(f"{CODE};TEST;48.25;-2.50;{day:%Y%m%d};{values}")
    return rows


def archive(tmp_path, rows):
    path = tmp_path / "Q_35_previous-1950-2024_RR-T-Vent.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8-sig") as file:
        file.write("\n".join([HEADER, *rows]) + "\n")
    return path


def test_complete_days_clipped_winkler_and_quality_codes(monkeypatch, tmp_path):
    monkeypatch.setattr(agro, "STATIONS", NAMES)
    rows = observations(2024)
    rows.append(rows[0].replace("20240401", "20240331"))
    rows.append(rows[0].replace("20240401", "20241101"))
    rows.extend(observations(1960) + observations(2025))
    rows.extend(observations(1962)[:-1])  # Missing the last day
    rows.extend(observations(1961))
    path = archive(tmp_path, rows)
    sample = agro.build(tmp_path)
    assert sample["archives"] == [
        {"url": agro.BASE + path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    ]
    assert sample["sites"] == [
        {
            "id": CODE,
            "name": NAMES[CODE],
            "lat": 48.25,
            "lon": -2.5,
            "annual": [
                dict(year=year, winkler=10.55, hot=2, frost=2, rain=23.5) for year in (1961, 2024)
            ],
        }
    ]


@pytest.mark.parametrize(
    "values",
    [
        "0;2;20;1;0.1;9",
        "0;0;20;2;0.1;9",
        "0;0;20;1;0.1;2",
        "0;0;20;1;;1",
        "nan;1;20;1;0.1;1",
        "0;0;20;1;-1;1",
        "20;0;10;1;0.1;1",
    ],
)
def test_single_bad_measurement_excludes_season(tmp_path, values):
    rows = observations(2024)
    rows[1] = rows[1].replace("0;0;20;1;0.1;9", values)
    with pytest.raises(ValueError, match="No complete season"):
        agro.read_sites(archive(tmp_path, rows), NAMES)


def test_duplicate_day_and_inconsistent_coordinates(tmp_path):
    rows = observations(2024)
    with pytest.raises(ValueError, match="Duplicate"):
        agro.read_sites(archive(tmp_path, rows[:-1] + [rows[0]]), NAMES)
    with pytest.raises(ValueError, match="Multiple locations"):
        agro.read_sites(archive(tmp_path, rows[:-1] + [rows[-1].replace("48.25", "48.26")]), NAMES)
    with pytest.raises(ValueError, match="Invalid coordinates"):
        agro.read_sites(archive(tmp_path, [rows[0].replace("48.25", "98.25")]), NAMES)


def test_packaged_reference_periods():
    sites = {s["id"]: s["annual"] for s in json.loads(agro.OUTPUT.read_bytes())["sites"]}
    assert set(sites) == set(agro.STATIONS)
    assert max(r["year"] for r in sites["51230002"]) == 2003
    for code, start, expected in (("51230002", 1961, 1072.72), ("35228001", 1991, 1094.515)):
        sample = [r["winkler"] for r in sites[code] if start <= r["year"] < start + 30]
        assert len(sample) == 30
        assert mean(sample) == pytest.approx(expected)
