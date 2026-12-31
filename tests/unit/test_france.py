import json
from contextlib import ExitStack

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from shapely.geometry import box, mapping

from orbitrisk.api import france as api
from orbitrisk.api.main import app
from orbitrisk.catalog import communes
from orbitrisk.detection import national
from orbitrisk.timeseries import climate, france


def area():
    return dict(
        type="Feature",
        properties=dict(name="Zone"),
        geometry=mapping(box(2.30, 48.83, 2.31, 48.84)),
    )


def test_tiling_and_uniform_observation_support():
    assert national.tiles(box(-0.2, 47.9, 0.2, 48.1)) == ["30T", "30U", "31T", "31U"]
    assert national.tiles(box(55.45, -21.03, 55.55, -20.95)) == ["40K"]
    layers = [
        np.array([[2, 7, 5, 1], [0, 2, 7, 1]], dtype="uint8"),
        np.array([[7, 7, 2, 9], [7, 10, 7, 2]], dtype="uint8"),
    ]
    mask = np.array([[True, True, True, False], [True, True, True, True]])
    result = national.counts(layers, mask, 2)
    assert result["pixels"].tolist() == [[2, 3]]
    assert result["built"].tolist() == [[[1, 2], [1, 1]]]
    assert result["vegetation"].tolist() == [[[1, 0], [1, 2]]]


def test_national_cache_deduplication_and_window_integrity(monkeypatch, tmp_path):
    monkeypatch.setattr(france, "ROOT", tmp_path)
    monkeypatch.setattr(national, "ROOT", tmp_path)

    def read(self, year, x, y, w, h):
        return np.full((h, w), 7 if year == 2023 else 2, dtype="uint8")

    with monkeypatch.context() as local:
        local.setattr(national.Windows, "read", read)
        summary = france.analyze(area(), "land", 2022, 2023, lambda msg: None)
    assert france.analyze(area(), "land", 2022, 2023, lambda msg: None) == summary
    assert france.history() == [summary]
    r = france.load(summary["id"])
    assert r["compared_ha"] == r["annual"][1]["built"] == r["annual"][0]["trees"]
    assert sum(f["properties"]["pixels"] for f in r["grid"]["features"]) / 100 == r["compared_ha"]
    with ExitStack() as context:
        windows = national.Windows(context, 32631, ["31U"])
        path = tmp_path / "windows" / "v02-31U-2020-32631-1-2-2-2.npz"
        path.parent.mkdir()
        np.savez_compressed(path, tile=np.zeros((2, 2), dtype="uint8"), sha256="wrong")
        with pytest.raises(ValueError, match="incohérente"):
            windows.read(2020, 1, 2, 2, 2)


def test_weather_fetches_once_for_same_site(monkeypatch, tmp_path):
    monkeypatch.setattr(climate, "ROOT", tmp_path)
    monkeypatch.setattr(france.provider, "ROOT", tmp_path)
    calls = []

    def download(lat, lon):
        calls.append((lat, lon))
        path = climate.cell(lat, lon)
        path.write_text(
            json.dumps(
                dict(
                    lat=lat,
                    lon=lon,
                    sha256="fixture",
                    url="test",
                    months=[dict(soil=100, rain=40, temp=11, et=20)] * 420,
                )
            )
        )
        return path

    monkeypatch.setattr(france.provider, "download", download)
    for first in [1991, 2016]:
        report = france.weather(box(2.30, 48.83, 2.31, 48.84), first, 2025, lambda m: None)
        assert len(report["annual"]) == 2026 - first
        assert report["annual"][0]["rain"] == 480
    assert calls == [(48.75, 2.25)]


def test_directory_and_invalid_selections(monkeypatch):
    entries = {
        "2A004": dict(
            name="Ajaccio",
            search="ajaccio",
            code="2A004",
            center=[8, 42],
            population=1,
            department="2A",
        )
    }
    monkeypatch.setattr(communes, "directory", lambda: entries)
    assert communes.search("2a004") == communes.search("AJACCIO")
    assert communes.normalized("Saint-Étienne") == "saint etienne"
    valid = dict(family="land", start=2017, end=2023, codes=["2A004"])
    assert api.Analysis(**valid).codes == ["2A004"]
    for change in (
        dict(area=area()),
        dict(start=2016),
        dict(codes=["12345"] * 2),
        dict(codes=[]),
        dict(codes=["../ab"]),
        dict(end=2017),
        dict(codes=[], area={**area(), "geometry": mapping(box(-20, 40, 20, 45))}),
    ):
        with pytest.raises(ValidationError):
            api.Analysis(**(valid | change))


def test_api_is_local_and_batch_isolates_failures(monkeypatch, tmp_path):
    monkeypatch.setattr(france, "ROOT", tmp_path)
    monkeypatch.setattr(api, "job", {})
    monkeypatch.delenv("ORBITRISK_LOCAL_FRANCE", raising=False)
    client = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345))
    url = "/v2/france/job"
    assert client.get(url).status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    assert client.get(url).status_code == 403
    monkeypatch.setenv("ORBITRISK_LOCAL_FRANCE", "1")
    assert client.get(url, headers={"host": "example.org"}).status_code == 403
    monkeypatch.setattr(
        api, "Thread", lambda **kw: type("Fake", (), {"start": lambda self: None})()
    )
    query = dict(codes=["75056", "69123"], family="land", start=2017, end=2023)
    assert client.post(url, json=query).status_code == 202
    assert client.post(url, json=query).status_code == 409
    assert client.delete(url).json()["stopping"]
    api.process(api.Analysis(**query))
    assert client.get(url).json()["state"] == "cancelled"

    def contour(code):
        if code == "75056":
            raise ValueError("Missing")
        feature = area()
        feature["properties"]["code"] = code
        return feature

    monkeypatch.setattr(communes, "boundary", contour)
    monkeypatch.setattr(france, "cover", lambda *a: dict(annual=[dict(year=2017, trees=0)]))
    assert client.post(url, json=query).status_code == 202
    api.process(api.Analysis(**query))
    job = client.get(url).json()
    assert job["state"] == "finished"
    assert job["errors"][0]["name"] == "75056"
    assert job["results"][0]["code"] == "69123"
    assert client.get("/v2/france/reports").json() == job["results"]
    assert client.get("/v2/france/reports/" + job["results"][0]["id"]).status_code == 200
    assert client.get("/v2/france/reports/missing").status_code == 404
