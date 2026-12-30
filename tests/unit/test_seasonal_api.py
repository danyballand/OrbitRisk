import json
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from fastapi.testclient import TestClient

from orbitrisk.api.main import app
from orbitrisk.config import get_settings
from orbitrisk.schemas.request import RiskRequest, SeasonalRequest
from orbitrisk.storage.cache import risk_response_cache_key

URL = "/v2/risk/quote/live"
AUTH = {"X-API-Key": "dev-orbitrisk-key"}
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample_request.json"


@pytest.fixture
def payload():
    data = json.loads(FIXTURE.read_text())
    data["date_range"] = {"start": "2022-07-01", "end": "2022-07-30"}
    data["target"] = data["date_range"].copy()
    return data


@pytest.fixture
def satellite(monkeypatch, tmp_path):
    scenes = {}
    calls = []

    class Provider:
        def __init__(self, settings):
            pass

        def load_datacube(self, query, *, geobox):
            calls.append(query)
            dims = ("time", "y", "x")
            shape = (len(scenes), *geobox.shape)
            values = np.array([v if v is not None else 0 for v in scenes.values()])
            cloud = np.array([9 if v is None else 4 for v in scenes.values()])

            def raster(vector):
                return np.broadcast_to(vector[:, None, None], shape)

            return xr.Dataset(
                {
                    "B08": (dims, raster(1 + values)),
                    "B11": (dims, raster(1 - values)),
                    "SCL": (dims, raster(cloud)),
                },
                coords={"time": np.array(list(scenes), dtype="datetime64[D]")},
            )

    monkeypatch.setattr("orbitrisk.api.routes.PlanetaryComputerProvider", Provider)
    monkeypatch.setattr(get_settings(), "cache_dir", tmp_path)
    return scenes, calls


def test_season_auth_and_cache(payload, satellite):
    scenes, calls = satellite
    scenes.update({"2022-07-01": 0.1, "2022-07-11": 0.0})
    client = TestClient(app)
    assert client.post(URL, json=payload).status_code == 401
    first = client.post(URL, headers=AUTH, json=payload)
    assert first.status_code == 200
    result = first.json()
    assert result["missing_periods"] == ["2022-07-21/2022-07-30"]
    assert result["episodes"][0]["low_percentile"] is None
    quote = result["quote"]
    assert quote["status"] == "partial"
    assert quote["risk_signal"]["confidence"] == pytest.approx(2 / 3)
    assert quote["provenance"]["algorithm_version"] == "orbitrisk.windowed_ndmi.v2"
    assert client.post(URL, headers=AUTH, json=payload).json() == result
    assert len(calls) == 1
    payload["target"]["start"] = "2022-07-11"
    other = client.post(URL, headers=AUTH, json=payload).json()
    assert not other["episodes"]
    assert other["quote"]["series"][0]["indices"]["ndmi"]["ema"] == 0
    assert len(calls) == 2


def test_cloud_breaks_episode(payload, satellite):
    scenes, _ = satellite
    scenes.update({"2022-07-01": 0.1, "2022-07-11": None, "2022-07-21": 0.0})
    body = TestClient(app).post(URL, headers=AUTH, json=payload).json()
    assert body["unusable_periods"] == ["2022-07-11/2022-07-20"]
    assert not body["missing_periods"]
    assert not body["episodes"]
    assert body["quote"]["series"][-1]["indices"]["ndmi"]["ema"] == 0


def test_episode_requires_its_own_baseline(payload, satellite):
    scenes, _ = satellite
    payload["date_range"]["start"] = "2019-07-01"
    payload["time_series"] = {"smoothing": {"alpha": 1}}
    scenes.update({f"{year}-07-11": 0.4 for year in range(2019, 2022)})
    scenes.update({"2022-07-02": 0.1, "2022-07-12": 0.0, "2022-07-22": 0.3})
    body = TestClient(app).post(URL, headers=AUTH, json=payload).json()
    assert len(body["quote"]["series"]) == 3
    assert body["episodes"][0]["baseline_observations"] == 2
    assert body["episodes"][0]["low_percentile"] is True
    payload["time_series"]["baseline"] = {"years": 1}
    short = TestClient(app).post(URL, headers=AUTH, json=payload).json()
    assert short["episodes"][0]["low_percentile"] is None


def test_no_target_data_is_not_a_negative_signal(payload, satellite):
    scenes, _ = satellite
    payload["date_range"]["start"] = "2021-07-01"
    scenes.update({"2021-07-01": 0.0, "2021-07-11": 0.0})
    response = TestClient(app).post(URL, headers=AUTH, json=payload)
    assert response.status_code == 404
    assert response.json()["detail"]["error"]["code"] == "no_scenes"


@pytest.mark.parametrize(
    "changes",
    [
        {"target": {"start": "2022-06-02", "end": "2022-07-30"}},
        {"aggregation": {"temporal": "P0D"}},
        {"indices": ["ndvi"]},
    ],
)
def test_invalid_season_rejected(payload, changes):
    response = TestClient(app).post(URL, headers=AUTH, json=payload | changes)
    assert response.status_code == 422


def test_cache_versions_are_separate(payload):
    options = dict(provider_name="pc", collection="sentinel-2-l2a", max_items=80)
    payload["indices"] = ["ndmi"]
    v1 = RiskRequest.model_validate(payload)
    v2 = SeasonalRequest.model_validate(payload)
    assert risk_response_cache_key(v1, **options) != risk_response_cache_key(v2, **options)


def test_low_percentile_outside_episode_cannot_confirm_it(payload, satellite):
    scenes, _ = satellite
    payload["date_range"]["start"] = "2019-07-01"
    payload["time_series"] = {"smoothing": {"alpha": 1}}
    for year in range(2019, 2022):
        scenes[f"{year}-07-01"] = -0.5
        scenes[f"{year}-07-26"] = 0.6
    scenes.update({"2022-07-02": 0.1, "2022-07-12": 0.1, "2022-07-27": 0.3})
    body = TestClient(app).post(URL, headers=AUTH, json=payload).json()
    assert body["quote"]["series"][-1]["indices"]["ndmi"]["baseline_percentile"] == 0
    assert body["episodes"][0]["low_percentile"] is False


def test_new_year_bucket_does_not_mix_reference_and_target(payload, satellite):
    scenes, _ = satellite
    payload["date_range"] = {"start": "2021-01-01", "end": "2022-01-15"}
    payload["target"] = {"start": "2022-01-01", "end": "2022-01-15"}
    scenes.update({"2021-12-31": 0.1, "2022-01-01": None, "2022-01-10": 0.0})
    body = TestClient(app).post(URL, headers=AUTH, json=payload).json()
    assert body["unusable_periods"] == ["2021-12-27/2022-01-05"]
    assert not body["missing_periods"]
    assert not body["episodes"]
